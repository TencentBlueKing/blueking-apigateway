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
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Gateway
from apigateway.service.app_tenant import check_app_can_apply_permission_for_gateways
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper
from apigateway.utils.django import get_model_dict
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
        if bk_app_code in OAUTH2_BUILTIN_APP_CODES or bk_app_code.startswith(VIRTUAL_APP_CODE_PREFIX):
            raise RequestValidationError(_("应用【{app_code}】的 API 权限由系统管理。").format(app_code=bk_app_code))

        queryset = MCPServer.objects.filter(
            id__in=mcp_server_ids,
            status=MCPServerStatusEnum.ACTIVE.value,
            gateway__status=GatewayStatusEnum.ACTIVE.value,
            stage__status=StageStatusEnum.ACTIVE.value,
        )
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)

        mcp_servers = list(queryset.select_related("gateway"))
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

        auto_approve_map = MCPServerHandler.get_permission_auto_approve_map(mcp_servers)
        has_auto_approve = any(auto_approve_map.values())
        itsm_helper = MCPServerPermissionHandler._get_ready_itsm_helper() if has_auto_approve else None

        current_time = now_datetime()
        created_applies: List[MCPServerAppPermissionApply] = []
        with transaction.atomic():
            for mcp_server in mcp_servers:
                apply = MCPServerAppPermissionApply.objects.create(
                    bk_app_code=bk_app_code,
                    mcp_server=mcp_server,
                    reason=reason,
                    applied_by=applied_by,
                    applied_time=current_time,
                    expire_days=MCPServerAppPermissionApplyExpireDaysEnum.FOREVER.value,
                    status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
                )
                created_applies.append(apply)

            if has_auto_approve and itsm_helper is None:
                MCPServerPermissionHandler._auto_approve_applies_locally(created_applies, auto_approve_map)

        new_applies = MCPServerAppPermissionApply.objects.filter(id__in=[apply.id for apply in created_applies])

        # 创建 ITSM 工单（不阻塞主流程）
        if not has_auto_approve or itsm_helper is not None:
            MCPServerPermissionHandler._create_itsm_tickets_for_applies(
                new_applies,
                auto_approve_map=auto_approve_map,
                helper=itsm_helper,
            )

        return new_applies.select_related("mcp_server")

    @staticmethod
    def cancel_apply(apply: MCPServerAppPermissionApply, operated_by: str) -> None:
        """将待审批的申请落库为已取消，调用方需持有申请的行锁"""
        data_before = get_model_dict(apply)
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
            data_after=get_model_dict(apply),
            comment="取消 MCP Server 权限申请",
        )

    @staticmethod
    def _get_ready_itsm_helper() -> Optional[ItsmPermissionApplyHelper]:
        """检查 MCP Server 维度的 ITSM 提单是否开启且就绪，就绪时返回可复用的 helper"""
        if not settings.ENABLE_ITSM4_PERMISSION_APPLY:
            return None

        helper = ItsmPermissionApplyHelper()
        if not helper.is_ready(FormattedGrantDimensionEnum.MCP_SERVER.value):
            return None

        return helper

    @staticmethod
    def _can_auto_approve_in_itsm(apply: MCPServerAppPermissionApply, auto_approve_map: dict[int, bool]) -> bool:
        """判断是否可在 ITSM 中通过将审批人设为申请人自己（触发 creator_auto_approve）实现自动过单"""
        return bool(auto_approve_map.get(apply.mcp_server_id, False) and str(apply.applied_by or "").strip())

    @staticmethod
    def _auto_approve_applies_locally(
        apply_list: List[MCPServerAppPermissionApply],
        auto_approve_map: dict[int, bool],
    ) -> None:
        eligible_applies = sorted(
            (apply for apply in apply_list if auto_approve_map.get(apply.mcp_server_id, False)),
            key=lambda apply: (apply.mcp_server_id, apply.id),
        )
        for apply in eligible_applies:
            MCPServerPermissionHandler._auto_approve_apply_locally(apply.id)

    @staticmethod
    def _auto_approve_apply_locally(apply_id: int) -> None:
        """未启用 ITSM 时，本地事务自动审批通过并同步权限与审计"""
        with transaction.atomic():
            apply = (
                MCPServerAppPermissionApply.objects.select_for_update()
                .select_related("mcp_server")
                .filter(id=apply_id, status=MCPServerAppPermissionApplyStatusEnum.PENDING.value)
                .first()
            )
            if not apply:
                return

            verified_resource_version = MCPServerHandler.get_auto_approve_resource_version(apply.mcp_server_id)
            if verified_resource_version is None:
                logger.warning(
                    "Skip local auto-approve because MCP server is no longer eligible: apply_id=%s, mcp_server_id=%s",
                    apply.id,
                    apply.mcp_server_id,
                )
                return

            data_before = get_model_dict(apply)
            apply.is_auto_approve = True
            apply.status = MCPServerAppPermissionApplyStatusEnum.APPROVED.value
            apply.handled_by = MCP_SERVER_AUTO_APPROVE_HANDLER
            apply.handled_time = now_datetime()
            apply.comment = str(_("自动审批通过"))
            apply.save(update_fields=["is_auto_approve", "status", "handled_by", "handled_time", "comment"])

            MCPServerAppPermission.objects.save_permission(
                mcp_server_id=apply.mcp_server_id,
                bk_app_code=apply.bk_app_code,
                grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
                expire_days=None,
                operator=MCP_SERVER_AUTO_APPROVE_HANDLER,
            )
            MCPServerHandler.sync_permissions(
                apply.mcp_server_id,
                resource_version=verified_resource_version,
            )

            Auditor.record_mcp_server_permission_op_success(
                op_type=OpTypeEnum.MODIFY,
                username=MCP_SERVER_AUTO_APPROVE_HANDLER,
                gateway_id=apply.mcp_server.gateway_id,
                instance_id=apply.id,
                instance_name=apply.bk_app_code,
                data_before=data_before,
                data_after=get_model_dict(apply),
                comment="自动审批通过 MCP Server 权限申请",
            )

    @staticmethod
    def _create_itsm_tickets_for_applies(
        applies,
        auto_approve_map: dict[int, bool],
        helper: Optional[ItsmPermissionApplyHelper] = None,
    ) -> None:
        """为 MCP Server 权限申请创建 ITSM 工单"""
        if not settings.ENABLE_ITSM4_PERMISSION_APPLY:
            return

        try:
            if helper is None:
                helper = ItsmPermissionApplyHelper()
                if not helper.is_ready(FormattedGrantDimensionEnum.MCP_SERVER.value):
                    logger.warning(
                        "Skip creating ITSM tickets for mcp server applies because ITSM helper is not ready, apply_count=%s",
                        applies.count(),
                    )
                    return

            apply_list = list(applies.select_related("mcp_server__gateway"))

            manual_gateway_ids = {
                apply.mcp_server.gateway_id
                for apply in apply_list
                if not MCPServerPermissionHandler._can_auto_approve_in_itsm(apply, auto_approve_map)
            }
            gateway_approvers = (
                GatewayMember.objects.build_gateway_approvers_map(manual_gateway_ids) if manual_gateway_ids else {}
            )
            for apply in apply_list:
                try:
                    gateway = apply.mcp_server.gateway
                    callback_token = helper.generate_callback_token()
                    is_auto_approve = MCPServerPermissionHandler._can_auto_approve_in_itsm(apply, auto_approve_map)
                    apply.itsm_callback_token = callback_token
                    apply.is_auto_approve = is_auto_approve
                    apply.save(update_fields=["itsm_callback_token", "is_auto_approve"])

                    approvers = (
                        [str(apply.applied_by).strip()] if is_auto_approve else gateway_approvers.get(gateway.id, [])
                    )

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
