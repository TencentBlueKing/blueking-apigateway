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
from django.urls import reverse

from apigateway.core.models import Backend, BackendConfig, GatewayRelatedApp, Release, ResourceVersion, Stage


@pytest.fixture
def second_stage(fake_gateway):
    return G(Stage, gateway=fake_gateway, name="staging", status=1)


@pytest.mark.acceptance("stage.same-variable-independent-values")
def test_changing_and_removing_a_variable_is_local_to_one_stage(
    gateway_admin_client, user_client, fake_gateway, fake_stage, second_stage
):
    admin = gateway_admin_client(fake_gateway)

    def url(stage):
        return reverse("stage.vars-retrieve-update", kwargs={"gateway_id": fake_gateway.id, "id": stage.id})

    def replace(stage, values):
        response = admin.put(url(stage), json={"vars": values})
        assert response.status_code == 204, response.content

    replace(fake_stage, {"region": "east"})
    replace(second_stage, {"region": "west"})
    outsider = user_client("outsider")
    rejected = outsider.put(url(second_stage), json={"vars": {}})
    assert rejected.status_code == 403, rejected.content
    assert rejected.json()["error"]["code"] == "NO_PERMISSION"
    assert admin.get(url(second_stage)).json()["data"]["vars"] == {"region": "west"}
    for values in ({"region": "central"}, {}):
        replace(fake_stage, values)
        assert admin.get(url(fake_stage)).json()["data"]["vars"] == values
        assert admin.get(url(second_stage)).json()["data"]["vars"] == {"region": "west"}


@pytest.mark.acceptance("backend.update-only-target-stage")
def test_changing_stage_backend_leaves_other_stage_unchanged(
    gateway_admin_client, user_client, fake_gateway, fake_stage, second_stage, fake_backend
):
    G(
        BackendConfig,
        gateway=fake_gateway,
        stage=second_stage,
        backend=fake_backend,
        _config={
            "type": "node",
            "timeout": 20,
            "loadbalance": "roundrobin",
            "hosts": [{"scheme": "https", "host": "stage.example.com", "weight": 100}],
        },
    )
    admin = gateway_admin_client(fake_gateway)
    url = reverse(
        "stage.backend-retrieve-update",
        kwargs={"gateway_id": fake_gateway.id, "id": fake_stage.id, "backend_id": fake_backend.id},
    )
    detail_url = reverse(
        "backend.retrieve-update-destroy", kwargs={"gateway_id": fake_gateway.id, "id": fake_backend.id}
    )

    def configs():
        response = admin.get(detail_url)
        assert response.status_code == 200, response.content
        return {c["stage"]["id"]: (c["hosts"][0]["host"], c["timeout"]) for c in response.json()["data"]["configs"]}

    assert configs() == {fake_stage.id: ("www.example.com", 30), second_stage.id: ("stage.example.com", 20)}
    payload = {
        "type": "node",
        "timeout": 40,
        "loadbalance": "roundrobin",
        "hosts": [{"scheme": "https", "host": "new.example.com", "weight": 100}],
    }
    rejected = user_client("outsider").put(url, json=payload)
    assert rejected.status_code == 403, rejected.content
    assert rejected.json()["error"]["code"] == "NO_PERMISSION"
    assert configs()[fake_stage.id] == ("www.example.com", 30)
    update = admin.put(url, json=payload)
    assert update.status_code == 204, update.content
    assert configs() == {fake_stage.id: ("new.example.com", 40), second_stage.id: ("stage.example.com", 20)}


@pytest.mark.acceptance("backend.published-reference-protects-old-backend")
@pytest.mark.parametrize("published", [True, False])
def test_rebinding_a_resource_only_frees_an_unpublished_backend(
    app_client, gateway_admin_client, fake_gateway, fake_stage, fake_default_backend, published
):
    backend = G(Backend, gateway=fake_gateway, name="previous", type="http")
    G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="deployer")
    deployer = app_client("deployer")
    admin = gateway_admin_client(fake_gateway)
    sync_url = reverse("openapi.v2.sync.gateway.resources.sync", kwargs={"gateway_name": fake_gateway.name})

    def bind(name):
        operation = {
            "operationId": "get_orders",
            "responses": {"200": {"description": "OK"}},
            "x-bk-apigateway-resource": {
                "backend": {"name": name, "type": "HTTP", "method": "get", "path": "/orders"}
            },
        }
        document = {
            "openapi": "3.0.0",
            "info": {"title": "Orders", "version": "1.0.0"},
            "paths": {"/orders": {"get": operation}},
        }
        response = deployer.post(sync_url, json={"content": json.dumps(document)})
        assert response.status_code == 200, response.content
        return response.json()["data"]

    def url(target):
        return reverse("backend.retrieve-update-destroy", kwargs={"gateway_id": fake_gateway.id, "id": target.id})

    resource_id = bind(backend.name)["added"][0]["id"]
    if published:
        # Seed the current release with the actual snapshot, without running a deployment worker.
        versions = reverse("gateway.resource_version.list_create", kwargs={"gateway_id": fake_gateway.id})
        created = admin.post(versions, json={"version": "1.0.0", "comment": "Original backend"})
        assert created.status_code == 201, created.content
        version = ResourceVersion.objects.get(gateway=fake_gateway, version="1.0.0")
        G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=version)

    rejected = admin.delete(url(backend))
    assert rejected.status_code == 400, rejected.content
    assert rejected.json()["error"]["code"] == "FAILED_PRECONDITION"
    assert admin.get(url(backend)).status_code == 200
    assert bind(fake_default_backend.name)["updated"] == [{"id": resource_id}]
    result = admin.delete(url(backend))
    assert result.status_code == (400 if published else 204), result.content
    if published:
        error = result.json()["error"]
        assert error["code"] == "FAILED_PRECONDITION"
        assert fake_stage.name in error["message"]
    assert admin.get(url(backend)).status_code == (200 if published else 404)
    assert admin.get(url(fake_default_backend)).status_code == 200
