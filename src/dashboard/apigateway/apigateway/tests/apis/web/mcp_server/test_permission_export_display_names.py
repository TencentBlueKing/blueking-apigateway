import csv
from io import StringIO

import pytest
from django_dynamic_fixture import G

from apigateway.apis.web.mcp_server.permission_export_serializers import GatewayMCPServerAppPermissionExportOutputSLZ
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission, MCPServerAppPermissionApply


@pytest.fixture
def fake_mcp_server(fake_gateway, fake_stage):
    return G(MCPServer, gateway=fake_gateway, stage=fake_stage, name="output-server")


def test_export_reuses_apps_and_preserves_csv_order_and_operator_selection(
    request_view, fake_gateway, fake_stage, mocker, settings
):
    settings.ENABLE_MULTI_TENANT_MODE = True
    fake_gateway.tenant_mode = "single"
    fake_gateway.tenant_id = "tenant-1"
    fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
    tenant_query = mocker.patch(
        "apigateway.biz.permission.permission.get_app_tenant_info_cached", return_value=("single", "tenant-1")
    )
    user_query = mocker.patch(
        "apigateway.components.bkuser.query_display_names_cached",
        side_effect=lambda tenant, names: [
            {"bk_username": name, "display_name": f"{tenant}:{name}"} for name in names.split(",")
        ],
    )
    for name in ["b-server", "a-server"]:
        server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, name=name)
        G(MCPServerAppPermission, mcp_server=server, bk_app_code="app", grant_type="apply")
        G(
            MCPServerAppPermissionApply,
            mcp_server=server,
            bk_app_code="app",
            applied_by="applicant",
            handled_by="reviewer",
            status="approved",
            is_deleted=False,
        )
        G(
            MCPServerAppPermission,
            mcp_server=server,
            bk_app_code="grant",
            grant_type="grant",
            created_by="creator",
            updated_by="updater",
        )
        G(
            MCPServerAppPermission,
            mcp_server=server,
            bk_app_code="orphan",
            grant_type="apply",
            created_by="creator",
            updated_by="updater",
        )
    response = request_view(
        method="POST",
        view_name="mcp_server.gateway_app_permission.export",
        path_params={"gateway_id": fake_gateway.id},
        gateway=fake_gateway,
        data={"export_type": "all"},
        HTTP_USER_AGENT="Windows",
    )
    assert response.status_code == 200
    content = b"".join(response.streaming_content)
    assert content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(StringIO(content.decode("utf-8-sig"))))
    assert rows[0] == ["MCPServer名称", "蓝鲸应用ID", "申请人", "生效时间", "审批人/授权人", "授权类型"]
    assert [(row[0], row[1]) for row in rows[1:]] == [
        (server, app) for server in ["a-server", "b-server"] for app in ["app", "grant", "orphan"]
    ]
    for row in rows[1:]:
        assert row[2] == ("tenant-1:applicant" if row[1] == "app" else "tenant-1:updater")
        assert row[4] == ("tenant-1:reviewer" if row[1] == "app" else "tenant-1:creator")
    tenant_query.assert_called_once_with("app")
    user_query.assert_called_once_with("tenant-1", "applicant,creator,reviewer,updater")


@pytest.mark.parametrize("failure", ["tenant", "user", "missing"])
def test_export_falls_back_to_original_usernames(
    request_view, fake_gateway, fake_mcp_server, mocker, settings, failure
):
    settings.ENABLE_MULTI_TENANT_MODE = True
    fake_gateway.tenant_mode = "global"
    fake_gateway.tenant_id = ""
    fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
    mocker.patch(
        "apigateway.biz.permission.permission.get_app_tenant_info_cached",
        return_value=("single", "tenant-1"),
        side_effect=RuntimeError("unavailable") if failure == "tenant" else None,
    )
    mocker.patch(
        "apigateway.components.bkuser.query_display_names_cached",
        return_value=[],
        side_effect=RuntimeError("unavailable") if failure == "user" else None,
    )
    G(MCPServerAppPermission, mcp_server=fake_mcp_server, bk_app_code="app", grant_type="apply")
    G(
        MCPServerAppPermissionApply,
        mcp_server=fake_mcp_server,
        bk_app_code="app",
        applied_by="applicant",
        handled_by="reviewer",
        status="approved",
        is_deleted=False,
    )
    response = request_view(
        method="POST",
        view_name="mcp_server.gateway_app_permission.export",
        path_params={"gateway_id": fake_gateway.id},
        gateway=fake_gateway,
        data={"export_type": "all"},
    )
    assert response.status_code == 200
    rows = list(csv.reader(StringIO(b"".join(response.streaming_content).decode(response.charset))))
    assert rows[1][2] == "applicant"
    assert rows[1][4] == "reviewer"


@pytest.mark.parametrize("prepared", [True, False])
def test_export_output_only_consumes_prepared_data(fake_mcp_server, mocker, prepared):
    tenant_query = mocker.patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    user_query = mocker.patch("apigateway.components.bkuser.query_display_names_cached")
    permission = G(
        MCPServerAppPermission,
        mcp_server=fake_mcp_server,
        grant_type="grant",
        created_by="creator",
        updated_by="updater",
    )
    display_names = {permission.id: {"applied_by": "Updater", "handled_by": ["Creator"]}} if prepared else {}
    serializer = GatewayMCPServerAppPermissionExportOutputSLZ(
        permission, context={"permission_display_names": display_names}
    )
    assert serializer.Meta.ref_name == (
        "apigateway.apis.web.mcp_server.serializers.GatewayMCPServerAppPermissionExportOutputSLZ"
    )
    assert serializer.data["applied_by"] == ("Updater" if prepared else "updater")
    assert serializer.data["handled_by"] == ("Creator" if prepared else "creator")
    tenant_query.assert_not_called()
    user_query.assert_not_called()
