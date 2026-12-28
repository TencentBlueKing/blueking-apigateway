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
from django.urls import reverse

from apigateway.tests.acceptance.helpers import openapi, read


def grants(deployer, permissions_url):
    return read(deployer, permissions_url, bk_app_code="orders-consumer", grant_dimension="resource")["results"]


def sync_resource(client, url, *, method, path, **options):
    paths = {path: {method.lower(): {"operationId": "get_orders", "responses": {"200": {"description": "OK"}}}}}
    return client.post(url, json={"content": openapi(paths), **options})


@pytest.mark.acceptance("resource.route-change-keeps-existing-grants")
def test_route_change_requires_opt_in_and_preserves_grant(deployer, admin, fake_gateway, fake_default_backend):
    gateway = {"gateway_name": fake_gateway.name}
    sync_url = reverse("openapi.v2.sync.gateway.resources.sync", kwargs=gateway)
    grant_url = reverse("openapi.v2.sync.gateway.permissions.grant", kwargs=gateway)
    permissions_url = reverse("openapi.v2.sync.gateway.permissions.list", kwargs=gateway)
    resources_url = reverse("resource.list_create", kwargs={"gateway_id": fake_gateway.id})

    initial = sync_resource(deployer, sync_url, method="GET", path="/orders")
    assert initial.status_code == 200, initial.content
    resource_id = initial.json()["data"]["added"][0]["id"]
    granted = deployer.post(
        grant_url,
        json={"target_app_code": "orders-consumer", "grant_dimension": "resource", "resource_names": ["get_orders"]},
    )
    assert granted.status_code == 201, granted.content

    (original_grant,) = grants(deployer, permissions_url)
    assert original_grant["resource_id"] == resource_id
    assert original_grant["resource_name"] == "get_orders"

    rejected = sync_resource(deployer, sync_url, method="POST", path="/orders/query")
    assert rejected.status_code == 400, rejected.content
    assert rejected.json()["error"]["code"] == "INVALID_ARGUMENT"
    (unchanged,) = read(admin, resources_url)["results"]
    assert (unchanged["id"], unchanged["method"], unchanged["path"]) == (resource_id, "GET", "/orders")
    assert grants(deployer, permissions_url) == [original_grant]

    moved = sync_resource(deployer, sync_url, method="POST", path="/orders/query", allow_route_change=True)
    assert moved.status_code == 200, moved.content
    assert moved.json()["data"]["updated"] == [{"id": resource_id}]

    (resource,) = read(admin, resources_url)["results"]
    assert (resource["id"], resource["method"], resource["path"]) == (resource_id, "POST", "/orders/query")
    assert grants(deployer, permissions_url) == [original_grant]


@pytest.mark.acceptance("resource.sync-conflict-prevents-deletion")
def test_rename_conflict_does_not_delete_unmentioned_resources_or_grants(
    deployer, admin, fake_gateway, fake_default_backend
):
    gateway = {"gateway_name": fake_gateway.name}
    sync_url = reverse("openapi.v2.sync.gateway.resources.sync", kwargs=gateway)
    grant_url = reverse("openapi.v2.sync.gateway.permissions.grant", kwargs=gateway)
    permissions_url = reverse("openapi.v2.sync.gateway.permissions.list", kwargs=gateway)
    resources_url = reverse("resource.list_create", kwargs={"gateway_id": fake_gateway.id})

    def orders(parameter, name):
        return {
            f"/orders/{{{parameter}}}/": {
                "get": {
                    "operationId": name,
                    "parameters": [{"name": parameter, "in": "path", "required": True, "schema": {"type": "string"}}],
                    "responses": {"200": {"description": "OK"}},
                }
            }
        }

    def resources():
        return {r["name"]: r for r in read(admin, resources_url)["results"]}

    control = {"/catalog": {"get": {"operationId": "catalog", "responses": {"200": {"description": "OK"}}}}}
    original = orders("old_id", "get_order")
    renamed = orders("new_id", "get_order")
    created = deployer.post(sync_url, json={"content": openapi(original | control)})
    assert created.status_code == 200, created.content
    before = resources()
    assert set(before) == {"get_order", "catalog"}
    granted = deployer.post(
        grant_url,
        json={"target_app_code": "orders-consumer", "grant_dimension": "resource", "resource_names": ["get_order"]},
    )
    assert granted.status_code == 201, granted.content
    (grant,) = grants(deployer, permissions_url)
    resource_id = before["get_order"]["id"]
    assert grant["resource_id"] == resource_id

    conflict = renamed | orders("old_id", "another_order")
    rejected = deployer.post(sync_url, json={"content": openapi(conflict), "delete": True})
    assert rejected.status_code == 400, rejected.content
    assert "another_order" in rejected.json()["error"]["message"]
    assert resources() == before
    assert grants(deployer, permissions_url) == [grant]

    for _ in range(2):
        valid = deployer.post(sync_url, json={"content": openapi(renamed), "delete": False})
        assert valid.status_code == 200, valid.content
        result = valid.json()["data"]
        assert result["added"] == result["deleted"] == []
        assert result["updated"] == [{"id": resource_id}]
        saved = resources()
        assert set(saved) == set(before)
        assert saved["get_order"]["id"] == resource_id
        assert saved["catalog"] == before["catalog"]
        assert saved["get_order"]["path"] == "/orders/{new_id}/"
        assert grants(deployer, permissions_url) == [grant]
