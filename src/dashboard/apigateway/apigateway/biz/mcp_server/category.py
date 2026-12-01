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
from typing import List, Optional

from apigateway.apps.mcp_server.constants import OFFICIAL_MCP_CATEGORY_NAME
from apigateway.apps.mcp_server.models import MCPServer, MCPServerCategory


class MCPServerCategoryHandler:
    @staticmethod
    def refresh_official_category() -> int:
        """为官方网关下的服务补齐激活的官方分类，只补不删，返回补齐数量。"""
        official_category = MCPServerCategory.objects.filter(name=OFFICIAL_MCP_CATEGORY_NAME, is_active=True).first()
        if official_category is None:
            return 0

        missing_ids = list(
            MCPServer.objects.filter(gateway__is_official=True)
            .exclude(categories=official_category)
            .values_list("id", flat=True)
        )
        batch_size = 500
        for start in range(0, len(missing_ids), batch_size):
            official_category.mcp_servers.add(*missing_ids[start : start + batch_size])
        return len(missing_ids)

    @staticmethod
    def set_categories_by_ids(instance: MCPServer, category_ids: Optional[List[int]]) -> None:
        """Web 按激活分类 ID 设置关系；None 保留，空列表清空，接口校验由 serializer 负责。"""
        if category_ids is None:
            return
        if not category_ids:
            instance.categories.clear()
            return

        categories = MCPServerCategory.objects.filter(id__in=category_ids, is_active=True)
        instance.categories.set(categories)

    @staticmethod
    def set_categories_by_names(instance: MCPServer, category_names: Optional[List[str]]) -> None:
        """同步按名称设置关系；None 保留，空列表清空，分类有效性由同步接口校验。

        保留原同步查询范围；非官方网关忽略 Official/Featured。
        """
        if category_names is None:
            return
        if not category_names:
            instance.categories.clear()
            return

        categories = MCPServerCategory.objects.filter(name__in=category_names)
        if not instance.gateway.is_official:
            categories = [category for category in categories if not category.is_special_category]
        instance.categories.set(categories)
