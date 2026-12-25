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
import pytest
from ddf import G
from django.urls import reverse

from apigateway.apps.mcp_server.models import MCPServer
from apigateway.core.models import Release, Stage


@pytest.mark.acceptance("resource.delete-check-reflects-mcp-tools")
def test_delete_check_tracks_tool_aliases_after_rebinding(
    admin, user_client, fake_gateway, fake_release, fake_resource, fake_resource1, fake_resource2
):
    primary = fake_release.stage
    secondary = G(Stage, gateway=fake_gateway, name="other", status=1)
    G(Release, gateway=fake_gateway, stage=secondary, resource_version=fake_release.resource_version)
    first = G(MCPServer, gateway=fake_gateway, stage=primary, name="store-primary")
    second = G(MCPServer, gateway=fake_gateway, stage=secondary, name="store-secondary")
    gateway = {"gateway_id": fake_gateway.id}

    def bind(client, server, resource, alias):
        url = reverse("mcp_server.retrieve_update_destroy", kwargs={**gateway, "mcp_server_id": server.id})
        return client.patch(url, json={"resource_names": [resource.name], "tool_names": [alias]})

    def references():
        url = reverse("resource.delete_check", kwargs=gateway)
        response = admin.post(url, json={"ids": [fake_resource.id, fake_resource1.id, fake_resource2.id]})
        assert response.status_code == 200, response.content
        return sorted(
            (
                item["mcp_server"]["id"],
                item["stage"]["id"],
                item["resource_name"],
                item["resource_id"],
                item["tool_name"],
            )
            for item in response.json()["data"]
        )

    for server, alias in ((first, "lookup"), (second, "find")):
        bound = bind(admin, server, fake_resource, alias)
        assert bound.status_code == 204, bound.content
    untouched = (second.id, secondary.id, fake_resource.name, fake_resource.id, "find")
    original = [(first.id, primary.id, fake_resource.name, fake_resource.id, "lookup"), untouched]
    assert references() == original

    forbidden = bind(user_client("outsider"), first, fake_resource1, "list_items")
    assert forbidden.status_code == 403, forbidden.content
    assert forbidden.json()["error"]["code"] == "NO_PERMISSION"
    assert references() == original

    rebound = bind(admin, first, fake_resource1, "list_items")
    assert rebound.status_code == 204, rebound.content
    assert references() == [(first.id, primary.id, fake_resource1.name, fake_resource1.id, "list_items"), untouched]
