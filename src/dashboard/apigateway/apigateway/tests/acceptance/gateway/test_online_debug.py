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
import responses
from django.urls import reverse

from apigateway.core.models import ReleasedResource
from apigateway.service.utils import get_resource_url


@pytest.mark.acceptance("gateway.single-tenant-online-debug")
def test_debug_without_tenant_header_uses_gateway_tenant(
    settings, gateway_admin_client, fake_gateway, fake_stage, fake_release, fake_resource1
):
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.API_RESOURCE_URL_TMPL = "https://example.test/{api_name}/{stage_name}/{resource_path}"
    settings.DEFAULT_TEST_APP = {"bk_app_code": "test-app", "bk_app_secret": "test-secret"}
    fake_gateway.tenant_id = "gateway-tenant"
    fake_gateway.save(update_fields=["tenant_id"])
    ReleasedResource.objects.save_released_resource(fake_release.resource_version)
    client = gateway_admin_client(fake_gateway)
    url = reverse("api_test.tests", kwargs={"gateway_id": fake_gateway.id})
    upstream = get_resource_url(
        settings.API_RESOURCE_URL_TMPL, fake_gateway.name, fake_stage.name, fake_resource1.path
    )

    # Only the outbound gateway request is intercepted. Exercise Dashboard over HTTP.
    with responses.RequestsMock() as transport:
        transport.get(upstream, body="ok")
        response = client.post(
            url,
            json={
                "stage_id": fake_stage.id,
                "resource_id": fake_resource1.id,
                "method": "GET",
                "headers": {},
                "path_params": {},
                "query_params": {},
                "use_test_app": True,
            },
        )
        assert response.status_code == 200, response.content
        data = response.json()["data"]
        assert data["body"] == "ok"
        assert transport.calls[0].request.headers.get("X-Bk-Tenant-Id") == fake_gateway.tenant_id
        assert f"X-Bk-Tenant-Id: {fake_gateway.tenant_id}" in data["curl"]
