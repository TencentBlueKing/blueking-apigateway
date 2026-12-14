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
from django.db import IntegrityError, connection
from django.utils import timezone
from django_dynamic_fixture import G
from pydantic import ValidationError

from apigateway.apps.rbac.constants import GATEWAY_ROLE_ACTIONS, GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.gateway import (
    GatewayMemberInput,
    add_gateway_administrators,
    add_gateway_members,
    build_gateway_doc_maintainers,
    delete_gateway_member,
    delete_gateway_members,
    replace_gateway_administrators,
    sync_paas_gateway_administrators,
    update_gateway_member_role,
)
from apigateway.biz.gateway import members as gateway_members
from apigateway.biz.iam import is_iam_gateway_action_allowed
from apigateway.common.error_codes import APIError
from apigateway.core.constants import GatewayKindEnum
from apigateway.core.models import Gateway

pytestmark = pytest.mark.django_db


def test_replace_gateway_administrators(fake_gateway):
    assert replace_gateway_administrators(fake_gateway, ["new-admin"], "operator-user") == ["new-admin"]

    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["new-admin"]


def test_add_gateway_administrators(fake_gateway):
    assert add_gateway_administrators(fake_gateway, ["new-admin"], "operator-user") == ["admin", "new-admin"]

    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin", "new-admin"]


def test_build_gateway_doc_maintainers_falls_back_to_administrators(fake_gateway):
    assert build_gateway_doc_maintainers(fake_gateway, ["admin"]) == {
        "type": "user",
        "contacts": ["admin"],
        "service_account": {
            "name": "",
            "link": "",
        },
    }


def test_build_gateway_doc_maintainers_preserves_explicit_config(fake_gateway):
    doc_maintainers = {
        "type": "service_account",
        "contacts": [],
        "service_account": {
            "name": "API Gateway",
            "link": "https://example.com",
        },
    }
    fake_gateway.doc_maintainers = doc_maintainers

    assert build_gateway_doc_maintainers(fake_gateway, ["admin"]) == doc_maintainers


def test_replace_gateway_administrators_rolls_back_on_member_write_failure(fake_gateway, mocker):
    mocker.patch(
        "apigateway.apps.rbac.managers.GatewayMemberManager.bulk_create",
        side_effect=IntegrityError("failed"),
    )

    with pytest.raises(IntegrityError):
        replace_gateway_administrators(fake_gateway, ["new-admin"], "operator-user")

    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]


def test_add_gateway_members_syncs_programmable_gateway_administrators(fake_gateway, mocker):
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    update_app_maintainers = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")

    result = add_gateway_members(
        fake_gateway,
        [GatewayMemberInput(username="new-admin", role=GatewayRoleEnum.ADMINISTRATOR)],
        "operator-user",
    )

    assert [member.username for member in result.created] == ["new-admin"]
    update_app_maintainers.assert_called_once_with(fake_gateway.name, ["admin", "new-admin"])


def test_add_gateway_members_rolls_back_when_paas_sync_fails(fake_gateway, mocker):
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    mocker.patch(
        "apigateway.biz.gateway.members.update_app_maintainers",
        side_effect=RuntimeError("failed"),
    )

    with pytest.raises(RuntimeError, match="failed"):
        add_gateway_members(
            fake_gateway,
            [GatewayMemberInput(username="new-admin", role=GatewayRoleEnum.ADMINISTRATOR)],
            "operator-user",
        )

    assert not GatewayMember.objects.filter(gateway=fake_gateway, username="new-admin").exists()


def test_add_gateway_members_does_not_sync_operator_only_change(fake_gateway, mocker):
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    update_app_maintainers = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")

    add_gateway_members(
        fake_gateway,
        [GatewayMemberInput(username="operator", role=GatewayRoleEnum.OPERATOR)],
        "operator-user",
    )

    update_app_maintainers.assert_not_called()


def test_add_gateway_members_rejects_duplicate_usernames(fake_gateway):
    with pytest.raises(APIError):
        add_gateway_members(
            fake_gateway,
            [
                GatewayMemberInput(username="operator", role=GatewayRoleEnum.OPERATOR),
                GatewayMemberInput(username="operator", role=GatewayRoleEnum.ADMINISTRATOR),
            ],
            "operator-user",
        )


def test_gateway_member_input_rejects_invalid_role():
    with pytest.raises(ValidationError):
        GatewayMemberInput(username="operator", role="invalid")


@pytest.mark.parametrize("operation", ["demote", "delete", "batch_delete"])
def test_member_removal_rejects_last_administrator_before_persistence(settings, fake_gateway, mocker, operation):
    settings.BK_IAM_V4_ENABLED = True
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")
    GatewayMember.objects.filter(id=member.id).update(expires=timezone.now() - timedelta(days=1))
    member.refresh_from_db()
    original_state = (member.role, member.expires, member.updated_by, member.updated_time)
    apply_iam = mocker.patch("apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam")
    update_paas = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")
    manager_method = {
        "demote": "update_gateway_member_role",
        "delete": "delete_gateway_member",
        "batch_delete": "delete_gateway_members_by_usernames",
    }[operation]
    persist = mocker.spy(GatewayMember.objects, manager_method)

    with pytest.raises(APIError) as exc_info:
        if operation == "demote":
            update_gateway_member_role(fake_gateway, member.id, GatewayRoleEnum.OPERATOR, "operator-user")
        elif operation == "delete":
            delete_gateway_member(fake_gateway, member.id, "operator-user")
        else:
            delete_gateway_members(fake_gateway, ["admin", "admin", "missing"], "operator-user")

    assert exc_info.value.code.code_name == "FAILED_PRECONDITION"
    assert exc_info.value.code.status_code == 400
    assert str(exc_info.value.code.message) == "网关至少需要保留一个管理员。"
    persist.assert_not_called()
    apply_iam.assert_not_called()
    update_paas.assert_not_called()
    member.refresh_from_db()
    assert (member.role, member.expires, member.updated_by, member.updated_time) == original_state


def test_batch_delete_rejects_all_administrators_without_deleting_operators(fake_gateway):
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["second-admin"], "operator-user")
    operator = G(GatewayMember, gateway=fake_gateway, username="operator", role=GatewayRoleEnum.OPERATOR.value)

    with pytest.raises(APIError) as exc_info:
        delete_gateway_members(
            fake_gateway,
            (username for username in ["admin", "second-admin", "operator", "missing", "admin"]),
            "operator-user",
        )

    assert exc_info.value.code.code_name == "FAILED_PRECONDITION"
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin", "second-admin"]
    assert GatewayMember.objects.filter(id=operator.id).exists()


def test_batch_delete_partial_administrators_and_operators_preserves_sorted_result(fake_gateway):
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["second-admin"], "operator-user")
    G(GatewayMember, gateway=fake_gateway, username="operator", role=GatewayRoleEnum.OPERATOR.value)

    deleted = delete_gateway_members(
        fake_gateway,
        (username for username in ["second-admin", "operator", "missing", "operator"]),
        "operator-user",
    )

    assert [member.username for member in deleted] == ["operator", "second-admin"]
    assert list(GatewayMember.objects.filter(gateway=fake_gateway).values_list("username", flat=True)) == ["admin"]


@pytest.mark.parametrize("role", list(GatewayRoleEnum))
def test_same_role_preserves_member_metadata_and_skips_sync(settings, fake_gateway, mocker, role):
    settings.BK_IAM_V4_ENABLED = True
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")
    GatewayMember.objects.filter(id=member.id).update(role=role.value, expires=timezone.now())
    member.refresh_from_db()
    original_state = (member.expires, member.updated_by, member.updated_time)
    apply_iam = mocker.patch("apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam")
    update_paas = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")

    result = update_gateway_member_role(fake_gateway, member.id, role, "operator-user")

    assert not result.changed
    assert result.previous_role == role.value
    member.refresh_from_db()
    assert (member.expires, member.updated_by, member.updated_time) == original_state
    apply_iam.assert_not_called()
    update_paas.assert_not_called()


@pytest.mark.parametrize("operation", ["demote", "delete"])
@pytest.mark.parametrize("missing", [True, False], ids=["missing_id", "other_gateway"])
def test_member_operation_rejects_missing_or_foreign_member(fake_gateway, mocker, operation, missing):
    other_member = G(GatewayMember, gateway=G(Gateway), role=GatewayRoleEnum.ADMINISTRATOR.value)
    member_id = other_member.id + 1 if missing else other_member.id
    sync = mocker.patch("apigateway.biz.gateway.members._sync_external_member_state")

    with pytest.raises(APIError) as exc_info:
        if operation == "demote":
            update_gateway_member_role(fake_gateway, member_id, GatewayRoleEnum.OPERATOR, "operator-user")
        else:
            delete_gateway_member(fake_gateway, member_id, "operator-user")

    assert exc_info.value.code.code_name == "NOT_FOUND"
    assert exc_info.value.code.status_code == 404
    assert str(exc_info.value.code.message) == "网关成员不存在。"
    assert GatewayMember.objects.filter(id=other_member.id).exists()
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]
    sync.assert_not_called()


@pytest.mark.parametrize("usernames", [[], ["missing", "missing"]])
def test_batch_delete_missing_members_is_noop(settings, fake_gateway, mocker, usernames):
    settings.BK_IAM_V4_ENABLED = True
    apply_iam = mocker.patch("apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam")

    assert delete_gateway_members(fake_gateway, usernames, "operator-user") == []
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]
    apply_iam.assert_not_called()


@pytest.mark.parametrize("operation", ["demote", "delete", "batch_delete"])
@pytest.mark.django_db(transaction=True)
def test_member_removal_checks_and_persists_in_locked_transaction(settings, fake_gateway, mocker, operation):
    assert not connection.in_atomic_block
    settings.BK_IAM_V4_ENABLED = True
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["second-admin"], "operator-user")
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")
    events = []

    def record(name, original):
        def wrapped(*args, **kwargs):
            assert connection.in_atomic_block
            result = original(*args, **kwargs)
            events.append(name)
            return result

        return wrapped

    for name in ["_lock_gateway", "_get_gateway_member_snapshot", "_ensure_administrator_remains"]:
        mocker.patch.object(gateway_members, name, side_effect=record(name, getattr(gateway_members, name)))
    manager_method = {
        "demote": "update_gateway_member_role",
        "delete": "delete_gateway_member",
        "batch_delete": "delete_gateway_members_by_usernames",
    }[operation]
    mocker.patch.object(
        GatewayMember.objects,
        manager_method,
        side_effect=record("persist", getattr(GatewayMember.objects, manager_method)),
    )
    mocker.patch.object(gateway_members, "update_app_maintainers", side_effect=lambda *args: events.append("paas"))
    mocker.patch.object(
        gateway_members,
        "apply_gateway_member_snapshots_to_iam",
        side_effect=lambda *args, **kwargs: events.append("iam"),
    )

    if operation == "demote":
        result = update_gateway_member_role(fake_gateway, member.id, GatewayRoleEnum.OPERATOR, "operator-user")
        assert result.changed
        assert result.previous_role == GatewayRoleEnum.ADMINISTRATOR.value
    elif operation == "delete":
        assert delete_gateway_member(fake_gateway, member.id, "operator-user").id == member.id
    else:
        assert [item.username for item in delete_gateway_members(fake_gateway, ["admin"], "operator-user")] == [
            "admin"
        ]

    assert events[:4] == ["_lock_gateway", "_get_gateway_member_snapshot", "_ensure_administrator_remains", "persist"]
    assert events[4:] == (
        ["_get_gateway_member_snapshot", "iam"]
        if operation == "batch_delete"
        else ["_get_gateway_member_snapshot", "paas", "iam"]
    )
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["second-admin"]
    assert not connection.in_atomic_block


@pytest.mark.parametrize("operation", ["demote", "delete", "batch_delete"])
def test_member_removal_rolls_back_and_compensates_on_iam_failure(settings, fake_gateway, mocker, operation):
    settings.BK_IAM_V4_ENABLED = True
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["second-admin"], "operator-user")
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")
    original_state = (member.role, member.expires, member.updated_by, member.updated_time)
    update_paas = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")
    mocker.patch(
        "apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam",
        side_effect=RuntimeError("iam failed"),
    )

    with pytest.raises(RuntimeError, match="iam failed"):
        if operation == "demote":
            update_gateway_member_role(fake_gateway, member.id, GatewayRoleEnum.OPERATOR, "operator-user")
        elif operation == "delete":
            delete_gateway_member(fake_gateway, member.id, "operator-user")
        else:
            delete_gateway_members(fake_gateway, ["admin"], "operator-user")

    member.refresh_from_db()
    assert (member.role, member.expires, member.updated_by, member.updated_time) == original_state
    if operation == "batch_delete":
        update_paas.assert_not_called()
    else:
        assert update_paas.call_args_list == [
            mocker.call(fake_gateway.name, ["second-admin"]),
            mocker.call(fake_gateway.name, ["admin", "second-admin"]),
        ]


def test_update_gateway_member_role_rolls_back_when_paas_sync_fails(fake_gateway, mocker):
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["another-admin"], "operator-user")
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    mocker.patch(
        "apigateway.biz.gateway.members.update_app_maintainers",
        side_effect=RuntimeError("failed"),
    )

    with pytest.raises(RuntimeError, match="failed"):
        update_gateway_member_role(
            fake_gateway,
            member.id,
            GatewayRoleEnum.OPERATOR,
            "operator-user",
        )

    member.refresh_from_db()
    assert member.role == GatewayRoleEnum.ADMINISTRATOR.value


def test_delete_gateway_member_rolls_back_when_paas_sync_fails(fake_gateway, mocker):
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["another-admin"], "operator-user")
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    mocker.patch(
        "apigateway.biz.gateway.members.update_app_maintainers",
        side_effect=RuntimeError("failed"),
    )

    with pytest.raises(RuntimeError, match="failed"):
        delete_gateway_member(fake_gateway, member.id, "operator-user")

    assert GatewayMember.objects.filter(id=member.id).exists()


def test_delete_gateway_members_does_not_sync_back_to_paas(fake_gateway, mocker):
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["second-admin"], "operator-user")
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    update_app_maintainers = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")

    deleted = delete_gateway_members(fake_gateway, ["second-admin", "missing"], "operator-user")

    assert [member.username for member in deleted] == ["second-admin"]
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]
    update_app_maintainers.assert_not_called()


def test_member_write_locks_gateway_before_reading_snapshot(fake_gateway, mocker):
    events = []
    original_lock = gateway_members._lock_gateway
    original_snapshot = gateway_members._get_gateway_member_snapshot
    mocker.patch(
        "apigateway.biz.gateway.members._lock_gateway",
        side_effect=lambda gateway: (events.append("lock"), original_lock(gateway))[1],
    )
    mocker.patch(
        "apigateway.biz.gateway.members._get_gateway_member_snapshot",
        side_effect=lambda gateway_id: (events.append("snapshot"), original_snapshot(gateway_id))[1],
    )

    add_gateway_administrators(fake_gateway, ["new-admin"], "operator-user")

    assert events[:2] == ["lock", "snapshot"]


def test_all_member_writes_apply_iam_deltas(settings, fake_gateway, mocker):
    settings.BK_IAM_V4_ENABLED = True
    apply_iam = mocker.patch("apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam")

    replace_gateway_administrators(fake_gateway, ["admin", "second-admin"], "operator-user")
    add_gateway_administrators(fake_gateway, ["third-admin"], "operator-user")
    result = add_gateway_members(
        fake_gateway,
        [GatewayMemberInput(username="operator", role=GatewayRoleEnum.OPERATOR)],
        "operator-user",
    )
    update_gateway_member_role(
        fake_gateway,
        result.created[0].id,
        GatewayRoleEnum.ADMINISTRATOR,
        "operator-user",
    )
    delete_gateway_member(fake_gateway, result.created[0].id, "operator-user")
    delete_gateway_members(fake_gateway, ["third-admin"], "operator-user")

    assert apply_iam.call_count == 6
    assert all(call.args[0] == fake_gateway for call in apply_iam.call_args_list)
    assert all(call.args[3] == "operator-user" for call in apply_iam.call_args_list)


class FakeIAM:
    """按 (username, role) 记录 IAM 授权，鉴权时判断用户已授权角色是否包含该 Action"""

    def __init__(self):
        self.granted: set[tuple[str, str]] = set()
        self.grant_errors: list[Exception] = []
        self.auth_count = 0

    def add_authorization(self, payloads, operated_by, **kwargs) -> int:
        if self.grant_errors:
            raise self.grant_errors.pop(0)
        self.granted.update((payload["subject"]["id"], payload["role_id"]) for payload in payloads)
        return 0

    def revoke_authorization(self, payloads, operated_by, **kwargs) -> None:
        self.granted.difference_update((payload["subject"]["id"], payload["role_id"]) for payload in payloads)

    def direct_auth(self, payload, **kwargs) -> bool:
        self.auth_count += 1
        return any(
            payload["action_id"] in GATEWAY_ROLE_ACTIONS[role]
            for username, role in self.granted
            if username == payload["subject"]["id"]
        )


@pytest.fixture
def fake_iam(settings, mocker):
    settings.BK_IAM_V4_ENABLED = True
    iam = FakeIAM()
    mocker.patch("apigateway.biz.iam.authorization.add_authorization", side_effect=iam.add_authorization)
    mocker.patch("apigateway.biz.iam.authorization.revoke_authorization", side_effect=iam.revoke_authorization)
    mocker.patch("apigateway.biz.iam.authorization.direct_auth", side_effect=iam.direct_auth)
    return iam


def _add_member(gateway, username: str, role: GatewayRoleEnum) -> GatewayMember:
    return add_gateway_members(gateway, [GatewayMemberInput(username=username, role=role)], "operator-user").created[0]


def test_member_demotion_denies_cached_revoked_action_immediately(fake_iam, fake_gateway):
    member = _add_member(fake_gateway, "alice", GatewayRoleEnum.ADMINISTRATOR)
    assert is_iam_gateway_action_allowed(fake_gateway, "alice", "manage_gateway")
    assert is_iam_gateway_action_allowed(fake_gateway, "alice", "operate_gateway")

    update_gateway_member_role(fake_gateway, member.id, GatewayRoleEnum.OPERATOR, "operator-user")

    assert not is_iam_gateway_action_allowed(fake_gateway, "alice", "manage_gateway")
    assert is_iam_gateway_action_allowed(fake_gateway, "alice", "operate_gateway")


def test_member_deletion_denies_cached_action_immediately(fake_iam, fake_gateway):
    member = _add_member(fake_gateway, "alice", GatewayRoleEnum.OPERATOR)
    assert is_iam_gateway_action_allowed(fake_gateway, "alice", "operate_gateway")

    delete_gateway_member(fake_gateway, member.id, "operator-user")

    assert not is_iam_gateway_action_allowed(fake_gateway, "alice", "operate_gateway")


def test_member_demotion_rollback_keeps_permissions(fake_iam, fake_gateway):
    member = _add_member(fake_gateway, "alice", GatewayRoleEnum.ADMINISTRATOR)
    _add_member(fake_gateway, "bob", GatewayRoleEnum.ADMINISTRATOR)
    assert is_iam_gateway_action_allowed(fake_gateway, "alice", "manage_gateway")
    assert is_iam_gateway_action_allowed(fake_gateway, "bob", "manage_gateway")
    fake_iam.grant_errors.append(RuntimeError("grant failed"))

    with pytest.raises(RuntimeError, match="grant failed"):
        update_gateway_member_role(fake_gateway, member.id, GatewayRoleEnum.OPERATOR, "operator-user")

    member.refresh_from_db()
    assert member.role == GatewayRoleEnum.ADMINISTRATOR.value
    assert is_iam_gateway_action_allowed(fake_gateway, "alice", "manage_gateway")
    auth_count = fake_iam.auth_count
    assert is_iam_gateway_action_allowed(fake_gateway, "bob", "manage_gateway")
    assert fake_iam.auth_count == auth_count


@pytest.mark.parametrize(
    ("tenant_mode", "gateway_tenant_id", "expected_tenant_id"),
    [
        ("global", "", "system"),
        ("single", "tenant-a", "tenant-a"),
    ],
)
def test_member_write_uses_gateway_maintainer_tenant(
    settings,
    fake_gateway,
    mocker,
    tenant_mode,
    gateway_tenant_id,
    expected_tenant_id,
):
    settings.BK_IAM_V4_ENABLED = True
    settings.ENABLE_MULTI_TENANT_MODE = True
    fake_gateway.tenant_mode = tenant_mode
    fake_gateway.tenant_id = gateway_tenant_id
    fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
    add_authorization = mocker.patch("apigateway.biz.iam.authorization.add_authorization")

    add_gateway_administrators(fake_gateway, ["new-admin"], "operator-user")

    assert add_authorization.call_args.kwargs == {
        "tenant_id": expected_tenant_id,
        "skip_missing_users": False,
        "gateway_id": fake_gateway.id,
        "gateway_name": fake_gateway.name,
    }


def test_member_write_skips_excluded_user_locally_and_iam(settings, fake_gateway, mocker):
    settings.BK_IAM_V4_ENABLED = True
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})
    GatewayMember.objects.filter(gateway=fake_gateway).delete()
    add_authorization = mocker.patch("apigateway.biz.iam.authorization.add_authorization")

    assert add_gateway_administrators(fake_gateway, ["admin"], "operator-user") == []
    assert not GatewayMember.objects.filter(gateway=fake_gateway, username="admin").exists()
    add_authorization.assert_not_called()


def test_member_write_keeps_excluded_username_when_single_tenant(settings, fake_gateway):
    settings.ENABLE_MULTI_TENANT_MODE = False
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})
    GatewayMember.objects.filter(gateway=fake_gateway).delete()

    assert add_gateway_administrators(fake_gateway, ["admin"], "operator-user") == ["admin"]


def test_member_write_drops_excluded_usernames_and_keeps_real_users(settings, fake_gateway):
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})

    assert add_gateway_administrators(fake_gateway, ["bk_admin", "alice"], "operator-user") == ["admin", "alice"]
    assert not GatewayMember.objects.filter(gateway=fake_gateway, username="bk_admin").exists()


def test_replace_drops_excluded_administrators(settings, fake_gateway):
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})

    assert replace_gateway_administrators(fake_gateway, ["alice", "admin"], "operator-user") == ["alice"]
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["alice"]


def test_replace_only_excluded_usernames_keeps_existing_administrators(settings, fake_gateway):
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})

    with pytest.raises(APIError, match="网关至少需要保留一个管理员"):
        replace_gateway_administrators(fake_gateway, ["admin", "bk_admin"], "operator-user")

    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]


def test_add_gateway_administrators_ignores_only_excluded_usernames(settings, fake_gateway, mocker):
    settings.BK_IAM_V4_ENABLED = True
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})
    add_authorization = mocker.patch("apigateway.biz.iam.authorization.add_authorization")

    assert add_gateway_administrators(fake_gateway, ["bk_admin"], "operator-user") == ["admin"]
    assert not GatewayMember.objects.filter(gateway=fake_gateway, username="bk_admin").exists()
    add_authorization.assert_not_called()


def test_add_gateway_members_drops_excluded_usernames(settings, fake_gateway):
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "bk_admin"})

    result = add_gateway_members(
        fake_gateway,
        [
            GatewayMemberInput(username="bk_admin", role=GatewayRoleEnum.OPERATOR),
            GatewayMemberInput(username="bk_admin", role=GatewayRoleEnum.ADMINISTRATOR),
            GatewayMemberInput(username="alice", role=GatewayRoleEnum.OPERATOR),
        ],
        "operator-user",
    )

    assert [member.username for member in result.created] == ["alice"]
    assert not GatewayMember.objects.filter(gateway=fake_gateway, username="bk_admin").exists()


def test_member_write_does_not_call_iam_when_disabled(settings, fake_gateway, mocker):
    settings.BK_IAM_V4_ENABLED = False
    apply_iam = mocker.patch("apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam")

    add_gateway_administrators(fake_gateway, ["new-admin"], "operator-user")

    apply_iam.assert_not_called()


def test_member_write_rolls_back_local_state_when_iam_fails(settings, fake_gateway, mocker):
    settings.BK_IAM_V4_ENABLED = True
    mocker.patch(
        "apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam",
        side_effect=RuntimeError("iam failed"),
    )

    with pytest.raises(RuntimeError, match="iam failed"):
        add_gateway_members(
            fake_gateway,
            [GatewayMemberInput(username="operator", role=GatewayRoleEnum.OPERATOR)],
            "operator-user",
        )

    assert not GatewayMember.objects.filter(gateway=fake_gateway, username="operator").exists()


def test_iam_failure_restores_programmable_gateway_administrators(settings, fake_gateway, mocker):
    settings.BK_IAM_V4_ENABLED = True
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    update_app_maintainers = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")
    mocker.patch(
        "apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam",
        side_effect=RuntimeError("iam failed"),
    )

    with pytest.raises(RuntimeError, match="iam failed"):
        add_gateway_members(
            fake_gateway,
            [GatewayMemberInput(username="new-admin", role=GatewayRoleEnum.ADMINISTRATOR)],
            "operator-user",
        )

    assert update_app_maintainers.call_args_list == [
        mocker.call(fake_gateway.name, ["admin", "new-admin"]),
        mocker.call(fake_gateway.name, ["admin"]),
    ]
    assert not GatewayMember.objects.filter(gateway=fake_gateway, username="new-admin").exists()


def test_iam_failure_does_not_sync_paas_when_administrator_set_is_unchanged(
    settings,
    fake_gateway,
    mocker,
):
    settings.BK_IAM_V4_ENABLED = True
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    update_app_maintainers = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")
    mocker.patch(
        "apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam",
        side_effect=RuntimeError("iam failed"),
    )

    with pytest.raises(RuntimeError, match="iam failed"):
        add_gateway_members(
            fake_gateway,
            [GatewayMemberInput(username="operator", role=GatewayRoleEnum.OPERATOR)],
            "operator-user",
        )

    update_app_maintainers.assert_not_called()


@pytest.mark.parametrize(
    ("multi_tenant", "excluded", "expected_calls"),
    [
        (True, {"admin", "bk_admin"}, [["alice", "new-admin"], ["alice"]]),
        (True, {"admin", "alice"}, [["new-admin"]]),
        (False, {"admin", "bk_admin"}, [["admin", "alice", "new-admin"], ["admin", "alice"]]),
    ],
)
def test_paas_forward_and_compensation_use_member_exclusions(
    settings, fake_gateway, mocker, multi_tenant, excluded, expected_calls
):
    settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset(excluded)
    settings.BK_IAM_V4_ENABLED = True
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["alice"], "operator-user")
    paas = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")
    mocker.patch(
        "apigateway.biz.gateway.members.apply_gateway_member_snapshots_to_iam",
        side_effect=RuntimeError("iam failed"),
    )

    with pytest.raises(RuntimeError, match="iam failed"):
        add_gateway_members(
            fake_gateway,
            [GatewayMemberInput(username="new-admin", role=GatewayRoleEnum.ADMINISTRATOR)],
            "operator-user",
        )

    assert paas.call_args_list == [mocker.call(fake_gateway.name, usernames) for usernames in expected_calls]
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin", "alice"]


def test_paas_sync_skips_empty_filtered_administrators(settings, fake_gateway, mocker):
    settings.ENABLE_MULTI_TENANT_MODE = True
    settings.BK_IAM_V4_EXCLUDED_USERNAMES = frozenset({"admin", "alice"})
    fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
    fake_gateway.save(update_fields=["kind"])
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["alice"], "operator-user")
    paas = mocker.patch("apigateway.biz.gateway.members.update_app_maintainers")
    member = GatewayMember.objects.get(gateway=fake_gateway, username="alice")

    delete_gateway_member(fake_gateway, member.id, "operator-user")

    paas.assert_not_called()
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]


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
