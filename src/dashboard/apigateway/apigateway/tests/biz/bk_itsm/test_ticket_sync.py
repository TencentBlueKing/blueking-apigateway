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
import json
from types import SimpleNamespace

import pytest
from ddf import G

from apigateway.apps.mcp_server.constants import (
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum, GrantTypeEnum
from apigateway.apps.permission.models import AppGatewayPermission, AppPermissionApply, AppPermissionRecord
from apigateway.biz.bk_itsm import (
    ITSM_PERMISSION_APPROVAL_HANDLER,
    ItsmApprovalOutcome,
    ItsmCallbackResultHandler,
    ItsmResolvedResult,
    ItsmTicketStatusSyncer,
)
from apigateway.biz.bk_itsm.bk_itsm import ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY
from apigateway.biz.bk_itsm.ticket_sync import ITSM_TICKET_SYNC_DAYS
from apigateway.biz.mcp_server.permission import MCP_SERVER_AUTO_APPROVE_HANDLER
from apigateway.components.bkitsm import SYSTEM_TICKET_LIST_MAX_PAGE_SIZE, ItsmTicket
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Release, ResourceVersion
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper
from apigateway.utils.time import now_datetime

pytestmark = pytest.mark.django_db

LIST_SYSTEM_TICKETS = "apigateway.biz.bk_itsm.ticket_sync.list_system_tickets"


@pytest.fixture
def itsm_ready(mocker):
    mocker.patch.object(ItsmPermissionApplyHelper, "is_ready", return_value=True)
    mocker.patch.object(
        ItsmPermissionApplyHelper,
        "config",
        new_callable=mocker.PropertyMock,
        return_value=SimpleNamespace(itsm_system_id="bk-apigateway", system_token="system-token"),
    )


@pytest.fixture
def backfill_signature(mocker):
    mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit", side_effect=lambda fn: fn())
    return mocker.patch("apigateway.biz.bk_itsm.bk_itsm.signature")


def _create_gateway_apply(gateway, ticket_id: str):
    record = G(
        AppPermissionRecord,
        gateway=gateway,
        bk_app_code="test-app",
        applied_by="admin",
        applied_time=now_datetime(),
        _resource_ids="",
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.PENDING.value,
    )
    apply = G(
        AppPermissionApply,
        gateway=gateway,
        bk_app_code="test-app",
        applied_by="admin",
        _resource_ids="",
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.PENDING.value,
        apply_record_id=record.id,
        itsm_ticket_id=ticket_id,
        itsm_callback_token="callback-token",
    )
    return record, apply


def _create_mcp_server_apply(gateway, stage, ticket_id: str):
    return G(
        MCPServerAppPermissionApply,
        bk_app_code="test-app",
        mcp_server=G(MCPServer, gateway=gateway, stage=stage),
        status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
        applied_by="admin",
        applied_time=now_datetime(),
        is_deleted=False,
        itsm_ticket_id=ticket_id,
        itsm_callback_token="callback-token",
    )


@pytest.mark.usefixtures("itsm_ready")
class TestItsmTicketStatusSyncerHandling:
    def test_approved_gateway_ticket_grants_permission(self, mocker, fake_gateway, backfill_signature):
        record, apply = _create_gateway_apply(fake_gateway, "ticket-001")
        mock_list = mocker.patch(
            LIST_SYSTEM_TICKETS,
            return_value=[ItsmTicket(id="ticket-001", status="finished", approve_result=True)],
        )

        ItsmTicketStatusSyncer().sync()

        mock_list.assert_called_once_with(
            system_id="bk-apigateway", ticket_ids=["ticket-001"], system_token="system-token"
        )
        record.refresh_from_db()
        assert record.status == ApplyStatusEnum.APPROVED.value
        permission = AppGatewayPermission.objects.get(gateway=fake_gateway, bk_app_code="test-app")
        assert permission.grant_type == GrantTypeEnum.APPLY.value
        assert not AppPermissionApply.objects.filter(id=apply.id).exists()
        backfill_signature.return_value.apply_async.assert_called_once_with(
            kwargs={
                "grant_dimension": GrantDimensionEnum.API.value,
                "record_id": record.id,
                "ticket_id": "ticket-001",
            },
            ignore_result=True,
            retry=True,
            retry_policy=ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY,
        )

    def test_approved_mcp_server_ticket_grants_permission(self, mocker, fake_gateway, fake_stage, backfill_signature):
        apply = _create_mcp_server_apply(fake_gateway, fake_stage, "ticket-002")
        mock_save_permission = mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.MCPServerAppPermission.objects.save_permission"
        )
        mock_sync_permissions = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.MCPServerHandler.sync_permissions")
        mocker.patch(
            LIST_SYSTEM_TICKETS,
            return_value=[ItsmTicket(id="ticket-002", status="finished", approve_result=True)],
        )

        ItsmTicketStatusSyncer().sync()

        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value
        mock_save_permission.assert_called_once_with(
            mcp_server_id=apply.mcp_server_id,
            bk_app_code=apply.bk_app_code,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
            expire_days=None,
        )
        mock_sync_permissions.assert_called_once_with(apply.mcp_server_id)
        backfill_signature.return_value.apply_async.assert_called_once_with(
            kwargs={"apply_id": apply.id, "ticket_id": "ticket-002"},
            ignore_result=True,
            retry=True,
            retry_policy=ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY,
        )

    def test_approved_auto_approve_mcp_server_ticket_passes_verified_resource_version(
        self, mocker, fake_gateway, fake_stage, backfill_signature
    ):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save(update_fields=["status"])
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save(update_fields=["status"])

        rv = G(
            ResourceVersion,
            gateway=fake_gateway,
            _data=json.dumps(
                [
                    {
                        "id": 31,
                        "name": "tool_user",
                        "kind": "standard",
                        "contexts": {
                            "resource_auth": {
                                "config": json.dumps({"app_verified_required": False, "auth_verified_required": True})
                            }
                        },
                    }
                ]
            ),
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="alice",
            applied_time=now_datetime(),
            is_deleted=False,
            is_auto_approve=True,
            itsm_ticket_id="ticket-auto-001",
            itsm_callback_token="callback-token",
        )
        mock_sync_permissions = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.MCPServerHandler.sync_permissions")
        mocker.patch(
            LIST_SYSTEM_TICKETS,
            return_value=[ItsmTicket(id="ticket-auto-001", status="finished", approve_result=True)],
        )

        ItsmTicketStatusSyncer().sync()

        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value
        assert MCPServerAppPermission.objects.filter(mcp_server=mcp_server, bk_app_code="test-app").exists()
        mock_sync_permissions.assert_called_once_with(mcp_server.id, resource_version=rv)
        backfill_signature.return_value.apply_async.assert_called_once()

    def test_approved_auto_approve_mcp_server_ticket_rejected_when_eligibility_invalidated(
        self, mocker, fake_gateway, fake_stage, backfill_signature
    ):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save(update_fields=["status"])
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save(update_fields=["status"])

        rv = G(
            ResourceVersion,
            gateway=fake_gateway,
            _data=json.dumps(
                [
                    {
                        "id": 32,
                        "name": "tool_app",
                        "kind": "standard",
                        "contexts": {
                            "resource_auth": {
                                "config": json.dumps({"app_verified_required": True, "auth_verified_required": True})
                            }
                        },
                    }
                ]
            ),
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=False,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_app",
        )
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="alice",
            applied_time=now_datetime(),
            is_deleted=False,
            is_auto_approve=True,
            itsm_ticket_id="ticket-auto-002",
            itsm_callback_token="callback-token",
        )
        mock_sync_permissions = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.MCPServerHandler.sync_permissions")
        mock_audit = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.Auditor.record_mcp_server_permission_op_success")
        mocker.patch(
            LIST_SYSTEM_TICKETS,
            return_value=[ItsmTicket(id="ticket-auto-002", status="finished", approve_result=True)],
        )

        ItsmTicketStatusSyncer().sync()

        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.REJECTED.value
        assert apply.handled_by == MCP_SERVER_AUTO_APPROVE_HANDLER
        assert apply.comment
        assert not MCPServerAppPermission.objects.filter(mcp_server=mcp_server, bk_app_code="test-app").exists()
        mock_sync_permissions.assert_not_called()
        backfill_signature.assert_not_called()
        mock_audit.assert_called_once()

    @pytest.mark.parametrize(
        "status, expected_status",
        [
            ("finished", ApplyStatusEnum.REJECTED.value),
            ("revoked", ApplyStatusEnum.CANCELED.value),
            ("terminated", ApplyStatusEnum.REJECTED.value),
        ],
    )
    def test_unapproved_ticket_result(self, mocker, fake_gateway, backfill_signature, status, expected_status):
        record, _ = _create_gateway_apply(fake_gateway, "ticket-003")
        mock_get_canceling_operator = mocker.patch.object(ItsmPermissionApplyHelper, "get_canceling_operator")
        mocker.patch("apigateway.biz.permission.manager.Auditor.record_permission_op_success")
        mocker.patch(
            LIST_SYSTEM_TICKETS,
            return_value=[ItsmTicket(id="ticket-003", status=status, approve_result=False)],
        )

        ItsmTicketStatusSyncer().sync()

        record.refresh_from_db()
        assert record.status == expected_status
        assert record.handled_by == ITSM_PERMISSION_APPROVAL_HANDLER
        mock_get_canceling_operator.assert_not_called()
        assert not AppGatewayPermission.objects.filter(gateway=fake_gateway, bk_app_code="test-app").exists()

    def test_skip_unfinished_ticket(self, mocker, fake_gateway):
        record, apply = _create_gateway_apply(fake_gateway, "ticket-004")
        mocker.patch(
            LIST_SYSTEM_TICKETS,
            return_value=[ItsmTicket(id="ticket-004", status="running", approve_result=False)],
        )

        ItsmTicketStatusSyncer().sync()

        record.refresh_from_db()
        apply.refresh_from_db()
        assert record.status == ApplyStatusEnum.PENDING.value
        assert apply.status == ApplyStatusEnum.PENDING.value

    def test_skip_finished_ticket_without_approve_result(self, mocker, fake_gateway):
        record, apply = _create_gateway_apply(fake_gateway, "ticket-008")
        mock_handle = mocker.patch.object(ItsmCallbackResultHandler, "handle_synced_result")
        mocker.patch(LIST_SYSTEM_TICKETS, return_value=[ItsmTicket(id="ticket-008", status="finished")])

        ItsmTicketStatusSyncer().sync()

        mock_handle.assert_not_called()
        record.refresh_from_db()
        apply.refresh_from_db()
        assert record.status == ApplyStatusEnum.PENDING.value
        assert apply.status == ApplyStatusEnum.PENDING.value

    def test_collect_pending_applies_within_window(self, mocker, fake_gateway, fake_stage):
        _, gateway_apply = _create_gateway_apply(fake_gateway, "ticket-005")
        _, expired_apply = _create_gateway_apply(fake_gateway, "ticket-006")
        AppPermissionApply.objects.filter(id=expired_apply.id).update(
            created_time=now_datetime() - datetime.timedelta(days=ITSM_TICKET_SYNC_DAYS + 1)
        )
        mcp_server_apply = _create_mcp_server_apply(fake_gateway, fake_stage, "ticket-007")
        mock_list = mocker.patch(LIST_SYSTEM_TICKETS, return_value=[])

        ItsmTicketStatusSyncer().sync()

        assert mock_list.call_args.kwargs["ticket_ids"] == ["ticket-005", "ticket-007"]
        since = now_datetime() - datetime.timedelta(days=ITSM_TICKET_SYNC_DAYS)
        assert ItsmTicketStatusSyncer._collect_pending_applies(since) == {
            "ticket-005": (False, gateway_apply.apply_record_id),
            "ticket-007": (True, mcp_server_apply.id),
        }


class TestItsmTicketStatusSyncerFlow:
    @pytest.fixture
    def mock_handle(self, mocker):
        return mocker.patch.object(ItsmCallbackResultHandler, "handle_synced_result")

    @staticmethod
    def _mock_pending_applies(mocker, count: int):
        pending_applies = {f"ticket-{i}": (False, i) for i in range(count)}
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
