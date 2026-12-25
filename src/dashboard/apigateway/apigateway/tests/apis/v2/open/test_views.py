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
import io
import json
import zipfile
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django_dynamic_fixture import G

import apigateway.apis.v2.open.serializers as open_serializers
import apigateway.apis.v2.open.views as open_views
from apigateway.apps.audit.constants import OpObjectTypeEnum
from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.label.models import APILabel, ResourceLabel
from apigateway.apps.mcp_server.constants import (
    UNCATEGORIZED_MCP_CATEGORY_NAME,
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerLeastPrivilegeEnum,
    MCPServerProtocolTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermissionApply, MCPServerCategory
from apigateway.apps.openapi.models import OpenAPIResourceSchema
from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.apps.skill.constants import SkillStatusEnum
from apigateway.apps.skill.models import SkillMetadata
from apigateway.biz.released_resource import ReleasedResourceData
from apigateway.biz.skill import (
    SKILL_BUNDLES_DIR,
    SKILL_PACKAGE_MAX_SIZE,
    SkillSyncStatusEnum,
    check_platform_bundles,
    save_platform_skills,
)
from apigateway.common.tenant.constants import TenantModeEnum
from apigateway.core.constants import GatewayKindEnum, GatewayStatusEnum, ResourceKindEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, Resource, Stage
from apigateway.tests.biz.skill.conftest import create_skill
from apigateway.tests.utils.testing import get_response_json


class TestGatewayListApi:
    def test_list(self, request_view, fake_gateway, mocker):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save(update_fields=["kind"])

        g1 = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, is_public=False)
        G(Release, gateway=g1)
        g2 = G(Gateway, status=GatewayStatusEnum.INACTIVE.value, is_public=True)
        G(Release, gateway=g2)

        _ = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, is_public=True)

        # released
        g4 = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, is_public=True)
        G(Release, gateway=g4)
        G(Release, gateway=fake_gateway)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.gateway.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]) == 2
        gateway = next(item for item in result["data"] if item["name"] == fake_gateway.name)
        assert gateway["kind"] == "ai"
        assert gateway["doc_maintainers"] == {
            "type": "user",
            "contacts": gateway["maintainers"],
            "service_account": {"name": "", "link": ""},
        }

    def test_list_filters_by_kind(self, request_view, fake_gateway):
        fake_gateway.kind = None
        fake_gateway.save(update_fields=["kind"])
        G(Release, gateway=fake_gateway)
        ai_gateway = G(
            Gateway,
            kind=GatewayKindEnum.AI.value,
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
        )
        G(Release, gateway=ai_gateway)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.gateway.list",
            app=mock.MagicMock(app_code="test"),
            data={"kind": "ai"},
        )

        assert resp.status_code == 200
        assert [item["name"] for item in resp.json()["data"]] == [ai_gateway.name]

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.gateway.list",
            app=mock.MagicMock(app_code="test"),
            data={"kind": "normal"},
        )

        assert resp.status_code == 200
        assert [(item["name"], item["kind"]) for item in resp.json()["data"]] == [(fake_gateway.name, "normal")]


class TestGatewayLookupApi:
    def test_lookup_by_ids_and_names(self, request_view, fake_gateway):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.is_public = True
        fake_gateway.save(update_fields=["status", "is_public"])
        G(Release, gateway=fake_gateway)

        another_gateway = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, is_public=True)
        G(Release, gateway=another_gateway)
        inactive_gateway = G(Gateway, status=GatewayStatusEnum.INACTIVE.value, is_public=True)
        G(Release, gateway=inactive_gateway)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.gateway.lookup",
            app=mock.MagicMock(app_code="test"),
            data={
                "ids": f"{fake_gateway.id},{inactive_gateway.id}",
                "names": f"{fake_gateway.name},{another_gateway.name}",
            },
        )

        assert resp.status_code == 200
        assert [(item["id"], item["name"]) for item in resp.json()["data"]] == [(fake_gateway.id, fake_gateway.name)]

    def test_lookup_rejects_missing_ids_and_names(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.gateway.lookup",
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 400


class TestGatewayRetrieveApi:
    def test_retrieve(self, request_to_view, request_factory, fake_gateway):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save(update_fields=["kind"])

        request = request_factory.get("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")
        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.retrieve",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert result["data"]["name"] == fake_gateway.name
        assert result["data"]["kind"] == "ai"


@pytest.fixture
def app_permissions(fake_gateway):
    """
    应用 test：fake_gateway 网关权限永久有效、other_gateway 网关权限已过期；
    fake_gateway r1、r2 资源权限永久有效、other_gateway r3 资源权限已过期
    应用 other：fake_gateway 网关权限、r1 资源权限
    """
    other_gateway = G(Gateway, is_public=True, tenant_mode="global")
    r1 = G(Resource, gateway=fake_gateway, name="r1")
    r2 = G(Resource, gateway=fake_gateway, name="r2")
    r3 = G(Resource, gateway=other_gateway, name="r3")
    expired = datetime(2020, 1, 1, tzinfo=ZoneInfo("UTC"))

    legacy_gateway_permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="test", expires=None)
    G(AppGatewayPermission, gateway=other_gateway, bk_app_code="test", expires=expired)
    G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="other", expires=None)
    legacy_resource_permission = G(
        AppResourcePermission, gateway=fake_gateway, resource_id=r1.id, bk_app_code="test", expires=None
    )
    G(AppResourcePermission, gateway=fake_gateway, resource_id=r2.id, bk_app_code="test", expires=None)
    G(AppResourcePermission, gateway=other_gateway, resource_id=r3.id, bk_app_code="test", expires=expired)
    G(AppResourcePermission, gateway=fake_gateway, resource_id=r1.id, bk_app_code="other", expires=None)

    # Seed historical rows without going through the current expiration write rule.
    with connection.cursor() as cursor:
        for permission in (legacy_gateway_permission, legacy_resource_permission):
            table = connection.ops.quote_name(permission._meta.db_table)
            cursor.execute(f"UPDATE {table} SET expires = NULL WHERE id = %s", [permission.pk])
    return other_gateway


class TestCurrentAppPermissionListApi:
    def test_list_gateway_dimension(self, request_view, fake_gateway, app_permissions):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.app.permissions.list",
            app=mock.MagicMock(app_code="test"),
            data={"grant_dimension": "gateway"},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 2
        results = {item["gateway_name"]: item for item in result["data"]["results"]}
        assert set(results) == {fake_gateway.name, app_permissions.name}
        assert results[fake_gateway.name]["bk_app_code"] == "test"
        assert results[fake_gateway.name]["resource_name"] == ""
        assert results[fake_gateway.name]["expires"] is None
        assert results[app_permissions.name]["expires"] is not None

    def test_list_resource_dimension(self, request_view, app_permissions):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.app.permissions.list",
            app=mock.MagicMock(app_code="test"),
            data={"grant_dimension": "resource"},
        )
        result = resp.json()

        assert resp.status_code == 200
        results = {item["resource_name"]: item for item in result["data"]["results"]}
        assert set(results) == {"r1", "r2", "r3"}
        assert results["r1"]["expires"] is None
        assert results["r2"]["expires"] is not None
        assert results["r3"]["expires"] is not None

    @pytest.mark.parametrize(
        "params, expected_resource_names",
        [
            ({"resource_name": "r2"}, ["r2"]),
            ({"gateway_name": "not-exist"}, []),
        ],
    )
    def test_list_filter(self, request_view, app_permissions, params, expected_resource_names):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.app.permissions.list",
            app=mock.MagicMock(app_code="test"),
            data={"grant_dimension": "resource", **params},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert [item["resource_name"] for item in result["data"]["results"]] == expected_resource_names

    def test_list_filter_by_gateway_name(self, request_view, app_permissions):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.app.permissions.list",
            app=mock.MagicMock(app_code="test"),
            data={"grant_dimension": "resource", "gateway_name": app_permissions.name},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert [item["resource_name"] for item in result["data"]["results"]] == ["r3"]

    def test_list_filter_by_tenant(self, mocker, request_view, fake_gateway, app_permissions):
        tenant_gateway = G(Gateway, is_public=True, tenant_mode="single", tenant_id="other-tenant")
        G(AppGatewayPermission, gateway=tenant_gateway, bk_app_code="test", expires=None)
        mocker.patch("apigateway.apis.v2.open.views.get_request_tenant_id", return_value="default")

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.app.permissions.list",
            app=mock.MagicMock(app_code="test"),
            data={"grant_dimension": "gateway"},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert {item["gateway_name"] for item in result["data"]["results"]} == {
            fake_gateway.name,
            app_permissions.name,
        }


class TestGatewayAppPermissionListApi:
    @pytest.mark.parametrize(
        "grant_dimension, expected_resource_names",
        [
            ("gateway", [""]),
            ("resource", ["r1"]),
        ],
    )
    def test_list(self, request_view, fake_gateway, app_permissions, grant_dimension, expected_resource_names):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.gateway.app.permissions.list",
            app=mock.MagicMock(app_code="test"),
            data={"target_app_code": "other", "grant_dimension": grant_dimension},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert [item["resource_name"] for item in result["data"]["results"]] == expected_resource_names
        assert {item["bk_app_code"] for item in result["data"]["results"]} == {"other"}
        assert {item["gateway_name"] for item in result["data"]["results"]} == {fake_gateway.name}


class TestMCPServerAppPermissionApplyCreateApi:
    def test_create_returns_approval_url(self, request_view, fake_gateway, settings):
        """测试创建 MCP Server 权限申请时返回 approval_url"""
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/{gateway_id}/mcp/permission?serverId={mcp_server_id}"
        )

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply",
            app=mock.MagicMock(app_code="test"),
            data={
                "bk_app_code": "test_app",
                "mcp_server_ids": [mcp_server.id],
                "reason": "test reason",
                "applied_by": "test_user",
            },
        )

        assert resp.status_code == 200
        result = resp.json()
        assert "data" in result
        assert len(result["data"]) > 0
        # 验证返回的数据包含 approval_url
        for item in result["data"]:
            assert "approval_url" in item
            assert f"/{fake_gateway.id}/mcp/permission?serverId={mcp_server.id}" in item["approval_url"]
        apply = MCPServerAppPermissionApply.objects.get(bk_app_code="test_app", mcp_server=mcp_server)
        assert not AuditEventLog.objects.filter(
            op_object_type=OpObjectTypeEnum.MCP_SERVER_PERMISSION.value,
            op_object=str(apply),
        ).exists()

    def test_create_does_not_record_audit_logs(self, request_view, fake_gateway):
        """测试批量申请 MCP Server 权限时，不记录申请单创建审计日志"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        same_gateway_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        another_gateway = G(Gateway, status=GatewayStatusEnum.ACTIVE.value)
        G(
            GatewayMember,
            gateway=another_gateway,
            username="another-admin",
            role=GatewayRoleEnum.ADMINISTRATOR.value,
        )
        another_stage = G(Stage, gateway=another_gateway, status=StageStatusEnum.ACTIVE.value)
        another_mcp_server = G(
            MCPServer,
            gateway=another_gateway,
            stage=another_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply",
            app=mock.MagicMock(app_code="test"),
            data={
                "bk_app_code": "test_app",
                "mcp_server_ids": [mcp_server.id, same_gateway_mcp_server.id, another_mcp_server.id],
                "reason": "test reason",
                "applied_by": "test_user",
            },
        )

        assert resp.status_code == 200
        applies = MCPServerAppPermissionApply.objects.filter(bk_app_code="test_app")
        assert applies.count() == 3
        assert not AuditEventLog.objects.filter(
            op_object_type=OpObjectTypeEnum.MCP_SERVER_PERMISSION.value,
            op_object__in=[str(apply) for apply in applies],
        ).exists()


class TestMCPServerAppPermissionRecordListApi:
    @pytest.mark.parametrize(
        "app_code, compat_enabled, legacy_response",
        [
            ("bk_aidev", True, True),
            ("bk_aidev", False, False),
            ("test", True, False),
            ("test", False, False),
            ("bk_aidev_test", True, False),
        ],
    )
    def test_list_response_contract(
        self, request_view, fake_gateway, settings, monkeypatch, app_code, compat_enabled, legacy_response
    ):
        settings.ENABLE_BK_AIDEV_MCP_APPLY_RECORDS_COMPAT = compat_enabled
        # 请求阶段应使用已初始化的 settings，不重新读取环境变量。
        monkeypatch.setenv("ENABLE_BK_AIDEV_MCP_APPLY_RECORDS_COMPAT", str(not compat_enabled))
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        first_server = G(MCPServer, gateway=fake_gateway, stage=stage)
        second_server = G(MCPServer, gateway=fake_gateway, stage=stage)
        G(
            MCPServerAppPermissionApply,
            bk_app_code="bk_aidev",
            mcp_server=first_server,
            applied_time=datetime(2025, 1, 1, tzinfo=ZoneInfo("UTC")),
        )
        latest_first_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="bk_aidev",
            mcp_server=first_server,
            applied_time=datetime(2025, 1, 3, tzinfo=ZoneInfo("UTC")),
        )
        second_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="bk_aidev",
            mcp_server=second_server,
            applied_time=datetime(2025, 1, 2, tzinfo=ZoneInfo("UTC")),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply-records.list",
            app=mock.MagicMock(app_code=app_code),
            data={"bk_app_code": "bk_aidev", "limit": 1, "offset": 1},
        )

        assert resp.status_code == 200
        data = resp.json()["data"]
        if legacy_response:
            assert isinstance(data, list)
            assert [item["id"] for item in data] == [latest_first_record.id, second_record.id]
        else:
            assert set(data) == {"count", "results"}
            assert data["count"] == 2
            assert [item["id"] for item in data["results"]] == [second_record.id]

    def test_list_returns_approval_url(self, request_view, fake_gateway, settings):
        """测试获取 MCP Server 权限申请记录时返回 approval_url"""
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/{gateway_id}/mcp/permission?serverId={mcp_server_id}"
        )

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test_app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="test_user",
            reason="test reason",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply-records.list",
            app=mock.MagicMock(app_code="test"),
            data={
                "bk_app_code": "test_app",
            },
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"]["count"] == 1
        assert len(result["data"]["results"]) > 0
        # 验证返回的数据包含 approval_url
        for item in result["data"]["results"]:
            assert "approval_url" in item
            assert f"/{fake_gateway.id}/mcp/permission?serverId={mcp_server.id}" in item["approval_url"]

    def test_list_returns_itsm_approval_url(self, request_view, fake_gateway, settings):
        """测试获取 MCP Server 权限申请记录时优先返回 ITSM 审批链接"""
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/{gateway_id}/mcp/permission?serverId={mcp_server_id}"
        )
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test_app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="test_user",
            reason="test reason",
            itsm_ticket_id="102025092210362600001802",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply-records.list",
            app=mock.MagicMock(app_code="test"),
            data={
                "bk_app_code": "test_app",
            },
        )

        assert resp.status_code == 200
        result = resp.json()
        assert (
            result["data"]["results"][0]["approval_url"] == "http://itsm.example.com/ticket/102025092210362600001802"
        )

    def test_list_paginates_after_selecting_latest_record_per_mcp_server(self, request_view, fake_gateway, settings):
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/{gateway_id}/mcp/permission?serverId={mcp_server_id}"
        )
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        first_mcp_server = G(MCPServer, gateway=fake_gateway, stage=stage)
        second_mcp_server = G(MCPServer, gateway=fake_gateway, stage=stage)
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test_app",
            mcp_server=first_mcp_server,
            applied_time=datetime(2025, 1, 1, tzinfo=ZoneInfo("UTC")),
        )
        latest_first_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test_app",
            mcp_server=first_mcp_server,
            applied_time=datetime(2025, 1, 3, tzinfo=ZoneInfo("UTC")),
        )
        second_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test_app",
            mcp_server=second_mcp_server,
            applied_time=datetime(2025, 1, 2, tzinfo=ZoneInfo("UTC")),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply-records.list",
            app=mock.MagicMock(app_code="test"),
            data={"bk_app_code": "test_app", "limit": 1, "offset": 1},
        )

        assert resp.status_code == 200
        result = resp.json()
        assert set(result["data"]) == {"count", "results"}
        assert result["data"]["count"] == 2
        assert len(result["data"]["results"]) == 1
        assert result["data"]["results"][0]["id"] == second_record.id
        assert latest_first_record.id != second_record.id

    def test_list_filters_by_status_of_latest_record(self, request_view, fake_gateway, settings):
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/{gateway_id}/mcp/permission?serverId={mcp_server_id}"
        )
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        reapplied_mcp_server = G(MCPServer, gateway=fake_gateway, stage=stage)
        pending_mcp_server = G(MCPServer, gateway=fake_gateway, stage=stage)
        # 先被驳回，重新申请后通过：当前状态为 approved
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test_app",
            mcp_server=reapplied_mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.REJECTED.value,
            applied_time=datetime(2025, 1, 1, tzinfo=ZoneInfo("UTC")),
        )
        approved_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test_app",
            mcp_server=reapplied_mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            applied_time=datetime(2025, 1, 3, tzinfo=ZoneInfo("UTC")),
        )
        pending_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test_app",
            mcp_server=pending_mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_time=datetime(2025, 1, 2, tzinfo=ZoneInfo("UTC")),
        )

        def list_record_ids(status):
            resp = request_view(
                method="GET",
                view_name="openapi.v2.open.mcp_server.app.permissions.apply-records.list",
                app=mock.MagicMock(app_code="test"),
                data={"bk_app_code": "test_app", "status": status},
            )
            assert resp.status_code == 200
            data = resp.json()["data"]
            assert data["count"] == len(data["results"])
            return [item["id"] for item in data["results"]]

        assert list_record_ids("approved") == [approved_record.id]
        assert list_record_ids("pending") == [pending_record.id]
        # 历史的驳回记录不是最新记录，不返回
        assert list_record_ids("rejected") == []
        assert list_record_ids("") == [approved_record.id, pending_record.id]

    def test_list_rejects_invalid_status(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply-records.list",
            app=mock.MagicMock(app_code="test"),
            data={"bk_app_code": "test_app", "status": "invalid"},
        )

        assert resp.status_code == 400


class TestMCPServerAppPermissionRecordLookupApi:
    def test_lookup_by_ids_and_app_code(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        first = G(MCPServerAppPermissionApply, bk_app_code="test_app", mcp_server=mcp_server)
        second = G(MCPServerAppPermissionApply, bk_app_code="test_app", mcp_server=mcp_server)
        other_app = G(MCPServerAppPermissionApply, bk_app_code="other_app", mcp_server=mcp_server)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply-records.lookup",
            app=mock.MagicMock(app_code="test"),
            data={"bk_app_code": "test_app", "ids": f"{first.id},{second.id},{other_app.id}"},
        )

        assert resp.status_code == 200
        assert {item["id"] for item in resp.json()["data"]} == {first.id, second.id}

    def test_lookup_rejects_missing_ids(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.app.permissions.apply-records.lookup",
            app=mock.MagicMock(app_code="test"),
            data={"bk_app_code": "test_app"},
        )

        assert resp.status_code == 400


@pytest.mark.parametrize(
    "view_name, method, data",
    [
        ("openapi.v2.open.tools.time.get_datetime", "GET", {}),
        ("openapi.v2.open.tools.time.get_current_unix_timestamp", "GET", {}),
        (
            "openapi.v2.open.tools.time.parse_datetime_str_to_timestamp",
            "POST",
            {"datetime": "2025-01-07 15:30:45"},
        ),
        (
            "openapi.v2.open.tools.log.query_by_request_id",
            "GET",
            {"request_id": "2ea4000d-5676-4ae7-a3b5-a07f3dc59a6e"},
        ),
    ],
)
@pytest.mark.parametrize("authenticated_user", [False, True], ids=["anonymous", "superuser"])
def test_tools_require_app(request_view, mocker, view_name, method, data, authenticated_user):
    search_logs = mocker.patch(
        "apigateway.apis.v2.open.views.LogHandler.search_logs_by_request_id", return_value=(0, [])
    )
    user_kwargs = {} if authenticated_user else {"user": AnonymousUser()}

    resp = request_view(method=method, view_name=view_name, data=data, **user_kwargs)

    assert resp.status_code in (401, 403)
    search_logs.assert_not_called()


class TestGetDatetimeApi:
    def test_get_datetime_with_default_timezone(self, request_view, settings):
        """测试使用默认时区获取当前时间"""
        settings.TIME_ZONE = "Asia/Shanghai"

        with mock.patch("apigateway.apis.v2.open.views.datetime") as mock_datetime:
            # Mock datetime.now to return a fixed time
            mock_now = datetime(2025, 1, 7, 15, 30, 45, tzinfo=ZoneInfo("Asia/Shanghai"))
            mock_datetime.now.return_value = mock_now
            # Keep the original strptime for other uses
            mock_datetime.strptime = datetime.strptime

            resp = request_view(
                method="GET",
                view_name="openapi.v2.open.tools.time.get_datetime",
                app=mock.MagicMock(app_code="test"),
                user=AnonymousUser(),
            )

            assert resp.status_code == 200
            result = resp.json()
            assert "data" in result
            assert "datetime" in result["data"]
            assert result["data"]["datetime"] == "2025-01-07 15:30:45"

    def test_get_datetime_with_custom_timezone(self, request_view):
        """测试使用自定义时区获取当前时间"""
        with mock.patch("apigateway.apis.v2.open.views.datetime") as mock_datetime:
            # Mock datetime.now to return a fixed time in UTC
            mock_now = datetime(2025, 1, 7, 10, 30, 45, tzinfo=ZoneInfo("UTC"))
            mock_datetime.now.return_value = mock_now
            mock_datetime.strptime = datetime.strptime

            resp = request_view(
                method="GET",
                view_name="openapi.v2.open.tools.time.get_datetime",
                app=mock.MagicMock(app_code="test"),
                user=AnonymousUser(),
                data={"tz_name": "UTC"},
            )

            assert resp.status_code == 200
            result = resp.json()
            assert "data" in result
            assert "datetime" in result["data"]
            assert result["data"]["datetime"] == "2025-01-07 10:30:45"

    def test_get_datetime_with_invalid_timezone(self, request_view):
        """测试使用无效时区时返回错误"""
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.tools.time.get_datetime",
            app=mock.MagicMock(app_code="test"),
            user=AnonymousUser(),
            data={"tz_name": "Invalid/Timezone"},
        )

        assert resp.status_code == 400
        result = resp.json()
        assert "error" in result or "message" in result


class TestGetCurrentUnixTimestampApi:
    def test_get_current_unix_timestamp(self, request_view):
        """测试获取当前Unix时间戳"""
        with mock.patch("apigateway.apis.v2.open.views.time.time") as mock_time:
            mock_time.return_value = 1704628245.123

            resp = request_view(
                method="GET",
                view_name="openapi.v2.open.tools.time.get_current_unix_timestamp",
                app=mock.MagicMock(app_code="test"),
                user=AnonymousUser(),
            )

            assert resp.status_code == 200
            result = resp.json()
            assert "data" in result
            assert "unix_timestamp" in result["data"]
            assert result["data"]["unix_timestamp"] == 1704628245

    def test_get_current_unix_timestamp_returns_integer(self, request_view):
        """测试返回的时间戳是整数类型"""
        with mock.patch("apigateway.apis.v2.open.views.time.time") as mock_time:
            mock_time.return_value = 1704628245.999

            resp = request_view(
                method="GET",
                view_name="openapi.v2.open.tools.time.get_current_unix_timestamp",
                app=mock.MagicMock(app_code="test"),
                user=AnonymousUser(),
            )

            assert resp.status_code == 200
            result = resp.json()
            assert isinstance(result["data"]["unix_timestamp"], int)
            assert result["data"]["unix_timestamp"] == 1704628245


class TestParseDatetimeStrToTimestampApi:
    def test_parse_datetime_with_default_format(self, request_view):
        """测试使用默认格式解析时间字符串"""
        with mock.patch("apigateway.apis.v2.open.views.time.mktime") as mock_mktime:
            mock_mktime.return_value = 1704628245.0

            resp = request_view(
                method="POST",
                view_name="openapi.v2.open.tools.time.parse_datetime_str_to_timestamp",
                app=mock.MagicMock(app_code="test"),
                user=AnonymousUser(),
                data={
                    "datetime": "2025-01-07 15:30:45",
                },
            )

            assert resp.status_code == 200
            result = resp.json()
            assert "data" in result
            assert "timestamp" in result["data"]
            assert result["data"]["timestamp"] == 1704628245

    def test_parse_datetime_with_custom_format(self, request_view):
        """测试使用自定义格式解析时间字符串"""
        with mock.patch("apigateway.apis.v2.open.views.time.mktime") as mock_mktime:
            mock_mktime.return_value = 1704628245.0

            resp = request_view(
                method="POST",
                view_name="openapi.v2.open.tools.time.parse_datetime_str_to_timestamp",
                app=mock.MagicMock(app_code="test"),
                user=AnonymousUser(),
                data={
                    "datetime": "2025/01/07 15:30:45",
                    "datetime_format": "%Y/%m/%d %H:%M:%S",
                },
            )

            assert resp.status_code == 200
            result = resp.json()
            assert "data" in result
            assert "timestamp" in result["data"]
            assert result["data"]["timestamp"] == 1704628245

    def test_parse_datetime_with_invalid_format(self, request_view):
        """测试时间字符串格式不匹配时返回错误"""
        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.tools.time.parse_datetime_str_to_timestamp",
            app=mock.MagicMock(app_code="test"),
            user=AnonymousUser(),
            data={
                "datetime": "2025-01-07 15:30:45",
                "datetime_format": "%Y/%m/%d",
            },
        )

        assert resp.status_code == 400
        result = resp.json()
        assert "error" in result or "message" in result

    def test_parse_datetime_with_invalid_string(self, request_view):
        """测试无效的时间字符串时返回错误"""
        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.tools.time.parse_datetime_str_to_timestamp",
            app=mock.MagicMock(app_code="test"),
            user=AnonymousUser(),
            data={
                "datetime": "invalid-datetime-string",
                "datetime_format": "%Y-%m-%d %H:%M:%S",
            },
        )

        assert resp.status_code == 400
        result = resp.json()
        assert "error" in result or "message" in result


class TestLogSearchByRequestIdApi:
    def test_search_logs_returns_log_fields(self, request_view):
        """测试根据 request_id 查询日志时，返回的日志字段正确（非全 null）"""
        fake_logs = [
            {
                "request_id": "2ea4000d-5676-4ae7-a3b5-a07f3dc59a6e",
                "stage": "prod",
                "resource_id": 1,
                "resource_name": "get_user",
                "app_code": "test-app",
                "client_ip": "127.0.0.1",
                "method": "GET",
                "http_host": "bkapi.example.com",
                "http_path": "/api/v1/users/",
                "params": "",
                "body": "",
                "backend_scheme": "http",
                "backend_method": "GET",
                "backend_host": "backend.example.com",
                "backend_path": "/users/",
                "response_body": '{"result": true}',
                "status": 200,
                "request_duration": 100,
                "backend_duration": 50,
                "llm_summary": {
                    "request_model": "",
                    "prompt_tokens": 107,
                    "completion_tokens": 1718,
                    "upstream_response_time": 11662,
                    "model": "deepseek-v4-flash",
                    "duration": 11662,
                },
                "code_name": "",
                "error": "",
                "response_desc": "",
                "timestamp": 1704628245,
            }
        ]
        with mock.patch(
            "apigateway.apis.v2.open.views.LogHandler.search_logs_by_request_id",
            return_value=(1, fake_logs),
        ):
            resp = request_view(
                method="GET",
                view_name="openapi.v2.open.tools.log.query_by_request_id",
                app=mock.MagicMock(app_code="test"),
                user=AnonymousUser(),
                data={"request_id": "2ea4000d-5676-4ae7-a3b5-a07f3dc59a6e"},
            )

        assert resp.status_code == 200
        result = resp.json()
        assert "data" in result
        logs = result["data"]
        assert len(logs) == 1
        assert logs[0]["request_id"] == "2ea4000d-5676-4ae7-a3b5-a07f3dc59a6e"
        assert logs[0]["status"] == 200
        assert logs[0]["method"] == "GET"
        assert logs[0]["client_ip"] == "127.0.0.1"
        assert logs[0]["llm_summary"] == fake_logs[0]["llm_summary"]

    def test_search_logs_empty_result(self, request_view):
        """测试没有日志时返回空列表"""
        with mock.patch(
            "apigateway.apis.v2.open.views.LogHandler.search_logs_by_request_id",
            return_value=(0, []),
        ):
            resp = request_view(
                method="GET",
                view_name="openapi.v2.open.tools.log.query_by_request_id",
                app=mock.MagicMock(app_code="test"),
                user=AnonymousUser(),
                data={"request_id": "00000000-0000-0000-0000-000000000000"},
            )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"] == []


class TestMCPServerListApiOAuth2:
    """测试 MCPServer 列表接口返回 oauth2_public_client_enabled 字段"""

    def test_list_returns_oauth2_public_client_enabled(self, request_view, fake_gateway, settings):
        """测试 MCPServer 列表接口正确返回 oauth2_public_client_enabled 字段"""
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
            oauth2_public_client_enabled=True,
            oauth2_personal_client_enabled=True,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        result = resp.json()
        mcp_data = next(
            (item for item in result["data"]["results"] if item["id"] == mcp_server.id),
            None,
        )
        assert mcp_data is not None
        assert mcp_data["oauth2_public_client_enabled"] is True
        assert mcp_data["oauth2_personal_client_enabled"] is True

    def test_list_returns_oauth2_disabled(self, request_view, fake_gateway, settings):
        """测试 MCPServer 列表接口返回 oauth2_public_client_enabled=False"""
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
            oauth2_public_client_enabled=False,
            oauth2_personal_client_enabled=False,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        result = resp.json()
        mcp_data = next(
            (item for item in result["data"]["results"] if item["id"] == mcp_server.id),
            None,
        )
        assert mcp_data is not None
        assert mcp_data["oauth2_public_client_enabled"] is False
        assert mcp_data["oauth2_personal_client_enabled"] is False
        assert mcp_data["detail_url"] in mcp_data["install"]["prompt"]
        assert "tools/list" not in mcp_data["install"]["prompt"]

    def test_install_matches_across_list_and_retrieve(self, request_view, fake_gateway, settings, mocker):
        settings.ENABLE_MULTI_TENANT_MODE = True
        fake_gateway.tenant_mode = TenantModeEnum.GLOBAL.value
        fake_gateway.save(update_fields=["tenant_mode"])
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
            oauth2_personal_client_enabled=True,
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels", return_value=([], {})
        )

        installs = []
        for prefix in ["openapi.v2.open", "openapi.v2.open.user"]:
            for action in ["list", "retrieve"]:
                resp = request_view(
                    method="GET",
                    view_name=f"{prefix}.mcp_server.{action}",
                    path_params={"mcp_server_id": server.id} if action == "retrieve" else {},
                    app=mock.MagicMock(app_code="test"),
                    HTTP_X_BK_TENANT_ID="tenant-a",
                )
                assert resp.status_code == 200
                data = resp.json()["data"]
                item = data["results"][0] if action == "list" else data
                assert item["id"] == server.id
                assert item["url"] in item["install"]["prompt"]
                installs.append(item["install"])

        install = installs[0]
        assert all(result == install for result in installs)
        assert install["headers"] == {"X-Bk-Tenant-Id": "tenant-a", "X-Bkapi-Allowed-Headers": "X-Bk-Tenant-Id"}
        assert "X-Bk-Tenant-Id in install.headers matches the target tenant" in install["prompt"]


class TestOAuthProtectedResourceApi:
    def test_get_oauth_protected_resource_success(self, request_view, settings):
        """测试成功获取 OAuth 保护资源元数据"""
        settings.BK_AUTH_SERVER_URL = "https://bkauth.example.com"
        resource_url = "https://api.example.com/resource"

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.well_known.oauth_protected_resource",
            data={"resource": resource_url},
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["resource"] == resource_url
        assert result["authorization_servers"] == ["https://bkauth.example.com"]
        assert result["bearer_methods_supported"] == ["header"]

    def test_get_oauth_protected_resource_returns_settings_auth_url(self, request_view, settings):
        """测试返回的 authorization_servers 使用 settings.BK_AUTH_SERVER_URL"""
        settings.BK_AUTH_SERVER_URL = "https://custom-auth.example.com"
        resource_url = "https://api.example.com/another-resource"

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.well_known.oauth_protected_resource",
            data={"resource": resource_url},
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["authorization_servers"] == ["https://custom-auth.example.com"]

    def test_get_oauth_protected_resource_missing_resource_param(self, request_view, settings):
        """测试缺少 resource 参数时返回错误"""
        settings.BK_AUTH_SERVER_URL = "https://bkauth.example.com"

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.well_known.oauth_protected_resource",
            data={},
        )

        assert resp.status_code == 400

    def test_get_oauth_protected_resource_empty_resource_param(self, request_view, settings):
        """测试 resource 参数为空时返回错误"""
        settings.BK_AUTH_SERVER_URL = "https://bkauth.example.com"

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.well_known.oauth_protected_resource",
            data={"resource": ""},
        )

        assert resp.status_code == 400


class TestMCPServerRetrieveApi:
    """测试 MCPServerRetrieveApi"""

    @pytest.mark.parametrize(
        ("view_name", "username"),
        [
            ("openapi.v2.open.mcp_server.retrieve", ""),
            ("openapi.v2.open.user.mcp_server.retrieve", "test_user"),
        ],
    )
    def test_retrieve_public_mcp_server(self, request_view, fake_gateway, mocker, view_name, username):
        """测试获取公开的 MCPServer 详情"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="test-mcp-server",
            title="Test MCP Server",
            description="Test Description",
            _labels="AI;工具",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="tool1",
        )

        resource = G(Resource, gateway=fake_gateway, name="tool1")
        label = G(APILabel, gateway=fake_gateway, name="标签1")
        G(ResourceLabel, resource=resource, api_label=label)
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.ReleasedResourceHandler."
            "get_public_standard_released_resource_data_list",
            return_value=[
                ReleasedResourceData(
                    id=resource.id,
                    name=resource.name,
                    method="GET",
                    path="/tool1/",
                    gateway_labels=[label.id],
                    contexts={"resource_auth": {"config": "{}"}},
                )
            ],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts_count_map",
            return_value={mcp_server.id: 0},
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts",
            return_value=[],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_user_custom_doc",
            return_value="",
        )

        resp = request_view(
            method="GET",
            view_name=view_name,
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username=username) if username else AnonymousUser(),
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"]["id"] == mcp_server.id
        assert result["data"]["name"] == "test-mcp-server"
        assert result["data"]["title"] == "Test MCP Server"
        assert result["data"]["labels"] == ["AI", "工具"]
        assert result["data"]["tools"][0]["labels"] == [{"id": label.id, "name": "标签1"}]
        assert result["data"]["is_public"] is True
        assert ("guideline" in result["data"]) is bool(username)
        assert result["data"]["install"]["headers"] == {}
        assert "tools" in result["data"]
        assert "maintainers" in result["data"]
        assert "oauth2_public_client_enabled" in result["data"]

    def test_retrieve_returns_tool_name_with_rename(self, request_view, fake_gateway, mocker):
        """测试 MCPServer 详情接口返回 tool_name（重命名后的名称）"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        # 创建带重命名的 MCPServer: resource_name=original_tool, tool_name=renamed_tool
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="mcp-server-with-rename",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="original_tool@renamed_tool",  # 使用 @ 作为分隔符
        )

        # 创建一个模拟的 Resource 对象
        mock_resource = mock.MagicMock()
        mock_resource.id = 1
        mock_resource.name = "original_tool"
        mock_resource.description = "Test tool description"
        mock_resource.method = "GET"
        mock_resource.path = "/api/test"
        mock_resource.verified_user_required = False
        mock_resource.verified_app_required = True
        mock_resource.resource_perm_required = False
        mock_resource.allow_apply_permission = True

        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([mock_resource], {1: [{"id": 2, "name": "label1"}]}),
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts_count_map",
            return_value={mcp_server.id: 0},
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts",
            return_value=[],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_user_custom_doc",
            return_value="",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )

        assert resp.status_code == 200
        result = resp.json()

        # 验证 tools 列表包含 tool_name 字段
        assert "tools" in result["data"]
        assert len(result["data"]["tools"]) == 1

        tool_data = result["data"]["tools"][0]
        assert tool_data["name"] == "original_tool"  # 原始资源名
        assert tool_data["tool_name"] == "renamed_tool"  # 重命名后的名称

    def test_retrieve_returns_oauth2_public_client_enabled_true(self, request_view, fake_gateway, mocker):
        """测试 MCPServer 详情接口返回 oauth2_public_client_enabled=True"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="oauth2-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            oauth2_public_client_enabled=True,
            oauth2_personal_client_enabled=True,
        )

        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts_count_map",
            return_value={mcp_server.id: 0},
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts",
            return_value=[],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_user_custom_doc",
            return_value="",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"]["oauth2_public_client_enabled"] is True
        assert result["data"]["oauth2_personal_client_enabled"] is True

    def test_retrieve_returns_oauth2_public_client_enabled_false(self, request_view, fake_gateway, mocker):
        """测试 MCPServer 详情接口返回 oauth2_public_client_enabled=False"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="no-oauth2-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            oauth2_public_client_enabled=False,
            oauth2_personal_client_enabled=False,
        )

        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts_count_map",
            return_value={mcp_server.id: 0},
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts",
            return_value=[],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_user_custom_doc",
            return_value="",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"]["oauth2_public_client_enabled"] is False
        assert result["data"]["oauth2_personal_client_enabled"] is False

    def test_retrieve_private_mcp_server_by_maintainer(self, request_view, fake_gateway, mocker):
        """测试网关维护者获取私有的 MCPServer 详情"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        GatewayMember.objects.filter(gateway=fake_gateway).update(username="test_user")

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="private-mcp-server",
            is_public=False,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        # Mock MCPServerHandler 方法
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts_count_map",
            return_value={mcp_server.id: 0},
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_prompts",
            return_value=[],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_user_custom_doc",
            return_value="",
        )

        # 应用态路径即使带有管理员身份，也只能查询公开的 MCP Server。
        app_resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )
        assert app_resp.status_code == 404

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.user.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),  # 用户是维护者
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"]["id"] == mcp_server.id
        assert result["data"]["is_public"] is False
        assert result["data"]["guideline"]
        assert f"/{fake_gateway.id}/mcp/detail/{mcp_server.id}" in result["data"]["install"]["prompt"]

    def test_retrieve_private_mcp_server_by_non_maintainer(self, request_view, fake_gateway, mocker):
        """测试非维护者无法获取私有的 MCPServer 详情"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="private-mcp-server",
            is_public=False,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.user.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="other_user"),  # 用户不是维护者
        )

        assert resp.status_code == 404

    def test_retrieve_inactive_mcp_server(self, request_view, fake_gateway, mocker):
        """测试获取未启用的 MCPServer 返回 404"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            is_public=True,
            status=MCPServerStatusEnum.INACTIVE.value,  # 未启用
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )

        assert resp.status_code == 404

    def test_retrieve_mcp_server_with_inactive_gateway(self, request_view, fake_gateway, mocker):
        """测试获取所属网关未启用的 MCPServer 返回 404"""
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value  # 网关未启用
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )

        assert resp.status_code == 404

    def test_retrieve_mcp_server_with_inactive_stage(self, request_view, fake_gateway, mocker):
        """测试获取所属环境未启用的 MCPServer 返回 404"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.INACTIVE.value)  # 环境未启用
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )

        assert resp.status_code == 404

    def test_retrieve_returns_categories(self, request_view, fake_gateway, mocker):
        """测试 MCPServer 详情接口返回分类信息"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="category-retrieve-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        cat1, _ = MCPServerCategory.objects.get_or_create(
            name="Official", defaults={"display_name": "官方资源", "is_active": True}
        )
        cat2, _ = MCPServerCategory.objects.get_or_create(
            name="Monitoring", defaults={"display_name": "监控告警", "is_active": True}
        )
        mcp_server.categories.set([cat1, cat2])

        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.MCPServerHandler.get_prompts_count_map",
            return_value={mcp_server.id: 0},
        )
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.MCPServerHandler.get_prompts",
            return_value=[],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.MCPServerHandler.get_user_custom_doc",
            return_value="",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )

        assert resp.status_code == 200
        result = resp.json()
        assert "categories" in result["data"]
        category_names = {c["name"] for c in result["data"]["categories"]}
        assert "Official" in category_names
        assert "Monitoring" in category_names
        for cat in result["data"]["categories"]:
            assert "name" in cat
            assert "display_name" in cat

    def test_retrieve_returns_tool_schema(self, request_view, fake_gateway, mocker):
        """测试 MCPServer 详情接口返回工具的 schema 信息"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="schema-retrieve-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="tool1",
        )

        tool_resource = mock.MagicMock()
        tool_resource.id = 101
        tool_resource.name = "tool1"
        tool_resource.description = "Tool 1 Description"
        tool_resource.method = "POST"
        tool_resource.path = "/api/v1/tool1/"
        tool_resource.verified_user_required = False
        tool_resource.verified_app_required = True
        tool_resource.resource_perm_required = True
        tool_resource.allow_apply_permission = True

        fake_schema = {
            "requestBody": {
                "content": {
                    "application/json": {"schema": {"type": "object", "properties": {"name": {"type": "string"}}}}
                }
            }
        }

        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([tool_resource], {101: [{"id": 2, "name": "label1"}]}),
        )
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.MCPServerHandler.get_prompts_count_map",
            return_value={mcp_server.id: 0},
        )
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.MCPServerHandler.get_prompts",
            return_value=[],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.MCPServerHandler.get_user_custom_doc",
            return_value="",
        )
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.get_resource_id_to_schema_by_resource_version",
            return_value={101: fake_schema},
        )
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.Release.objects.filter",
            return_value=mock.MagicMock(first=mock.MagicMock(return_value=mock.MagicMock(resource_version_id=1))),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
            app=mock.MagicMock(app_code="test"),
            user=mock.MagicMock(username="test_user"),
        )

        assert resp.status_code == 200
        result = resp.json()
        assert len(result["data"]["tools"]) == 1
        tool = result["data"]["tools"][0]
        assert tool["name"] == "tool1"
        assert "schema" in tool
        assert tool["schema"]["requestBody"]["content"]["application/json"]["schema"]["type"] == "object"


class TestGatewayListApiKeyword:
    def test_list_with_keyword_matches_description(self, request_view, fake_gateway):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.is_public = True
        fake_gateway.description = "蓝鲸网关"
        fake_gateway.save()
        G(Release, gateway=fake_gateway)

        g2 = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, is_public=True, description="其他网关")
        G(Release, gateway=g2)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.gateway.list",
            app=mock.MagicMock(app_code="test"),
            data={"keyword": "蓝鲸"},
        )
        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]) == 1
        assert result["data"][0]["name"] == fake_gateway.name

    def test_list_with_keyword_matches_name(self, request_view, fake_gateway):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.is_public = True
        fake_gateway.save()
        G(Release, gateway=fake_gateway)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.gateway.list",
            app=mock.MagicMock(app_code="test"),
            data={"keyword": fake_gateway.name[:4]},
        )
        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]) >= 1


class TestGatewayResourceDetailApi:
    def test_retrieve_returns_resource_kind(self, mocker, request_to_view, request_factory, fake_gateway):
        resource_data = ReleasedResourceData(
            id=1,
            name="chat_completions",
            method="POST",
            path="/chat/completions",
            is_public=True,
            kind=ResourceKindEnum.AI.value,
            contexts={
                "resource_auth": {
                    "config": json.dumps(
                        {
                            "oauth2_public_client_enabled": True,
                            "oauth2_personal_client_enabled": False,
                        }
                    )
                }
            },
        )
        mocker.patch(
            "apigateway.apis.v2.open.views.Release.objects.get_released_resource_version_id",
            return_value=1,
        )
        mocker.patch(
            "apigateway.apis.v2.open.views.ReleasedResourceDocHandler.get_released_resource_doc_data",
            return_value=(resource_data, None),
        )
        mocker.patch("apigateway.apis.v2.open.views.get_resource_schema", return_value={})

        request = request_factory.get("", data={"stage_name": "prod"})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")
        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.detail",
            path_params={"gateway_name": fake_gateway.name, "resource_name": resource_data.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert result["data"]["kind"] == ResourceKindEnum.AI.value
        assert result["data"]["doc"] is None
        assert result["data"]["auth_config"]["oauth2_public_client_enabled"] is True
        assert result["data"]["auth_config"]["oauth2_personal_client_enabled"] is False


class TestGatewayReleasedResourceListApi:
    def test_list_by_stage(self, settings, mocker, request_to_view, request_factory, fake_gateway):
        settings.API_RESOURCE_URL_TMPL = "http://bkapi.example.com/{resource_path}"

        mocked_resources = [
            {
                "id": 1,
                "name": "test",
                "description": "test",
                "method": "GET",
                "path": "/test/",
                "kind": ResourceKindEnum.AI.value,
                "match_subpath": False,
                "enable_websocket": False,
                "app_verified_required": True,
                "resource_perm_required": True,
                "user_verified_required": True,
                "oauth2_public_client_enabled": True,
                "oauth2_personal_client_enabled": False,
            }
        ]
        get_released_public_resources_mock = mocker.patch(
            "apigateway.apis.v2.open.views.ResourceVersionHandler.get_released_public_resources",
            return_value=mocked_resources,
        )

        request = request_factory.get("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")
        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.released_resources.list",
            path_params={"gateway_name": fake_gateway.name, "stage_name": "prod"},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert set(result["data"]) == {"count", "results"}
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["name"] == "test"
        assert result["data"]["results"][0]["kind"] == ResourceKindEnum.AI.value
        assert result["data"]["results"][0]["oauth2_public_client_enabled"] is True
        assert result["data"]["results"][0]["oauth2_personal_client_enabled"] is False
        get_released_public_resources_mock.assert_called_once_with(fake_gateway.id, stage_name="prod")

    def test_list_supports_limit_offset_pagination(
        self, settings, mocker, request_to_view, request_factory, fake_gateway
    ):
        settings.API_RESOURCE_URL_TMPL = "http://bkapi.example.com/{resource_path}"
        resources = [
            {
                "id": resource_id,
                "name": f"resource-{resource_id}",
                "description": "test",
                "method": "GET",
                "path": f"/resource-{resource_id}/",
                "kind": ResourceKindEnum.STANDARD.value,
                "match_subpath": False,
                "enable_websocket": False,
                "app_verified_required": True,
                "resource_perm_required": True,
                "user_verified_required": True,
                "oauth2_public_client_enabled": False,
                "oauth2_personal_client_enabled": False,
            }
            for resource_id in (1, 2)
        ]
        mocker.patch(
            "apigateway.apis.v2.open.views.ResourceVersionHandler.get_released_public_resources",
            return_value=resources,
        )

        request = request_factory.get("", data={"limit": 1, "offset": 1})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")
        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.released_resources.list",
            path_params={"gateway_name": fake_gateway.name, "stage_name": "prod"},
        )

        result = get_response_json(response)
        assert response.status_code == 200
        assert result["data"]["count"] == 2
        assert [item["id"] for item in result["data"]["results"]] == [2]


class TestGatewayReleasedResourceRetrieveApi:
    def test_retrieve(
        self, mocker, request_to_view, request_factory, fake_gateway, fake_stage, fake_released_resource
    ):
        fake_released_resource.data = {
            **fake_released_resource.data,
            "is_public": True,
            "method": "POST",
            "kind": ResourceKindEnum.AI.value,
        }
        fake_released_resource.save()
        get_resource_schema_mock = mocker.patch(
            "apigateway.apis.v2.open.views.get_resource_schema",
            return_value={"parameters": []},
        )

        request = request_factory.get("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")
        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.released_resources.retrieve",
            path_params={
                "gateway_name": fake_gateway.name,
                "stage_name": fake_stage.name,
                "resource_name": fake_released_resource.resource_name,
            },
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert result["data"]["name"] == fake_released_resource.resource_name
        assert result["data"]["kind"] == ResourceKindEnum.AI.value
        assert result["data"]["schema"] == {"parameters": []}
        get_resource_schema_mock.assert_called_once_with(
            fake_released_resource.resource_version_id, fake_released_resource.resource_id
        )

    def test_retrieve_not_found(self, mocker, request_to_view, request_factory, fake_gateway):
        mocker.patch(
            "apigateway.apis.v2.open.views.Release.objects.get_released_resource_version_id",
            return_value=1,
        )
        mocker.patch(
            "apigateway.apis.v2.open.views.ReleasedResource.objects.get_released_resource",
            return_value=None,
        )

        request = request_factory.get("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")
        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.released_resources.retrieve",
            path_params={
                "gateway_name": fake_gateway.name,
                "stage_name": "prod",
                "resource_name": "not-exist",
            },
        )

        assert response.status_code == 404


class TestGatewayResourceListApiKeyword:
    def test_list_with_keyword_matches_name(self, request_to_view, request_factory, fake_gateway):
        G(
            Resource,
            gateway=fake_gateway,
            name="get_user_info",
            description="获取用户信息",
            method="GET",
            path="/api/v1/users/",
            is_public=True,
        )
        G(
            Resource,
            gateway=fake_gateway,
            name="create_order",
            description="创建订单",
            method="POST",
            path="/api/v1/orders/",
            is_public=True,
        )

        request = request_factory.get("", data={"keyword": "user"})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.list",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert len(result["data"]) == 1
        assert result["data"][0]["name"] == "get_user_info"

    def test_list_with_keyword_matches_description(self, request_to_view, request_factory, fake_gateway):
        G(
            Resource,
            gateway=fake_gateway,
            name="get_user_info",
            description="获取用户信息",
            method="GET",
            path="/api/v1/users/",
            is_public=True,
        )

        request = request_factory.get("", data={"keyword": "用户"})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.list",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert len(result["data"]) == 1

    def test_list_with_keyword_matches_label(self, request_to_view, request_factory, fake_gateway):
        resource_with_label = G(
            Resource,
            gateway=fake_gateway,
            name="get_order_info",
            description="获取订单信息",
            method="GET",
            path="/api/v1/orders/",
            is_public=True,
        )
        label = G(APILabel, gateway=fake_gateway, name="用户管理")
        G(ResourceLabel, resource=resource_with_label, api_label=label)

        G(
            Resource,
            gateway=fake_gateway,
            name="create_item",
            description="创建商品",
            method="POST",
            path="/api/v1/items/",
            is_public=True,
        )

        request = request_factory.get("", data={"keyword": "用户管理"})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.list",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert len(result["data"]) == 1
        assert result["data"][0]["name"] == "get_order_info"


class TestGatewayResourceListApiFields:
    def test_list_with_fields_returns_only_specified(self, request_to_view, request_factory, fake_gateway):
        G(
            Resource,
            gateway=fake_gateway,
            name="get_user_info",
            description="获取用户信息",
            method="GET",
            path="/api/v1/users/",
            is_public=True,
        )

        request = request_factory.get("", data={"fields": "id,name"})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.list",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert len(result["data"]) == 1
        assert set(result["data"][0].keys()) == {"id", "name"}

    def test_list_with_fields_multiple(self, request_to_view, request_factory, fake_gateway):
        G(
            Resource,
            gateway=fake_gateway,
            name="get_user_info",
            description="获取用户信息",
            method="GET",
            path="/api/v1/users/",
            is_public=True,
            kind=ResourceKindEnum.AI.value,
        )

        request = request_factory.get("", data={"fields": "id,name,method,kind"})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.list",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert len(result["data"]) == 1
        assert set(result["data"][0].keys()) == {"id", "name", "method", "kind"}
        assert result["data"][0]["kind"] == ResourceKindEnum.AI.value

    def test_list_without_fields_returns_default_id_name(self, request_to_view, request_factory, fake_gateway):
        G(
            Resource,
            gateway=fake_gateway,
            name="get_user_info",
            description="获取用户信息",
            method="GET",
            path="/api/v1/users/",
            is_public=True,
        )

        request = request_factory.get("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.list",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert len(result["data"]) == 1
        assert set(result["data"][0].keys()) == {"id", "name"}


class TestGatewayResourceListApiOpenAPISchema:
    @pytest.mark.parametrize(
        "has_openapi_schema, expected_name",
        [
            ("true", "get_user_info"),
            ("false", "create_order"),
        ],
    )
    def test_list_with_has_openapi_schema(
        self, request_to_view, request_factory, fake_gateway, has_openapi_schema, expected_name
    ):
        resource_with_schema = G(
            Resource,
            gateway=fake_gateway,
            name="get_user_info",
            description="获取用户信息",
            method="GET",
            path="/api/v1/users/",
            is_public=True,
        )
        G(OpenAPIResourceSchema, resource=resource_with_schema, schema={"none_schema": True})

        G(
            Resource,
            gateway=fake_gateway,
            name="create_order",
            description="创建订单",
            method="POST",
            path="/api/v1/orders/",
            is_public=True,
        )

        request = request_factory.get("", data={"has_openapi_schema": has_openapi_schema})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.list",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert len(result["data"]) == 1
        assert result["data"][0]["name"] == expected_name

    def test_list_with_fields_has_openapi_schema(self, request_to_view, request_factory, fake_gateway):
        resource_with_schema = G(
            Resource,
            gateway=fake_gateway,
            name="get_user_info",
            description="获取用户信息",
            method="GET",
            path="/api/v1/users/",
            is_public=True,
        )
        G(OpenAPIResourceSchema, resource=resource_with_schema, schema={"none_schema": True})

        G(
            Resource,
            gateway=fake_gateway,
            name="create_order",
            description="创建订单",
            method="POST",
            path="/api/v1/orders/",
            is_public=True,
        )

        request = request_factory.get("", data={"fields": "name,has_openapi_schema"})
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.open.gateway.resources.list",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert {item["name"]: item["has_openapi_schema"] for item in result["data"]} == {
            "get_user_info": True,
            "create_order": False,
        }


class TestMCPServerListApiCategory:
    @pytest.mark.parametrize("view_name", ["openapi.v2.open.mcp_server.list", "openapi.v2.open.user.mcp_server.list"])
    def test_filter_by_official_status(self, request_view, fake_gateway, view_name):
        fake_gateway.is_official = True
        fake_gateway.save(update_fields=["is_official"])
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        official, _ = MCPServerCategory.objects.update_or_create(name="Official", defaults={"is_active": True})
        regular = G(MCPServerCategory, name="test-tools", is_active=True)

        def create_server(name, *categories):
            server = G(
                MCPServer,
                gateway=fake_gateway,
                stage=stage,
                status=MCPServerStatusEnum.ACTIVE.value,
                is_public=True,
                name=name,
            )
            server.categories.set(categories)

        create_server("job-official", official, regular)
        create_server("job-community", regular)
        create_server("job-uncategorized")
        create_server("other-official", official)

        def list_servers(**params):
            resp = request_view(
                method="GET",
                view_name=view_name,
                app=mock.MagicMock(app_code="test"),
                data={"keyword": "job", **params},
            )
            assert resp.status_code == 200
            data = resp.json()["data"]
            assert all(item["gateway"]["is_official"] for item in data["results"])
            return data["count"], {item["name"]: item["is_official"] for item in data["results"]}

        assert list_servers() == (3, {"job-official": True, "job-community": False, "job-uncategorized": False})
        assert list_servers(is_official="") == list_servers()
        assert list_servers(is_official="true") == (1, {"job-official": True})
        assert list_servers(is_official="false") == (2, {"job-community": False, "job-uncategorized": False})
        assert list_servers(is_official="false", limit=1)[0] == 2
        if view_name == "openapi.v2.open.mcp_server.list":
            assert list_servers(is_official="true", category=regular.name) == (1, {"job-official": True})
            assert list_servers(is_official="false", category=official.name) == (0, {})

        official.is_active = False
        official.save(update_fields=["is_active"])
        assert list_servers(is_official="true") == (0, {})
        assert list_servers(is_official="false") == (
            3,
            {"job-official": False, "job-community": False, "job-uncategorized": False},
        )

    @pytest.mark.parametrize("view_name", ["openapi.v2.open.mcp_server.list", "openapi.v2.open.user.mcp_server.list"])
    def test_invalid_official_filter(self, request_view, view_name):
        resp = request_view(
            method="GET", view_name=view_name, app=mock.MagicMock(app_code="test"), data={"is_official": "invalid"}
        )
        assert resp.status_code == 400

    def test_list_with_category_filter(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        category = G(MCPServerCategory, name="ai-tools", display_name="AI 工具", is_active=True)

        mcp1 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="mcp-with-category",
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        mcp1.categories.add(category)

        G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="mcp-without-category",
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
            data={"category": "ai-tools"},
        )

        assert resp.status_code == 200
        result = resp.json()
        names = [item["name"] for item in result["data"]["results"]]
        assert "mcp-with-category" in names
        assert "mcp-without-category" not in names

    def test_list_with_uncategorized_filter(self, request_view, fake_gateway):
        MCPServerCategory.objects.all().delete()
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        uncategorized_cat = G(MCPServerCategory, name=UNCATEGORIZED_MCP_CATEGORY_NAME, is_active=True)
        devops_cat = G(MCPServerCategory, name="DevOps", is_active=True)

        G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="mcp-without-category",
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        mcp2 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="mcp-uncategorized-devops",
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        mcp2.categories.add(uncategorized_cat, devops_cat)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
            data={"category": UNCATEGORIZED_MCP_CATEGORY_NAME},
        )

        assert resp.status_code == 200
        result = resp.json()
        names = [item["name"] for item in result["data"]["results"]]
        assert "mcp-without-category" in names
        assert "mcp-uncategorized-devops" not in names


class TestMCPServerListApiKeyword:
    def _create_server(self, gateway, stage, name, **kwargs):
        fields = {
            "title": "",
            "description": "plain description",
            "_labels": "",
            "_resource_names": "plain_resource",
            "status": MCPServerStatusEnum.ACTIVE.value,
            "is_public": True,
        }
        fields.update(kwargs)
        return G(MCPServer, n=1, gateway=gateway, stage=stage, name=name, **fields)

    def _list_ids(self, request_view, data):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
            data=data,
        )
        assert resp.status_code == 200
        return [item["id"] for item in resp.json()["data"]["results"]]

    @pytest.mark.parametrize(
        "field, value",
        [
            ("name", "bk-PhoneCall-server"),
            ("title", "PhoneCall 服务"),
            ("description", "支持 PhoneCall 语音通知"),
            ("_labels", "通知;PhoneCall"),
            ("_resource_names", "send_voice@PhoneCall_tool"),
            ("_resource_names", "phonecall_resource"),
        ],
    )
    def test_keyword_matches_fields(self, request_view, fake_gateway, field, value):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        name = value if field == "name" else "matched-server"
        fields = {} if field == "name" else {field: value}
        matched = self._create_server(fake_gateway, stage, name, **fields)
        self._create_server(fake_gateway, stage, "unmatched-server")

        assert self._list_ids(request_view, {"keyword": "phonecall"}) == [matched.id]

    def test_keyword_only_public_and_active(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        public_server = self._create_server(fake_gateway, stage, "phone-public")
        self._create_server(fake_gateway, stage, "phone-private", is_public=False)
        self._create_server(fake_gateway, stage, "phone-inactive", status=MCPServerStatusEnum.INACTIVE.value)

        assert self._list_ids(request_view, {"keyword": "phone"}) == [public_server.id]

    def test_keyword_ordered_by_updated_time(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        older = self._create_server(fake_gateway, stage, "older-phone-server")
        newer = self._create_server(fake_gateway, stage, "newer-phone-server")
        tz = ZoneInfo("Asia/Shanghai")
        MCPServer.objects.filter(id=older.id).update(updated_time=datetime(2026, 1, 1, tzinfo=tz))
        MCPServer.objects.filter(id=newer.id).update(updated_time=datetime(2026, 1, 2, tzinfo=tz))

        assert self._list_ids(request_view, {"keyword": "phone"}) == [newer.id, older.id]

    def test_keyword_with_category(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        category = G(MCPServerCategory, name="Notice", display_name="通知", is_active=True)
        in_category = self._create_server(fake_gateway, stage, "phone-in-category")
        in_category.categories.add(category)
        self._create_server(fake_gateway, stage, "phone-no-category")
        self._create_server(fake_gateway, stage, "other-in-category").categories.add(category)

        assert self._list_ids(request_view, {"keyword": "phone", "category": "Notice"}) == [in_category.id]

    def test_search_output(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, name="prod", status=StageStatusEnum.ACTIVE.value)
        category = G(MCPServerCategory, name="JobPlatform", display_name="作业平台", is_active=True)
        matched = self._create_server(
            fake_gateway,
            stage,
            "job-server",
            title="蓝鲸作业平台",
            _labels="作业平台;脚本",
            _resource_names="fast_execute_script@execute_script;get_job_instance_status",
            protocol_type=MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value,
            oauth2_public_client_enabled=True,
            oauth2_personal_client_enabled=False,
        )
        matched.categories.add(category)
        self._create_server(fake_gateway, stage, "other-server")

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
            data={"keyword": "EXECUTE_SCRIPT"},
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"]["count"] == 1
        item = result["data"]["results"][0]
        assert set(item) == set(open_serializers.MCPServerListOutputSLZ().fields)
        assert item["install"]["headers"] == {}
        prompt = item["install"]["prompt"]
        assert item["url"] in prompt
        assert "Streamable HTTP" in prompt
        assert "OAuth2" in prompt
        assert "Bearer" not in prompt
        assert "install.headers" not in prompt
        assert item["id"] == matched.id
        assert item["title"] == "蓝鲸作业平台"
        assert item["categories"] == [{"name": "JobPlatform", "display_name": "作业平台"}]
        assert item["labels"] == ["作业平台", "脚本"]
        assert item["resource_names"] == ["fast_execute_script", "get_job_instance_status"]
        assert item["tool_names"] == ["execute_script", "get_job_instance_status"]
        assert item["tools_count"] == 2
        assert item["protocol_type"] == MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value
        assert item["oauth2_public_client_enabled"] is True
        assert item["oauth2_personal_client_enabled"] is False
        assert item["url"].endswith("/api/v2/mcp-servers/job-server/mcp/")
        assert item["gateway"]["name"] == fake_gateway.name
        assert item["stage"]["name"] == "prod"

    def test_search_paginated(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        self._create_server(fake_gateway, stage, "phone-a")
        self._create_server(fake_gateway, stage, "phone-b")
        self._create_server(fake_gateway, stage, "phone-private", is_public=False)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
            data={"keyword": "phone", "limit": 1, "offset": 0},
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"]["count"] == 2
        assert len(result["data"]["results"]) == 1

    @pytest.mark.parametrize("data", [{}, {"keyword": ""}])
    def test_empty_keyword_returns_all(self, request_view, fake_gateway, data):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        self._create_server(fake_gateway, stage, "phone-server")
        self._create_server(fake_gateway, stage, "job-server")

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
            data=data,
        )

        assert resp.status_code == 200
        assert resp.json()["data"]["count"] == 2

    def test_url_uses_least_privileges(self, mocker, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        application_server = self._create_server(
            fake_gateway, stage, "application-server", protocol_type=MCPServerProtocolTypeEnum.SSE.value
        )
        user_server = self._create_server(
            fake_gateway, stage, "user-server", protocol_type=MCPServerProtocolTypeEnum.SSE.value
        )
        mocker.patch.object(
            open_views.MCPServerHandler,
            "get_least_privileges_by_server",
            return_value={
                application_server.id: MCPServerLeastPrivilegeEnum.APPLICATION.value,
                user_server.id: MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value,
            },
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        urls = {item["id"]: item["url"] for item in resp.json()["data"]["results"]}
        assert urls[application_server.id].endswith("/application/sse/")
        assert "/application/" not in urls[user_server.id]

    def test_search_filter_by_tenant(self, mocker, request_view, fake_gateway):
        fake_gateway.tenant_mode = "global"
        fake_gateway.save(update_fields=["tenant_mode"])
        other_gateway = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, tenant_mode="single", tenant_id="other")
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        other_stage = G(Stage, gateway=other_gateway, status=StageStatusEnum.ACTIVE.value)
        visible = self._create_server(fake_gateway, stage, "phone-global")
        self._create_server(other_gateway, other_stage, "phone-other-tenant")
        mocker.patch("apigateway.apis.v2.open.views.get_request_tenant_id", return_value="default")

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
            data={"keyword": "phone"},
        )

        assert resp.status_code == 200
        assert [item["id"] for item in resp.json()["data"]["results"]] == [visible.id]

    def test_search_query_count_is_constant(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        category = G(MCPServerCategory, name="Notice", display_name="通知", is_active=True)

        def search_query_count() -> int:
            with CaptureQueriesContext(connection) as ctx:
                resp = request_view(
                    method="GET",
                    view_name="openapi.v2.open.mcp_server.list",
                    app=mock.MagicMock(app_code="test"),
                    data={"keyword": "server"},
                )
            assert resp.status_code == 200
            return len(ctx.captured_queries)

        self._create_server(fake_gateway, stage, "server-0").categories.add(category)
        single_count = search_query_count()

        other_gateway = G(Gateway, status=GatewayStatusEnum.ACTIVE.value)
        other_stage = G(Stage, gateway=other_gateway, status=StageStatusEnum.ACTIVE.value)
        for i in range(1, 4):
            self._create_server(other_gateway, other_stage, f"server-{i}").categories.add(category)

        assert search_query_count() == single_count


class TestMCPServerBatchQueryApi:
    def test_batch_query(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        category = G(MCPServerCategory, name="official", display_name="官方", is_active=True)

        mcp1 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="test-mcp-1",
            title="测试 MCP 1",
            description="描述1",
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        mcp1.categories.add(category)

        G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="test-mcp-2",
            title="测试 MCP 2",
            description="描述2",
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.mcp_server.batch_query",
            app=mock.MagicMock(app_code="test"),
            data={"names": ["test-mcp-1", "test-mcp-2"]},
            content_type="application/json",
        )

        assert resp.status_code == 200
        result = resp.json()
        assert len(result["data"]) == 2
        assert set(result["data"][0].keys()) == {"id", "name"}

    def test_batch_query_with_fields(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        category = G(MCPServerCategory, name="official", display_name="官方", is_active=True)

        mcp1 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="test-mcp-1",
            title="测试 MCP 1",
            description="描述1",
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        mcp1.categories.add(category)

        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.mcp_server.batch_query",
            app=mock.MagicMock(app_code="test"),
            data={"names": ["test-mcp-1"], "fields": "name,title,description,categories"},
            content_type="application/json",
        )

        assert resp.status_code == 200
        result = resp.json()
        assert len(result["data"]) == 1

        mcp1_data = result["data"][0]
        assert mcp1_data["title"] == "测试 MCP 1"
        assert mcp1_data["description"] == "描述1"
        assert len(mcp1_data["categories"]) == 1
        assert mcp1_data["categories"][0]["name"] == "official"

    def test_batch_query_filters_inactive(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="inactive-mcp",
            status=MCPServerStatusEnum.INACTIVE.value,
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.mcp_server.batch_query",
            app=mock.MagicMock(app_code="test"),
            data={"names": ["inactive-mcp"]},
            content_type="application/json",
        )

        assert resp.status_code == 200
        result = resp.json()
        assert len(result["data"]) == 0

    def test_batch_query_no_ids_or_names(self, request_view):
        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.mcp_server.batch_query",
            app=mock.MagicMock(app_code="test"),
            data={},
            content_type="application/json",
        )
        assert resp.status_code == 400


class TestMCPServerListCategories:
    """测试 MCP Server 列表接口的 categories 字段"""

    def test_list_with_categories(self, request_view, fake_gateway):
        """有分类的 MCP Server 返回 categories 字段"""
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        cat1, _ = MCPServerCategory.objects.get_or_create(name="official", defaults={"display_name": "Official"})
        cat2, _ = MCPServerCategory.objects.get_or_create(name="ai", defaults={"display_name": "AI"})
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )
        mcp_server.categories.add(cat1, cat2)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        result = resp.json()
        assert len(result["data"]["results"]) >= 1

        mcp_data = next(r for r in result["data"]["results"] if r["id"] == mcp_server.id)
        assert len(mcp_data["categories"]) == 2
        cat_names = {c["name"] for c in mcp_data["categories"]}
        assert cat_names == {"official", "ai"}

    def test_list_without_categories(self, request_view, fake_gateway):
        """无分类的 MCP Server 返回空 categories"""
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        result = resp.json()
        mcp_data = next(r for r in result["data"]["results"] if r["id"] == mcp_server.id)
        assert mcp_data["categories"] == []

    def test_list_filters_inactive_categories(self, request_view, fake_gateway):
        """不活跃的分类不出现在 categories 中"""
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        cat_active, _ = MCPServerCategory.objects.get_or_create(name="official", defaults={"display_name": "Official"})
        cat_inactive = G(MCPServerCategory, name="inactive_cat", display_name="Inactive", is_active=False)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )
        mcp_server.categories.add(cat_active, cat_inactive)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        result = resp.json()
        mcp_data = next(r for r in result["data"]["results"] if r["id"] == mcp_server.id)
        assert len(mcp_data["categories"]) == 1
        assert mcp_data["categories"][0]["name"] == "official"


def test_v2_open_does_not_import_shared_api_mcp_module():
    shared_api_mcp_module = ".".join(["apigateway", "apis", "v2", "mcp_server"])

    assert not any(getattr(obj, "__module__", "") == shared_api_mcp_module for obj in open_views.__dict__.values())
    assert not any(
        getattr(obj, "__module__", "") == shared_api_mcp_module for obj in open_serializers.__dict__.values()
    )


SKILL_DECLARATION = """\
name: demo-check
display_name: 示例
description: 示例
tags: [demo]
version: "1.0"
changelog:
  date: 2026-12-03
  content: 首个版本
orchestration:
  description: 示例
  inputs:
    limit:
      type: integer
      required: false
      example: 5
  outputs:
    tasks:
      type: array<object>
      description: 任务
      value: ${{ steps.list.outputs.data }}
  steps:
  - id: list
    uses: bk-sops/get_task_list@prod
    description: 列出任务
    if: true
    with:
      limit: ${{ inputs.limit }}
  - id: get
    uses: bk-sops-get_task_status
    description: 查询状态
  guide:
    not_for: 无
    constraints: 无
    errors: 无
    example: 无
"""


class TestSkillDeclarationCheckApi:
    def _post(self, request_view, data, **kwargs):
        return request_view(
            method="POST",
            view_name="openapi.v2.open.skill.declaration.check",
            data=data,
            format="json",
            app=mock.MagicMock(app_code="test"),
            **kwargs,
        )

    def test_all_errors(self, request_view):
        resp = self._post(request_view, {"declaration": SKILL_DECLARATION})

        assert resp.status_code == 400
        error = resp.json()["error"]
        assert error["code"] == "INVALID_ARGUMENT"
        assert error["message"] == "Skill 声明校验不通过"
        details = error["details"]
        assert [(item["code"], item["file"], item["field"]) for item in details] == [
            ("INVALID_DECLARATION", "declaration.yaml", "version"),
            ("INVALID_DECLARATION", "declaration.yaml", "orchestration.steps[0].if"),
            ("INVALID_DECLARATION", "declaration.yaml", "orchestration.steps[1].uses"),
        ]
        assert details[0]["message"] == "版本号应为 major.minor.patch（如 1.0.0），当前为：1.0"
        assert details[2]["message"].endswith("：bk-sops-get_task_status")

    def test_ok(self, request_view):
        text = (
            SKILL_DECLARATION.replace('version: "1.0"', "version: 1.0.0")
            .replace("    if: true\n", "")
            .replace("uses: bk-sops-get_task_status", "uses: bk-sops/get_task_status@prod")
        )

        resp = self._post(request_view, {"declaration": text})

        assert resp.status_code == 200
        assert resp.json() == {"data": {}}

    def test_yaml_error(self, request_view):
        resp = self._post(request_view, {"declaration": "name: a\n  b: [1\n"})

        assert resp.status_code == 400
        [error] = resp.json()["error"]["details"]
        assert error["code"] == "INVALID_DECLARATION"
        assert error["file"] == "declaration.yaml"
        assert error["field"] is None
        assert "YAML 解析失败" in error["message"]
        assert "line 2, column 4" in error["message"]

    @pytest.mark.parametrize(
        "data",
        [
            {},
            {"declaration": ""},
            {"declaration": ["name: a"]},
            {"declaration": "a" * (SKILL_PACKAGE_MAX_SIZE + 1)},
        ],
        ids=["missing", "blank", "list", "too-long"],
    )
    def test_invalid_request(self, request_view, data):
        resp = self._post(request_view, data)

        assert resp.status_code == 400
        assert not resp.json()["error"].get("details")

    @pytest.mark.parametrize("authenticated_user", [False, True], ids=["anonymous", "superuser"])
    def test_require_app(self, request_view, mocker, authenticated_user):
        check = mocker.patch("apigateway.apis.v2.open.views.check_declaration_yaml")
        user_kwargs = {} if authenticated_user else {"user": AnonymousUser()}

        resp = request_view(
            method="POST",
            view_name="openapi.v2.open.skill.declaration.check",
            data={"declaration": SKILL_DECLARATION},
            format="json",
            **user_kwargs,
        )

        assert resp.status_code in (401, 403)
        check.assert_not_called()


@pytest.fixture
def market_skills():
    demo_gateway = G(
        Gateway,
        name="demo",
        display_name="演示网关",
        status=GatewayStatusEnum.ACTIVE.value,
        tenant_mode=TenantModeEnum.SINGLE.value,
        tenant_id="default",
    )
    other_tenant_gateway = G(
        Gateway,
        name="other",
        status=GatewayStatusEnum.ACTIVE.value,
        tenant_mode=TenantModeEnum.SINGLE.value,
        tenant_id="other",
    )
    create_skill("platform-skill", tags=["日志"])
    create_skill("release-check", gateway=demo_gateway, version="1.1.0")
    gateway_skill = create_skill(
        "release-check",
        gateway=demo_gateway,
        version="1.2.0",
        display_name="发布核对",
        tags=["日志", "只读"],
    )
    create_skill("hidden", gateway=other_tenant_gateway)
    archived = create_skill("archived", gateway=demo_gateway)
    SkillMetadata.objects.filter(id=archived.id).update(status=SkillStatusEnum.ARCHIVED.value)
    return gateway_skill


@pytest.fixture
def multi_tenant(settings):
    settings.ENABLE_MULTI_TENANT_MODE = True
    return {"HTTP_X_BK_TENANT_ID": "default"}


class TestSkillListApi:
    def _list(self, request_view, **kwargs):
        return request_view(
            method="GET",
            view_name="openapi.v2.open.skill.list",
            app=mock.MagicMock(app_code="test"),
            **kwargs,
        )

    def test_list(self, request_view, market_skills, multi_tenant):
        resp = self._list(request_view, **multi_tenant)
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 2
        items = {item["skill_id"]: item for item in result["data"]["results"]}
        assert set(items) == {"p_platform-skill", "g_demo_release-check"}
        assert items["g_demo_release-check"] == {
            "skill_id": "g_demo_release-check",
            "type": "gateway",
            "name": "release-check",
            "display_name": "发布核对",
            "description": items["g_demo_release-check"]["description"],
            "tags": mock.ANY,
            "gateway": {"name": "demo", "display_name": "演示网关"},
            "version": "1.2.0",
            "published_time": mock.ANY,
            "related_gateways": [{"name": "jobv3-cloud", "display_name": "jobv3-cloud"}],
            "download_count": 0,
        }
        assert sorted(items["g_demo_release-check"]["tags"]) == ["只读", "日志"]
        assert items["p_platform-skill"]["gateway"] is None

    def test_other_tenant_visible_in_single_tenant_mode(self, request_view, market_skills):
        resp = self._list(request_view, data={"type": "gateway", "order_by": "name"})
        assert [item["skill_id"] for item in resp.json()["data"]["results"]] == [
            "g_other_hidden",
            "g_demo_release-check",
        ]

    @pytest.mark.parametrize(
        "params, expected",
        [
            ({"type": "platform"}, ["p_platform-skill"]),
            ({"tag": "只读"}, ["g_demo_release-check"]),
            ({"keyword": "RELEASE"}, ["g_demo_release-check"]),
            ({"keyword": "not-exist"}, []),
            ({"order_by": "name"}, ["p_platform-skill", "g_demo_release-check"]),
        ],
    )
    def test_filter(self, request_view, market_skills, multi_tenant, params, expected):
        resp = self._list(request_view, data=params, **multi_tenant)
        assert [item["skill_id"] for item in resp.json()["data"]["results"]] == expected

    def test_pagination(self, request_view, market_skills, multi_tenant):
        resp = self._list(request_view, data={"order_by": "name", "limit": 1, "offset": 1}, **multi_tenant)
        data = resp.json()["data"]

        assert data["count"] == 2
        assert [item["skill_id"] for item in data["results"]] == ["g_demo_release-check"]

    def test_invalid_order_by(self, request_view, market_skills):
        resp = self._list(request_view, data={"order_by": "id"})
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "INVALID_ARGUMENT"

    def test_require_app(self, request_view, market_skills):
        resp = request_view(method="GET", view_name="openapi.v2.open.skill.list")
        assert resp.status_code in (401, 403)


class TestSkillDownloadApi:
    def _download(self, request_view, skill_id="g_demo_release-check", **kwargs):
        return request_view(
            method="GET",
            view_name="openapi.v2.open.skill.download",
            path_params={"skill_id": skill_id},
            app=mock.MagicMock(app_code="test"),
            **kwargs,
        )

    @staticmethod
    def _zip_names(resp):
        with zipfile.ZipFile(io.BytesIO(b"".join(resp.streaming_content))) as archive:
            return archive.namelist()

    def test_current_version(self, request_view, market_skills, multi_tenant):
        resp = self._download(request_view, **multi_tenant)

        assert resp.status_code == 200
        assert resp["Content-Type"] == "application/octet-stream"
        assert resp["Content-Disposition"] == 'attachment;filename="g_demo_release-check-1.2.0.zip"'
        names = self._zip_names(resp)
        assert "release-check/SKILL.md" in names
        assert "release-check/references/how-to-call-apis.md" in names
        assert "release-check/declaration.yaml" not in names
        assert SkillMetadata.objects.get(id=market_skills.id).download_count == 1

    def test_specified_version(self, request_view, market_skills, multi_tenant):
        resp = self._download(request_view, data={"version": "1.1.0"}, **multi_tenant)

        assert resp.status_code == 200
        assert resp["Content-Disposition"] == 'attachment;filename="g_demo_release-check-1.1.0.zip"'

    @pytest.mark.parametrize(
        "skill_id, params, status_code, code",
        [
            ("g_demo_release-check", {"version": "9.9.9"}, 404, "NOT_FOUND"),
            ("g_demo_archived", {}, 404, "NOT_FOUND"),
            ("g_demo_unknown", {}, 404, "NOT_FOUND"),
            ("bad", {}, 404, "NOT_FOUND"),
            ("g_other_hidden", {}, 404, "NOT_FOUND"),
        ],
    )
    def test_not_downloadable(self, request_view, market_skills, multi_tenant, skill_id, params, status_code, code):
        resp = self._download(request_view, skill_id, data=params, **multi_tenant)

        assert resp.status_code == status_code
        assert resp.json()["error"]["code"] == code
        assert SkillMetadata.objects.get(id=market_skills.id).download_count == 0

    def test_inactive_gateway(self, request_view, market_skills, multi_tenant):
        Gateway.objects.filter(name="demo").update(status=GatewayStatusEnum.INACTIVE.value)
        assert self._download(request_view, **multi_tenant).status_code == 404

    def test_skill_creator(self, request_view):
        [result] = check_platform_bundles(SKILL_BUNDLES_DIR, name="bk-apigateway-skill-creator")
        save_platform_skills([result])
        assert result.status == SkillSyncStatusEnum.CREATED.value, result.reasons

        resp = self._download(request_view, "p_bk-apigateway-skill-creator")

        assert resp.status_code == 200
        assert sorted(self._zip_names(resp)) == [
            "bk-apigateway-skill-creator/SKILL.md",
            "bk-apigateway-skill-creator/assets/declaration.yaml",
            "bk-apigateway-skill-creator/references/how-to-call-apis.md",
            "bk-apigateway-skill-creator/references/permissions.md",
        ]

    def test_require_app(self, request_view, market_skills):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.open.skill.download",
            path_params={"skill_id": "g_demo_release-check"},
        )
        assert resp.status_code in (401, 403)
        assert SkillMetadata.objects.get(id=market_skills.id).download_count == 0
