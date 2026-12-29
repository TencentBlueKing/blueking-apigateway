#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#
import logging
from typing import TYPE_CHECKING, List, Optional

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.forms.models import model_to_dict
from django.utils.translation import gettext_lazy as _

from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.mcp_server.constants import (
    MCPServerAppPermissionApplyExpireDaysEnum,
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerPermissionActionEnum,
    MCPServerPermissionStatusEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import (
    OAUTH2_BUILTIN_APP_CODES,
    VIRTUAL_APP_CODE_PREFIX,
    FormattedGrantDimensionEnum,
)
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.audit import Auditor
from apigateway.common.error_codes import error_codes
from apigateway.common.exceptions import RequestValidationError
from apigateway.common.tenant.query import (
    gateway_filter_by_maintainer_tenant_id,
    gateway_mcp_server_filter_by_user_tenant_id,
)
from apigateway.common.tenant.request import get_tenant_id_for_gateway_maintainers
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Gateway
from apigateway.service.app_tenant import check_app_can_apply_permission_for_gateways
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper
from apigateway.utils.time import now_datetime

from .mcp_server import MCPServerHandler

if TYPE_CHECKING:
    import datetime

logger = logging.getLogger(__name__)

MCP_SERVER_AUTO_APPROVE_HANDLER = "system"


class MCPServerPermissionHandler:
    @staticmethod
    def get_permissions(bk_app_code: str, mcp_servers: List[MCPServer]) -> dict[int, dict]:
        """批量读取应用权限，调用方负责 MCP Server 可见范围并预加载 gateway。"""
        if not mcp_servers:
            return {}

        mcp_server_ids = [mcp_server.id for mcp_server in mcp_servers]
        gateway_approvers_map = GatewayMember.objects.build_gateway_approvers_map(
            {mcp_server.gateway_id for mcp_server in mcp_servers}
        )
        granted_mcp_server_ids = set(
            MCPServerAppPermission.objects.filter(
                bk_app_code=bk_app_code,
                mcp_server_id__in=mcp_server_ids,
            ).values_list("mcp_server_id", flat=True)
        )
        applies = (
            MCPServerAppPermissionApply.objects.filter(
                bk_app_code=bk_app_code,
                mcp_server_id__in=mcp_server_ids,
                is_deleted=False,
            )
            .order_by("-applied_time")
            .values("mcp_server_id", "status", "handled_by", "itsm_ticket_id")
        )
        statuses: dict[int, str] = {}
        handlers: dict[int, str] = {}
        ticket_ids: dict[int, str] = {}
        for apply in applies:
            mcp_server_id = apply["mcp_server_id"]
            # 保留 Inner 列表的兼容行为：较旧申请覆写处理人，状态和工单仍取最新有效申请。
            # 改为同一申请的处理人需先确认产品语义，不能在本次迁移中顺带调整。
            handlers[mcp_server_id] = apply["handled_by"]
            if not statuses.get(mcp_server_id):
                statuses[mcp_server_id] = apply["status"]
                ticket_ids[mcp_server_id] = apply["itsm_ticket_id"] or ""

        permissions = {}
        for mcp_server in mcp_servers:
            permission_status = statuses.get(mcp_server.id, MCPServerPermissionStatusEnum.NEED_APPLY.value)
            if mcp_server.id in granted_mcp_server_ids:
                permission_status = MCPServerPermissionStatusEnum.OWNED.value
            elif permission_status == MCPServerAppPermissionApplyStatusEnum.CANCELED.value:
                permission_status = MCPServerPermissionStatusEnum.NEED_APPLY.value

            action = ""
            if permission_status in (
                MCPServerPermissionStatusEnum.REJECTED.value,
                MCPServerPermissionStatusEnum.NEED_APPLY.value,
            ):
                action = MCPServerPermissionActionEnum.APPLY.value
            handled_by = handlers.get(mcp_server.id)
            permissions[mcp_server.id] = {
                "status": permission_status,
                "action": action,
                "expires_in": None,
                "handled_by": [handled_by] if handled_by else gateway_approvers_map.get(mcp_server.gateway_id, []),
                "mcp_server_id": mcp_server.id,
                "gateway_id": mcp_server.gateway_id,
                "itsm_ticket_id": ticket_ids.get(mcp_server.id, ""),
                "tenant_mode": mcp_server.gateway.tenant_mode,
                "tenant_id": mcp_server.gateway.tenant_id,
            }
        return permissions

    @staticmethod
    def get_pending_apply_queryset_for_gateway_maintainer(username: str, tenant_id: str):
        """获取指定用户作为当前审批责任人的 MCP Server 权限申请列表"""
        gateway_ids = GatewayMember.objects.list_gateway_ids_by_approver(username)
        if tenant_id:
            queryset = Gateway.objects.filter(id__in=gateway_ids)
            queryset = gateway_filter_by_maintainer_tenant_id(queryset, tenant_id)
            gateway_ids = queryset.values_list("id", flat=True)

        return MCPServerAppPermissionApply.objects.filter_pending(gateway_ids)

    @staticmethod
    def create_apply(
        bk_app_code: str,
        mcp_server_ids: List[int],
        reason: str,
        applied_by: str,
        tenant_id: Optional[str] = None,
    ):
        queryset = MCPServer.objects.filter(
            id__in=mcp_server_ids,
            status=MCPServerStatusEnum.ACTIVE.value,
            gateway__status=GatewayStatusEnum.ACTIVE.value,
            stage__status=StageStatusEnum.ACTIVE.value,
        )
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)

        # 并发批量授权时按相同顺序写入各 Server 的权限，降低死锁风险
        mcp_servers = list(queryset.select_related("gateway").order_by("id"))
        selected_mcp_server_ids = {mcp_server.id for mcp_server in mcp_servers}
        if selected_mcp_server_ids != set(mcp_server_ids):
            raise error_codes.NOT_FOUND.format(_("请检查对应 mcp server /环境/网关是否都已启用。"), replace=True)

        allowed, _reason = check_app_can_apply_permission_for_gateways(
            bk_app_code, (mcp_server.gateway for mcp_server in mcp_servers)
        )
        if not allowed:
            raise error_codes.NO_PERMISSION.format(_("应用与目标 MCP Server 所属网关的租户不兼容。"), replace=True)

        existing_permissions = MCPServerAppPermissionApply.objects.filter(
            bk_app_code=bk_app_code,
            mcp_server_id__in=selected_mcp_server_ids,
            is_deleted=False,
            status__in=[
                MCPServerAppPermissionApplyStatusEnum.PENDING.value,
                MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            ],
        ).order_by("-applied_time")

        if existing_permissions:
            existing_names = ", ".join([obj.mcp_server.name for obj in existing_permissions])
            raise error_codes.CONFLICT.format(_(f"mcp server name：{existing_names} 已经存在待审批或已审批的记录"))

        is_system_app = bk_app_code in OAUTH2_BUILTIN_APP_CODES or bk_app_code.startswith(VIRTUAL_APP_CODE_PREFIX)
        if is_system_app and any(server.permission_auto_approve_enabled for server in mcp_servers):
            raise RequestValidationError(_("应用【{app_code}】的 API 权限由系统管理。").format(app_code=bk_app_code))

        itsm_enabled = settings.ENABLE_ITSM4_PERMISSION_APPLY
        current_time = now_datetime()
        created_applies = []
        with transaction.atomic():
            for mcp_server in mcp_servers:
                is_auto_approve = mcp_server.permission_auto_approve_enabled
                apply = MCPServerAppPermissionApply.objects.create(
                    bk_app_code=bk_app_code,
                    mcp_server=mcp_server,
                    reason=reason,
                    applied_by=applied_by,
                    applied_time=current_time,
                    expire_days=MCPServerAppPermissionApplyExpireDaysEnum.FOREVER.value,
                    status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
                    comment=str(_("申请时 MCP Server 已开启免审批")) if itsm_enabled and is_auto_approve else "",
                )
                created_applies.append(apply)
                if is_auto_approve and not itsm_enabled:
                    MCPServerPermissionHandler._auto_approve_locally(apply)

        # 复用创建申请时加载的 MCP Server，避免提单时重新读取免审批开关
        if itsm_enabled:
            MCPServerPermissionHandler._create_itsm_tickets_for_applies(created_applies)

        new_applies = MCPServerAppPermissionApply.objects.filter(id__in=[apply.id for apply in created_applies])
        return new_applies.select_related("mcp_server")

    @staticmethod
    def cancel_apply(apply: MCPServerAppPermissionApply, operated_by: str) -> None:
        """将待审批的申请落库为已取消，调用方需持有申请的行锁"""
        data_before = model_to_dict(apply, exclude=["itsm_callback_token"])
        apply.status = MCPServerAppPermissionApplyStatusEnum.CANCELED.value
        apply.handled_by = operated_by
        apply.handled_time = now_datetime()
        apply.save(update_fields=["status", "handled_by", "handled_time"])
        Auditor.record_mcp_server_permission_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=operated_by,
            gateway_id=apply.mcp_server.gateway_id,
            instance_id=apply.id,
            instance_name=apply.bk_app_code,
            data_before=data_before,
            data_after=model_to_dict(apply, exclude=["itsm_callback_token"]),
            comment="取消 MCP Server 权限申请",
        )

    @staticmethod
    def _auto_approve_locally(apply: MCPServerAppPermissionApply) -> None:
        """ITSM 关闭时，在创建申请的事务内自动通过并授权"""
        data_before = model_to_dict(apply, exclude=["itsm_callback_token"])
        apply.status = MCPServerAppPermissionApplyStatusEnum.APPROVED.value
        apply.handled_by = MCP_SERVER_AUTO_APPROVE_HANDLER
        apply.handled_time = now_datetime()
        apply.comment = str(_("因 MCP Server 开启免审批，系统自动通过"))
        apply.save(update_fields=["status", "handled_by", "handled_time", "comment"])

        MCPServerAppPermission.objects.save_permission(
            mcp_server_id=apply.mcp_server_id,
            bk_app_code=apply.bk_app_code,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
            expire_days=None,
            operator=apply.handled_by,
        )
        # 新授权只需补齐权限，不能清理并发发布已预补的权限
        MCPServerHandler.sync_permissions(apply.mcp_server_id, delete_stale=False)

        data_after = model_to_dict(apply, exclude=["itsm_callback_token"])
        for snapshot in (data_before, data_after):
            snapshot["mcp_server_id"] = snapshot.pop("mcp_server")
        Auditor.record_mcp_server_permission_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=apply.handled_by,
            gateway_id=apply.mcp_server.gateway_id,
            instance_id=apply.id,
            instance_name=apply.bk_app_code,
            data_before=data_before,
            data_after=data_after,
            comment=apply.comment,
        )

    @staticmethod
    def _create_itsm_tickets_for_applies(applies: List[MCPServerAppPermissionApply]) -> None:
        """为 MCP Server 权限申请创建 ITSM 工单"""
        try:
            helper = ItsmPermissionApplyHelper()
            if not helper.is_ready():
                logger.warning(
                    "Skip creating ITSM tickets for mcp server applies because ITSM helper is not ready, apply_count=%s",
                    len(applies),
                )
                return

            manual_gateway_ids = {
                apply.mcp_server.gateway_id
                for apply in applies
                if not apply.mcp_server.permission_auto_approve_enabled
            }
            gateway_approvers = GatewayMember.objects.build_gateway_approvers_map(manual_gateway_ids)
            for apply in applies:
                try:
                    gateway = apply.mcp_server.gateway
                    callback_token = helper.generate_callback_token()
                    apply.itsm_callback_token = callback_token
                    apply.save(update_fields=["itsm_callback_token"])

                    tenant_id = get_tenant_id_for_gateway_maintainers(gateway.tenant_mode, gateway.tenant_id)
                    # 免审批由 ITSM 流程的 creator_auto_approve 自动过单
                    is_auto_approve = apply.mcp_server.permission_auto_approve_enabled
                    approvers = [apply.applied_by] if is_auto_approve else gateway_approvers.get(gateway.id, [])

                    resp = helper.create_permission_apply_ticket(
                        bk_app_code=apply.bk_app_code,
                        gateway_name=gateway.name,
                        grant_dimension=FormattedGrantDimensionEnum.MCP_SERVER.value,
                        apply_resource_names=[apply.mcp_server.name],
                        applied_by=apply.applied_by,
                        apply_record_id=apply.id,
                        apply_reason=apply.reason,
                        approvers=approvers,
                        callback_token=callback_token,
                        tenant_id=tenant_id,
                        is_auto_approve=is_auto_approve,
                    )

                    ticket_id = str(resp["id"])
                    apply.itsm_ticket_id = ticket_id
                    apply.save(update_fields=["itsm_ticket_id"])
                    logger.info(
                        "ITSM ticket created for mcp server apply: apply_id=%s, ticket_id=%s, auto_approve=%s",
                        apply.id,
                        ticket_id,
                        is_auto_approve,
                    )
                except Exception:
                    logger.exception("Failed to create ITSM ticket for mcp server apply, apply_id=%s", apply.id)
        except Exception:
            logger.exception("Failed to create ITSM tickets for mcp server applies")

    @staticmethod
    def filter_records(
        bk_app_code: str,
        applied_by: str,
        apply_status: str,
        query: str,
        applied_time_start: Optional[datetime.datetime] = None,
        applied_time_end: Optional[datetime.datetime] = None,
    ):
        queryset = MCPServerAppPermissionApply.objects.filter(bk_app_code=bk_app_code).order_by("-applied_time")

        if applied_by:
            queryset = queryset.filter(applied_by=applied_by)

        if applied_time_start and applied_time_end:
            queryset = queryset.filter(applied_time__range=(applied_time_start, applied_time_end))

        if apply_status:
            queryset = queryset.filter(status=apply_status)

        if query:
            queryset = queryset.filter(Q(mcp_server__name__icontains=query) | Q(mcp_server__title__icontains=query))

        return queryset
