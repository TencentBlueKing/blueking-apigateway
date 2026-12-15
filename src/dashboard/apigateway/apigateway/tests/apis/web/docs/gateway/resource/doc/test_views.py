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
from django.test import Client
from django.urls import reverse

from apigateway.core.constants import GatewaySourceEnum


class TestDocListApi:
    def test_list_without_login(self, fake_gateway, fake_released_resource):
        resp = Client().get(
            reverse(
                "docs.gateway.resource.doc.retrieve",
                kwargs={"gateway_name": fake_gateway.name, "resource_name": fake_released_resource.resource_name},
            ),
            data={
                "stage_name": "prod",
            },
        )

        assert resp.status_code == 401

    @pytest.mark.parametrize("deprecation", [{}, {"is_deprecated": True, "deprecated_note": "Use v2"}])
    def test_list(
        self,
        request_view,
        mocker,
        fake_gateway,
        fake_stage,
        fake_released_resource,
        fake_released_resource_doc,
        deprecation,
    ):
        data = fake_released_resource.data
        data.update(deprecation)
        fake_released_resource.data = data
        fake_released_resource.save()
        resp = request_view(
            method="GET",
            view_name="docs.gateway.resource.doc.retrieve",
            path_params={"gateway_name": fake_gateway.name, "resource_name": fake_released_resource.resource_name},
            data={
                "stage_name": fake_stage.name,
            },
            gateway=fake_gateway,
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["content"]
        assert result["data"]["updated_time"]
        data = result["data"]
        assert data["is_deprecated"] is deprecation.get("is_deprecated", False)
        assert data["deprecated_note"] == deprecation.get("deprecated_note", "")
        assert "X-Bkapi-Authorization" in data["auth_content"]
        assert data["auth_content"] in data["content"]
        assert "body_content" in data
        assert data["method"] == fake_released_resource.data["method"]
        assert data["resource_url"] in data["content"]

        mocker.patch(
            "apigateway.apis.web.docs.gateway.resource.doc.views.ReleasedResourceDocHandler.get_released_resource_doc_data",
            return_value=(None, None),
        )
        resp = request_view(
            method="GET",
            view_name="docs.gateway.resource.doc.retrieve",
            path_params={"gateway_name": fake_gateway.name, "resource_name": fake_released_resource.resource_name},
            data={
                "stage_name": fake_stage.name,
            },
            gateway=fake_gateway,
        )
        assert resp.status_code == 404

    @pytest.mark.parametrize(
        ("source", "username", "expected_status"),
        [
            ("", "admin", 404),
            (GatewaySourceEnum.API_DEBUG.value, "admin", 200),
            (GatewaySourceEnum.API_DEBUG.value, "non-admin", 404),
        ],
    )
    def test_private_resource(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_released_resource,
        fake_admin_user,
        source,
        username,
        expected_status,
    ):
        fake_released_resource.is_public = False
        fake_released_resource.save(update_fields=["is_public"])
        fake_admin_user.username = username
        fake_admin_user.is_superuser = False
        response = request_view(
            method="GET",
            view_name="docs.gateway.resource.doc.retrieve",
            path_params={"gateway_name": fake_gateway.name, "resource_name": fake_released_resource.resource_name},
            data={"stage_name": fake_stage.name, "source": source},
            user=fake_admin_user,
        )
        assert response.status_code == expected_status
        if expected_status == 200:
            assert response.json()["data"]["content"]
