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

from io import StringIO

import pytest
from ddf import G
from django.core.management import call_command
from django.core.management.base import CommandError

from apigateway.apps.mcp_server.constants import MCPServerAppPermissionApplyStatusEnum
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum
from apigateway.apps.permission.models import AppGatewayPermission, AppPermissionApply, AppPermissionRecord
from apigateway.biz.bk_itsm import ITSM_PERMISSION_APPROVAL_HANDLER, ItsmCallbackResultHandler
from apigateway.utils.time import now_datetime

pytestmark = pytest.mark.django_db

COMMAND_NAME = "backfill_itsm_approver"


@pytest.mark.parametrize("record_type", ["gateway", "mcp"])
def test_backfill_runs_without_celery_task_body(record_type, fake_gateway, fake_stage, unique_id, mocker):
    if record_type == "gateway":
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code=unique_id,
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.APPROVED.value,
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            itsm_ticket_id="ticket-001",
        )
        task_name = "async_fill_gateway_or_resource_itsm_approver"
    else:
        record = G(
            MCPServerAppPermissionApply,
            mcp_server=G(MCPServer, gateway=fake_gateway, stage=fake_stage),
            bk_app_code=unique_id,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            itsm_ticket_id="ticket-001",
        )
        task_name = "async_fill_mcp_server_itsm_approver"
    task_body = mocker.patch(
        f"apigateway.apps.permission.tasks.{task_name}.run", side_effect=RuntimeError("Celery entrypoint called")
    )
    mocker.patch(
        "apigateway.biz.bk_itsm.approver.list_approval_tasks",
        return_value=mocker.Mock(get_actual_approver=mocker.Mock(return_value="admin")),
    )

    output = StringIO()
    call_command(COMMAND_NAME, type=record_type, stdout=output, stderr=StringIO())

    record.refresh_from_db()
    assert record.handled_by == "admin"
    task_body.assert_not_called()
    assert f"{record_type}_success=1" in output.getvalue()


def test_dry_run_does_not_backfill(fake_gateway, unique_id, mocker):
    record = G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=unique_id,
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.APPROVED.value,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        itsm_ticket_id="ticket-001",
    )
    backfill = mocker.patch(
        "apigateway.apps.permission.management.commands.backfill_itsm_approver.fill_gateway_or_resource_itsm_approver"
    )

    output = StringIO()
    call_command(COMMAND_NAME, type="gateway", dry_run=True, stdout=output)

    assert f"gateway record_id={record.id}" in output.getvalue()
    assert (
        "mode=dry-run gateway_total=1 gateway_success=0 gateway_failed=0 "
        "mcp_total=0 mcp_success=0 mcp_failed=0" in output.getvalue()
    )
    backfill.assert_not_called()


def test_default_backfills_gateway_and_mcp(fake_gateway, fake_stage, unique_id, mocker):
    record = G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=unique_id,
        grant_dimension=GrantDimensionEnum.RESOURCE.value,
        status=ApplyStatusEnum.PARTIAL_APPROVED.value,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        itsm_ticket_id="ticket-gateway",
    )
    mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
    apply = G(
        MCPServerAppPermissionApply,
        mcp_server=mcp_server,
        bk_app_code=unique_id,
        status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
        is_deleted=False,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        itsm_ticket_id="ticket-mcp",
    )
    # already backfilled, should be skipped without --force
    G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=f"{unique_id}-done",
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.APPROVED.value,
        handled_by="admin",
        itsm_ticket_id="ticket-done",
    )
    # non-approved and soft-deleted records should be skipped without --force
    for non_approved_status in (
        ApplyStatusEnum.PENDING.value,
        ApplyStatusEnum.REJECTED.value,
        ApplyStatusEnum.CANCELED.value,
    ):
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code=f"{unique_id}-{non_approved_status}",
            grant_dimension=GrantDimensionEnum.API.value,
            status=non_approved_status,
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            itsm_ticket_id=f"ticket-gw-{non_approved_status}",
        )
    for non_approved_status in (
        MCPServerAppPermissionApplyStatusEnum.PENDING.value,
        MCPServerAppPermissionApplyStatusEnum.REJECTED.value,
        MCPServerAppPermissionApplyStatusEnum.CANCELED.value,
    ):
        G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code=f"{unique_id}-{non_approved_status}",
            status=non_approved_status,
            is_deleted=False,
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            itsm_ticket_id=f"ticket-mcp-{non_approved_status}",
        )
    G(
        MCPServerAppPermissionApply,
        mcp_server=mcp_server,
        bk_app_code=f"{unique_id}-deleted",
        status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
        is_deleted=True,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        itsm_ticket_id="ticket-mcp-deleted",
    )

    def _fill_gateway(grant_dimension, record_id, ticket_id):
        AppPermissionRecord.objects.filter(id=record_id).update(handled_by="admin")

    def _fill_mcp(apply_id, ticket_id):
        MCPServerAppPermissionApply.objects.filter(id=apply_id).update(handled_by="admin")

    gateway_backfill = mocker.patch(
        "apigateway.apps.permission.management.commands.backfill_itsm_approver.fill_gateway_or_resource_itsm_approver",
        side_effect=_fill_gateway,
    )
    mcp_backfill = mocker.patch(
        "apigateway.apps.permission.management.commands.backfill_itsm_approver.fill_mcp_server_itsm_approver",
        side_effect=_fill_mcp,
    )

    output = StringIO()
    call_command(COMMAND_NAME, stdout=output)

    assert (
        "mode=backfill gateway_total=1 gateway_success=1 gateway_failed=0 "
        "mcp_total=1 mcp_success=1 mcp_failed=0" in output.getvalue()
    )
    gateway_backfill.assert_called_once_with(record.grant_dimension, record.id, "ticket-gateway")
    mcp_backfill.assert_called_once_with(apply.id, "ticket-mcp")
    record.refresh_from_db()
    apply.refresh_from_db()
    assert record.handled_by == "admin"
    assert apply.handled_by == "admin"


def test_mcp_apply_id_only_backfills_mcp(fake_gateway, fake_stage, unique_id, mocker):
    G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=unique_id,
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.APPROVED.value,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        itsm_ticket_id="ticket-gateway",
    )
    mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
    apply = G(
        MCPServerAppPermissionApply,
        mcp_server=mcp_server,
        bk_app_code=unique_id,
        status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
        is_deleted=False,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        itsm_ticket_id="ticket-mcp",
    )

    gateway_backfill = mocker.patch(
        "apigateway.apps.permission.management.commands.backfill_itsm_approver.fill_gateway_or_resource_itsm_approver"
    )
    mcp_backfill = mocker.patch(
        "apigateway.apps.permission.management.commands.backfill_itsm_approver.fill_mcp_server_itsm_approver",
        side_effect=lambda apply_id, ticket_id: MCPServerAppPermissionApply.objects.filter(id=apply_id).update(
            handled_by="admin"
        ),
    )

    output = StringIO()
    call_command(COMMAND_NAME, mcp_apply_id=apply.id, stdout=output)

    assert (
        "mode=backfill gateway_total=0 gateway_success=0 gateway_failed=0 "
        "mcp_total=1 mcp_success=1 mcp_failed=0" in output.getvalue()
    )
    gateway_backfill.assert_not_called()
    mcp_backfill.assert_called_once_with(apply.id, "ticket-mcp")


def test_backfill_failure_is_counted_and_continues(fake_gateway, unique_id, mocker):
    record1 = G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=f"{unique_id}-1",
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.APPROVED.value,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        itsm_ticket_id="ticket-1",
    )
    record2 = G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=f"{unique_id}-2",
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.APPROVED.value,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        itsm_ticket_id="ticket-2",
    )

    def _side_effect(grant_dimension, record_id, ticket_id):
        if record_id == record1.id:
            raise RuntimeError("itsm down")
        AppPermissionRecord.objects.filter(id=record_id).update(handled_by="admin")

    backfill = mocker.patch(
        "apigateway.apps.permission.management.commands.backfill_itsm_approver.fill_gateway_or_resource_itsm_approver",
        side_effect=_side_effect,
    )

    output = StringIO()
    err = StringIO()
    with pytest.raises(CommandError, match="gateway_failed=1, mcp_failed=0"):
        call_command(COMMAND_NAME, type="gateway", stdout=output, stderr=err)

    assert (
        "mode=backfill gateway_total=2 gateway_success=1 gateway_failed=1 "
        "mcp_total=0 mcp_success=0 mcp_failed=0" in output.getvalue()
    )
    assert f"gateway backfill failed record_id={record1.id}" in err.getvalue()
    assert backfill.call_count == 2
    record2.refresh_from_db()
    assert record2.handled_by == "admin"


@pytest.mark.parametrize("record_type", ["gateway", "mcp"])
def test_force_limit_and_explicit_id_filters(record_type, fake_gateway, fake_stage, unique_id, mocker):
    if record_type == "gateway":
        model = AppPermissionRecord
        fields = {"gateway": fake_gateway, "grant_dimension": "api", "status": ApplyStatusEnum.APPROVED.value}
        id_option = "record_id"
        output_id = "record_id"
    else:
        model = MCPServerAppPermissionApply
        fields = {
            "mcp_server": G(MCPServer, gateway=fake_gateway, stage=fake_stage),
            "status": MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            "is_deleted": False,
        }
        id_option = "mcp_apply_id"
        output_id = "apply_id"
    completed = G(model, n=1, **fields, bk_app_code=unique_id, itsm_ticket_id="ticket-done", handled_by="admin")
    candidate = G(model, n=1, **fields, bk_app_code=unique_id, itsm_ticket_id="ticket-pending", handled_by="itsm")
    empty_ticket = G(model, n=1, **fields, bk_app_code=unique_id, itsm_ticket_id="", handled_by="itsm")
    query = mocker.patch("apigateway.biz.bk_itsm.approver.list_approval_tasks")

    output = StringIO()
    call_command(COMMAND_NAME, type=record_type, dry_run=True, limit=1, stdout=output)
    assert f"{output_id}={candidate.id}" in output.getvalue()
    assert f"{output_id}={completed.id}" not in output.getvalue()
    assert f"{output_id}={empty_ticket.id}" not in output.getvalue()

    output = StringIO()
    call_command(COMMAND_NAME, type=record_type, dry_run=True, force=True, limit=1, stdout=output)
    assert f"{output_id}={completed.id}" in output.getvalue()
    assert f"{output_id}={candidate.id}" not in output.getvalue()
    assert f"{record_type}_total=1" in output.getvalue()

    output = StringIO()
    call_command(COMMAND_NAME, dry_run=True, stdout=output, **{id_option: completed.id})
    assert f"{output_id}={completed.id}" in output.getvalue()
    assert f"{record_type}_total=1" in output.getvalue()

    output = StringIO()
    call_command(COMMAND_NAME, dry_run=True, stdout=output, **{id_option: empty_ticket.id})
    assert f"{record_type}_total=0" in output.getvalue()
    query.assert_not_called()


@pytest.mark.parametrize("query_failed", [False, True])
def test_unavailable_approver_is_counted_and_scan_continues(query_failed, fake_gateway, fake_stage, mocker):
    gateway_records = [
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            grant_dimension="api",
            status=ApplyStatusEnum.APPROVED.value,
            handled_by="itsm",
            itsm_ticket_id=ticket,
        )
        for ticket in ("ticket-unavailable", "ticket-ok")
    ]
    server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
    mcp_records = [
        G(
            MCPServerAppPermissionApply,
            mcp_server=server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
            handled_by="itsm",
            itsm_ticket_id=ticket,
        )
        for ticket in ("ticket-unavailable", "ticket-ok")
    ]

    def query(ticket_id, tenant_id="default"):
        if ticket_id == "ticket-unavailable":
            if query_failed:
                raise RuntimeError("ITSM unavailable")
            return mocker.Mock(get_actual_approver=mocker.Mock(return_value=""))
        return mocker.Mock(get_actual_approver=mocker.Mock(return_value="admin"))

    mocker.patch("apigateway.biz.bk_itsm.approver.list_approval_tasks", side_effect=query)
    output = StringIO()
    errors = StringIO()
    with pytest.raises(CommandError, match="gateway_failed=1, mcp_failed=1"):
        call_command(COMMAND_NAME, stdout=output, stderr=errors)

    assert (
        "mode=backfill gateway_total=2 gateway_success=1 gateway_failed=1 "
        "mcp_total=2 mcp_success=1 mcp_failed=1" in output.getvalue()
    )
    if query_failed:
        assert "err=ITSM unavailable" in errors.getvalue()
    else:
        assert "approver empty" in errors.getvalue()
    for records in (gateway_records, mcp_records):
        for record in records:
            record.refresh_from_db()
        assert records[0].handled_by == "itsm"
        assert records[1].handled_by == "admin"


def test_broker_failure_during_callback_is_recovered_by_command(fake_gateway, unique_id, mocker):
    record = G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=unique_id,
        applied_by="applicant",
        applied_time=now_datetime(),
        _resource_ids="",
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.PENDING.value,
        itsm_ticket_id="ticket-broker-gw",
    )
    G(
        AppPermissionApply,
        gateway=fake_gateway,
        bk_app_code=unique_id,
        applied_by="applicant",
        _resource_ids="",
        grant_dimension=GrantDimensionEnum.API.value,
        status=ApplyStatusEnum.PENDING.value,
        apply_record_id=record.id,
        itsm_ticket_id="ticket-broker-gw",
        itsm_callback_token="cb-gw",
    )

    mocker.patch("apigateway.biz.bk_itsm.bk_itsm.transaction.on_commit", side_effect=lambda fn: fn())
    backfill_sig = mocker.patch("apigateway.biz.bk_itsm.bk_itsm.signature")
    backfill_sig.return_value.apply_async.side_effect = RuntimeError("broker down")

    ItsmCallbackResultHandler().handle(
        ticket={
            "id": "ticket-broker-gw",
            "approve_result": True,
            "form_data": {"apply_record_id": record.id, "grant_dimension": "gateway"},
        },
        callback_token="cb-gw",
    )

    record.refresh_from_db()
    permission = AppGatewayPermission.objects.get(gateway=fake_gateway, bk_app_code=unique_id)
    assert record.handled_by == ITSM_PERMISSION_APPROVAL_HANDLER
    assert permission.handled_by == ITSM_PERMISSION_APPROVAL_HANDLER

    mocker.patch(
        "apigateway.biz.bk_itsm.approver.list_approval_tasks",
        return_value=mocker.Mock(get_actual_approver=mocker.Mock(return_value="real-approver")),
    )
    output = StringIO()
    call_command(COMMAND_NAME, type="gateway", stdout=output, stderr=StringIO())

    record.refresh_from_db()
    permission.refresh_from_db()
    assert record.handled_by == "real-approver"
    assert permission.handled_by == "real-approver"
    assert "gateway_total=1 gateway_success=1 gateway_failed=0" in output.getvalue()
