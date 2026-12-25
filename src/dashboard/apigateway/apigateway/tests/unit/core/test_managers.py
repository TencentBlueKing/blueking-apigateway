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

from apigateway.apps.plugin.constants import PluginTypeCodeEnum
from apigateway.core.constants import (
    BK_ACCESS_TOKEN_SOURCE_PLUGIN_TYPE,
)
from apigateway.core.managers import get_released_resource_oauth2_app_flags, get_released_resource_oauth2_flags
from apigateway.core.models import (
    Release,
    ReleasedResource,
)


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        (
            json.dumps(
                {
                    "oauth2_public_client_enabled": True,
                    "oauth2_personal_client_enabled": False,
                }
            ),
            (True, False),
        ),
        (
            {
                "oauth2_public_client_enabled": False,
                "oauth2_personal_client_enabled": True,
            },
            (False, True),
        ),
        ("not-json", (False, False)),
        (json.dumps([]), (False, False)),
        (
            json.dumps(
                {
                    "oauth2_public_client_enabled": "true",
                    "oauth2_personal_client_enabled": 1,
                }
            ),
            (False, False),
        ),
    ],
)
def test_get_released_resource_oauth2_flags(config, expected):
    resource = {"contexts": {"resource_auth": {"config": config}}}

    assert get_released_resource_oauth2_flags(resource) == expected


def test_get_released_resource_oauth2_flags_with_missing_config():
    assert get_released_resource_oauth2_flags({}) == (False, False)


@pytest.mark.parametrize(
    "config, expected",
    [
        ({"auth_verified_required": True, "app_verified_required": True}, (True, False)),
        ({"auth_verified_required": False, "app_verified_required": True}, (False, True)),
        ({"auth_verified_required": True, "app_verified_required": False}, (False, False)),
        ({"auth_verified_required": False, "app_verified_required": False}, (False, False)),
        ({"auth_verified_required": "true", "app_verified_required": 1}, (False, False)),
        ({}, (True, False)),
        ({"auth_verified_required": False}, (False, True)),
        ("not-json", (False, False)),
    ],
)
def test_get_released_resource_oauth2_app_flags(config, expected):
    raw_config = config if isinstance(config, str) else json.dumps(config)
    resource = {"contexts": {"resource_auth": {"config": raw_config}}}

    assert get_released_resource_oauth2_app_flags(resource) == expected


def test_get_released_resource_oauth2_app_flags_with_missing_config():
    assert get_released_resource_oauth2_app_flags({}) == (False, False)


def test_bk_access_token_source_plugin_type_matches_plugin_enum():
    assert PluginTypeCodeEnum.BK_ACCESS_TOKEN_SOURCE.value == BK_ACCESS_TOKEN_SOURCE_PLUGIN_TYPE


@pytest.mark.parametrize(
    "plugins, expected",
    [
        ([{"type": "bk-access-token-source", "config": {"source": "bearer"}}], (False, False)),
        ([{"type": "bk-access-token-source", "config": {}}], (False, False)),
        ([{"type": "bk-access-token-source", "config": None}], (False, False)),
        (
            [{"type": "bk-access-token-source", "config": {"source": "api_key", "allow_fallback": False}}],
            (False, False),
        ),
        (
            [{"type": "bk-access-token-source", "config": {"source": "api_key", "allow_fallback": True}}],
            (False, False),
        ),
        ([{"type": "bk-cors", "config": {}}], (True, False)),
        ([], (True, False)),
        ("invalid", (True, False)),
    ],
)
def test_get_released_resource_oauth2_app_flags_with_access_token_source(plugins, expected):
    resource = {
        "contexts": {
            "resource_auth": {"config": json.dumps({"auth_verified_required": True, "app_verified_required": True})}
        },
        "plugins": plugins,
    }

    assert get_released_resource_oauth2_app_flags(resource) == expected


class TestReleaseManager:
    def test_get_resource_version_released_stage_names(self, mocker):
        mocker.patch(
            "apigateway.core.managers.ReleaseManager.get_released_stages",
            return_value={
                1: [
                    {
                        "id": 1,
                        "name": "prod",
                    },
                    {
                        "id": 2,
                        "name": "test",
                    },
                ]
            },
        )
        result = Release.objects.get_resource_version_released_stage_names([1])
        assert result == {1: ["prod", "test"]}


class TestReleasedResourceManager:
    @pytest.mark.parametrize(
        "stage_names, disabled_stages, expecged",
        [
            (
                ["prod", "test"],
                [],
                "prod",
            ),
            (
                ["test", "dev"],
                [],
                "dev",
            ),
            (
                ["prod", "test"],
                ["prod"],
                "test",
            ),
            (
                ["prod", "test"],
                ["prod", "test"],
                None,
            ),
        ],
    )
    def test_get_recommended_stage_name(self, stage_names, disabled_stages, expecged):
        result = ReleasedResource.objects.get_recommended_stage_name(stage_names, disabled_stages)
        assert result == expecged
