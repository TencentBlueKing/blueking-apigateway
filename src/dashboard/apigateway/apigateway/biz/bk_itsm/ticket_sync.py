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
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from apigateway.apps.mcp_server.models import MCPServerAppPermissionApply
from apigateway.apps.permission.constants import FormattedGrantDimensionEnum
from apigateway.apps.permission.models import AppPermissionApply
from apigateway.components.bkitsm import SYSTEM_TICKET_LIST_MAX_PAGE_SIZE, ItsmTicket, list_system_tickets
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper
from apigateway.utils.time import now_datetime

from .bk_itsm import ITSM_PERMISSION_APPROVAL_HANDLER, ItsmCallbackResultHandler

logger = logging.getLogger(__name__)

ITSM_TICKET_SYNC_DAYS = 7


@dataclass(frozen=True)
class _PendingApply:
    # 回调处理器只区分 MCP Server 与网关（含资源）两类申请
    grant_dimension: str
    apply_record_id: int


@dataclass
class _SyncStats:
    scanned: int = 0
    handled: int = 0
    skipped: int = 0
    failed: int = 0


class ItsmTicketStatusSyncer:
    """回调丢失时，主动查询 ITSM 工单状态并落库"""

    def __init__(self):
        self._helper = ItsmPermissionApplyHelper()
        self._handler = ItsmCallbackResultHandler()

    def sync(self, days: int = ITSM_TICKET_SYNC_DAYS) -> None:
        if not self._helper.is_ready():
            logger.info("skip syncing itsm ticket status because ITSM integration is not ready")
            return

        pending_applies = self._collect_pending_applies(now_datetime() - datetime.timedelta(days=days))
        stats = _SyncStats(scanned=len(pending_applies))

        for batch in itertools.batched(pending_applies, SYSTEM_TICKET_LIST_MAX_PAGE_SIZE, strict=False):
            ticket_ids = list(batch)
            try:
                tickets = list_system_tickets(
                    system_id=self._helper.config.itsm_system_id,
                    ticket_ids=ticket_ids,
                    system_token=self._helper.config.system_token,
                )
            except Exception:
                logger.warning("query itsm tickets failed, ticket_ids=%s", ticket_ids, exc_info=True)
                stats.failed += len(ticket_ids)
                continue

            ticket_map = {ticket.id: ticket for ticket in tickets}
            for ticket_id in ticket_ids:
                ticket = ticket_map.get(ticket_id)
                if ticket is None:
                    logger.info("itsm ticket not returned when syncing status, ticket_id=%s", ticket_id)
                    stats.skipped += 1
                    continue

                self._sync_ticket(ticket, pending_applies[ticket_id], stats)

        logger.info(
            "itsm ticket status synced: days=%s, scanned=%s, handled=%s, skipped=%s, failed=%s",
            days,
            stats.scanned,
            stats.handled,
            stats.skipped,
            stats.failed,
        )

    @staticmethod
    def _collect_pending_applies(since: datetime.datetime) -> Dict[str, _PendingApply]:
        """收集待对账的申请，以 ITSM 工单 ID 为键"""
        pending_applies: Dict[str, _PendingApply] = {}

        gateway_applies = AppPermissionApply.objects.filter_pending_itsm_tickets(since).values_list(
            "apply_record_id", "itsm_ticket_id"
        )
        for apply_record_id, ticket_id in gateway_applies:
            pending_applies[ticket_id] = _PendingApply(FormattedGrantDimensionEnum.GATEWAY.value, apply_record_id)

        mcp_server_applies = MCPServerAppPermissionApply.objects.filter_pending_itsm_tickets(since).values_list(
            "id", "itsm_ticket_id"
        )
        for apply_id, ticket_id in mcp_server_applies:
            pending_applies[ticket_id] = _PendingApply(FormattedGrantDimensionEnum.MCP_SERVER.value, apply_id)

        return pending_applies

    def _sync_ticket(self, ticket: ItsmTicket, pending_apply: _PendingApply, stats: _SyncStats) -> None:
        result = self._resolve_result(ticket)
        if result is None:
            stats.skipped += 1
            return

        approve_result, canceled_by = result
        try:
            self._handler.handle_synced_result(
                grant_dimension=pending_apply.grant_dimension,
                apply_record_id=pending_apply.apply_record_id,
                ticket_id=ticket.id,
                approve_result=approve_result,
                canceled_by=canceled_by,
            )
        except Exception:
            logger.warning(
                "handle synced itsm ticket result failed, ticket_id=%s, grant_dimension=%s, apply_record_id=%s",
                ticket.id,
                pending_apply.grant_dimension,
                pending_apply.apply_record_id,
                exc_info=True,
            )
            stats.failed += 1
            return

        stats.handled += 1

    @staticmethod
    def _resolve_result(ticket: ItsmTicket) -> Optional[Tuple[bool, str]]:
        """将已结束的工单映射为 (approve_result, canceled_by)，未结束返回 None"""
        if ticket.status == ItsmTicket.FINISHED_STATUS:
            if ticket.approve_result:
                return True, ""
            # 与回调一致：存在取消标记时按取消处理
            return False, ItsmPermissionApplyHelper.get_canceling_operator(ticket.id)

        if ticket.status == ItsmTicket.REVOKED_STATUS:
            canceling_operator = ItsmPermissionApplyHelper.get_canceling_operator(ticket.id)
            return False, canceling_operator or ITSM_PERMISSION_APPROVAL_HANDLER

        if ticket.status == ItsmTicket.TERMINATED_STATUS:
            return False, ""

        return None
