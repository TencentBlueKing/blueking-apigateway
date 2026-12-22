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

import builtins
import json

import pytest
from ddf import G
from django.db import transaction

from apigateway.apps.mcp_server.constants import (
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum, GrantTypeEnum
from apigateway.apps.permission.models import (
    AppGatewayPermission,
    AppPermissionApply,
    AppPermissionRecord,
    AppResourcePermission,
)
from apigateway.biz.bk_itsm import (
    ITSM_PERMISSION_APPROVAL_HANDLER,
    ItsmApprovalOutcome,
    ItsmCallbackResultHandler,
    ItsmResolvedResult,
)
from apigateway.biz.bk_itsm.bk_itsm import ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY
from apigateway.biz.mcp_server import MCPServerHandler
from apigateway.biz.mcp_server.permission import MCP_SERVER_AUTO_APPROVE_HANDLER
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Release, ResourceVersion
from apigateway.utils.time import now_datetime

pytestmark = pytest.mark.django_db


class TestItsmCallbackResultHandler:
    def test_handle_gateway_callback_raise_when_callback_token_mismatch(self, fake_gateway):
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=1001,
            itsm_ticket_id="itsm-ticket-001",
            itsm_callback_token="cb-token-local",
        )

        with pytest.raises(Exception, match="invalid callback_token"):
            ItsmCallbackResultHandler().handle(
                ticket={
                    "id": "itsm-ticket-001",
                    "approve_result": True,
                    "form_data": {
                        "apply_record_id": apply.apply_record_id,
                        "grant_dimension": "gateway",
                    },
                },
                callback_token="cb-token-mismatch",
            )

    def test_handle_gateway_callback_raise_when_ticket_id_mismatch(self, fake_gateway):
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=1002,
            itsm_ticket_id="itsm-ticket-local",
            itsm_callback_token="cb-token-001",
        )

        with pytest.raises(Exception, match="ticket id mismatch"):
            ItsmCallbackResultHandler().handle(
                ticket={
                    "id": "itsm-ticket-callback",
                    "approve_result": True,
                    "form_data": {
                        "apply_record_id": apply.apply_record_id,
                        "grant_dimension": "gateway",
                    },
                },
                callback_token="cb-token-001",
            )

    def test_handle_gateway_callback_ignore_when_not_pending(self, mocker, fake_gateway):
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.APPROVED.value,
            apply_record_id=1003,
            itsm_ticket_id="itsm-ticket-003",
            itsm_callback_token="cb-token-003",
        )
        mock_get_manager = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.PermissionDimensionManager.get_manager")

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-ticket-003",
                "approve_result": True,
                "form_data": {
                    "apply_record_id": apply.apply_record_id,
                    "grant_dimension": "gateway",
                },
            },
            callback_token="cb-token-003",
        )

        apply.refresh_from_db()
        assert apply.status == ApplyStatusEnum.APPROVED.value
        mock_get_manager.assert_not_called()

    def test_handle_gateway_callback_approved_grant_type_apply(self, mocker, fake_gateway):
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            applied_time=now_datetime(),
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
        )
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
            itsm_ticket_id="itsm-ticket-004",
            itsm_callback_token="cb-token-004",
        )
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit", side_effect=lambda fn: fn())
        backfill_signature = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.signature")
        mock_apply_async = backfill_signature.return_value.apply_async

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-ticket-004",
                "approve_result": True,
                "form_data": {
                    "apply_record_id": record.id,
                    "grant_dimension": "gateway",
                },
            },
            callback_token="cb-token-004",
        )

        permission = AppGatewayPermission.objects.get(gateway=fake_gateway, bk_app_code=apply.bk_app_code)
        assert permission.grant_type == GrantTypeEnum.APPLY.value
        assert not AppPermissionApply.objects.filter(id=apply.id).exists()
        backfill_signature.assert_called_once_with(
            "apigateway.apps.permission.tasks.async_fill_gateway_or_resource_itsm_approver"
        )
        mock_apply_async.assert_called_once_with(
            kwargs={
                "grant_dimension": GrantDimensionEnum.API.value,
                "record_id": record.id,
                "ticket_id": "itsm-ticket-004",
            },
            ignore_result=True,
            retry=True,
            retry_policy=ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY,
        )

    def test_handle_mcp_callback_approved_updates_apply_and_sync_permissions(self, mocker, fake_gateway, fake_stage):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
            itsm_ticket_id="itsm-mcp-001",
            itsm_callback_token="cb-mcp-001",
        )

        mock_save_permission = mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.MCPServerAppPermission.objects.save_permission"
        )
        mock_sync_permissions = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.MCPServerHandler.sync_permissions")
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit", side_effect=lambda fn: fn())
        backfill_signature = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.signature")
        mock_apply_async = backfill_signature.return_value.apply_async

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-mcp-001",
                "approve_result": True,
                "form_data": {
                    "apply_record_id": apply.id,
                    "grant_dimension": "mcp_server",
                },
            },
            callback_token="cb-mcp-001",
        )

        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value
        assert apply.handled_by == ITSM_PERMISSION_APPROVAL_HANDLER
        assert apply.handled_time is not None
        mock_save_permission.assert_called_once_with(
            mcp_server_id=apply.mcp_server_id,
            bk_app_code=apply.bk_app_code,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
            expire_days=None,
        )
        mock_sync_permissions.assert_called_once_with(apply.mcp_server_id)
        backfill_signature.assert_called_once_with(
            "apigateway.apps.permission.tasks.async_fill_mcp_server_itsm_approver"
        )
        mock_apply_async.assert_called_once_with(
            kwargs={
                "apply_id": apply.id,
                "ticket_id": "itsm-mcp-001",
            },
            ignore_result=True,
            retry=True,
            retry_policy=ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY,
        )

    def test_handle_gateway_cancel_callback_marks_canceled(self, mocker, fake_gateway):
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
        )
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
            itsm_ticket_id="itsm-ticket-005",
            itsm_callback_token="cb-token-005",
        )
        mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator", return_value="operator"
        )
        mock_audit = mocker.patch("apigateway.biz.permission.manager.Auditor.record_permission_op_success")
        mock_get_manager = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.PermissionDimensionManager.get_manager")

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-ticket-005",
                "approve_result": False,
                "form_data": {"apply_record_id": record.id, "grant_dimension": "gateway"},
            },
            callback_token="cb-token-005",
        )

        apply.refresh_from_db()
        record.refresh_from_db()
        assert apply.status == ApplyStatusEnum.CANCELED.value
        assert record.status == ApplyStatusEnum.CANCELED.value
        assert record.handled_by == "operator"
        assert mock_audit.call_args.kwargs["username"] == "operator"
        mock_get_manager.assert_not_called()

    def test_handle_gateway_reject_callback_without_canceling_marker(self, mocker, fake_gateway):
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            applied_time=now_datetime(),
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
        )
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
            itsm_ticket_id="itsm-ticket-006",
            itsm_callback_token="cb-token-006",
        )
        mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator", return_value=""
        )
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit")

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-ticket-006",
                "approve_result": False,
                "form_data": {"apply_record_id": record.id, "grant_dimension": "gateway"},
            },
            callback_token="cb-token-006",
        )

        record.refresh_from_db()
        assert record.status == ApplyStatusEnum.REJECTED.value
        assert not AppPermissionApply.objects.filter(id=apply.id).exists()

    def test_handle_mcp_cancel_callback_marks_canceled(self, mocker, fake_gateway, fake_stage):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
            itsm_ticket_id="itsm-mcp-002",
            itsm_callback_token="cb-mcp-002",
        )
        mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator", return_value="operator"
        )
        mock_audit = mocker.patch(
            "apigateway.biz.mcp_server.permission.Auditor.record_mcp_server_permission_op_success"
        )
        mock_sync_permissions = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.MCPServerHandler.sync_permissions")

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-mcp-002",
                "approve_result": False,
                "form_data": {"apply_record_id": apply.id, "grant_dimension": "mcp_server"},
            },
            callback_token="cb-mcp-002",
        )

        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.CANCELED.value
        assert apply.handled_by == "operator"
        assert mock_audit.call_args.kwargs["username"] == "operator"
        mock_sync_permissions.assert_not_called()

    def test_handle_mcp_callback_backfills_empty_ticket_id(self, mocker, fake_gateway, fake_stage):
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=G(MCPServer, gateway=fake_gateway, stage=fake_stage),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
            itsm_ticket_id="",
            itsm_callback_token="cb-mcp-003",
        )
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.MCPServerAppPermission.objects.save_permission")
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.MCPServerHandler.sync_permissions")
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit")

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-mcp-003",
                "approve_result": True,
                "form_data": {"apply_record_id": apply.id, "grant_dimension": "mcp_server"},
            },
            callback_token="cb-mcp-003",
        )

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == "itsm-mcp-003"
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value

    def test_handle_mcp_callback_keeps_empty_ticket_id_when_token_mismatch(self, fake_gateway, fake_stage):
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=G(MCPServer, gateway=fake_gateway, stage=fake_stage),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
            itsm_ticket_id="",
            itsm_callback_token="cb-mcp-004",
        )

        with pytest.raises(Exception, match="invalid callback_token"):
            ItsmCallbackResultHandler().handle(
                ticket={
                    "id": "itsm-mcp-004",
                    "approve_result": True,
                    "form_data": {"apply_record_id": apply.id, "grant_dimension": "mcp_server"},
                },
                callback_token="cb-mcp-mismatch",
            )

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == ""
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.PENDING.value

    def test_handle_synced_result_settles_without_callback_token(self, mocker, fake_gateway):
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            applied_time=now_datetime(),
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
        )
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
            itsm_ticket_id="itsm-ticket-008",
            itsm_callback_token="",
        )
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit")

        ItsmCallbackResultHandler().handle_synced_result(
            is_mcp_server=False,
            apply_record_id=record.id,
            ticket_id="itsm-ticket-008",
            result=ItsmResolvedResult(ItsmApprovalOutcome.APPROVED),
        )

        record.refresh_from_db()
        assert record.status == ApplyStatusEnum.APPROVED.value
        assert AppGatewayPermission.objects.filter(gateway=fake_gateway, bk_app_code="test-app").exists()

    def test_handle_synced_result_validates_ticket_id(self, fake_gateway):
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="admin",
            _resource_ids="",
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=1009,
            itsm_ticket_id="itsm-ticket-local",
            itsm_callback_token="cb-token-009",
        )

        with pytest.raises(Exception, match="ticket id mismatch"):
            ItsmCallbackResultHandler().handle_synced_result(
                is_mcp_server=False,
                apply_record_id=1009,
                ticket_id="itsm-ticket-other",
                result=ItsmResolvedResult(ItsmApprovalOutcome.APPROVED),
            )

    def test_resolve_callback_result_skips_marker_when_approved(self, mocker):
        mock_get_operator = mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator"
        )

        assert ItsmCallbackResultHandler._resolve_callback_result(True, "itsm-ticket-007") == ItsmResolvedResult(
            ItsmApprovalOutcome.APPROVED
        )
        mock_get_operator.assert_not_called()

    def test_resolve_callback_result_maps_cancel_and_reject(self, mocker):
        mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator",
            return_value="operator",
        )
        assert ItsmCallbackResultHandler._resolve_callback_result(False, "itsm-ticket-010") == ItsmResolvedResult(
            ItsmApprovalOutcome.CANCELED,
            operated_by="operator",
        )

        mocker.patch(
            "apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator",
            return_value="",
        )
        assert ItsmCallbackResultHandler._resolve_callback_result(False, "itsm-ticket-011") == ItsmResolvedResult(
            ItsmApprovalOutcome.REJECTED
        )

    def test_enqueue_approver_backfill_task_skips_when_ticket_id_empty(self, mocker):
        mock_on_commit = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit")
        celery_task = mocker.Mock()

        ItsmCallbackResultHandler._enqueue_approver_backfill_task(
            celery_task,
            task_kwargs={"record_id": 1, "ticket_id": ""},
        )

        mock_on_commit.assert_not_called()
        celery_task.apply_async.assert_not_called()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("grant_dimension", ["gateway", "resource", "mcp_server"])
@pytest.mark.parametrize("outcome", ["commit", "rollback", "broker_failure"])
def test_callback_enqueues_only_after_commit(grant_dimension, outcome, fake_gateway, fake_stage, mocker):
    mocker.patch("apigateway.biz.bk_itsm.bk_itsm.ItsmPermissionApplyHelper.get_canceling_operator", return_value="")
    if grant_dimension != "mcp_server":
        db_grant_dimension = "api" if grant_dimension == "gateway" else "resource"
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app",
            grant_dimension=db_grant_dimension,
            status="pending",
        )
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app",
            grant_dimension=db_grant_dimension,
            status="pending",
            apply_record_id=record.id,
            itsm_ticket_id="ticket-001",
            itsm_callback_token="callback-token",
        )
        task_name = "apigateway.apps.permission.tasks.async_fill_gateway_or_resource_itsm_approver"
        kwargs = {"grant_dimension": db_grant_dimension, "record_id": record.id, "ticket_id": "ticket-001"}
        apply_record_id = record.id
    else:
        apply = G(
            MCPServerAppPermissionApply,
            mcp_server=G(MCPServer, gateway=fake_gateway, stage=fake_stage),
            status="pending",
            itsm_ticket_id="ticket-001",
            itsm_callback_token="callback-token",
        )
        record = apply
        task_name = "apigateway.apps.permission.tasks.async_fill_mcp_server_itsm_approver"
        kwargs = {"apply_id": apply.id, "ticket_id": "ticket-001"}
        apply_record_id = apply.id
    backfill_signature = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.signature")
    enqueue = backfill_signature.return_value.apply_async
    original_import = builtins.__import__

    def import_without_task_module(name, *args, **kwargs):
        if name == "apigateway.apps.permission.tasks":
            raise AssertionError("ITSM callbacks must enqueue by name without importing the worker task module")
        return original_import(name, *args, **kwargs)

    mocker.patch("builtins.__import__", side_effect=import_without_task_module)
    if outcome == "broker_failure":
        enqueue.side_effect = RuntimeError("broker unavailable")

    try:
        with transaction.atomic():
            ItsmCallbackResultHandler().handle(
                ticket={
                    "id": "ticket-001",
                    "approve_result": False,
                    "form_data": {"apply_record_id": apply_record_id, "grant_dimension": grant_dimension},
                },
                callback_token="callback-token",
            )
            backfill_signature.assert_called_once_with(task_name)
            enqueue.assert_not_called()
            if outcome == "rollback":
                raise RuntimeError("abort transaction")
    except RuntimeError as error:
        assert str(error) == "abort transaction"

    record.refresh_from_db()
    if outcome == "rollback":
        enqueue.assert_not_called()
        assert record.status == "pending"
        assert type(apply).objects.filter(id=apply.id).exists()
    else:
        enqueue.assert_called_once_with(
            kwargs=kwargs,
            ignore_result=True,
            retry=True,
            retry_policy=ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY,
        )
        assert record.status == "rejected"
        assert record.handled_by == ITSM_PERMISSION_APPROVAL_HANDLER
        if grant_dimension != "mcp_server":
            assert not AppPermissionApply.objects.filter(id=apply.id).exists()


def _create_mcp_release(gateway, stage, resources):
    data = [
        {
            "id": res.get("id", idx + 1),
            "name": res["name"],
            "kind": "standard",
            "contexts": {
                "resource_auth": {
                    "config": json.dumps(
                        {
                            "app_verified_required": res["app_verified_required"],
                            "auth_verified_required": True,
                        }
                    )
                }
            },
        }
        for idx, res in enumerate(resources)
    ]
    rv = G(ResourceVersion, gateway=gateway, _data=json.dumps(data))
    return G(Release, gateway=gateway, stage=stage, resource_version=rv)


class TestItsmMcpAutoApproveCallbackRecheck:
    def test_handle_mcp_auto_approve_callback_approved_passes_verified_resource_version(
        self, mocker, fake_gateway, fake_stage
    ):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save(update_fields=["status"])
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save(update_fields=["status"])

        release = _create_mcp_release(
            fake_gateway,
            fake_stage,
            [{"id": 11, "name": "tool_user", "app_verified_required": False}],
        )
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
            is_auto_approve=True,
            itsm_ticket_id="itsm-mcp-auto-001",
            itsm_callback_token="cb-mcp-auto-001",
        )

        spy_sync = mocker.spy(MCPServerHandler, "sync_permissions")
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit", side_effect=lambda fn: fn())
        backfill_signature = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.signature")

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-mcp-auto-001",
                "approve_result": True,
                "form_data": {"apply_record_id": apply.id, "grant_dimension": "mcp_server"},
            },
            callback_token="cb-mcp-auto-001",
        )

        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value
        assert apply.handled_by == ITSM_PERMISSION_APPROVAL_HANDLER
        assert MCPServerAppPermission.objects.filter(mcp_server=mcp_server, bk_app_code="test-app").exists()
        assert AppResourcePermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code=MCPServerHandler._virtual_app_code(mcp_server.id, "test-app"),
            resource_id=11,
        ).exists()
        spy_sync.assert_called_once_with(mcp_server.id, resource_version=release.resource_version)
        backfill_signature.return_value.apply_async.assert_called_once()

    @pytest.mark.parametrize(
        "mutation",
        ["switch_tools", "republish_same_resource", "disable_auto_approve", "deactivate_server"],
    )
    def test_handle_mcp_auto_approve_callback_rejects_when_eligibility_invalidated_and_is_idempotent(
        self, mocker, fake_gateway, fake_stage, mutation
    ):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save(update_fields=["status"])
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save(update_fields=["status"])

        release = _create_mcp_release(
            fake_gateway,
            fake_stage,
            [
                {"id": 11, "name": "tool_user", "app_verified_required": False},
                {"id": 12, "name": "tool_app", "app_verified_required": True},
            ],
        )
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
            is_auto_approve=True,
            itsm_ticket_id="itsm-mcp-auto-002",
            itsm_callback_token="cb-mcp-auto-002",
        )

        if mutation == "switch_tools":
            MCPServer.objects.filter(id=mcp_server.id).update(_resource_names="tool_app")
        elif mutation == "republish_same_resource":
            new_rv = G(
                ResourceVersion,
                gateway=fake_gateway,
                _data=json.dumps(
                    [
                        {
                            "id": 111,
                            "name": "tool_user",
                            "kind": "standard",
                            "contexts": {
                                "resource_auth": {
                                    "config": json.dumps(
                                        {"app_verified_required": True, "auth_verified_required": True}
                                    )
                                }
                            },
                        }
                    ]
                ),
            )
            Release.objects.filter(id=release.id).update(resource_version=new_rv)
        elif mutation == "disable_auto_approve":
            MCPServer.objects.filter(id=mcp_server.id).update(permission_auto_approve_enabled=False)
        elif mutation == "deactivate_server":
            MCPServer.objects.filter(id=mcp_server.id).update(status=MCPServerStatusEnum.INACTIVE.value)

        mock_audit = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.Auditor.record_mcp_server_permission_op_success")
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit", side_effect=lambda fn: fn())
        backfill_signature = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.signature")

        ticket = {
            "id": "itsm-mcp-auto-002",
            "approve_result": True,
            "form_data": {"apply_record_id": apply.id, "grant_dimension": "mcp_server"},
        }
        ItsmCallbackResultHandler().handle(ticket=ticket, callback_token="cb-mcp-auto-002")

        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.REJECTED.value
        assert apply.handled_by == MCP_SERVER_AUTO_APPROVE_HANDLER
        assert apply.handled_time is not None
        assert apply.comment
        assert not MCPServerAppPermission.objects.filter(mcp_server=mcp_server, bk_app_code="test-app").exists()
        assert not AppResourcePermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code=MCPServerHandler._virtual_app_code(mcp_server.id, "test-app"),
        ).exists()
        backfill_signature.assert_not_called()
        mock_audit.assert_called_once()

        # 重复回调幂等忽略
        ItsmCallbackResultHandler().handle(ticket=ticket, callback_token="cb-mcp-auto-002")
        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.REJECTED.value
        assert mock_audit.call_count == 1
        assert not MCPServerAppPermission.objects.filter(mcp_server=mcp_server, bk_app_code="test-app").exists()

    def test_handle_mcp_manual_callback_is_not_blocked_by_auto_approve_recheck(self, mocker, fake_gateway, fake_stage):
        _create_mcp_release(
            fake_gateway,
            fake_stage,
            [{"id": 21, "name": "tool_app", "app_verified_required": True}],
        )
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=False,
            permission_auto_approve_enabled=False,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_app",
        )
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="gw-admin",
            applied_time=now_datetime(),
            is_auto_approve=False,
            itsm_ticket_id="itsm-mcp-manual-001",
            itsm_callback_token="cb-mcp-manual-001",
        )
        mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit", side_effect=lambda fn: fn())
        backfill_signature = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.signature")

        ItsmCallbackResultHandler().handle(
            ticket={
                "id": "itsm-mcp-manual-001",
                "approve_result": True,
                "form_data": {"apply_record_id": apply.id, "grant_dimension": "mcp_server"},
            },
            callback_token="cb-mcp-manual-001",
        )

        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value
        assert MCPServerAppPermission.objects.filter(mcp_server=mcp_server, bk_app_code="test-app").exists()
        assert AppResourcePermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code=MCPServerHandler._virtual_app_code(mcp_server.id, "test-app"),
            resource_id=21,
        ).exists()
        backfill_signature.return_value.apply_async.assert_called_once()
