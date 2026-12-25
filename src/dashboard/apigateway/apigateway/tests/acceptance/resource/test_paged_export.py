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

from apigateway.core.models import Gateway, Resource
from apigateway.tests.acceptance.helpers import read


@pytest.fixture
def catalog(make_resource, fake_gateway):
    # Seed a tie across the page boundary before the first HTTP request.
    for index in range(4):
        make_resource(f"item_{index}")
    Resource.objects.filter(gateway=fake_gateway).update(updated_time=fake_gateway.updated_time)
    return G(Resource, gateway=G(Gateway), name="foreign", method="GET", path="/foreign")


@pytest.mark.acceptance("resource.cross-page-selection-exports-selected-routes")
def test_export_includes_selected_routes_from_each_page(admin, user_client, fake_gateway, catalog):
    gateway = {"gateway_id": fake_gateway.id}
    list_url = reverse("resource.list_create", kwargs=gateway)
    export_url = reverse("resource.export", kwargs=gateway)

    def page(offset):
        data = read(admin, list_url, limit=2, offset=offset)
        assert data["count"] == 4
        return data["results"]

    first, second = page(0), page(2)
    assert len(first) == len(second) == 2
    ids = [item["id"] for item in first + second]
    assert ids == sorted(set(ids), reverse=True)
    selected = first[0], second[-1]

    payload = {
        "export_type": "selected",
        "file_type": "json",
        "resource_ids": [item["id"] for item in selected] + [catalog.id],
    }
    forbidden = user_client("outsider").post(export_url, json=payload)
    assert forbidden.status_code == 403, forbidden.content
    assert forbidden.json()["error"]["code"] == "NO_PERMISSION"

    invalid = admin.post(export_url, json={**payload, "file_type": "unsupported"})
    assert invalid.status_code == 400, invalid.content
    assert invalid.json()["error"]["code"] == "INVALID_ARGUMENT"

    exported = admin.post(export_url, json=payload)
    assert exported.status_code == 200, exported.content
    assert "attachment" in exported.headers["Content-Disposition"]
    paths = exported.json()["paths"]
    assert {path: operation["get"]["operationId"] for path, operation in paths.items()} == {
        item["path"]: item["name"] for item in selected
    }
