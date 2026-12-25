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


from apigateway.apis.web.constants import ExportTypeEnum
from apigateway.apis.web.mcp_server.serializers import (
    GatewayMCPServerAppPermissionExportInputSLZ,
    GatewayMCPServerAppPermissionListInputSLZ,
    MCPServerListInputSLZ,
)
from apigateway.apps.mcp_server.constants import (
    MCPServerAppPermissionGrantTypeEnum,
)


class TestMCPServerListInputSLZ:
    """测试 MCPServerListInputSLZ 序列化器"""

    def test_validate_categories_single(self):
        """测试单个分类"""
        data = {"categories": "official"}
        slz = MCPServerListInputSLZ(data=data)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["categories"] == ["official"]

    def test_validate_categories_multiple(self):
        """测试多个分类（逗号分隔）"""
        data = {"categories": "official,DevOps,featured"}
        slz = MCPServerListInputSLZ(data=data)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["categories"] == ["official", "DevOps", "featured"]

    def test_validate_categories_multiple_with_spaces(self):
        """测试多个分类带空格"""
        data = {"categories": " official , DevOps , featured "}
        slz = MCPServerListInputSLZ(data=data)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["categories"] == ["official", "DevOps", "featured"]

    def test_validate_categories_empty_string(self):
        """测试空字符串"""
        data = {"categories": ""}
        slz = MCPServerListInputSLZ(data=data)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["categories"] == []

    def test_validate_categories_not_provided(self):
        """测试未提供分类参数"""
        data = {}
        slz = MCPServerListInputSLZ(data=data)
        assert slz.is_valid(), slz.errors
        # 未提供时，categories 字段不在 validated_data 中或为空列表
        categories = slz.validated_data.get("categories")
        assert categories is None or categories == []

    def test_validate_categories_with_empty_segments(self):
        """测试带空段的分类（如 'official,,DevOps'）"""
        data = {"categories": "official,,DevOps,"}
        slz = MCPServerListInputSLZ(data=data)
        assert slz.is_valid(), slz.errors
        # 空段应该被过滤掉
        assert slz.validated_data["categories"] == ["official", "DevOps"]

    def test_validate_categories_only_spaces(self):
        """测试只有空格的分类"""
        data = {"categories": "   "}
        slz = MCPServerListInputSLZ(data=data)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["categories"] == []

    def test_validate_categories_with_other_params(self):
        """测试分类与其他参数一起使用"""
        data = {
            "keyword": "test",
            "categories": "official,DevOps",
            "order_by": "-updated_time",
        }
        slz = MCPServerListInputSLZ(data=data)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["keyword"] == "test"
        assert slz.validated_data["categories"] == ["official", "DevOps"]
        assert slz.validated_data["order_by"] == "-updated_time"


class TestGatewayMCPServerAppPermissionListInputSLZ:
    """测试网关级 MCPServer 应用权限列表输入序列化器"""

    def test_validate_empty(self):
        slz = GatewayMCPServerAppPermissionListInputSLZ(data={})
        assert slz.is_valid(), slz.errors

    def test_validate_with_mcp_server_id(self):
        slz = GatewayMCPServerAppPermissionListInputSLZ(data={"mcp_server_id": 1})
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["mcp_server_id"] == 1

    def test_validate_with_bk_app_code(self):
        slz = GatewayMCPServerAppPermissionListInputSLZ(data={"bk_app_code": "test-app"})
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["bk_app_code"] == "test-app"

    def test_validate_with_grant_type(self):
        slz = GatewayMCPServerAppPermissionListInputSLZ(
            data={"grant_type": MCPServerAppPermissionGrantTypeEnum.APPLY.value}
        )
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["grant_type"] == MCPServerAppPermissionGrantTypeEnum.APPLY.value

    def test_validate_with_all_params(self):
        slz = GatewayMCPServerAppPermissionListInputSLZ(
            data={
                "mcp_server_id": 1,
                "bk_app_code": "test-app",
                "grant_type": MCPServerAppPermissionGrantTypeEnum.GRANT.value,
            }
        )
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["mcp_server_id"] == 1
        assert slz.validated_data["bk_app_code"] == "test-app"
        assert slz.validated_data["grant_type"] == MCPServerAppPermissionGrantTypeEnum.GRANT.value


class TestGatewayMCPServerAppPermissionExportInputSLZ:
    """测试网关级 MCPServer 应用权限导出输入序列化器"""

    def test_validate_export_type_all(self):
        slz = GatewayMCPServerAppPermissionExportInputSLZ(data={"export_type": ExportTypeEnum.ALL.value})
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["export_type"] == ExportTypeEnum.ALL.value

    def test_validate_export_type_filtered(self):
        slz = GatewayMCPServerAppPermissionExportInputSLZ(data={"export_type": ExportTypeEnum.FILTERED.value})
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["export_type"] == ExportTypeEnum.FILTERED.value

    def test_validate_export_type_selected(self):
        slz = GatewayMCPServerAppPermissionExportInputSLZ(
            data={"export_type": ExportTypeEnum.SELECTED.value, "selected_ids": [1, 2, 3]}
        )
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["export_type"] == ExportTypeEnum.SELECTED.value
        assert slz.validated_data["selected_ids"] == [1, 2, 3]

    def test_validate_export_type_selected_without_ids(self):
        slz = GatewayMCPServerAppPermissionExportInputSLZ(data={"export_type": ExportTypeEnum.SELECTED.value})
        assert not slz.is_valid()
        assert "non_field_errors" in slz.errors

    def test_validate_export_type_selected_with_empty_ids(self):
        slz = GatewayMCPServerAppPermissionExportInputSLZ(
            data={"export_type": ExportTypeEnum.SELECTED.value, "selected_ids": []}
        )
        assert not slz.is_valid()
        assert "non_field_errors" in slz.errors

    def test_validate_export_type_missing(self):
        slz = GatewayMCPServerAppPermissionExportInputSLZ(data={})
        assert not slz.is_valid()
        assert "export_type" in slz.errors

    def test_validate_with_filter_params(self):
        slz = GatewayMCPServerAppPermissionExportInputSLZ(
            data={
                "export_type": ExportTypeEnum.FILTERED.value,
                "mcp_server_id": 1,
                "bk_app_code": "test",
                "grant_type": MCPServerAppPermissionGrantTypeEnum.GRANT.value,
            }
        )
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["mcp_server_id"] == 1
        assert slz.validated_data["bk_app_code"] == "test"
