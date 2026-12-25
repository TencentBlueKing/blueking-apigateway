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

from apigateway.apps.plugin.models import PluginType
from apigateway.tests.acceptance.helpers import openapi, read


@pytest.mark.acceptance("resource.plugin-binding-scope-isolation")
def test_sync_and_web_updates_preserve_other_plugin_bindings(admin, deployer, fake_gateway, fake_default_backend):
    redirect = G(PluginType, code="redirect", name="Redirect", scope="resource", is_public=True)
    legacy = G(PluginType, code="bk-legacy-invalid-params", name="Legacy", scope="stage", is_public=False)
    stage_plugin = {"type": legacy.code, "yaml": "{}"}
    resource_plugin = {"type": redirect.code, "yaml": "uri: /orders/new"}
    gateway = {"gateway_id": fake_gateway.id}
    sync = {"gateway_name": fake_gateway.name}

    def sync_stage(plugin):
        return deployer.post(
            reverse("openapi.v2.sync.gateway.stages.sync", kwargs=sync),
            json={
                "name": "test",
                "description": "Sandbox",
                "plugin_configs": [plugin],
                "backends": [
                    {
                        "name": "default",
                        "config": {
                            "timeout": 30,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://backend.example.com"}],
                        },
                    }
                ],
            },
        )

    def sync_resources(plugin):
        paths = {
            f"/{name}": {
                "get": {
                    "operationId": name,
                    "responses": {"200": {"description": "OK"}},
                    "x-bk-apigateway-resource": {"pluginConfigs": [plugin]},
                }
            }
            for name in ("orders", "catalog")
        }
        return deployer.post(
            reverse("openapi.v2.sync.gateway.resources.sync", kwargs=sync), json={"content": openapi(paths)}
        )

    def binding(scope_type, scope_id):
        url = reverse("plugins.config.scope", kwargs={**gateway, "scope_type": scope_type, "scope_id": scope_id})
        (item,) = read(admin, url)
        return item

    created = sync_stage(stage_plugin)
    assert created.status_code == 200, created.content
    stage_id = created.json()["data"]["id"]
    resources = sync_resources(resource_plugin)
    assert resources.status_code == 200, resources.content
    ids = {r["name"]: r["id"] for r in read(admin, reverse("resource.list_create", kwargs=gateway))["results"]}
    stage_binding = binding("stage", stage_id)
    order_binding = binding("resource", ids["orders"])
    other_binding = binding("resource", ids["catalog"])
    assert stage_binding["code"] == legacy.code
    assert order_binding["code"] == other_binding["code"] == redirect.code
    assert order_binding["config_id"] != other_binding["config_id"]
    assert order_binding["config"] == other_binding["config"] == {"uri": "/orders/new"}

    bad_stage = sync_stage(resource_plugin)
    assert bad_stage.status_code == 400, bad_stage.content
    assert redirect.code in bad_stage.json()["error"]["message"]
    bad_resource = sync_resources(stage_plugin)
    assert bad_resource.status_code == 400, bad_resource.content
    assert legacy.code in bad_resource.json()["error"]["message"]

    def update(resource_id):
        url = reverse(
            "plugins.config.details",
            kwargs={
                **gateway,
                "scope_type": "resource",
                "scope_id": resource_id,
                "code": redirect.code,
                "id": order_binding["config_id"],
            },
        )
        return admin.put(url, json={"type_id": redirect.id, "name": "redirect-orders", "yaml": "uri: /orders/latest"})

    rejected = update(ids["catalog"])
    assert rejected.status_code == 404, rejected.content
    assert binding("stage", stage_id) == stage_binding
    assert binding("resource", ids["orders"]) == order_binding
    assert binding("resource", ids["catalog"]) == other_binding

    updated = update(ids["orders"])
    assert updated.status_code == 200, updated.content
    assert binding("resource", ids["orders"])["config"] == {"uri": "/orders/latest"}
    assert binding("resource", ids["catalog"]) == other_binding
