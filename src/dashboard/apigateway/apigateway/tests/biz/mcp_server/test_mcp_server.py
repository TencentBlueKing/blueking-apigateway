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
import re
from unittest.mock import patch

import pytest
from ddf import G
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import translation

from apigateway.apps.audit.constants import OpObjectTypeEnum, OpStatusEnum, OpTypeEnum
from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.mcp_server.constants import (
    OFFICIAL_MCP_CATEGORY_NAME,
    UNCATEGORIZED_MCP_CATEGORY_NAME,
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerExtendTypeEnum,
    MCPServerLeastPrivilegeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import (
    MCPServer,
    MCPServerAppPermission,
    MCPServerAppPermissionApply,
    MCPServerCategory,
    MCPServerExtend,
)
from apigateway.apps.permission.constants import OAUTH2_PERSONAL_CLIENT_APP_CODE, GrantTypeEnum
from apigateway.apps.permission.models import AppResourcePermission
from apigateway.biz.mcp_server import MCPServerHandler
from apigateway.biz.mcp_server.audit import (
    get_mcp_server_permission_sync_data_before_map,
    get_mcp_server_sync_data_before_map,
    record_mcp_server_permission_sync_audits,
    record_mcp_server_sync_audits,
)
from apigateway.common.error_codes import APIError
from apigateway.core.constants import GatewayStatusEnum, ResourceKindEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, Resource, ResourceVersion, Stage
from apigateway.tests.utils.testing import create_gateway, require_value
from apigateway.utils.django import get_model_dict
from apigateway.utils.time import NeverExpiresTime, now_datetime


class TestMCPServerHandler:
    @pytest.fixture(autouse=True)
    def setup_fixtures(self):
        self.gateway = create_gateway()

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

    def test_virtual_app_code_prefix(self):
        assert MCPServerHandler._virtual_app_code_prefix(1) == "v_mcp_1_"

    def test_virtual_app_code(self):
        assert MCPServerHandler._virtual_app_code(1, "test") == "v_mcp_1_test"

    def test_cleanup_all_resource_permissions(self, fake_gateway):
        AppResourcePermission.objects.create(
            gateway=fake_gateway,
            bk_app_code="v_mcp_1_test",
            resource_id=1,
            grant_type=GrantTypeEnum.SYNC.value,
            expires=NeverExpiresTime.time,
        )
        AppResourcePermission.objects.create(
            gateway=fake_gateway,
            bk_app_code="v_mcp_2_test",
            resource_id=1,
            grant_type=GrantTypeEnum.SYNC.value,
            expires=NeverExpiresTime.time,
        )

        MCPServerHandler.cleanup_all_resource_permissions(gateway_id=fake_gateway.id, mcp_server_id=1)

        assert not AppResourcePermission.objects.filter(
            gateway_id=fake_gateway.id,
            bk_app_code="v_mcp_1_test",
        ).exists()
        assert AppResourcePermission.objects.filter(
            gateway_id=fake_gateway.id,
            bk_app_code="v_mcp_2_test",
        ).exists()

    def test_disable_servers(self, fake_gateway, fake_stage):
        server1 = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        server2 = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)

        MCPServerHandler.disable_servers(gateway_id=fake_gateway.id, stage_id=0)

        server1.refresh_from_db()
        server2.refresh_from_db()

        assert server1.status == MCPServerStatusEnum.INACTIVE.value
        assert server2.status == MCPServerStatusEnum.INACTIVE.value

        # disable by specific stage
        server1.status = MCPServerStatusEnum.ACTIVE.value
        server1.save()

        MCPServerHandler.disable_servers(gateway_id=fake_gateway.id, stage_id=fake_stage.id)

        server1.refresh_from_db()

        assert server1.status == MCPServerStatusEnum.INACTIVE.value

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

    @pytest.mark.parametrize("delete_stale", [True, False])
    @pytest.mark.parametrize("has_app_permission", [True, False])
    def test_sync_permissions_no_resource_names(self, fake_gateway, fake_stage, delete_stale, has_app_permission):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="")
        if has_app_permission:
            G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="test_app")
        stale_permissions = [
            G(
                AppResourcePermission,
                gateway=fake_gateway,
                bk_app_code=f"v_mcp_{mcp_server.id}_{app_code}",
                resource_id=resource_id,
            )
            for app_code, resource_id in [("test_app", 1), ("old_app", 2)]
        ]
        other_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        unrelated_permissions = [
            G(AppResourcePermission, gateway=fake_gateway, bk_app_code="test_app", resource_id=1),
            G(
                AppResourcePermission,
                gateway=fake_gateway,
                bk_app_code=f"v_mcp_{other_server.id}_test_app",
                resource_id=1,
            ),
            G(
                AppResourcePermission,
                gateway=self.gateway,
                bk_app_code=f"v_mcp_{mcp_server.id}_test_app",
                resource_id=1,
            ),
        ]

        # Empty selection must be reconciled even when there is no Release.
        MCPServerHandler.sync_permissions(mcp_server.id, delete_stale=delete_stale)
        MCPServerHandler.sync_permissions(mcp_server.id, delete_stale=delete_stale)

        assert AppResourcePermission.objects.filter(id__in=[p.id for p in stale_permissions]).count() == (
            0 if delete_stale else 2
        )
        assert AppResourcePermission.objects.filter(id__in=[p.id for p in unrelated_permissions]).count() == 3
        assert MCPServerAppPermission.objects.filter(mcp_server=mcp_server).exists() == has_app_permission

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

    def test_sync_permissions_grants_and_revokes_oauth2_personal_client(self, fake_gateway, fake_stage):
        resource = G(Resource, gateway=fake_gateway, name="resource1")
        self._release_resources(fake_gateway, fake_stage, [resource])
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            _resource_names=resource.name,
            oauth2_personal_client_enabled=True,
        )
        personal_app_code = OAUTH2_PERSONAL_CLIENT_APP_CODE
        virtual_app_code = f"v_mcp_{mcp_server.id}_{personal_app_code}"

        MCPServerHandler.sync_permissions(mcp_server.id)

        assert MCPServerAppPermission.objects.filter(
            mcp_server=mcp_server,
            bk_app_code=personal_app_code,
        ).exists()
        assert AppResourcePermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code=virtual_app_code,
            resource_id=resource.id,
        ).exists()

        mcp_server.oauth2_personal_client_enabled = False
        mcp_server.save(update_fields=["oauth2_personal_client_enabled"])
        MCPServerHandler.sync_permissions(mcp_server.id)

        assert not MCPServerAppPermission.objects.filter(
            mcp_server=mcp_server,
            bk_app_code=personal_app_code,
        ).exists()
        assert not AppResourcePermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code=virtual_app_code,
            resource_id=resource.id,
        ).exists()

    def test_sync_permissions_uses_resource_ids_from_released_version(self, fake_gateway, fake_stage):
        """Sync must use resource_id from the stage release snapshot, not live Resource.id."""
        live_resource = G(
            Resource,
            gateway=fake_gateway,
            name="tool_a",
            kind=ResourceKindEnum.STANDARD.value,
        )
        released_resource_id = live_resource.id + 10000
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        resource_version.data = [
            {
                "id": released_resource_id,
                "name": live_resource.name,
                "kind": ResourceKindEnum.STANDARD.value,
            },
        ]
        resource_version.save()
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=resource_version)

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            _resource_names=live_resource.name,
        )
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")

        MCPServerHandler.sync_permissions(mcp_server.id)

        permissions = AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_")
        assert set(permissions.values_list("resource_id", flat=True)) == {released_resource_id}
        assert live_resource.id not in permissions.values_list("resource_id", flat=True)

    def test_sync_permissions_adds_candidate_version_before_strong_sync(self, fake_gateway, fake_stage):
        old_resource_id = 10001
        new_resource_id = 10002
        old_resource_version = G(ResourceVersion, gateway=fake_gateway)
        old_resource_version.data = [{"id": old_resource_id, "name": "tool_a"}]
        old_resource_version.save()
        release = G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=old_resource_version)

        new_resource_version = G(ResourceVersion, gateway=fake_gateway)
        new_resource_version.data = [{"id": new_resource_id, "name": "tool_a"}]
        new_resource_version.save()
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            _resource_names="tool_a",
        )
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")
        virtual_app_code = f"v_mcp_{mcp_server.id}_app1"
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=virtual_app_code,
            resource_id=old_resource_id,
        )

        MCPServerHandler.sync_permissions(
            mcp_server.id,
            resource_version=new_resource_version,
            delete_stale=False,
        )

        permissions = AppResourcePermission.objects.filter(bk_app_code=virtual_app_code)
        assert set(permissions.values_list("resource_id", flat=True)) == {old_resource_id, new_resource_id}

        release.resource_version = new_resource_version
        release.save(update_fields=["resource_version"])
        MCPServerHandler.sync_permissions(mcp_server.id)

        assert set(permissions.values_list("resource_id", flat=True)) == {new_resource_id}

    def test_sync_permissions_add_only_keeps_existing_permissions_without_app_codes(self, fake_gateway, fake_stage):
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        resource_version.data = [{"id": 10002, "name": "tool_a"}]
        resource_version.save()
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            _resource_names="tool_a",
        )
        existing_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=f"v_mcp_{mcp_server.id}_app1",
            resource_id=10001,
        )

        MCPServerHandler.sync_permissions(
            mcp_server.id,
            resource_version=resource_version,
            delete_stale=False,
        )

        assert AppResourcePermission.objects.filter(id=existing_permission.id).exists()

    def test_sync_permissions_add_only_is_idempotent_when_another_worker_inserts_first(
        self, fake_gateway, fake_stage, mocker
    ):
        resource_id = 10003
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        resource_version.data = [{"id": resource_id, "name": "tool_a"}]
        resource_version.save()
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            _resource_names="tool_a",
        )
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")
        virtual_app_code = f"v_mcp_{mcp_server.id}_app1"
        original_bulk_create = AppResourcePermission.objects.bulk_create

        def insert_competing_permission(objects, **kwargs):
            permission = objects[0]
            AppResourcePermission.objects.create(
                gateway_id=permission.gateway_id,
                bk_app_code=permission.bk_app_code,
                resource_id=permission.resource_id,
                expires=permission.expires,
                grant_type=permission.grant_type,
            )
            return original_bulk_create(objects, **kwargs)

        mocker.patch.object(
            AppResourcePermission.objects,
            "bulk_create",
            side_effect=insert_competing_permission,
        )

        MCPServerHandler.sync_permissions(
            mcp_server.id,
            resource_version=resource_version,
            delete_stale=False,
        )

        assert (
            AppResourcePermission.objects.filter(
                gateway=fake_gateway,
                bk_app_code=virtual_app_code,
                resource_id=resource_id,
            ).count()
            == 1
        )

    def test_sync_permissions_excludes_ai_resources_from_release_snapshot(self, fake_gateway, fake_stage):
        standard_resource = G(
            Resource,
            gateway=fake_gateway,
            name="standard-resource",
            kind=ResourceKindEnum.STANDARD.value,
        )
        ai_resource = G(
            Resource,
            gateway=fake_gateway,
            name="ai-resource",
            kind=ResourceKindEnum.AI.value,
        )
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        resource_version.data = [
            {"id": standard_resource.id, "name": standard_resource.name, "kind": ResourceKindEnum.STANDARD.value},
            {"id": ai_resource.id, "name": ai_resource.name, "kind": ResourceKindEnum.AI.value},
        ]
        resource_version.save()
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=resource_version)
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            _resource_names="standard-resource;ai-resource",
        )
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")

        MCPServerHandler.sync_permissions(mcp_server.id)

        permissions = AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_")
        assert set(permissions.values_list("resource_id", flat=True)) == {standard_resource.id}

    def test_sync_permissions_skips_without_release(self, fake_gateway, fake_stage):
        resource = G(
            Resource,
            gateway=fake_gateway,
            name="resource1",
            kind=ResourceKindEnum.STANDARD.value,
        )
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            _resource_names=resource.name,
        )
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")

        MCPServerHandler.sync_permissions(mcp_server.id)

        assert not AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_").exists()

    def test_sync_permissions_uses_standard_snapshot_even_if_live_resource_kind_changed(
        self, fake_gateway, fake_stage
    ):
        resource = G(
            Resource,
            gateway=fake_gateway,
            name="changed-resource",
            kind=ResourceKindEnum.STANDARD.value,
        )
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        resource_version.data = [
            {"id": resource.id, "name": resource.name, "kind": ResourceKindEnum.STANDARD.value},
        ]
        resource_version.save()
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=resource_version)

        resource.kind = ResourceKindEnum.AI.value
        resource.save(update_fields=["kind"])
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            _resource_names=resource.name,
        )
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")

        MCPServerHandler.sync_permissions(mcp_server.id)

        permissions = AppResourcePermission.objects.filter(bk_app_code__startswith=f"v_mcp_{mcp_server.id}_")
        assert set(permissions.values_list("resource_id", flat=True)) == {resource.id}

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
        assert require_value(permission).bk_app_code == f"v_mcp_{mcp_server.id}_app1"
        assert require_value(permission).resource_id == resource1.id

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

    def test_get_valid_resource_names(self, fake_gateway, fake_stage, fake_resource_version):
        fake_resource_version.data = [
            {"name": "legacy-resource"},
            {"name": "standard-resource", "kind": ResourceKindEnum.STANDARD.value},
            {"name": "ai-resource", "kind": ResourceKindEnum.AI.value},
        ]
        fake_resource_version.save()
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=fake_resource_version)

        resource_names = MCPServerHandler().get_valid_resource_names(fake_gateway.id, fake_stage.id)
        assert resource_names == {"legacy-resource", "standard-resource"}

    def test_get_tools_resources_and_labels_requests_only_standard_resources(self, mocker):
        get_released_resources = mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.ReleasedResourceHandler.get_public_standard_released_resource_data_list",
            return_value=[],
        )

        MCPServerHandler.get_tools_resources_and_labels(1, "prod", ["resource1"])

        get_released_resources.assert_called_once_with(
            1,
            "prod",
            False,
        )

    def test_get_valid_resource_names_no_release(
        self,
    ):
        fake_gateway = G(Gateway, id=1)
        fake_stage = G(Stage, id=1)

        with pytest.raises(Exception):
            MCPServerHandler().get_valid_resource_names(fake_gateway.id, fake_stage.id)

    # ========== Prompts 相关方法测试 ==========

    def test_fetch_remote_prompts(self, mocker):
        """测试从远程获取 prompts 列表"""
        mock_prompts = [
            {"id": 1, "name": "Prompt 1", "code": "prompt_001"},
            {"id": 2, "name": "Prompt 2", "code": "prompt_002"},
        ]

        mock_credentials = mocker.MagicMock()

        with patch(
            "apigateway.biz.mcp_server.mcp_server.bkaidev.fetch_prompts_list", return_value=mock_prompts
        ) as mock_fetch:
            result = MCPServerHandler.fetch_remote_prompts(user_credentials=mock_credentials)

            mock_fetch.assert_called_once_with(user_credentials=mock_credentials)
            assert result == mock_prompts

    def test_get_prompts_empty(self, fake_gateway, fake_stage):
        """测试获取 prompts（无数据）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        result = MCPServerHandler.get_prompts(mcp_server.id)

        assert result == []

    def test_get_prompts_with_data(self, fake_gateway, fake_stage):
        """测试获取 prompts（有数据）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        prompts = [
            {"id": "prompt_001", "name": "代码审查助手"},
            {"id": "prompt_002", "name": "API 文档生成器"},
        ]

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps(prompts),
        )

        result = MCPServerHandler.get_prompts(mcp_server.id)

        assert len(result) == 2
        assert result[0]["id"] == "prompt_001"
        assert result[1]["id"] == "prompt_002"

    def test_get_prompts_invalid_json(self, fake_gateway, fake_stage):
        """测试获取 prompts（无效 JSON）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content="invalid json",
        )

        result = MCPServerHandler.get_prompts(mcp_server.id)

        assert result == []

    def test_get_prompts_invalid_payload_not_list(self, fake_gateway, fake_stage):
        """测试获取 prompts（结构非法：非列表）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps({"id": 1}),
        )

        result = MCPServerHandler.get_prompts(mcp_server.id)

        assert result == []

    def test_get_prompts_invalid_payload_item_not_dict(self, fake_gateway, fake_stage):
        """测试获取 prompts（结构非法：列表项非 dict）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps([1, 2]),
        )

        result = MCPServerHandler.get_prompts(mcp_server.id)

        assert result == []

    def test_get_prompts_empty_content(self, fake_gateway, fake_stage):
        """测试获取 prompts（空内容）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content="",
        )

        result = MCPServerHandler.get_prompts(mcp_server.id)

        assert result == []

    def test_save_prompts_create(self, fake_gateway, fake_stage):
        """测试保存 prompts（创建新记录）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        prompts = [
            {"id": "prompt_001", "name": "代码审查助手"},
        ]

        MCPServerHandler.save_prompts(mcp_server.id, prompts, "admin")

        extend = MCPServerExtend.objects.get(
            mcp_server_id=mcp_server.id,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
        )

        assert json.loads(extend.content) == prompts
        assert extend.created_by == "admin"
        assert extend.updated_by == "admin"

    def test_save_prompts_update(self, fake_gateway, fake_stage):
        """测试保存 prompts（更新已有记录）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        old_prompts = [{"id": "old_prompt"}]
        new_prompts = [{"id": "new_prompt", "name": "新 Prompt"}]

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps(old_prompts),
            created_by="creator",
            updated_by="creator",
        )

        MCPServerHandler.save_prompts(mcp_server.id, new_prompts, "updater")

        extend = MCPServerExtend.objects.get(
            mcp_server_id=mcp_server.id,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
        )

        assert json.loads(extend.content) == new_prompts
        assert extend.created_by == "creator"  # 创建者不变
        assert extend.updated_by == "updater"  # 更新者变化

    def test_save_prompts_invalid_item_type(self, fake_gateway, fake_stage):
        """测试保存 prompts（列表项类型非法）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        with pytest.raises(TypeError, match="prompt item must be a dict"):
            MCPServerHandler.save_prompts(mcp_server.id, ["invalid-item"], "admin")  # ty: ignore[invalid-argument-type]

    def test_delete_prompts(self, fake_gateway, fake_stage):
        """测试删除 prompts"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps([{"id": "prompt_001"}]),
        )

        assert MCPServerExtend.objects.filter(
            mcp_server_id=mcp_server.id,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
        ).exists()

        MCPServerHandler.delete_prompts(mcp_server.id)

        assert not MCPServerExtend.objects.filter(
            mcp_server_id=mcp_server.id,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
        ).exists()

    def test_delete_prompts_not_exists(self, fake_gateway, fake_stage):
        """测试删除 prompts（不存在时不报错）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        # 不应抛出异常
        MCPServerHandler.delete_prompts(mcp_server.id)

    def test_get_prompts_count_map_empty(self, fake_gateway, fake_stage):
        """测试批量获取 prompts 数量（无数据）"""
        mcp_server1 = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server2 = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        result = MCPServerHandler.get_prompts_count_map([mcp_server1.id, mcp_server2.id])

        assert result == {mcp_server1.id: 0, mcp_server2.id: 0}

    def test_get_prompts_count_map_with_data(self, fake_gateway, fake_stage):
        """测试批量获取 prompts 数量（有数据）"""
        mcp_server1 = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server2 = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server3 = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        # mcp_server1 有 2 个 prompts
        G(
            MCPServerExtend,
            mcp_server=mcp_server1,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps([{"id": 1}, {"id": 2}]),
        )

        # mcp_server2 有 3 个 prompts
        G(
            MCPServerExtend,
            mcp_server=mcp_server2,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps([{"id": 1}, {"id": 2}, {"id": 3}]),
        )

        # mcp_server3 没有 prompts

        result = MCPServerHandler.get_prompts_count_map([mcp_server1.id, mcp_server2.id, mcp_server3.id])

        assert result == {mcp_server1.id: 2, mcp_server2.id: 3, mcp_server3.id: 0}

    def test_get_prompts_count_map_invalid_json(self, fake_gateway, fake_stage):
        """测试批量获取 prompts 数量（无效 JSON）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content="invalid json",
        )

        result = MCPServerHandler.get_prompts_count_map([mcp_server.id])

        assert result == {mcp_server.id: 0}

    def test_get_prompts_count_map_invalid_payload_not_list(self, fake_gateway, fake_stage):
        """测试批量获取 prompts 数量（结构非法：非列表）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps({"id": 1}),
        )

        result = MCPServerHandler.get_prompts_count_map([mcp_server.id])

        assert result == {mcp_server.id: 0}

    def test_get_prompts_count_map_empty_content(self, fake_gateway, fake_stage):
        """测试批量获取 prompts 数量（空内容）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content="",
        )

        result = MCPServerHandler.get_prompts_count_map([mcp_server.id])

        assert result == {mcp_server.id: 0}

    # ========== 应用态权限安全风险检测测试 ==========

    @staticmethod
    def _make_resource_version_with_data(gateway, resources):
        """构造带有指定资源数据的 ResourceVersion

        resources 中每个元素支持的 key：
            - name: 资源名称（必需）
            - app_verified_required: 是否需要应用认证（默认 True）
            - resource_perm_required: 是否需要资源权限（默认 True）
            - auth_verified_required: 是否需要用户认证（默认 False）
            - skip_auth_verification: 是否跳过认证（默认 False）
        """
        rv = G(ResourceVersion, gateway=gateway)
        data = []
        for i, res in enumerate(resources):
            data.append(
                {
                    "id": i + 1,
                    "name": res["name"],
                    "description": f"test resource {res['name']}",
                    "method": "GET",
                    "path": f"/test/{res['name']}/",
                    "match_subpath": False,
                    "is_public": True,
                    "allow_apply_permission": True,
                    "api_labels": [],
                    "contexts": {
                        "resource_auth": {
                            "config": json.dumps(
                                {
                                    "app_verified_required": res.get("app_verified_required", True),
                                    "resource_perm_required": res.get("resource_perm_required", True),
                                    "auth_verified_required": res.get("auth_verified_required", False),
                                    "skip_auth_verification": res.get("skip_auth_verification", False),
                                }
                            )
                        }
                    },
                }
            )
        rv._data = json.dumps(data)
        rv.save()
        return rv

    def test_get_app_permission_risks_empty_when_oauth2_disabled(self, fake_gateway, fake_stage):
        """oauth2_public_client_enabled=False 时返回空"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=False,
            _resource_names="tool_a",
        )

        result = MCPServerHandler.get_app_permission_risks([mcp_server])

        assert result == {}

    @pytest.mark.parametrize(
        "public_enabled, personal_enabled, has_risk",
        [(False, False, False), (True, False, True), (False, True, True), (True, True, True)],
    )
    def test_get_app_permission_risks_with_risky_tools(
        self, fake_gateway, fake_stage, public_enabled, personal_enabled, has_risk
    ):
        """公开客户端或个人令牌开启时，返回需要应用认证的工具。"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_a", "app_verified_required": True},
                {"name": "tool_b", "app_verified_required": False},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=public_enabled,
            oauth2_personal_client_enabled=personal_enabled,
            _resource_names="tool_a;tool_b",
        )

        result = MCPServerHandler.get_app_permission_risks([mcp_server])

        assert result == ({mcp_server.id: ["tool_a"]} if has_risk else {})

    def test_get_app_permission_risks_no_risk_when_all_tools_skip_app_auth(self, fake_gateway, fake_stage):
        """oauth2 开启但所有工具都不需要应用认证时无风险"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_c", "app_verified_required": False},
                {"name": "tool_d", "app_verified_required": False},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=True,
            _resource_names="tool_c;tool_d",
        )

        result = MCPServerHandler.get_app_permission_risks([mcp_server])

        assert result == {}

    def test_get_app_permission_risks_no_risk_when_no_release(self, fake_gateway, fake_stage):
        """oauth2 开启但未发布时无风险（无 Release 记录）"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=True,
            _resource_names="tool_e",
        )

        result = MCPServerHandler.get_app_permission_risks([mcp_server])

        assert result == {}

    def test_get_app_permission_risks_returns_tool_name_instead_of_resource_name(self, fake_gateway, fake_stage):
        """当资源配置了自定义 tool_name 时，返回 tool_name 而非 resource_name"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "get_user_info", "app_verified_required": True},
                {"name": "list_orders", "app_verified_required": True},
                {"name": "health_check", "app_verified_required": False},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=True,
            _resource_names="get_user_info@query_user;list_orders@order_list;health_check@ping",
        )

        result = MCPServerHandler.get_app_permission_risks([mcp_server])

        assert mcp_server.id in result
        assert "query_user" in result[mcp_server.id]
        assert "order_list" in result[mcp_server.id]
        assert "get_user_info" not in result[mcp_server.id]
        assert "list_orders" not in result[mcp_server.id]
        assert "ping" not in result[mcp_server.id]

    def test_get_app_permission_risks_multiple_mcp_servers(self, fake_gateway, fake_stage):
        """批量检测多个 MCPServer，混合 oauth2 开启/关闭"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_x", "app_verified_required": True},
                {"name": "tool_y", "app_verified_required": False},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_oauth2_on = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=True,
            _resource_names="tool_x;tool_y",
        )
        mcp_oauth2_off = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=False,
            _resource_names="tool_x",
        )

        result = MCPServerHandler.get_app_permission_risks([mcp_oauth2_on, mcp_oauth2_off])

        assert mcp_oauth2_on.id in result
        assert "tool_x" in result[mcp_oauth2_on.id]
        assert mcp_oauth2_off.id not in result

    # ========== Release 查询提取 & 共享测试 ==========

    def test_get_releases_for_mcp_servers(self, fake_gateway, fake_stage):
        """_get_releases_for_mcp_servers 应按 (gateway_id, stage_id) 返回 Release"""
        rv = self._make_resource_version_with_data(fake_gateway, [{"name": "tool_a"}])
        release = G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a")

        result = MCPServerHandler._get_releases_for_mcp_servers([mcp_server])

        assert (fake_gateway.id, fake_stage.id) in result
        assert result[(fake_gateway.id, fake_stage.id)].id == release.id

    def test_get_releases_for_mcp_servers_uses_stage_id_in_query(self, fake_gateway, fake_stage):
        """批量查询 Release 时应使用 stage_id IN，避免按网关环境组合生成大量 OR 条件"""
        another_stage = G(Stage, gateway=fake_gateway)
        rv = self._make_resource_version_with_data(fake_gateway, [{"name": "tool_a"}])
        releases = [
            G(Release, gateway=fake_gateway, stage=stage, resource_version=rv) for stage in [fake_stage, another_stage]
        ]
        mcp_servers = [
            G(MCPServer, gateway=fake_gateway, stage=stage, _resource_names="tool_a")
            for stage in [fake_stage, another_stage]
        ]

        with CaptureQueriesContext(connection) as queries:
            result = MCPServerHandler._get_releases_for_mcp_servers(mcp_servers)

        assert set(result) == {(release.gateway_id, release.stage_id) for release in releases}
        assert len(queries) == 1
        assert '"core_release"."stage_id" IN (' in queries[0]["sql"]
        assert " OR " not in queries[0]["sql"]

    def test_get_releases_for_mcp_servers_empty(self):
        """空列表应返回空字典"""
        result = MCPServerHandler._get_releases_for_mcp_servers([])
        assert result == {}

    def test_get_releases_for_mcp_servers_no_release(self, fake_gateway, fake_stage):
        """无 Release 记录时返回空字典"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a")

        result = MCPServerHandler._get_releases_for_mcp_servers([mcp_server])

        assert result == {}

    def test_get_app_permission_risks_with_shared_releases(self, fake_gateway, fake_stage):
        """传入预查询的 releases 参数，应复用而非重新查询"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [{"name": "tool_a", "app_verified_required": True}],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=True,
            _resource_names="tool_a",
        )

        releases = MCPServerHandler._get_releases_for_mcp_servers([mcp_server])
        result = MCPServerHandler.get_app_permission_risks([mcp_server], releases=releases)

        assert mcp_server.id in result
        assert "tool_a" in result[mcp_server.id]

    # ========== 免审批应用认证工具检查测试 ==========

    def test_get_app_verified_resource_names_no_release(self, fake_gateway, fake_stage):
        result = MCPServerHandler.get_app_verified_resource_names(
            gateway_id=fake_gateway.id,
            stage_id=fake_stage.id,
            resource_names=["tool_a"],
        )
        assert result is None

    def test_get_app_verified_resource_names_filters_and_maps_alias(self, fake_gateway, fake_stage):
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "res_app", "app_verified_required": True},
                {"name": "res_user", "app_verified_required": False},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        result = MCPServerHandler.get_app_verified_resource_names(
            gateway_id=fake_gateway.id,
            stage_id=fake_stage.id,
            resource_names=["res_app", "res_user", "res_missing"],
            tool_name_map={"res_app": "alias_app", "res_user": "alias_user", "res_missing": "alias_missing"},
        )
        assert result == ["alias_app", "alias_missing"]

    def test_get_app_verified_resource_names_empty_when_all_skip_app_auth(self, fake_gateway, fake_stage):
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_a", "app_verified_required": False},
                {"name": "tool_b", "app_verified_required": False},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        result = MCPServerHandler.get_app_verified_resource_names(
            gateway_id=fake_gateway.id,
            stage_id=fake_stage.id,
            resource_names=["tool_a", "tool_b"],
        )
        assert result == []

    def test_get_permission_auto_approve_map(self, fake_gateway, fake_stage):
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_user", "app_verified_required": False},
                {"name": "tool_app", "app_verified_required": True},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)
        unreleased_stage = G(Stage, gateway=fake_gateway)

        eligible = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            _resource_names="tool_user",
        )
        disabled = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=False,
            _resource_names="tool_user",
        )
        private = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=False,
            permission_auto_approve_enabled=True,
            _resource_names="tool_user",
        )
        with_app_tool = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            _resource_names="tool_user;tool_app",
        )
        empty_tools = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            _resource_names="",
        )
        unreleased = G(
            MCPServer,
            gateway=fake_gateway,
            stage=unreleased_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            _resource_names="tool_user",
        )

        result = MCPServerHandler.get_permission_auto_approve_map(
            [eligible, disabled, private, with_app_tool, empty_tools, unreleased]
        )

        assert result == {
            eligible.id: True,
            disabled.id: False,
            private.id: False,
            with_app_tool.id: False,
            empty_tools.id: False,
            unreleased.id: False,
        }

    # ========== 最低权限级别计算测试 ==========

    def test_get_least_privileges_by_server_all_application(self, fake_gateway, fake_stage):
        """所有工具都不需要用户认证时，应返回 APPLICATION"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_a", "auth_verified_required": False},
                {"name": "tool_b", "auth_verified_required": False},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a;tool_b")

        result = MCPServerHandler.get_least_privileges_by_server([mcp_server])

        key = mcp_server.id
        assert result[key] == MCPServerLeastPrivilegeEnum.APPLICATION.value

    def test_get_least_privileges_by_server_has_user_required(self, fake_gateway, fake_stage):
        """存在需要用户认证的工具时，应返回 APPLICATION_AND_USER"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_a", "auth_verified_required": False},
                {"name": "tool_b", "auth_verified_required": True},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a;tool_b")

        result = MCPServerHandler.get_least_privileges_by_server([mcp_server])

        key = mcp_server.id
        assert result[key] == MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value

    def test_get_least_privileges_by_server_skip_auth_verification(self, fake_gateway, fake_stage):
        """skip_auth_verification=True 时即使 auth_verified_required=True 也视为不需要用户认证"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_a", "auth_verified_required": True, "skip_auth_verification": True},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a")

        result = MCPServerHandler.get_least_privileges_by_server([mcp_server])

        key = mcp_server.id
        assert result[key] == MCPServerLeastPrivilegeEnum.APPLICATION.value

    def test_get_least_privileges_by_server_empty(self):
        """空列表应返回空字典"""
        result = MCPServerHandler.get_least_privileges_by_server([])
        assert result == {}

    def test_get_least_privileges_by_server_no_release(self, fake_gateway, fake_stage):
        """无 Release 记录时返回空权限，URL 使用原有默认入口"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a")

        result = MCPServerHandler.get_least_privileges_by_server([mcp_server])

        assert result == {mcp_server.id: ""}

    def test_get_least_privileges_by_server_only_checks_relevant_tools(self, fake_gateway, fake_stage):
        """仅检查 MCP Server 关联的工具，不受其他资源影响"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_a", "auth_verified_required": False},
                {"name": "tool_b", "auth_verified_required": True},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a")

        result = MCPServerHandler.get_least_privileges_by_server([mcp_server])

        key = mcp_server.id
        assert result[key] == MCPServerLeastPrivilegeEnum.APPLICATION.value

    def test_get_least_privileges_by_server_with_shared_releases(self, fake_gateway, fake_stage):
        """传入预查询的 releases 参数，应复用而非重新查询"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [{"name": "tool_a", "auth_verified_required": True}],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a")

        releases = MCPServerHandler._get_releases_for_mcp_servers([mcp_server])
        result = MCPServerHandler.get_least_privileges_by_server([mcp_server], releases=releases)

        key = mcp_server.id
        assert result[key] == MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value

    @pytest.mark.parametrize("reverse", [False, True])
    def test_get_least_privileges_by_server_parses_each_release_once(self, fake_gateway, fake_stage, mocker, reverse):
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_a", "auth_verified_required": False},
                {"name": "tool_b", "auth_verified_required": True},
            ],
        )
        other_rv = self._make_resource_version_with_data(
            fake_gateway, [{"name": "tool_a", "auth_verified_required": True}]
        )
        other_stage = G(Stage, gateway=fake_gateway)
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)
        G(Release, gateway=fake_gateway, stage=other_stage, resource_version=other_rv)
        app_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a")
        user_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_b")
        other_server = G(MCPServer, gateway=fake_gateway, stage=other_stage, _resource_names="tool_a")
        servers = [app_server, user_server, app_server, other_server]
        if reverse:
            servers.reverse()
        releases = MCPServerHandler._get_releases_for_mcp_servers(servers)
        loads = mocker.patch("apigateway.core.models.json.loads", wraps=json.loads)

        result = MCPServerHandler.get_least_privileges_by_server(servers, releases=releases)

        assert result == {
            app_server.id: MCPServerLeastPrivilegeEnum.APPLICATION.value,
            user_server.id: MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value,
            other_server.id: MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value,
        }
        assert loads.call_args_list.count(mocker.call(rv._data)) == 1
        assert loads.call_args_list.count(mocker.call(other_rv._data)) == 1

    def test_shared_releases_between_risks_and_privileges(self, fake_gateway, fake_stage):
        """验证同一份 releases 可同时传给 get_app_permission_risks 和 get_least_privileges_by_server"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [
                {"name": "tool_a", "app_verified_required": True, "auth_verified_required": True},
                {"name": "tool_b", "app_verified_required": False, "auth_verified_required": False},
            ],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            oauth2_public_client_enabled=True,
            _resource_names="tool_a;tool_b",
        )

        releases = MCPServerHandler._get_releases_for_mcp_servers([mcp_server])
        risks = MCPServerHandler.get_app_permission_risks([mcp_server], releases=releases)
        privileges = MCPServerHandler.get_least_privileges_by_server([mcp_server], releases=releases)

        assert mcp_server.id in risks
        assert "tool_a" in risks[mcp_server.id]
        key = mcp_server.id
        assert privileges[key] == MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value

    # ========== validate_access 测试 ==========

    def test_validate_access_ok(self, fake_gateway, fake_stage):
        """正常情况：状态均为 ACTIVE，校验通过"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        # 不应抛出异常
        MCPServerHandler.validate_access(mcp_server)

    def test_validate_access_inactive_server(self, fake_gateway, fake_stage):
        """MCPServer 未启用时应抛出 NOT_FOUND"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.INACTIVE.value,
            is_public=True,
        )

        with pytest.raises(Exception):
            MCPServerHandler.validate_access(mcp_server)

    def test_validate_access_inactive_gateway(self, fake_gateway, fake_stage):
        """网关未启用时应抛出 NOT_FOUND"""
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        with pytest.raises(Exception):
            MCPServerHandler.validate_access(mcp_server)

    def test_validate_access_inactive_stage(self, fake_gateway, fake_stage):
        """环境未启用时应抛出 NOT_FOUND"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.INACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        with pytest.raises(Exception):
            MCPServerHandler.validate_access(mcp_server)

    def test_validate_access_check_public_not_public(self, fake_gateway, fake_stage):
        """check_public=True 时，非公开且非维护者应抛出 NOT_FOUND"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=False,
        )

        with pytest.raises(Exception):
            MCPServerHandler.validate_access(mcp_server, check_public=True, username="other_user")

    def test_validate_access_check_public_maintainer_allowed(self, fake_gateway, fake_stage):
        """check_public=True 时，非公开但是维护者可以访问"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=False,
        )

        # 维护者不应抛异常
        MCPServerHandler.validate_access(mcp_server, check_public=True, username="admin")

    def test_validate_access_check_public_is_public(self, fake_gateway, fake_stage):
        """check_public=True 时，公开的 MCPServer 无需检查维护者"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        # 公开的 MCPServer，任何用户都可以访问
        MCPServerHandler.validate_access(mcp_server, check_public=True, username="anyone")

    def test_validate_access_check_public_no_username(self, fake_gateway, fake_stage):
        """check_public=True 且 is_public=False，不传 username 应抛出 NOT_FOUND"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=False,
        )

        with pytest.raises(Exception):
            MCPServerHandler.validate_access(mcp_server, check_public=True)

    @pytest.mark.parametrize(("protocol_type", "url_suffix"), [("sse", "sse/"), ("streamable_http", "mcp/")])
    @pytest.mark.parametrize(
        ("public_enabled", "personal_enabled"), [(False, False), (False, True), (True, False), (True, True)]
    )
    @pytest.mark.parametrize("least_privilege", ["application", "application_and_user", ""])
    def test_get_mcp_server_url(
        self, settings, protocol_type, url_suffix, public_enabled, personal_enabled, least_privilege
    ):
        """OAuth2-enabled servers must use an endpoint that supports their authentication mode."""
        settings.BK_API_URL_TMPL = "http://example.com/{api_name}"
        server = MCPServer(
            name="test-mcp",
            protocol_type=protocol_type,
            oauth2_public_client_enabled=public_enabled,
            oauth2_personal_client_enabled=personal_enabled,
        )
        suffix = url_suffix
        if not public_enabled and not personal_enabled and least_privilege == "application":
            suffix = f"application/{url_suffix}"

        assert MCPServerHandler.get_mcp_server_url(server, least_privilege) == (
            f"http://example.com/bk-apigateway/prod/api/v2/mcp-servers/test-mcp/{suffix}"
        )

    # ========== build_guideline 测试 ==========

    def test_build_guideline(self, fake_gateway, fake_stage, mocker):
        """测试 build_guideline 返回渲染后的内容"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            name="test-mcp",
            description="A test MCP server",
            oauth2_public_client_enabled=True,
            oauth2_personal_client_enabled=False,
        )

        mock_render = mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline for test-mcp",
        )

        result = MCPServerHandler.build_guideline(mcp_server, user_tenant_id="tenant_1")

        assert result == "# Guideline for test-mcp"
        context = mock_render.call_args.kwargs["context"]
        assert context["oauth2_public_client_enabled"] is True
        assert context["oauth2_personal_client_enabled"] is False
        assert "personal-token.md" in context["bk_personal_token_doc_url"]

    def test_build_guideline_with_least_privilege(self, fake_gateway, fake_stage, mocker):
        """测试 build_guideline 传入 least_privilege 参数"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            name="test-mcp",
        )

        mock_render = mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline",
        )

        MCPServerHandler.build_guideline(
            mcp_server,
            least_privilege=MCPServerLeastPrivilegeEnum.APPLICATION.value,
        )

        # 验证 render_to_string 被调用
        mock_render.assert_called_once()

    @pytest.mark.parametrize(
        ("public_enabled", "personal_enabled", "language", "others_heading", "expected_headings", "always_valid_text"),
        [
            (
                False,
                False,
                "zh-hans",
                "## 其他",
                ["### X-Bkapi-Authorization"],
                "始终有效",
            ),
            (
                True,
                False,
                "zh-hans",
                "## 其他",
                ["### OAuth2 公开客户端模式", "### X-Bkapi-Authorization"],
                "始终有效",
            ),
            (
                False,
                True,
                "zh-hans",
                "## 其他",
                ["### 个人令牌", "### X-Bkapi-Authorization"],
                "始终有效",
            ),
            (
                True,
                True,
                "zh-hans",
                "## 其他",
                ["### OAuth2 公开客户端模式", "### 个人令牌", "### X-Bkapi-Authorization"],
                "始终有效",
            ),
            (
                True,
                True,
                "en",
                "## Others",
                ["### OAuth2 Public Client Mode", "### Personal Token", "### X-Bkapi-Authorization"],
                "always valid",
            ),
        ],
    )
    def test_build_guideline_auth_sections(
        self,
        fake_gateway,
        fake_stage,
        public_enabled,
        personal_enabled,
        language,
        others_heading,
        expected_headings,
        always_valid_text,
    ):
        """按开关渲染认证说明，顺序为公开客户端、个人令牌、X-Bkapi-Authorization"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            name="test-mcp",
            oauth2_public_client_enabled=public_enabled,
            oauth2_personal_client_enabled=personal_enabled,
        )

        with translation.override(language):
            result = MCPServerHandler.build_guideline(mcp_server)

        auth_section = result.split(others_heading)[0]
        headings = re.findall(r"^### .+$", auth_section, re.M)
        assert headings == expected_headings
        assert (always_valid_text in auth_section) is (public_enabled or personal_enabled)
        assert "### X-Bkapi-Authorization" in result
        if personal_enabled:
            assert "personal-token.md" in auth_section
            assert "{{bk_personal_token_doc_url}}" not in result
        else:
            assert "personal-token.md" not in auth_section

    # ========== apply_category_filter 测试 ==========

    def test_apply_category_filter_empty(self, fake_gateway, fake_stage):
        """空分类列表不做过滤"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        queryset = MCPServer.objects.filter(id=mcp_server.id)

        result = MCPServerHandler.apply_category_filter(queryset, [])

        assert list(result) == list(queryset)

    def test_apply_category_filter_or_logic(self, fake_gateway, fake_stage):
        """不包含特殊分类时使用 OR 逻辑"""
        MCPServerCategory.objects.all().delete()

        cat_a = G(MCPServerCategory, name="CatA", is_active=True)
        cat_b = G(MCPServerCategory, name="CatB", is_active=True)

        server_a = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_a.categories.add(cat_a)

        server_b = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_b.categories.add(cat_b)

        server_none = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        queryset = MCPServer.objects.filter(gateway=fake_gateway)
        result = MCPServerHandler.apply_category_filter(queryset, ["CatA", "CatB"])

        result_ids = set(result.values_list("id", flat=True))
        assert server_a.id in result_ids
        assert server_b.id in result_ids
        assert server_none.id not in result_ids

    def test_apply_category_filter_and_logic_with_special(self, fake_gateway, fake_stage):
        """包含 Official 分类时使用 AND 逻辑"""
        MCPServerCategory.objects.all().delete()

        official_cat = G(MCPServerCategory, name=OFFICIAL_MCP_CATEGORY_NAME, is_active=True)
        devops_cat = G(MCPServerCategory, name="DevOps", is_active=True)

        # 同时属于两个分类的 server
        server_both = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_both.categories.add(official_cat, devops_cat)

        # 只属于一个分类的 server
        server_official_only = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_official_only.categories.add(official_cat)

        queryset = MCPServer.objects.filter(gateway=fake_gateway)
        result = MCPServerHandler.apply_category_filter(queryset, [OFFICIAL_MCP_CATEGORY_NAME, "DevOps"])

        result_ids = set(result.values_list("id", flat=True))
        assert server_both.id in result_ids
        assert server_official_only.id not in result_ids

    def test_apply_category_filter_inactive_category(self, fake_gateway, fake_stage):
        """未激活的分类不匹配"""
        MCPServerCategory.objects.all().delete()

        inactive_cat = G(MCPServerCategory, name="InactiveCat", is_active=False)
        server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server.categories.add(inactive_cat)

        queryset = MCPServer.objects.filter(gateway=fake_gateway)
        result = MCPServerHandler.apply_category_filter(queryset, ["InactiveCat"])

        assert result.count() == 0

    def test_apply_category_filter_uncategorized(self, fake_gateway, fake_stage):
        """未分类匹配没有任何启用常规分类的 MCPServer"""
        MCPServerCategory.objects.all().delete()

        official_cat = G(MCPServerCategory, name=OFFICIAL_MCP_CATEGORY_NAME, is_active=True)
        uncategorized_cat = G(MCPServerCategory, name=UNCATEGORIZED_MCP_CATEGORY_NAME, is_active=True)
        devops_cat = G(MCPServerCategory, name="DevOps", is_active=True)
        inactive_cat = G(MCPServerCategory, name="InactiveCat", is_active=False)

        server_none = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        server_official_only = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_official_only.categories.add(official_cat)

        server_inactive_only = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_inactive_only.categories.add(inactive_cat)

        server_uncategorized = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_uncategorized.categories.add(uncategorized_cat)

        # 显式关联未分类但同时属于常规分类，不算未分类
        server_uncategorized_devops = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_uncategorized_devops.categories.add(uncategorized_cat, devops_cat)

        server_devops = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_devops.categories.add(devops_cat)

        queryset = MCPServer.objects.filter(gateway=fake_gateway)
        uncategorized_ids = {
            server_none.id,
            server_official_only.id,
            server_inactive_only.id,
            server_uncategorized.id,
        }

        result = MCPServerHandler.apply_category_filter(queryset, [UNCATEGORIZED_MCP_CATEGORY_NAME])
        assert set(result.values_list("id", flat=True)) == uncategorized_ids

    def test_apply_category_filter_uncategorized_or_logic(self, fake_gateway, fake_stage):
        """未分类与常规分类使用 OR 逻辑"""
        MCPServerCategory.objects.all().delete()

        G(MCPServerCategory, name=UNCATEGORIZED_MCP_CATEGORY_NAME, is_active=True)
        devops_cat = G(MCPServerCategory, name="DevOps", is_active=True)
        monitor_cat = G(MCPServerCategory, name="Monitoring", is_active=True)

        server_none = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        server_devops = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_devops.categories.add(devops_cat)

        server_monitor = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_monitor.categories.add(monitor_cat)

        queryset = MCPServer.objects.filter(gateway=fake_gateway)
        result = MCPServerHandler.apply_category_filter(queryset, [UNCATEGORIZED_MCP_CATEGORY_NAME, "DevOps"])

        result_ids = set(result.values_list("id", flat=True))
        assert server_none.id in result_ids
        assert server_devops.id in result_ids
        assert server_monitor.id not in result_ids

    def test_apply_category_filter_uncategorized_and_logic_with_special(self, fake_gateway, fake_stage):
        """未分类与 Official 使用 AND 逻辑"""
        MCPServerCategory.objects.all().delete()

        official_cat = G(MCPServerCategory, name=OFFICIAL_MCP_CATEGORY_NAME, is_active=True)
        devops_cat = G(MCPServerCategory, name="DevOps", is_active=True)

        server_none = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        server_official_only = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_official_only.categories.add(official_cat)

        server_official_devops = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        server_official_devops.categories.add(official_cat, devops_cat)

        queryset = MCPServer.objects.filter(gateway=fake_gateway)
        result = MCPServerHandler.apply_category_filter(
            queryset, [OFFICIAL_MCP_CATEGORY_NAME, UNCATEGORIZED_MCP_CATEGORY_NAME]
        )

        assert set(result.values_list("id", flat=True)) == {server_official_only.id}

    # ========== build_list_queryset 测试 ==========

    def test_build_list_queryset_basic(self, fake_gateway, fake_stage):
        """基础查询：只返回 ACTIVE 的 MCPServer"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        active_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        inactive_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.INACTIVE.value,
        )

        result = MCPServerHandler.build_list_queryset()
        result_ids = set(result.values_list("id", flat=True))

        assert active_server.id in result_ids
        assert inactive_server.id not in result_ids

    def test_build_list_queryset_with_keyword(self, fake_gateway, fake_stage):
        """关键字过滤"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            name="unique_keyword_test",
        )

        result = MCPServerHandler.build_list_queryset(keyword="unique_keyword")
        result_ids = set(result.values_list("id", flat=True))
        assert server.id in result_ids

        result_empty = MCPServerHandler.build_list_queryset(keyword="nonexistent_xyz")
        assert server.id not in set(result_empty.values_list("id", flat=True))

    def test_build_list_queryset_with_is_public(self, fake_gateway, fake_stage):
        """按 is_public 过滤"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        public_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        private_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=False,
        )

        result_public = MCPServerHandler.build_list_queryset(is_public=True)
        result_public_ids = set(result_public.values_list("id", flat=True))
        assert public_server.id in result_public_ids
        assert private_server.id not in result_public_ids

        result_private = MCPServerHandler.build_list_queryset(is_public=False)
        result_private_ids = set(result_private.values_list("id", flat=True))
        assert private_server.id in result_private_ids
        assert public_server.id not in result_private_ids

    def test_build_list_queryset_with_category(self, fake_gateway, fake_stage):
        """按单个分类过滤"""
        MCPServerCategory.objects.all().delete()

        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        cat = G(MCPServerCategory, name="TestCat", is_active=True)
        server_with_cat = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        server_with_cat.categories.add(cat)

        server_no_cat = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        result = MCPServerHandler.build_list_queryset(category="TestCat")
        result_ids = set(result.values_list("id", flat=True))
        assert server_with_cat.id in result_ids
        assert server_no_cat.id not in result_ids

    def test_build_list_queryset_with_category_uncategorized(self, fake_gateway, fake_stage):
        """单分类筛选 Uncategorized 时按未分类语义匹配，而非显式关联"""
        MCPServerCategory.objects.all().delete()

        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        uncategorized_cat = G(MCPServerCategory, name=UNCATEGORIZED_MCP_CATEGORY_NAME, is_active=True)
        devops_cat = G(MCPServerCategory, name="DevOps", is_active=True)

        server_no_cat = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # 显式关联未分类但同时属于常规分类，不算未分类
        server_uncategorized_devops = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        server_uncategorized_devops.categories.add(uncategorized_cat, devops_cat)

        result = MCPServerHandler.build_list_queryset(category=UNCATEGORIZED_MCP_CATEGORY_NAME)
        result_ids = set(result.values_list("id", flat=True))
        assert server_no_cat.id in result_ids
        assert server_uncategorized_devops.id not in result_ids

    def test_build_list_queryset_with_categories(self, fake_gateway, fake_stage):
        """按多个分类过滤"""
        MCPServerCategory.objects.all().delete()

        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        cat_a = G(MCPServerCategory, name="CatA", is_active=True)
        cat_b = G(MCPServerCategory, name="CatB", is_active=True)

        server_a = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        server_a.categories.add(cat_a)

        server_b = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        server_b.categories.add(cat_b)

        result = MCPServerHandler.build_list_queryset(categories=["CatA", "CatB"])
        result_ids = set(result.values_list("id", flat=True))
        assert server_a.id in result_ids
        assert server_b.id in result_ids

    def test_build_list_queryset_inactive_gateway_excluded(self, fake_gateway, fake_stage):
        """网关未启用的 MCPServer 应被排除"""
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        result = MCPServerHandler.build_list_queryset()
        assert server.id not in set(result.values_list("id", flat=True))

    def test_build_list_queryset_with_ids(self, fake_gateway, fake_stage):
        """按 ID 列表批量筛选"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        server_a = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        server_b = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        server_c = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # 只筛选 server_a 和 server_c
        result = MCPServerHandler.build_list_queryset(ids=[server_a.id, server_c.id])
        result_ids = set(result.values_list("id", flat=True))
        assert server_a.id in result_ids
        assert server_c.id in result_ids
        assert server_b.id not in result_ids

    def test_build_list_queryset_with_ids_empty_list(self, fake_gateway, fake_stage):
        """ids 为空列表时不做筛选，返回所有"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        # ids=[] (falsy) 不应过滤
        result = MCPServerHandler.build_list_queryset(ids=[])
        result_ids = set(result.values_list("id", flat=True))
        assert server.id in result_ids

    def test_build_list_queryset_with_ids_nonexistent(self, fake_gateway, fake_stage):
        """ids 中包含不存在的 ID 时，只返回存在的"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        result = MCPServerHandler.build_list_queryset(ids=[server.id, 999999])
        result_ids = set(result.values_list("id", flat=True))
        assert server.id in result_ids
        assert 999999 not in result_ids

    def test_build_list_queryset_with_names(self, fake_gateway, fake_stage):
        """按名称列表精确筛选，忽略不存在的名称"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="requested-server",
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="unrequested-server",
            status=MCPServerStatusEnum.ACTIVE.value,
        )

        result = MCPServerHandler.build_list_queryset(names=[server.name, "missing-server"])

        assert list(result.values_list("id", flat=True)) == [server.id]

    # ========== build_list_context 测试 ==========

    def test_build_list_context_basic(self, fake_gateway, fake_stage):
        """基础上下文包含 gateways 和 stages"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        context = MCPServerHandler.build_list_context([mcp_server])

        assert "gateways" in context
        assert "stages" in context
        assert fake_gateway.id in context["gateways"]
        assert fake_stage.id in context["stages"]

    def test_build_list_context_with_prompts_count(self, fake_gateway, fake_stage):
        """include_prompts_count=True 时包含 prompts_count_map"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        G(
            MCPServerExtend,
            mcp_server=mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps([{"id": 1}, {"id": 2}]),
        )

        context = MCPServerHandler.build_list_context([mcp_server], include_prompts_count=True)

        assert "prompts_count_map" in context
        assert context["prompts_count_map"][mcp_server.id] == 2

    def test_build_list_context_with_least_privileges(self, fake_gateway, fake_stage):
        """include_least_privileges=True 时包含 least_privileges"""
        rv = self._make_resource_version_with_data(
            fake_gateway,
            [{"name": "tool_a", "auth_verified_required": False}],
        )
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=rv)

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, _resource_names="tool_a")

        context = MCPServerHandler.build_list_context([mcp_server], include_least_privileges=True)

        assert "least_privileges" in context
        key = mcp_server.id
        assert key in context["least_privileges"]

    def test_build_list_context_empty(self, fake_gateway):
        """空列表应返回空 gateways/stages"""
        context = MCPServerHandler.build_list_context([])

        assert context["gateways"] == {}
        assert context["stages"] == {}

    # ========== build_retrieve_context 测试 ==========

    def test_build_retrieve_context_ok(self, fake_gateway, fake_stage, mocker):
        """正常情况下返回完整上下文"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
            _resource_names="tool_a",
        )

        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline",
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )

        context = MCPServerHandler.build_retrieve_context(mcp_server)

        assert "gateways" in context
        assert "stages" in context
        assert "labels" in context
        assert "tool_name_map" in context
        assert "prompts_count_map" in context
        assert "prompts" in context
        assert "user_custom_doc" in context
        assert "least_privileges" in context

    def test_build_retrieve_context_check_public_raises(self, fake_gateway, fake_stage):
        """check_public=True 且非公开非维护者时应抛出异常"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=False,
        )

        with pytest.raises(Exception):
            MCPServerHandler.build_retrieve_context(mcp_server, check_public=True, username="other")

    def test_build_retrieve_context_inactive_raises(self, fake_gateway, fake_stage):
        """MCPServer 未启用时应抛出异常"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.INACTIVE.value,
            is_public=True,
        )

        with pytest.raises(Exception):
            MCPServerHandler.build_retrieve_context(mcp_server)

    # ========== save_mcp_servers 测试 ==========

    @staticmethod
    def _assert_sync_audit(log, gateway_id, op_type, instance_id, instance_name, before, after):
        assert log.op_type == op_type.value
        assert log.op_status == OpStatusEnum.SUCCESS.value
        assert log.username == "sync-user"
        assert log.op_object_group == str(gateway_id)
        assert log.op_object_id == str(instance_id)
        assert log.op_object == instance_name
        assert log.comment == "sync comment"
        assert json.loads(log.data_before) == json.loads(json.dumps(before, cls=DjangoJSONEncoder))
        assert json.loads(log.data_after) == json.loads(json.dumps(after, cls=DjangoJSONEncoder))

    @pytest.mark.parametrize("action", ["created", "updated"])
    @pytest.mark.parametrize("target_app_codes", [None, [], ["existing-app", "new-app"]])
    def test_save_mcp_servers_shares_resolved_names_with_audits(
        self, fake_gateway, fake_stage, action, target_app_codes
    ):
        resolved_name = "resolved-server"
        service_before = {}
        permission_before = {}
        if action == "updated":
            existing = G(
                MCPServer,
                gateway=fake_gateway,
                stage=fake_stage,
                name=resolved_name,
                description="old description",
                status=MCPServerStatusEnum.INACTIVE.value,
            )
            service_before = get_model_dict(existing)
            permission = G(MCPServerAppPermission, mcp_server=existing, bk_app_code="existing-app")
            permission_before = get_model_dict(permission)
            unrelated_permission = G(MCPServerAppPermission, mcp_server=existing, bk_app_code="unrelated-app")
            unrelated_before = get_model_dict(unrelated_permission)

        other_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="resolved-without-targets",
            description="other old description",
        )
        other_before = get_model_dict(other_server)
        other_permission = G(MCPServerAppPermission, mcp_server=other_server, bk_app_code="other-app")
        other_permission_before = get_model_dict(other_permission)
        mcp_data = {
            "name": "server",
            "description": "new description",
            "resource_names": ["res1"],
            "status": MCPServerStatusEnum.ACTIVE.value,
        }
        if target_app_codes is not None:
            mcp_data["target_app_codes"] = target_app_codes

        with (
            patch.object(MCPServerHandler, "get_valid_resource_names", return_value={"res1"}),
            patch.object(MCPServerHandler, "sync_permissions"),
            patch.object(
                MCPServerHandler, "get_mcp_server_name", side_effect=[resolved_name, other_server.name]
            ) as resolve_name,
            patch(
                "apigateway.biz.mcp_server.mcp_server.record_mcp_server_sync_audits",
                wraps=record_mcp_server_sync_audits,
            ) as service_audits,
            patch(
                "apigateway.biz.mcp_server.mcp_server.record_mcp_server_permission_sync_audits",
                wraps=record_mcp_server_permission_sync_audits,
            ) as permission_audits,
        ):
            results = MCPServerHandler.save_mcp_servers(
                gateway_id=fake_gateway.id,
                gateway_name=fake_gateway.name,
                stage_id=fake_stage.id,
                stage_name=fake_stage.name,
                mcp_servers_data=[
                    mcp_data,
                    {"name": "without-targets", "description": "other new description", "resource_names": ["res1"]},
                ],
                username="sync-user",
                comment="sync comment",
            )

        assert resolve_name.call_count == 2
        assert results[0]["name"] == resolved_name
        assert results[0]["action"] == action
        assert results[1] == {"name": other_server.name, "action": "updated", "id": other_server.id}
        server = MCPServer.objects.get(id=results[0]["id"])
        assert server.name == resolved_name
        expected_service_before_map = {other_server.name: other_before}
        if action == "updated":
            assert server.id == existing.id
            expected_service_before_map[resolved_name] = service_before
            unrelated_permission.refresh_from_db()
            assert get_model_dict(unrelated_permission) == unrelated_before
        assert service_audits.call_args.kwargs["data_before_map"] == expected_service_before_map
        expected_permission_before_map = {}
        if action == "updated" and target_app_codes:
            expected_permission_before_map[resolved_name] = {
                "existing-app": permission_before,
                "unrelated-app": unrelated_before,
            }
        assert permission_audits.call_args.kwargs["data_before_map"] == expected_permission_before_map
        other_permission.refresh_from_db()
        assert get_model_dict(other_permission) == other_permission_before

        logs = AuditEventLog.objects.filter(op_object_group=fake_gateway.id, comment="sync comment")
        service_logs = logs.filter(op_object_type=OpObjectTypeEnum.MCP_SERVER.value)
        assert service_logs.count() == 2
        self._assert_sync_audit(
            service_logs.get(op_object_id=server.id),
            fake_gateway.id,
            OpTypeEnum.CREATE if action == "created" else OpTypeEnum.MODIFY,
            server.id,
            resolved_name,
            service_before,
            get_model_dict(server),
        )
        other_server.refresh_from_db()
        self._assert_sync_audit(
            service_logs.get(op_object_id=other_server.id),
            fake_gateway.id,
            OpTypeEnum.MODIFY,
            other_server.id,
            other_server.name,
            other_before,
            get_model_dict(other_server),
        )
        permission_logs = logs.filter(op_object_type=OpObjectTypeEnum.MCP_SERVER_PERMISSION.value)
        assert set(permission_logs.values_list("op_object", flat=True)) == set(target_app_codes or [])
        assert permission_logs.count() == len(target_app_codes or [])
        for app_code in target_app_codes or []:
            permission = MCPServerAppPermission.objects.get(mcp_server=server, bk_app_code=app_code)
            before = permission_before if app_code == "existing-app" else {}
            self._assert_sync_audit(
                permission_logs.get(op_object=app_code),
                fake_gateway.id,
                OpTypeEnum.MODIFY if before else OpTypeEnum.CREATE,
                permission.id,
                app_code,
                before,
                get_model_dict(permission),
            )

    def test_sync_snapshots_use_resolved_names_within_gateway(self, fake_gateway, fake_stage):
        server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, name="resolved-server")
        permission = G(MCPServerAppPermission, mcp_server=server, bk_app_code="app")
        foreign_server = G(MCPServer, gateway=self.gateway, name="foreign-resolved-server")
        G(MCPServerAppPermission, mcp_server=foreign_server, bk_app_code="app")
        full_names = [server.name, foreign_server.name, "missing-server"]

        assert get_mcp_server_sync_data_before_map(fake_gateway.id, full_names) == {
            server.name: get_model_dict(server)
        }
        assert get_mcp_server_permission_sync_data_before_map(fake_gateway.id, full_names) == {
            server.name: {"app": get_model_dict(permission)}
        }
        with CaptureQueriesContext(connection) as queries:
            assert get_mcp_server_sync_data_before_map(fake_gateway.id, []) == {}
            assert get_mcp_server_permission_sync_data_before_map(fake_gateway.id, []) == {}
        assert len(queries) == 0

    def test_save_mcp_servers_create(self, fake_gateway, fake_stage):
        """创建新的 MCP Server"""
        with (
            patch.object(MCPServerHandler, "get_valid_resource_names", return_value={"res1"}),
            patch.object(MCPServerHandler, "sync_permissions"),
        ):
            results = MCPServerHandler.save_mcp_servers(
                gateway_id=fake_gateway.id,
                gateway_name=fake_gateway.name,
                stage_id=fake_stage.id,
                stage_name=fake_stage.name,
                mcp_servers_data=[
                    {
                        "name": "server1",
                        "description": "test server",
                        "resource_names": ["res1"],
                        "tool_names": ["res1"],
                        "is_public": True,
                        "status": MCPServerStatusEnum.ACTIVE.value,
                    }
                ],
            )

        assert len(results) == 1
        assert results[0]["action"] == "created"
        assert results[0]["name"] == f"{fake_gateway.name}-{fake_stage.name}-server1"

        instance = MCPServer.objects.get(id=results[0]["id"])
        assert instance.description == "test server"
        assert instance.resource_names == ["res1"]

    def test_save_mcp_servers_update(self, fake_gateway, fake_stage):
        """更新已有的 MCP Server"""
        full_name = MCPServerHandler.get_mcp_server_name(
            gateway_name=fake_gateway.name, stage_name=fake_stage.name, name="server1"
        )
        existing = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name=full_name,
            description="old",
            status=MCPServerStatusEnum.INACTIVE.value,
        )

        with (
            patch.object(MCPServerHandler, "get_valid_resource_names", return_value={"res1"}),
            patch.object(MCPServerHandler, "sync_permissions"),
        ):
            results = MCPServerHandler.save_mcp_servers(
                gateway_id=fake_gateway.id,
                gateway_name=fake_gateway.name,
                stage_id=fake_stage.id,
                stage_name=fake_stage.name,
                mcp_servers_data=[
                    {
                        "name": "server1",
                        "description": "updated",
                        "resource_names": ["res1"],
                        "tool_names": ["res1"],
                        "is_public": True,
                        "status": MCPServerStatusEnum.ACTIVE.value,
                    }
                ],
            )

        assert len(results) == 1
        assert results[0]["action"] == "updated"
        assert results[0]["id"] == existing.id

        existing.refresh_from_db()
        assert existing.description == "updated"
        assert existing.status == MCPServerStatusEnum.ACTIVE.value

    def test_save_mcp_servers_with_permissions(self, fake_gateway, fake_stage):
        """创建时同步权限"""
        with (
            patch.object(MCPServerHandler, "get_valid_resource_names", return_value={"res1"}),
            patch.object(MCPServerHandler, "sync_permissions") as mock_sync,
        ):
            results = MCPServerHandler.save_mcp_servers(
                gateway_id=fake_gateway.id,
                gateway_name=fake_gateway.name,
                stage_id=fake_stage.id,
                stage_name=fake_stage.name,
                mcp_servers_data=[
                    {
                        "name": "server1",
                        "description": "test",
                        "resource_names": ["res1"],
                        "tool_names": ["res1"],
                        "is_public": True,
                        "status": MCPServerStatusEnum.ACTIVE.value,
                        "target_app_codes": ["app1", "app2"],
                    }
                ],
            )

        mcp_server_id = results[0]["id"]
        assert MCPServerAppPermission.objects.filter(mcp_server_id=mcp_server_id).count() == 2
        mock_sync.assert_called_once_with(mcp_server_id)

    def test_save_mcp_servers_with_categories(self, fake_gateway, fake_stage):
        """官方网关创建时同步特殊分类"""
        fake_gateway.is_official = True
        fake_gateway.save()
        MCPServerCategory.objects.get_or_create(name="Official", defaults={"display_name": "官方"})

        with (
            patch.object(MCPServerHandler, "get_valid_resource_names", return_value={"res1"}),
            patch.object(MCPServerHandler, "sync_permissions"),
        ):
            results = MCPServerHandler.save_mcp_servers(
                gateway_id=fake_gateway.id,
                gateway_name=fake_gateway.name,
                stage_id=fake_stage.id,
                stage_name=fake_stage.name,
                mcp_servers_data=[
                    {
                        "name": "server1",
                        "description": "test",
                        "resource_names": ["res1"],
                        "tool_names": ["res1"],
                        "is_public": True,
                        "status": MCPServerStatusEnum.ACTIVE.value,
                        "category_names": ["Official"],
                    }
                ],
            )

        instance = MCPServer.objects.get(id=results[0]["id"])
        assert list(instance.categories.values_list("name", flat=True)) == ["Official"]

    def test_save_mcp_servers_rejects_ai_resource(self, fake_gateway, fake_stage):
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        resource_version.data = [{"name": "ai-resource", "kind": ResourceKindEnum.AI.value}]
        resource_version.save()
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=resource_version)

        with pytest.raises(APIError) as exc_info:
            MCPServerHandler.save_mcp_servers(
                gateway_id=fake_gateway.id,
                gateway_name=fake_gateway.name,
                stage_id=fake_stage.id,
                stage_name=fake_stage.name,
                mcp_servers_data=[
                    {
                        "name": "server1",
                        "description": "test",
                        "resource_names": ["ai-resource"],
                        "tool_names": ["ai-resource"],
                        "is_public": True,
                        "status": MCPServerStatusEnum.ACTIVE.value,
                    }
                ],
            )

        assert "ai-resource" in exc_info.value.code.message
        assert not MCPServer.objects.filter(gateway=fake_gateway, stage=fake_stage).exists()

    @pytest.mark.parametrize("category_input", ["omitted", "empty", "selected"])
    @pytest.mark.parametrize("is_official", [False, True])
    def test_save_mcp_servers_category_update(self, fake_gateway, fake_stage, category_input, is_official):
        fake_gateway.is_official = is_official
        fake_gateway.save(update_fields=["is_official"])
        instance = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name=MCPServerHandler.get_mcp_server_name(fake_gateway.name, fake_stage.name, "server1"),
        )
        previous = G(MCPServerCategory, name="Previous", is_active=False)
        instance.categories.add(previous)
        for name in ["Official", "Featured", "DevOps"]:
            MCPServerCategory.objects.get_or_create(name=name, defaults={"display_name": name})
        data = {"name": "server1", "resource_names": ["res1"]}
        if category_input != "omitted":
            data["category_names"] = ["Official", "Featured", "DevOps"] if category_input == "selected" else []

        with (
            patch.object(MCPServerHandler, "get_valid_resource_names", return_value={"res1"}),
            patch.object(MCPServerHandler, "sync_permissions"),
        ):
            MCPServerHandler.save_mcp_servers(
                gateway_id=fake_gateway.id,
                gateway_name=fake_gateway.name,
                stage_id=fake_stage.id,
                stage_name=fake_stage.name,
                mcp_servers_data=[data],
            )

        expected = {
            "omitted": {"Previous"},
            "empty": set(),
            "selected": {"Official", "Featured", "DevOps"} if is_official else {"DevOps"},
        }[category_input]
        assert set(instance.categories.values_list("name", flat=True)) == expected

    # ========== _sync_mcp_server_permissions 测试 ==========

    def test_sync_mcp_server_permissions(self, fake_gateway, fake_stage):
        """调用权限同步"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        with patch.object(MCPServerHandler, "sync_permissions") as mock_sync:
            MCPServerHandler._sync_mcp_server_permissions(mcp_server.id, ["app1", "app2"])

        assert MCPServerAppPermission.objects.filter(mcp_server_id=mcp_server.id).count() == 2
        mock_sync.assert_called_once_with(mcp_server.id)

    # ========== _sync_mcp_server_categories 测试 ==========

    def test_sync_mcp_server_categories_set(self, fake_gateway, fake_stage):
        """设置分类"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        MCPServerCategory.objects.get_or_create(name="DevOps", defaults={"display_name": "运维"})

        MCPServerHandler._sync_mcp_server_categories(mcp_server, ["DevOps"])

        assert list(mcp_server.categories.values_list("name", flat=True)) == ["DevOps"]

    def test_sync_mcp_server_categories_clear(self, fake_gateway, fake_stage):
        """传空列表清除分类"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        cat, _ = MCPServerCategory.objects.get_or_create(name="DevOps", defaults={"display_name": "运维"})
        mcp_server.categories.add(cat)

        MCPServerHandler._sync_mcp_server_categories(mcp_server, [])

        assert mcp_server.categories.count() == 0

    @pytest.mark.parametrize(
        "is_official, category_names, expected",
        [
            (False, ["Official", "Featured", "DevOps"], {"DevOps"}),
            (False, ["Official", "Featured"], set()),
            (False, [], set()),
            (True, ["Official", "Featured", "DevOps"], {"Official", "Featured", "DevOps"}),
        ],
    )
    def test_sync_mcp_server_categories_special(self, fake_gateway, fake_stage, is_official, category_names, expected):
        """非官方网关传入的特殊分类被忽略，已绑定的特殊分类按声明同步移除；官方网关按声明写入"""
        fake_gateway.is_official = is_official
        fake_gateway.save()
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        for name in ["Official", "Featured", "DevOps"]:
            MCPServerCategory.objects.get_or_create(name=name, defaults={"display_name": name})
        mcp_server.categories.add(MCPServerCategory.objects.get(name="Featured"))

        MCPServerHandler._sync_mcp_server_categories(mcp_server, category_names)

        assert set(mcp_server.categories.values_list("name", flat=True)) == expected

    def test_sync_mcp_server_categories_none_noop(self, fake_gateway, fake_stage):
        """传 None 不操作"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        cat, _ = MCPServerCategory.objects.get_or_create(name="Official", defaults={"display_name": "官方"})
        mcp_server.categories.add(cat)

        MCPServerHandler._sync_mcp_server_categories(mcp_server, None)

        assert mcp_server.categories.count() == 1

    def test_build_batch_agent_client_config_empty_list(self):
        """测试空列表返回空配置"""
        result = MCPServerHandler.build_batch_agent_client_config([], "cursor", {}, user_tenant_id="")
        assert result == {"mcpServers": {}}

    def test_build_batch_agent_client_config_cursor(self, fake_gateway, fake_stage):
        """测试批量生成 Cursor 配置"""
        server1 = G(
            MCPServer,
            name="server-1",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1",
            oauth2_public_client_enabled=False,
        )
        server2 = G(
            MCPServer,
            name="server-2",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource2",
            oauth2_public_client_enabled=False,
        )

        least_privileges = {server1.id: "", server2.id: ""}

        result = MCPServerHandler.build_batch_agent_client_config(
            [server1, server2], "cursor", least_privileges, user_tenant_id=""
        )

        assert "mcpServers" in result
        assert "server-1" in result["mcpServers"]
        assert "server-2" in result["mcpServers"]

        # 验证 Cursor 配置结构（不带 type 字段）
        config1 = result["mcpServers"]["server-1"]
        assert "url" in config1
        assert "type" not in config1
        assert "headers" in config1
        assert "X-Bkapi-Authorization" in config1["headers"]

    def test_build_batch_agent_client_config_codebuddy(self, fake_gateway, fake_stage):
        """测试批量生成 CodeBuddy 配置（包含 transportType）"""
        server = G(
            MCPServer,
            name="codebuddy-server",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1",
            oauth2_public_client_enabled=False,
            protocol_type="streamable_http",
        )

        least_privileges = {server.id: ""}

        result = MCPServerHandler.build_batch_agent_client_config(
            [server], "codebuddy", least_privileges, user_tenant_id=""
        )

        config = result["mcpServers"]["codebuddy-server"]
        assert "url" in config
        assert "transportType" in config
        assert config["transportType"] == "streamable-http"
        assert "type" not in config

    def test_build_batch_agent_client_config_claude(self, fake_gateway, fake_stage):
        """测试批量生成 Claude 配置（包含 type 字段，顶层 key 为 mcpServers）"""
        server = G(
            MCPServer,
            name="claude-server",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1",
            oauth2_public_client_enabled=False,
            protocol_type="streamable_http",
        )

        least_privileges = {server.id: ""}

        result = MCPServerHandler.build_batch_agent_client_config(
            [server], "claude", least_privileges, user_tenant_id=""
        )

        # Claude 顶层 key 为 mcpServers
        assert "mcpServers" in result
        config = result["mcpServers"]["claude-server"]
        assert "url" in config
        assert "type" in config
        assert config["type"] == "http"
        assert "transportType" not in config

    def test_build_batch_agent_client_config_vscode(self, fake_gateway, fake_stage):
        """测试批量生成 VSCode 配置（包含 type 字段，顶层 key 为 servers）"""
        server = G(
            MCPServer,
            name="vscode-server",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1",
            oauth2_public_client_enabled=False,
            protocol_type="streamable_http",
        )

        least_privileges = {server.id: ""}

        result = MCPServerHandler.build_batch_agent_client_config(
            [server], "vscode", least_privileges, user_tenant_id=""
        )

        # VSCode 顶层 key 为 servers
        assert "servers" in result
        assert "mcpServers" not in result
        config = result["servers"]["vscode-server"]
        assert "url" in config
        assert "type" in config
        assert config["type"] == "http"

    def test_build_batch_agent_client_config_oauth2_public_client_enabled(self, fake_gateway, fake_stage, settings):
        """测试 OAuth2 公开客户端模式开启时不包含认证请求头"""
        server = G(
            MCPServer,
            name="oauth2-server",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1",
            oauth2_public_client_enabled=True,
        )

        least_privileges = {server.id: ""}

        result = MCPServerHandler.build_batch_agent_client_config(
            [server], "cursor", least_privileges, user_tenant_id=""
        )

        config = result["mcpServers"]["oauth2-server"]
        # OAuth2 公开客户端模式下不应该有 headers
        assert "headers" not in config or "X-Bkapi-Authorization" not in config.get("headers", {})

    def test_build_batch_agent_client_config_with_tenant(self, fake_gateway, fake_stage, settings):
        """测试多租户模式下包含租户 ID"""
        settings.ENABLE_MULTI_TENANT_MODE = True

        server = G(
            MCPServer,
            name="tenant-server",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1",
            oauth2_public_client_enabled=False,
        )

        least_privileges = {server.id: ""}

        result = MCPServerHandler.build_batch_agent_client_config(
            [server], "cursor", least_privileges, user_tenant_id="tenant-123"
        )

        config = result["mcpServers"]["tenant-server"]
        assert "headers" in config
        assert "X-Bk-Tenant-Id" in config["headers"]
        assert config["headers"]["X-Bk-Tenant-Id"] == "tenant-123"

    def test_build_batch_agent_client_config_sse_protocol(self, fake_gateway, fake_stage):
        """测试 SSE 协议类型"""
        server = G(
            MCPServer,
            name="sse-server",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1",
            oauth2_public_client_enabled=False,
            protocol_type="sse",
        )

        least_privileges = {server.id: ""}

        result = MCPServerHandler.build_batch_agent_client_config(
            [server], "codebuddy", least_privileges, user_tenant_id=""
        )

        config = result["mcpServers"]["sse-server"]
        # SSE 协议下 CodeBuddy 的 transportType 应为 sse
        assert config["transportType"] == "sse"

    def test_build_batch_agent_client_config_per_server_least_privilege(self, fake_gateway, fake_stage):
        """测试同一 gateway+stage 下不同 server 的 least_privilege 独立计算"""
        server1 = G(
            MCPServer,
            name="server-app",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource1",
            oauth2_public_client_enabled=False,
        )
        server2 = G(
            MCPServer,
            name="server-user",
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            _resource_names="resource2",
            oauth2_public_client_enabled=False,
        )

        # 不同的 least_privilege（按 mcp_server.id 为 key）
        least_privileges = {
            server1.id: MCPServerLeastPrivilegeEnum.APPLICATION.value,
            server2.id: MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value,
        }

        result = MCPServerHandler.build_batch_agent_client_config(
            [server1, server2], "cursor", least_privileges, user_tenant_id=""
        )

        assert "server-app" in result["mcpServers"]
        assert "server-user" in result["mcpServers"]


class TestMCPServerHandlerAppPermissionApplyRecordMap:
    """测试 get_app_permission_apply_record_map 方法"""

    def test_empty_permissions(self):
        result = MCPServerHandler.get_app_permission_apply_record_map([])
        assert result == {}

    def test_no_approved_apply_records(self, fake_gateway, fake_stage):
        """测试权限存在但无对应审批记录时返回空映射"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        permission = G(
            MCPServerAppPermission,
            mcp_server=mcp_server,
            bk_app_code="app1",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )
        # 不创建审批记录

        result = MCPServerHandler.get_app_permission_apply_record_map([permission])
        assert result == {}

    def test_with_approved_apply_record(self, fake_gateway, fake_stage):
        """测试有已审批记录时正确返回映射"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        permission = G(
            MCPServerAppPermission,
            mcp_server=mcp_server,
            bk_app_code="app1",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )
        apply_record = G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="app1",
            applied_by="test_user",
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        result = MCPServerHandler.get_app_permission_apply_record_map([permission])
        assert len(result) == 1
        assert (mcp_server.id, "app1") in result
        assert result[(mcp_server.id, "app1")].id == apply_record.id

    def test_dedup_multiple_records(self, fake_gateway, fake_stage):
        """测试同一 (mcp_server_id, bk_app_code) 有多条审批记录时取最新"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        permission = G(
            MCPServerAppPermission,
            mcp_server=mcp_server,
            bk_app_code="app1",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )
        old_time = now_datetime()
        new_time = old_time

        G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="app1",
            applied_by="old_user",
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
            handled_time=old_time,
        )
        new_apply = G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="app1",
            applied_by="new_user",
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
            handled_time=new_time,
        )

        result = MCPServerHandler.get_app_permission_apply_record_map([permission])
        assert len(result) == 1
        assert result[(mcp_server.id, "app1")].applied_by == "new_user"

    def test_ignores_non_approved_and_deleted(self, fake_gateway, fake_stage):
        """测试忽略未审批和已删除的审批记录"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        permission = G(
            MCPServerAppPermission,
            mcp_server=mcp_server,
            bk_app_code="app1",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )
        # 创建 PENDING 状态的记录（应被忽略）
        G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="app1",
            applied_by="pending_user",
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )
        # 创建已删除的 APPROVED 记录（应被忽略）
        G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="app1",
            applied_by="deleted_user",
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=True,
        )

        result = MCPServerHandler.get_app_permission_apply_record_map([permission])
        assert result == {}

    def test_multiple_permissions(self, fake_gateway, fake_stage):
        """测试多条权限记录混合场景"""
        mcp_server_1 = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server_2 = G(MCPServer, gateway=fake_gateway, stage=fake_stage)

        perm_1 = G(
            MCPServerAppPermission,
            mcp_server=mcp_server_1,
            bk_app_code="app1",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )
        perm_2 = G(
            MCPServerAppPermission,
            mcp_server=mcp_server_1,
            bk_app_code="app2",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )
        perm_3 = G(
            MCPServerAppPermission,
            mcp_server=mcp_server_2,
            bk_app_code="app1",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )
        # perm_4 是 GRANT 类型，不需要审批记录
        perm_4 = G(
            MCPServerAppPermission,
            mcp_server=mcp_server_2,
            bk_app_code="app2",
            grant_type=MCPServerAppPermissionGrantTypeEnum.GRANT.value,
        )

        apply_1 = G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server_1,
            bk_app_code="app1",
            applied_by="user1",
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )
        apply_2 = G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server_1,
            bk_app_code="app2",
            applied_by="user2",
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )
        apply_3 = G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server_2,
            bk_app_code="app1",
            applied_by="user3",
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        result = MCPServerHandler.get_app_permission_apply_record_map([perm_1, perm_2, perm_3, perm_4])
        # 只有 APPLY 类型才在映射中，perm_4(GRANT) 没有审批记录
        assert len(result) == 3
        assert result[(mcp_server_1.id, "app1")] == apply_1
        assert result[(mcp_server_1.id, "app2")] == apply_2
        assert result[(mcp_server_2.id, "app1")] == apply_3
        assert (mcp_server_2.id, "app2") not in result
