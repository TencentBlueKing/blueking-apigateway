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

from apigateway.apps.permission.constants import GrantTypeEnum
from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission
from apigateway.core.models import Gateway, Resource


@pytest.mark.django_db
def test_permission_app_codes_merge_grants_for_current_gateway(request_view, fake_gateway, fake_resource):
    AppGatewayPermission.objects.create(gateway=fake_gateway, bk_app_code="z-gateway-only")
    AppGatewayPermission.objects.create(gateway=fake_gateway, bk_app_code="m-both-scopes")
    other_gateway = G(Gateway)
    AppGatewayPermission.objects.create(gateway=other_gateway, bk_app_code="other-gateway")
    AppResourcePermission.objects.create(
        gateway=other_gateway,
        bk_app_code="other-resource",
        resource_id=G(Resource, gateway=other_gateway).id,
        grant_type=GrantTypeEnum.INITIALIZE.value,
    )
    for app_code in ("m-both-scopes", "a-resource-only"):
        AppResourcePermission.objects.create(
            gateway=fake_gateway,
            bk_app_code=app_code,
            resource_id=fake_resource.id,
            grant_type=GrantTypeEnum.INITIALIZE.value,
        )

    response = request_view(
        "GET", "permissions.app-permissions.get_bk_app_codes", path_params={"gateway_id": fake_gateway.id}
    )

    assert response.status_code == 200
    assert response.json()["data"] == ["a-resource-only", "m-both-scopes", "z-gateway-only"]
