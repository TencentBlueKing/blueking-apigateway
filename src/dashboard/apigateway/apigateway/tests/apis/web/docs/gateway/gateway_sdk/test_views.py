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

from apigateway.core.constants import StageStatusEnum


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

    @pytest.mark.parametrize("with_id", [True, False])
    def test_retrieve(
        self,
        request_view,
        fake_gateway,
        fake_sdk,
        fake_stage,
        fake_released_resource,
        fake_openapi_resource_schema_version,
        with_id,
    ):
        resource = fake_released_resource
        schema = {"parameters": [{"in": "query", "name": "page", "example": "sample-page"}]}
        fake_openapi_resource_schema_version.schema = [{"resource_id": resource.resource_id, "schema": schema}]
        fake_openapi_resource_schema_version.save()
        data = {"language": "python", "stage_name": fake_stage.name, "resource_name": resource.resource_name}
        if with_id:
            data["resource_id"] = resource.resource_id
        resp = request_view(
            method="GET",
            view_name="docs.gateway.gateway_sdk.retrieve_usage_example",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
            gateway=fake_gateway,
        )

        assert resp.status_code == 200
        assert "sample-page" in resp.json()["data"]["content"]

    @pytest.mark.parametrize("target", ["hidden", "wrong_id", "missing_resource", "missing_stage", "inactive_stage"])
    def test_unavailable_example(self, request_view, fake_gateway, fake_stage, fake_released_resource, target):
        resource = fake_released_resource
        data = {"language": "python", "stage_name": fake_stage.name, "resource_name": resource.resource_name}
        if target == "hidden":
            resource.is_public = False
            resource.data = {**resource.data, "is_public": False}
            resource.save()
        elif target == "wrong_id":
            data["resource_id"] = resource.resource_id + 1
        elif target == "missing_resource":
            data["resource_name"] = "missing"
        elif target == "inactive_stage":
            fake_stage.status = StageStatusEnum.INACTIVE.value
            fake_stage.save(update_fields=["status"])
        else:
            data["stage_name"] = "missing"

        resp = request_view(
            method="GET",
            view_name="docs.gateway.gateway_sdk.retrieve_usage_example",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
        )
        assert resp.status_code == 404

    @pytest.mark.parametrize("username, status", [("admin", 200), ("member", 404)])
    def test_debug_hidden_snapshot_without_projection(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_release,
        fake_resource1,
        fake_admin_user,
        fake_openapi_resource_schema_version,
        username,
        status,
    ):
        version = fake_release.resource_version
        version.data = [{**item, "is_public": False} for item in version.data]
        version.save()
        schema = {"parameters": [{"in": "query", "name": "page", "example": "debug-page"}]}
        fake_openapi_resource_schema_version.schema = [{"resource_id": fake_resource1.id, "schema": schema}]
        fake_openapi_resource_schema_version.save()
        fake_admin_user.username = username
        fake_admin_user.is_superuser = False

        resp = request_view(
            method="GET",
            view_name="docs.gateway.gateway_sdk.retrieve_usage_example",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "language": "python",
                "stage_name": fake_stage.name,
                "resource_name": fake_resource1.name,
                "source": "api_debug",
            },
            user=fake_admin_user,
        )
        assert resp.status_code == status
        if status == 200:
            assert "debug-page" in resp.json()["data"]["content"]
