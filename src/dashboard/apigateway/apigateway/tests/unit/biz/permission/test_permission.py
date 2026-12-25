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

from apigateway.biz.permission import (
    ResourcePermissionHandler,
)
from apigateway.common.tenant.constants import (
    TENANT_ID_OPERATION,
    TenantModeEnum,
)


class TestPermissionDisplayNames:
    @pytest.mark.parametrize(
        "size, batch_sizes", [(100, [100]), (101, [100, 1]), (200, [100, 100]), (201, [100, 100, 1])]
    )
    def test_deduplicates_apps_and_users_and_batches(self, mocker, settings, size, batch_sizes):
        settings.ENABLE_MULTI_TENANT_MODE = True
        get_tenant = mocker.patch(
            "apigateway.biz.permission.permission.get_app_tenant_info_cached", return_value=("single", "tenant-1")
        )
        query = mocker.patch(
            "apigateway.components.bkuser.query_display_names_cached",
            side_effect=lambda tenant, names: [
                {"bk_username": name, "display_name": f"{tenant}:{name}"} for name in names.split(",")
            ],
        )
        records = [
            {
                "id": index,
                "bk_app_code": "app",
                "applied_by": f"user-{index}",
                "handled_by": ["user-0", "user-0"],
                "tenant_mode": "single",
                "tenant_id": "tenant-1",
            }
            for index in range(size)
        ]
        result = ResourcePermissionHandler.build_permission_display_names(records, force_convert=True)
        get_tenant.assert_called_once_with("app")
        assert [len(call.args[1].split(",")) for call in query.call_args_list] == batch_sizes
        assert result[size - 1]["applied_by"] == f"tenant-1:user-{size - 1}"
        assert result[0]["handled_by"] == ["tenant-1:user-0", "tenant-1:user-0"]

    def test_inner_tenant_rules_and_per_user_fallback(self, mocker, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True
        tenants = {"local": ("single", "tenant-1"), "global": ("global", ""), "remote": ("single", "tenant-2")}
        mocker.patch(
            "apigateway.biz.permission.permission.get_app_tenant_info_cached", side_effect=tenants.__getitem__
        )
        query = mocker.patch(
            "apigateway.components.bkuser.query_display_names_cached",
            side_effect=lambda tenant, names: [
                {"bk_username": name, **({"display_name": f"{tenant}:{name}"} if name != "missing" else {})}
                for name in names.split(",")
                if name != "absent"
            ],
        )
        records = [
            {
                "id": 1,
                "bk_app_code": "local",
                "applied_by": "user",
                "handled_by": ["user", "absent", "missing", "user"],
                "tenant_mode": "single",
                "tenant_id": "tenant-1",
            },
            {
                "id": 2,
                "bk_app_code": "global",
                "applied_by": "user",
                "handled_by": ["user"],
                "tenant_mode": "single",
                "tenant_id": "tenant-1",
            },
            {
                "id": 3,
                "bk_app_code": "remote",
                "applied_by": "user",
                "handled_by": [],
                "tenant_mode": "global",
                "tenant_id": "",
            },
        ]
        result = ResourcePermissionHandler.build_permission_display_names(records)
        assert result == {
            1: {"applied_by": "user", "handled_by": ["tenant-1:user", "absent", "missing", "tenant-1:user"]},
            2: {"applied_by": "system:user", "handled_by": ["tenant-1:user"]},
            3: {"applied_by": "tenant-2:user", "handled_by": []},
        }
        assert {call.args[0] for call in query.call_args_list} == {"system", "tenant-1", "tenant-2"}

    def test_failures_are_reused_and_isolated_to_the_failed_batch(self, mocker, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True
        get_tenant = mocker.patch(
            "apigateway.biz.permission.permission.get_app_tenant_info_cached", side_effect=RuntimeError("unavailable")
        )
        query = mocker.patch(
            "apigateway.components.bkuser.query_display_names_cached",
            side_effect=[RuntimeError("unavailable"), [{"bk_username": "user-100", "display_name": "last user"}]],
        )
        records = [
            {
                "id": index,
                "bk_app_code": "failed-app",
                "applied_by": "app-user",
                "handled_by": [f"user-{index}"],
                "tenant_mode": "single",
                "tenant_id": "tenant-1",
            }
            for index in range(101)
        ]
        result = ResourcePermissionHandler.build_permission_display_names(records)
        get_tenant.assert_called_once_with("failed-app")
        assert query.call_count == 2
        assert result[0] == {"applied_by": "app-user", "handled_by": ["user-0"]}
        assert result[100] == {"applied_by": "app-user", "handled_by": ["last user"]}

    def test_disabled_multi_tenancy_and_empty_input_make_no_queries(self, mocker, settings):
        settings.ENABLE_MULTI_TENANT_MODE = False
        get_tenant = mocker.patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
        query = mocker.patch("apigateway.components.bkuser.query_display_names_cached")
        assert ResourcePermissionHandler.build_permission_display_names([]) == {}
        assert ResourcePermissionHandler.build_permission_display_names(
            [{"id": 1, "bk_app_code": "app", "applied_by": "user", "handled_by": ["a", "b", "a"]}]
        ) == {1: {"applied_by": "user", "handled_by": ["a", "b", "a"]}}
        settings.ENABLE_MULTI_TENANT_MODE = True
        assert ResourcePermissionHandler.build_permission_display_names(
            [
                {
                    "id": 2,
                    "bk_app_code": "app",
                    "applied_by": "",
                    "handled_by": [],
                    "tenant_mode": "global",
                    "tenant_id": "",
                }
            ]
        ) == {2: {"applied_by": "", "handled_by": []}}
        get_tenant.assert_not_called()
        query.assert_not_called()


class TestConvertAppliedByToDisplayName:
    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", False)
    def test_multi_tenant_mode_disabled(self):
        """When multi-tenant mode is disabled, should return applied_by unchanged"""
        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    def test_same_tenant_mode_and_id(self, mock_get_app_tenant_info):
        """When app and gateway have same tenant mode and id, should return applied_by unchanged"""
        mock_get_app_tenant_info.return_value = ("global", "tenant-1")

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_force_convert_same_tenant(self, mock_query_display_names, mock_get_app_tenant_info):
        """When force_convert is True, should convert display name even in same tenant"""
        mock_get_app_tenant_info.return_value = ("global", "tenant-1")
        mock_query_display_names.return_value = [{"display_name": "Admin User"}]

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="",
            gateway_tenant_id="",
            force_convert=True,
        )
        assert result == "Admin User"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with(TENANT_ID_OPERATION, "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_different_tenant_with_display_name_found(self, mock_query_display_names, mock_get_app_tenant_info):
        """When tenants are different and display name is found, should return the display name"""
        mock_get_app_tenant_info.return_value = ("private", "tenant-2")
        mock_query_display_names.return_value = [{"display_name": "Admin User"}]

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "Admin User"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with("tenant-2", "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_different_tenant_with_display_name_without_key(self, mock_query_display_names, mock_get_app_tenant_info):
        """When display name dict doesn't have display_name key, should return applied_by"""
        mock_get_app_tenant_info.return_value = ("private", "tenant-2")
        mock_query_display_names.return_value = [{"username": "admin"}]

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with("tenant-2", "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_different_tenant_with_empty_display_names(self, mock_query_display_names, mock_get_app_tenant_info):
        """When display names list is empty, should return applied_by"""
        mock_get_app_tenant_info.return_value = ("private", "tenant-2")
        mock_query_display_names.return_value = []

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with("tenant-2", "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_app_tenant_is_global(self, mock_query_display_names, mock_get_app_tenant_info):
        """When app tenant mode is GLOBAL, should use TENANT_ID_OPERATION"""
        mock_get_app_tenant_info.return_value = (TenantModeEnum.GLOBAL.value, "original-tenant-id")
        mock_query_display_names.return_value = [{"display_name": "Global Admin"}]

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="private",
            gateway_tenant_id="tenant-1",
        )
        assert result == "Global Admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with(TENANT_ID_OPERATION, "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    def test_exception_during_tenant_info_retrieval(self, mock_get_app_tenant_info):
        """When an exception occurs during tenant info retrieval, should return applied_by"""
        mock_get_app_tenant_info.side_effect = Exception("Connection error")

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_exception_during_display_name_query(self, mock_query_display_names, mock_get_app_tenant_info):
        """When an exception occurs during display name query, should return applied_by"""
        mock_get_app_tenant_info.return_value = ("private", "tenant-2")
        mock_query_display_names.side_effect = Exception("Query error")

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with("tenant-2", "admin")
