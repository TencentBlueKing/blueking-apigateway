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

from apigateway.apps.permission.models import AppGatewayPermission


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("application_tenant", "existing_grant", "expected_status"),
    [("tenant-a", False, 200), ("tenant-a", True, 200), ("tenant-b", True, 404)],
    ids=["eligible", "not-yet-renewable", "different-tenant"],
)
def test_gateway_permission_eligibility_requires_matching_tenant(
    fake_gateway, settings, application_tenant, existing_grant, expected_status
):
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_APP_CODE = "dashboard-test-app"
    settings.BK_APP_SECRET = "dashboard-test-secret"
    fake_gateway.tenant_id = "tenant-a"
    fake_gateway.save(update_fields=["tenant_id"])
    target_app_code = "target-app"
    if existing_grant:
        AppGatewayPermission.objects.create(gateway=fake_gateway, bk_app_code=target_app_code, expires=None)

    response = APIClient().get(
        reverse(
            "openapi.v2.inner.gateway.permission.allow_apply_by_gateway", kwargs={"gateway_name": fake_gateway.name}
        ),
        {"target_app_code": target_app_code},
        HTTP_X_BKAPI_AUTHORIZATION=json.dumps(
            {"bk_app_code": settings.BK_APP_CODE, "bk_app_secret": settings.BK_APP_SECRET}
        ),
        HTTP_X_BK_TENANT_ID=application_tenant,
    )

    assert response.status_code == expected_status, response.content
    if expected_status == 200:
        data = response.json()["data"]
        assert data["allow_apply_by_gateway"] is (not existing_grant)
        assert bool(data["reason"]) is existing_grant
    else:
        assert response.json()["error"]["code"] == "NOT_FOUND"
