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

from apigateway.service.gateway_jwt import GatewayJWTHandler
from apigateway.tests.acceptance.helpers import read


@pytest.mark.acceptance("resource.response-only-schema-and-deprecation-snapshots")
def test_versions_keep_response_schema_and_deprecation_when_draft_changes(
    admin, user_client, fake_gateway, fake_backend
):
    GatewayJWTHandler.create_jwt(fake_gateway)
    gateway = {"gateway_id": fake_gateway.id}
    gateway_url = reverse("gateways.retrieve_update_destroy", kwargs=gateway)
    url = reverse("resource.list_create", kwargs=gateway)
    payload = {
        "name": "orders",
        "description": "Orders",
        "method": "GET",
        "path": "/orders/",
        "match_subpath": False,
        "enable_websocket": False,
        "is_public": True,
        "label_ids": [],
        "backend": {"id": fake_backend.id, "config": {"method": "GET", "path": "/orders/", "timeout": 30}},
        "auth_config": {
            "auth_verified_required": False,
            "app_verified_required": True,
            "resource_perm_required": True,
        },
    }
    original = {"responses": {"200": {"description": "OK"}}}
    updated = {"responses": {"204": {"description": "No Content"}}}
    created = admin.post(url, json={**payload, "openapi_schema": original})
    assert created.status_code == 201, created.content
    (resource,) = read(admin, url)["results"]
    detail_url = reverse("resource.retrieve_update_destroy", kwargs={**gateway, "id": resource["id"]})
    deprecation_url = reverse("resource.deprecation.update", kwargs={**gateway, "resource_id": resource["id"]})
    versions = reverse("gateway.resource_version.list_create", kwargs=gateway)

    def snapshot(label):
        result = admin.post(versions, json={"version": label, "comment": "Orders"})
        assert result.status_code == 201, result.content
        (version,) = read(admin, versions, keyword=label)["results"]
        return reverse("gateway.resource_version.retrieve_destroy", kwargs={**gateway, "id": version["id"]})

    marked = admin.patch(deprecation_url, json={"is_deprecated": True, "deprecated_note": "Use v2"})
    assert marked.status_code == 204, marked.content
    assert read(admin, gateway_url)["is_deprecated"] is False
    gateway_marked = admin.patch(gateway_url, json={"is_deprecated": True, "deprecated_note": "Gateway sunset"})
    assert gateway_marked.status_code == 204, gateway_marked.content
    first = snapshot("1.0.0")

    edit = {**payload, "openapi_schema": updated}
    forbidden = user_client("outsider").put(detail_url, json=edit)
    assert forbidden.status_code == 403, forbidden.content
    assert forbidden.json()["error"]["code"] == "NO_PERMISSION"
    assert read(admin, detail_url)["schema"] == original

    changed = admin.put(detail_url, json=edit)
    assert changed.status_code == 204, changed.content
    assert read(admin, detail_url)["is_deprecated"] is True
    cleared = admin.patch(deprecation_url, json={"is_deprecated": False})
    assert cleared.status_code == 204, cleared.content
    draft = read(admin, detail_url)
    assert draft["schema"] == updated
    assert draft["deprecated_note"] == ""
    assert read(admin, gateway_url)["deprecated_note"] == "Gateway sunset"
    second = snapshot("2.0.0")

    with_parameters = {**updated, "parameters": [{"name": "q", "in": "query", "schema": {"type": "string"}}]}
    configured = admin.put(detail_url, json={**payload, "openapi_schema": with_parameters})
    assert configured.status_code == 204, configured.content
    third = snapshot("3.0.0")

    for version, schema, deprecated, note in [
        (first, original, True, "Use v2"),
        (second, updated, False, ""),
        (third, with_parameters, False, ""),
    ]:
        (item,) = read(admin, version)["resources"]
        assert item["id"] == resource["id"]
        assert item["openapi_schema"] == schema
        # A response definition alone does not qualify a resource for MCP request schema use.
        assert item["has_openapi_schema"] is (version == third)
        assert item["is_deprecated"] is deprecated
        assert item["deprecated_note"] == note
