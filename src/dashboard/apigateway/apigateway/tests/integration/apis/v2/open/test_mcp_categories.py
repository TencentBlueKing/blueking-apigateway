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
from django.urls import reverse
from rest_framework.test import APIClient

from apigateway.apps.mcp_server.models import MCPServerCategory


@pytest.mark.django_db
def test_open_mcp_categories_list_active_categories_in_name_order(settings):
    settings.BK_APP_CODE = "dashboard-test-app"
    settings.BK_APP_SECRET = "dashboard-test-secret"
    MCPServerCategory.objects.create(name="test-coverage-z", display_name="Z category", sort_order=0)
    MCPServerCategory.objects.create(name="test-coverage-b", display_name="Hidden", is_active=False)
    MCPServerCategory.objects.create(name="test-coverage-a", display_name="A category", sort_order=10)

    response = APIClient().get(
        reverse("openapi.v2.open.mcp_server.categories.list"),
        HTTP_X_BKAPI_AUTHORIZATION=json.dumps(
            {"bk_app_code": settings.BK_APP_CODE, "bk_app_secret": settings.BK_APP_SECRET}
        ),
    )

    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert isinstance(data, list)
    assert [row for row in data if row["name"].startswith("test-coverage-")] == [
        {"name": "test-coverage-a", "display_name": "A category"},
        {"name": "test-coverage-z", "display_name": "Z category"},
    ]


def test_open_mcp_categories_requires_application_identity():
    response = APIClient().get(reverse("openapi.v2.open.mcp_server.categories.list"))

    assert response.status_code == 401, response.content
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
