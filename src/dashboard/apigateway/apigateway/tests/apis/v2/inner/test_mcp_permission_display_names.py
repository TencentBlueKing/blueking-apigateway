from unittest.mock import MagicMock

import pytest
from django_dynamic_fixture import G

from apigateway.apis.v2.inner.serializers import (
    MCPServerAppPermissionRecordBaseSLZ,
    MCPServerAppPermissionRecordListOutputSLZ,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermissionApply


@pytest.fixture
def fake_mcp_server(fake_gateway, fake_stage):
    return G(MCPServer, gateway=fake_gateway, stage=fake_stage, name="output-server")


@pytest.mark.parametrize("route", ["list", "detail"])
@pytest.mark.parametrize(
    "enabled, app_tenant, failure, expected",
    [
        (True, ("single", "tenant-1"), None, "applicant"),
        (True, ("single", "tenant-2"), None, "tenant-2:applicant"),
        (True, ("global", ""), None, "system:applicant"),
        (True, ("single", "tenant-2"), "tenant", "applicant"),
        (True, ("single", "tenant-2"), "user", "applicant"),
        (False, ("single", "tenant-2"), None, "applicant"),
    ],
)
def test_list_and_detail_use_the_same_tenant_and_fallback_rules(
    request_view, fake_gateway, fake_stage, mocker, settings, route, enabled, app_tenant, failure, expected
):
    settings.ENABLE_MULTI_TENANT_MODE = enabled
    fake_gateway.tenant_mode = "single"
    fake_gateway.tenant_id = "tenant-1"
    fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
    server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, name="display-server", is_public=True, status=1)
    record = G(
        MCPServerAppPermissionApply,
        mcp_server=server,
        bk_app_code="app",
        applied_by="applicant",
        handled_by="reviewer",
        status="approved",
    )
    tenant_query = mocker.patch(
        "apigateway.biz.permission.permission.get_app_tenant_info_cached",
        return_value=app_tenant,
        side_effect=RuntimeError("unavailable") if failure == "tenant" else None,
    )
    user_query = mocker.patch(
        "apigateway.components.bkuser.query_display_names_cached",
        side_effect=RuntimeError("unavailable")
        if failure == "user"
        else lambda tenant, names: [
            {"bk_username": name, "display_name": f"{tenant}:{name}"} for name in names.split(",")
        ],
    )
    response = request_view(
        method="GET",
        view_name="openapi.v2.inner.mcp_server.permission."
        + ("apply-records" if route == "list" else "apply-record-detail"),
        path_params={} if route == "list" else {"record_id": record.id},
        data={"target_app_code": "app"},
        app=MagicMock(app_code="test"),
        HTTP_X_BK_TENANT_ID="tenant-1",
    )
    assert response.status_code == 200, response.json()
    data = response.json()["data"]
    result = (data[0] if route == "list" else data)["record"]
    assert result["applied_by"] == expected
    assert result["handled_by"] == (["tenant-1:reviewer"] if enabled and failure != "user" else ["reviewer"])
    if enabled:
        tenant_query.assert_called_once_with("app")
    else:
        tenant_query.assert_not_called()
        user_query.assert_not_called()


def test_list_reuses_apps_and_batches_pending_approvers(request_view, fake_gateway, fake_stage, mocker, settings):
    settings.ENABLE_MULTI_TENANT_MODE = True
    fake_gateway.tenant_mode = "global"
    fake_gateway.tenant_id = ""
    fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
    server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, name="batch-server", is_public=True, status=1)
    for _ in range(3):
        G(
            MCPServerAppPermissionApply,
            mcp_server=server,
            bk_app_code="app",
            applied_by="user-0",
            handled_by="",
            status="pending",
        )
    approvers = [f"user-{index}" for index in range(101)] + ["user-0"]
    mocker.patch(
        "apigateway.apps.rbac.models.GatewayMember.objects.build_gateway_approvers_map",
        return_value={fake_gateway.id: approvers},
    )
    tenant_query = mocker.patch(
        "apigateway.biz.permission.permission.get_app_tenant_info_cached", return_value=("global", "")
    )
    user_query = mocker.patch(
        "apigateway.components.bkuser.query_display_names_cached",
        side_effect=lambda tenant, names: [
            {"bk_username": name, "display_name": f"{tenant}:{name}"} for name in names.split(",")
        ],
    )
    response = request_view(
        method="GET",
        view_name="openapi.v2.inner.mcp_server.permission.apply-records",
        data={"target_app_code": "app"},
        app=MagicMock(app_code="test"),
        HTTP_X_BK_TENANT_ID="tenant-1",
    )
    assert response.status_code == 200, response.json()
    results = response.json()["data"]
    assert len(results) == 3
    assert all(item["record"]["applied_by"] == "user-0" for item in results)
    assert all(item["record"]["handled_by"] == [f"system:{name}" for name in approvers] for item in results)
    tenant_query.assert_called_once_with("app")
    assert [len(call.args[1].split(",")) for call in user_query.call_args_list] == [100, 1]
    assert all(call.args[0] == "system" for call in user_query.call_args_list)


@pytest.mark.parametrize("prepared", [True, False])
def test_nested_output_only_consumes_prepared_data(fake_mcp_server, mocker, prepared):
    tenant_query = mocker.patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    user_query = mocker.patch("apigateway.components.bkuser.query_display_names_cached")
    display_names = {1: {"applied_by": "Applicant", "handled_by": ["B", "A", "B"]}} if prepared else {}
    serializer = MCPServerAppPermissionRecordListOutputSLZ(
        {"mcp_server": fake_mcp_server, "record": {"id": 1, "applied_by": "applicant", "handled_by": ["b", "a", "b"]}},
        context={"permission_display_names": display_names},
    )
    record = serializer.fields["record"]
    assert isinstance(record, MCPServerAppPermissionRecordBaseSLZ)
    assert record.Meta.ref_name == ("apigateway.apis.v2.inner.serializers.MCPServerAppPermissionRecordBaseSLZ")
    assert serializer.data["record"]["applied_by"] == ("Applicant" if prepared else "applicant")
    assert serializer.data["record"]["handled_by"] == (["B", "A", "B"] if prepared else ["b", "a", "b"])
    tenant_query.assert_not_called()
    user_query.assert_not_called()
