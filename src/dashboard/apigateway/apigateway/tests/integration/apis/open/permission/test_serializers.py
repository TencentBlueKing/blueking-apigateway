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
from unittest import mock

import pytest
from ddf import G
from rest_framework import serializers as drf_serializers

from apigateway.apis.open.permission import serializers
from apigateway.apps.permission.models import AppGatewayPermission, AppPermissionApplyStatus
from apigateway.utils.time import to_datetime_from_now


class TestAppPermissionApplyV1SLZ:
    def test_validate_target_app_code(self, fake_request, fake_gateway):
        fake_request.gateway = fake_gateway
        fake_request.app = mock.MagicMock(app_code="test")

        slz = serializers.AppPermissionApplyV1InputSLZ(
            data={},
            context={
                "request": fake_request,
            },
        )

        with pytest.raises(drf_serializers.ValidationError):
            slz.validate_target_app_code("other")

        assert slz.validate_target_app_code("test") == "test"

    def test_validate_allow_apply(self, fake_request, fake_gateway):
        fake_request.gateway = fake_gateway

        bk_app_code = "app1"
        slz = serializers.AppPermissionApplyV1InputSLZ(
            data={},
            context={
                "request": fake_request,
            },
        )

        permission = G(
            AppGatewayPermission,
            gateway=fake_gateway,
            bk_app_code=bk_app_code,
            expires=to_datetime_from_now(days=400),
        )

        with pytest.raises(drf_serializers.ValidationError):
            slz._validate_allow_apply(bk_app_code, "api")

        permission.expires = to_datetime_from_now(days=-1)
        permission.save()
        assert not slz._validate_allow_apply(bk_app_code, "api")

        bk_app_code = "app2"
        G(
            AppPermissionApplyStatus,
            gateway=fake_gateway,
            bk_app_code=bk_app_code,
            grant_dimension="api",
            status="pending",
        )
        with pytest.raises(drf_serializers.ValidationError):
            slz._validate_allow_apply(bk_app_code, "api")
