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

import pytest

from apigateway.biz.bk_itsm import (
    ItsmApprovalOutcome,
    ItsmCallbackResultHandler,
    ItsmResolvedResult,
    ItsmTicketStatusSyncer,
)
from apigateway.components.bkitsm import SYSTEM_TICKET_LIST_MAX_PAGE_SIZE, ItsmTicket
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper

LIST_SYSTEM_TICKETS = "apigateway.biz.bk_itsm.ticket_sync.list_system_tickets"


class TestItsmTicketStatusSyncerFlow:
    @pytest.fixture
    def mock_handle(self, mocker):
        return mocker.patch.object(ItsmCallbackResultHandler, "handle_synced_result")

    @staticmethod
    def _mock_pending_applies(mocker, count: int):
        pending_applies = {f"ticket-{i}": (False, i, "default") for i in range(count)}
        mocker.patch.object(ItsmTicketStatusSyncer, "_collect_pending_applies", return_value=pending_applies)
        return pending_applies

    @staticmethod
    def _approved(ticket_id: str) -> ItsmTicket:
        return ItsmTicket(id=ticket_id, status="finished", approve_result=True)

    @pytest.mark.usefixtures("itsm_ready")
    def test_batch_query_failure_does_not_block_other_batches(self, mocker, mock_handle):
        self._mock_pending_applies(mocker, SYSTEM_TICKET_LIST_MAX_PAGE_SIZE + 1)
        last_ticket_id = f"ticket-{SYSTEM_TICKET_LIST_MAX_PAGE_SIZE}"
        mock_list = mocker.patch(
            LIST_SYSTEM_TICKETS,
            side_effect=[RuntimeError("itsm unavailable"), [self._approved(last_ticket_id)]],
        )

        ItsmTicketStatusSyncer().sync()

        batch_sizes = [len(call.kwargs["ticket_ids"]) for call in mock_list.call_args_list]
        assert batch_sizes == [SYSTEM_TICKET_LIST_MAX_PAGE_SIZE, 1]
        mock_handle.assert_called_once_with(
            is_mcp_server=False,
            apply_record_id=SYSTEM_TICKET_LIST_MAX_PAGE_SIZE,
            ticket_id=last_ticket_id,
            result=ItsmResolvedResult(ItsmApprovalOutcome.APPROVED),
        )

    @pytest.mark.usefixtures("itsm_ready")
    def test_handle_failure_does_not_block_other_tickets(self, mocker, mock_handle):
        self._mock_pending_applies(mocker, 2)
        mocker.patch(LIST_SYSTEM_TICKETS, return_value=[self._approved("ticket-0"), self._approved("ticket-1")])
        mock_handle.side_effect = [RuntimeError("app code not allowed"), None]

        ItsmTicketStatusSyncer().sync()

        assert mock_handle.call_count == 2

    @pytest.mark.usefixtures("itsm_ready")
    def test_skip_ticket_missing_from_response(self, mocker, mock_handle):
        self._mock_pending_applies(mocker, 1)
        mocker.patch(LIST_SYSTEM_TICKETS, return_value=[])

        ItsmTicketStatusSyncer().sync()

        mock_handle.assert_not_called()

    def test_skip_when_itsm_not_ready(self, mocker, mock_handle):
        mocker.patch.object(ItsmPermissionApplyHelper, "is_ready", return_value=False)
        mock_collect = mocker.patch.object(ItsmTicketStatusSyncer, "_collect_pending_applies")
        mock_list = mocker.patch(LIST_SYSTEM_TICKETS)

        ItsmTicketStatusSyncer().sync()

        mock_collect.assert_not_called()
        mock_list.assert_not_called()
        mock_handle.assert_not_called()
