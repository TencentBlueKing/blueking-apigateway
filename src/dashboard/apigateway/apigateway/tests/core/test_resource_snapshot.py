#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关 (BlueKing - APIGateway) available.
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
from unittest.mock import Mock

import pytest

from apigateway.core.models import ResourceVersion
from apigateway.core.resource_snapshot import resource_version_uses_oauth2


@pytest.mark.parametrize(
    "auth_config, expected",
    [
        ({}, False),
        ({"oauth2_public_client_enabled": False, "oauth2_personal_client_enabled": False}, False),
        ({"oauth2_public_client_enabled": True}, True),
        ({"oauth2_personal_client_enabled": True}, True),
    ],
)
def test_resource_version_uses_oauth2(auth_config, expected):
    resource_version = Mock(spec=ResourceVersion)
    resource_version.data = [
        {
            "contexts": {
                "resource_auth": {
                    "config": json.dumps(auth_config),
                }
            }
        }
    ]

    assert resource_version_uses_oauth2(resource_version) is expected


def test_resource_version_without_resource_auth_context_does_not_use_oauth2():
    resource_version = Mock(spec=ResourceVersion)
    resource_version.data = [{"id": 1}]

    assert resource_version_uses_oauth2(resource_version) is False
