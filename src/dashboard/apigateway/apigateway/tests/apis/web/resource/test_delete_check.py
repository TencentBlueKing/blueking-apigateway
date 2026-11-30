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
from django.contrib.auth import get_user_model

from apigateway.apps.mcp_server.constants import MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer
from apigateway.core.models import Gateway, Resource, Stage


def check(request_view, gateway, data, **kwargs):
    return request_view(
        method="POST",
        view_name="resource.delete_check",
        path_params={"gateway_id": gateway.id},
        gateway=gateway,
        data=data,
        **kwargs,
    )


def create_server(stage, name, resources, tools, **kwargs):
    server = G(MCPServer, gateway=stage.gateway, stage=stage, name=name, **kwargs)
    server.update_resource_names(resources, tools)
    server.save(update_fields=["_resource_names"])
    return server


def test_delete_check_single_resource(request_view, fake_gateway, fake_stage):
    resource = G(Resource, gateway=fake_gateway, name="get_user")
    server = create_server(fake_stage, "demo-mcp", ["get_user"], ["lookup_user"], title="Demo MCP Server")

    response = check(request_view, fake_gateway, {"ids": [resource.id]})

    assert response.status_code == 200
    assert response.json()["data"] == [
        {
            "resource_id": resource.id,
            "resource_name": "get_user",
            "tool_name": "lookup_user",
            "mcp_server": {"id": server.id, "name": "demo-mcp", "title": "Demo MCP Server"},
            "stage": {"id": fake_stage.id, "name": fake_stage.name},
        }
    ]
    assert Resource.objects.filter(id=resource.id).exists()
    server.refresh_from_db()
    assert server.gen_tool_name_map() == {"get_user": "lookup_user"}


def test_delete_check_batch_returns_all_exact_references(request_view, fake_gateway, fake_stage):
    resource = G(Resource, gateway=fake_gateway, name="get_user")
    other = G(Resource, gateway=fake_gateway, name="create_order")
    unreferenced = G(Resource, gateway=fake_gateway, name="list_apps")
    first = create_server(fake_stage, "demo-mcp", ["get_user", "create_order"], ["get_user", "create_order"])
    another_stage = G(Stage, gateway=fake_gateway)
    second = create_server(
        another_stage, "search-mcp", ["get_user"], ["lookup_user"], status=MCPServerStatusEnum.INACTIVE.value, title=""
    )
    create_server(fake_stage, "unrelated-mcp", ["list_apps_extra", "search"], ["list_apps_extra", "list_apps"])
    foreign_stage = G(Stage, gateway=G(Gateway))
    create_server(foreign_stage, "foreign-mcp", ["get_user"], ["get_user"])

    response = check(request_view, fake_gateway, {"ids": [resource.id, other.id, unreferenced.id, resource.id]})

    assert response.status_code == 200
    references = response.json()["data"]
    assert [
        (row["resource_id"], row["mcp_server"]["id"], row["stage"]["id"], row["tool_name"]) for row in references
    ] == [
        (resource.id, first.id, fake_stage.id, "get_user"),
        (other.id, first.id, fake_stage.id, "create_order"),
        (resource.id, second.id, another_stage.id, "lookup_user"),
    ]
    assert references[-1]["mcp_server"]["title"] == "search-mcp"


def test_delete_check_returns_empty_list_without_references(request_view, fake_gateway, fake_stage):
    resource = G(Resource, gateway=fake_gateway, name="get_user")
    create_server(fake_stage, "demo-mcp", ["list_apps"], ["list_apps"])
    response = check(request_view, fake_gateway, {"ids": [resource.id]})
    assert response.status_code == 200
    assert response.json()["data"] == []


@pytest.mark.parametrize("data", [{}, {"ids": [0]}, {"ids": "1"}])
def test_delete_check_rejects_invalid_input(request_view, fake_gateway, data):
    assert check(request_view, fake_gateway, data).status_code == 400


@pytest.mark.parametrize("foreign", [False, True])
def test_delete_check_rejects_ids_outside_gateway(request_view, fake_gateway, foreign):
    resource = G(Resource, gateway=fake_gateway)
    other = G(Resource, gateway=G(Gateway))
    invalid_id = other.id if foreign else other.id + 1
    response = check(request_view, fake_gateway, {"ids": [resource.id, invalid_id]})
    assert response.status_code == 400


def test_delete_check_requires_gateway_management_permission(request_view, fake_gateway):
    user = G(get_user_model())
    response = check(request_view, fake_gateway, {"ids": []}, user=user)
    assert response.status_code == 403
