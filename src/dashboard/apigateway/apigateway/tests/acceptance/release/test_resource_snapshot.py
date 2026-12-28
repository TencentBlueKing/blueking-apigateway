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
from apigateway.controller.tasks.release import release_gateway_by_registry
from apigateway.core.models import BackendConfig, GatewayRelatedApp, Stage


@pytest.fixture
def edited_catalog(app_client, gateway_admin_client, fake_stage, fake_default_backend, mocker):
    # Simulate the external Redis and etcd boundaries. The HTTP client fixture
    # captures jobs sent to the broker without running deployment workers.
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
    return admin, version["id"], resource_id, plane.id


def _deployment_jobs(broker_sends):
    return [(args, kwargs) for _, args, kwargs in broker_sends(release_gateway_by_registry.name)]


@pytest.mark.acceptance("release.selected-version-keeps-resource-snapshot")
def test_publish_uses_selected_snapshot_after_resource_edit(edited_catalog, fake_stage, broker_sends):
    admin, version_id, resource_id, plane_id = edited_catalog
    gateway_id = {"gateway_id": fake_stage.gateway_id}
    editable = admin.get(reverse("resource.list_create", kwargs=gateway_id))
    assert editable.status_code == 200, editable.content
    (resource,) = editable.json()["data"]["results"]
    assert (resource["id"], resource["path"]) == (resource_id, "/new-items")

    published = admin.post(
        reverse("gateway.release.create", kwargs=gateway_id),
        json={"stage_id": fake_stage.id, "resource_version_id": version_id},
    )
    assert published.status_code == 200, published.content
    release = published.json()["data"]
    assert release["resource_version_display"] == "1.0.0"
    assert release["stage"]["id"] == fake_stage.id
    assert release["status"] == "doing"
    assert _deployment_jobs(broker_sends) == [((), {"publish_id": release["id"], "data_plane_id": plane_id})]

    release_resources = admin.get(
        reverse("gateway.releases.available_resources", kwargs={**gateway_id, "stage_id": fake_stage.id})
    )
    assert release_resources.status_code == 200, release_resources.content
    (released,) = release_resources.json()["data"]
    assert (released["id"], released["path"]) == (resource_id, "/items")


@pytest.mark.acceptance("release.in-progress-blocks-only-its-own-stage")
def test_second_publish_is_blocked_only_on_the_busy_stage(
    edited_catalog, fake_stage, fake_default_backend, broker_sends
):
    admin, original_version, _, plane_id = edited_catalog
    gateway = fake_stage.gateway
    other = G(Stage, gateway=gateway, name="secondary", status=1)
    config = BackendConfig.objects.get(stage=fake_stage, backend=fake_default_backend)
    G(BackendConfig, gateway=gateway, stage=other, backend=fake_default_backend, _config=config.config)

    gateway_id = {"gateway_id": gateway.id}
    versions_url = reverse("gateway.resource_version.list_create", kwargs=gateway_id)
    created = admin.post(versions_url, json={"version": "2.0.0", "comment": "Revised catalog"})
    assert created.status_code == 201, created.content
    versions = admin.get(versions_url, params={"keyword": "2.0.0"})
    assert versions.status_code == 200, versions.content
    (revised,) = versions.json()["data"]["results"]

    publish = reverse("gateway.release.create", kwargs=gateway_id)
    first = admin.post(publish, json={"stage_id": fake_stage.id, "resource_version_id": original_version})
    assert first.status_code == 200, first.content
    first_release = first.json()["data"]
    assert first_release["status"] == "doing"
    first_job = ((), {"publish_id": first_release["id"], "data_plane_id": plane_id})
    assert _deployment_jobs(broker_sends) == [first_job]
    blocked = admin.post(publish, json={"stage_id": fake_stage.id, "resource_version_id": revised["id"]})
    assert blocked.status_code == 400, blocked.content
    assert blocked.json()["error"]["code"] == "FAILED_PRECONDITION"
    assert _deployment_jobs(broker_sends) == [first_job]
    accepted = admin.post(publish, json={"stage_id": other.id, "resource_version_id": revised["id"]})
    assert accepted.status_code == 200, accepted.content
    second_release = accepted.json()["data"]
    assert second_release["status"] == "doing"
    assert _deployment_jobs(broker_sends) == [
        first_job,
        ((), {"publish_id": second_release["id"], "data_plane_id": plane_id}),
    ]

    history = admin.get(reverse("gateway.release_histories.list", kwargs=gateway_id))
    assert history.status_code == 200, history.content
    events = history.json()["data"]
    assert events["count"] == 2
    assert {row["stage"]["id"]: (row["id"], row["resource_version_display"]) for row in events["results"]} == {
        fake_stage.id: (first_release["id"], "1.0.0"),
        other.id: (second_release["id"], "2.0.0"),
    }
