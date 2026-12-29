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
from pydantic import TypeAdapter

from apigateway.biz.gateway import GatewayData, GatewaySaver
from apigateway.core.constants import GatewayKindEnum, GatewayTypeEnum


class TestGatewayData:
    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {
                    "name": "foo",
                    "status": 1,
                },
                {
                    "name": "foo",
                    "description": "",
                    "description_en": None,
                    "maintainers": [],
                    "status": 1,
                    "is_public": False,
                    "gateway_type": None,
                    "user_config": None,
                    "allow_auth_from_params": None,
                    "allow_delete_sensitive_params": None,
                    "oauth2_app_enabled": None,
                    "tenant_id": None,
                    "tenant_mode": None,
                    "kind": GatewayKindEnum.NORMAL.value,
                },
            ),
            (
                {
                    "name": "foo",
                    "description": "desc",
                    "description_en": "desc en",
                    "maintainers": ["admin"],
                    "status": 0,
                    "is_public": True,
                    "gateway_type": 1,
                    "user_config": {"foo": "bar"},
                    "not_exist_key": "",
                    "allow_auth_from_params": False,
                    "allow_delete_sensitive_params": True,
                    "oauth2_app_enabled": None,
                    "tenant_mode": "single",
                    "tenant_id": "default",
                },
                {
                    "name": "foo",
                    "description": "desc",
                    "description_en": "desc en",
                    "maintainers": ["admin"],
                    "status": 0,
                    "is_public": True,
                    "gateway_type": GatewayTypeEnum.OFFICIAL_API,
                    "user_config": {"foo": "bar"},
                    "allow_auth_from_params": False,
                    "allow_delete_sensitive_params": True,
                    "oauth2_app_enabled": None,
                    "tenant_mode": "single",
                    "tenant_id": "default",
                    "kind": GatewayKindEnum.NORMAL.value,
                },
            ),
        ],
    )
    def test(self, data, expected):
        gateway_data = TypeAdapter(GatewayData).validate_python(data)
        assert gateway_data.model_dump() == {"display_name": None, "display_name_en": None, **expected}


class TestGatewaySaver:
    def test_get_gateway_unfiltered_sensitive_keys(self, settings):
        settings.SPECIAL_GATEWAY_AUTH_CONFIGS = {"foo": {"unfiltered_sensitive_keys": ["bar"]}}

        saver = GatewaySaver(None, GatewayData(name="foo", status=0))

        assert saver._get_gateway_unfiltered_sensitive_keys("foo") == ["bar"]
        assert saver._get_gateway_unfiltered_sensitive_keys("bar") is None
