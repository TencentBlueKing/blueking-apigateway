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
from rest_framework.exceptions import ValidationError

from apigateway.apis.open.gateway import serializers


class TestGatewayListV1InputSLZ:
    @pytest.mark.parametrize(
        "params, expected",
        [
            (
                {
                    "user_auth_type": "default",
                    "name": "test",
                    "fuzzy": True,
                },
                {
                    "user_auth_type": "default",
                    "name": "test",
                    "fuzzy": True,
                },
            ),
            (
                {
                    "user_auth_type": "default",
                    "query": "test",
                    "fuzzy": True,
                },
                {
                    "user_auth_type": "default",
                    "query": "test",
                    "fuzzy": True,
                },
            ),
            (
                {
                    "user_auth_type": "default",
                },
                {
                    "user_auth_type": "default",
                },
            ),
            (
                {},
                {},
            ),
        ],
    )
    def test_validate(self, params, expected):
        slz = serializers.GatewayListV1InputSLZ(data=params)
        slz.is_valid(raise_exception=True)
        assert slz.validated_data == expected

    @pytest.mark.parametrize("kind", ["normal", "programmable", "ai"])
    def test_validate_kind(self, kind):
        slz = serializers.GatewayListV1InputSLZ(data={"kind": kind})

        slz.is_valid(raise_exception=True)

        assert slz.validated_data["kind"] == kind


class TestGatewaySyncInputSLZ:
    def test_official_name_error_uses_current_field(self):
        slz = serializers.GatewaySyncInputSLZ(data={"name": "gateway", "is_official": True})

        assert not slz.is_valid()
        assert "官方网关" in str(slz.errors["name"][0])
        assert "api_type" not in str(slz.errors["name"][0])

    @pytest.mark.parametrize(
        "name, api_type, expected_error",
        [
            ("test", None, False),
            ("test", 10, False),
            ("bk-test", 1, False),
            ("bk-test", 0, False),
            ("foo-test", 1, False),
            ("test", 0, True),
            ("test", 1, True),
        ],
    )
    def test_validate_name(self, settings, name, api_type, expected_error):
        settings.OFFICIAL_GATEWAY_NAME_PREFIXES = ["bk-", "foo-"]
        slz = serializers.GatewaySyncInputSLZ()

        if not expected_error:
            slz._validate_name(name, api_type)
            return

        with pytest.raises(ValidationError):
            slz._validate_name(name, api_type)
