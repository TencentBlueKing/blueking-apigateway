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

from apigateway.apps.mcp_server.constants import MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer
from apigateway.apps.support.models import ReleasedResourceDoc
from apigateway.biz.gateway.gateway import GatewayHandler
from apigateway.core.models import GatewayRelatedApp, Release, ReleasedResource, ResourceVersion, Stage
from apigateway.tests.acceptance.helpers import data as _data
from apigateway.tests.acceptance.helpers import openapi


def _operation(name, version, *, public=True, user_required=True, personal=False):
    return {
        "get": {
            "operationId": name,
            "description": f"{name} {version}",
            "responses": {"200": {"description": "OK"}},
            "x-bk-apigateway-resource": {
                "isPublic": public,
                "descriptionEn": f"{name} {version}",
                "authConfig": {
                    "appVerifiedRequired": True,
                    "userVerifiedRequired": user_required,
                    "oauth2PersonalClientEnabled": personal,
                },
            },
        }
    }


def _sync(client, gateway, paths):
    url = reverse("openapi.v2.sync.gateway.resources.sync", kwargs={"gateway_name": gateway.name})
    return _data(client.post(url, json={"content": openapi(paths, title="Catalog"), "delete": True}))


@pytest.fixture
def deployer(app_client, fake_gateway):
    fake_gateway.name = "catalog-gateway"
    GatewayHandler.save_auth_config(fake_gateway.id, user_auth_type="default")
    fake_gateway.save(update_fields=["name"])
    G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="catalog-deployer")
    return app_client("catalog-deployer")


@pytest.fixture
def staged_catalog(fake_gateway, fake_default_backend, fake_stage, deployer, gateway_admin_client):
    """Seed two current releases from real snapshots. No publish completion is simulated during the test."""
    gateway = fake_gateway
    fake_stage.name = "prod"
    fake_stage.save(update_fields=["name"])
    test_stage = G(Stage, gateway=gateway, name="test", status=1)
    admin = gateway_admin_client(gateway)
    url = reverse("gateway.resource_version.list_create", kwargs={"gateway_id": gateway.id})
    for stage, version, paths in (
        (
            fake_stage,
            "1.0.0",
            {
                "/catalog": _operation("catalog", "v1"),
                "/legacy": _operation("legacy", "v1", personal=True),
            },
        ),
        (
            test_stage,
            "2.0.0",
            {
                "/catalog": _operation("catalog", "v2", user_required=False),
                "/internal": _operation("internal", "v2", public=False),
            },
        ),
    ):
        _sync(deployer, gateway, paths)
        created = admin.post(url, json={"version": version, "comment": stage.name})
        assert created.status_code == 201, created.content
        snapshot = ResourceVersion.objects.get(gateway=gateway, version=version)
        G(Release, gateway=gateway, stage=stage, resource_version=snapshot)
        ReleasedResource.objects.save_released_resource(snapshot)
    return admin, test_stage


@pytest.mark.acceptance("release.two-stages-isolate-snapshots-from-draft")
def test_stage_releases_and_inner_union_ignore_draft(staged_catalog, fake_gateway, deployer, app_client):
    reader = app_client()
    gateway = {"gateway_name": fake_gateway.name}
    _sync(
        deployer,
        fake_gateway,
        {
            "/catalog": _operation("catalog", "draft"),
            "/draft": _operation("draft", "draft"),
        },
    )

    admin, _ = staged_catalog
    resources = reverse("resource.list_create", kwargs={"gateway_id": fake_gateway.id})
    assert {row["name"] for row in _data(admin.get(resources))["results"]} == {"catalog", "draft"}

    def public(stage):
        url = reverse("openapi.v2.open.gateway.released_resources.list", kwargs={**gateway, "stage_name": stage})
        page = _data(reader.get(url))
        rows = {item["name"]: item for item in page["results"]}
        assert page["count"] == len(rows)
        return rows

    prod, test = public("prod"), public("test")
    assert set(prod) == {"legacy", "catalog"}
    assert set(test) == {"catalog"}
    assert prod["catalog"]["description"] == "catalog v1"
    assert test["catalog"]["description"] == "catalog v2"
    assert prod["catalog"]["id"] == test["catalog"]["id"]
    for name in ("legacy", "draft", "internal"):
        url = reverse(
            "openapi.v2.open.gateway.released_resources.retrieve",
            kwargs={**gateway, "stage_name": "test", "resource_name": name},
        )
        assert reader.get(url).status_code == 404
    detail = reverse(
        "openapi.v2.open.gateway.released_resources.retrieve",
        kwargs={**gateway, "stage_name": "prod", "resource_name": "legacy"},
    )
    assert _data(reader.get(detail))["id"] == prod["legacy"]["id"]

    # Inner includes nonpublic resources, selecting the latest snapshot for each resource ID before paging.
    union = reverse("openapi.v2.inner.gateway.released_resource.list", kwargs=gateway)
    items = []
    for offset in range(3):
        page = _data(reader.get(union, params={"limit": 1, "offset": offset}))
        assert page["count"] == 3
        (item,) = page["results"]
        items.append(item)
    assert {item["name"]: item["description"] for item in items} == {
        "catalog": "catalog v2",
        "legacy": "legacy v1",
        "internal": "internal v2",
    }

    publish = reverse("openapi.v2.sync.resource_version.release", kwargs=gateway)
    for version, stage, field in [("2.0.0", "missing", "stage_names"), ("9.0.0", "prod", "version")]:
        response = deployer.post(publish, json={"version": version, "stage_names": [stage]})
        assert response.status_code == 400, response.content
        error = response.json()["error"]
        assert error["code"] == "INVALID_ARGUMENT"
        assert field in error["message"]
    assert public("prod") == prod
    assert public("test") == test


def _server(stage):
    return G(
        MCPServer,
        gateway=stage.gateway,
        stage=stage,
        name=f"catalog-{stage.name}",
        status=MCPServerStatusEnum.ACTIVE.value,
        is_public=True,
    )


@pytest.mark.acceptance("release.oauth2-app-switch-updates-scopes-and-lookup")
def test_app_scopes_follow_gateway_switch_without_republishing(
    staged_catalog, fake_gateway, deployer, app_client, default_data_plane
):
    _, stage = staged_catalog
    server = _server(stage)
    reader = app_client("bk_auth")
    gateway = {"gateway_name": fake_gateway.name}
    sync = reverse("openapi.v2.sync.gateway.sync", kwargs=gateway)
    lookup = reverse("openapi.v2.inner.gateway.released_resource.lookup", kwargs=gateway)

    def scope(mode, *, mcp=False):
        surface = "mcp_server" if mcp else "resource"
        url = reverse(f"openapi.v2.inner.oauth2.{surface}_scopes.list")
        data = _data(reader.get(url, params={**gateway, "oauth_client_type": mode}))
        return {item["name"] for group in data["results"] for item in group[f"{surface}s"]}

    for change, enabled in [
        ({"oauth2_app_enabled": True}, True),
        ({"description": "preserve enabled channel"}, True),
        ({"oauth2_app_enabled": False}, False),
        ({"description": "preserve disabled channel"}, False),
    ]:
        _data(deployer.post(sync, json={"is_public": True, **change}))
        assert scope("app_only") == ({"catalog"} if enabled else set())
        assert scope("app_delegated") == ({"catalog", "legacy"} if enabled else set())
        assert scope("personal") == {"legacy"}
        assert scope("app_delegated", mcp=True) == {server.name}
        # Lookup takes the latest version per ID, while scopes span both active stages.
        rows = _data(reader.get(lookup, params={"names": "catalog,legacy"}))
        assert len(rows) == 2
        assert {
            row["name"]: (row["oauth2_app_only_enabled"], row["oauth2_app_delegated_enabled"]) for row in rows
        } == {"catalog": (enabled, False), "legacy": (False, enabled)}


@pytest.mark.acceptance("release.disable-stage-isolates-linked-mcp-servers")
def test_disabling_one_stage_only_stops_its_own_mcp_server(fake_gateway, fake_stage, app_client, staged_catalog):
    # No data plane is bound. Verify Dashboard state and visibility only.
    admin, other = staged_catalog
    target, control = _server(fake_stage), _server(other)
    reader = app_client()

    def assert_state(server, active):
        detail = reverse(
            "mcp_server.retrieve_update_destroy", kwargs={"gateway_id": fake_gateway.id, "mcp_server_id": server.id}
        )
        status = _data(admin.get(detail))["status"]
        assert status == (MCPServerStatusEnum.ACTIVE.value if active else MCPServerStatusEnum.INACTIVE.value)
        public = reverse("openapi.v2.open.mcp_server.retrieve", kwargs={"mcp_server_id": server.id})
        response = reader.get(public)
        if active:
            assert _data(response)["id"] == server.id
        else:
            assert response.status_code == 404, response.content

    assert_state(target, True)
    assert_state(control, True)
    url = reverse("stage.status-update", kwargs={"gateway_id": fake_gateway.id, "id": fake_stage.id})
    response = admin.put(url, json={"status": 0})
    assert response.status_code == 204, response.content
    for stage, expected in ((fake_stage, 0), (other, 1)):
        url = reverse("stage.retrieve-update-destroy", kwargs={"gateway_id": fake_gateway.id, "id": stage.id})
        assert _data(admin.get(url))["status"] == expected
    assert_state(target, False)
    assert_state(control, True)


@pytest.mark.acceptance("release.private-docs-require-management-access")
def test_private_document_is_only_available_through_authorized_management_api(
    staged_catalog, fake_gateway, user_client, settings
):
    admin, stage = staged_catalog
    settings.API_RESOURCE_URL_TMPL = "https://{api_name}.example.test/{stage_name}/{resource_path}"
    reader = user_client("catalog-reader")
    resource = ReleasedResource.objects.get(gateway=fake_gateway, resource_name="internal")
    G(
        ReleasedResourceDoc,
        gateway=fake_gateway,
        resource_version_id=resource.resource_version_id,
        resource_id=resource.resource_id,
        language="zh",
        data={"language": "zh", "content": "Internal catalog v2"},
    )
    public = reverse(
        "docs.gateway.resource.doc.retrieve", kwargs={"gateway_name": fake_gateway.name, "resource_name": "catalog"}
    )
    private = reverse(
        "docs.gateway.resource.doc.retrieve", kwargs={"gateway_name": fake_gateway.name, "resource_name": "internal"}
    )
    management = reverse(
        "gateway.releases.available_resource.doc",
        kwargs={"gateway_id": fake_gateway.id, "stage_id": stage.id, "resource_id": resource.resource_id},
    )
    assert _data(reader.get(public, params={"stage_name": stage.name}))["resource_url"].endswith("/test/catalog")
    assert reader.get(private, params={"stage_name": stage.name}).status_code == 404
    for client in (reader, admin):
        response = client.get(private, params={"stage_name": stage.name, "source": "api_debug"})
        assert response.status_code == 404, response.content
    assert reader.get(management).status_code == 403
    doc = _data(admin.get(management, headers={"Accept-Language": "zh-hans"}))
    assert "Internal catalog v2" in doc["content"]
    assert doc["resource_url"].endswith("/test/internal")


@pytest.mark.acceptance("release.batch-delete-protects-current-version")
def test_reject_mixed_delete_then_remove_only_unused_version(staged_catalog, fake_gateway, deployer, app_client):
    admin, stage = staged_catalog
    gateway = {"gateway_id": fake_gateway.id}
    url = reverse("gateway.resource_version.list_create", kwargs=gateway)
    batch_url = reverse("gateway.resource_version.batch_delete", kwargs=gateway)
    _sync(deployer, fake_gateway, {"/draft": _operation("draft", "draft")})
    created = admin.post(url, json={"version": "3.0.0", "comment": "Unused"})
    assert created.status_code == 201, created.content

    def versions():
        return {row["version"]: row for row in _data(admin.get(url))["results"]}

    before = versions()
    selected = before["2.0.0"]
    unused = before["3.0.0"]
    assert selected["released_stages"] == [{"id": stage.id, "name": stage.name}]
    assert not selected["deletable"] and unused["deletable"]
    rejected = admin.request("DELETE", batch_url, json={"ids": [unused["id"], selected["id"]]})
    assert rejected.status_code == 400, rejected.content
    assert rejected.json()["error"]["code"] == "INVALID_ARGUMENT"
    assert versions() == before
    deleted = admin.request("DELETE", batch_url, json={"ids": [unused["id"]]})
    assert deleted.status_code == 204, deleted.content
    assert versions() == {"1.0.0": before["1.0.0"], "2.0.0": selected}
    release = reverse(
        "openapi.v2.open.gateway.released_resources.list",
        kwargs={"gateway_name": fake_gateway.name, "stage_name": stage.name},
    )
    (item,) = _data(app_client().get(release))["results"]
    assert item["description"] == "catalog v2"
