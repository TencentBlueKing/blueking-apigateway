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
from pydantic import ValidationError

from apigateway.biz.gateway import (
    GatewayMemberInput,
    sync_paas_gateway_administrators,
)


def test_gateway_member_input_rejects_invalid_role():
    with pytest.raises(ValidationError):
        GatewayMemberInput(username="operator", role="invalid")


@pytest.mark.parametrize(
    ("multi_tenant", "usernames", "expected"),
    [
        (True, ["admin", "alice", "bk_admin", "alice"], ["alice", "alice"]),
        (False, ["admin", "alice", "bk_admin", "alice"], ["admin", "alice", "bk_admin", "alice"]),
        (True, ["admin", "bk_admin"], []),
        (False, [], []),
    ],
)
def test_sync_paas_gateway_administrators_filters_without_mutating_input(
    settings, mocker, multi_tenant, usernames, expected
):
    settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})
    original = usernames.copy()
    credentials = mocker.sentinel.credentials
    paas = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers", return_value=True)

    assert sync_paas_gateway_administrators("demo", usernames, user_credentials=credentials) is True

    assert usernames == original
    if expected:
        paas.assert_called_once_with("demo", expected, user_credentials=credentials)
    else:
        paas.assert_not_called()
