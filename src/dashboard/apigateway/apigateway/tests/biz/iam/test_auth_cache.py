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

from apigateway.apps.rbac.constants import GatewayActionEnum
from apigateway.biz.iam import auth_cache
from apigateway.biz.iam.auth_cache import delete_gateway_action_allowed, get_or_create_gateway_action_allowed

pytestmark = pytest.mark.no_meta_schema

ACTIONS = GatewayActionEnum.get_values()


def _warm(gateway_id: int, username: str) -> None:
    for action in ACTIONS:
        assert get_or_create_gateway_action_allowed(gateway_id, username, action, lambda: True)


def _is_cached(gateway_id: int, username: str, action: str) -> bool:
    # 未命中时回源返回拒绝，因此返回允许即表示命中缓存
    return get_or_create_gateway_action_allowed(gateway_id, username, action, lambda: False)


def test_get_or_create_gateway_action_allowed_caches_only_allowed(mocker):
    creator = mocker.Mock(side_effect=[False, True])

    assert not get_or_create_gateway_action_allowed(1, "alice", "manage_gateway", creator)
    assert get_or_create_gateway_action_allowed(1, "alice", "manage_gateway", creator)
    assert get_or_create_gateway_action_allowed(1, "alice", "manage_gateway", creator)

    assert creator.call_count == 2


def test_delete_gateway_action_allowed_only_deletes_users_in_gateway():
    for gateway_id in (1, 2):
        _warm(gateway_id, "alice")
        _warm(gateway_id, "bob")

    delete_gateway_action_allowed(1, ["alice", "alice"])

    assert not any(_is_cached(1, "alice", action) for action in ACTIONS)
    assert all(_is_cached(1, "bob", action) for action in ACTIONS)
    assert all(_is_cached(2, "alice", action) for action in ACTIONS)


def test_delete_gateway_action_allowed_skips_empty_usernames(mocker):
    delete_multi = mocker.patch.object(auth_cache._allow_cache, "delete_multi")

    delete_gateway_action_allowed(1, [])

    delete_multi.assert_not_called()


def test_delete_gateway_action_allowed_logs_failure(mocker, caplog):
    mocker.patch.object(auth_cache._allow_cache, "delete_multi", side_effect=RuntimeError("redis down"))

    with caplog.at_level("ERROR"):
        delete_gateway_action_allowed(1, ["bob", "alice"])

    assert "delete gateway IAM auth cache fail" in caplog.text
    assert "gateway_id=1 usernames=['alice', 'bob']" in caplog.text
