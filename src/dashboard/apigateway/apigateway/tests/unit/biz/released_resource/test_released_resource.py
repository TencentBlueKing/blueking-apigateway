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

from apigateway.biz.released_resource import (
    ReleasedResourceData,
)


class TestReleasedResource:
    @pytest.mark.parametrize(
        "config, expected",
        [
            (
                {},
                {
                    "verified_user_required": False,
                    "resource_perm_required": False,
                    "oauth2_public_client_enabled": False,
                    "oauth2_personal_client_enabled": False,
                },
            ),
            (
                {
                    "skip_auth_verification": False,
                    "auth_verified_required": False,
                    "resource_perm_required": False,
                },
                {
                    "verified_user_required": False,
                    "resource_perm_required": False,
                    "oauth2_public_client_enabled": False,
                    "oauth2_personal_client_enabled": False,
                },
            ),
            (
                {
                    "skip_auth_verification": False,
                    "auth_verified_required": True,
                    "resource_perm_required": True,
                    "oauth2_public_client_enabled": True,
                    "oauth2_personal_client_enabled": False,
                },
                {
                    "verified_user_required": True,
                    "resource_perm_required": True,
                    "oauth2_public_client_enabled": True,
                    "oauth2_personal_client_enabled": False,
                },
            ),
            (
                {
                    "skip_auth_verification": True,
                    "auth_verified_required": True,
                    "resource_perm_required": True,
                    "oauth2_public_client_enabled": False,
                    "oauth2_personal_client_enabled": True,
                },
                {
                    "verified_user_required": False,
                    "resource_perm_required": True,
                    "oauth2_public_client_enabled": False,
                    "oauth2_personal_client_enabled": True,
                },
            ),
        ],
    )
    def test_init(self, config, expected):
        data = ReleasedResourceData(
            id=1,
            name="foo",
            method="GET",
            path="/foo",
            match_subpath=False,
            contexts={"resource_auth": {"config": json.dumps(config)}},
        )
        assert data.verified_user_required == expected["verified_user_required"]
        assert data.resource_perm_required == expected["resource_perm_required"]
        assert data.oauth2_public_client_enabled == expected["oauth2_public_client_enabled"]
        assert data.oauth2_personal_client_enabled == expected["oauth2_personal_client_enabled"]
