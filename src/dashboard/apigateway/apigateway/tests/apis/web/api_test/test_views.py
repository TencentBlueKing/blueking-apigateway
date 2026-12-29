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


import datetime

import pytest
import responses
from ddf import G

from apigateway.apps.api_debug.models import APIDebugHistory
from apigateway.common.tenant.constants import TenantModeEnum
from apigateway.service.utils import get_resource_url
from apigateway.tests.utils.testing import dummy_time


class TestAPITestAPIView:
    @pytest.mark.parametrize("value", [".", "%2E", "report\n"])
    def test_invalid_request_path(
        self, settings, request_view, fake_gateway, fake_stage, fake_resource1, fake_released_resource, mocker, value
    ):
        settings.API_RESOURCE_URL_TMPL = "https://example.com/{api_name}/{stage_name}/{resource_path}"
        settings.DEFAULT_TEST_APP = {"bk_app_code": "test-app", "bk_app_secret": "test-secret"}
        fake_released_resource.data["path"] = "/archive/{name}"
        fake_released_resource.save(update_fields=["data"])
        grant = mocker.patch(
            "apigateway.apis.web.api_test.views.ResourcePermissionHandler.grant_or_renewal_expire_soon"
        )
        send_request = mocker.patch("apigateway.apis.web.api_test.views.requests.request")

        response = request_view(
            "POST",
            "api_test.tests",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "stage_id": fake_stage.id,
                "resource_id": fake_resource1.id,
                "method": "GET",
                "headers": {},
                "path_params": {"name": value},
                "query_params": {},
                "use_test_app": True,
            },
        )

        assert response.status_code == 400
        grant.assert_not_called()
        send_request.assert_not_called()

    @pytest.mark.parametrize(
        ("multi_tenant", "tenant_mode", "test_app", "expected_tenant", "should_grant"),
        [
            (True, TenantModeEnum.GLOBAL.value, ("test-app", "test-secret"), "test-tenant", True),
            (True, TenantModeEnum.SINGLE.value, ("test-app", "test-secret"), "gateway-tenant", True),
            (False, TenantModeEnum.GLOBAL.value, ("test-app", "test-secret"), None, True),
            (False, TenantModeEnum.SINGLE.value, ("", ""), None, False),
            (False, TenantModeEnum.SINGLE.value, ("test-app", ""), None, False),
            (False, TenantModeEnum.SINGLE.value, ("", "test-secret"), None, False),
        ],
    )
    @responses.activate
    def test_request_options(
        self,
        settings,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource1,
        fake_released_resource,
        mocker,
        multi_tenant,
        tenant_mode,
        test_app,
        expected_tenant,
        should_grant,
    ):
        settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
        settings.API_RESOURCE_URL_TMPL = "https://example.com/{api_name}/{stage_name}/{resource_path}"
        settings.DEFAULT_TEST_APP = {"bk_app_code": test_app[0], "bk_app_secret": test_app[1]}
        fake_gateway.tenant_mode = tenant_mode
        fake_gateway.tenant_id = "gateway-tenant" if tenant_mode == TenantModeEnum.SINGLE.value else ""
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        grant = mocker.patch(
            "apigateway.apis.web.api_test.views.ResourcePermissionHandler.grant_or_renewal_expire_soon"
        )

        url = get_resource_url(settings.API_RESOURCE_URL_TMPL, fake_gateway.name, fake_stage.name, fake_resource1.path)
        responses.get(url, body="ok")
        response = request_view(
            "POST",
            "api_test.tests",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "stage_id": fake_stage.id,
                "resource_id": fake_resource1.id,
                "method": "GET",
                "headers": {"hOsT": "example.com", "x-BK-tenant-ID": "test-tenant", "X-Trace": "test-trace"},
                "path_params": {},
                "query_params": {},
                "use_test_app": True,
            },
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["body"] == "ok"
        assert len(responses.calls) == 1
        outgoing_headers = responses.calls[0].request.headers
        assert "Host" not in outgoing_headers
        assert outgoing_headers.get("X-Bk-Tenant-Id") == expected_tenant
        assert APIDebugHistory.objects.get().request["headers"]["x-BK-tenant-ID"] == "test-tenant"
        curl = response.json()["data"]["curl"].lower()
        if expected_tenant:
            assert f"x-bk-tenant-id: {expected_tenant}" in curl
        else:
            assert "x-bk-tenant-id" not in curl
        assert outgoing_headers["X-Trace"] == "test-trace"
        assert grant.call_count == int(should_grant)

    @responses.activate
    def test_post(self, settings, request_view, fake_gateway, fake_stage, fake_resource1, fake_released_resource):
        settings.API_RESOURCE_URL_TMPL = "http://bking.com/{api_name}/{stage_name}/{resource_path}"
        fake_resource1.method = "GET"
        url = get_resource_url(settings.API_RESOURCE_URL_TMPL, fake_gateway.name, fake_stage.name, fake_resource1.path)
        responses.add(
            fake_resource1.method,
            url,
            body="a" * 3000,
            adding_headers={
                "x-token": "test",
            },
            content_type="text/plain",
        )
        response = request_view(
            "POST",
            "api_test.tests",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "stage_id": fake_stage.id,
                "resource_id": fake_resource1.id,
                "method": fake_resource1.method,
                "headers": {},
                "path_params": {},
                "query_params": {},
                "body": "",
                "use_test_app": True,
            },
        )

        result = response.json()
        assert response.status_code == 200
        assert result["data"]["headers"] == {
            "Content-Type": "text/plain",
            "x-token": "test",
        }

        # 查看是否有记录
        resp = request_view(
            method="GET",
            path_params={"gateway_id": fake_gateway.id},
            view_name="api_debug.histories.list",
        )
        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]) == 1


class TestAPIDebugHistoryApi:
    def test_list(self, request_view, fake_resource, fake_gateway):
        G(APIDebugHistory, resource_name="aa", gateway=fake_gateway, created_time=dummy_time.time)
        G(APIDebugHistory, resource_name="aaa", gateway=fake_gateway, created_time=dummy_time.time)
        G(
            APIDebugHistory,
            resource_name="bb",
            gateway=fake_gateway,
            created_time=dummy_time.time + datetime.timedelta(seconds=-300),
        )
        resp = request_view(
            method="GET",
            path_params={"gateway_id": fake_gateway.id},
            view_name="api_debug.histories.list",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 3
        resp = request_view(
            method="GET",
            path_params={"gateway_id": fake_gateway.id},
            view_name="api_debug.histories.list",
            data={
                "resource_name": "aa",
            },
        )
        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]) == 2

        # 时间参数单测
        resp = request_view(
            method="GET",
            path_params={"gateway_id": fake_gateway.id},
            view_name="api_debug.histories.list",
            data={
                "time_start": dummy_time.timestamp,
                "time_end": dummy_time.timestamp + 10,
            },
        )
        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]) == 2

    def test_retrieve(self, request_view, fake_gateway, fake_resource):
        fake_history = G(APIDebugHistory, resource_name=fake_resource.name, gateway=fake_gateway)
        resp = request_view(
            method="GET",
            path_params={"gateway_id": fake_gateway.id, "id": fake_history.id},
            view_name="api_debug.histories.retrieve-destroy",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["id"] == fake_history.id

    def test_destroy(self, request_view, fake_gateway, fake_resource):
        fake_history = G(APIDebugHistory, resource_name=fake_resource.name, gateway=fake_gateway)
        resp = request_view(
            method="DELETE",
            path_params={"gateway_id": fake_gateway.id, "id": fake_history.id},
            view_name="api_debug.histories.retrieve-destroy",
        )

        assert resp.status_code == 204
