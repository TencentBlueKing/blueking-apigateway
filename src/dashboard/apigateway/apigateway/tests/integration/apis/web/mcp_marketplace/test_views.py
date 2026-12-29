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

import pytest
from ddf import G

from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.mcp_server.constants import (
    FEATURED_MCP_CATEGORY_NAME,
    OFFICIAL_MCP_CATEGORY_NAME,
    UNCATEGORIZED_MCP_CATEGORY_NAME,
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerExtendTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import (
    MCPServer,
    MCPServerAppPermissionApply,
    MCPServerCategory,
    MCPServerExtend,
)
from apigateway.common.tenant.constants import TenantModeEnum
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Gateway, Stage
from apigateway.tests.utils.testing import require_value
from apigateway.utils.time import now_datetime

pytestmark = pytest.mark.django_db


@pytest.fixture
def fake_public_mcp_server(fake_gateway, fake_stage, faker):
    """创建一个公开的 MCPServer"""
    # 确保 gateway 和 stage 是激活状态
    fake_gateway.status = GatewayStatusEnum.ACTIVE.value
    fake_gateway.save()
    fake_stage.status = StageStatusEnum.ACTIVE.value
    fake_stage.save()

    return G(
        MCPServer,
        name=faker.pystr()[:20],
        gateway=fake_gateway,
        stage=fake_stage,
        status=MCPServerStatusEnum.ACTIVE.value,
        description=faker.pystr(),
        is_public=True,
        _resource_names="resource1;resource2",
    )


@pytest.fixture
def fake_categories():
    """创建测试分类"""
    # 先清理已有的分类数据（可能由迁移文件创建）
    MCPServerCategory.objects.all().delete()

    official_category = G(
        MCPServerCategory,
        name=OFFICIAL_MCP_CATEGORY_NAME,
        display_name="官方",
        description="官方提供的 MCP Server",
        sort_order=1,
        is_active=True,
    )

    devops_category = G(
        MCPServerCategory,
        name="DevOps",
        display_name="运维工具",
        description="运维相关的工具和服务",
        sort_order=3,
        is_active=True,
    )

    inactive_category = G(
        MCPServerCategory,
        name="Inactive",
        display_name="未启用分类",
        description="未启用的分类",
        sort_order=10,
        is_active=False,
    )

    return {
        "official": official_category,
        "devops": devops_category,
        "inactive": inactive_category,
    }


class TestMCPMarketplaceServerListApi:
    def test_list(self, request_view, fake_public_mcp_server):
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert "count" in result["data"]

        # 验证返回的数据中包含 updated_time 字段
        mcp_server_data = next(
            (item for item in result["data"]["results"] if item["id"] == fake_public_mcp_server.id),
            None,
        )
        assert mcp_server_data is not None
        assert "updated_time" in mcp_server_data
        assert "created_time" in mcp_server_data
        assert "categories" in mcp_server_data
        assert "is_official" in mcp_server_data
        assert "is_featured" in mcp_server_data
        assert "oauth2_public_client_enabled" in mcp_server_data
        assert mcp_server_data["oauth2_public_client_enabled"] is False
        assert mcp_server_data["stage"] == {
            "id": fake_public_mcp_server.stage.id,
            "name": fake_public_mcp_server.stage.name,
        }
        assert "permission_auto_approve_enabled" in mcp_server_data
        assert mcp_server_data["permission_auto_approve_enabled"] is False

    def test_list_with_permission_auto_approve_enabled(self, request_view, fake_public_mcp_server):
        """测试列表接口返回 permission_auto_approve_enabled 字段"""
        fake_public_mcp_server.permission_auto_approve_enabled = True
        fake_public_mcp_server.save(update_fields=["permission_auto_approve_enabled"])

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
        )
        result = resp.json()

        assert resp.status_code == 200
        mcp_server_data = next(
            (item for item in result["data"]["results"] if item["id"] == fake_public_mcp_server.id),
            None,
        )
        assert mcp_server_data is not None
        assert mcp_server_data["permission_auto_approve_enabled"] is True

    def test_list_with_oauth2_public_client_enabled(self, request_view, fake_public_mcp_server):
        """测试列表接口返回 oauth2_public_client_enabled 字段"""
        fake_public_mcp_server.oauth2_public_client_enabled = True
        fake_public_mcp_server.oauth2_personal_client_enabled = True
        fake_public_mcp_server.save()

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
        )
        result = resp.json()

        assert resp.status_code == 200
        mcp_server_data = next(
            (item for item in result["data"]["results"] if item["id"] == fake_public_mcp_server.id),
            None,
        )
        assert mcp_server_data is not None
        assert mcp_server_data["oauth2_public_client_enabled"] is True
        assert mcp_server_data["oauth2_personal_client_enabled"] is True

    def test_list_with_categories(self, request_view, fake_public_mcp_server, fake_categories):
        """测试列表接口返回分类信息"""
        # 给 mcp_server 添加分类
        fake_public_mcp_server.categories.add(fake_categories["official"], fake_categories["devops"])

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
        )
        result = resp.json()

        assert resp.status_code == 200

        # 找到对应的数据
        mcp_server_data = next(
            (item for item in result["data"]["results"] if item["id"] == fake_public_mcp_server.id),
            None,
        )
        assert mcp_server_data is not None
        assert len(mcp_server_data["categories"]) == 2
        assert mcp_server_data["is_official"] is True
        assert mcp_server_data["is_featured"] is False

        # 验证分类信息
        category_names = [cat["name"] for cat in mcp_server_data["categories"]]
        assert OFFICIAL_MCP_CATEGORY_NAME in category_names
        assert "DevOps" in category_names

    def test_list_with_category_filter(self, request_view, fake_public_mcp_server, fake_categories):
        """测试分类筛选"""
        # 给 mcp_server 添加分类
        fake_public_mcp_server.categories.add(fake_categories["official"])

        # 创建另一个不同分类的 mcp_server
        other_server = G(
            MCPServer,
            name="other_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        other_server.categories.add(fake_categories["devops"])

        # 筛选官方分类
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"categories": OFFICIAL_MCP_CATEGORY_NAME},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["id"] == fake_public_mcp_server.id

        # 筛选运维工具分类
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"categories": "DevOps"},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["id"] == other_server.id

    def test_list_with_multiple_categories_filter(self, request_view, fake_public_mcp_server, fake_categories):
        """测试多分类筛选（逗号分隔）- 包含 Official 时使用 AND 逻辑"""
        # 给 mcp_server 同时添加 official 和 devops 分类
        fake_public_mcp_server.categories.add(fake_categories["official"])
        fake_public_mcp_server.categories.add(fake_categories["devops"])

        # 创建只有 devops 分类的 mcp_server
        devops_only_server = G(
            MCPServer,
            name="devops_only_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        devops_only_server.categories.add(fake_categories["devops"])

        # 创建只有 official 分类的 mcp_server
        official_only_server = G(
            MCPServer,
            name="official_only_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        official_only_server.categories.add(fake_categories["official"])

        # 创建无分类的 mcp_server
        no_category_server = G(
            MCPServer,
            name="no_category_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        # 筛选多个分类（官方 + 运维工具）- 使用 AND 逻辑，只返回同时属于两个分类的 server
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"categories": f"{OFFICIAL_MCP_CATEGORY_NAME},DevOps"},
        )
        result = resp.json()

        assert resp.status_code == 200
        # 只有 fake_public_mcp_server 同时属于 official 和 devops 分类
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["id"] == fake_public_mcp_server.id

    def test_list_with_multiple_categories_filter_with_spaces(
        self, request_view, fake_public_mcp_server, fake_categories
    ):
        """测试多分类筛选（带空格）- 包含 Official 时使用 AND 逻辑"""
        # 给 mcp_server 同时添加 official 和 devops 分类
        fake_public_mcp_server.categories.add(fake_categories["official"])
        fake_public_mcp_server.categories.add(fake_categories["devops"])

        # 创建只有 devops 分类的 mcp_server
        other_server = G(
            MCPServer,
            name="other_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        other_server.categories.add(fake_categories["devops"])

        # 筛选多个分类（带空格）- 使用 AND 逻辑
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"categories": f" {OFFICIAL_MCP_CATEGORY_NAME} , DevOps "},
        )
        result = resp.json()

        assert resp.status_code == 200
        # 只有 fake_public_mcp_server 同时属于 official 和 devops 分类
        assert result["data"]["count"] == 1

    def test_list_with_empty_category_filter(self, request_view, fake_public_mcp_server, fake_categories):
        """测试空分类筛选"""
        # 给 mcp_server 添加分类
        fake_public_mcp_server.categories.add(fake_categories["official"])

        # 空分类应该返回所有结果
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"categories": ""},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] >= 1

    def test_list_with_order_by(self, request_view, fake_public_mcp_server):
        """测试排序功能"""
        # 创建另一个 mcp_server
        other_server = G(
            MCPServer,
            name="other_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        # 测试按更新时间倒序（默认）
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"order_by": "-updated_time"},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]["results"]) >= 2

        # 测试按创建时间正序
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"order_by": "created_time"},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]["results"]) >= 2

    def test_list_with_order_by_name(self, request_view, fake_public_mcp_server):
        """测试按名称字母顺序排序"""
        # 创建多个 mcp_server 用于测试排序
        server_a = G(
            MCPServer,
            name="aaa_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        server_z = G(
            MCPServer,
            name="zzz_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        # 测试按名称正序排序
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"order_by": "name"},
        )
        result = resp.json()

        assert resp.status_code == 200
        results = result["data"]["results"]
        assert len(results) >= 3

        # 验证 aaa_server 在 zzz_server 之前
        names = [item["name"] for item in results]
        assert names.index("aaa_server") < names.index("zzz_server")

        # 测试按名称倒序排序
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"order_by": "-name"},
        )
        result = resp.json()

        assert resp.status_code == 200
        results = result["data"]["results"]

        # 验证 zzz_server 在 aaa_server 之前
        names = [item["name"] for item in results]
        assert names.index("zzz_server") < names.index("aaa_server")

    def test_list_with_prompts_count(self, request_view, fake_public_mcp_server):
        """测试列表接口返回 prompts_count"""
        # 给 mcp_server 添加 prompts
        G(
            MCPServerExtend,
            mcp_server=fake_public_mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps(
                [{"id": 1, "name": "prompt1"}, {"id": 2, "name": "prompt2"}, {"id": 3, "name": "prompt3"}]
            ),
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
        )
        result = resp.json()

        assert resp.status_code == 200

        # 找到对应的数据
        mcp_server_data = next(
            (item for item in result["data"]["results"] if item["id"] == fake_public_mcp_server.id),
            None,
        )
        assert mcp_server_data is not None
        assert mcp_server_data["prompts_count"] == 3

    @pytest.mark.parametrize(
        "field, keyword, matched",
        [
            ("name", "needle", True),
            ("title", "needle", True),
            ("description", "needle", True),
            ("_labels", "needle", True),
            ("name", "absent", False),
        ],
    )
    def test_list_with_keyword(self, request_view, fake_public_mcp_server, field, keyword, matched):
        value = json.dumps(["needle"]) if field == "_labels" else "needle"
        MCPServer.objects.filter(id=fake_public_mcp_server.id).update(**{field: value})
        G(
            MCPServer,
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            name="unmatched",
            title="other",
            description="other",
            _labels="[]",
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        response = request_view(method="GET", view_name="mcp_marketplace.server.list", data={"keyword": keyword})
        assert response.status_code == 200
        data = response.json()["data"]
        assert {item["id"] for item in data["results"]} == ({fake_public_mcp_server.id} if matched else set())
        assert data["count"] == int(matched)

    def test_list_with_stage_names_filter(self, request_view, fake_public_mcp_server, fake_categories, faker):
        """测试列表接口按环境名称单选/多选及组合过滤"""
        fake_public_mcp_server.stage.name = "prod"
        fake_public_mcp_server.stage.save()
        fake_public_mcp_server.title = "AIDEV prod server"
        fake_public_mcp_server.save()
        fake_public_mcp_server.categories.add(fake_categories["official"])

        stag_stage = G(
            Stage,
            gateway=fake_public_mcp_server.gateway,
            name="stag",
            status=StageStatusEnum.ACTIVE.value,
        )
        stag_server = G(
            MCPServer,
            name="stag_aidev_server",
            title="AIDEV stag server",
            gateway=fake_public_mcp_server.gateway,
            stage=stag_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        stag_server.categories.add(fake_categories["devops"])

        other_gateway = G(
            Gateway,
            name=faker.pystr()[:20],
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
        )
        other_prod_stage = G(
            Stage,
            gateway=other_gateway,
            name="prod",
            status=StageStatusEnum.ACTIVE.value,
        )
        other_prod_server = G(
            MCPServer,
            name="other_gw_prod_server",
            title="other server",
            gateway=other_gateway,
            stage=other_prod_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        dev_stage = G(
            Stage,
            gateway=other_gateway,
            name="dev",
            status=StageStatusEnum.ACTIVE.value,
        )
        dev_server = G(
            MCPServer,
            name="dev_server",
            title="dev server",
            gateway=other_gateway,
            stage=dev_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        # 单选 prod：命中不同网关下的同名 prod 环境
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"stage_names": "prod"},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["count"] == 2
        assert {item["id"] for item in data["results"]} == {fake_public_mcp_server.id, other_prod_server.id}

        # 多选（带空格）：命中 prod 和 stag，排除 dev
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"stage_names": " prod , stag "},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["count"] == 3
        assert {item["id"] for item in data["results"]} == {
            fake_public_mcp_server.id,
            stag_server.id,
            other_prod_server.id,
        }

        # 空值返回全部
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"stage_names": ""},
        )
        assert resp.status_code == 200
        assert {item["id"] for item in resp.json()["data"]["results"]} == {
            fake_public_mcp_server.id,
            stag_server.id,
            other_prod_server.id,
            dev_server.id,
        }

        # 不存在的环境返回空
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"stage_names": "nonexistent"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["count"] == 0
        assert resp.json()["data"]["results"] == []

        # 与 keyword 和 categories 组合过滤
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={
                "stage_names": "prod,stag",
                "keyword": "AIDEV",
                "categories": OFFICIAL_MCP_CATEGORY_NAME,
            },
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["count"] == 1
        assert data["results"][0]["id"] == fake_public_mcp_server.id


class TestMCPMarketplaceServerRetrieveApi:
    def test_retrieve(self, mocker, request_view, fake_public_mcp_server, fake_categories):
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline Content",
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )

        # 给 mcp_server 添加分类
        fake_public_mcp_server.categories.add(fake_categories["official"])

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.retrieve",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["id"] == fake_public_mcp_server.id
        assert result["data"]["name"] == fake_public_mcp_server.name
        assert "updated_time" in result["data"]
        assert "created_time" in result["data"]
        assert "categories" in result["data"]
        assert "is_official" in result["data"]
        assert "is_featured" in result["data"]

        # 验证分类信息
        assert len(result["data"]["categories"]) == 1
        assert result["data"]["categories"][0]["name"] == OFFICIAL_MCP_CATEGORY_NAME
        assert result["data"]["is_official"] is True
        assert result["data"]["is_featured"] is False

        # 验证 oauth2_public_client_enabled 字段
        assert "oauth2_public_client_enabled" in result["data"]
        assert result["data"]["oauth2_public_client_enabled"] is False
        assert result["data"]["stage"] == {
            "id": fake_public_mcp_server.stage.id,
            "name": fake_public_mcp_server.stage.name,
        }
        assert "permission_auto_approve_enabled" in result["data"]
        assert result["data"]["permission_auto_approve_enabled"] is False

    def test_retrieve_with_permission_auto_approve_enabled(self, mocker, request_view, fake_public_mcp_server):
        """测试详情接口返回 permission_auto_approve_enabled 字段"""
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline Content",
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )

        fake_public_mcp_server.permission_auto_approve_enabled = True
        fake_public_mcp_server.save(update_fields=["permission_auto_approve_enabled"])

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.retrieve",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["permission_auto_approve_enabled"] is True

    def test_retrieve_with_oauth2_public_client_enabled(self, mocker, request_view, fake_public_mcp_server):
        """测试详情接口返回 oauth2_public_client_enabled 字段"""
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline Content",
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )

        fake_public_mcp_server.oauth2_public_client_enabled = True
        fake_public_mcp_server.oauth2_personal_client_enabled = True
        fake_public_mcp_server.save()

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.retrieve",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["oauth2_public_client_enabled"] is True
        assert result["data"]["oauth2_personal_client_enabled"] is True

    def test_retrieve_with_prompts(self, mocker, request_view, fake_public_mcp_server):
        """测试详情接口返回 prompts 列表（私有 prompt 的 content 为空）"""
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline Content",
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )

        # 给 mcp_server 添加 prompts，与 MCPServerPromptItemSLZ 字段一致
        # 包含 1 个公开的和 1 个私有的
        prompts_data = [
            {
                "id": 1001,
                "name": "代码审查助手",
                "code": "code_review",
                "content": "帮助审查代码",
                "updated_time": "2025-12-18 10:00:00",
                "updated_by": "admin",
                "labels": ["code", "review"],
                "is_public": True,
                "space_code": "default",
                "space_name": "默认空间",
            },
            {
                "id": 1002,
                "name": "API 文档生成器",
                "code": "api_doc_gen",
                "content": "生成 API 文档",  # 私有的，content 应该返回空
                "updated_time": "2025-12-18 11:00:00",
                "updated_by": "user1",
                "labels": ["api", "doc"],
                "is_public": False,
                "space_code": "team",
                "space_name": "团队空间",
            },
        ]
        G(
            MCPServerExtend,
            mcp_server=fake_public_mcp_server,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            content=json.dumps(prompts_data),
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.retrieve",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["prompts_count"] == 2
        assert "prompts" in result["data"]
        # 返回所有 2 个 prompts
        assert len(result["data"]["prompts"]) == 2

        # 第一个是公开的，content 有值
        assert result["data"]["prompts"][0]["id"] == 1001
        assert result["data"]["prompts"][0]["name"] == "代码审查助手"
        assert result["data"]["prompts"][0]["content"] == "帮助审查代码"
        assert result["data"]["prompts"][0]["is_public"] is True

        # 第二个是私有的，content 为空
        assert result["data"]["prompts"][1]["id"] == 1002
        assert result["data"]["prompts"][1]["name"] == "API 文档生成器"
        assert result["data"]["prompts"][1]["content"] == ""  # 私有的 content 为空
        assert result["data"]["prompts"][1]["is_public"] is False
        assert result["data"]["prompts"][1]["space_name"] == "团队空间"

    def test_retrieve_not_public(self, request_view, fake_gateway, fake_stage, faker):
        """测试访问非公开的 MCPServer"""
        mcp_server = G(
            MCPServer,
            name=faker.pystr()[:20],
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=False,
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
        )

        assert resp.status_code == 404

    def test_retrieve_inactive(self, request_view, fake_gateway, fake_stage, faker):
        """测试访问未启用的 MCPServer"""
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server = G(
            MCPServer,
            name=faker.pystr()[:20],
            gateway=fake_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.INACTIVE.value,
            is_public=True,
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.retrieve",
            path_params={"mcp_server_id": mcp_server.id},
        )

        assert resp.status_code == 404

    def test_retrieve_with_user_custom_doc(self, mocker, request_view, fake_public_mcp_server):
        """测试详情接口返回用户自定义文档"""
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline Content",
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )

        # 给 mcp_server 添加用户自定义文档
        custom_doc_content = "# 用户自定义文档\n\n这是一份自定义的使用说明。"
        G(
            MCPServerExtend,
            mcp_server=fake_public_mcp_server,
            type=MCPServerExtendTypeEnum.USER_CUSTOM_DOC.value,
            content=custom_doc_content,
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.retrieve",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert "user_custom_doc" in result["data"]
        assert result["data"]["user_custom_doc"] == custom_doc_content

    def test_retrieve_without_user_custom_doc(self, mocker, request_view, fake_public_mcp_server):
        """测试详情接口在没有用户自定义文档时返回空字符串"""
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Guideline Content",
        )
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tools_resources_and_labels",
            return_value=([], {}),
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.retrieve",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert "user_custom_doc" in result["data"]
        assert result["data"]["user_custom_doc"] == ""


class TestMCPMarketplaceServerToolDocRetrieveApi:
    @pytest.mark.parametrize("selected, public, status", [(True, False, 200), (False, True, 404), (False, False, 404)])
    def test_server_selection(
        self,
        request_view,
        fake_public_mcp_server,
        fake_released_resource,
        fake_openapi_resource_schema_version,
        selected,
        public,
        status,
    ):
        resource = fake_released_resource
        resource.is_public = public
        resource.data = {**resource.data, "is_public": public}
        resource.save()
        schema = {"summary": "selected version"}
        fake_openapi_resource_schema_version.schema = [{"resource_id": resource.resource_id, "schema": schema}]
        fake_openapi_resource_schema_version.save()
        server = fake_public_mcp_server
        server.update_resource_names([resource.resource_name if selected else "other"], ["alias"])
        server.save()

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.tool_doc_retrieve",
            path_params={"mcp_server_id": server.id, "tool_name": resource.resource_name},
        )
        assert resp.status_code == status
        if status == 200:
            assert resp.json()["data"]["content"]
            assert resp.json()["data"]["schema"] == schema

    @pytest.mark.parametrize(
        "view_name",
        [
            "mcp_marketplace.server.retrieve",
            "mcp_marketplace.server.config_list",
            "mcp_marketplace.server.tool_doc_retrieve",
        ],
    )
    def test_other_tenant(self, settings, request_view, fake_admin_user, fake_public_mcp_server, view_name):
        settings.ENABLE_MULTI_TENANT_MODE = True
        fake_admin_user.is_superuser = False
        fake_admin_user.tenant_id = "other"
        params = {"mcp_server_id": fake_public_mcp_server.id}
        if view_name == "mcp_marketplace.server.tool_doc_retrieve":
            params["tool_name"] = "resource1"
        resp = request_view(method="GET", view_name=view_name, path_params=params, user=fake_admin_user)
        assert resp.status_code == 403

    def test_retrieve(self, mocker, request_view, fake_public_mcp_server):
        mocker.patch(
            "apigateway.biz.mcp_server.MCPServerHandler.get_tool_doc",
            return_value={
                "type": "markdown",
                "content": "# Tool Doc",
                "updated_time": "2025-12-18T10:00:00Z",
                "schema": {},
            },
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.tool_doc_retrieve",
            path_params={
                "mcp_server_id": fake_public_mcp_server.id,
                "tool_name": "resource1",
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert "content" in result["data"]


class TestMCPMarketplaceServerConfigListApi:
    def test_retrieve_config_list(self, mocker, request_view, fake_public_mcp_server):
        """测试获取配置列表"""
        mocker.patch(
            "apigateway.biz.mcp_server.mcp_server.render_to_string",
            return_value="# Config Content",
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.config_list",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert "configs" in result["data"]
        assert len(result["data"]["configs"]) >= 3

        # 验证配置项名称
        config_names = {config["name"]: config["display_name"] for config in result["data"]["configs"]}
        assert config_names["cursor"] == "Grok Build"
        assert config_names["codebuddy"] == "WorkBuddy Code"
        assert config_names["claude"] == "Claude"

        # 验证每个配置项都有必要的字段
        for config in result["data"]["configs"]:
            assert "name" in config
            assert "display_name" in config
            assert "content" in config
            assert "install_url" in config

        # 验证 Grok Build 有 install_url
        cursor_config = next((c for c in result["data"]["configs"] if c["name"] == "cursor"), None)
        assert cursor_config is not None
        assert cursor_config["install_url"].startswith("cursor://anysphere.cursor-deeplink/mcp/install")

    def test_retrieve_config_list_not_public(self, mocker, request_view, fake_public_mcp_server):
        """测试未公开的 MCPServer 无法访问配置列表"""
        fake_public_mcp_server.is_public = False
        fake_public_mcp_server.save()

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.config_list",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
        )

        assert resp.status_code == 404


class TestMCPMarketplaceCategoryListApi:
    def test_list_categories(self, request_view, fake_categories):
        """测试分类列表接口"""
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 2  # 只返回激活的分类

        # 验证分类按 sort_order 排序
        assert result["data"][0]["name"] == OFFICIAL_MCP_CATEGORY_NAME
        assert result["data"][0]["display_name"] == "官方"
        assert result["data"][0]["sort_order"] == 1
        assert result["data"][0]["mcp_server_count"] == 0  # 新增统计字段

        assert result["data"][1]["name"] == "DevOps"
        assert result["data"][1]["display_name"] == "运维工具"
        assert result["data"][1]["sort_order"] == 3
        assert result["data"][1]["mcp_server_count"] == 0  # 新增统计字段

    def test_list_categories_with_mcp_server_count(self, request_view, fake_categories, fake_public_mcp_server):
        """测试分类列表接口返回正确的 MCPServer 统计数据"""
        # 给 mcp_server 添加分类
        fake_public_mcp_server.categories.add(fake_categories["official"])

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
        )
        result = resp.json()

        assert resp.status_code == 200

        # 找到官方分类，验证统计数据
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        assert official_category is not None
        assert official_category["mcp_server_count"] == 1

        # 运维工具分类应该为 0
        devops_category = next(
            (cat for cat in result["data"] if cat["name"] == "DevOps"),
            None,
        )
        assert devops_category is not None
        assert devops_category["mcp_server_count"] == 0

    def test_list_categories_count_includes_global_and_user_tenant_servers(
        self, request_view, fake_categories, fake_public_mcp_server, faker
    ):
        """普通租户统计分类时，应包含全租户网关和本租户网关下的 MCPServer"""
        fake_public_mcp_server.gateway.tenant_mode = TenantModeEnum.GLOBAL.value
        fake_public_mcp_server.gateway.tenant_id = ""
        fake_public_mcp_server.gateway.save()
        fake_public_mcp_server.categories.add(fake_categories["devops"])

        same_tenant_gateway = G(
            Gateway,
            name=faker.pystr()[:20],
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
            tenant_mode=TenantModeEnum.SINGLE.value,
            tenant_id="default",
        )
        same_tenant_stage = G(
            Stage,
            gateway=same_tenant_gateway,
            status=StageStatusEnum.ACTIVE.value,
            name=faker.pystr()[:20],
        )
        same_tenant_server = G(
            MCPServer,
            name=faker.pystr()[:20],
            gateway=same_tenant_gateway,
            stage=same_tenant_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        same_tenant_server.categories.add(fake_categories["devops"])

        other_tenant_gateway = G(
            Gateway,
            name=faker.pystr()[:20],
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
            tenant_mode=TenantModeEnum.SINGLE.value,
            tenant_id="other",
        )
        other_tenant_stage = G(
            Stage,
            gateway=other_tenant_gateway,
            status=StageStatusEnum.ACTIVE.value,
            name=faker.pystr()[:20],
        )
        other_tenant_server = G(
            MCPServer,
            name=faker.pystr()[:20],
            gateway=other_tenant_gateway,
            stage=other_tenant_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        other_tenant_server.categories.add(fake_categories["devops"])

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
        )
        result = resp.json()

        assert resp.status_code == 200
        devops_category = next((cat for cat in result["data"] if cat["name"] == "DevOps"), None)
        assert devops_category is not None
        assert devops_category["mcp_server_count"] == 2

    def test_list_categories_empty(self, request_view):
        """测试没有分类时的情况"""
        # 先清理已有的分类数据（可能由迁移文件创建）
        MCPServerCategory.objects.all().delete()

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 0

    def test_list_categories_with_keyword_filter(self, request_view, fake_categories, fake_public_mcp_server):
        """测试分类列表关键字筛选 - 统计数量应根据关键字过滤"""
        # 给 mcp_server 添加分类
        fake_public_mcp_server.categories.add(fake_categories["official"])

        # 创建另一个 mcp_server，名称不同
        other_server = G(
            MCPServer,
            name="other_unique_name",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        other_server.categories.add(fake_categories["official"])

        # 不带关键字，应该统计 2 个
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
        )
        result = resp.json()
        assert resp.status_code == 200
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        assert require_value(official_category)["mcp_server_count"] == 2

        # 带关键字筛选，只匹配 other_unique_name
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"keyword": "other_unique"},
        )
        result = resp.json()
        assert resp.status_code == 200
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        assert require_value(official_category)["mcp_server_count"] == 1

        # 带不匹配的关键字，应该统计 0 个
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"keyword": "nonexistent_keyword"},
        )
        result = resp.json()
        assert resp.status_code == 200
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        assert require_value(official_category)["mcp_server_count"] == 0

    def test_list_categories_with_keyword_filter_by_title(self, request_view, fake_categories, fake_public_mcp_server):
        """测试分类列表关键字筛选 - 按 title 筛选"""
        fake_public_mcp_server.title = "特殊标题测试"
        fake_public_mcp_server.save()
        fake_public_mcp_server.categories.add(fake_categories["official"])

        # 按 title 筛选
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"keyword": "特殊标题"},
        )
        result = resp.json()
        assert resp.status_code == 200
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        assert require_value(official_category)["mcp_server_count"] == 1

    def test_list_categories_with_keyword_filter_by_description(
        self, request_view, fake_categories, fake_public_mcp_server
    ):
        """测试分类列表关键字筛选 - 按 description 筛选"""
        fake_public_mcp_server.description = "独特描述内容用于测试"
        fake_public_mcp_server.save()
        fake_public_mcp_server.categories.add(fake_categories["official"])

        # 按 description 筛选
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"keyword": "独特描述"},
        )
        result = resp.json()
        assert resp.status_code == 200
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        assert require_value(official_category)["mcp_server_count"] == 1

    def test_list_categories_with_keyword_filter_by_labels(
        self, request_view, fake_categories, fake_public_mcp_server
    ):
        """测试分类列表关键字筛选 - 按 labels 筛选"""
        fake_public_mcp_server.labels = ["unique_test_label", "other"]
        fake_public_mcp_server.save()
        fake_public_mcp_server.categories.add(fake_categories["official"])

        # 按 labels 筛选
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"keyword": "unique_test_label"},
        )
        result = resp.json()
        assert resp.status_code == 200
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        assert require_value(official_category)["mcp_server_count"] == 1

    def test_list_categories_excludes_inactive_mcp_servers(
        self, request_view, fake_categories, fake_public_mcp_server
    ):
        """测试分类列表统计不包含未启用的 MCPServer"""
        fake_public_mcp_server.categories.add(fake_categories["official"])

        # 创建一个未启用的 mcp_server
        inactive_server = G(
            MCPServer,
            name="inactive_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.INACTIVE.value,
            is_public=True,
        )
        inactive_server.categories.add(fake_categories["official"])

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
        )
        result = resp.json()
        assert resp.status_code == 200
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        # 只统计启用的
        assert require_value(official_category)["mcp_server_count"] == 1

    def test_list_categories_excludes_non_public_mcp_servers(
        self, request_view, fake_categories, fake_public_mcp_server
    ):
        """测试分类列表统计不包含非公开的 MCPServer"""
        fake_public_mcp_server.categories.add(fake_categories["official"])

        # 创建一个非公开的 mcp_server
        private_server = G(
            MCPServer,
            name="private_server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=False,
        )
        private_server.categories.add(fake_categories["official"])

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
        )
        result = resp.json()
        assert resp.status_code == 200
        official_category = next(
            (cat for cat in result["data"] if cat["name"] == OFFICIAL_MCP_CATEGORY_NAME),
            None,
        )
        # 只统计公开的
        assert require_value(official_category)["mcp_server_count"] == 1

    def test_list_categories_uncategorized_count(self, request_view, fake_categories, fake_public_mcp_server):
        """测试未分类统计没有任何启用常规分类的 MCPServer，并与按未分类筛选的列表数量一致"""
        uncategorized_category = G(
            MCPServerCategory,
            name=UNCATEGORIZED_MCP_CATEGORY_NAME,
            display_name="未分类",
            sort_order=0,
            is_active=True,
        )
        # fake_public_mcp_server 没有任何分类；其余 server 分别只有官方、只有停用分类、显式未分类、常规分类
        for categories in [
            [fake_categories["official"]],
            [fake_categories["inactive"]],
            [uncategorized_category],
            [uncategorized_category, fake_categories["devops"]],
            [fake_categories["official"], fake_categories["devops"]],
        ]:
            server = G(
                MCPServer,
                gateway=fake_public_mcp_server.gateway,
                stage=fake_public_mcp_server.stage,
                status=MCPServerStatusEnum.ACTIVE.value,
                is_public=True,
            )
            server.categories.add(*categories)

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
        )
        result = resp.json()
        assert resp.status_code == 200
        category_counts = {cat["name"]: cat["mcp_server_count"] for cat in result["data"]}
        assert category_counts[UNCATEGORIZED_MCP_CATEGORY_NAME] == 4
        assert category_counts["DevOps"] == 2
        assert category_counts[OFFICIAL_MCP_CATEGORY_NAME] == 2

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"categories": UNCATEGORIZED_MCP_CATEGORY_NAME},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["count"] == 4

        # 筛选官方时，未分类只统计官方中没有常规分类的 MCPServer
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"categories": OFFICIAL_MCP_CATEGORY_NAME},
        )
        result = resp.json()
        assert resp.status_code == 200
        category_counts = {cat["name"]: cat["mcp_server_count"] for cat in result["data"]}
        assert category_counts[UNCATEGORIZED_MCP_CATEGORY_NAME] == 1
        assert category_counts["DevOps"] == 1

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.server.list",
            data={"categories": f"{UNCATEGORIZED_MCP_CATEGORY_NAME},{OFFICIAL_MCP_CATEGORY_NAME}"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["count"] == 1

    def test_list_categories_with_multiple_special_categories(
        self, request_view, fake_categories, fake_public_mcp_server
    ):
        """测试同时筛选官方和精选时，分类统计与列表结果一致"""
        featured_category = G(MCPServerCategory, name=FEATURED_MCP_CATEGORY_NAME, sort_order=2, is_active=True)
        fake_public_mcp_server.categories.add(
            fake_categories["official"], featured_category, fake_categories["devops"]
        )

        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"categories": f"{OFFICIAL_MCP_CATEGORY_NAME},{FEATURED_MCP_CATEGORY_NAME}"},
        )
        result = resp.json()
        assert resp.status_code == 200
        devops_category = next(
            (cat for cat in result["data"] if cat["name"] == "DevOps"),
            None,
        )
        assert require_value(devops_category)["mcp_server_count"] == 1

    def test_list_categories_with_stage_names_filter(self, request_view, fake_categories, fake_public_mcp_server):
        """测试分类列表统计支持按 stage_names（单选/多选）联动过滤，含未分类统计"""
        G(
            MCPServerCategory,
            name=UNCATEGORIZED_MCP_CATEGORY_NAME,
            display_name="未分类",
            sort_order=0,
            is_active=True,
        )
        fake_public_mcp_server.stage.name = "prod"
        fake_public_mcp_server.stage.save()
        fake_public_mcp_server.categories.add(fake_categories["official"], fake_categories["devops"])

        stag_stage = G(
            Stage,
            gateway=fake_public_mcp_server.gateway,
            name="stag",
            status=StageStatusEnum.ACTIVE.value,
        )
        # stag 环境下 1 个未分类 server
        G(
            MCPServer,
            name="stag_uncategorized_server",
            gateway=fake_public_mcp_server.gateway,
            stage=stag_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        dev_stage = G(
            Stage,
            gateway=fake_public_mcp_server.gateway,
            name="dev",
            status=StageStatusEnum.ACTIVE.value,
        )
        dev_server = G(
            MCPServer,
            name="dev_devops_server",
            gateway=fake_public_mcp_server.gateway,
            stage=dev_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )
        dev_server.categories.add(fake_categories["devops"])

        # 单选 prod：仅统计 prod 下的分类
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"stage_names": "prod"},
        )
        assert resp.status_code == 200
        counts = {cat["name"]: cat["mcp_server_count"] for cat in resp.json()["data"]}
        assert counts[OFFICIAL_MCP_CATEGORY_NAME] == 1
        assert counts["DevOps"] == 1
        assert counts[UNCATEGORIZED_MCP_CATEGORY_NAME] == 0

        # 多选 prod,stag：包含 prod 的 DevOps/Official 与 stag 的未分类，排除 dev
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.category.list",
            data={"stage_names": "prod,stag"},
        )
        assert resp.status_code == 200
        counts = {cat["name"]: cat["mcp_server_count"] for cat in resp.json()["data"]}
        assert counts[OFFICIAL_MCP_CATEGORY_NAME] == 1
        assert counts["DevOps"] == 1
        assert counts[UNCATEGORIZED_MCP_CATEGORY_NAME] == 1


class TestMCPMarketplaceStageListApi:
    """测试 MCP 市场环境列表 API"""

    def test_list_stages_dedup_and_order(self, request_view, fake_public_mcp_server, faker):
        """测试跨网关同名环境合并去重，以及按数量降序、名称升序排列"""
        fake_public_mcp_server.stage.name = "prod"
        fake_public_mcp_server.stage.save()

        gateway1 = fake_public_mcp_server.gateway
        for stage_name in ["gray", "stag", "dev"]:
            stage = G(Stage, gateway=gateway1, name=stage_name, status=StageStatusEnum.ACTIVE.value)
            G(
                MCPServer,
                name=f"gw1_{stage_name}_server",
                gateway=gateway1,
                stage=stage,
                status=MCPServerStatusEnum.ACTIVE.value,
                is_public=True,
            )

        gateway2 = G(
            Gateway,
            name=faker.pystr()[:20],
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
        )
        for stage_name in ["prod", "stage", "feature-2026-canary"]:
            stage = G(Stage, gateway=gateway2, name=stage_name, status=StageStatusEnum.ACTIVE.value)
            G(
                MCPServer,
                name=f"gw2_{stage_name}_server",
                gateway=gateway2,
                stage=stage,
                status=MCPServerStatusEnum.ACTIVE.value,
                is_public=True,
            )

        resp = request_view(method="GET", view_name="mcp_marketplace.stage.list")
        assert resp.status_code == 200
        assert resp.json()["data"] == [
            {"name": "prod", "mcp_server_count": 2},
            {"name": "dev", "mcp_server_count": 1},
            {"name": "feature-2026-canary", "mcp_server_count": 1},
            {"name": "gray", "mcp_server_count": 1},
            {"name": "stag", "mcp_server_count": 1},
            {"name": "stage", "mcp_server_count": 1},
        ]

    def test_list_stages_empty(self, request_view):
        """测试无可见 MCPServer 时返回空列表"""
        MCPServer.objects.all().delete()
        resp = request_view(method="GET", view_name="mcp_marketplace.stage.list")
        assert resp.status_code == 200
        assert resp.json()["data"] == []

    def test_list_stages_excludes_invisible_servers(self, request_view, fake_public_mcp_server, faker):
        """测试排除非公开、未启用 MCPServer / Gateway / Stage 以及无 MCPServer 的环境"""
        fake_public_mcp_server.stage.name = "prod"
        fake_public_mcp_server.stage.save()

        gateway = fake_public_mcp_server.gateway
        # 无任何 MCPServer 的启用环境不应出现
        G(Stage, gateway=gateway, name="empty_stage", status=StageStatusEnum.ACTIVE.value)

        # 仅有非公开 MCPServer 的环境不应出现
        private_stage = G(Stage, gateway=gateway, name="private_stage", status=StageStatusEnum.ACTIVE.value)
        G(
            MCPServer,
            name="private_server",
            gateway=gateway,
            stage=private_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=False,
        )

        # 仅有未启用 MCPServer 的环境不应出现
        inactive_mcp_stage = G(Stage, gateway=gateway, name="inactive_mcp_stage", status=StageStatusEnum.ACTIVE.value)
        G(
            MCPServer,
            name="inactive_server",
            gateway=gateway,
            stage=inactive_mcp_stage,
            status=MCPServerStatusEnum.INACTIVE.value,
            is_public=True,
        )

        # 未启用环境不应出现
        inactive_stage = G(Stage, gateway=gateway, name="inactive_stage", status=StageStatusEnum.INACTIVE.value)
        G(
            MCPServer,
            name="inactive_stage_server",
            gateway=gateway,
            stage=inactive_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        # 未启用网关下的环境不应出现
        inactive_gateway = G(
            Gateway,
            name=faker.pystr()[:20],
            status=GatewayStatusEnum.INACTIVE.value,
            is_public=True,
        )
        inactive_gw_stage = G(
            Stage,
            gateway=inactive_gateway,
            name="inactive_gw_stage",
            status=StageStatusEnum.ACTIVE.value,
        )
        G(
            MCPServer,
            name="inactive_gw_server",
            gateway=inactive_gateway,
            stage=inactive_gw_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        resp = request_view(method="GET", view_name="mcp_marketplace.stage.list")
        assert resp.status_code == 200
        assert resp.json()["data"] == [{"name": "prod", "mcp_server_count": 1}]

    def test_list_stages_tenant_isolation(self, request_view, fake_public_mcp_server, faker):
        """普通租户统计环境时，应包含全租户网关和本租户网关，排除其他租户网关"""
        fake_public_mcp_server.gateway.tenant_mode = TenantModeEnum.GLOBAL.value
        fake_public_mcp_server.gateway.tenant_id = ""
        fake_public_mcp_server.gateway.save()
        fake_public_mcp_server.stage.name = "prod"
        fake_public_mcp_server.stage.save()

        same_tenant_gateway = G(
            Gateway,
            name=faker.pystr()[:20],
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
            tenant_mode=TenantModeEnum.SINGLE.value,
            tenant_id="default",
        )
        same_tenant_stage = G(
            Stage,
            gateway=same_tenant_gateway,
            status=StageStatusEnum.ACTIVE.value,
            name="stag",
        )
        G(
            MCPServer,
            name=faker.pystr()[:20],
            gateway=same_tenant_gateway,
            stage=same_tenant_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        other_tenant_gateway = G(
            Gateway,
            name=faker.pystr()[:20],
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
            tenant_mode=TenantModeEnum.SINGLE.value,
            tenant_id="other",
        )
        other_tenant_stage = G(
            Stage,
            gateway=other_tenant_gateway,
            status=StageStatusEnum.ACTIVE.value,
            name="other_only",
        )
        G(
            MCPServer,
            name=faker.pystr()[:20],
            gateway=other_tenant_gateway,
            stage=other_tenant_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        resp = request_view(method="GET", view_name="mcp_marketplace.stage.list")
        assert resp.status_code == 200
        assert resp.json()["data"] == [
            {"name": "prod", "mcp_server_count": 1},
            {"name": "stag", "mcp_server_count": 1},
        ]

    def test_list_stages_with_keyword_and_categories_preserves_zero_counts(
        self, request_view, fake_categories, fake_public_mcp_server
    ):
        """测试带 keyword / categories 联动统计时保留计数为 0 的环境，且多分类不会重复计数"""
        fake_public_mcp_server.stage.name = "prod"
        fake_public_mcp_server.stage.save()
        fake_public_mcp_server.title = "AIDEV prod manager"
        fake_public_mcp_server.save()
        fake_public_mcp_server.categories.add(fake_categories["official"], fake_categories["devops"])

        gateway = fake_public_mcp_server.gateway
        # prod 下另建 1 个不匹配 AIDEV 的未分类 server
        G(
            MCPServer,
            name="prod_other_server",
            title="other tool",
            gateway=gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        stag_stage = G(Stage, gateway=gateway, name="stag", status=StageStatusEnum.ACTIVE.value)
        for i in range(2):
            server = G(
                MCPServer,
                name=f"stag_aidev_{i}",
                title=f"AIDEV stag {i}",
                gateway=gateway,
                stage=stag_stage,
                status=MCPServerStatusEnum.ACTIVE.value,
                is_public=True,
            )
            server.categories.add(fake_categories["devops"])

        dev_stage = G(Stage, gateway=gateway, name="dev", status=StageStatusEnum.ACTIVE.value)
        G(
            MCPServer,
            name="dev_unrelated_server",
            title="unrelated",
            gateway=gateway,
            stage=dev_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
        )

        # 按 keyword=AIDEV 筛选：按数量降序、名称升序，dev 仍保留且计数为 0，总和 2 + 1 + 0 = 3
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.stage.list",
            data={"keyword": "AIDEV"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"] == [
            {"name": "stag", "mcp_server_count": 2},
            {"name": "prod", "mcp_server_count": 1},
            {"name": "dev", "mcp_server_count": 0},
        ]

        # 按多分类（Official + DevOps）筛选：仅 prod 的 1 个命中，不会因 M2M join 重复计数
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.stage.list",
            data={"categories": f"{OFFICIAL_MCP_CATEGORY_NAME},DevOps"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"] == [
            {"name": "prod", "mcp_server_count": 1},
            {"name": "dev", "mcp_server_count": 0},
            {"name": "stag", "mcp_server_count": 0},
        ]

        # 按未分类筛选：prod_other_server 与 dev_unrelated_server 命中，同为 1 按名称升序
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.stage.list",
            data={"categories": UNCATEGORIZED_MCP_CATEGORY_NAME},
        )
        assert resp.status_code == 200
        assert resp.json()["data"] == [
            {"name": "dev", "mcp_server_count": 1},
            {"name": "prod", "mcp_server_count": 1},
            {"name": "stag", "mcp_server_count": 0},
        ]

        # 无匹配 keyword：所有市场环境仍保留且计数均为 0，按名称升序
        resp = request_view(
            method="GET",
            view_name="mcp_marketplace.stage.list",
            data={"keyword": "no_such_mcp_server"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"] == [
            {"name": "dev", "mcp_server_count": 0},
            {"name": "prod", "mcp_server_count": 0},
            {"name": "stag", "mcp_server_count": 0},
        ]


class TestMCPServerCategoryModel:
    """测试 MCPServerCategory 模型"""

    def test_is_special_category(self, fake_categories):
        """测试特殊分类判断"""
        assert fake_categories["official"].is_special_category is True
        assert fake_categories["devops"].is_special_category is False

    def test_mcp_server_category_methods(self, fake_public_mcp_server, fake_categories):
        """测试 MCPServer 分类相关方法"""
        # 添加分类
        fake_public_mcp_server.categories.add(fake_categories["official"], fake_categories["devops"])

        # 测试是否为官方
        assert fake_public_mcp_server.is_official() is True

        # 测试是否为精选
        assert fake_public_mcp_server.is_featured() is False

        # 添加精选分类
        featured_category = G(
            MCPServerCategory,
            name=FEATURED_MCP_CATEGORY_NAME,
            display_name="精选",
            is_active=True,
        )
        fake_public_mcp_server.categories.add(featured_category)
        assert fake_public_mcp_server.is_featured() is True


class TestMCPMarketplaceBatchConfigApi:
    """测试 MCP 市场批量获取 MCPServer 配置 API"""

    def test_batch_config_success(self, request_view, fake_public_mcp_server):
        """测试批量获取配置成功"""
        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.batch_configs",
            data={
                "mcp_server_ids": [fake_public_mcp_server.id],
                "client_type": "cursor",
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["client_type"] == "cursor"
        assert result["data"]["display_name"] == "Grok Build"
        assert "config" in result["data"]
        assert "mcpServers" in result["data"]["config"]
        assert fake_public_mcp_server.name in result["data"]["config"]["mcpServers"]

    def test_batch_config_codebuddy(self, request_view, fake_public_mcp_server):
        """测试批量获取 WorkBuddy Code 配置"""
        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.batch_configs",
            data={
                "mcp_server_ids": [fake_public_mcp_server.id],
                "client_type": "codebuddy",
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["client_type"] == "codebuddy"
        assert result["data"]["display_name"] == "WorkBuddy Code"

        # WorkBuddy Code 配置应该包含 transportType
        server_config = result["data"]["config"]["mcpServers"][fake_public_mcp_server.name]
        assert "transportType" in server_config

    def test_batch_config_multiple_servers(self, request_view, fake_public_mcp_server):
        """测试批量获取多个 MCPServer 配置"""
        other_server = G(
            MCPServer,
            name="other-marketplace-server",
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            is_public=True,
            _resource_names="resource3",
        )

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.batch_configs",
            data={
                "mcp_server_ids": [fake_public_mcp_server.id, other_server.id],
                "client_type": "cursor",
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert fake_public_mcp_server.name in result["data"]["config"]["mcpServers"]
        assert other_server.name in result["data"]["config"]["mcpServers"]

    def test_batch_config_not_public(self, request_view, fake_public_mcp_server):
        """测试非公开的 MCPServer 不会被包含"""
        fake_public_mcp_server.is_public = False
        fake_public_mcp_server.save()

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.batch_configs",
            data={
                "mcp_server_ids": [fake_public_mcp_server.id],
                "client_type": "cursor",
            },
        )

        assert resp.status_code == 404

    def test_batch_config_inactive(self, request_view, fake_public_mcp_server):
        """测试未启用的 MCPServer 不会被包含"""
        fake_public_mcp_server.status = MCPServerStatusEnum.INACTIVE.value
        fake_public_mcp_server.save()

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.batch_configs",
            data={
                "mcp_server_ids": [fake_public_mcp_server.id],
                "client_type": "cursor",
            },
        )

        assert resp.status_code == 404

    def test_batch_config_invalid_input(self, request_view):
        """测试无效输入时返回 400"""
        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.batch_configs",
            data={
                "mcp_server_ids": [],
                "client_type": "cursor",
            },
        )
        assert resp.status_code == 400

    def test_batch_config_oauth2_public_client_enabled(self, request_view, fake_public_mcp_server):
        """测试 OAuth2 公开客户端模式开启时配置中不包含认证请求头"""
        fake_public_mcp_server.oauth2_public_client_enabled = True
        fake_public_mcp_server.save()

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.batch_configs",
            data={
                "mcp_server_ids": [fake_public_mcp_server.id],
                "client_type": "cursor",
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        server_config = result["data"]["config"]["mcpServers"][fake_public_mcp_server.name]
        if "headers" in server_config:
            assert "X-Bkapi-Authorization" not in server_config["headers"]


class TestMCPMarketplaceServerAppPermissionApplyCreateApi:
    def test_create(self, mocker, request_view, fake_public_mcp_server):
        mocker.patch(
            "apigateway.apis.web.mcp_marketplace.views.get_paas_apps_by_username",
            return_value=[{"code": "test-app"}],
        )
        mocker.patch(
            "apigateway.biz.mcp_server.permission.MCPServerPermissionHandler._create_itsm_tickets_for_applies"
        )

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.server.app_permission_apply.create",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
            data={
                "bk_app_code": "test-app",
                "reason": "for test",
            },
        )
        result = resp.json()

        assert resp.status_code == 201
        assert result["data"][0]["bk_app_code"] == "test-app"
        assert result["data"][0]["mcp_server_id"] == fake_public_mcp_server.id

        apply = MCPServerAppPermissionApply.objects.get(
            bk_app_code="test-app",
            mcp_server=fake_public_mcp_server,
        )
        assert apply.reason == "for test"
        assert apply.applied_by == "admin"
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.PENDING.value
        assert not AuditEventLog.objects.filter(
            op_object_type="mcp_server_permission",
            op_object=str(apply),
        ).exists()

    def test_create_rejects_app_without_user_permission(self, mocker, request_view, fake_public_mcp_server):
        mocker.patch(
            "apigateway.apis.web.mcp_marketplace.views.get_paas_apps_by_username",
            return_value=[{"code": "other-app"}],
        )

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.server.app_permission_apply.create",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
            data={
                "bk_app_code": "test-app",
                "reason": "for test",
            },
        )

        assert resp.status_code == 400
        assert not MCPServerAppPermissionApply.objects.filter(bk_app_code="test-app").exists()

    def test_create_rejects_non_public_mcp_server(self, mocker, request_view, fake_public_mcp_server):
        mocker.patch(
            "apigateway.apis.web.mcp_marketplace.views.get_paas_apps_by_username",
            return_value=[{"code": "test-app"}],
        )
        fake_public_mcp_server.is_public = False
        fake_public_mcp_server.save()

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.server.app_permission_apply.create",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
            data={
                "bk_app_code": "test-app",
                "reason": "for test",
            },
        )

        assert resp.status_code == 404
        assert not MCPServerAppPermissionApply.objects.filter(bk_app_code="test-app").exists()

    def test_create_rejects_invalid_mcp_server_id(self, mocker, request_view, fake_public_mcp_server):
        mocker.patch(
            "apigateway.apis.web.mcp_marketplace.views.get_paas_apps_by_username",
            return_value=[{"code": "test-app"}],
        )
        inactive_server = G(
            MCPServer,
            gateway=fake_public_mcp_server.gateway,
            stage=fake_public_mcp_server.stage,
            status=MCPServerStatusEnum.INACTIVE.value,
            is_public=True,
        )

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.server.app_permission_apply.create",
            path_params={"mcp_server_id": inactive_server.id},
            data={
                "bk_app_code": "test-app",
                "reason": "for test",
            },
        )

        result = resp.json()
        assert resp.status_code == 404
        assert str(inactive_server.id) in result["error"]["message"]
        assert not MCPServerAppPermissionApply.objects.filter(bk_app_code="test-app").exists()

    def test_create_rejects_existing_pending_apply(self, mocker, request_view, fake_public_mcp_server):
        mocker.patch(
            "apigateway.apis.web.mcp_marketplace.views.get_paas_apps_by_username",
            return_value=[{"code": "test-app"}],
        )
        G(
            MCPServerAppPermissionApply,
            bk_app_code="test-app",
            mcp_server=fake_public_mcp_server,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            applied_by="admin",
            applied_time=now_datetime(),
        )

        resp = request_view(
            method="POST",
            view_name="mcp_marketplace.server.app_permission_apply.create",
            path_params={"mcp_server_id": fake_public_mcp_server.id},
            data={
                "bk_app_code": "test-app",
                "reason": "for test",
            },
        )

        result = resp.json()
        assert resp.status_code == 409
        assert result["error"]["code"] == "CONFLICT"
        assert (
            MCPServerAppPermissionApply.objects.filter(
                bk_app_code="test-app",
                mcp_server=fake_public_mcp_server,
            ).count()
            == 1
        )
