# -*- coding: utf-8 -*-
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
import datetime
import itertools
import logging
from collections import Counter, defaultdict
from typing import Dict, Optional, Tuple

from apigateway.apps.mcp_server.models import MCPServerAppPermissionApply
from apigateway.apps.permission.models import AppPermissionApply
from apigateway.common.tenant.request import get_tenant_id_for_gateway_maintainers
from apigateway.components.bkitsm import SYSTEM_TICKET_LIST_MAX_PAGE_SIZE, ItsmTicket, list_system_tickets
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper
from apigateway.utils.time import now_datetime

from .bk_itsm import (
    ITSM_PERMISSION_APPROVAL_HANDLER,
    ItsmApprovalOutcome,
    ItsmCallbackResultHandler,
    ItsmResolvedResult,
)

logger = logging.getLogger(__name__)

# 窗口按申请创建时间计算，需覆盖审批人休假、多级审批等长时间未结束的工单
ITSM_TICKET_SYNC_DAYS = 30


class ItsmTicketStatusSyncer:
    """回调丢失时，主动查询 ITSM 工单状态并落库"""

    def __init__(self):
        self._helper = ItsmPermissionApplyHelper()
        self._handler = ItsmCallbackResultHandler()

    def sync(self) -> None:
        if not self._helper.is_ready():
            logger.info("skip syncing itsm ticket status because ITSM integration is not ready")
            return

        pending_applies = self._collect_pending_applies(
            now_datetime() - datetime.timedelta(days=ITSM_TICKET_SYNC_DAYS)
        )
        outcomes: Counter[str] = Counter()
        ticket_ids_by_tenant: Dict[str, list[str]] = defaultdict(list)
        for ticket_id, (_, _, tenant_id) in pending_applies.items():
            ticket_ids_by_tenant[tenant_id].append(ticket_id)

        for tenant_id, tenant_ticket_ids in ticket_ids_by_tenant.items():
            for batch in itertools.batched(tenant_ticket_ids, SYSTEM_TICKET_LIST_MAX_PAGE_SIZE, strict=False):
                ticket_ids = list(batch)
                try:
                    tickets = list_system_tickets(
                        system_id=self._helper.config.itsm_system_id,
                        ticket_ids=ticket_ids,
                        system_token=self._helper.config.system_token,
                        tenant_id=tenant_id,
                    )
                except Exception:
                    logger.warning(
                        "query itsm tickets failed, tenant_id=%s, ticket_ids=%s",
                        tenant_id,
                        ticket_ids,
                        exc_info=True,
                    )
                    outcomes["failed"] += len(ticket_ids)
                    continue

                ticket_map = {ticket.id: ticket for ticket in tickets}
                for ticket_id in ticket_ids:
                    ticket = ticket_map.get(ticket_id)
                    if ticket is None:
                        logger.info("itsm ticket not returned when syncing status, ticket_id=%s", ticket_id)
                        outcomes["skipped"] += 1
                        continue

                    is_mcp_server, apply_id, _ = pending_applies[ticket_id]
                    outcomes[self._sync_ticket(ticket, is_mcp_server, apply_id)] += 1

        logger.info(
            "itsm ticket status synced: scanned=%s, handled=%s, skipped=%s, failed=%s",
            len(pending_applies),
            outcomes["handled"],
            outcomes["skipped"],
            outcomes["failed"],
        )

    @staticmethod
    def _collect_pending_applies(since: datetime.datetime) -> Dict[str, Tuple[bool, int, str]]:
        """收集待对账的申请，以 ITSM 工单 ID 为键，值为 (is_mcp_server, apply_id, tenant_id)"""
        pending_applies: Dict[str, Tuple[bool, int, str]] = {}

        gateway_applies = AppPermissionApply.objects.filter_pending_itsm_tickets(since).values_list(
            "apply_record_id", "itsm_ticket_id", "gateway__tenant_mode", "gateway__tenant_id"
        )
        for apply_record_id, ticket_id, tenant_mode, gateway_tenant_id in gateway_applies:
            tenant_id = get_tenant_id_for_gateway_maintainers(tenant_mode, gateway_tenant_id)
            pending_applies[ticket_id] = (False, apply_record_id, tenant_id)

        mcp_server_applies = MCPServerAppPermissionApply.objects.filter_pending_itsm_tickets(since).values_list(
            "id", "itsm_ticket_id", "mcp_server__gateway__tenant_mode", "mcp_server__gateway__tenant_id"
        )
        for apply_id, ticket_id, tenant_mode, gateway_tenant_id in mcp_server_applies:
            tenant_id = get_tenant_id_for_gateway_maintainers(tenant_mode, gateway_tenant_id)
            pending_applies[ticket_id] = (True, apply_id, tenant_id)

        return pending_applies

    def _sync_ticket(self, ticket: ItsmTicket, is_mcp_server: bool, apply_id: int) -> str:
        """返回 handled / skipped / failed"""
        result = self._resolve_result(ticket)
        if result is None:
            return "skipped"

        try:
            self._handler.handle_synced_result(
                is_mcp_server=is_mcp_server,
                apply_record_id=apply_id,
                ticket_id=ticket.id,
                result=result,
            )
        except Exception:
            logger.warning(
                "handle synced itsm ticket result failed, ticket_id=%s, is_mcp_server=%s, apply_id=%s",
                ticket.id,
                is_mcp_server,
                apply_id,
                exc_info=True,
            )
            return "failed"

        return "handled"

    @staticmethod
    def _resolve_result(ticket: ItsmTicket) -> Optional[ItsmResolvedResult]:
        """将已结束的工单映射为 ItsmResolvedResult，未结束返回 None"""
        if ticket.status == ItsmTicket.FINISHED_STATUS:
            if ticket.approve_result is None:
                logger.warning("itsm ticket finished without approve_result, skip syncing, ticket_id=%s", ticket.id)
                return None
            if ticket.approve_result:
                return ItsmResolvedResult(ItsmApprovalOutcome.APPROVED)
            return ItsmResolvedResult(ItsmApprovalOutcome.REJECTED)

        # 取消标记的 TTL 只覆盖取消请求本身，对账时已过期，无法识别取消操作人
        if ticket.status == ItsmTicket.REVOKED_STATUS:
            return ItsmResolvedResult(
                ItsmApprovalOutcome.CANCELED,
                operated_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            )

        if ticket.status == ItsmTicket.TERMINATED_STATUS:
            return ItsmResolvedResult(ItsmApprovalOutcome.REJECTED)

        logger.info("itsm ticket not finished, skip syncing, ticket_id=%s, status=%s", ticket.id, ticket.status)
        return None
