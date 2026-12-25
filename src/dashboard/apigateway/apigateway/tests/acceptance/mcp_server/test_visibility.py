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
from datetime import timedelta

import pytest
from ddf import G
from django.urls import reverse
from django.utils import timezone

from apigateway.apps.mcp_server.constants import MCPServerProtocolTypeEnum, MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember


@pytest.fixture
def public_server(fake_stage):
    return G(
        MCPServer,
        name="acceptance-public",
        gateway=fake_stage.gateway,
        stage=fake_stage,
        is_public=True,
        status=MCPServerStatusEnum.ACTIVE.value,
        protocol_type=MCPServerProtocolTypeEnum.SSE.value,
    )


@pytest.mark.acceptance("mcp-server.detail-respects-caller-visibility")
def test_private_mcp_server_detail_requires_user_entrypoint_and_gateway_admin(
    anonymous_client, app_client, public_server
):
    gateway = public_server.gateway
    username = "mcp-maintainer"
    G(
        GatewayMember,
        gateway=gateway,
        username=username,
        role=GatewayRoleEnum.ADMINISTRATOR.value,
        expires=timezone.now() + timedelta(days=30),
    )
    G(
        GatewayMember,
        gateway=gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
        expires=timezone.now() + timedelta(days=30),
    )
    private_server = G(
        MCPServer,
        name="acceptance-private",
        gateway=gateway,
        stage=public_server.stage,
        is_public=False,
        status=MCPServerStatusEnum.ACTIVE.value,
        protocol_type=MCPServerProtocolTypeEnum.SSE.value,
    )
    public_url = reverse("openapi.v2.open.mcp_server.retrieve", kwargs={"mcp_server_id": public_server.id})
    app_url = reverse("openapi.v2.open.mcp_server.retrieve", kwargs={"mcp_server_id": private_server.id})
    user_url = reverse("openapi.v2.open.user.mcp_server.retrieve", kwargs={"mcp_server_id": private_server.id})

    application = app_client()
    admin = app_client(username=username)
    other_user = app_client(username="other-user")

    anonymous = anonymous_client.get(public_url)
    assert anonymous.status_code == 401, anonymous.content

    visible = application.get(public_url)
    assert visible.status_code == 200, visible.content
    assert visible.json()["data"]["id"] == public_server.id

    app_list = application.get(reverse("openapi.v2.open.mcp_server.list"), params={"keyword": private_server.name})
    assert app_list.status_code == 200, app_list.content
    assert app_list.json()["data"]["results"] == []
    for client in (application, admin):
        response = client.get(app_url)
        assert response.status_code == 404, response.content
    for client in (application, other_user, app_client(username="operator")):
        response = client.get(user_url)
        assert response.status_code == 404, response.content

    accessible = admin.get(user_url)
    assert accessible.status_code == 200, accessible.content
    detail = accessible.json()["data"]
    assert detail["id"] == private_server.id
    assert detail["is_public"] is False
    assert detail["guideline"]


@pytest.mark.acceptance("mcp-server.detail-respects-tenant-scope")
def test_public_mcp_server_is_visible_only_to_its_tenant(app_client, public_server, settings):
    settings.ENABLE_MULTI_TENANT_MODE = True
    url = reverse("openapi.v2.open.mcp_server.retrieve", kwargs={"mcp_server_id": public_server.id})

    same_tenant = app_client(tenant_id=public_server.gateway.tenant_id)
    other_tenant = app_client(tenant_id="another-tenant")
    allowed = same_tenant.get(url)
    assert allowed.status_code == 200, allowed.content
    assert allowed.json()["data"]["id"] == public_server.id

    outside = other_tenant.get(url)
    assert outside.status_code == 404, outside.content

    for client, expected in ((same_tenant, [public_server.id]), (other_tenant, [])):
        listed = client.get(reverse("openapi.v2.open.mcp_server.list"), params={"keyword": public_server.name})
        assert listed.status_code == 200, listed.content
        assert [item["id"] for item in listed.json()["data"]["results"]] == expected
        batch = client.post(reverse("openapi.v2.open.mcp_server.batch_query"), json={"names": [public_server.name]})
        assert batch.status_code == 200, batch.content
        assert [item["id"] for item in batch.json()["data"]] == expected

    missing = app_client().get(url)
    assert missing.status_code == 400, missing.content
