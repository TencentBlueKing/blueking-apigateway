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

from unittest.mock import patch

import pytest
from ddf import G

from apigateway.apps.mcp_server.constants import MCPServerAppPermissionApplyStatusEnum, MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import GrantTypeEnum
from apigateway.apps.permission.models import AppResourcePermission
from apigateway.biz.mcp_server import MCPServerHandler, MCPServerPermissionHandler
from apigateway.common.error_codes import APIError, error_codes
from apigateway.core.constants import GatewayStatusEnum, ResourceKindEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, Resource, ResourceVersion, Stage
from apigateway.utils.time import NeverExpiresTime, now_datetime

pytestmark = pytest.mark.django_db


class TestMCPServerPermissionHandler:
    @staticmethod
    def _release_resources(gateway, stage, resources):
        resource_version = G(ResourceVersion, gateway=gateway)
        resource_version.data = [
            {
                "id": resource.id,
                "name": resource.name,
                "kind": getattr(resource, "kind", None) or ResourceKindEnum.STANDARD.value,
            }
            for resource in resources
        ]
        resource_version.save()
        return G(Release, gateway=gateway, stage=stage, resource_version=resource_version)

    def test_sync_permissions_no_app_codes(self, fake_gateway, fake_stage):
        """Test sync_permissions when no app codes exist - should cleanup and return early"""
        # Create MCP server with no app permissions
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        # Create some existing permissions that should be cleaned up
        G(AppResourcePermission, gateway=fake_gateway, bk_app_code=f"v_mcp_{mcp_server.id}_test1", resource_id=1)
        G(AppResourcePermission, gateway=fake_gateway, bk_app_code=f"v_mcp_{mcp_server.id}_test2", resource_id=2)

        with patch.object(MCPServerHandler, "cleanup_all_resource_permissions") as mock_cleanup:
            MCPServerHandler.sync_permissions(mcp_server.id)

            # Should call cleanup with correct parameters
            mock_cleanup.assert_called_once_with(gateway_id=fake_gateway.id, mcp_server_id=mcp_server.id)

    def test_sync_permissions_no_resource_names(self, fake_gateway, fake_stage):
        """Clear stale resource permissions by default when the tool selection is empty."""
        # Create MCP server with app permissions but no resource names
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server._resource_names = ""  # No resource names
        mcp_server.save()

        # Create app permission
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="test_app")

        with patch.object(MCPServerHandler, "cleanup_all_resource_permissions") as mock_cleanup:
            MCPServerHandler.sync_permissions(mcp_server.id)

            mock_cleanup.assert_called_once_with(gateway_id=fake_gateway.id, mcp_server_id=mcp_server.id)

    def test_sync_permissions_no_changes(self, fake_gateway, fake_stage):
        """Test sync_permissions when current permissions match desired permissions - should return early"""
        # Create resources
        resource1 = G(Resource, gateway=fake_gateway, name="resource1")
        resource2 = G(Resource, gateway=fake_gateway, name="resource2")
        self._release_resources(fake_gateway, fake_stage, [resource1, resource2])

        # Create MCP server with resource names
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server._resource_names = "resource1;resource2"
        mcp_server.save()

        # Create app permissions
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app2")

        # Create existing permissions that match what should be created
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app1",
            resource_id=resource1.id,
            grant_type=GrantTypeEnum.SYNC.value,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app1",
            resource_id=resource2.id,
            grant_type=GrantTypeEnum.SYNC.value,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app2",
            resource_id=resource1.id,
            grant_type=GrantTypeEnum.SYNC.value,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app2",
            resource_id=resource2.id,
            grant_type=GrantTypeEnum.SYNC.value,
        )

        # Count existing permissions before sync
        initial_count = AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_").count()

        MCPServerHandler.sync_permissions(mcp_server.id)

        # Count should remain the same (no changes)
        final_count = AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_").count()

        assert initial_count == final_count == 4

    def test_sync_permissions_add_permissions(self, fake_gateway, fake_stage):
        """Test sync_permissions when new permissions need to be added"""
        # Create resources
        resource1 = G(Resource, gateway=fake_gateway, name="resource1")
        resource2 = G(Resource, gateway=fake_gateway, name="resource2")
        self._release_resources(fake_gateway, fake_stage, [resource1, resource2])

        # Create MCP server with resource names
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server._resource_names = "resource1;resource2"
        mcp_server.save()

        # Create app permissions
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app2")

        # No existing permissions
        assert AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_").count() == 0

        MCPServerHandler.sync_permissions(mcp_server.id)

        # Should create 4 permissions (2 apps × 2 resources)
        permissions = AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_")
        assert permissions.count() == 4

        # Verify permission details
        for permission in permissions:
            assert permission.gateway == fake_gateway
            assert permission.resource_id in [resource1.id, resource2.id]
            assert permission.bk_app_code in [f"v_mcp_{mcp_server.id}_app1", f"v_mcp_{mcp_server.id}_app2"]
            assert permission.expires == NeverExpiresTime.time
            assert permission.grant_type == GrantTypeEnum.SYNC.value

    def test_sync_permissions_delete_permissions(self, fake_gateway, fake_stage):
        """Test sync_permissions when existing permissions need to be deleted"""
        # Create resources
        resource1 = G(Resource, gateway=fake_gateway, name="resource1")
        resource2 = G(Resource, gateway=fake_gateway, name="resource2")
        self._release_resources(fake_gateway, fake_stage, [resource1, resource2])

        # Create MCP server with only one resource name
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server._resource_names = "resource1"  # Only resource1
        mcp_server.save()

        # Create app permission for only one app
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")

        # Create existing permissions for both resources and multiple apps (should be cleaned up)
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app1",
            resource_id=resource1.id,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app1",
            resource_id=resource2.id,
        )  # Should be deleted
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app2",  # Should be deleted
            resource_id=resource1.id,
        )

        assert AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_").count() == 3

        MCPServerHandler.sync_permissions(mcp_server.id)

        # Should only have 1 permission left (app1 × resource1)
        permissions = AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_")
        assert permissions.count() == 1

        permission = permissions.first()
        assert permission.bk_app_code == f"v_mcp_{mcp_server.id}_app1"
        assert permission.resource_id == resource1.id

    def test_sync_permissions_add_and_delete_permissions(self, fake_gateway, fake_stage):
        """Test sync_permissions when both adding and deleting permissions"""
        # Create resources
        resource1 = G(Resource, gateway=fake_gateway, name="resource1")
        resource2 = G(Resource, gateway=fake_gateway, name="resource2")
        resource3 = G(Resource, gateway=fake_gateway, name="resource3")
        self._release_resources(fake_gateway, fake_stage, [resource1, resource2, resource3])

        # Create MCP server with resource names
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server._resource_names = "resource2;resource3"  # Changed from resource1 to resource2,3
        mcp_server.save()

        # Create app permissions
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app2")  # New app

        # Create existing permissions for resource1 and app1 (should be deleted)
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app1",
            resource_id=resource1.id,
        )

        assert AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_").count() == 1

        MCPServerHandler.sync_permissions(mcp_server.id)

        # Should have 4 permissions (2 apps × 2 resources)
        permissions = AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_")
        assert permissions.count() == 4

        # Verify no permissions for resource1
        assert not permissions.filter(resource_id=resource1.id).exists()

        # Verify permissions for resource2 and resource3
        assert permissions.filter(resource_id=resource2.id).count() == 2
        assert permissions.filter(resource_id=resource3.id).count() == 2

        # Verify permissions for both apps
        assert permissions.filter(bk_app_code=f"v_mcp_{mcp_server.id}_app1").count() == 2
        assert permissions.filter(bk_app_code=f"v_mcp_{mcp_server.id}_app2").count() == 2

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
            MCPServerAppPermissionApply.objects.filter(id=apply.id)
        )

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == "itsm-001"
        helper.create_permission_apply_ticket.assert_called_once()
        assert helper.create_permission_apply_ticket.call_args.kwargs["apply_reason"] == apply.reason

    def test_create_itsm_tickets_for_applies_when_not_ready(self, mocker, fake_gateway, fake_stage):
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
            MCPServerAppPermissionApply.objects.filter(id=apply.id)
        )

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == ""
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
            MCPServerAppPermissionApply.objects.filter(id=apply.id)
        )

        apply.refresh_from_db()
        assert apply.itsm_ticket_id == ""
        assert apply.itsm_callback_token == "cb-token-mcp-001"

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
