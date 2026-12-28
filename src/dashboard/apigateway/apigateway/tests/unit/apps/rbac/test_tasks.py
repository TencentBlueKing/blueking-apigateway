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
from celery.schedules import crontab

from apigateway.apps.rbac.tasks import renew_gateway_member_iam_authorizations
from apigateway.conf.celery_conf import CELERY_BEAT_SCHEDULE, CELERY_IMPORTS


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


def test_candidate_query_failure_still_releases_lock(mocker, renewal_lock):
    mocker.patch("apigateway.apps.rbac.tasks.GatewayMember.objects.filter", side_effect=RuntimeError("query failed"))

    with pytest.raises(RuntimeError, match="query failed"):
        renew_gateway_member_iam_authorizations()

    renewal_lock[0].release.assert_called_once()
