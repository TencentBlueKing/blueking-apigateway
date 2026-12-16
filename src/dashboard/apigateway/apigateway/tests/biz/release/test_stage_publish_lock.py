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
from itertools import permutations

import fakeredis
import pytest
from django.core.management import CommandError, call_command

from apigateway.biz.release import ReleaseHandler

pytestmark = pytest.mark.django_db

COMMAND_MODULE = "apigateway.apps.gateway.management.commands.recover_stage_publish"
WEB_MODULE = "apigateway.apis.web.release.views"
BATCH_MODULE = "apigateway.biz.release.release_handler"


@pytest.mark.parametrize("holder, contender", list(permutations(["web", "batch", "recovery"], 2)))
def test_publish_and_recovery_entries_compete_for_the_same_lock(
    holder,
    contender,
    request_view,
    fake_admin_user,
    fake_gateway,
    fake_stage,
    fake_resource_version,
    fake_release_history,
    settings,
    mocker,
):
    settings.REDIS_PUBLISH_LOCK_TIMEOUT = 17
    settings.REDIS_PUBLISH_LOCK_RETRY_GET_TIMES = 3
    client = fakeredis.FakeRedis()
    mocker.patch("apigateway.utils.redis_utils.get_default_redis_client", return_value=client)
    sleep = mocker.patch("apigateway.utils.redis_utils.time.sleep")
    redis_lock = mocker.spy(client, "lock")
    actions = {
        "web": mocker.patch(f"{WEB_MODULE}.release_biz.release_gateway", return_value=fake_release_history),
        "batch": mocker.patch(f"{BATCH_MODULE}.release_gateway"),
        "recovery": mocker.patch(f"{COMMAND_MODULE}.Command._recover", return_value="recovered"),
    }

    def invoke(entry, *, busy=False):
        if entry == "web":
            response = request_view(
                method="POST",
                view_name="gateway.release.create",
                gateway=fake_gateway,
                path_params={"gateway_id": fake_gateway.id},
                user=fake_admin_user,
                data={"stage_id": fake_stage.id, "resource_version_id": fake_resource_version.id},
            )
            assert response.status_code == (500 if busy else 200)
            if busy:
                assert response.json()["error"] == {
                    "code": "UNKNOWN",
                    "message": "Timeout while waiting for lock",
                    "data": {},
                    "details": [],
                }
        elif entry == "batch":
            result = ReleaseHandler.release_to_stages(
                gateway=fake_gateway,
                resource_version_id=fake_resource_version.id,
                stage_ids=[fake_stage.id],
                username="operator",
                comment="release",
            )
            assert result == ((False, "Timeout while waiting for lock") if busy else (True, ""))
        else:
            options = {
                "gateway_id": fake_gateway.id,
                "stage": fake_stage.name,
                "apply": True,
                "operator": "operator",
                "reason": "repair",
            }
            if busy:
                with pytest.raises(CommandError, match="Could not acquire publish lock"):
                    call_command("recover_stage_publish", **options)
            else:
                call_command("recover_stage_publish", **options)

    key = f"lock_{fake_gateway.id}_{fake_stage.id}"

    def while_locked(*args, **kwargs):
        token = client.get(key)
        assert token is not None
        ttl = client.ttl(key)
        assert isinstance(ttl, int)
        assert 0 < ttl <= 17
        invoke(contender, busy=True)
        actions[contender].assert_not_called()
        assert client.get(key) == token
        return fake_release_history if holder == "web" else "recovered"

    actions[holder].side_effect = while_locked
    invoke(holder)
    assert not client.exists(key)
    assert redis_lock.call_args_list == [mocker.call(key, 17)] * 4
    assert sleep.call_args_list == [mocker.call(1)] * 2

    # The blocked entry can proceed once the holder releases the lock.
    invoke(contender)
    actions[contender].assert_called_once()
    assert not client.exists(key)
