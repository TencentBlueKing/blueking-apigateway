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

from apigateway.core.models import Gateway, GatewayRelatedApp, ResourceVersion


@pytest.mark.django_db
@pytest.mark.parametrize("with_versions", [False, True], ids=["empty", "latest"])
def test_v1_latest_resource_version_keeps_legacy_response_shape(fake_gateway, settings, with_versions):
    settings.BK_APP_CODE = "dashboard-test-app"
    settings.BK_APP_SECRET = "dashboard-test-secret"
    GatewayRelatedApp.objects.create(gateway=fake_gateway, bk_app_code=settings.BK_APP_CODE)
    G(ResourceVersion, gateway=G(Gateway, name="other-gateway"), version="10.0.0")
    expected_data = {}
    if with_versions:
        G(ResourceVersion, gateway=fake_gateway, version="1.0.0")
        expected_data = {"version": "1.0.0", "name": "-", "title": "-"}

    response = APIClient().get(
        reverse("openapi.resource_version.latest", kwargs={"gateway_name": fake_gateway.name}),
        HTTP_X_BKAPI_AUTHORIZATION=json.dumps(
            {"bk_app_code": settings.BK_APP_CODE, "bk_app_secret": settings.BK_APP_SECRET}
        ),
    )

    assert response.status_code == 200, response.content
    assert response.json() == {"result": True, "code": 0, "message": "OK", "data": expected_data}
