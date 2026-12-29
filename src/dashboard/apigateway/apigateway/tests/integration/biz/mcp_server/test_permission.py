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

import pytest
from ddf import G

from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.bk_itsm.constants import DEFAULT_ITSM_SYSTEM_CODE
from apigateway.apps.bk_itsm.models import ItsmSystemConfig
from apigateway.apps.mcp_server.constants import (
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import GrantTypeEnum
from apigateway.apps.permission.models import AppResourcePermission
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.mcp_server import MCPServerHandler, MCPServerPermissionHandler
from apigateway.common.error_codes import APIError, error_codes
from apigateway.common.exceptions import RequestValidationError
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, ResourceVersion, Stage
from apigateway.utils.time import NeverExpiresTime, now_datetime

pytestmark = pytest.mark.django_db


class TestMCPServerPermissionHandler:
    @pytest.mark.parametrize(
        ("apply_status", "is_deleted", "grant_type", "handled_by", "expected_status", "expected_action"),
        [
            (None, False, None, "", "need_apply", "apply"),
            ("pending", False, None, "reviewer", "pending", ""),
            ("pending", False, None, "", "pending", ""),
            ("rejected", False, None, "reviewer", "rejected", "apply"),
            ("canceled", False, None, "reviewer", "need_apply", "apply"),
            ("approved", False, None, "reviewer", "approved", ""),
            ("pending", True, None, "deleted-reviewer", "need_apply", "apply"),
            ("approved", True, None, "deleted-reviewer", "need_apply", "apply"),
            (None, False, "grant", "", "owned", ""),
            ("pending", False, "grant", "reviewer", "owned", ""),
            ("rejected", False, "grant", "reviewer", "owned", ""),
            ("canceled", False, "grant", "reviewer", "owned", ""),
            ("approved", False, "apply", "reviewer", "owned", ""),
            ("approved", True, "apply", "deleted-reviewer", "owned", ""),
        ],
    )
    def test_get_permissions_decisions(
        self,
        fake_gateway,
        fake_stage,
        apply_status,
        is_deleted,
        grant_type,
        handled_by,
        expected_status,
        expected_action,
    ):
        fake_gateway.members.all().delete()
        G(GatewayMember, gateway=fake_gateway, username="admin", role=GatewayRoleEnum.ADMINISTRATOR.value)
        G(GatewayMember, gateway=fake_gateway, username="operator", role=GatewayRoleEnum.OPERATOR.value)
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        if apply_status:
            G(
                MCPServerAppPermissionApply,
                bk_app_code="target-app",
                mcp_server=mcp_server,
                status=apply_status,
                handled_by=handled_by,
                itsm_ticket_id="selected-ticket",
                is_deleted=is_deleted,
            )
        if grant_type:
            G(MCPServerAppPermission, bk_app_code="target-app", mcp_server=mcp_server, grant_type=grant_type)

        permissions = MCPServerPermissionHandler.get_permissions("target-app", [mcp_server])

        selected_apply = apply_status is not None and not is_deleted
        assert permissions == {
            mcp_server.id: {
                "status": expected_status,
                "action": expected_action,
                "expires_in": None,
                "handled_by": [handled_by] if selected_apply and handled_by else ["admin", "operator"],
                "itsm_ticket_id": "selected-ticket" if selected_apply else "",
                "mcp_server_id": mcp_server.id,
                "gateway_id": fake_gateway.id,
                "tenant_mode": fake_gateway.tenant_mode,
                "tenant_id": fake_gateway.tenant_id,
            }
        }

    @pytest.mark.parametrize(("newest_handler", "oldest_handler"), [("recent", "old"), ("recent", ""), ("", "old")])
    def test_get_permissions_keeps_latest_ticket_and_historical_handler(
        self, fake_gateway, fake_stage, newest_handler, oldest_handler
    ):
        fake_gateway.members.all().delete()
        G(GatewayMember, gateway=fake_gateway, username="fallback", role=GatewayRoleEnum.OPERATOR.value)
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        now = now_datetime()
        for days, status, handler, ticket, deleted in [
            (0, "approved", "deleted", "deleted-ticket", True),
            (1, "pending", newest_handler, "latest-ticket", False),
            (2, "rejected", oldest_handler, "historical-ticket", False),
        ]:
            G(
                MCPServerAppPermissionApply,
                bk_app_code="target-app",
                mcp_server=mcp_server,
                applied_time=now - datetime.timedelta(days=days),
                status=status,
                handled_by=handler,
                itsm_ticket_id=ticket,
                is_deleted=deleted,
            )
        # 更早的其他应用申请不能覆写目标应用的处理人。
        G(
            MCPServerAppPermissionApply,
            bk_app_code="other-app",
            mcp_server=mcp_server,
            applied_time=now - datetime.timedelta(days=3),
            status="approved",
            handled_by="other-reviewer",
            itsm_ticket_id="other-ticket",
        )
        G(MCPServerAppPermission, bk_app_code="other-app", mcp_server=mcp_server)

        permission = MCPServerPermissionHandler.get_permissions("target-app", [mcp_server])[mcp_server.id]

        assert permission["status"] == "pending"
        assert permission["action"] == ""
        assert permission["itsm_ticket_id"] == "latest-ticket"
        assert permission["handled_by"] == ([oldest_handler] if oldest_handler else ["fallback"])

    @pytest.mark.parametrize("server_count", [1, 8])
    def test_get_permissions_batches_queries(self, fake_gateway, fake_stage, django_assert_num_queries, server_count):
        for index in range(server_count):
            mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
            G(
                MCPServerAppPermissionApply,
                bk_app_code="target-app",
                mcp_server=mcp_server,
                status="pending",
                handled_by=f"reviewer-{index}",
                itsm_ticket_id=f"ticket-{index}",
            )
        servers = list(MCPServer.objects.filter(gateway=fake_gateway).select_related("gateway"))
        excluded_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        G(MCPServerAppPermission, bk_app_code="target-app", mcp_server=excluded_server)

        with django_assert_num_queries(3):
            permissions = MCPServerPermissionHandler.get_permissions("target-app", servers)

        assert set(permissions) == {server.id for server in servers}
        assert all(permission["status"] == "pending" for permission in permissions.values())
        assert all(permission["action"] == "" for permission in permissions.values())
        assert {permission["handled_by"][0] for permission in permissions.values()} == {
            f"reviewer-{index}" for index in range(server_count)
        }
        assert {permission["itsm_ticket_id"] for permission in permissions.values()} == {
            f"ticket-{index}" for index in range(server_count)
        }

    def test_get_permissions_without_approvers(self, fake_gateway, fake_stage):
        fake_gateway.members.all().delete()
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        permission = MCPServerPermissionHandler.get_permissions("target-app", [mcp_server])[mcp_server.id]

        assert permission["handled_by"] == []
        assert permission["status"] == "need_apply"
        assert permission["action"] == "apply"
        assert permission["itsm_ticket_id"] == ""

    def test_get_permissions_does_not_use_a_historical_ticket(self, fake_gateway, fake_stage):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        now = now_datetime()
        G(
            MCPServerAppPermissionApply,
            bk_app_code="target-app",
            mcp_server=mcp_server,
            applied_time=now - datetime.timedelta(days=1),
            status="approved",
            itsm_ticket_id="historical-ticket",
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="target-app",
            mcp_server=mcp_server,
            applied_time=now,
            status="pending",
            itsm_ticket_id="",
        )

        permission = MCPServerPermissionHandler.get_permissions("target-app", [mcp_server])[mcp_server.id]

        assert permission["status"] == "pending"
        assert permission["action"] == ""
        assert permission["itsm_ticket_id"] == ""

    def test_get_permissions_empty(self, django_assert_num_queries):
        with django_assert_num_queries(0):
            assert MCPServerPermissionHandler.get_permissions("target-app", []) == {}

    def test_create_apply_should_only_dispatch_newly_created_applies(self, mocker, fake_gateway, fake_stage):
        mcp_server_1 = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        mcp_server_2 = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)

        unrelated_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=unrelated_mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
        )

        mock_dispatch = mocker.patch.object(MCPServerPermissionHandler, "_create_itsm_tickets_for_applies")

        applies = MCPServerPermissionHandler.create_apply(
            bk_app_code="test-app",
            mcp_server_ids=[mcp_server_1.id, mcp_server_2.id],
            reason="for test",
            applied_by="tester",
        )

        apply_ids = sorted(applies.values_list("id", flat=True))
        assert len(apply_ids) == 2

        mock_dispatch.assert_called_once()
        dispatched_applies = mock_dispatch.call_args[0][0]
        dispatched_ids = sorted(apply.id for apply in dispatched_applies)
        assert dispatched_ids == apply_ids

    def test_create_apply_allows_gateway_without_approvers(self, mocker, fake_gateway, fake_stage):
        MCPServer.objects.filter(gateway=fake_gateway).delete()
        fake_gateway.members.all().delete()
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        mock_dispatch = mocker.patch.object(MCPServerPermissionHandler, "_create_itsm_tickets_for_applies")

        applies = MCPServerPermissionHandler.create_apply(
            bk_app_code="test-app",
            mcp_server_ids=[mcp_server.id],
            reason="for test",
            applied_by="tester",
        )

        assert list(applies.values_list("mcp_server_id", flat=True)) == [mcp_server.id]
        mock_dispatch.assert_called_once()

    @pytest.mark.parametrize(
        ("multi_tenant", "single_tenant_target", "app_tenant", "allowed"),
        [
            (True, True, ("single", "tenant-a"), True),
            (True, True, ("global", ""), True),
            (True, True, ("single", "tenant-b"), False),
            (True, False, ("single", "tenant-b"), True),
            (False, True, ("single", "tenant-b"), True),
        ],
        ids=["same-tenant", "global-app", "incompatible-app", "global-gateway", "multi-tenancy-disabled"],
    )
    def test_create_apply_checks_app_eligibility_for_the_batch(
        self, mocker, settings, fake_gateway, fake_stage, multi_tenant, single_tenant_target, app_tenant, allowed
    ):
        settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
        gateway = G(Gateway, status=GatewayStatusEnum.ACTIVE.value, tenant_mode="global", tenant_id="")
        stage = G(Stage, gateway=gateway, status=StageStatusEnum.ACTIVE.value)
        mcp_server = G(MCPServer, gateway=gateway, stage=stage, status=MCPServerStatusEnum.ACTIVE.value)
        mcp_server_ids = [mcp_server.id]
        if single_tenant_target:
            fake_gateway.tenant_mode = "single"
            fake_gateway.tenant_id = "tenant-a"
            fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
            for _ in range(2):
                mcp_server = G(
                    MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value
                )
                mcp_server_ids.append(mcp_server.id)
        lookup = mocker.patch(
            "apigateway.service.app_tenant.get_app_tenant_info",
            return_value=app_tenant,
        )
        create_tickets = mocker.patch.object(MCPServerPermissionHandler, "_create_itsm_tickets_for_applies")

        if allowed:
            applies = MCPServerPermissionHandler.create_apply(
                "test-app", mcp_server_ids, "for test", "tester", tenant_id="tenant-a" if multi_tenant else None
            )
            assert set(applies.values_list("mcp_server_id", flat=True)) == set(mcp_server_ids)
            create_tickets.assert_called_once()
        else:
            with pytest.raises(APIError) as exc:
                MCPServerPermissionHandler.create_apply(
                    "test-app", mcp_server_ids, "for test", "tester", tenant_id="tenant-a"
                )
            assert exc.value.code.code_name == "NO_PERMISSION"
            assert not MCPServerAppPermissionApply.objects.filter(bk_app_code="test-app").exists()
            create_tickets.assert_not_called()

        if multi_tenant and single_tenant_target:
            lookup.assert_called_once_with("test-app")
        else:
            lookup.assert_not_called()

    def test_create_apply_requires_app_tenant_lookup_before_writing(self, mocker, settings, fake_gateway, fake_stage):
        settings.ENABLE_MULTI_TENANT_MODE = True
        fake_gateway.tenant_mode = "single"
        fake_gateway.tenant_id = "tenant-a"
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        mocker.patch(
            "apigateway.service.app_tenant.get_app_tenant_info",
            side_effect=RuntimeError("app lookup failed"),
        )
        create_apply = mocker.patch.object(
            MCPServerAppPermissionApply.objects, "create", side_effect=AssertionError("write before tenant lookup")
        )
        create_tickets = mocker.patch.object(MCPServerPermissionHandler, "_create_itsm_tickets_for_applies")

        with pytest.raises(RuntimeError, match="app lookup failed"):
            MCPServerPermissionHandler.create_apply("test-app", [mcp_server.id], "for test", "tester")

        create_apply.assert_not_called()
        create_tickets.assert_not_called()

    def test_create_apply_should_reject_partial_invalid_mcp_server_ids(self, mocker, fake_gateway, fake_stage):
        active_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        inactive_mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.INACTIVE.value,
        )
        mock_dispatch = mocker.patch.object(MCPServerPermissionHandler, "_create_itsm_tickets_for_applies")

        with pytest.raises(error_codes.NOT_FOUND.__class__):
            MCPServerPermissionHandler.create_apply(
                bk_app_code="test-app",
                mcp_server_ids=[active_mcp_server.id, inactive_mcp_server.id],
                reason="for test",
                applied_by="tester",
            )

        assert not MCPServerAppPermissionApply.objects.filter(bk_app_code="test-app").exists()
        mock_dispatch.assert_not_called()


class TestMCPServerPermissionHandlerItsm:
    def test_create_itsm_tickets_for_applies(self, mocker, fake_gateway, fake_stage):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
            itsm_ticket_id="",
        )

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.return_value = "cb-token-mcp-001"
        helper.create_permission_apply_ticket.return_value = {"id": "itsm-001"}
        helper.extract_ticket_id.return_value = "itsm-001"
        mocker.patch("apigateway.biz.mcp_server.permission.ItsmPermissionApplyHelper", return_value=helper)

        MCPServerPermissionHandler._create_itsm_tickets_for_applies([apply])

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == "itsm-001"
        helper.create_permission_apply_ticket.assert_called_once()
        assert helper.create_permission_apply_ticket.call_args.kwargs["apply_reason"] == apply.reason
        assert helper.create_permission_apply_ticket.call_args.kwargs["tenant_id"] == "default"

    @pytest.mark.parametrize(
        ("tenant_mode", "gateway_tenant_id", "expected_tenant_id"),
        [
            ("single", "tenant-1", "tenant-1"),
            ("global", "", "system"),
        ],
    )
    def test_create_itsm_tickets_for_applies_passes_gateway_tenant_id(
        self,
        settings,
        mocker,
        fake_gateway,
        fake_stage,
        tenant_mode,
        gateway_tenant_id,
        expected_tenant_id,
    ):
        settings.ENABLE_MULTI_TENANT_MODE = True
        fake_gateway.tenant_mode = tenant_mode
        fake_gateway.tenant_id = gateway_tenant_id
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
            itsm_ticket_id="",
        )

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.return_value = "cb-token-mcp-001"
        helper.create_permission_apply_ticket.return_value = {"id": "itsm-001"}
        mocker.patch("apigateway.biz.mcp_server.permission.ItsmPermissionApplyHelper", return_value=helper)

        MCPServerPermissionHandler._create_itsm_tickets_for_applies([apply])

        assert helper.create_permission_apply_ticket.call_args.kwargs["tenant_id"] == expected_tenant_id

    def test_create_itsm_tickets_for_applies_when_not_ready(self, mocker, fake_gateway, fake_stage, caplog):
        caplog.set_level("WARNING", logger="apigateway.biz.mcp_server.permission")
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
            itsm_ticket_id="",
        )

        helper = mocker.MagicMock()
        helper.is_ready.return_value = False
        mocker.patch("apigateway.biz.mcp_server.permission.ItsmPermissionApplyHelper", return_value=helper)

        MCPServerPermissionHandler._create_itsm_tickets_for_applies([apply])

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == ""
        helper.create_permission_apply_ticket.assert_not_called()
        assert "Skip creating ITSM tickets for mcp server applies" in caplog.text
        assert "apply_count=1" in caplog.text

    def test_create_itsm_tickets_persists_callback_token_before_ticket_id(self, mocker, fake_gateway, fake_stage):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        apply = G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
            itsm_ticket_id="",
            itsm_callback_token="",
        )

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.return_value = "cb-token-mcp-001"
        helper.create_permission_apply_ticket.return_value = {"ticket": {}}
        helper.extract_ticket_id.return_value = ""
        mocker.patch("apigateway.biz.mcp_server.permission.ItsmPermissionApplyHelper", return_value=helper)

        MCPServerPermissionHandler._create_itsm_tickets_for_applies([apply])

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == ""
        assert apply.itsm_callback_token == "cb-token-mcp-001"

    @pytest.mark.parametrize("expire_days", [7, 0, None])
    def test_save_permission_expiration(self, fake_gateway, fake_stage, expire_days):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        start = now_datetime()

        MCPServerAppPermission.objects.save_permission(
            mcp_server_id=mcp_server.id,
            bk_app_code="test-app",
            grant_type=GrantTypeEnum.APPLY.value,
            expire_days=expire_days,
        )

        permission = MCPServerAppPermission.objects.get(mcp_server_id=mcp_server.id, bk_app_code="test-app")
        expires = permission.expires
        if expire_days:
            assert expires is not None
            duration = datetime.timedelta(days=expire_days)
            assert start + duration <= expires <= now_datetime() + duration
        else:
            assert expires == NeverExpiresTime.time

    def test_save_permission_updates_grant_type_for_existing_record(self, fake_gateway, fake_stage):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        MCPServerAppPermission.objects.save_permission(
            mcp_server_id=mcp_server.id,
            bk_app_code="test-app",
            grant_type=GrantTypeEnum.APPLY.value,
            expire_days=30,
        )
        MCPServerAppPermission.objects.save_permission(
            mcp_server_id=mcp_server.id,
            bk_app_code="test-app",
            grant_type=GrantTypeEnum.SYNC.value,
            expire_days=None,
        )

        permission = MCPServerAppPermission.objects.get(mcp_server_id=mcp_server.id, bk_app_code="test-app")
        assert permission.grant_type == GrantTypeEnum.SYNC.value

    def test_save_permission_with_operator_new_record(self, fake_gateway, fake_stage):
        """测试 save_permission 带 operator 参数创建新记录"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        MCPServerAppPermission.objects.save_permission(
            mcp_server_id=mcp_server.id,
            bk_app_code="test-app",
            grant_type=GrantTypeEnum.INITIALIZE.value,
            expire_days=None,
            operator="admin_user",
        )

        permission = MCPServerAppPermission.objects.get(mcp_server_id=mcp_server.id, bk_app_code="test-app")
        assert permission.created_by == "admin_user"
        assert permission.updated_by == "admin_user"

    def test_save_permission_with_operator_existing_record(self, fake_gateway, fake_stage):
        """测试 save_permission 带 operator 参数更新已有记录"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        MCPServerAppPermission.objects.save_permission(
            mcp_server_id=mcp_server.id,
            bk_app_code="test-app",
            grant_type=GrantTypeEnum.APPLY.value,
            expire_days=None,
            operator="first_user",
        )

        MCPServerAppPermission.objects.save_permission(
            mcp_server_id=mcp_server.id,
            bk_app_code="test-app",
            grant_type=GrantTypeEnum.INITIALIZE.value,
            expire_days=None,
            operator="second_user",
        )

        permission = MCPServerAppPermission.objects.get(mcp_server_id=mcp_server.id, bk_app_code="test-app")
        # created_by 保持首次写入的值，不会被覆盖
        assert permission.created_by == "first_user"
        # updated_by 应更新为新 operator
        assert permission.updated_by == "second_user"

    def test_save_permission_without_operator(self, fake_gateway, fake_stage):
        """测试 save_permission 不带 operator 参数"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        MCPServerAppPermission.objects.save_permission(
            mcp_server_id=mcp_server.id,
            bk_app_code="test-app",
            grant_type=GrantTypeEnum.INITIALIZE.value,
            expire_days=None,
        )

        permission = MCPServerAppPermission.objects.get(mcp_server_id=mcp_server.id, bk_app_code="test-app")
        assert permission.created_by is None
        assert permission.updated_by is None


class TestMCPServerPermissionAutoApprove:
    @pytest.fixture
    def server(self, fake_gateway, fake_stage):
        return G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=False,
            status=MCPServerStatusEnum.ACTIVE.value,
            permission_auto_approve_enabled=True,
            _resource_names="tool",
        )

    @pytest.fixture
    def manual_server(self, fake_gateway, fake_stage):
        return G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)

    @pytest.fixture
    def itsm_config(self, settings):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True
        config, _ = ItsmSystemConfig.objects.update_or_create(
            system_code=DEFAULT_ITSM_SYSTEM_CODE,
            defaults={
                "itsm_system_id": DEFAULT_ITSM_SYSTEM_CODE,
                "is_registered": True,
                "workflow_key_map": {"gateway": "wf-gw", "resource": "wf-resource", "mcp_server": "wf-mcp"},
            },
        )
        return config

    @pytest.mark.parametrize("bk_app_code", ["public", "personal", "v_mcp_1_test"])
    def test_auto_approve_rejects_system_managed_apps(self, server, bk_app_code):
        with pytest.raises(RequestValidationError):
            MCPServerPermissionHandler.create_apply(bk_app_code, [server.id], "test", "alice")
        assert not MCPServerAppPermissionApply.objects.filter(mcp_server=server).exists()

    def test_mixed_batch_uses_switch_at_submission(self, mocker, server, manual_server, itsm_config):
        server.gateway.members.all().delete()
        G(GatewayMember, gateway=server.gateway, username="gw-admin", role=GatewayRoleEnum.ADMINISTRATOR.value)
        create = mocker.patch("apigateway.service.bk_itsm.create_ticket", side_effect=[{"id": "t1"}, {"id": "t2"}])
        applies = MCPServerPermissionHandler.create_apply(
            "caller-app", [server.id, manual_server.id], "need access", "alice"
        )
        auto = applies.get(mcp_server=server)
        manual = applies.get(mcp_server=manual_server)
        assert auto.status == manual.status == "pending"
        assert auto.comment == "申请时 MCP Server 已开启免审批"
        assert not manual.comment
        assert not MCPServerAppPermission.objects.filter(bk_app_code="caller-app").exists()
        assert create.call_count == 2
        forms = {}
        for call in create.call_args_list:
            assert call.kwargs["operator"] == "alice"
            form = call.kwargs["form_data"]
            assert form["apply_reason"] == "need access"
            forms[form["apply_record_id"]] = form
        assert forms[auto.id]["instance_approvers"] == ["alice"]
        assert forms[auto.id]["ticket__title"].startswith("【免审批】")
        assert forms[manual.id]["instance_approvers"] == ["gw-admin"]
        assert "免审批" not in forms[manual.id]["ticket__title"]

    def test_local_approval_only_for_enabled_servers(self, mocker, settings, server, manual_server):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = False
        helper = mocker.patch("apigateway.biz.mcp_server.permission.ItsmPermissionApplyHelper")
        applies = MCPServerPermissionHandler.create_apply("caller-app", [server.id, manual_server.id], "test", "alice")
        helper.assert_not_called()
        auto = applies.get(mcp_server=server)
        assert auto.status == "approved"
        assert auto.handled_by == "system" and auto.handled_time
        assert auto.comment == "因 MCP Server 开启免审批，系统自动通过"
        assert AuditEventLog.objects.get(op_object="caller-app").comment == auto.comment
        permission = MCPServerAppPermission.objects.get(bk_app_code="caller-app")
        assert permission.mcp_server_id == server.id
        assert permission.grant_type == MCPServerAppPermissionGrantTypeEnum.APPLY.value
        manual = applies.get(mcp_server=manual_server)
        assert manual.status == "pending" and not manual.comment

    def test_local_approval_preserves_prepared_grants(self, settings, server):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = False
        version = G(ResourceVersion, gateway=server.gateway, _data=json.dumps([{"id": 11, "name": "tool"}]))
        G(Release, gateway=server.gateway, stage=server.stage, resource_version=version)
        virtual_app = MCPServerHandler._virtual_app_code(server.id, "caller-app")
        G(AppResourcePermission, gateway=server.gateway, bk_app_code=virtual_app, resource_id=12)
        MCPServerPermissionHandler.create_apply("caller-app", [server.id], "test", "alice")
        grants = AppResourcePermission.objects.filter(bk_app_code=virtual_app)
        assert set(grants.values_list("resource_id", flat=True)) == {11, 12}

    def test_local_failure_rolls_back_batch_and_allows_retry(self, mocker, settings, server, manual_server):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = False
        manual_server.permission_auto_approve_enabled = True
        manual_server.save(update_fields=["permission_auto_approve_enabled"])
        ids = [server.id, manual_server.id]
        sync = mocker.patch.object(
            MCPServerHandler, "sync_permissions", side_effect=[None, RuntimeError("sync failed")]
        )
        with pytest.raises(RuntimeError, match="sync failed"):
            MCPServerPermissionHandler.create_apply("caller-app", ids, "test", "alice")
        assert not MCPServerAppPermissionApply.objects.filter(bk_app_code="caller-app").exists()
        assert not MCPServerAppPermission.objects.filter(bk_app_code="caller-app").exists()
        assert not AuditEventLog.objects.filter(op_object="caller-app").exists()
        mocker.stop(sync)
        applies = MCPServerPermissionHandler.create_apply("caller-app", ids, "test", "alice")
        assert applies.filter(status="approved").count() == 2
        assert AuditEventLog.objects.filter(op_object="caller-app").count() == 2

    @pytest.mark.parametrize("failure", ["missing-config", "lookup-error", "missing-mcp-workflow"])
    def test_itsm_config_failure_keeps_pending(self, mocker, server, itsm_config, failure):
        if failure == "missing-config":
            itsm_config.delete()
        elif failure == "lookup-error":
            mocker.patch.object(ItsmSystemConfig.objects, "get", side_effect=RuntimeError("database unavailable"))
        else:
            itsm_config.workflow_key_map.pop("mcp_server")
            itsm_config.save(update_fields=["workflow_key_map"])
        create = mocker.patch("apigateway.service.bk_itsm.create_ticket")

        apply = MCPServerPermissionHandler.create_apply("caller-app", [server.id], "test", "alice").get()

        create.assert_not_called()
        assert apply.status == "pending" and not apply.itsm_ticket_id
        assert apply.comment == "申请时 MCP Server 已开启免审批"
        assert not MCPServerAppPermission.objects.filter(mcp_server=server).exists()
        assert not AuditEventLog.objects.filter(op_object="caller-app").exists()

    def test_ticket_failure_keeps_pending(self, mocker, server, itsm_config):
        create = mocker.patch("apigateway.service.bk_itsm.create_ticket", side_effect=TimeoutError("itsm timeout"))
        apply = MCPServerPermissionHandler.create_apply("caller-app", [server.id], "test", "alice").get()
        create.assert_called_once()
        assert apply.status == "pending" and not apply.itsm_ticket_id
        assert apply.comment == "申请时 MCP Server 已开启免审批"
        assert not MCPServerAppPermission.objects.filter(mcp_server=server).exists()
        assert not AuditEventLog.objects.filter(op_object="caller-app").exists()
