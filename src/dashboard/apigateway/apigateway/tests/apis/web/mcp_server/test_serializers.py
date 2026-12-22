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
import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from ddf import G

from apigateway.apis.web.constants import ExportTypeEnum
from apigateway.apis.web.mcp_server.serializers import (
    GatewayMCPServerAppPermissionExportInputSLZ,
    GatewayMCPServerAppPermissionListInputSLZ,
    GatewayMCPServerAppPermissionListOutputSLZ,
    MCPServerCategoryOutputSLZ,
    MCPServerCreateInputSLZ,
    MCPServerListInputSLZ,
    MCPServerUpdateInputSLZ,
)
from apigateway.apps.mcp_server.constants import (
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import (
    MCPServer,
    MCPServerAppPermission,
    MCPServerAppPermissionApply,
    MCPServerCategory,
)
from apigateway.common.constants import CallSourceTypeEnum, LanguageCodeEnum
from apigateway.core.constants import ResourceKindEnum
from apigateway.core.models import Release, ResourceVersion

pytestmark = pytest.mark.django_db


class TestMCPServerCategoryWrites:
    @pytest.mark.parametrize("category_input", ["omitted", "empty", "selected"])
    def test_create_categories(self, fake_gateway, fake_stage, category_input):
        category = G(MCPServerCategory, is_active=True)
        data = {
            "name": "category-create",
            "description": "Category write test",
            "stage_id": fake_stage.id,
            "resource_names": ["resource1"],
            "tool_names": ["resource1"],
        }
        if category_input != "omitted":
            data["category_ids"] = [category.id] if category_input == "selected" else []
        slz = MCPServerCreateInputSLZ(
            data=data,
            context={
                "gateway": fake_gateway,
                "source": CallSourceTypeEnum.Web,
                "valid_resource_names": {"resource1"},
                "resource_name_to_schema": {"resource1": {}},
                "created_by": "admin",
                "status": MCPServerStatusEnum.ACTIVE.value,
            },
        )
        assert slz.is_valid(), slz.errors

        instance = slz.save()

        expected = {category.id} if category_input == "selected" else set()
        assert set(instance.categories.values_list("id", flat=True)) == expected

    @pytest.mark.parametrize("category_input", ["omitted", "empty", "selected"])
    def test_update_categories(self, fake_gateway, fake_stage, category_input):
        instance = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        previous = G(MCPServerCategory, is_active=False)
        selected = G(MCPServerCategory, is_active=True)
        instance.categories.add(previous)
        data = {"description": "Updated description"}
        if category_input != "omitted":
            data["category_ids"] = [selected.id] if category_input == "selected" else []
        slz = MCPServerUpdateInputSLZ(instance=instance, data=data, partial=True)
        assert slz.is_valid(), slz.errors

        slz.save()

        expected = {
            "omitted": {previous.id},
            "empty": set(),
            "selected": {selected.id},
        }[category_input]
        assert set(instance.categories.values_list("id", flat=True)) == expected

    @pytest.mark.parametrize("slz_class", [MCPServerCreateInputSLZ, MCPServerUpdateInputSLZ])
    @pytest.mark.parametrize("invalid_category", ["inactive", "missing"])
    def test_rejects_invalid_category_ids(self, fake_gateway, fake_stage, slz_class, invalid_category):
        category = G(MCPServerCategory, is_active=False)
        category_id = category.id
        if invalid_category == "missing":
            category.delete()
        instance = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        slz = slz_class(instance=instance, data={"category_ids": [category_id]}, partial=True)

        assert not slz.is_valid()
        assert "category_ids" in slz.errors
        assert not instance.categories.exists()


class TestMCPServerCategoryOutputSLZ:
    """测试 MCPServerCategoryOutputSLZ 序列化器的国际化功能"""

    @patch("apigateway.apis.web.mcp_server.serializers.get_current_language_code")
    def test_display_name_returns_name_for_english(self, mock_get_language):
        """测试英文环境返回 name"""
        mock_get_language.return_value = LanguageCodeEnum.EN.value
        category = G(MCPServerCategory, name=f"DevOps-{uuid4().hex[:8]}", display_name="开发运维")

        slz = MCPServerCategoryOutputSLZ(category)
        assert slz.data["display_name"] == category.name
        assert slz.data["name"] == category.name

    @patch("apigateway.apis.web.mcp_server.serializers.get_current_language_code")
    def test_display_name_returns_display_name_for_chinese(self, mock_get_language):
        """测试中文环境返回 display_name"""
        mock_get_language.return_value = LanguageCodeEnum.ZH_HANS.value
        category = G(MCPServerCategory, name=f"DevOps-{uuid4().hex[:8]}", display_name="开发运维")

        slz = MCPServerCategoryOutputSLZ(category)
        assert slz.data["display_name"] == "开发运维"
        assert slz.data["name"] == category.name

    @patch("apigateway.apis.web.mcp_server.serializers.get_current_language_code")
    def test_display_name_returns_display_name_for_other_languages(self, mock_get_language):
        """测试其他语言环境返回 display_name"""
        mock_get_language.return_value = "zh-hant"  # 繁体中文
        category = G(MCPServerCategory, name=f"DevOps-{uuid4().hex[:8]}", display_name="开发运维")

        slz = MCPServerCategoryOutputSLZ(category)
        assert slz.data["display_name"] == "开发运维"


class TestMCPServerCreateInputSLZ:
    """测试 MCPServerCreateInputSLZ 序列化器"""

    def test_validate_resource_names_empty(self, fake_gateway, fake_stage):
        """测试空资源名称列表"""
        data = {
            "name": "test-mcp-server",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": [],
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2"},
        }

        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert not slz.is_valid()
        assert "resource_names" in slz.errors

    def test_validate_resource_names_rejects_ai_resource(self, fake_gateway, fake_stage, fake_resource_version):
        fake_resource_version.data = [{"name": "ai-resource", "kind": ResourceKindEnum.AI.value}]
        fake_resource_version.save()
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=fake_resource_version)
        data = {
            "name": "test-mcp-server",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["ai-resource"],
            "tool_names": ["ai-resource"],
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"ai-resource"},
        }

        slz = MCPServerCreateInputSLZ(data=data, context=context)

        assert not slz.is_valid()
        assert "模型代理 API 不能作为 MCP Tool" in str(slz.errors["resource_names"])

    @patch("apigateway.apis.validators.MCPServerHandler.get_valid_resource_names")
    def test_validate_resource_names_with_tool_name(self, mock_get_valid, fake_gateway, fake_stage):
        """测试带 tool_name 的资源名称列表"""
        mock_get_valid.return_value = {"resource1", "resource2"}

        data = {
            "name": "test-mcp-server",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["custom_tool", "resource2"],
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2"},
        }
        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["resource_names"] == ["resource1", "resource2"]
        assert slz.validated_data["tool_names"] == ["custom_tool", "resource2"]

    def test_validate_resource_names_duplicate_resource_name(self, fake_gateway, fake_stage):
        """测试重复的 resource_name"""
        data = {
            "name": "test-mcp-server",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["resource1", "resource1"],
            "tool_names": ["tool1", "tool2"],
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2"},
        }
        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert not slz.is_valid()
        assert "resource_names" in slz.errors
        error_msg = str(slz.errors["resource_names"])
        assert "重复" in error_msg

    def test_validate_tool_names_duplicate_tool_name(self, fake_gateway, fake_stage):
        """测试重复的 tool_name"""
        data = {
            "name": "test-mcp-server",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["same_tool", "same_tool"],
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2"},
        }
        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert not slz.is_valid()
        assert "tool_names" in slz.errors
        # 验证错误信息包含重复提示
        error_msg = str(slz.errors["tool_names"])
        assert "重复" in error_msg

    @patch("apigateway.apis.validators.MCPServerHandler.get_valid_resource_names")
    def test_validate_resource_names_empty_tool_names_not_duplicate(self, mock_get_valid, fake_gateway, fake_stage):
        """测试多个空 tool_name 不算重复"""
        mock_get_valid.return_value = {"resource1", "resource2", "resource3"}

        data = {
            "name": "test-mcp-server",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["resource1", "resource2", "resource3"],
            "tool_names": ["resource1", "resource2", "resource3"],
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2", "resource3"},
        }
        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["resource_names"] == ["resource1", "resource2", "resource3"]
        assert slz.validated_data["tool_names"] == ["resource1", "resource2", "resource3"]


class TestMCPServerUpdateInputSLZ:
    """测试 MCPServerUpdateInputSLZ 序列化器"""

    def test_validate_resource_names_empty(self, fake_gateway, fake_stage):
        """测试空资源名称列表"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "resource_names": [],
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert not slz.is_valid()
        assert "resource_names" in slz.errors

    def test_validate_resource_names_invalid_resource(self, fake_gateway, fake_stage):
        """测试无效的资源名称"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "resource_names": ["invalid_resource"],
            "tool_names": ["invalid_resource"],
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert not slz.is_valid()
        assert "resource_names" in slz.errors

    def test_validate_resource_names_rejects_ai_resource(self, fake_gateway, fake_stage, fake_resource_version):
        fake_resource_version.data = [{"name": "ai-resource", "kind": ResourceKindEnum.AI.value}]
        fake_resource_version.save()
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=fake_resource_version)
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "resource_names": ["ai-resource"],
            "tool_names": ["ai-resource"],
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            context={"valid_resource_names": {"ai-resource"}},
        )

        assert not slz.is_valid()
        assert "模型代理 API 不能作为 MCP Tool" in str(slz.errors["resource_names"])

    def test_validate_resource_names_with_tool_name(self, fake_gateway, fake_stage):
        """测试带 tool_name 的资源名称列表"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["custom_tool", "resource2"],
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert slz.is_valid(), slz.errors
        # 验证返回原始格式（由 model 层处理转换）
        assert slz.validated_data["resource_names"] == ["resource1", "resource2"]
        assert slz.validated_data["tool_names"] == ["custom_tool", "resource2"]

    def test_validate_tool_names_duplicate_tool_name(self, fake_gateway, fake_stage):
        """测试重复的 tool_name"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["same_tool", "same_tool"],
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert not slz.is_valid()
        assert "tool_names" in slz.errors
        error_msg = str(slz.errors["tool_names"])
        assert "重复" in error_msg

    def test_validate_resource_names_duplicate_resource_name(self, fake_gateway, fake_stage):
        """测试重复的 resource_name"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "resource_names": ["resource1", "resource1"],
            "tool_names": ["tool1", "tool2"],
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert not slz.is_valid()
        assert "resource_names" in slz.errors
        error_msg = str(slz.errors["resource_names"])
        assert "重复" in error_msg

    def test_validate_resource_names_empty_tool_names_not_duplicate(self, fake_gateway, fake_stage):
        """测试多个空 tool_name 不算重复"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["resource1", "resource2"],
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert slz.is_valid(), slz.errors
        # 验证返回原始格式（由 model 层处理转换）
        assert slz.validated_data["resource_names"] == ["resource1", "resource2"]
        assert slz.validated_data["tool_names"] == ["resource1", "resource2"]

    def test_validate_resource_names_none(self, fake_gateway, fake_stage):
        """测试 resource_names 为 None（不更新）"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert slz.is_valid(), slz.errors
        assert "resource_names" not in slz.validated_data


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


class TestMCPServerCreateInputSLZOAuth2:
    """测试 MCPServerCreateInputSLZ 序列化器的 OAuth2 相关功能"""

    @patch("apigateway.apis.validators.MCPServerHandler.get_valid_resource_names")
    def test_create_with_oauth2_personal_client_enabled(self, mock_get_valid, fake_gateway, fake_stage):
        mock_get_valid.return_value = {"resource1", "resource2"}

        data = {
            "name": "test-mcp-personal-oauth2",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["resource1", "resource2"],
            "oauth2_personal_client_enabled": True,
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2"},
        }

        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["oauth2_personal_client_enabled"] is True

    @patch("apigateway.apis.validators.MCPServerHandler.get_valid_resource_names")
    def test_create_with_oauth2_public_client_enabled(self, mock_get_valid, fake_gateway, fake_stage):
        """测试创建时 oauth2_public_client_enabled=True"""
        mock_get_valid.return_value = {"resource1", "resource2"}

        data = {
            "name": "test-mcp-oauth2",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["resource1", "resource2"],
            "oauth2_public_client_enabled": True,
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2"},
        }

        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["oauth2_public_client_enabled"] is True

    @patch("apigateway.apis.validators.MCPServerHandler.get_valid_resource_names")
    def test_create_with_oauth2_disabled(self, mock_get_valid, fake_gateway, fake_stage):
        """测试创建时 oauth2_public_client_enabled=False"""
        mock_get_valid.return_value = {"resource1", "resource2"}

        data = {
            "name": "test-mcp-no-oauth2",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["resource1", "resource2"],
            "oauth2_public_client_enabled": False,
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2"},
        }

        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["oauth2_public_client_enabled"] is False

    @patch("apigateway.apis.validators.MCPServerHandler.get_valid_resource_names")
    def test_create_default_oauth2_disabled(self, mock_get_valid, fake_gateway, fake_stage):
        """测试创建时不传 oauth2_public_client_enabled，默认为 False"""
        mock_get_valid.return_value = {"resource1", "resource2"}

        data = {
            "name": "test-mcp-default",
            "description": "Test description",
            "stage_id": fake_stage.id,
            "is_public": True,
            "resource_names": ["resource1", "resource2"],
            "tool_names": ["resource1", "resource2"],
        }
        context = {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": {"resource1", "resource2"},
        }

        slz = MCPServerCreateInputSLZ(data=data, context=context)
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["oauth2_public_client_enabled"] is False


class TestMCPServerUpdateInputSLZOAuth2:
    """测试 MCPServerUpdateInputSLZ 序列化器的 OAuth2 相关功能"""

    def test_update_with_oauth2_personal_client_enabled(self, fake_gateway, fake_stage):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "oauth2_personal_client_enabled": True,
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            partial=True,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["oauth2_personal_client_enabled"] is True

    def test_update_with_oauth2_public_client_enabled(self, fake_gateway, fake_stage):
        """测试更新时设置 oauth2_public_client_enabled=True"""
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)
        data = {
            "description": "Updated description",
            "oauth2_public_client_enabled": True,
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            partial=True,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["oauth2_public_client_enabled"] is True

    def test_update_with_oauth2_disabled(self, fake_gateway, fake_stage):
        """测试更新时设置 oauth2_public_client_enabled=False"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            oauth2_public_client_enabled=True,
        )
        data = {
            "description": "Updated description",
            "oauth2_public_client_enabled": False,
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            partial=True,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["oauth2_public_client_enabled"] is False

    def test_partial_update_without_oauth2(self, fake_gateway, fake_stage):
        """测试部分更新时不传 oauth2_public_client_enabled，不影响已有值"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            oauth2_public_client_enabled=True,
        )
        data = {
            "description": "Updated description",
        }
        slz = MCPServerUpdateInputSLZ(
            instance=mcp_server,
            data=data,
            partial=True,
            context={"valid_resource_names": {"resource1", "resource2"}},
        )
        assert slz.is_valid(), slz.errors
        assert "oauth2_public_client_enabled" not in slz.validated_data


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


class TestGatewayMCPServerAppPermissionListOutputSLZ:
    """测试网关级 MCPServer 应用权限列表输出序列化器"""

    def test_output_grant_type(self, fake_gateway, fake_stage):
        """测试主动授权类型的序列化输出"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp",
            title="测试MCP",
        )
        permission = G(
            MCPServerAppPermission,
            mcp_server=mcp_server,
            bk_app_code="test-app",
            grant_type=MCPServerAppPermissionGrantTypeEnum.GRANT.value,
        )
        slz = GatewayMCPServerAppPermissionListOutputSLZ(permission, context={})
        data = slz.data
        assert data["bk_app_code"] == "test-app"
        assert data["grant_type"] == MCPServerAppPermissionGrantTypeEnum.GRANT.value
        assert data["mcp_server"]["name"] == "test-mcp"
        assert data["mcp_server"]["id"] == mcp_server.id

    def test_output_apply_type_with_record(self, fake_gateway, fake_stage):
        """测试申请授权类型（有关联审批记录）的序列化输出"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp",
        )
        permission = G(
            MCPServerAppPermission,
            mcp_server=mcp_server,
            bk_app_code="test-app",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
        )
        apply_record = G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="test-app",
            applied_by="test_user",
            handled_by="admin",
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )
        slz = GatewayMCPServerAppPermissionListOutputSLZ(
            permission,
            context={"apply_record_map": {(mcp_server.id, "test-app"): apply_record}},
        )
        data = slz.data
        assert data["bk_app_code"] == "test-app"
        assert data["grant_type"] == MCPServerAppPermissionGrantTypeEnum.APPLY.value
        # APPLY 类型应该通过审批单获取 handled_by
        assert data["handled_by"] == "admin"

    def test_output_apply_type_without_record(self, fake_gateway, fake_stage):
        """测试申请授权类型（无关联审批记录）的序列化输出，应回退到 permission 字段"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp",
        )
        permission = G(
            MCPServerAppPermission,
            mcp_server=mcp_server,
            bk_app_code="test-app",
            grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
            created_by="creator_user",
            updated_by="updater_user",
        )
        slz = GatewayMCPServerAppPermissionListOutputSLZ(permission, context={})
        data = slz.data
        assert data["bk_app_code"] == "test-app"
        assert data["grant_type"] == MCPServerAppPermissionGrantTypeEnum.APPLY.value
        # 无审批记录时，applied_by 回退到 updated_by
        assert data["applied_by"] == "updater_user"

    def test_output_grant_type_with_operator(self, fake_gateway, fake_stage):
        """测试主动授权类型时，handled_by 返回操作人"""
        mcp_server = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            name="test-mcp",
        )
        permission = G(
            MCPServerAppPermission,
            mcp_server=mcp_server,
            bk_app_code="test-app",
            grant_type=MCPServerAppPermissionGrantTypeEnum.GRANT.value,
            created_by="grant_user",
        )
        slz = GatewayMCPServerAppPermissionListOutputSLZ(permission, context={})
        data = slz.data
        assert data["handled_by"] == "grant_user"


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


class TestMCPServerAutoApproveSLZ:
    @staticmethod
    def _create_release(gateway, stage, resources):
        data = [
            {
                "id": idx + 1,
                "name": res["name"],
                "kind": ResourceKindEnum.STANDARD.value,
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

    def _create_context(self, fake_gateway, valid_resource_names):
        return {
            "gateway": fake_gateway,
            "source": CallSourceTypeEnum.Web,
            "valid_resource_names": set(valid_resource_names),
            "created_by": "admin",
            "status": MCPServerStatusEnum.ACTIVE.value,
        }

    def test_create_defaults_auto_approve_disabled(self, fake_gateway, fake_stage):
        self._create_release(fake_gateway, fake_stage, [{"name": "res1", "app_verified_required": True}])
        slz = MCPServerCreateInputSLZ(
            data={
                "name": "auto-approve-default",
                "description": "default test",
                "stage_id": fake_stage.id,
                "resource_names": ["res1"],
                "tool_names": ["res1"],
            },
            context=self._create_context(fake_gateway, ["res1"]),
        )
        assert slz.is_valid(), slz.errors
        instance = slz.save()
        assert instance.permission_auto_approve_enabled is False

    def test_create_allows_auto_approve_for_public_non_app_verified_tools(self, fake_gateway, fake_stage):
        self._create_release(fake_gateway, fake_stage, [{"name": "res_user", "app_verified_required": False}])
        slz = MCPServerCreateInputSLZ(
            data={
                "name": "auto-approve-valid",
                "description": "valid test",
                "stage_id": fake_stage.id,
                "is_public": True,
                "permission_auto_approve_enabled": True,
                "resource_names": ["res_user"],
                "tool_names": ["res_user"],
            },
            context=self._create_context(fake_gateway, ["res_user"]),
        )
        assert slz.is_valid(), slz.errors
        instance = slz.save()
        assert instance.permission_auto_approve_enabled is True

    def test_create_rejects_auto_approve_when_private(self, fake_gateway, fake_stage):
        self._create_release(fake_gateway, fake_stage, [{"name": "res_user", "app_verified_required": False}])
        slz = MCPServerCreateInputSLZ(
            data={
                "name": "auto-approve-private",
                "description": "private test",
                "stage_id": fake_stage.id,
                "is_public": False,
                "permission_auto_approve_enabled": True,
                "resource_names": ["res_user"],
                "tool_names": ["res_user"],
            },
            context=self._create_context(fake_gateway, ["res_user"]),
        )
        assert not slz.is_valid()
        assert "permission_auto_approve_enabled" in slz.errors

    def test_create_rejects_auto_approve_with_app_verified_tool(self, fake_gateway, fake_stage):
        self._create_release(
            fake_gateway,
            fake_stage,
            [
                {"name": "res_user", "app_verified_required": False},
                {"name": "res_app", "app_verified_required": True},
            ],
        )
        slz = MCPServerCreateInputSLZ(
            data={
                "name": "auto-approve-app-tool",
                "description": "app tool test",
                "stage_id": fake_stage.id,
                "is_public": True,
                "permission_auto_approve_enabled": True,
                "resource_names": ["res_user", "res_app"],
                "tool_names": ["alias_user", "alias_app"],
            },
            context=self._create_context(fake_gateway, ["res_user", "res_app"]),
        )
        assert not slz.is_valid()
        assert "permission_auto_approve_enabled" in slz.errors
        assert "alias_app" in str(slz.errors["permission_auto_approve_enabled"])

    def test_update_rejects_auto_approve_when_stage_not_released(self, fake_gateway, fake_stage):
        instance = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=False,
            _resource_names="res_user",
        )
        slz = MCPServerUpdateInputSLZ(
            instance=instance,
            data={"permission_auto_approve_enabled": True},
            partial=True,
            context={"valid_resource_names": {"res_user"}},
        )
        assert not slz.is_valid()
        assert "permission_auto_approve_enabled" in slz.errors

    def test_update_rejects_making_private_while_permission_auto_approve_enabled(self, fake_gateway, fake_stage):
        self._create_release(fake_gateway, fake_stage, [{"name": "res_user", "app_verified_required": False}])
        instance = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            _resource_names="res_user",
        )
        slz = MCPServerUpdateInputSLZ(
            instance=instance,
            data={"is_public": False},
            partial=True,
            context={"valid_resource_names": {"res_user"}},
        )
        assert not slz.is_valid()
        assert "permission_auto_approve_enabled" in slz.errors

    def test_update_allows_making_private_when_disabling_auto_approve(self, fake_gateway, fake_stage):
        self._create_release(fake_gateway, fake_stage, [{"name": "res_user", "app_verified_required": False}])
        instance = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            _resource_names="res_user",
        )
        slz = MCPServerUpdateInputSLZ(
            instance=instance,
            data={"is_public": False, "permission_auto_approve_enabled": False},
            partial=True,
            context={"valid_resource_names": {"res_user"}},
        )
        assert slz.is_valid(), slz.errors
        slz.save()
        instance.refresh_from_db()
        assert instance.is_public is False
        assert instance.permission_auto_approve_enabled is False

    def test_update_rejects_adding_app_verified_tool_while_permission_auto_approve_enabled(
        self, fake_gateway, fake_stage
    ):
        self._create_release(
            fake_gateway,
            fake_stage,
            [
                {"name": "res_user", "app_verified_required": False},
                {"name": "res_app", "app_verified_required": True},
            ],
        )
        instance = G(
            MCPServer,
            gateway=fake_gateway,
            stage=fake_stage,
            is_public=True,
            permission_auto_approve_enabled=True,
            _resource_names="res_user",
        )
        slz = MCPServerUpdateInputSLZ(
            instance=instance,
            data={"resource_names": ["res_user", "res_app"], "tool_names": ["res_user", "res_app"]},
            partial=True,
            context={"valid_resource_names": {"res_user", "res_app"}},
        )
        assert not slz.is_valid()
        assert "permission_auto_approve_enabled" in slz.errors
