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
from datetime import UTC, datetime, timedelta

import pytest
from celery.schedules import crontab
from django_dynamic_fixture import G

from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.apps.rbac.tasks import renew_gateway_member_iam_authorizations
from apigateway.conf.celery_conf import CELERY_BEAT_SCHEDULE, CELERY_IMPORTS
from apigateway.core.models import Gateway

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 9, 10, 8, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def iam_v4_enabled(settings):
    settings.BK_IAM_V4_ENABLED = True
    settings.BK_APP_CODE = "bk-apigateway"


@pytest.fixture(autouse=True)
def renewal_lock(mocker):
    lock = mocker.Mock()
    lock.acquire.return_value = True
    mocker.patch("apigateway.apps.rbac.tasks.get_default_redis_client")
    constructor = mocker.patch("apigateway.apps.rbac.tasks.redis_lock.Lock", return_value=lock)
    return lock, constructor


def _gateway_members(gateway, count, *, expires):
    members = [
        GatewayMember(
            gateway=gateway,
            username=f"user-{index:03d}",
            role=GatewayRoleEnum.OPERATOR.value,
            expires=expires,
        )
        for index in range(count)
    ]
    return GatewayMember.objects.bulk_create(members)


def test_disabled_task_makes_no_external_or_lock_calls(settings, renewal_lock, mocker):
    settings.BK_IAM_V4_ENABLED = False
    lock, constructor = renewal_lock
    renew_gateway = mocker.patch("apigateway.apps.rbac.tasks.renew_gateway_member_authorizations")

    renew_gateway_member_iam_authorizations()

    constructor.assert_not_called()
    lock.acquire.assert_not_called()
    renew_gateway.assert_not_called()


def test_lock_held_skips_cleanly(renewal_lock, mocker):
    lock, constructor = renewal_lock
    lock.acquire.return_value = False
    member_filter = mocker.patch("apigateway.apps.rbac.tasks.GatewayMember.objects.filter")
    renew_gateway = mocker.patch("apigateway.apps.rbac.tasks.renew_gateway_member_authorizations")

    renew_gateway_member_iam_authorizations()

    assert constructor.call_args.args[1] == "bk_apigw:renew_gateway_member_iam_authorizations"
    lock.acquire.assert_called_once_with(blocking=False)
    lock.release.assert_not_called()
    member_filter.assert_not_called()
    renew_gateway.assert_not_called()


def test_task_registration_and_daily_schedule():
    task_name = "apigateway.apps.rbac.tasks.renew_gateway_member_iam_authorizations"

    assert renew_gateway_member_iam_authorizations.name == task_name
    assert renew_gateway_member_iam_authorizations.ignore_result is True
    assert "apigateway.apps.rbac.tasks" in CELERY_IMPORTS
    assert CELERY_BEAT_SCHEDULE[task_name] == {
        "task": task_name,
        "schedule": crontab(day_of_week="*", hour=2, minute=10),
    }


def test_task_delegates_each_due_gateway_with_the_same_renewal_window(mocker, renewal_lock):
    first_gateway = G(Gateway)
    second_gateway = G(Gateway)
    not_due_gateway = G(Gateway)
    _gateway_members(first_gateway, 2, expires=NOW)
    _gateway_members(second_gateway, 1, expires=None)
    _gateway_members(not_due_gateway, 1, expires=NOW + timedelta(days=30, seconds=1))
    mocker.patch("apigateway.apps.rbac.tasks.timezone.now", return_value=NOW)
    renew_gateway = mocker.patch("apigateway.apps.rbac.tasks.renew_gateway_member_authorizations", return_value=0)

    renew_gateway_member_iam_authorizations()

    assert renew_gateway.call_args_list == [
        mocker.call(first_gateway.id, NOW + timedelta(days=30), NOW + timedelta(days=365)),
        mocker.call(second_gateway.id, NOW + timedelta(days=30), NOW + timedelta(days=365)),
    ]
    renewal_lock[0].release.assert_called_once()


def test_task_summarizes_batch_and_gateway_failures_and_continues(mocker, renewal_lock):
    gateways = [G(Gateway) for _ in range(3)]
    for gateway in gateways:
        _gateway_members(gateway, 1, expires=NOW)
    mocker.patch("apigateway.apps.rbac.tasks.timezone.now", return_value=NOW)
    renew_gateway = mocker.patch(
        "apigateway.apps.rbac.tasks.renew_gateway_member_authorizations",
        side_effect=[2, RuntimeError("gateway processing failed"), 0],
    )

    with pytest.raises(RuntimeError, match="^failed to renew 3 gateway member IAM authorization batches$"):
        renew_gateway_member_iam_authorizations()

    assert [call.args[0] for call in renew_gateway.call_args_list] == [gateway.id for gateway in gateways]
    renewal_lock[0].release.assert_called_once()


def test_failed_batch_keeps_expiry_and_later_batch_and_gateway_succeed(mocker, renewal_lock):
    first_gateway = G(Gateway)
    second_gateway = G(Gateway)
    _gateway_members(first_gateway, 21, expires=NOW)
    _gateway_members(second_gateway, 1, expires=NOW)
    mocker.patch("apigateway.apps.rbac.tasks.timezone.now", return_value=NOW)
    grant = mocker.patch(
        "apigateway.biz.iam.renewal.grant_gateway_authorizations",
        side_effect=[RuntimeError("IAM unavailable"), None, None],
    )

    with pytest.raises(RuntimeError, match="^failed to renew 1 gateway member IAM authorization batches$"):
        renew_gateway_member_iam_authorizations()

    assert [call.args[0] for call in grant.call_args_list] == [first_gateway, first_gateway, second_gateway]
    assert GatewayMember.objects.filter(gateway=first_gateway, expires=NOW).count() == 20
    assert GatewayMember.objects.get(gateway=first_gateway, username="user-020").expires == NOW + timedelta(days=365)
    assert GatewayMember.objects.get(gateway=second_gateway).expires == NOW + timedelta(days=365)
    renewal_lock[0].release.assert_called_once()


def test_candidate_query_failure_still_releases_lock(mocker, renewal_lock):
    mocker.patch("apigateway.apps.rbac.tasks.GatewayMember.objects.filter", side_effect=RuntimeError("query failed"))

    with pytest.raises(RuntimeError, match="query failed"):
        renew_gateway_member_iam_authorizations()

    renewal_lock[0].release.assert_called_once()


def test_lock_release_failure_is_logged(renewal_lock, caplog):
    renewal_lock[0].release.side_effect = RuntimeError("lock release failed")

    renew_gateway_member_iam_authorizations()

    renewal_lock[0].release.assert_called_once()
    assert "failed to release gateway member IAM authorization renewal lock" in caplog.text
