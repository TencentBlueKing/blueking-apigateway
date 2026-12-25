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

from apigateway.core.models import GatewayRelatedApp


def sync_resource(client, url, *, method, path, **options):
    document = {
        "openapi": "3.0.0",
        "info": {"title": "Orders API", "version": "1.0.0"},
        "paths": {path: {method.lower(): {"operationId": "get_orders", "responses": {"200": {"description": "OK"}}}}},
    }
    return client.post(url, json={"content": json.dumps(document), **options})


@pytest.mark.acceptance("resource.route-change-keeps-existing-grants")
def test_route_change_requires_opt_in_and_preserves_grant(
    app_client, gateway_admin_client, fake_gateway, fake_default_backend
):
    G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="gateway-deployer")
    deployer = app_client("gateway-deployer")
    admin = gateway_admin_client(fake_gateway)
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

    def get_grant():
        response = deployer.get(
            permissions_url, params={"bk_app_code": "orders-consumer", "grant_dimension": "resource"}
        )
        assert response.status_code == 200, response.content
        (permission,) = response.json()["data"]["results"]
        return permission

    original_grant = get_grant()
    assert original_grant["resource_id"] == resource_id
    assert original_grant["resource_name"] == "get_orders"

    rejected = sync_resource(deployer, sync_url, method="POST", path="/orders/query")
    assert rejected.status_code == 400, rejected.content
    old_route = admin.get(resources_url, params={"path": "/orders", "method": "GET"})
    assert old_route.status_code == 200, old_route.content
    assert [row["id"] for row in old_route.json()["data"]["results"]] == [resource_id]

    moved = sync_resource(deployer, sync_url, method="POST", path="/orders/query", allow_route_change=True)
    assert moved.status_code == 200, moved.content
    assert moved.json()["data"]["updated"] == [{"id": resource_id}]

    listed = admin.get(resources_url)
    assert listed.status_code == 200, listed.content
    (resource,) = listed.json()["data"]["results"]
    assert (resource["id"], resource["method"], resource["path"]) == (resource_id, "POST", "/orders/query")
    assert get_grant() == original_grant
