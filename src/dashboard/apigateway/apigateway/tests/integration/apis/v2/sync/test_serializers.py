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

from apigateway.apis.v2.sync.serializers import (
    GatewaySyncInputSLZ,
    StageSyncInputSLZ,
)
from apigateway.core.constants import GatewayKindEnum, GatewayTypeEnum


def test_gateway_sync_input_maps_ai_kind():
    slz = GatewaySyncInputSLZ(data={"name": "bkai-gateway", "kind": "ai"})

    slz.is_valid(raise_exception=True)

    assert slz.validated_data["kind"] == GatewayKindEnum.AI.value


class TestGatewaySyncInputSLZ:
    @pytest.mark.parametrize(
        "official_config", [{"is_official": True}, {"api_type": GatewayTypeEnum.OFFICIAL_API.value}]
    )
    @pytest.mark.parametrize(
        ("name", "is_valid"),
        [
            ("bkiam", True),
            ("bcs-api-gateway", True),
            ("cw-aitsm", True),
            ("bkpaas3", True),
            ("paasv3", True),
            ("bk-test", True),
            ("bkiam-test", False),
            ("bkiamx", False),
            ("bcs-api-gateway-test", False),
            ("bcs-api-gatewayx", False),
            ("cw-aitsm-test", False),
            ("cw-aitsmx", False),
        ],
    )
    def test_official_gateway_name_exceptions_are_exact(self, official_config, name, is_valid):
        slz = GatewaySyncInputSLZ(data={"name": name, **official_config})

        assert slz.is_valid() is is_valid
        if is_valid:
            assert slz.validated_data["gateway_type"] == GatewayTypeEnum.OFFICIAL_API.value
        else:
            assert "name" in slz.errors

    @pytest.mark.parametrize(
        ("data", "expected_gateway_type"),
        [
            ({"name": "bk-test", "is_official": True}, GatewayTypeEnum.OFFICIAL_API.value),
            ({"name": "test", "is_official": False}, GatewayTypeEnum.CLOUDS_API.value),
            ({"name": "bk-test", "api_type": 10, "is_official": True}, GatewayTypeEnum.OFFICIAL_API.value),
            ({"name": "test", "api_type": 1, "is_official": False}, GatewayTypeEnum.CLOUDS_API.value),
        ],
    )
    def test_is_official_takes_precedence_over_api_type(self, data, expected_gateway_type):
        slz = GatewaySyncInputSLZ(data=data)

        slz.is_valid(raise_exception=True)

        assert slz.validated_data["gateway_type"] == expected_gateway_type
        assert "is_official" not in slz.validated_data

    @pytest.mark.parametrize(
        ("data", "is_valid"),
        [
            ({"name": "bkai-gateway", "kind": "ai"}, True),
            ({"name": "bkaidev", "kind": "ai"}, True),
            ({"name": "bkaidev-demo", "kind": "ai"}, True),
            ({"name": "bkaidevx", "kind": "ai"}, False),
            ({"name": "bkaidevfoo", "kind": "ai"}, False),
            ({"name": "gateway", "kind": "ai"}, False),
            ({"name": "bkai-gateway", "kind": "normal"}, False),
            ({"name": "bkaidev", "kind": "normal"}, True),
            ({"name": "bkai-official", "kind": "ai", "api_type": 1}, True),
            ({"name": "bkaidev", "kind": "ai", "api_type": 1}, True),
        ],
    )
    def test_validate_gateway_name_kind_when_creating(self, data, is_valid):
        slz = GatewaySyncInputSLZ(data=data)

        assert slz.is_valid() is is_valid

    def test_update_legacy_ai_gateway_skips_create_name_validation(self, fake_gateway):
        fake_gateway.name = "legacy-ai-gateway"
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        slz = GatewaySyncInputSLZ(
            fake_gateway,
            data={"name": fake_gateway.name, "kind": "ai", "api_type": 1},
        )

        slz.is_valid(raise_exception=True)


class TestStageSyncInputSLZ:
    def test_validate_delegates_plugin_validation_to_stage_sync_handler(self, mocker, fake_gateway):
        mocked_validate = mocker.patch("apigateway.apis.v2.sync.serializers.StageSyncHandler.validate_plugin_configs")

        slz = StageSyncInputSLZ(context={"gateway": fake_gateway})
        slz.validate(
            {
                "gateway": fake_gateway,
                "backends": [
                    {
                        "name": "default",
                        "config": {"hosts": [{"host": "http://example.com", "weight": 100}]},
                    }
                ],
                "plugin_configs": [{"type": "test-plugin", "yaml": "enabled: true"}],
            }
        )

        mocked_validate.assert_called_once_with([{"type": "test-plugin", "yaml": "enabled: true"}])
