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

import fakeredis
import pytest
from ddf import G
from django.urls import reverse
from etcd3.client import MultiEndpointEtcd3Client

from apigateway.apps.data_plane.models import DataPlane, GatewayDataPlaneBinding
from apigateway.core.models import GatewayRelatedApp


@pytest.mark.acceptance("release.selected-version-keeps-resource-snapshot")
def test_publish_uses_selected_snapshot_after_resource_edit(
    app_client, gateway_admin_client, fake_stage, fake_default_backend, mocker
):
    # Keep publish validation and release history real. Only the external Redis
    # and etcd boundaries are simulated, and queued deployment is out of scope.
    mocker.patch.dict("apigateway.utils.redis_utils.REDIS_CLIENTS", {"default": fakeredis.FakeRedis()})
    redis_lock = mocker.patch("redis_lock.Lock", autospec=True)
    redis_lock.return_value.acquire.return_value = True
    mocker.patch.object(MultiEndpointEtcd3Client, "status", autospec=True)
    gateway = fake_stage.gateway
    plane = DataPlane.objects.create(
        name="acceptance-data-plane",
        etcd_configs={"host": "etcd.example.test", "port": 2379},
        etcd_namespace_prefix="/acceptance",
    )
    G(GatewayDataPlaneBinding, gateway=gateway, data_plane=plane)
    G(GatewayRelatedApp, gateway=gateway, bk_app_code="gateway-deployer")
    deployer = app_client("gateway-deployer")
    admin = gateway_admin_client(gateway)

    gateway_id = {"gateway_id": gateway.id}
    versions_url = reverse("gateway.resource_version.list_create", kwargs=gateway_id)
    sync_url = reverse("openapi.v2.sync.gateway.resources.sync", kwargs={"gateway_name": gateway.name})

    def sync(path, *, allow_route_change=False):
        document = {
            "openapi": "3.0.0",
            "info": {"title": "Catalog API", "version": "1.0.0"},
            "paths": {path: {"get": {"operationId": "list_items", "responses": {"200": {"description": "OK"}}}}},
        }
        response = deployer.post(
            sync_url, json={"content": json.dumps(document), "allow_route_change": allow_route_change}
        )
        assert response.status_code == 200, response.content
        return response.json()["data"]

    resource_id = sync("/items")["added"][0]["id"]
    created = admin.post(versions_url, json={"version": "1.0.0", "comment": "Original catalog"})
    assert created.status_code == 201, created.content
    versions = admin.get(versions_url, params={"keyword": "1.0.0"})
    assert versions.status_code == 200, versions.content
    (version,) = versions.json()["data"]["results"]

    assert sync("/new-items", allow_route_change=True)["updated"] == [{"id": resource_id}]
    editable = admin.get(reverse("resource.list_create", kwargs=gateway_id))
    assert editable.status_code == 200, editable.content
    (resource,) = editable.json()["data"]["results"]
    assert (resource["id"], resource["path"]) == (resource_id, "/new-items")

    published = admin.post(
        reverse("gateway.release.create", kwargs=gateway_id),
        json={"stage_id": fake_stage.id, "resource_version_id": version["id"]},
    )
    assert published.status_code == 200, published.content
    release = published.json()["data"]
    assert release["resource_version_display"] == "1.0.0"
    assert release["stage"]["id"] == fake_stage.id
    assert release["status"] == "doing"

    release_resources = admin.get(
        reverse("gateway.releases.available_resources", kwargs={**gateway_id, "stage_id": fake_stage.id})
    )
    assert release_resources.status_code == 200, release_resources.content
    (released,) = release_resources.json()["data"]
    assert (released["id"], released["path"]) == (resource_id, "/items")
