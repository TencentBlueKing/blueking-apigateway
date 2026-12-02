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
import fakeredis
import pytest

from apigateway.utils.redis_utils import Lock
from apigateway.utils.stage_publish_lock import stage_publish_lock

pytestmark = pytest.mark.no_meta_schema


def test_factory_reads_current_settings_and_preserves_legacy_key(settings, mocker):
    client = fakeredis.FakeRedis()
    mocker.patch("apigateway.utils.redis_utils.get_default_redis_client", return_value=client)
    settings.REDIS_PUBLISH_LOCK_TIMEOUT = 17
    settings.REDIS_PUBLISH_LOCK_RETRY_GET_TIMES = 3
    first = stage_publish_lock(12, 34)
    assert first.key == "lock_12_34"
    assert first.timeout == 17
    assert first.try_get_times == 3

    settings.REDIS_PUBLISH_LOCK_TIMEOUT = 29
    settings.REDIS_PUBLISH_LOCK_RETRY_GET_TIMES = 7
    second = stage_publish_lock(12, 34)
    assert second is not first
    assert second.timeout == 29
    assert second.try_get_times == 7

    with Lock("12_34"):
        assert not client.lock(second.key).acquire(blocking=False)
    with second:
        assert client.exists("lock_12_34")
    assert not client.exists("lock_12_34")


@pytest.mark.parametrize("other_gateway_id, other_stage_id", [(12, 35), (13, 34)])
def test_different_gateways_or_stages_do_not_contend(other_gateway_id, other_stage_id, mocker):
    client = fakeredis.FakeRedis()
    mocker.patch("apigateway.utils.redis_utils.get_default_redis_client", return_value=client)
    with stage_publish_lock(12, 34), stage_publish_lock(other_gateway_id, other_stage_id):
        keys = client.keys("lock_*")
        assert isinstance(keys, list)
        assert len(keys) == 2
    assert not client.keys("lock_*")
