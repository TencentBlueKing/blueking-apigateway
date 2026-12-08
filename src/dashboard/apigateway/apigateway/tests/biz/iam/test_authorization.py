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
from datetime import timedelta

import pytest
from django.utils import timezone

from apigateway.biz.iam.auth_cache import get_or_create_gateway_action_allowed
from apigateway.biz.iam.authorization import (
    GatewayMemberAuthorization,
    apply_gateway_member_snapshots_to_iam,
    build_gateway_authorization,
    build_gateway_revoke_authorization,
    revoke_gateway_authorizations,
)


@pytest.fixture
def tenant_gateway(settings, fake_gateway):
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})
    fake_gateway.tenant_mode = "single"
    fake_gateway.tenant_id = "tenant-a"
    return fake_gateway


def _is_allow_cached(gateway_id: int, username: str) -> bool:
    return get_or_create_gateway_action_allowed(gateway_id, username, "manage_gateway", lambda: False)


def _warm_allow_cache(gateway_id: int, *usernames: str) -> None:
    for username in usernames:
        assert get_or_create_gateway_action_allowed(gateway_id, username, "manage_gateway", lambda: True)


def test_build_gateway_authorization_uses_default_expiry_for_null():
    now = timezone.now()

    payload = build_gateway_authorization("alice", "operator", 42, None, now=now)

    assert payload == {
        "subject": {"type": "user", "id": "alice"},
        "role_id": "operator",
        "expired_at": int((now + timedelta(days=365)).timestamp()),
        "related_resource_type_id": "gateway",
        "resources": [{"type": "gateway", "id": "42"}],
    }
    assert build_gateway_revoke_authorization("alice", "operator", 42) == {
        "subject": {"type": "user", "id": "alice"},
        "role_id": "operator",
        "related_resource_type_id": "gateway",
        "resources": [{"type": "gateway", "id": "42"}],
    }


def test_revoke_gateway_authorizations_deletes_revoked_users_allow_cache(mocker, tenant_gateway):
    revoke = mocker.patch("apigateway.biz.iam.authorization.revoke_authorization")
    _warm_allow_cache(tenant_gateway.id, "alice", "admin", "bob")

    revoke_gateway_authorizations(
        tenant_gateway,
        [
            build_gateway_revoke_authorization("alice", "administrator", tenant_gateway.id),
            build_gateway_revoke_authorization("admin", "administrator", tenant_gateway.id),
        ],
        "operator",
    )

    assert [item["subject"]["id"] for item in revoke.call_args.args[0]] == ["alice"]
    assert not _is_allow_cached(tenant_gateway.id, "alice")
    assert _is_allow_cached(tenant_gateway.id, "admin")
    assert _is_allow_cached(tenant_gateway.id, "bob")


def test_revoke_gateway_authorizations_deletes_allow_cache_when_iam_fails(mocker, tenant_gateway):
    mocker.patch(
        "apigateway.biz.iam.authorization.revoke_authorization",
        side_effect=RuntimeError("revoke failed"),
    )
    _warm_allow_cache(tenant_gateway.id, "alice")

    with pytest.raises(RuntimeError, match="revoke failed"):
        revoke_gateway_authorizations(
            tenant_gateway,
            [build_gateway_revoke_authorization("alice", "administrator", tenant_gateway.id)],
            "operator",
        )

    assert not _is_allow_cached(tenant_gateway.id, "alice")


def test_apply_gateway_member_snapshots_filters_excluded_authorizations(mocker, caplog, tenant_gateway):
    expires = timezone.now() + timedelta(days=100)
    before = {
        "admin": GatewayMemberAuthorization("administrator", expires),
        "removed": GatewayMemberAuthorization("operator", expires),
    }
    after = {
        "bk_admin": GatewayMemberAuthorization("administrator", expires),
        "added": GatewayMemberAuthorization("operator", expires),
    }
    revoke = mocker.patch("apigateway.biz.iam.authorization.revoke_authorization")
    grant = mocker.patch("apigateway.biz.iam.authorization.add_authorization")

    with caplog.at_level("WARNING"):
        apply_gateway_member_snapshots_to_iam(tenant_gateway, before, after, "operator")

    assert [item["subject"]["id"] for item in revoke.call_args.args[0]] == ["removed"]
    assert [item["subject"]["id"] for item in grant.call_args.args[0]] == ["added"]
    assert "operation=revoke" in caplog.text
    assert "usernames=['admin']" in caplog.text
    assert "operation=grant" in caplog.text
    assert "usernames=['bk_admin']" in caplog.text


def test_apply_gateway_member_snapshots_skips_empty_filtered_batch(mocker, caplog, tenant_gateway):
    expires = timezone.now() + timedelta(days=100)
    after = {"admin": GatewayMemberAuthorization("administrator", expires)}
    grant = mocker.patch("apigateway.biz.iam.authorization.add_authorization")

    with caplog.at_level("WARNING"):
        apply_gateway_member_snapshots_to_iam(tenant_gateway, {}, after, "operator")

    grant.assert_not_called()
    assert "operation=grant" in caplog.text
    assert "usernames=['admin']" in caplog.text


def test_apply_gateway_member_snapshots_uses_configured_exclusions(settings, mocker, tenant_gateway):
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"service-user"})
    expires = timezone.now() + timedelta(days=100)
    after = {
        "admin": GatewayMemberAuthorization("administrator", expires),
        "service-user": GatewayMemberAuthorization("administrator", expires),
    }
    grant = mocker.patch("apigateway.biz.iam.authorization.add_authorization")

    apply_gateway_member_snapshots_to_iam(tenant_gateway, {}, after, "operator")

    assert [item["subject"]["id"] for item in grant.call_args.args[0]] == ["admin"]


@pytest.mark.parametrize(
    ("multi_tenant_enabled", "excluded_usernames"),
    [
        (True, frozenset()),
        (False, frozenset({"admin"})),
    ],
)
def test_apply_gateway_member_snapshots_can_sync_admin(
    settings,
    mocker,
    tenant_gateway,
    multi_tenant_enabled,
    excluded_usernames,
):
    settings.ENABLE_MULTI_TENANT_MODE = multi_tenant_enabled
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = excluded_usernames
    expires = timezone.now() + timedelta(days=100)
    after = {"admin": GatewayMemberAuthorization("administrator", expires)}
    grant = mocker.patch("apigateway.biz.iam.authorization.add_authorization")

    apply_gateway_member_snapshots_to_iam(tenant_gateway, {}, after, "operator")

    assert [item["subject"]["id"] for item in grant.call_args.args[0]] == ["admin"]


def test_apply_gateway_member_snapshots_revokes_before_granting(mocker, tenant_gateway):
    calls = []
    revoke = mocker.patch(
        "apigateway.biz.iam.authorization.revoke_authorization",
        side_effect=lambda payload, operator, *, tenant_id: calls.append(("revoke", payload, operator, tenant_id)),
    )
    grant = mocker.patch(
        "apigateway.biz.iam.authorization.add_authorization",
        side_effect=lambda payload, operator, *, tenant_id, **kwargs: calls.append(
            ("grant", payload, operator, tenant_id)
        ),
    )
    expires = timezone.now() + timedelta(days=100)
    before = {
        "removed": GatewayMemberAuthorization("operator", expires),
        "changed": GatewayMemberAuthorization("operator", expires),
        "unchanged": GatewayMemberAuthorization("administrator", expires),
    }
    after = {
        "changed": GatewayMemberAuthorization("administrator", expires),
        "unchanged": GatewayMemberAuthorization("administrator", expires),
        "added": GatewayMemberAuthorization("operator", expires),
    }

    apply_gateway_member_snapshots_to_iam(tenant_gateway, before, after, "admin")

    assert [call[0] for call in calls] == ["revoke", "grant"]
    assert {(item["subject"]["id"], item["role_id"]) for item in revoke.call_args.args[0]} == {
        ("changed", "operator"),
        ("removed", "operator"),
    }
    assert {(item["subject"]["id"], item["role_id"]) for item in grant.call_args.args[0]} == {
        ("added", "operator"),
        ("changed", "administrator"),
    }
    assert revoke.call_args.kwargs == {"tenant_id": "tenant-a"}
    assert grant.call_args.kwargs == {
        "tenant_id": "tenant-a",
        "skip_missing_users": False,
        "gateway_id": tenant_gateway.id,
        "gateway_name": tenant_gateway.name,
    }


def test_apply_gateway_member_snapshots_chunks_to_twenty(mocker, tenant_gateway):
    grant = mocker.patch("apigateway.biz.iam.authorization.add_authorization")
    mocker.patch("apigateway.biz.iam.authorization.revoke_authorization")
    expires = timezone.now() + timedelta(days=100)
    after = {f"user-{index:02d}": GatewayMemberAuthorization("operator", expires) for index in range(45)}

    apply_gateway_member_snapshots_to_iam(tenant_gateway, {}, after, "admin")

    assert [len(call.args[0]) for call in grant.call_args_list] == [20, 20, 5]


def test_apply_gateway_member_snapshots_refreshes_changed_expiry_without_revoking(mocker, tenant_gateway):
    now = timezone.now()
    new_expires = now + timedelta(days=365)
    before = {"alice": GatewayMemberAuthorization("operator", now + timedelta(days=30))}
    after = {"alice": GatewayMemberAuthorization("operator", new_expires)}
    revoke = mocker.patch("apigateway.biz.iam.authorization.revoke_authorization")
    grant = mocker.patch("apigateway.biz.iam.authorization.add_authorization")

    apply_gateway_member_snapshots_to_iam(tenant_gateway, before, after, "admin")

    revoke.assert_not_called()
    assert grant.call_args.args[0][0]["expired_at"] == int(new_expires.timestamp())


def test_apply_gateway_member_snapshots_restores_before_and_reraises(mocker, tenant_gateway):
    expires = timezone.now() + timedelta(days=100)
    before = {
        "alice": GatewayMemberAuthorization("operator", expires),
        "unchanged": GatewayMemberAuthorization("operator", expires),
    }
    after = {
        "alice": GatewayMemberAuthorization("administrator", expires),
        "unchanged": GatewayMemberAuthorization("operator", expires),
    }
    revoke = mocker.patch("apigateway.biz.iam.authorization.revoke_authorization")
    grant = mocker.patch(
        "apigateway.biz.iam.authorization.add_authorization",
        side_effect=[RuntimeError("grant failed"), None],
    )

    with pytest.raises(RuntimeError, match="grant failed"):
        apply_gateway_member_snapshots_to_iam(tenant_gateway, before, after, "admin")

    assert revoke.call_count == 2
    assert grant.call_count == 2
    assert grant.call_args_list[-1].args[0][0]["role_id"] == "operator"
    assert {item["subject"]["id"] for item in revoke.call_args_list[-1].args[0]} == {"alice"}


def test_apply_gateway_member_snapshots_logs_compensation_failure(mocker, caplog, tenant_gateway):
    expires = timezone.now() + timedelta(days=100)
    before = {"alice": GatewayMemberAuthorization("operator", expires)}
    after = {"alice": GatewayMemberAuthorization("administrator", expires)}
    mocker.patch(
        "apigateway.biz.iam.authorization.revoke_authorization",
        side_effect=[None, RuntimeError("compensation failed")],
    )
    mocker.patch(
        "apigateway.biz.iam.authorization.add_authorization",
        side_effect=RuntimeError("grant failed"),
    )

    with caplog.at_level("CRITICAL"), pytest.raises(RuntimeError, match="grant failed"):
        apply_gateway_member_snapshots_to_iam(tenant_gateway, before, after, "admin")

    assert "failed to compensate gateway IAM authorizations" in caplog.text
