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

from apigateway.core.models import GatewayRelatedApp, Resource


@pytest.mark.acceptance("resource.cross-page-selection-exports-selected-routes")
def test_export_includes_selected_routes_from_each_page(
    app_client, gateway_admin_client, fake_gateway, fake_default_backend
):
    G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="gateway-deployer")
    deployer = app_client("gateway-deployer")
    admin = gateway_admin_client(fake_gateway)
    sync_url = reverse("openapi.v2.sync.gateway.resources.sync", kwargs={"gateway_name": fake_gateway.name})
    gateway = {"gateway_id": fake_gateway.id}
    list_url = reverse("resource.list_create", kwargs=gateway)
    export_url = reverse("resource.export", kwargs=gateway)

    document = {
        "openapi": "3.0.0",
        "info": {"title": "Cross-page selection", "version": "1.0.0"},
        "paths": {
            f"/items/{i}": {"get": {"operationId": f"get_item_{i}", "responses": {"200": {"description": "OK"}}}}
            for i in range(4)
        },
    }
    created = deployer.post(sync_url, json={"content": json.dumps(document)})
    assert created.status_code == 200, created.content
    assert len(created.json()["data"]["added"]) == 4
    # Make the page boundary independent of timestamp precision in the test database.
    Resource.objects.filter(gateway=fake_gateway).update(updated_time=fake_gateway.updated_time)

    def page(offset):
        response = admin.get(list_url, params={"limit": 2, "offset": offset})
        assert response.status_code == 200, response.content
        data = response.json()["data"]
        assert data["count"] == 4
        return data["results"]

    first, second = page(0), page(2)
    assert len(first) == len(second) == 2
    assert {item["id"] for item in first}.isdisjoint(item["id"] for item in second)
    selected = first[0], second[-1]

    exported = admin.post(
        export_url,
        json={"export_type": "selected", "file_type": "json", "resource_ids": [item["id"] for item in selected]},
    )
    assert exported.status_code == 200, exported
    assert "attachment" in exported.headers["Content-Disposition"]
    paths = exported.json()["paths"]
    assert {path: operation["get"]["operationId"] for path, operation in paths.items()} == {
        item["path"]: item["name"] for item in selected
    }
