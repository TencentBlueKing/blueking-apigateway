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
import json

import pytest
from ddf import G

from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum
from apigateway.apps.permission.models import AppGatewayPermission, AppPermissionRecord, AppResourcePermission
from apigateway.biz.bk_itsm import (
    ITSM_PERMISSION_APPROVAL_HANDLER,
    fill_gateway_or_resource_itsm_approver,
    fill_mcp_server_itsm_approver,
)
from apigateway.biz.bk_itsm.approver import _get_itsm_approver_for_backfill

pytestmark = pytest.mark.django_db


class TestFillItsmApprover:
    def test_get_itsm_approver_returns_structured_result(self, mocker):
        mocker.patch(
            "apigateway.biz.bk_itsm.approver.list_approval_tasks",
            return_value=mocker.Mock(get_actual_approver=mocker.Mock(return_value="admin")),
        )

        assert _get_itsm_approver_for_backfill("ticket-001") == "admin"

    def test_get_itsm_approver_returns_empty_when_ticket_has_no_approver(self, mocker):
        mocker.patch(
            "apigateway.biz.bk_itsm.approver.list_approval_tasks",
            return_value=mocker.Mock(get_actual_approver=mocker.Mock(return_value="")),
        )

        assert _get_itsm_approver_for_backfill("ticket-001") == ""

    def test_get_itsm_approver_raises_when_query_failed(self, mocker):
        mocker.patch("apigateway.biz.bk_itsm.approver.list_approval_tasks", side_effect=RuntimeError("remote error"))

        with pytest.raises(RuntimeError, match="remote error"):
            _get_itsm_approver_for_backfill("ticket-001")


@pytest.fixture
def actual_approver(mocker):
    return mocker.patch(
        "apigateway.biz.bk_itsm.approver.list_approval_tasks",
        return_value=mocker.Mock(get_actual_approver=mocker.Mock(return_value="admin")),
    )


@pytest.mark.parametrize("status", ApplyStatusEnum.get_values())
def test_gateway_backfill_respects_status_and_grant_scope(status, fake_gateway, unique_id, actual_approver):
    record = G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=unique_id,
        status=status,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
    )
    permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code=unique_id, handled_by="original")
    other_app = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code=f"{unique_id}-other", handled_by="original")
    other_gateway = G(
        AppGatewayPermission, gateway=G(type(fake_gateway)), bk_app_code=unique_id, handled_by="original"
    )

    fill_gateway_or_resource_itsm_approver(GrantDimensionEnum.API.value, record.id, "ticket-001")

    record.refresh_from_db()
    permission.refresh_from_db()
    assert record.handled_by == "admin"
    assert record.status == status
    assert permission.handled_by == ("admin" if status == ApplyStatusEnum.APPROVED.value else "original")
    for untouched in (other_app, other_gateway):
        untouched.refresh_from_db()
        assert untouched.handled_by == "original"
    actual_approver.assert_called_once_with("ticket-001", tenant_id="default")


@pytest.mark.parametrize(
    ("status", "approved_ids"),
    [("partial_approved", [1]), ("approved", [1]), ("rejected", []), ("approved", None)],
)
def test_resource_backfill_respects_approved_ids_and_grant_scope(
    status, approved_ids, fake_gateway, unique_id, actual_approver
):
    record = G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code=unique_id,
        status=status,
        handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
        _handled_resource_ids=json.dumps({"approved": approved_ids, "rejected": [2]}),
    )
    permission = G(
        AppResourcePermission, gateway=fake_gateway, bk_app_code=unique_id, resource_id=1, handled_by="original"
    )
    rejected = G(
        AppResourcePermission, gateway=fake_gateway, bk_app_code=unique_id, resource_id=2, handled_by="original"
    )
    other_app = G(
        AppResourcePermission,
        gateway=fake_gateway,
        bk_app_code=f"{unique_id}-other",
        resource_id=1,
        handled_by="original",
    )
    other_gateway = G(
        AppResourcePermission,
        gateway=G(type(fake_gateway)),
        bk_app_code=unique_id,
        resource_id=1,
        handled_by="original",
    )

    fill_gateway_or_resource_itsm_approver(GrantDimensionEnum.RESOURCE.value, record.id, "ticket-001")

    record.refresh_from_db()
    permission.refresh_from_db()
    assert record.handled_by == "admin"
    assert record.status == status
    assert permission.handled_by == ("admin" if approved_ids else "original")
    for untouched in (rejected, other_app, other_gateway):
        untouched.refresh_from_db()
        assert untouched.handled_by == "original"


@pytest.mark.parametrize("grant_dimension", ["api", "resource"])
def test_missing_permission_record_does_not_update_grants(grant_dimension, fake_gateway, unique_id, actual_approver):
    permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code=unique_id, handled_by="original")
    resource_permission = G(
        AppResourcePermission, gateway=fake_gateway, bk_app_code=unique_id, resource_id=1, handled_by="original"
    )

    fill_gateway_or_resource_itsm_approver(grant_dimension, 999999, "ticket-001")

    for untouched in (permission, resource_permission):
        untouched.refresh_from_db()
        assert untouched.handled_by == "original"


def test_unsupported_dimension_only_backfills_record(fake_gateway, unique_id, actual_approver):
    record = G(AppPermissionRecord, gateway=fake_gateway, bk_app_code=unique_id, status="approved", handled_by="itsm")
    permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code=unique_id, handled_by="original")

    fill_gateway_or_resource_itsm_approver("unsupported", record.id, "ticket-001")

    record.refresh_from_db()
    permission.refresh_from_db()
    assert record.handled_by == "admin"
    assert permission.handled_by == "original"


@pytest.mark.parametrize("status", ["approved", "rejected"])
def test_mcp_backfill_only_updates_target_handler(status, fake_gateway, fake_stage, actual_approver):
    server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
    apply = G(MCPServerAppPermissionApply, mcp_server=server, status=status, handled_by="itsm")
    other = G(MCPServerAppPermissionApply, mcp_server=server, handled_by="original")
    handled_time = apply.handled_time

    fill_mcp_server_itsm_approver(apply.id, "ticket-001")

    apply.refresh_from_db()
    other.refresh_from_db()
    assert apply.handled_by == "admin"
    assert apply.status == status
    assert apply.handled_time == handled_time
    assert other.handled_by == "original"
    actual_approver.assert_called_once_with("ticket-001", tenant_id="default")


def test_backfill_uses_gateway_tenant_in_multi_tenant_mode(
    settings, fake_gateway, fake_stage, mocker, actual_approver
):
    settings.ENABLE_MULTI_TENANT_MODE = True
    fake_gateway.tenant_mode = "single"
    fake_gateway.tenant_id = "tenant-1"
    fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])

    record = G(AppPermissionRecord, gateway=fake_gateway, bk_app_code="app", status="approved", handled_by="itsm")
    server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
    apply = G(MCPServerAppPermissionApply, mcp_server=server, status="approved", handled_by="itsm")

    fill_gateway_or_resource_itsm_approver(GrantDimensionEnum.API.value, record.id, "ticket-gw")
    fill_mcp_server_itsm_approver(apply.id, "ticket-mcp")

    assert actual_approver.call_args_list == [
        mocker.call("ticket-gw", tenant_id="tenant-1"),
        mocker.call("ticket-mcp", tenant_id="tenant-1"),
    ]


def test_missing_mcp_apply_does_not_update_other_applies(fake_gateway, fake_stage, actual_approver):
    apply = G(
        MCPServerAppPermissionApply,
        mcp_server=G(MCPServer, gateway=fake_gateway, stage=fake_stage),
        handled_by="original",
    )

    fill_mcp_server_itsm_approver(999999, "ticket-001")

    apply.refresh_from_db()
    assert apply.handled_by == "original"


@pytest.mark.parametrize("query_failed", [False, True])
def test_missing_approver_leaves_records_and_grants_unchanged(query_failed, fake_gateway, fake_stage, mocker):
    query = mocker.patch("apigateway.biz.bk_itsm.approver.list_approval_tasks")
    if query_failed:
        query.side_effect = RuntimeError("query or parse failed")
    else:
        query.return_value.get_actual_approver.return_value = ""
    record = G(AppPermissionRecord, gateway=fake_gateway, bk_app_code="app", handled_by="itsm", status="approved")
    permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="app", handled_by="original")
    apply = G(
        MCPServerAppPermissionApply,
        mcp_server=G(MCPServer, gateway=fake_gateway, stage=fake_stage),
        handled_by="itsm",
    )

    if query_failed:
        with pytest.raises(RuntimeError, match="query or parse failed"):
            fill_gateway_or_resource_itsm_approver("api", record.id, "ticket-001")
        with pytest.raises(RuntimeError, match="query or parse failed"):
            fill_mcp_server_itsm_approver(apply.id, "ticket-002")
    else:
        fill_gateway_or_resource_itsm_approver("api", record.id, "ticket-001")
        fill_mcp_server_itsm_approver(apply.id, "ticket-002")

    record.refresh_from_db()
    permission.refresh_from_db()
    apply.refresh_from_db()
    assert record.handled_by == "itsm"
    assert permission.handled_by == "original"
    assert apply.handled_by == "itsm"


def test_query_failure_recovers_on_subsequent_attempt(fake_gateway, fake_stage, mocker):
    ok_result = mocker.Mock(get_actual_approver=mocker.Mock(return_value="admin"))
    mocker.patch(
        "apigateway.biz.bk_itsm.approver.list_approval_tasks",
        side_effect=[RuntimeError("itsm timeout"), ok_result, RuntimeError("itsm timeout"), ok_result],
    )
    record = G(AppPermissionRecord, gateway=fake_gateway, bk_app_code="app", handled_by="itsm", status="approved")
    permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="app", handled_by="itsm")
    apply = G(
        MCPServerAppPermissionApply,
        mcp_server=G(MCPServer, gateway=fake_gateway, stage=fake_stage),
        status="approved",
        handled_by="itsm",
    )

    with pytest.raises(RuntimeError, match="itsm timeout"):
        fill_gateway_or_resource_itsm_approver("api", record.id, "ticket-001")
    fill_gateway_or_resource_itsm_approver("api", record.id, "ticket-001")

    with pytest.raises(RuntimeError, match="itsm timeout"):
        fill_mcp_server_itsm_approver(apply.id, "ticket-002")
    fill_mcp_server_itsm_approver(apply.id, "ticket-002")

    record.refresh_from_db()
    permission.refresh_from_db()
    apply.refresh_from_db()
    assert record.handled_by == "admin"
    assert permission.handled_by == "admin"
    assert apply.handled_by == "admin"
