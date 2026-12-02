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
import pytest
from ddf import G

from apigateway.apps.mcp_server.constants import MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer, MCPServerCategory
from apigateway.biz.mcp_server import MCPServerCategoryHandler

pytestmark = pytest.mark.django_db


class TestMCPServerCategoryHandler:
    def test_set_by_ids_keeps_active_special_categories_on_non_official_gateway(self, fake_gateway, fake_stage):
        fake_gateway.is_official = False
        fake_gateway.save(update_fields=["is_official"])
        instance = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        official, _ = MCPServerCategory.objects.update_or_create(name="Official", defaults={"is_active": True})
        inactive = G(MCPServerCategory, is_active=False)
        previous = G(MCPServerCategory, is_active=True)
        instance.categories.add(previous)

        MCPServerCategoryHandler.set_categories_by_ids(instance, [official.id, inactive.id])

        assert list(instance.categories.all()) == [official]

    def test_set_by_names_preserves_sync_selection_scope(self, fake_gateway, fake_stage):
        instance = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        inactive = G(MCPServerCategory, name="Inactive", is_active=False)
        previous = G(MCPServerCategory, is_active=True)
        instance.categories.add(previous)

        MCPServerCategoryHandler.set_categories_by_names(instance, ["Inactive", "Missing"])

        assert list(instance.categories.all()) == [inactive]

    def test_official_refresh_batches_and_is_idempotent(self, fake_gateway, fake_stage):
        fake_gateway.is_official = True
        fake_gateway.save(update_fields=["is_official"])
        official, _ = MCPServerCategory.objects.update_or_create(name="Official", defaults={"is_active": True})
        instances = MCPServer.objects.bulk_create(
            [
                MCPServer(
                    name=f"batch-server-{i}",
                    gateway=fake_gateway,
                    stage=fake_stage,
                    status=MCPServerStatusEnum.ACTIVE.value,
                )
                for i in range(501)
            ]
        )

        assert MCPServerCategoryHandler.refresh_official_category() == 501
        assert set(MCPServer.objects.filter(categories=official).values_list("id", flat=True)) == {
            instance.id for instance in instances
        }
        assert MCPServerCategoryHandler.refresh_official_category() == 0
