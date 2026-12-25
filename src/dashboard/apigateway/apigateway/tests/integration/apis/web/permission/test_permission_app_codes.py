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

from ddf import G

from apigateway.apps.permission.constants import GrantTypeEnum
from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission
from apigateway.core.models import Gateway


def test_permission_app_codes_merge_grants_for_current_gateway(request_view, fake_gateway, fake_resource):
    AppGatewayPermission.objects.create(gateway=fake_gateway, bk_app_code="both-scopes")
    AppGatewayPermission.objects.create(gateway=fake_gateway, bk_app_code="gateway-only")
    AppGatewayPermission.objects.create(gateway=G(Gateway), bk_app_code="other-gateway")
    for app_code in ("both-scopes", "resource-only"):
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
    assert response.json()["data"] == ["both-scopes", "gateway-only", "resource-only"]
