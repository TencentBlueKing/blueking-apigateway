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
from rest_framework.test import APIClient

from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.permission.constants import GrantTypeEnum
from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission
from apigateway.core.models import BackendConfig, Gateway, GatewayRelatedApp, ResourceVersion, Stage

pytestmark = pytest.mark.django_db


@pytest.fixture
def self_app_header(settings):
    settings.BK_APP_CODE = "dashboard-test-app"
    settings.BK_APP_SECRET = "dashboard-test-secret"
    return json.dumps({"bk_app_code": settings.BK_APP_CODE, "bk_app_secret": settings.BK_APP_SECRET})


@pytest.fixture
def related_app_client(fake_gateway, settings, self_app_header):
    GatewayRelatedApp.objects.create(gateway=fake_gateway, bk_app_code=settings.BK_APP_CODE)
    return APIClient(enforce_csrf_checks=True, HTTP_X_BKAPI_AUTHORIZATION=self_app_header)


def _stage_payload(name, *, description="", http_statuses=None):
    return {
        "name": name,
        "description": description,
        "backends": [
            {
                "name": "default",
                "config": {
                    "timeout": 30,
                    "loadbalance": "roundrobin",
                    "hosts": [{"host": "http://backend.example.com"}],
                    "checks": {"active": {"healthy": {"http_statuses": http_statuses}}},
                },
            }
        ],
    }


@pytest.mark.parametrize(
    "credential_case",
    ["missing", "wrong-secret", "unrelated-gateway"],
)
def test_stage_sync_rejects_unverified_or_unrelated_app(fake_gateway, settings, self_app_header, credential_case):
    stage_url = reverse("openapi.v2.sync.gateway.stages.sync", kwargs={"gateway_name": fake_gateway.name})
    client = APIClient(enforce_csrf_checks=True)
    other_gateway = G(Gateway, name="other-gateway")
    if credential_case == "unrelated-gateway":
        GatewayRelatedApp.objects.create(gateway=other_gateway, bk_app_code=settings.BK_APP_CODE)
        client.credentials(HTTP_X_BKAPI_AUTHORIZATION=self_app_header)
    else:
        GatewayRelatedApp.objects.create(gateway=fake_gateway, bk_app_code=settings.BK_APP_CODE)
        if credential_case == "wrong-secret":
            client.credentials(
                HTTP_X_BKAPI_AUTHORIZATION=json.dumps(
                    {"bk_app_code": settings.BK_APP_CODE, "bk_app_secret": "different-secret"}
                )
            )

    response = client.post(stage_url, _stage_payload("prod", http_statuses=[200]), format="json")

    assert response.status_code == 401, response.content
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    if credential_case == "unrelated-gateway":
        # Middleware authenticated the app. DRF has no successful authenticator
        # and renders the subsequent gateway permission denial as a 401.
        assert response.wsgi_request.app.app_code == settings.BK_APP_CODE
    assert not Stage.objects.filter(gateway__in=[fake_gateway, other_gateway], name="prod").exists()


def test_stage_sync_rejects_invalid_health_check_before_writing(related_app_client, fake_gateway):
    url = reverse("openapi.v2.sync.gateway.stages.sync", kwargs={"gateway_name": fake_gateway.name})
    created = related_app_client.post(
        url, _stage_payload("prod", description="original", http_statuses=[200]), format="json"
    )
    assert created.status_code == 200, created.content
    stage = Stage.objects.get(gateway=fake_gateway, name="prod")
    config = BackendConfig.objects.get(stage=stage, backend__name="default")
    assert config.config["checks"]["active"]["healthy"]["http_statuses"] == [200]
    original_config = config.config
    audit_ids = set(AuditEventLog.objects.values_list("id", flat=True))

    response = related_app_client.post(
        url, _stage_payload("prod", description="changed", http_statuses=[]), format="json"
    )

    assert response.status_code == 400, response.content
    assert response.json()["error"]["code"] == "INVALID_ARGUMENT"
    assert "http_statuses" in response.json()["error"]["message"]
    stage.refresh_from_db()
    config.refresh_from_db()
    assert stage.description == "original"
    assert config.config == original_config
    assert set(AuditEventLog.objects.values_list("id", flat=True)) == audit_ids


@pytest.mark.parametrize("with_versions", [False, True], ids=["empty", "latest"])
def test_latest_resource_version_is_scoped_to_gateway(related_app_client, fake_gateway, with_versions):
    expected_data = {}
    if with_versions:
        G(ResourceVersion, gateway=fake_gateway, version="9.0.0")
        G(ResourceVersion, gateway=fake_gateway, version="1.0.0")
        expected_data = {"version": "1.0.0"}
    other_gateway = G(Gateway, name="other-gateway")
    G(ResourceVersion, gateway=other_gateway, version="10.0.0")

    response = related_app_client.get(
        reverse(
            "openapi.v2.sync.gateway.resource_versions.latest.retrieve", kwargs={"gateway_name": fake_gateway.name}
        )
    )

    assert response.status_code == 200, response.content
    assert response.json()["data"] == expected_data


def test_gateway_permission_list_filters_app_before_pagination(related_app_client, fake_gateway):
    app_code = "target-app"
    expected = AppGatewayPermission.objects.create(gateway=fake_gateway, bk_app_code=app_code)
    AppGatewayPermission.objects.create(gateway=fake_gateway, bk_app_code="another-app")
    AppGatewayPermission.objects.create(gateway=G(Gateway), bk_app_code=app_code)
    url = reverse("openapi.v2.sync.gateway.permissions.list", kwargs={"gateway_name": fake_gateway.name})

    response = related_app_client.get(url, {"grant_dimension": "gateway", "bk_app_code": app_code, "limit": 1})

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["count"] == 1
    assert [(item["id"], item["bk_app_code"], item["grant_dimension"]) for item in data["results"]] == [
        (expected.id, app_code, "gateway")
    ]


def test_resource_permission_list_returns_resource_name_and_excludes_test_app(
    related_app_client, fake_gateway, fake_resource, settings
):
    expected = AppResourcePermission.objects.create(
        gateway=fake_gateway,
        resource_id=fake_resource.id,
        bk_app_code="target-app",
        grant_type=GrantTypeEnum.INITIALIZE.value,
    )
    AppResourcePermission.objects.create(
        gateway=fake_gateway,
        resource_id=fake_resource.id,
        bk_app_code=settings.DEFAULT_TEST_APP["bk_app_code"],
        grant_type=GrantTypeEnum.INITIALIZE.value,
    )
    url = reverse("openapi.v2.sync.gateway.permissions.list", kwargs={"gateway_name": fake_gateway.name})

    response = related_app_client.get(url, {"grant_dimension": "resource", "limit": 1})

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["count"] == 1
    assert [
        (item["id"], item["resource_id"], item["resource_name"], item["grant_dimension"]) for item in data["results"]
    ] == [(expected.id, fake_resource.id, fake_resource.name, "resource")]
