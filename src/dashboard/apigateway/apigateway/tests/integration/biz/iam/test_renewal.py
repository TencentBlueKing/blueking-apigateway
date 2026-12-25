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
from django.db import connection
from django_dynamic_fixture import G

from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.iam import BK_IAM_V4_SYSTEM_ID, renew_gateway_member_authorizations
from apigateway.core.models import Gateway

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 9, 10, 8, 0, tzinfo=UTC)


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


def test_renews_due_and_null_expiry_only_after_iam_success(mocker):
    gateway = G(Gateway)
    due = G(
        GatewayMember,
        gateway=gateway,
        username="due",
        role=GatewayRoleEnum.ADMINISTRATOR.value,
        expires=NOW + timedelta(days=30),
    )
    no_expiry = G(
        GatewayMember,
        gateway=gateway,
        username="no-expiry",
        role=GatewayRoleEnum.OPERATOR.value,
        expires=None,
    )
    not_due = G(
        GatewayMember,
        gateway=gateway,
        username="not-due",
        role=GatewayRoleEnum.OPERATOR.value,
        expires=NOW + timedelta(days=30, seconds=1),
    )

    def assert_local_expiry_not_updated(called_gateway, _authorizations, operator, *, skip_missing_users):
        assert called_gateway == gateway
        assert operator == BK_IAM_V4_SYSTEM_ID
        assert skip_missing_users is True
        due.refresh_from_db()
        no_expiry.refresh_from_db()
        assert due.expires == NOW + timedelta(days=30)
        assert no_expiry.expires is None

    grant_authorizations = mocker.patch(
        "apigateway.biz.iam.renewal.grant_gateway_authorizations",
        side_effect=assert_local_expiry_not_updated,
    )

    assert renew_gateway_member_authorizations(gateway.id, NOW + timedelta(days=30), NOW + timedelta(days=365)) == 0

    grant_authorizations.assert_called_once()
    called_gateway, authorizations, operator = grant_authorizations.call_args.args
    assert called_gateway == gateway
    assert [authorization["subject"]["id"] for authorization in authorizations] == ["due", "no-expiry"]
    assert {authorization["expired_at"] for authorization in authorizations} == {
        int((NOW + timedelta(days=365)).timestamp())
    }
    assert operator == BK_IAM_V4_SYSTEM_ID

    due.refresh_from_db()
    no_expiry.refresh_from_db()
    not_due.refresh_from_db()
    assert due.expires == NOW + timedelta(days=365)
    assert no_expiry.expires == NOW + timedelta(days=365)
    assert not_due.expires == NOW + timedelta(days=30, seconds=1)


def test_batches_authorizations_at_twenty(mocker):
    gateway = G(Gateway)
    _gateway_members(gateway, 21, expires=NOW)
    grant_authorizations = mocker.patch("apigateway.biz.iam.renewal.grant_gateway_authorizations")

    assert renew_gateway_member_authorizations(gateway.id, NOW + timedelta(days=30), NOW + timedelta(days=365)) == 0

    assert [len(item.args[1]) for item in grant_authorizations.call_args_list] == [20, 1]
    assert all(item.args[0] == gateway for item in grant_authorizations.call_args_list)
    assert all(item.args[2] == BK_IAM_V4_SYSTEM_ID for item in grant_authorizations.call_args_list)


@pytest.mark.parametrize("expires", [NOW, None])
def test_failed_batch_is_unchanged_and_later_batch_continues(mocker, expires):
    gateway = G(Gateway)
    _gateway_members(gateway, 41, expires=expires)
    grant_authorizations = mocker.patch(
        "apigateway.biz.iam.renewal.grant_gateway_authorizations",
        side_effect=[None, RuntimeError("IAM unavailable"), None],
    )

    assert renew_gateway_member_authorizations(gateway.id, NOW + timedelta(days=30), NOW + timedelta(days=365)) == 1

    assert len(grant_authorizations.call_args_list) == 3
    expiries = dict(
        GatewayMember.objects.filter(gateway=gateway).order_by("username").values_list("username", "expires")
    )
    renewed_expires = NOW + timedelta(days=365)
    assert all(expiries[f"user-{index:03d}"] == renewed_expires for index in range(20))
    assert all(expiries[f"user-{index:03d}"] == expires for index in range(20, 40))
    assert expiries["user-040"] == renewed_expires


@pytest.mark.django_db(transaction=True)
def test_gateway_row_is_locked_before_members_are_read_and_iam_is_written(mocker):
    gateway = G(Gateway)
    member = G(
        GatewayMember,
        gateway=gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
        expires=NOW,
    )
    events = []
    original_select_for_update = Gateway.objects.select_for_update
    original_filter = GatewayMember.objects.filter

    def select_for_update(*args, **kwargs):
        assert connection.in_atomic_block
        events.append("gateway-lock")
        return original_select_for_update(*args, **kwargs)

    def member_filter(*args, **kwargs):
        if kwargs.get("gateway_id") == gateway.id:
            assert connection.in_atomic_block
            events.append("member-read")
        return original_filter(*args, **kwargs)

    def grant_authorizations(called_gateway, _authorizations, operator, *, skip_missing_users):
        assert called_gateway == gateway
        assert operator == BK_IAM_V4_SYSTEM_ID
        assert skip_missing_users is True
        assert connection.in_atomic_block
        events.append("iam-write")

    mocker.patch.object(Gateway.objects, "select_for_update", side_effect=select_for_update)
    mocker.patch.object(GatewayMember.objects, "filter", side_effect=member_filter)
    mocker.patch(
        "apigateway.biz.iam.renewal.grant_gateway_authorizations",
        side_effect=grant_authorizations,
    )

    failed_batches = renew_gateway_member_authorizations(
        gateway.id,
        NOW + timedelta(days=30),
        NOW + timedelta(days=365),
    )

    assert failed_batches == 0
    assert events[:3] == ["gateway-lock", "member-read", "iam-write"]
    member.refresh_from_db()
    assert member.expires == NOW + timedelta(days=365)


def test_missing_gateway_is_skipped_before_reading_members_or_calling_iam(mocker):
    gateway = G(Gateway)
    gateway_id = gateway.id
    gateway.delete()
    member_filter = mocker.patch.object(GatewayMember.objects, "filter")
    grant = mocker.patch("apigateway.biz.iam.renewal.grant_gateway_authorizations")

    assert renew_gateway_member_authorizations(gateway_id, NOW, NOW + timedelta(days=365)) == 0

    member_filter.assert_not_called()
    grant.assert_not_called()


def test_members_no_longer_due_are_skipped(mocker):
    gateway = G(Gateway)
    member = _gateway_members(gateway, 1, expires=NOW + timedelta(days=365))[0]
    grant = mocker.patch("apigateway.biz.iam.renewal.grant_gateway_authorizations")

    assert renew_gateway_member_authorizations(gateway.id, NOW, NOW + timedelta(days=365)) == 0

    grant.assert_not_called()
    member.refresh_from_db()
    assert member.expires == NOW + timedelta(days=365)


@pytest.mark.parametrize(
    ("multi_tenant_enabled", "tenant_mode", "tenant_id", "expected_tenant_id"),
    [
        (False, "single", "tenant-a", "default"),
        (True, "single", "tenant-a", "tenant-a"),
        (True, "single", "tenant-b", "tenant-b"),
        (True, "global", "", "system"),
    ],
)
def test_renewal_grants_in_the_gateway_maintainer_tenant(
    settings, mocker, multi_tenant_enabled, tenant_mode, tenant_id, expected_tenant_id
):
    settings.ENABLE_MULTI_TENANT_MODE = multi_tenant_enabled
    gateway = G(Gateway, tenant_mode=tenant_mode, tenant_id=tenant_id)
    members = _gateway_members(gateway, 21, expires=NOW)
    add = mocker.patch("apigateway.biz.iam.authorization.add_authorization", return_value=0)

    assert renew_gateway_member_authorizations(gateway.id, NOW, NOW + timedelta(days=365)) == 0

    assert [len(call.args[0]) for call in add.call_args_list] == [20, 1]
    assert all(call.args[1] == BK_IAM_V4_SYSTEM_ID for call in add.call_args_list)
    assert all(
        call.kwargs
        == {
            "tenant_id": expected_tenant_id,
            "skip_missing_users": True,
            "gateway_id": gateway.id,
            "gateway_name": gateway.name,
        }
        for call in add.call_args_list
    )
    assert (
        list(GatewayMember.objects.filter(id__in=[member.id for member in members]).values_list("expires", flat=True))
        == [NOW + timedelta(days=365)] * 21
    )
