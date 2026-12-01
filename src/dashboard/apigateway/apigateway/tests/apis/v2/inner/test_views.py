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
import time
from unittest import mock
from unittest.mock import patch

import pytest
from django.utils import timezone
from django_dynamic_fixture import G

import apigateway.apis.v2.inner.serializers as inner_serializers
import apigateway.apis.v2.inner.views as inner_views
from apigateway.apps.audit.constants import OpObjectTypeEnum
from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.mcp_server.constants import (
    OFFICIAL_MCP_CATEGORY_NAME,
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerLeastPrivilegeEnum,
    MCPServerPermissionActionEnum,
    MCPServerPermissionStatusEnum,
    MCPServerProtocolTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import (
    MCPServer,
    MCPServerAppPermission,
    MCPServerAppPermissionApply,
    MCPServerCategory,
)
from apigateway.apps.monitor.constants import AlarmStatusEnum, AlarmTypeEnum
from apigateway.apps.monitor.models import AlarmRecord
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum
from apigateway.apps.permission.models import AppPermissionApply, AppPermissionApplyStatus, AppPermissionRecord
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.common.tenant.constants import TenantModeEnum
from apigateway.core.constants import GatewayKindEnum, GatewayStatusEnum, PublishSourceEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, Resource, Stage
from apigateway.tests.utils.testing import get_response_json


class TestPermissionApplyRecordOperateInputSLZ:
    @pytest.mark.parametrize("operated_by", ["", " ", "a" * 33])
    def test_rejects_invalid_operated_by(self, operated_by):
        slz = inner_serializers.PermissionApplyRecordOperateInputSLZ(
            data={
                "target_app_code": "test-app",
                "operated_by": operated_by,
            }
        )

        assert not slz.is_valid()
        assert "operated_by" in slz.errors

    def test_accepts_operated_by_at_max_length(self):
        slz = inner_serializers.PermissionApplyRecordOperateInputSLZ(
            data={
                "target_app_code": "test-app",
                "operated_by": "a" * 32,
            }
        )

        assert slz.is_valid(), slz.errors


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
            view_name="openapi.v2.inner.gateway.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]) == 2
        assert next(item for item in result["data"] if item["name"] == fake_gateway.name)["kind"] == "ai"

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
            view_name="openapi.v2.inner.gateway.list",
            app=mock.MagicMock(app_code="test"),
            data={"kind": "ai"},
        )

        assert resp.status_code == 200
        assert [item["name"] for item in resp.json()["data"]] == [ai_gateway.name]

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.gateway.list",
            app=mock.MagicMock(app_code="test"),
            data={"kind": "normal"},
        )

        assert resp.status_code == 200
        assert [(item["name"], item["kind"]) for item in resp.json()["data"]] == [(fake_gateway.name, "normal")]


class TestGatewayRetrieveApi:
    def test_retrieve(self, request_to_view, request_factory, fake_gateway):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save(update_fields=["kind"])

        request = request_factory.get("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")
        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.retrieve",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert result["data"]["name"] == fake_gateway.name
        assert result["data"]["kind"] == "ai"


class TestGatewayMaintainerDeleteApi:
    def test_delete_maintainers(self, request_to_view, request_factory, fake_gateway):
        GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["second-admin"], "operator-user")
        request = request_factory.delete("/?maintainers=second-admin,missing,second-admin")
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.maintainer.delete",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 200
        assert result["data"] == {"deleted": ["second-admin"]}
        assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]
        audit_log = AuditEventLog.objects.get(
            op_object_type=OpObjectTypeEnum.GATEWAY.value,
            op_object_id=fake_gateway.id,
        )
        assert audit_log.comment == "移除网关维护人(test)"
        assert json.loads(audit_log.data_before) == {
            "maintainers": [
                {"username": "admin", "role": GatewayRoleEnum.ADMINISTRATOR.value},
                {"username": "second-admin", "role": GatewayRoleEnum.ADMINISTRATOR.value},
            ]
        }
        assert json.loads(audit_log.data_after) == {
            "maintainers": [{"username": "admin", "role": GatewayRoleEnum.ADMINISTRATOR.value}]
        }

    def test_delete_maintainers_rejects_empty_list(self, request_to_view, request_factory, fake_gateway):
        request = request_factory.delete("/?maintainers=")
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.maintainer.delete",
            path_params={"gateway_name": fake_gateway.name},
        )

        assert response.status_code == 400

    def test_delete_maintainers_rejects_last_administrator(self, request_to_view, request_factory, fake_gateway):
        request = request_factory.delete("/?maintainers=admin")
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.maintainer.delete",
            path_params={"gateway_name": fake_gateway.name},
        )

        assert response.status_code == 400
        assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]


class TestGatewayOutputSLZ:
    @pytest.mark.parametrize(
        "output_slz_cls",
        [
            inner_serializers.GatewayListOutputSLZ,
            inner_serializers.GatewayRetrieveOutputSLZ,
        ],
    )
    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.query_display_names_for_readonly")
    def test_converts_maintainers_for_cross_tenant_gateway(
        self,
        mock_query_display_names_for_readonly,
        fake_gateway,
        output_slz_cls,
    ):
        fake_gateway.tenant_mode = "global"
        fake_gateway.tenant_id = ""
        GatewayMember.objects.filter(gateway=fake_gateway).delete()
        for username in ["7idwx3b7nzk6xigs", "bbb"]:
            G(
                GatewayMember,
                gateway=fake_gateway,
                username=username,
                role=GatewayRoleEnum.ADMINISTRATOR.value,
            )
        mock_query_display_names_for_readonly.return_value = ["张三", "李四"]

        slz = output_slz_cls(
            fake_gateway,
            context={
                "gateway_administrators_map": GatewayMember.objects.build_gateway_administrators_map(
                    [fake_gateway.id]
                ),
            },
        )

        assert slz.data["maintainers"] == ["张三", "李四"]
        mock_query_display_names_for_readonly.assert_called_once_with("system", ["7idwx3b7nzk6xigs", "bbb"])

    @pytest.mark.parametrize(
        "output_slz_cls",
        [
            inner_serializers.GatewayListOutputSLZ,
            inner_serializers.GatewayRetrieveOutputSLZ,
        ],
    )
    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch(
        "apigateway.biz.permission.permission.query_display_names_for_readonly",
        side_effect=RuntimeError("bk-user unavailable"),
    )
    def test_falls_back_to_original_maintainers_when_display_name_lookup_fails(
        self,
        _mock_query_display_names_for_readonly,
        fake_gateway,
        output_slz_cls,
    ):
        fake_gateway.tenant_mode = "global"
        fake_gateway.tenant_id = ""
        GatewayMember.objects.filter(gateway=fake_gateway).delete()
        for username in ["7idwx3b7nzk6xigs", "bbb"]:
            G(
                GatewayMember,
                gateway=fake_gateway,
                username=username,
                role=GatewayRoleEnum.ADMINISTRATOR.value,
            )

        slz = output_slz_cls(
            fake_gateway,
            context={
                "gateway_administrators_map": GatewayMember.objects.build_gateway_administrators_map(
                    [fake_gateway.id]
                ),
            },
        )

        assert slz.data["maintainers"] == ["7idwx3b7nzk6xigs", "bbb"]


class TestGatewayAppPermissionApplyCreateApi:
    def test_create_rejects_resource_ids_from_other_gateway(
        self,
        request_to_view,
        request_factory,
        fake_gateway,
        mocker,
    ):
        get_released_public_resources = mocker.patch(
            "apigateway.apis.v2.inner.views.ResourceVersionHandler.get_released_public_resources",
            return_value=[
                {
                    "id": 1,
                    "allow_apply_permission": True,
                }
            ],
        )
        get_manager = mocker.patch("apigateway.apis.v2.inner.views.PermissionDimensionManager.get_manager")

        request = request_factory.post(
            "",
            data={
                "target_app_code": "test-app",
                "resource_ids": [2],
                "grant_dimension": "resource",
            },
        )
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.permission.apply",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 400
        assert "resource_ids" in result["error"]["message"]
        get_released_public_resources.assert_called_once_with(fake_gateway.id)
        get_manager.assert_not_called()


class TestGatewayPermissionResourceListApi:
    def test_list_returns_approval_url(
        self, request_view, fake_gateway, fake_resource, fake_resource_echo, mocker, settings
    ):
        settings.DASHBOARD_FE_URL = "https://dashboard.example.com"
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "https://itsm.example.com/ticket/{ticket_id}"
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="tester",
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            status=ApplyStatusEnum.PENDING.value,
            itsm_ticket_id="itsm-001",
            _resource_ids=str(fake_resource.id),
        )
        G(
            AppPermissionApplyStatus,
            apply=apply,
            bk_app_code="test-app",
            gateway=fake_gateway,
            resource=fake_resource,
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            status=ApplyStatusEnum.PENDING.value,
        )
        mocker.patch(
            "apigateway.apis.v2.inner.views.ResourceVersionHandler.get_released_public_resources",
            return_value=[
                {
                    "id": resource.id,
                    "name": resource.name,
                    "description": resource.description or "",
                    "description_en": resource.description_en,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                    "allow_apply_permission": True,
                }
                for resource in (fake_resource, fake_resource_echo)
            ],
        )

        response = request_view(
            method="GET",
            view_name="openapi.v2.inner.gateway.permission.resource.list",
            path_params={"gateway_name": fake_gateway.name},
            gateway=fake_gateway,
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = response.json()

        assert response.status_code == 200
        approval_urls = {item["id"]: item["approval_url"] for item in result["data"]}
        assert approval_urls[fake_resource.id] == "https://itsm.example.com/ticket/itsm-001"
        assert (
            approval_urls[fake_resource_echo.id] == f"https://dashboard.example.com/{fake_gateway.id}/permission/apply"
        )

    def test_list_filters_resources_by_app_permission_check(self, request_view, fake_gateway, mocker):
        def _resource(resource_id, *, user, app, perm, allow_apply):
            return {
                "id": resource_id,
                "name": f"resource_{resource_id}",
                "description": "",
                "description_en": None,
                "user_verified_required": user,
                "app_verified_required": app,
                "resource_perm_required": perm,
                "allow_apply_permission": allow_apply,
            }

        mocker.patch(
            "apigateway.apis.v2.inner.views.ResourceVersionHandler.get_released_public_resources",
            return_value=[
                _resource(1, user=True, app=True, perm=True, allow_apply=True),
                # 层级约束落地前的存量数据：未校验应用认证，但仍校验应用权限
                _resource(2, user=True, app=False, perm=True, allow_apply=True),
                # 应用认证、不校验应用权限：允许申请与否都以 unlimited 列出
                _resource(3, user=True, app=True, perm=False, allow_apply=True),
                _resource(4, user=True, app=True, perm=True, allow_apply=False),
                # 仅用户认证：以 unlimited 列出
                _resource(5, user=True, app=False, perm=False, allow_apply=False),
                # 无需认证：以 unlimited 列出
                _resource(6, user=False, app=False, perm=False, allow_apply=False),
                _resource(7, user=False, app=True, perm=False, allow_apply=False),
            ],
        )

        response = request_view(
            method="GET",
            view_name="openapi.v2.inner.gateway.permission.resource.list",
            path_params={"gateway_name": fake_gateway.name},
            gateway=fake_gateway,
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )

        assert response.status_code == 200
        assert [(item["id"], item["permission_level"]) for item in response.json()["data"]] == [
            (1, "normal"),
            (3, "unlimited"),
            (5, "unlimited"),
            (6, "unlimited"),
            (7, "unlimited"),
        ]


class TestMCPServerPermissionListApi:
    @pytest.mark.parametrize(
        ("keyword", "expected_names"),
        [
            (None, {"global-server", "local-server"}),
            ("local", {"local-server"}),
            ("description-match", {"global-server"}),
            ("missing", set()),
        ],
    )
    def test_list_preserves_visibility_and_target_app(self, request_view, settings, keyword, expected_names):
        settings.ENABLE_MULTI_TENANT_MODE = True
        for name, tenant_mode, tenant_id, is_public, server_status in [
            ("global-server", "global", "", True, 1),
            ("local-server", "single", "tenant-a", True, 1),
            ("other-tenant-server", "single", "tenant-b", True, 1),
            ("private-server", "single", "tenant-a", False, 1),
            ("inactive-server", "single", "tenant-a", True, 0),
        ]:
            gateway = G(Gateway, tenant_mode=tenant_mode, tenant_id=tenant_id)
            stage = G(Stage, gateway=gateway)
            server = G(
                MCPServer,
                gateway=gateway,
                stage=stage,
                name=name,
                description="description-match" if name == "global-server" else "",
                is_public=is_public,
                status=server_status,
            )
            G(MCPServerAppPermission, bk_app_code="internal-caller", mcp_server=server)
            if name == "local-server":
                G(MCPServerAppPermission, bk_app_code="target-app", mcp_server=server)

        data = {"target_app_code": "target-app"}
        if keyword:
            data["keyword"] = keyword
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data=data,
            app=mock.MagicMock(app_code="internal-caller"),
            HTTP_X_BK_TENANT_ID="tenant-a",
        )

        assert resp.status_code == 200
        assert isinstance(resp.json()["data"], list)
        rows = {row["mcp_server"]["name"]: row["permission"] for row in resp.json()["data"]}
        assert set(rows) == expected_names
        if "global-server" in rows:
            assert rows["global-server"]["status"] == "need_apply"
            assert rows["global-server"]["action"] == "apply"
        if "local-server" in rows:
            assert rows["local-server"]["status"] == "owned"
            assert rows["local-server"]["action"] == ""

    def test_list_requires_tenant_header(self, request_view, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "target-app"},
            app=mock.MagicMock(app_code="internal-caller"),
        )
        assert resp.status_code == 400

    def test_list_requires_gateway_application(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "target-app"},
        )
        assert resp.status_code == 403

    @pytest.mark.parametrize(
        ("tenant_mode", "tenant_id", "display_tenant"), [("global", "", "system"), ("single", "tenant-a", "tenant-a")]
    )
    def test_list_converts_fallback_approvers_at_output_boundary(
        self, request_view, fake_gateway, fake_stage, settings, mocker, tenant_mode, tenant_id, display_tenant
    ):
        settings.ENABLE_MULTI_TENANT_MODE = True
        display_names = mocker.patch(
            "apigateway.biz.permission.permission.query_display_names_for_readonly", return_value=["网关审批人"]
        )
        fake_gateway.tenant_mode = tenant_mode
        fake_gateway.tenant_id = tenant_id
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        fake_gateway.members.all().delete()
        G(GatewayMember, gateway=fake_gateway, username="approver-id", role=GatewayRoleEnum.OPERATOR.value)
        G(MCPServer, gateway=fake_gateway, stage=fake_stage, is_public=True, status=MCPServerStatusEnum.ACTIVE.value)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "target-app"},
            app=mock.MagicMock(app_code="internal-caller"),
            HTTP_X_BK_TENANT_ID="tenant-a",
        )

        assert resp.status_code == 200
        assert resp.json()["data"][0]["permission"]["handled_by"] == ["网关审批人"]
        display_names.assert_called_once_with(display_tenant, ["approver-id"])

    @pytest.mark.parametrize("data", [{}, {"target_app_code": "invalid!"}])
    def test_list_validates_target_app(self, request_view, data):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data=data,
            app=mock.MagicMock(app_code="internal-caller"),
        )
        assert resp.status_code == 400

    @pytest.mark.parametrize(
        ("newest_handler", "oldest_handler", "expected_handlers"),
        [
            ("recent-reviewer", "historical-reviewer", ["historical-reviewer"]),
            ("recent-reviewer", "", ["gateway-reviewer"]),
            ("", "historical-reviewer", ["historical-reviewer"]),
            ("", "", ["gateway-reviewer"]),
        ],
    )
    def test_list_preserves_historical_handler_selection(
        self, request_view, fake_gateway, fake_stage, settings, newest_handler, oldest_handler, expected_handlers
    ):
        settings.ENABLE_MULTI_TENANT_MODE = False
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"
        fake_gateway.members.all().delete()
        G(GatewayMember, gateway=fake_gateway, username="gateway-reviewer", role=GatewayRoleEnum.OPERATOR.value)
        mcp_server = G(
            MCPServer, gateway=fake_gateway, stage=fake_stage, is_public=True, status=MCPServerStatusEnum.ACTIVE.value
        )
        now = timezone.now()
        for applied_time, apply_status, handled_by, ticket_id, is_deleted in [
            (now, "rejected", "deleted-reviewer", "deleted-ticket", True),
            (now - datetime.timedelta(days=1), "pending", newest_handler, "latest-ticket", False),
            (now - datetime.timedelta(days=2), "rejected", oldest_handler, "old-ticket", False),
        ]:
            G(
                MCPServerAppPermissionApply,
                bk_app_code="target-app",
                mcp_server=mcp_server,
                applied_time=applied_time,
                status=apply_status,
                handled_by=handled_by,
                itsm_ticket_id=ticket_id,
                is_deleted=is_deleted,
            )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "target-app"},
            app=mock.MagicMock(app_code="internal-caller"),
        )

        assert resp.status_code == 200
        assert isinstance(resp.json()["data"], list)
        assert len(resp.json()["data"]) == 1
        assert set(resp.json()["data"][0]) == {"mcp_server", "permission"}
        assert resp.json()["data"][0]["permission"] == {
            "status": "pending",
            "action": "",
            "expires_in": None,
            "handled_by": expected_handlers,
            "approval_url": "http://itsm.example.com/ticket/latest-ticket",
        }

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.query_display_names_for_readonly")
    def test_list_converts_handled_by_to_display_names(
        self,
        mock_query_display_names_for_readonly,
        request_view,
        fake_gateway,
        fake_stage,
    ):
        mock_query_display_names_for_readonly.return_value = ["管理员"]
        fake_gateway.tenant_mode = TenantModeEnum.GLOBAL.value
        fake_gateway.tenant_id = ""
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            handled_by="7idwx3b7nzk6xigs",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
            HTTP_X_BK_TENANT_ID="tenant-1",
        )

        assert resp.status_code == 200
        assert resp.json()["data"][0]["permission"]["handled_by"] == ["管理员"]
        mock_query_display_names_for_readonly.assert_called_once_with("system", ["7idwx3b7nzk6xigs"])

    def test_list_with_protocol_type(self, request_view, fake_gateway, fake_stage):
        """测试 MCP Server 权限列表包含协议类型数据"""
        # 创建 MCP Server
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            title="Test MCP Server",
            description="Test Description",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="tool1;tool2",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        mcp_server_data = result["data"][0]["mcp_server"]
        assert mcp_server_data["id"] == mcp_server.id
        assert mcp_server_data["name"] == "test-mcp-server"
        assert mcp_server_data["title"] == "Test MCP Server"
        assert mcp_server_data["protocol_type"] == MCPServerProtocolTypeEnum.SSE.value

    def test_list_with_is_official(self, request_view, fake_gateway, fake_stage):
        """测试 MCP Server 权限列表包含是否官方字段"""
        official_category, _ = MCPServerCategory.objects.update_or_create(
            name=OFFICIAL_MCP_CATEGORY_NAME,
            defaults={"display_name": "官方", "is_active": True},
        )
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-official-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        mcp_server.categories.add(official_category)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1
        assert result["data"][0]["mcp_server"]["is_official"] is True

    def test_list_with_tool_names(self, request_view, fake_gateway, fake_stage):
        """测试 MCP Server 权限列表包含 tool_names 字段（重命名后的工具名称）"""
        # 创建 MCP Server，resource_name=original_tool，tool_name=renamed_tool
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-tool-names",
            title="Test MCP Server Tool Names",
            description="Test Description",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="original_tool@renamed_tool;tool2",  # resource_name@tool_name 格式
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        mcp_server_data = result["data"][0]["mcp_server"]
        assert mcp_server_data["id"] == mcp_server.id
        # 验证 tool_names 返回重命名后的名称
        assert mcp_server_data["tool_names"] == ["renamed_tool", "tool2"]

    def test_list_with_approval_url(self, request_view, fake_gateway, fake_stage, settings):
        """测试 MCP Server 权限列表包含审批 URL"""
        # 设置审批 URL 模板
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/"
        )

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            title="Test MCP Server",
            description="Test Description",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="tool1;tool2",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        permission_data = result["data"][0]["permission"]
        assert "approval_url" in permission_data
        assert (
            f"/gateways/{fake_gateway.id}/mcp-servers/{mcp_server.id}/permissions/" in permission_data["approval_url"]
        )

    def test_list_with_itsm_approval_url(self, request_view, fake_gateway, fake_stage, settings):
        """测试 MCP Server 权限列表在存在 itsm_ticket_id 时返回 ITSM 审批链接"""
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/"
        )
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-itsm",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            handled_by="admin",
            itsm_ticket_id="itsm-001",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        permission_data = result["data"][0]["permission"]
        assert permission_data["approval_url"] == "http://itsm.example.com/ticket/itsm-001"

    def test_list_basic_functionality(self, request_view, fake_gateway, fake_stage):
        """测试 MCP Server 基本功能"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-basic",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        mcp_server_data = result["data"][0]["mcp_server"]
        assert mcp_server_data["protocol_type"] == MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value

    def test_list_with_grant_permission(self, request_view, fake_gateway, fake_stage):
        """测试主动授权（grant）的 mcp_server 状态为 OWNED"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-grant",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # 创建主动授权记录
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.GRANT.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        permission_data = result["data"][0]["permission"]
        assert permission_data["status"] == MCPServerPermissionStatusEnum.OWNED.value

    def test_list_with_apply_approved_permission(self, request_view, fake_gateway, fake_stage):
        """测试申请通过（apply）且有实际权限的 mcp_server 状态为 OWNED"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-apply-approved",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # 创建申请通过记录
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            applied_by="test-user",
            applied_time=timezone.now(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
        )

        # 创建实际权限记录（申请通过后会创建）
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        permission_data = result["data"][0]["permission"]
        assert permission_data["status"] == MCPServerPermissionStatusEnum.OWNED.value

    def test_list_with_pending_apply_no_grant(self, request_view, fake_gateway, fake_stage):
        """测试只有申请记录（待审批）且无实际权限的 mcp_server 状态为 PENDING"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-pending",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # 创建待审批申请记录
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            applied_by="test-user",
            applied_time=timezone.now(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        permission_data = result["data"][0]["permission"]
        assert permission_data["status"] == MCPServerPermissionStatusEnum.PENDING.value

    def test_list_with_no_permission(self, request_view, fake_gateway, fake_stage):
        """测试没有任何权限记录的 mcp_server 状态为 NEED_APPLY"""
        G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-no-permission",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        permission_data = result["data"][0]["permission"]
        assert permission_data["status"] == MCPServerPermissionStatusEnum.NEED_APPLY.value

    def test_list_with_canceled_apply_allows_reapply(self, request_view, fake_gateway, fake_stage):
        """测试已取消申请不影响重新申请 MCP Server 权限"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-canceled",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            applied_by="test-user",
            applied_time=timezone.now() - datetime.timedelta(days=1),
            status=MCPServerAppPermissionApplyStatusEnum.REJECTED.value,
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            applied_by="test-user",
            applied_time=timezone.now(),
            status=MCPServerAppPermissionApplyStatusEnum.CANCELED.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        permission_data = result["data"][0]["permission"]
        assert permission_data["status"] == MCPServerPermissionStatusEnum.NEED_APPLY.value
        assert permission_data["action"] == MCPServerPermissionActionEnum.APPLY.value

    def test_list_grant_overrides_apply_status(self, request_view, fake_gateway, fake_stage):
        """测试主动授权（grant）优先级高于申请记录状态"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-grant-overrides",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # 创建驳回的申请记录
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            applied_by="test-user",
            applied_time=timezone.now(),
            status=MCPServerAppPermissionApplyStatusEnum.REJECTED.value,
        )

        # 创建主动授权记录（覆盖驳回状态）
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.GRANT.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.list",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        permission_data = result["data"][0]["permission"]
        # 主动授权应该覆盖驳回状态
        assert permission_data["status"] == MCPServerPermissionStatusEnum.OWNED.value


class TestMCPServerAppPermissionApplyCreateApi:
    def test_create_with_approval_url(self, request_view, fake_gateway, fake_stage, settings):
        """测试创建 MCP Server 权限申请并返回审批 URL"""
        # 设置审批 URL 模板
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/"
        )

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # 确保 gateway 和 stage 状态正确
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        resp = request_view(
            method="POST",
            view_name="openapi.v2.inner.mcp_server.permission.apply",
            data={
                "target_app_code": "test-app",
                "mcp_server_ids": [mcp_server.id],
                "applied_by": "test-user",
                "reason": "Test reason",
            },
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        apply_record = result["data"][0]
        assert apply_record["bk_app_code"] == "test-app"
        assert apply_record["mcp_server_id"] == mcp_server.id
        assert "itsm_ticket_id" in apply_record
        assert "approval_url" in apply_record
        assert f"/gateways/{fake_gateway.id}/mcp-servers/{mcp_server.id}/permissions/" in apply_record["approval_url"]
        apply = MCPServerAppPermissionApply.objects.get(bk_app_code="test-app", mcp_server=mcp_server)
        assert not AuditEventLog.objects.filter(
            op_object_type=OpObjectTypeEnum.MCP_SERVER_PERMISSION.value,
            op_object=str(apply),
        ).exists()

    def test_create_does_not_record_audit_logs(self, request_view, fake_gateway, fake_stage):
        """测试批量申请 MCP Server 权限时，不记录申请单创建审计日志"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        same_gateway_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="same-gateway-test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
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
            name="another-test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.inner.mcp_server.permission.apply",
            data={
                "target_app_code": "test-app",
                "mcp_server_ids": [mcp_server.id, same_gateway_mcp_server.id, another_mcp_server.id],
                "applied_by": "test-user",
                "reason": "Test reason",
            },
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        applies = MCPServerAppPermissionApply.objects.filter(bk_app_code="test-app")
        assert applies.count() == 3
        assert not AuditEventLog.objects.filter(
            op_object_type=OpObjectTypeEnum.MCP_SERVER_PERMISSION.value,
            op_object__in=[str(apply) for apply in applies],
        ).exists()

    def test_create_with_itsm_ticket_returns_itsm_url(self, request_view, fake_gateway, fake_stage, settings, mocker):
        """测试创建 MCP Server 权限申请时，若存在 itsm_ticket_id 且 ITSM 模板已配置，则 approval_url 返回 ITSM 链接"""
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/"
        )
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        apply_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="test-user",
            reason="Test reason",
            itsm_ticket_id="102025092210362600001802",
        )

        mocker.patch(
            "apigateway.apis.v2.inner.views.MCPServerPermissionHandler.create_apply",
            return_value=MCPServerAppPermissionApply.objects.filter(id=apply_record.id),
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.inner.mcp_server.permission.apply",
            data={
                "target_app_code": "test-app",
                "mcp_server_ids": [mcp_server.id],
                "applied_by": "test-user",
                "reason": "Test reason",
            },
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        apply_record_data = result["data"][0]
        assert apply_record_data["itsm_ticket_id"] == "102025092210362600001802"
        assert "itsm.example.com/ticket/102025092210362600001802" in apply_record_data["approval_url"]


class TestMCPServerAppPermissionListApi:
    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.query_display_names_for_readonly")
    def test_list_converts_handled_by_to_display_names(
        self,
        mock_query_display_names_for_readonly,
        request_view,
        fake_gateway,
        fake_stage,
    ):
        mock_query_display_names_for_readonly.return_value = ["管理员"]
        fake_gateway.tenant_mode = TenantModeEnum.GLOBAL.value
        fake_gateway.tenant_id = ""
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            handled_by="7idwx3b7nzk6xigs",
        )
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.app-permissions",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
            HTTP_X_BK_TENANT_ID="tenant-1",
        )

        assert resp.status_code == 200
        assert resp.json()["data"][0]["permission"]["handled_by"] == ["管理员"]
        mock_query_display_names_for_readonly.assert_called_once_with("system", ["7idwx3b7nzk6xigs"])

    def test_list_with_protocol_type(self, request_view, fake_gateway, fake_stage):
        """测试已申请权限列表包含协议类型数据"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        # 创建已批准的申请记录
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            handled_by="admin",
        )
        # 创建实际权限记录
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.app-permissions",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        mcp_server_data = result["data"][0]["mcp_server"]
        assert mcp_server_data["protocol_type"] == MCPServerProtocolTypeEnum.SSE.value

    def test_list_with_tool_names(self, request_view, fake_gateway, fake_stage):
        """测试已申请权限列表包含 tool_names 字段（重命名后的工具名称）"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-tool-names",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="original_tool@renamed_tool;tool2",
        )

        # 创建已批准的申请记录
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            handled_by="admin",
        )
        # 创建实际权限记录
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.app-permissions",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        mcp_server_data = result["data"][0]["mcp_server"]
        # 验证 tool_names 返回重命名后的名称
        assert mcp_server_data["tool_names"] == ["renamed_tool", "tool2"]

    def test_list_with_approval_url(self, request_view, fake_gateway, fake_stage, settings):
        """测试已申请权限列表包含审批 URL"""
        # 设置审批 URL 模板
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/"
        )

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        # 创建已批准的申请记录
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            handled_by="admin",
        )
        # 创建实际权限记录
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.app-permissions",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        permission_data = result["data"][0]["permission"]
        assert "approval_url" in permission_data
        assert (
            f"/gateways/{fake_gateway.id}/mcp-servers/{mcp_server.id}/permissions/" in permission_data["approval_url"]
        )

    def test_list_with_grant_permission(self, request_view, fake_gateway, fake_stage):
        """测试主动授权（grant）的 mcp_server 能被查询到"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-grant",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value,
        )

        # 创建主动授权记录（无申请记录）
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.GRANT.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.app-permissions",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        mcp_server_data = result["data"][0]["mcp_server"]
        assert mcp_server_data["name"] == "test-mcp-server-grant"

    def test_list_grant_and_apply_permissions(self, request_view, fake_gateway, fake_stage):
        """测试同时有主动授权和申请通过的 mcp_server 不会重复"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-both",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value,
        )

        # 创建申请通过记录
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            handled_by="admin",
        )

        # 创建实际权限记录
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.app-permissions",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        # 应该只返回一条记录，不重复
        assert len(result["data"]) == 1

    def test_list_only_approved_applies_shown(self, request_view, fake_gateway, fake_stage):
        """测试只有申请通过的记录才会显示（待审批和驳回的不显示）"""
        mcp_server_approved = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-approved",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        mcp_server_pending = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-pending",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        mcp_server_rejected = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-rejected",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # 创建已批准的申请记录（有实际权限）
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server_approved,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            handled_by="admin",
        )
        G(
            MCPServerAppPermission,
            bk_app_code="test-app",
            mcp_server=mcp_server_approved,
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )

        # 创建待审批的申请记录（无实际权限）
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server_pending,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
        )

        # 创建已驳回的申请记录（无实际权限）
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server_rejected,
            status=MCPServerAppPermissionApplyStatusEnum.REJECTED.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.app-permissions",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        # 只有已批准的（有实际权限）才会显示
        assert len(result["data"]) == 1
        assert result["data"][0]["mcp_server"]["name"] == "test-mcp-server-approved"


class TestMCPServerAppPermissionRecordListApi:
    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.query_display_names_for_readonly")
    def test_list_converts_handled_by_to_display_names(
        self,
        mock_query_display_names_for_readonly,
        request_view,
        fake_gateway,
        fake_stage,
    ):
        mock_query_display_names_for_readonly.return_value = ["张三", "李四"]
        fake_gateway.tenant_mode = "global"
        fake_gateway.tenant_id = ""
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        GatewayMember.objects.filter(gateway=fake_gateway).delete()
        for username in ["7idwx3b7nzk6xigs", "bbb"]:
            G(
                GatewayMember,
                gateway=fake_gateway,
                username=username,
                role=GatewayRoleEnum.ADMINISTRATOR.value,
            )

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="test-user",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.apply-records",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
            HTTP_X_BK_TENANT_ID="tenant-1",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"][0]["record"]["handled_by"] == ["张三", "李四"]
        mock_query_display_names_for_readonly.assert_called_once_with("system", ["7idwx3b7nzk6xigs", "bbb"])

    def test_list_with_approval_url(self, request_view, fake_gateway, fake_stage, settings):
        """测试申请记录列表包含审批 URL"""
        # 设置审批 URL 模板
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/"
        )
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value,
        )

        apply_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="test-user",
            reason="Test reason",
            itsm_ticket_id="102025092210362600001802",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.apply-records",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        record_data = result["data"][0]["record"]
        assert record_data["id"] == apply_record.id
        assert record_data["itsm_ticket_id"] == "102025092210362600001802"
        assert "approval_url" in record_data
        assert "102025092210362600001802" in record_data["approval_url"]

    def test_list_with_itsm_ticket_fallback_to_dashboard_url(self, request_view, fake_gateway, fake_stage, settings):
        """测试 ITSM 模板未配置时，approval_url 回退到 dashboard 审批链接"""
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/"
        )
        # 不设置 BK_ITSM4_TICKET_URL_TEMPLATE

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value,
        )

        apply_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="test-user",
            reason="Test reason",
            itsm_ticket_id="102025092210362600001802",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.apply-records",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        record_data = result["data"][0]["record"]
        assert record_data["itsm_ticket_id"] == "102025092210362600001802"
        assert "dashboard.example.com" in record_data["approval_url"]

    def test_list_with_tool_names(self, request_view, fake_gateway, fake_stage):
        """测试申请记录列表包含 tool_names 字段（重命名后的工具名称）"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-tool-names",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="resource1@tool_name_1;resource2@tool_name_2",
        )

        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="test-user",
            reason="Test reason",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.apply-records",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1

        mcp_server_data = result["data"][0]["mcp_server"]
        # 验证 tool_names 返回重命名后的名称
        assert mcp_server_data["tool_names"] == ["tool_name_1", "tool_name_2"]


class TestMCPServerAppPermissionRecordRetrieveDestroyApi:
    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.query_display_names_for_readonly")
    def test_retrieve_converts_handled_by_to_display_name(
        self,
        mock_query_display_names_for_readonly,
        request_view,
        fake_gateway,
        fake_stage,
    ):
        mock_query_display_names_for_readonly.return_value = ["张三"]
        fake_gateway.tenant_mode = "single"
        fake_gateway.tenant_id = "tenant-1"
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        apply_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            applied_by="test-user",
            handled_by="7idwx3b7nzk6xigs",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.apply-record-detail",
            path_params={"record_id": apply_record.id},
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
            HTTP_X_BK_TENANT_ID="tenant-1",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["record"]["handled_by"] == ["张三"]
        mock_query_display_names_for_readonly.assert_called_once_with("tenant-1", ["7idwx3b7nzk6xigs"])

    def test_retrieve_with_approval_url(self, request_view, fake_gateway, fake_stage, settings):
        """测试申请记录详情包含审批 URL"""
        # 设置审批 URL 模板
        settings.BK_MCP_SERVER_PERMISSION_APPROVAL_URL_TMPL = (
            "http://dashboard.example.com/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/"
        )
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        apply_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            applied_by="test-user",
            handled_by="admin",
            itsm_ticket_id="102025092210362600001803",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.apply-record-detail",
            path_params={"record_id": apply_record.id},
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200

        record_data = result["data"]["record"]
        assert record_data["id"] == apply_record.id
        assert record_data["itsm_ticket_id"] == "102025092210362600001803"
        assert "approval_url" in record_data
        assert "102025092210362600001803" in record_data["approval_url"]

    def test_retrieve_with_tool_names(self, request_view, fake_gateway, fake_stage):
        """测试申请记录详情包含 tool_names 字段（重命名后的工具名称）"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp-server-tool-names",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1@renamed_tool1;resource2",
        )

        apply_record = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            applied_by="test-user",
            handled_by="admin",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.permission.apply-record-detail",
            path_params={"record_id": apply_record.id},
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200

        mcp_server_data = result["data"]["mcp_server"]
        # 验证 tool_names 返回重命名后的名称
        assert mcp_server_data["tool_names"] == ["renamed_tool1", "resource2"]


class TestGatewayUpdateStatusApi:
    """测试网关状态更新接口（停用/启用）"""

    def test_update_status_with_invalid_gateway_name_prefix(self, request_to_view, request_factory, fake_gateway):
        """测试非 bp- 开头的网关不允许操作"""
        fake_gateway.name = "test-gateway"  # 不是 bp- 开头
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        request = request_factory.put("", data={"status": 0}, content_type="application/json")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.update_status",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 400
        assert "bp-" in result["error"]["message"]

    def test_disable_gateway_success(self, request_to_view, request_factory, fake_gateway, mocker):
        """测试停用 bp- 开头的网关成功"""
        fake_gateway.name = "bp-test-gateway"
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        mcp_server = G(MCPServer, gateway=fake_gateway, status=MCPServerStatusEnum.ACTIVE.value)

        # Mock 触发发布
        publish = mocker.patch(
            "apigateway.apis.v2.inner.views.trigger_gateway_publish",
            return_value=None,
        )

        request = request_factory.put("", data={"status": 0}, content_type="application/json")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.update_status",
            path_params={"gateway_name": fake_gateway.name},
        )

        assert response.status_code == 204
        publish.assert_called_once_with(
            PublishSourceEnum.GATEWAY_DISABLE, request.user.username, fake_gateway.id, user_credentials=None
        )

        # 验证网关状态已更新
        fake_gateway.refresh_from_db()
        assert fake_gateway.status == GatewayStatusEnum.INACTIVE.value
        mcp_server.refresh_from_db()
        assert mcp_server.status == MCPServerStatusEnum.INACTIVE.value
        mcp_server_audit_log = AuditEventLog.objects.get(
            op_object_type=OpObjectTypeEnum.MCP_SERVER.value,
            op_object_id=mcp_server.id,
        )
        assert mcp_server_audit_log.comment == "网关停用，同步停用其 MCP Server"

    def test_enable_gateway_success(self, request_to_view, request_factory, fake_gateway, mocker):
        """测试启用 bp- 开头的网关成功"""
        fake_gateway.name = "bp-test-gateway"
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()

        # Mock 触发发布
        publish = mocker.patch(
            "apigateway.apis.v2.inner.views.trigger_gateway_publish",
            return_value=None,
        )

        request = request_factory.put("", data={"status": 1}, content_type="application/json")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.update_status",
            path_params={"gateway_name": fake_gateway.name},
        )

        assert response.status_code == 204
        publish.assert_called_once_with(
            PublishSourceEnum.GATEWAY_ENABLE, request.user.username, fake_gateway.id, user_credentials=None
        )

        # 验证网关状态已更新
        fake_gateway.refresh_from_db()
        assert fake_gateway.status == GatewayStatusEnum.ACTIVE.value

    @pytest.mark.parametrize("status", [0, 1, 99])
    def test_unchanged_or_invalid_status_does_not_publish(self, request_view, fake_gateway, mocker, status):
        fake_gateway.name = "bp-status-test"
        fake_gateway.status = status if status in (0, 1) else 1
        fake_gateway.save()
        before = fake_gateway.status
        publish = mocker.patch("apigateway.apis.v2.inner.views.trigger_gateway_publish")
        response = request_view(
            method="PUT",
            view_name="openapi.v2.inner.gateway.update_status",
            path_params={"gateway_name": fake_gateway.name},
            gateway=fake_gateway,
            app=mock.MagicMock(app_code="test"),
            data={"status": status},
            format="json",
        )
        assert response.status_code == (400 if status == 99 else 204)
        fake_gateway.refresh_from_db()
        assert fake_gateway.status == before
        publish.assert_not_called()


class TestGatewayDestroyApi:
    """测试网关删除接口"""

    def test_destroy_with_invalid_gateway_name_prefix(self, request_to_view, request_factory, fake_gateway):
        """测试非 bp- 开头的网关不允许删除"""
        fake_gateway.name = "test-gateway"  # 不是 bp- 开头
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()

        request = request_factory.delete("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.retrieve",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 400
        assert "bp-" in result["error"]["message"]

    def test_destroy_active_gateway_failed(self, request_to_view, request_factory, fake_gateway):
        """测试删除启用状态的网关失败"""
        fake_gateway.name = "bp-test-gateway"
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        request = request_factory.delete("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.retrieve",
            path_params={"gateway_name": fake_gateway.name},
        )
        result = get_response_json(response)

        assert response.status_code == 400
        assert "停用" in result["error"]["message"]

    def test_destroy_gateway_success(self, request_to_view, request_factory, fake_gateway, mocker):
        """测试删除 bp- 开头的停用网关成功"""
        fake_gateway.name = "bp-test-gateway"
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()

        gateway_id = fake_gateway.id

        # Mock 触发发布和删除网关
        mocker.patch(
            "apigateway.apis.v2.inner.views.trigger_gateway_publish",
            return_value=None,
        )
        delete_gateway = mocker.patch(
            "apigateway.apis.v2.inner.views.GatewayHandler.delete_gateway",
            return_value=None,
        )

        request = request_factory.delete("")
        request.gateway = fake_gateway
        request.app = mock.MagicMock(app_code="test")

        response = request_to_view(
            request,
            view_name="openapi.v2.inner.gateway.retrieve",
            path_params={"gateway_name": fake_gateway.name},
        )

        assert response.status_code == 204
        delete_gateway.assert_called_once_with(gateway_id, operated_by=request.user.username)


class TestAppPermissionRecordListApi:
    """测试申请记录列表 API 分页响应"""

    def test_list_with_pagination(self, request_view, fake_gateway, settings):
        """测试申请记录列表返回分页参数"""
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"
        # 创建申请记录
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="test-user",
            applied_time=timezone.now(),
            handled_time=timezone.now(),
            status="approved",
            itsm_ticket_id="102025092210362600001802",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.permission.apply-records",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        # 验证分页参数存在
        assert "count" in result["data"]
        assert "results" in result["data"]
        # 验证数据
        assert result["data"]["count"] == 1
        assert len(result["data"]["results"]) == 1
        assert result["data"]["results"][0]["id"] == record.id
        assert result["data"]["results"][0]["itsm_ticket_id"] == "102025092210362600001802"
        assert "itsm_ticket_url" in result["data"]["results"][0]
        assert "102025092210362600001802" in result["data"]["results"][0]["itsm_ticket_url"]

    def test_list_empty_with_pagination(self, request_view, fake_gateway):
        """测试空列表返回分页参数"""
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.permission.apply-records",
            data={"target_app_code": "non-existent-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        # 验证分页参数存在
        assert result["data"]["count"] == 0
        assert result["data"]["results"] == []

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.query_display_names_for_readonly")
    def test_list_converts_pending_handled_by_maintainers_to_display_names(
        self,
        mock_query_display_names_for_readonly,
        request_view,
        fake_gateway,
    ):
        """pending 记录无 handled_by 时，按网关租户将 maintainers 转为 display_name"""
        mock_query_display_names_for_readonly.return_value = ["张三", "李四"]
        fake_gateway.tenant_mode = "single"
        fake_gateway.tenant_id = "tenant-1"
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        GatewayMember.objects.filter(gateway=fake_gateway).delete()
        for username in ["7idwx3b7nzk6xigs", "bbb"]:
            G(
                GatewayMember,
                gateway=fake_gateway,
                username=username,
                role=GatewayRoleEnum.ADMINISTRATOR.value,
            )

        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="test-user",
            applied_time=timezone.now(),
            handled_by="",
            status="pending",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.permission.apply-records",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["results"][0]["handled_by"] == ["张三", "李四"]
        mock_query_display_names_for_readonly.assert_called_once_with(
            "tenant-1",
            ["7idwx3b7nzk6xigs", "bbb"],
        )

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.query_display_names_for_readonly")
    def test_list_converts_handled_by_to_display_names(
        self,
        mock_query_display_names_for_readonly,
        request_view,
        fake_gateway,
    ):
        """已处理记录按网关租户将 handled_by 转为 display_name"""
        mock_query_display_names_for_readonly.return_value = ["管理员"]
        fake_gateway.tenant_mode = "global"
        fake_gateway.tenant_id = ""
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])

        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="test-user",
            applied_time=timezone.now(),
            handled_by="7idwx3b7nzk6xigs",
            handled_time=timezone.now(),
            status="approved",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.permission.apply-records",
            data={"target_app_code": "test-app"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["results"][0]["handled_by"] == ["管理员"]
        mock_query_display_names_for_readonly.assert_called_once_with("system", ["7idwx3b7nzk6xigs"])


class TestAppAlarmRecordListApi:
    def _get_time_range_params(self):
        now = int(time.time())
        return {
            "time_start": now - 3600,
            "time_end": now + 60,
        }

    def test_list(self, request_view, fake_gateway):
        app_code = "bk-test-app"
        resource = G(Resource, gateway=fake_gateway, name="test-resource")

        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=resource.id,
            stage="prod",
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-1",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
            message="请求 ID: req-001",
        )
        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code="other-app",
            resource_id=resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-2",
            status=AlarmStatusEnum.FAILURE.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": resource.id,
                    "stage": "prod",
                    "app_code": "other-app",
                }
            ),
            message="请求 ID: req-002",
        )
        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=resource.id,
            alarm_type=AlarmTypeEnum.RESOURCE_BACKEND.value,
            alarm_id="alarm-resource-backend",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": app_code},
            data=self._get_time_range_params(),
            app=mock.MagicMock(app_code=app_code),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        record = result["data"]["results"][0]
        assert record["alarm_id"] == "alarm-1"
        assert record["request_id"] == "req-001"
        assert record["resource_name"] == "test-resource"
        assert record["gateway_name"] == fake_gateway.name
        assert record["stage"] == "prod"

    def test_reject_missing_time_range(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": "current-app"},
            app=mock.MagicMock(app_code="current-app"),
        )
        assert resp.status_code == 400

    def test_filter_by_resource_name(self, request_view, fake_gateway):
        app_code = "bk-test-app"
        target_resource = G(Resource, gateway=fake_gateway, name="target-resource")
        other_resource = G(Resource, gateway=fake_gateway, name="other-resource")

        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=target_resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-target",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": target_resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )
        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=other_resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-other",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": other_resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": app_code},
            data={
                "gateway_name": fake_gateway.name,
                "resource_name": "target-resource",
                **self._get_time_range_params(),
            },
            app=mock.MagicMock(app_code=app_code),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["alarm_id"] == "alarm-target"
        assert result["data"]["results"][0]["resource_name"] == "target-resource"

    def test_filter_by_resource_name_with_resource_id_prefix(self, request_view, fake_gateway):
        app_code = "bk-test-app"
        target_resource = G(Resource, id=120001, gateway=fake_gateway, name="target-resource-prefix")
        other_resource = G(Resource, id=1200019, gateway=fake_gateway, name="other-resource-prefix")

        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=target_resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-target-prefix",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": target_resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )
        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=other_resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-other-prefix",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": other_resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": app_code},
            data={
                "gateway_name": fake_gateway.name,
                "resource_name": "target-resource-prefix",
                **self._get_time_range_params(),
            },
            app=mock.MagicMock(app_code=app_code),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["alarm_id"] == "alarm-target-prefix"
        assert result["data"]["results"][0]["resource_id"] == target_resource.id

    def test_reject_resource_name_without_gateway_name(self, request_view):
        app_code = "bk-test-app"

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": app_code},
            data={
                "resource_name": "target-resource",
                **self._get_time_range_params(),
            },
            app=mock.MagicMock(app_code=app_code),
        )

        assert resp.status_code == 400


class TestAppRequestLogListApi:
    def _get_time_range_params(self):
        now = int(time.time())
        return {
            "time_start": now - 3600,
            "time_end": now - 60,
        }

    def test_list(self, request_view, mocker):
        mock_search_logs = mocker.patch(
            "apigateway.apis.v2.inner.views.LogSearchClient.search_logs",
            return_value=(
                1,
                [
                    {
                        "request_id": "req-001",
                        "timestamp": 1751366500,
                        "gateway_name": "bk-user-api",
                        "stage": "prod",
                        "resource_id": 12,
                        "resource_name": "list_users",
                        "method": "GET",
                        "http_host": "bk-user-api.example.com",
                        "http_path": "/prod/users",
                        "status": 200,
                        "request_duration": 32,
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
                        "response_desc": "OK",
                        "backend_host": "private-backend.example.com",
                    }
                ],
            ),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "bk-test-app"},
            data=self._get_time_range_params(),
            app=mock.MagicMock(app_code="bk-test-app"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert set(result["data"]) == {"count", "results"}
        assert result["data"]["count"] == 1
        record = result["data"]["results"][0]
        assert record["request_id"] == "req-001"
        assert record["gateway_name"] == "bk-user-api"
        assert record["llm_summary"] == mock_search_logs.return_value[1][0]["llm_summary"]
        assert "backend_host" not in record
        assert "llm_summary" in inner_views.AppRequestLogListApi._output_fields
        mock_search_logs.assert_called_once()

    def test_list_returns_null_llm_summary_for_standard_log(self, request_view, mocker):
        mocker.patch(
            "apigateway.apis.v2.inner.views.LogSearchClient.search_logs",
            return_value=(1, [{"request_id": "req-001"}]),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "bk-test-app"},
            data=self._get_time_range_params(),
            app=mock.MagicMock(app_code="bk-test-app"),
        )

        assert resp.status_code == 200
        assert resp.json()["data"]["results"][0]["llm_summary"] is None

    def test_allow_path_app_code_different_from_request_app(self, request_view, mocker):
        mock_search_logs = mocker.patch(
            "apigateway.apis.v2.inner.views.LogSearchClient.search_logs",
            return_value=(0, []),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "another-app"},
            data=self._get_time_range_params(),
            app=mock.MagicMock(app_code="current-app"),
        )

        assert resp.status_code == 200
        mock_search_logs.assert_called_once()

    @pytest.mark.parametrize(
        "case",
        [
            "missing_time_range",
            "time_start_too_old",
            "time_end_not_greater",
            "time_end_in_future",
        ],
    )
    def test_reject_invalid_time_range(self, request_view, case):
        now = int(time.time())
        data = {
            "missing_time_range": {},
            "time_start_too_old": {"time_start": now - 181 * 24 * 3600, "time_end": now - 60},
            "time_end_not_greater": {"time_start": now - 3600, "time_end": now - 3600},
            "time_end_in_future": {"time_start": now - 3600, "time_end": now + 60},
        }[case]

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "current-app"},
            data=data,
            app=mock.MagicMock(app_code="current-app"),
        )
        assert resp.status_code == 400

    def test_reject_limit_greater_than_100(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "current-app"},
            data={**self._get_time_range_params(), "limit": 101},
            app=mock.MagicMock(app_code="current-app"),
        )
        assert resp.status_code == 400


class TestMCPServerListApi:
    """测试 MCPServerListApi - 获取全量的 MCPServer 列表"""

    @pytest.mark.parametrize("order_by", ["unknown", "-unknown", "id,name"])
    def test_list_rejects_invalid_order_by(self, request_view, order_by):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"order_by": order_by},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 400

    @pytest.mark.parametrize("limit", [0, 1001, "invalid"])
    def test_list_rejects_invalid_limit(self, request_view, limit):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"limit": limit},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 400

    def test_list_accepts_limit_1000(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"limit": 1000},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200

    def test_list_rejects_unsupported_fields(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"fields": "unknown,z"},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 400

    def test_list_filters_by_gateway_tenant(self, request_view, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True
        gateways = [
            G(
                Gateway,
                name="global-gateway",
                status=GatewayStatusEnum.ACTIVE.value,
                tenant_mode=TenantModeEnum.GLOBAL.value,
                tenant_id="",
            ),
            G(
                Gateway,
                name="tenant-a-gateway",
                status=GatewayStatusEnum.ACTIVE.value,
                tenant_mode=TenantModeEnum.SINGLE.value,
                tenant_id="tenant-a",
            ),
            G(
                Gateway,
                name="tenant-b-gateway",
                status=GatewayStatusEnum.ACTIVE.value,
                tenant_mode=TenantModeEnum.SINGLE.value,
                tenant_id="tenant-b",
            ),
        ]
        for gateway in gateways:
            stage = G(Stage, gateway=gateway, status=StageStatusEnum.ACTIVE.value)
            G(
                MCPServer,
                gateway=gateway,
                stage=stage,
                name=f"{gateway.name}-mcp",
                status=MCPServerStatusEnum.ACTIVE.value,
            )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"fields": "name", "order_by": "name"},
            app=mock.MagicMock(app_code="test"),
            HTTP_X_BK_TENANT_ID="tenant-a",
        )

        assert resp.status_code == 200
        assert [item["name"] for item in resp.json()["data"]["results"]] == [
            "global-gateway-mcp",
            "tenant-a-gateway-mcp",
        ]

    def test_list_requires_tenant_header_in_multi_tenant_mode(self, request_view, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 400

    def test_list_with_dynamic_fields_skips_unneeded_context_building(self, request_view, fake_gateway, mocker):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save(update_fields=["status"])
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="test-mcp-server",
            title="Test MCP Server",
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )
        build_list_context = mocker.patch.object(
            inner_views.MCPServerHandler, "build_list_context", side_effect=AssertionError("unexpected context build")
        )
        get_prompts_count_map = mocker.patch.object(
            inner_views.MCPServerHandler,
            "get_prompts_count_map",
            side_effect=AssertionError("unexpected context build"),
        )
        build_categories_map = mocker.patch.object(
            inner_views.MCPServerHandler,
            "build_categories_map",
            side_effect=AssertionError("unexpected context build"),
        )
        get_least_privileges_by_server = mocker.patch.object(
            inner_views.MCPServerHandler,
            "get_least_privileges_by_server",
            side_effect=AssertionError("unexpected context build"),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"fields": " name, title,name "},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        assert resp.json()["data"]["results"] == [
            {
                "name": "test-mcp-server",
                "title": "Test MCP Server",
            }
        ]

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"fields": "id,protocol_type"},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        assert resp.json()["data"]["results"] == [
            {
                "id": mcp_server.id,
                "protocol_type": MCPServerProtocolTypeEnum.SSE.value,
            }
        ]
        build_list_context.assert_not_called()
        get_prompts_count_map.assert_not_called()
        build_categories_map.assert_not_called()
        get_least_privileges_by_server.assert_not_called()

    @pytest.mark.parametrize(
        ("fields", "expected_helper"),
        [
            ("stage,gateway", "build_list_context"),
            ("prompts_count", "get_prompts_count_map"),
            ("categories", "build_categories_map"),
            ("url", "get_least_privileges_by_server"),
        ],
    )
    def test_list_with_dynamic_fields_builds_only_required_context(
        self, request_view, fake_gateway, mocker, fields, expected_helper
    ):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save(update_fields=["status"])
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )
        helpers = {
            "build_list_context": mocker.patch.object(
                inner_views.MCPServerHandler,
                "build_list_context",
                return_value={
                    "stages": {stage.id: {"id": stage.id, "name": stage.name}},
                    "gateways": {fake_gateway.id: {"id": fake_gateway.id, "name": fake_gateway.name}},
                },
            ),
            "get_prompts_count_map": mocker.patch.object(
                inner_views.MCPServerHandler, "get_prompts_count_map", return_value={mcp_server.id: 1}
            ),
            "build_categories_map": mocker.patch.object(
                inner_views.MCPServerHandler, "build_categories_map", return_value={mcp_server.id: []}
            ),
            "get_least_privileges_by_server": mocker.patch.object(
                inner_views.MCPServerHandler, "get_least_privileges_by_server", return_value={}
            ),
        }

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"fields": fields},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        assert set(resp.json()["data"]["results"][0]) == set(fields.split(","))
        for helper_name, helper in helpers.items():
            if helper_name == expected_helper:
                helper.assert_called_once()
            else:
                helper.assert_not_called()

    def test_list_uses_server_scoped_least_privileges_for_urls(self, request_view, fake_gateway, mocker):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save(update_fields=["status"])
        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        application_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="application-server",
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            oauth2_public_client_enabled=False,
        )
        user_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="user-server",
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            oauth2_public_client_enabled=False,
        )
        get_least_privileges_by_server = mocker.patch.object(
            inner_views.MCPServerHandler,
            "get_least_privileges_by_server",
            return_value={
                application_server.id: MCPServerLeastPrivilegeEnum.APPLICATION.value,
                user_server.id: MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value,
            },
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"fields": "id,url", "order_by": "id"},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        results = {item["id"]: item["url"] for item in resp.json()["data"]["results"]}
        assert results[application_server.id].endswith("/application/sse/")
        assert results[user_server.id].endswith("/sse/")
        assert "/application/" not in results[user_server.id]
        get_least_privileges_by_server.assert_called_once()

    def test_list_public_active_mcp_servers(self, request_view, fake_gateway):
        """测试获取活跃的 MCPServer 列表"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.is_official = True
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)

        # 创建公开且活跃的 MCPServer
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="test-mcp-server",
            title="Test MCP Server",
            description="Test Description",
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="tool1",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert "results" in result["data"]
        assert len(result["data"]["results"]) == 1
        assert result["data"]["results"][0]["id"] == mcp_server.id
        assert result["data"]["results"][0]["name"] == "test-mcp-server"
        assert result["data"]["results"][0]["protocol_type"] == MCPServerProtocolTypeEnum.SSE.value

    def test_list_includes_all_active_mcp_servers(self, request_view, fake_gateway):
        """测试返回所有活跃的 MCPServer（包括公开和非公开）"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.is_official = True
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)

        # 使用唯一的时间戳作为名称后缀
        suffix = str(int(time.time() * 1000))

        # 创建一个公开的 MCPServer 和一个非公开的 MCPServer
        public_name = f"public-mcp-{suffix}"
        private_name = f"private-mcp-{suffix}"

        MCPServer.objects.create(
            gateway=fake_gateway,
            stage=stage,
            name=public_name,
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )
        MCPServer.objects.create(
            gateway=fake_gateway,
            stage=stage,
            name=private_name,
            is_public=False,  # 非公开
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        # Inner API 返回所有活跃的 MCPServer（包括公开和非公开）
        result_names = [item["name"] for item in result["data"]["results"]]
        assert public_name in result_names
        assert private_name in result_names

    def test_list_excludes_inactive_mcp_servers(self, request_view, fake_gateway, mocker):
        """测试不返回未启用的 MCPServer"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)

        # 创建未启用的 MCPServer
        inactive_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="inactive-mcp-server",
            is_public=True,
            status=MCPServerStatusEnum.INACTIVE.value,  # 未启用
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        # 确保未启用的 MCPServer 不在结果中
        result_ids = [item["id"] for item in result["data"]["results"]]
        assert inactive_mcp_server.id not in result_ids

    def test_list_excludes_inactive_gateway_mcp_servers(self, request_view, fake_gateway, mocker):
        """测试不返回网关未启用的 MCPServer"""
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value  # 网关未启用
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)

        inactive_gateway_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="test-mcp-server-inactive-gw",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        # 确保网关未启用的 MCPServer 不在结果中
        result_ids = [item["id"] for item in result["data"]["results"]]
        assert inactive_gateway_mcp_server.id not in result_ids

    def test_list_excludes_inactive_stage_mcp_servers(self, request_view, fake_gateway, mocker):
        """测试不返回环境未启用的 MCPServer"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.INACTIVE.value)  # 环境未启用

        inactive_stage_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="test-mcp-server-inactive-stage",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        # 确保环境未启用的 MCPServer 不在结果中
        result_ids = [item["id"] for item in result["data"]["results"]]
        assert inactive_stage_mcp_server.id not in result_ids

    def test_list_with_keyword_filter(self, request_view, fake_gateway):
        """测试使用关键字筛选 MCPServer"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)

        # 创建两个 MCPServer
        mcp_server1 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="hello-world",
            title="Hello World",
            description="A hello world mcp server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )
        G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="another-server",
            title="Another Server",
            description="Another mcp server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        # 使用关键字筛选
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            data={"keyword": "hello"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]["results"]) == 1
        assert result["data"]["results"][0]["id"] == mcp_server1.id


class TestMCPServerLookupApi:
    def test_lookup_filters_by_gateway_tenant(self, request_view, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True
        gateways = [
            G(
                Gateway,
                name="global-lookup-gateway",
                status=GatewayStatusEnum.ACTIVE.value,
                tenant_mode=TenantModeEnum.GLOBAL.value,
                tenant_id="",
            ),
            G(
                Gateway,
                name="tenant-a-lookup-gateway",
                status=GatewayStatusEnum.ACTIVE.value,
                tenant_mode=TenantModeEnum.SINGLE.value,
                tenant_id="tenant-a",
            ),
            G(
                Gateway,
                name="tenant-b-lookup-gateway",
                status=GatewayStatusEnum.ACTIVE.value,
                tenant_mode=TenantModeEnum.SINGLE.value,
                tenant_id="tenant-b",
            ),
        ]
        mcp_server_names = []
        for gateway in gateways:
            stage = G(Stage, gateway=gateway, status=StageStatusEnum.ACTIVE.value)
            mcp_server = G(
                MCPServer,
                gateway=gateway,
                stage=stage,
                name=f"{gateway.name}-mcp",
                status=MCPServerStatusEnum.ACTIVE.value,
            )
            mcp_server_names.append(mcp_server.name)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.lookup",
            data={"names": ",".join(mcp_server_names), "fields": "name"},
            app=mock.MagicMock(app_code="test"),
            HTTP_X_BK_TENANT_ID="tenant-a",
        )

        assert resp.status_code == 200
        assert {item["name"] for item in resp.json()["data"]} == {
            "global-lookup-gateway-mcp",
            "tenant-a-lookup-gateway-mcp",
        }

    def test_lookup_requires_tenant_header_in_multi_tenant_mode(self, request_view, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.lookup",
            data={"names": "missing"},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 400

    def test_lookup_with_ids_returns_unpaginated_results(self, request_view, fake_gateway):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.is_official = True
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)

        mcp_server1 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="server-one",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )
        mcp_server2 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="server-two",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )
        mcp_server3 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="server-three",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.lookup",
            data={"ids": f"{mcp_server1.id},{mcp_server3.id}", "fields": "id,name"},
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert isinstance(result["data"], list)
        assert {item["id"] for item in result["data"]} == {mcp_server1.id, mcp_server3.id}
        assert mcp_server2.id not in {item["id"] for item in result["data"]}
        assert all(set(item) == {"id", "name"} for item in result["data"])

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.lookup",
            data={
                "ids": f"{mcp_server1.id},{mcp_server2.id}",
                "names": f"{mcp_server2.name},{mcp_server3.name}",
                "fields": "id",
            },
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == [{"id": mcp_server2.id}]

    def test_lookup_with_names_uses_exact_match_and_ignores_missing_names(self, request_view, fake_gateway):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        private_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="private-server",
            title="Private Server",
            is_public=False,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="unrequested-server",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.lookup",
            data={"names": "private-server,missing-server", "fields": "id,title"},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 200
        results = resp.json()["data"]
        assert [item["id"] for item in results] == [private_mcp_server.id]
        assert results[0]["title"] == "Private Server"

    @pytest.mark.parametrize("data", [{}, {"ids": ""}, {"names": ", ,"}])
    def test_lookup_rejects_missing_or_empty_lookup_keys(self, request_view, data):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.lookup",
            data=data,
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 400

    def test_lookup_rejects_invalid_ids(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.lookup",
            data={"ids": "abc,def"},
            app=mock.MagicMock(app_code="test"),
        )

        assert resp.status_code == 400


class TestMCPServerListOutputApi:
    def test_list_returns_oauth2_public_client_enabled_true(self, request_view, fake_gateway):
        """测试 MCPServer 列表接口返回 oauth2_public_client_enabled=True"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.is_official = True
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="oauth2-enabled-mcp",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            oauth2_public_client_enabled=True,
            oauth2_personal_client_enabled=True,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        mcp_data = next(
            (item for item in result["data"]["results"] if item["id"] == mcp_server.id),
            None,
        )
        assert mcp_data is not None
        assert mcp_data["oauth2_public_client_enabled"] is True
        assert mcp_data["oauth2_personal_client_enabled"] is True

    def test_list_returns_oauth2_public_client_enabled_false(self, request_view, fake_gateway):
        """测试 MCPServer 列表接口返回 oauth2_public_client_enabled=False"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.is_official = True
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="oauth2-disabled-mcp",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            oauth2_public_client_enabled=False,
            oauth2_personal_client_enabled=False,
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        mcp_data = next(
            (item for item in result["data"]["results"] if item["id"] == mcp_server.id),
            None,
        )
        assert mcp_data is not None
        assert mcp_data["oauth2_public_client_enabled"] is False
        assert mcp_data["oauth2_personal_client_enabled"] is False

    def test_list_returns_tool_names(self, request_view, fake_gateway):
        """测试 MCPServer 列表接口返回 tool_names（含重命名场景）"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        GatewayMember.objects.update_or_create(
            gateway=fake_gateway,
            username="admin",
            defaults={"role": GatewayRoleEnum.ADMINISTRATOR.value},
        )
        fake_gateway.is_official = True
        fake_gateway.save()

        stage = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=stage,
            name="tool-names-mcp",
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            protocol_type=MCPServerProtocolTypeEnum.SSE.value,
            _resource_names="res1;res2@custom_tool2",
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.mcp_server.list",
            app=mock.MagicMock(app_code="test"),
        )
        result = resp.json()

        assert resp.status_code == 200
        mcp_data = next(
            (item for item in result["data"]["results"] if item["id"] == mcp_server.id),
            None,
        )
        assert mcp_data is not None
        assert "tool_names" in mcp_data
        assert mcp_data["tool_names"] == ["res1", "custom_tool2"]
        assert mcp_data["resource_names"] == ["res1", "res2"]


def test_v2_inner_does_not_import_shared_api_mcp_module():
    shared_api_mcp_module = ".".join(["apigateway", "apis", "v2", "mcp_server"])

    assert not any(getattr(obj, "__module__", "") == shared_api_mcp_module for obj in inner_views.__dict__.values())
    assert not any(
        getattr(obj, "__module__", "") == shared_api_mcp_module for obj in inner_serializers.__dict__.values()
    )


class TestPermissionApplyRecordOperateApi:
    def test_cancel_gateway_permission_apply(self, request_view, fake_gateway, mocker):
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            status=ApplyStatusEnum.PENDING.value,
        )
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="applicant",
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
        )
        mock_audit = mocker.patch("apigateway.biz.personal_workbench.permission.Auditor.record_permission_op_success")

        response = request_view(
            method="POST",
            view_name="openapi.v2.inner.permission.apply-record-cancel",
            path_params={"record_id": record.id},
            data={"target_app_code": "test-app", "operated_by": "operator"},
            app=mock.MagicMock(app_code="paas"),
        )

        assert response.status_code == 204
        apply.refresh_from_db()
        record.refresh_from_db()
        assert apply.status == ApplyStatusEnum.CANCELED.value
        assert record.status == ApplyStatusEnum.CANCELED.value
        assert mock_audit.call_args.kwargs["username"] == "operator"

    def test_delete_gateway_permission_apply(self, request_view, fake_gateway, mocker):
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="test-app",
            status=ApplyStatusEnum.CANCELED.value,
        )
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="test-app",
            applied_by="applicant",
            status=ApplyStatusEnum.CANCELED.value,
            apply_record_id=record.id,
        )
        mocker.patch("apigateway.biz.personal_workbench.permission.Auditor.record_permission_op_success")

        response = request_view(
            method="DELETE",
            view_name="openapi.v2.inner.permission.apply-record-detail",
            path_params={"record_id": record.id},
            QUERY_STRING="target_app_code=test-app&operated_by=operator",
            app=mock.MagicMock(app_code="paas"),
        )

        assert response.status_code == 204
        assert not AppPermissionApply.objects.filter(id=apply.id).exists()
        assert not AppPermissionRecord.objects.filter(id=record.id).exists()

    def test_cancel_mcp_permission_apply(self, request_view, fake_gateway, fake_stage, mocker):
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="mcp-server-cancel",
        )
        apply = G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="test-app",
            applied_by="applicant",
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )
        mock_audit = mocker.patch(
            "apigateway.biz.personal_workbench.permission.Auditor.record_mcp_server_permission_op_success"
        )

        response = request_view(
            method="POST",
            view_name="openapi.v2.inner.mcp_server.permission.apply-record-cancel",
            path_params={"record_id": apply.id},
            data={"target_app_code": "test-app", "operated_by": "operator"},
            app=mock.MagicMock(app_code="paas"),
        )

        assert response.status_code == 204
        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.CANCELED.value
        assert mock_audit.call_args.kwargs["username"] == "operator"

    def test_delete_mcp_permission_apply(self, request_view, fake_gateway, fake_stage, mocker):
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="mcp-server-delete-canceled",
        )
        apply = G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="test-app",
            applied_by="applicant",
            status=MCPServerAppPermissionApplyStatusEnum.CANCELED.value,
            is_deleted=False,
        )
        mocker.patch("apigateway.biz.personal_workbench.permission.Auditor.record_mcp_server_permission_op_success")

        response = request_view(
            method="DELETE",
            view_name="openapi.v2.inner.mcp_server.permission.apply-record-detail",
            path_params={"record_id": apply.id},
            QUERY_STRING="target_app_code=test-app&operated_by=operator",
            app=mock.MagicMock(app_code="paas"),
        )

        assert response.status_code == 204
        assert not MCPServerAppPermissionApply.objects.filter(id=apply.id).exists()

    @pytest.mark.parametrize("permission_type", ["gateway", "mcp"])
    def test_cancel_permission_apply_is_scoped_to_target_app(
        self,
        permission_type,
        request_view,
        fake_gateway,
        fake_stage,
    ):
        if permission_type == "gateway":
            record = G(
                AppPermissionRecord,
                gateway=fake_gateway,
                bk_app_code="target-app",
                status=ApplyStatusEnum.PENDING.value,
            )
            apply = G(
                AppPermissionApply,
                gateway=fake_gateway,
                bk_app_code="target-app",
                applied_by="applicant",
                status=ApplyStatusEnum.PENDING.value,
                apply_record_id=record.id,
            )
            view_name = "openapi.v2.inner.permission.apply-record-cancel"
            record_id = record.id
        else:
            mcp_server = G(
                MCPServer,
                gateway=fake_gateway,
                stage=fake_stage,
                name="mcp-server-app-scope",
            )
            apply = G(
                MCPServerAppPermissionApply,
                mcp_server=mcp_server,
                bk_app_code="target-app",
                applied_by="applicant",
                status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
                is_deleted=False,
            )
            view_name = "openapi.v2.inner.mcp_server.permission.apply-record-cancel"
            record_id = apply.id

        response = request_view(
            method="POST",
            view_name=view_name,
            path_params={"record_id": record_id},
            data={"target_app_code": "other-app", "operated_by": "operator"},
            app=mock.MagicMock(app_code="paas"),
        )

        assert response.status_code == 404
        apply.refresh_from_db()
        assert apply.status in {
            ApplyStatusEnum.PENDING.value,
            MCPServerAppPermissionApplyStatusEnum.PENDING.value,
        }


@pytest.mark.parametrize("surface", ["create", "list", "retrieve"])
@pytest.mark.parametrize(
    ("ticket_id", "ticket_template", "expected_itsm_url"),
    [
        ("itsm-001", "https://itsm.example.com/ticket/{ticket_id}", "https://itsm.example.com/ticket/itsm-001"),
        ("", "https://itsm.example.com/ticket/{ticket_id}", ""),
        ("itsm-001", "", ""),
    ],
)
def test_api_permission_approval_url(
    surface, ticket_id, ticket_template, expected_itsm_url, request_view, fake_gateway, settings, mocker
):
    settings.DASHBOARD_FE_URL = "https://dashboard.example.com"
    settings.BK_ITSM4_TICKET_URL_TEMPLATE = ticket_template
    record = G(
        AppPermissionRecord,
        gateway=fake_gateway,
        bk_app_code="test-app",
        grant_dimension="api",
        status="pending",
        itsm_ticket_id=ticket_id,
    )
    kwargs = {
        "method": "GET",
        "data": {"target_app_code": "test-app"},
        "app": mock.MagicMock(app_code="test"),
    }
    if surface == "create":
        mocker.patch(
            "apigateway.apis.v2.inner.views.PermissionDimensionManager.get_manager"
        ).return_value.create_apply_record.return_value = record
        mocker.patch("apigateway.apis.v2.inner.views.apply_async_on_commit")
        kwargs.update(
            method="POST",
            view_name="openapi.v2.inner.gateway.permission.apply",
            path_params={"gateway_name": fake_gateway.name},
            data={"target_app_code": "test-app", "grant_dimension": "api", "expire_days": 180},
        )
    elif surface == "list":
        kwargs["view_name"] = "openapi.v2.inner.permission.apply-records"
    else:
        kwargs.update(
            view_name="openapi.v2.inner.permission.apply-record-detail",
            path_params={"record_id": record.id},
        )

    response = request_view(**kwargs)
    assert response.status_code == (201 if surface == "create" else 200), response.content
    data = response.json()["data"]
    if surface == "list":
        data = data["results"][0]
    assert data["itsm_ticket_id"] == ticket_id
    assert data["itsm_ticket_url"] == expected_itsm_url
    assert data["approval_url"] == (
        expected_itsm_url or f"https://dashboard.example.com/{fake_gateway.id}/permission/apply"
    )
