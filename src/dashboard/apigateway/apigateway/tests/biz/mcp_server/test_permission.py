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
        dispatched_ids = sorted(dispatched_applies.values_list("id", flat=True))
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

        MCPServerPermissionHandler._create_itsm_tickets_for_applies(
            MCPServerAppPermissionApply.objects.filter(id=apply.id),
            auto_approve_map={},
        )

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == "itsm-001"
        helper.create_permission_apply_ticket.assert_called_once()
        assert helper.create_permission_apply_ticket.call_args.kwargs["apply_reason"] == apply.reason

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

        MCPServerPermissionHandler._create_itsm_tickets_for_applies(
            MCPServerAppPermissionApply.objects.filter(id=apply.id),
            auto_approve_map={},
        )

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == ""
        helper.create_permission_apply_ticket.assert_not_called()
        assert "Skip creating ITSM tickets for mcp server applies" in caplog.text
        assert "apply_count=1" in caplog.text

    def test_create_itsm_tickets_for_applies_when_feature_disabled(self, mocker, settings, fake_gateway, fake_stage):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = False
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
        mocker.patch("apigateway.biz.mcp_server.permission.ItsmPermissionApplyHelper", return_value=helper)

        MCPServerPermissionHandler._create_itsm_tickets_for_applies(
            MCPServerAppPermissionApply.objects.filter(id=apply.id),
            auto_approve_map={},
        )

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == ""
        helper.is_ready.assert_not_called()
        helper.create_permission_apply_ticket.assert_not_called()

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

        MCPServerPermissionHandler._create_itsm_tickets_for_applies(
            MCPServerAppPermissionApply.objects.filter(id=apply.id),
            auto_approve_map={},
        )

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
    @staticmethod
    def _create_release(gateway, stage, resources):
        data = [
            {
                "id": idx + 1,
                "name": res["name"],
                "contexts": {
                    "resource_auth": {
                        "config": json.dumps(
                            {
                                "app_verified_required": res.get("app_verified_required", False),
                                "auth_verified_required": res.get("auth_verified_required", True),
                            }
                        )
                    }
                },
            }
            for idx, res in enumerate(resources)
        ]
        rv = G(ResourceVersion, gateway=gateway, _data=json.dumps(data))
        return G(Release, gateway=gateway, stage=stage, resource_version=rv)

    @pytest.mark.parametrize("bk_app_code", ["public", "personal", "v_mcp_1_test"])
    def test_create_apply_rejects_reserved_app_codes(self, mocker, fake_gateway, fake_stage, bk_app_code):
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        mock_dispatch = mocker.patch.object(MCPServerPermissionHandler, "_create_itsm_tickets_for_applies")

        with pytest.raises(RequestValidationError):
            MCPServerPermissionHandler.create_apply(
                bk_app_code=bk_app_code,
                mcp_server_ids=[mcp_server.id],
                reason="for test",
                applied_by="alice",
            )

        assert not MCPServerAppPermissionApply.objects.filter(bk_app_code=bk_app_code).exists()
        mock_dispatch.assert_not_called()

    def test_create_apply_itsm_mixed_batch_uses_self_approver_only_for_eligible(
        self, mocker, settings, fake_gateway, fake_stage
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True
        fake_gateway.members.all().delete()
        G(GatewayMember, gateway=fake_gateway, username="gw-admin", role=GatewayRoleEnum.ADMINISTRATOR.value)
        self._create_release(
            fake_gateway,
            fake_stage,
            [
                {"name": "tool_user", "app_verified_required": False},
                {"name": "tool_app", "app_verified_required": True},
            ],
        )

        eligible_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        manual_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=False,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        private_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=False,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        drifted_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user;tool_app",
        )

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.side_effect = lambda: "cb-token"
        helper.create_permission_apply_ticket.side_effect = [
            {"id": "ticket-1"},
            {"id": "ticket-2"},
            {"id": "ticket-3"},
            {"id": "ticket-4"},
        ]
        mocker.patch("apigateway.biz.mcp_server.permission.ItsmPermissionApplyHelper", return_value=helper)

        MCPServerPermissionHandler.create_apply(
            bk_app_code="caller-app",
            mcp_server_ids=[eligible_mcp.id, manual_mcp.id, private_mcp.id, drifted_mcp.id],
            reason="need access",
            applied_by="alice",
        )

        assert helper.create_permission_apply_ticket.call_count == 4
        approvers_by_mcp_name = {
            call.kwargs["apply_resource_names"][0]: call.kwargs["approvers"]
            for call in helper.create_permission_apply_ticket.call_args_list
        }
        assert approvers_by_mcp_name[eligible_mcp.name] == ["alice"]
        assert approvers_by_mcp_name[manual_mcp.name] == ["gw-admin"]
        assert approvers_by_mcp_name[private_mcp.name] == ["gw-admin"]
        assert approvers_by_mcp_name[drifted_mcp.name] == ["gw-admin"]

        applies_by_server = {
            apply.mcp_server_id: apply
            for apply in MCPServerAppPermissionApply.objects.filter(bk_app_code="caller-app")
        }
        assert applies_by_server[eligible_mcp.id].is_auto_approve is True
        assert applies_by_server[manual_mcp.id].is_auto_approve is False
        assert applies_by_server[private_mcp.id].is_auto_approve is False
        assert applies_by_server[drifted_mcp.id].is_auto_approve is False

    @pytest.mark.parametrize("itsm_enabled", [False, True], ids=["itsm-disabled", "itsm-not-ready"])
    def test_create_apply_local_auto_approve_fallback_and_sync(
        self, mocker, settings, fake_gateway, fake_stage, itsm_enabled
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = itsm_enabled
        self._create_release(
            fake_gateway,
            fake_stage,
            [
                {"name": "tool_user", "app_verified_required": False},
                {"name": "tool_app", "app_verified_required": True},
            ],
        )

        eligible_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        manual_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=False,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        drifted_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_app",
        )

        helper = mocker.MagicMock()
        helper.is_ready.return_value = False
        mocker.patch("apigateway.biz.mcp_server.permission.ItsmPermissionApplyHelper", return_value=helper)
        mock_audit = mocker.patch(
            "apigateway.biz.mcp_server.permission.Auditor.record_mcp_server_permission_op_success"
        )

        applies = MCPServerPermissionHandler.create_apply(
            bk_app_code="caller-app",
            mcp_server_ids=[eligible_mcp.id, manual_mcp.id, drifted_mcp.id],
            reason="local fallback",
            applied_by="alice",
        )

        applies_by_server = {apply.mcp_server_id: apply for apply in applies}

        eligible_apply = applies_by_server[eligible_mcp.id]
        assert eligible_apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value
        assert eligible_apply.is_auto_approve is True
        assert eligible_apply.handled_by == "system"
        assert eligible_apply.handled_time is not None

        perm = MCPServerAppPermission.objects.get(mcp_server=eligible_mcp, bk_app_code="caller-app")
        assert perm.grant_type == MCPServerAppPermissionGrantTypeEnum.APPLY.value
        assert AppResourcePermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code=MCPServerHandler._virtual_app_code(eligible_mcp.id, "caller-app"),
            resource_id=1,
        ).exists()
        mock_audit.assert_called_once()

        for pending_mcp in (manual_mcp, drifted_mcp):
            pending_apply = applies_by_server[pending_mcp.id]
            assert pending_apply.status == MCPServerAppPermissionApplyStatusEnum.PENDING.value
            assert pending_apply.is_auto_approve is False
            assert not MCPServerAppPermission.objects.filter(mcp_server=pending_mcp, bk_app_code="caller-app").exists()

    def test_create_apply_local_auto_approve_passes_verified_resource_version(
        self, mocker, settings, fake_gateway, fake_stage
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = False
        release = self._create_release(
            fake_gateway,
            fake_stage,
            [{"name": "tool_user", "app_verified_required": False}],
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
        spy_sync = mocker.spy(MCPServerHandler, "sync_permissions")

        MCPServerPermissionHandler.create_apply(
            bk_app_code="caller-app",
            mcp_server_ids=[mcp_server.id],
            reason="local verify rv",
            applied_by="alice",
        )

        spy_sync.assert_called_once_with(mcp_server.id, resource_version=release.resource_version)

    @pytest.mark.parametrize(
        "mutation",
        ["switch_tools", "republish_same_resource", "disable_auto_approve", "deactivate_server"],
    )
    def test_create_apply_local_auto_approve_skips_when_eligibility_changes_before_approval(
        self, mocker, settings, fake_gateway, fake_stage, mutation
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = False
        release = self._create_release(
            fake_gateway,
            fake_stage,
            [
                {"name": "tool_user", "app_verified_required": False},
                {"name": "tool_app", "app_verified_required": True},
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

        original_get_auto_approve_rv = MCPServerHandler.get_auto_approve_resource_version

        def mutate_before_local_approve(mcp_server_id):
            if mutation == "switch_tools":
                MCPServer.objects.filter(id=mcp_server.id).update(_resource_names="tool_app")
            elif mutation == "republish_same_resource":
                new_rv = G(
                    ResourceVersion,
                    gateway=fake_gateway,
                    _data=json.dumps(
                        [
                            {
                                "id": 101,
                                "name": "tool_user",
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
            return original_get_auto_approve_rv(mcp_server_id)

        mocker.patch.object(
            MCPServerHandler,
            "get_auto_approve_resource_version",
            side_effect=mutate_before_local_approve,
        )

        applies = list(
            MCPServerPermissionHandler.create_apply(
                bk_app_code="caller-app",
                mcp_server_ids=[mcp_server.id],
                reason="race test",
                applied_by="alice",
            )
        )

        assert len(applies) == 1
        apply = applies[0]
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.PENDING.value
        assert apply.is_auto_approve is False
        assert not MCPServerAppPermission.objects.filter(mcp_server=mcp_server, bk_app_code="caller-app").exists()
        assert not AppResourcePermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code=MCPServerHandler._virtual_app_code(mcp_server.id, "caller-app"),
        ).exists()

    def test_create_apply_local_auto_approve_rolls_back_batch_on_failure_and_allows_retry(
        self, mocker, settings, fake_gateway, fake_stage
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = False
        self._create_release(
            fake_gateway,
            fake_stage,
            [{"name": "tool_user", "app_verified_required": False}],
        )
        mcp_server_1 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        mcp_server_2 = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )

        original_sync = MCPServerHandler.sync_permissions
        sync_calls = 0

        def fail_on_second_sync(mcp_server_id, **kwargs):
            nonlocal sync_calls
            sync_calls += 1
            if sync_calls == 2:
                raise RuntimeError("sync failed")
            return original_sync(mcp_server_id, **kwargs)

        sync_mock = mocker.patch.object(MCPServerHandler, "sync_permissions", side_effect=fail_on_second_sync)

        with pytest.raises(RuntimeError, match="sync failed"):
            MCPServerPermissionHandler.create_apply(
                bk_app_code="caller-app",
                mcp_server_ids=[mcp_server_1.id, mcp_server_2.id],
                reason="batch rollback",
                applied_by="alice",
            )

        assert not MCPServerAppPermissionApply.objects.filter(bk_app_code="caller-app").exists()
        assert not MCPServerAppPermission.objects.filter(bk_app_code="caller-app").exists()
        assert not AppResourcePermission.objects.filter(gateway=fake_gateway).exists()
        assert not AuditEventLog.objects.filter(op_object="caller-app").exists()

        sync_mock.stop()

        applies = list(
            MCPServerPermissionHandler.create_apply(
                bk_app_code="caller-app",
                mcp_server_ids=[mcp_server_1.id, mcp_server_2.id],
                reason="batch rollback",
                applied_by="alice",
            )
        )

        assert len(applies) == 2
        assert all(apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value for apply in applies)
        assert MCPServerAppPermission.objects.filter(bk_app_code="caller-app").count() == 2
        assert AuditEventLog.objects.filter(op_object="caller-app").count() == 2

    def test_create_apply_falls_back_to_local_auto_approve_when_mcp_workflow_missing(
        self, mocker, settings, fake_gateway, fake_stage
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True
        ItsmSystemConfig.objects.update_or_create(
            system_code=DEFAULT_ITSM_SYSTEM_CODE,
            defaults={
                "itsm_system_id": DEFAULT_ITSM_SYSTEM_CODE,
                "is_registered": True,
                "workflow_key_map": {"gateway": "wf-001", "resource": "wf-001"},
            },
        )
        self._create_release(
            fake_gateway,
            fake_stage,
            [{"name": "tool_user", "app_verified_required": False}],
        )
        eligible_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        manual_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=False,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        mock_create_ticket = mocker.patch("apigateway.service.bk_itsm.create_ticket")

        applies = MCPServerPermissionHandler.create_apply(
            bk_app_code="caller-app",
            mcp_server_ids=[eligible_mcp.id, manual_mcp.id],
            reason="missing mcp workflow",
            applied_by="alice",
        )

        mock_create_ticket.assert_not_called()
        applies_by_server = {apply.mcp_server_id: apply for apply in applies}

        eligible_apply = applies_by_server[eligible_mcp.id]
        assert eligible_apply.status == MCPServerAppPermissionApplyStatusEnum.APPROVED.value
        assert eligible_apply.is_auto_approve is True
        assert eligible_apply.itsm_ticket_id == ""
        assert MCPServerAppPermission.objects.filter(mcp_server=eligible_mcp, bk_app_code="caller-app").exists()

        manual_apply = applies_by_server[manual_mcp.id]
        assert manual_apply.status == MCPServerAppPermissionApplyStatusEnum.PENDING.value
        assert manual_apply.is_auto_approve is False
        assert manual_apply.itsm_ticket_id == ""
        assert manual_apply.itsm_callback_token == ""

    def test_create_apply_does_not_fallback_to_local_when_itsm_ticket_create_fails(
        self, mocker, settings, fake_gateway, fake_stage
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True
        ItsmSystemConfig.objects.update_or_create(
            system_code=DEFAULT_ITSM_SYSTEM_CODE,
            defaults={
                "itsm_system_id": DEFAULT_ITSM_SYSTEM_CODE,
                "is_registered": True,
                "workflow_key_map": {"gateway": "wf-001", "resource": "wf-001", "mcp_server": "wf-mcp-001"},
            },
        )
        self._create_release(
            fake_gateway,
            fake_stage,
            [{"name": "tool_user", "app_verified_required": False}],
        )
        eligible_mcp = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="tool_user",
        )
        mock_create_ticket = mocker.patch(
            "apigateway.service.bk_itsm.create_ticket",
            side_effect=TimeoutError("itsm timeout"),
        )

        applies = list(
            MCPServerPermissionHandler.create_apply(
                bk_app_code="caller-app",
                mcp_server_ids=[eligible_mcp.id],
                reason="remote timeout",
                applied_by="alice",
            )
        )

        mock_create_ticket.assert_called_once()
        assert len(applies) == 1
        assert applies[0].status == MCPServerAppPermissionApplyStatusEnum.PENDING.value
        assert applies[0].is_auto_approve is True
        assert applies[0].itsm_ticket_id == ""
        assert not MCPServerAppPermission.objects.filter(mcp_server=eligible_mcp, bk_app_code="caller-app").exists()
