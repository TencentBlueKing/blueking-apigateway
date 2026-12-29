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

from apigateway.apps.mcp_server.models import MCPServerAppPermissionApply
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum
from apigateway.apps.permission.models import AppGatewayPermission, AppPermissionRecord, AppResourcePermission
from apigateway.common.tenant.constants import TENANT_ID_OPERATION
from apigateway.common.tenant.request import get_tenant_id_for_gateway_maintainers
from apigateway.components.bkitsm import list_approval_tasks

logger = logging.getLogger(__name__)


def _get_itsm_approver_for_backfill(ticket_id: str, tenant_id: str = TENANT_ID_OPERATION) -> str:
    approver = list_approval_tasks(ticket_id, tenant_id=tenant_id).get_actual_approver()
    if not approver:
        logger.info("skip filling itsm approver because approver is empty, ticket_id=%s", ticket_id)
        return ""

    return approver


def fill_gateway_or_resource_itsm_approver(grant_dimension: str, record_id: int, ticket_id: str) -> None:
    """回填申请记录及其获批范围内授权的 ITSM 实际审批人。"""
    record = AppPermissionRecord.objects.select_related("gateway").filter(id=record_id).first()
    if not record:
        logger.info("skip filling itsm approver because permission record not found, record_id=%s", record_id)
        return

    tenant_id = get_tenant_id_for_gateway_maintainers(record.gateway.tenant_mode, record.gateway.tenant_id)
    approver = _get_itsm_approver_for_backfill(ticket_id, tenant_id=tenant_id)
    if not approver:
        return

    record.handled_by = approver
    record.save(update_fields=["handled_by"])

    if grant_dimension == GrantDimensionEnum.API.value:
        if record.status == ApplyStatusEnum.APPROVED.value:
            AppGatewayPermission.objects.filter(gateway=record.gateway, bk_app_code=record.bk_app_code).update(
                handled_by=approver
            )
        return

    if grant_dimension == GrantDimensionEnum.RESOURCE.value:
        approved_resource_ids = record.handled_resource_ids.get(ApplyStatusEnum.APPROVED.value) or []
        if approved_resource_ids:
            AppResourcePermission.objects.filter(
                gateway=record.gateway,
                bk_app_code=record.bk_app_code,
                resource_id__in=approved_resource_ids,
            ).update(handled_by=approver)
        return

    logger.warning(
        "skip filling itsm approver because grant dimension is unsupported, grant_dimension=%s", grant_dimension
    )


def fill_mcp_server_itsm_approver(apply_id: int, ticket_id: str) -> None:
    """回填 MCP 权限申请的 ITSM 实际审批人。"""
    apply = MCPServerAppPermissionApply.objects.select_related("mcp_server__gateway").filter(id=apply_id).first()
    if not apply:
        logger.info("skip filling itsm approver because mcp apply not found, apply_id=%s", apply_id)
        return

    gateway = apply.mcp_server.gateway
    tenant_id = get_tenant_id_for_gateway_maintainers(gateway.tenant_mode, gateway.tenant_id)
    approver = _get_itsm_approver_for_backfill(ticket_id, tenant_id=tenant_id)
    if not approver:
        return

    MCPServerAppPermissionApply.objects.filter(id=apply_id).update(handled_by=approver)
