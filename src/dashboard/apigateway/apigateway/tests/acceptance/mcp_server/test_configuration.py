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

from apigateway.apps.label.models import APILabel, ResourceLabel
from apigateway.apps.mcp_server.constants import MCPServerProtocolTypeEnum, MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.core.constants import ResourceVersionSchemaEnum
from apigateway.core.models import GatewayRelatedApp, Release, ResourceVersion
from apigateway.tests.acceptance.helpers import data


@pytest.mark.acceptance("mcp-server.edits-preserve-tool-and-installation")
def test_description_edit_preserves_published_tool_and_installation_options(
    fake_gateway, fake_stage, fake_resource, gateway_admin_client, app_client
):
    label = G(APILabel, gateway=fake_gateway, name="orders")
    fake_resource.name = "find_order"
    fake_resource.is_public = True
    fake_resource.save(update_fields=["name", "is_public"])
    G(ResourceLabel, resource=fake_resource, api_label=label)
    version = G(ResourceVersion, gateway=fake_gateway, schema_version=ResourceVersionSchemaEnum.V2.value)
    version.data = ResourceVersionHandler.make_version(fake_gateway)
    version.save()
    G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=version)
    server = G(
        MCPServer,
        gateway=fake_gateway,
        stage=fake_stage,
        name="orders-service",
        title="Orders",
        description="Original",
        _labels="Sales;Support",
        _resource_names="find_order",
        is_public=True,
        status=MCPServerStatusEnum.ACTIVE.value,
        protocol_type=MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value,
        oauth2_public_client_enabled=False,
        oauth2_personal_client_enabled=False,
    )
    admin = gateway_admin_client(fake_gateway)
    app = app_client()
    user = app_client(username="reader")
    args = {"mcp_server_id": server.id}
    url = reverse("mcp_server.retrieve_update_destroy", kwargs={"gateway_id": fake_gateway.id, **args})
    open_url = reverse("openapi.v2.open.mcp_server.retrieve", kwargs=args)
    configured = admin.patch(
        url,
        json={
            "resource_names": ["find_order"],
            "tool_names": ["find_by_id"],
            "oauth2_public_client_enabled": True,
            "oauth2_personal_client_enabled": True,
        },
    )
    assert configured.status_code == 204, configured.content
    initial = app.get(open_url)
    assert initial.status_code == 200, initial.content
    installation = initial.json()["data"]["install"]
    assert initial.json()["data"]["description"] == "Original"

    updated = admin.patch(url, json={"description": "Updated"})
    assert updated.status_code == 204, updated.content
    assert admin.get(url).json()["data"]["description"] == "Updated"
    for client, prefix in ((app, "openapi.v2.open.mcp_server"), (user, "openapi.v2.open.user.mcp_server")):
        listed = client.get(reverse(f"{prefix}.list"), params={"keyword": server.name})
        assert listed.status_code == 200, listed.content
        (entry,) = listed.json()["data"]["results"]
        assert (entry["id"], entry["description"]) == (server.id, "Updated")
        response = client.get(reverse(f"{prefix}.retrieve", kwargs=args))
        assert response.status_code == 200, response.content
        detail = response.json()["data"]
        assert detail["id"] == entry["id"]
        assert detail["description"] == "Updated"
        assert detail["labels"] == ["Sales", "Support"]
        assert detail["oauth2_public_client_enabled"] and detail["oauth2_personal_client_enabled"]
        assert entry["install"] == detail["install"] == installation
        assert detail["url"] and detail["url"] in installation["prompt"]
        if client is user:
            assert detail["guideline"]
        else:
            assert "guideline" not in detail
        (published,) = detail["tools"]
        assert (published["name"], published["tool_name"]) == ("find_order", "find_by_id")
        assert published["labels"] == [{"id": label.id, "name": "orders"}]

    batch = app.post(
        reverse("openapi.v2.open.mcp_server.batch_query"),
        json={"names": [server.name], "fields": "id,name,description"},
    )
    assert batch.status_code == 200, batch.content
    assert batch.json()["data"] == [{"id": server.id, "name": server.name, "description": "Updated"}]


@pytest.mark.acceptance("mcp-server.sync-requires-related-app-for-saved-configuration")
def test_related_app_can_read_stopped_private_server_configuration(fake_gateway, fake_stage, app_client):
    G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="orders-deployer")
    server = G(
        MCPServer,
        gateway=fake_gateway,
        stage=fake_stage,
        name="orders-private",
        is_public=False,
        status=MCPServerStatusEnum.INACTIVE.value,
        _resource_names="find_order@find_by_id",
    )
    G(MCPServer, gateway=fake_gateway, stage=fake_stage, name="orders-public", status=MCPServerStatusEnum.ACTIVE.value)
    G(MCPServerAppPermission, mcp_server=server, bk_app_code="orders-reader", grant_type="apply")
    deployer = app_client("orders-deployer")
    other = app_client("orders-reader")
    gateway = {"gateway_name": fake_gateway.name}
    listing = reverse("openapi.v2.sync.gateway.mcp_servers.list", kwargs=gateway)
    page = data(deployer.get(listing, params={"stage_name": fake_stage.name, "status": 0}))
    assert page["count"] == 1
    (item,) = page["results"]
    assert (item["id"], item["name"], item["status"]) == (server.id, server.name, 0)
    detail = reverse("openapi.v2.sync.gateway.mcp_servers.retrieve", kwargs={**gateway, "mcp_server_id": item["id"]})
    saved = data(deployer.get(detail))
    assert saved["id"] == server.id
    assert saved["stage"] == item["stage"] == {"id": fake_stage.id, "name": fake_stage.name}
    assert saved["is_public"] is False
    assert saved["resource_names"] == ["find_order"]
    assert saved["tool_names"] == ["find_by_id"]
    assert "target_app_codes" not in saved
    for url in (listing, detail):
        denied = other.get(url)
        assert denied.status_code == 403, denied.content
        assert denied.json()["error"]["code"] == "NO_PERMISSION"
