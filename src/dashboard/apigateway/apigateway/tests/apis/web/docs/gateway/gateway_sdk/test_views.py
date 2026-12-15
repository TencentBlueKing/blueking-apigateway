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
from django.test import Client
from django.urls import reverse

from apigateway.core.constants import GatewaySourceEnum


class TestSDKListApi:
    def test_list_without_login(self, fake_gateway, fake_sdk):
        resp = Client().get(
            reverse("docs.gateway.gateway_sdk.list", kwargs={"gateway_name": fake_gateway.name}),
            data={
                "language": fake_sdk.language,
            },
        )

        assert resp.status_code == 401

    def test_list(self, request_view, fake_gateway, fake_stage, fake_sdk, fake_release):
        resp = request_view(
            method="GET",
            view_name="docs.gateway.gateway_sdk.list",
            path_params={
                "gateway_name": fake_gateway.name,
            },
            data={
                "language": fake_sdk.language,
            },
            gateway=fake_gateway,
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1
        assert result["data"][0]["stage"]
        assert result["data"][0]["resource_version"]
        assert result["data"][0]["sdk"]


class TestSDKUsageExampleApi:
    def test_retrieve_without_login(self, fake_gateway):
        resp = Client().get(
            reverse("docs.gateway.gateway_sdk.retrieve_usage_example", kwargs={"gateway_name": fake_gateway.name}),
            data={
                "language": "python",
                "stage_name": "prod",
                "resource_name": "get_color",
            },
        )

        assert resp.status_code == 401

    def test_retrieve(self, request_view, fake_gateway, fake_sdk, fake_stage, fake_released_resource):
        resp = request_view(
            method="GET",
            view_name="docs.gateway.gateway_sdk.retrieve_usage_example",
            path_params={
                "gateway_name": fake_gateway.name,
            },
            data={
                "language": "python",
                "stage_name": fake_stage.name,
                "resource_name": fake_released_resource.resource_name,
            },
            gateway=fake_gateway,
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["content"]

    @pytest.mark.parametrize("with_resource_id", [False, True])
    @pytest.mark.parametrize(
        ("is_public", "source", "username", "expected_status"),
        [
            (True, "", "non-admin", 200),
            (False, "", "admin", 404),
            (False, GatewaySourceEnum.API_DEBUG.value, "admin", 200),
            (False, GatewaySourceEnum.API_DEBUG.value, "non-admin", 404),
        ],
    )
    def test_resource_visibility(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_released_resource,
        fake_admin_user,
        with_resource_id,
        is_public,
        source,
        username,
        expected_status,
    ):
        fake_released_resource.is_public = is_public
        fake_released_resource.save(update_fields=["is_public"])
        fake_admin_user.username = username
        fake_admin_user.is_superuser = False
        data = {
            "language": "python",
            "stage_name": fake_stage.name,
            "resource_name": fake_released_resource.resource_name,
            "source": source,
        }
        if with_resource_id:
            data["resource_id"] = fake_released_resource.resource_id
        response = request_view(
            method="GET",
            view_name="docs.gateway.gateway_sdk.retrieve_usage_example",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
            user=fake_admin_user,
        )
        assert response.status_code == expected_status
        if expected_status == 200:
            assert response.json()["data"]["content"]

    @pytest.mark.parametrize("target", ["resource_name", "resource_id", "stage_name"])
    def test_resource_not_found(self, request_view, fake_gateway, fake_stage, fake_released_resource, target):
        data = {
            "language": "python",
            "stage_name": fake_stage.name,
            "resource_name": fake_released_resource.resource_name,
            "resource_id": fake_released_resource.resource_id,
        }
        data[target] = 999999 if target == "resource_id" else "not-exist"
        response = request_view(
            method="GET",
            view_name="docs.gateway.gateway_sdk.retrieve_usage_example",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
        )
        assert response.status_code == 404
