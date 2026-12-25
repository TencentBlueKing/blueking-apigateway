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

from apigateway.apps.permission.models import AppResourcePermission
from apigateway.apps.plugin.models import PluginConfig, PluginType
from apigateway.core.models import Proxy, Resource


@pytest.fixture(params=["v1", "v2"])
def sync_resources(request, request_view, mocker, fake_gateway, fake_default_backend):
    if request.param == "v1":
        mocker.patch(
            "apigateway.apis.open.permissions.OpenAPIGatewayRelatedAppPermission.has_permission", return_value=True
        )
        view_name = "openapi.resource.sync"
    else:
        mocker.patch(
            "apigateway.apis.v2.permissions.OpenAPIV2GatewayRelatedAppPermission.has_permission", return_value=True
        )
        view_name = "openapi.v2.sync.gateway.resources.sync"

    def sync(entries, **options):
        paths = {}
        for name, method, path in entries:
            operation = {"operationId": name, "responses": {"200": {"description": "OK"}}}
            if "{id}" in path:
                operation["parameters"] = [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}
                ]
            paths.setdefault(path, {})[method.lower()] = operation
        content = {"openapi": "3.0.0", "info": {"title": "Resources", "version": "1.0.0"}, "paths": paths}
        return request_view(
            method="POST",
            view_name=view_name,
            path_params={"gateway_name": fake_gateway.name},
            gateway=fake_gateway,
            data={"content": json.dumps(content), **options},
        )

    return sync


@pytest.mark.parametrize("delete", [False, True])
@pytest.mark.parametrize("new_route", [("POST", "/old"), ("PUT", "/new"), ("POST", "/new")])
def test_sync_route_change_requires_opt_in_and_preserves_resource_id(sync_resources, fake_gateway, delete, new_route):
    name = "sync_orders"
    response = sync_resources([(name, "PUT", "/old")])
    assert response.status_code == 200, response.json()
    resource_id = response.json()["data"]["added"][0]["id"]
    perm = G(AppResourcePermission, gateway=fake_gateway, resource_id=resource_id, bk_app_code="caller")
    entries = [(name, *new_route)]

    for options in ({}, {"allow_route_change": False}):
        response = sync_resources(entries, delete=delete, **options)
        assert response.status_code == 400, response.json()
        assert Resource.objects.filter(id=resource_id, method="PUT", path="/old").exists()

    response = sync_resources(entries, delete=delete, allow_route_change=True)
    assert response.status_code == 200, response.json()
    assert response.json()["data"] == {
        "added": [],
        "updated": [{"id": resource_id}],
        "deleted": [],
        "route_changes": [
            {
                "id": resource_id,
                "name": name,
                "old_method": "PUT",
                "old_path": "/old",
                "new_method": new_route[0],
                "new_path": new_route[1],
            }
        ],
    }
    saved = Resource.objects.get(gateway=fake_gateway)
    assert (saved.id, saved.name, saved.method, saved.path) == (resource_id, name, *new_route)
    assert AppResourcePermission.objects.filter(id=perm.id, resource_id=resource_id).exists()
    proxy = Proxy.objects.get(resource=saved).config
    assert (proxy["method"], proxy["path"]) == new_route

    response = sync_resources(entries, delete=delete, allow_route_change=True)
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["route_changes"] == []
    assert response.json()["data"]["updated"] == [{"id": resource_id}]


@pytest.mark.parametrize("delete", [False, True])
@pytest.mark.parametrize("other_route", [("POST", "/new/{other_id}"), ("POST", "/new/{id}"), ("ANY", "/new/{id}")])
def test_sync_route_change_rejects_occupied_destination(sync_resources, fake_gateway, delete, other_route):
    response = sync_resources([("sync_orders", "PUT", "/old")])
    assert response.status_code == 200, response.json()
    G(Resource, gateway=fake_gateway, name="other_resource", method=other_route[0], path=other_route[1])
    before = list(Resource.objects.filter(gateway=fake_gateway).order_by("id").values())

    response = sync_resources([("sync_orders", "POST", "/new/{id}")], delete=delete, allow_route_change=True)
    assert response.status_code == 400, response.json()
    assert "sync_orders" in json.dumps(response.json())
    assert list(Resource.objects.filter(gateway=fake_gateway).order_by("id").values()) == before


@pytest.mark.parametrize("delete", [False, True])
@pytest.mark.parametrize("exact_first", [False, True])
def test_sync_route_change_rejects_two_inputs_targeting_the_same_resource(
    sync_resources, fake_gateway, delete, exact_first
):
    response = sync_resources([("sync_orders", "PUT", "/old")])
    assert response.status_code == 200, response.json()
    before = list(Resource.objects.filter(gateway=fake_gateway).values())
    entries = [("sync_orders", "POST", "/new"), ("other_orders", "PUT", "/old")]
    if exact_first:
        entries.reverse()

    response = sync_resources(entries, delete=delete, allow_route_change=True)
    assert response.status_code == 400, response.json()
    assert "other_orders" in json.dumps(response.json())
    assert list(Resource.objects.filter(gateway=fake_gateway).values()) == before


def test_sync_returns_not_found_if_authorized_gateway_no_longer_exists(sync_resources, fake_gateway):
    fake_gateway.pk = -1  # Simulate the gateway object already read by the permission check.

    response = sync_resources([("sync_orders", "POST", "/new")], allow_route_change=True)

    assert response.status_code == 404, response.json()


def test_sync_preserves_plugin_block_at_end_of_file(sync_resources, fake_gateway):
    plugin = G(PluginType, code="test-message", scope="resource", schema=None)
    content = """\
openapi: 3.0.0
info: {title: Resources, version: 1.0.0}
paths:
  /echo:
    get:
      operationId: echo
      responses:
        '200': {description: OK}
      x-bk-apigateway-resource:
        pluginConfigs:
          - type: test-message
            yaml: |
              message: |
                hello  \n"""
    response = sync_resources([], content=content)
    assert response.status_code == 200, response.json()
    assert PluginConfig.objects.get(gateway=fake_gateway, type=plugin).config["message"] == "hello  \n"


def test_sync_rejects_blank_document(sync_resources):
    response = sync_resources([], content="  \n")
    assert response.status_code == 400
