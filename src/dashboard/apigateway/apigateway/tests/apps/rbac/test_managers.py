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
from django_dynamic_fixture import G

from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.gateway import GatewayMemberInput
from apigateway.common.error_codes import APIError
from apigateway.core.models import Gateway

pytestmark = pytest.mark.django_db


def test_get_gateway_member_uses_exact_gateway_and_username(fake_gateway):
    member = GatewayMember.objects.get_gateway_member(fake_gateway.id, "admin")

    assert member is not None
    assert member.gateway_id == fake_gateway.id
    assert member.username == "admin"
    assert GatewayMember.objects.get_gateway_member(fake_gateway.id, "adm") is None


def test_list_gateway_administrators(fake_gateway):
    G(
        GatewayMember,
        gateway=fake_gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]


def test_list_gateway_approvers_includes_members_with_approve_permission(fake_gateway):
    G(
        GatewayMember,
        gateway=fake_gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    assert GatewayMember.objects.list_gateway_approvers(fake_gateway.id) == ["admin", "operator"]


def test_list_gateway_approvers_includes_administrators(fake_gateway):
    assert GatewayMember.objects.list_gateway_approvers(fake_gateway.id) == ["admin"]


def test_build_gateway_member_maps(fake_gateway):
    G(
        GatewayMember,
        gateway=fake_gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    assert GatewayMember.objects.build_gateway_administrators_map([fake_gateway.id]) == {fake_gateway.id: ["admin"]}
    assert GatewayMember.objects.build_gateway_approvers_map([fake_gateway.id]) == {
        fake_gateway.id: ["admin", "operator"]
    }


def test_gateway_member_maps_use_one_query_for_multiple_gateways(django_assert_num_queries, fake_gateway):
    another_gateway = G(Gateway)
    GatewayMember.objects.create(
        gateway=another_gateway,
        username="another-admin",
        role=GatewayRoleEnum.ADMINISTRATOR.value,
    )
    gateway_ids = [fake_gateway.id, another_gateway.id]

    with django_assert_num_queries(1):
        administrators = GatewayMember.objects.build_gateway_administrators_map(gateway_ids)
    with django_assert_num_queries(1):
        approvers = GatewayMember.objects.build_gateway_approvers_map(gateway_ids)

    assert administrators == {
        fake_gateway.id: ["admin"],
        another_gateway.id: ["another-admin"],
    }
    assert approvers == administrators


def test_is_gateway_administrator(fake_gateway):
    assert GatewayMember.objects.is_gateway_administrator(fake_gateway.id, "admin")
    assert not GatewayMember.objects.is_gateway_administrator(fake_gateway.id, "guest")


def test_list_gateway_ids_by_username(fake_gateway):
    administrator_gateway_ids = GatewayMember.objects.list_gateway_ids_by_username(
        "admin",
        [GatewayRoleEnum.ADMINISTRATOR.value],
    )
    operator_gateway_ids = GatewayMember.objects.list_gateway_ids_by_username(
        "admin",
        [GatewayRoleEnum.OPERATOR.value],
    )

    assert administrator_gateway_ids == [fake_gateway.id]
    assert operator_gateway_ids == []


def test_list_gateway_ids_by_approver_includes_administrators_and_operators(fake_gateway):
    G(
        GatewayMember,
        gateway=fake_gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    assert GatewayMember.objects.list_gateway_ids_by_approver("admin") == [fake_gateway.id]
    assert GatewayMember.objects.list_gateway_ids_by_approver("operator") == [fake_gateway.id]


def test_list_gateway_ids_by_approver_includes_administrators(fake_gateway):
    assert GatewayMember.objects.list_gateway_ids_by_approver("admin") == [fake_gateway.id]


def test_replace_gateway_administrators_preserves_operators(fake_gateway):
    operator = G(
        GatewayMember,
        gateway=fake_gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    assert GatewayMember.objects.replace_gateway_administrators(fake_gateway.id, ["new-admin"], "operator-user") == [
        "new-admin"
    ]
    operator.refresh_from_db()
    assert operator.role == GatewayRoleEnum.OPERATOR.value


def test_add_gateway_administrators_does_not_remove_existing(fake_gateway):
    assert GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["new-admin"], "operator-user") == [
        "admin",
        "new-admin",
    ]


def test_replace_gateway_administrators_converts_operator(fake_gateway):
    operator = G(
        GatewayMember,
        gateway=fake_gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    GatewayMember.objects.replace_gateway_administrators(fake_gateway.id, ["operator"], "operator-user")

    operator.refresh_from_db()
    assert operator.role == GatewayRoleEnum.ADMINISTRATOR.value


def test_replace_gateway_administrators_rejects_empty_administrators(fake_gateway):
    with pytest.raises(APIError):
        GatewayMember.objects.replace_gateway_administrators(fake_gateway.id, [], "operator-user")


def test_add_gateway_members_creates_and_skips_existing(fake_gateway):
    before = timezone.now()

    created, skipped = GatewayMember.objects.add_gateway_members(
        fake_gateway.id,
        [
            GatewayMemberInput(username="operator", role=GatewayRoleEnum.OPERATOR),
            GatewayMemberInput(username="admin", role=GatewayRoleEnum.OPERATOR),
        ],
        "operator-user",
    )

    assert [(member.username, member.role) for member in created] == [("operator", GatewayRoleEnum.OPERATOR.value)]
    assert [member.username for member in skipped] == ["admin"]
    assert created[0].expires is not None
    assert before + timedelta(days=364) < created[0].expires
    assert GatewayMember.objects.get(gateway=fake_gateway, username="admin").role == (
        GatewayRoleEnum.ADMINISTRATOR.value
    )


def test_update_gateway_member_role_refreshes_expiry(fake_gateway):
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["another-admin"], "operator-user")
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")
    old_expires = member.expires
    before = timezone.now()

    updated_member, previous_role, changed = GatewayMember.objects.update_gateway_member_role(
        fake_gateway.id,
        member.id,
        GatewayRoleEnum.OPERATOR,
        "operator-user",
    )

    assert changed
    assert previous_role == GatewayRoleEnum.ADMINISTRATOR.value
    assert updated_member.role == GatewayRoleEnum.OPERATOR.value
    assert updated_member.expires != old_expires
    assert updated_member.expires is not None
    assert updated_member.expires > before + timedelta(days=364)


def test_update_gateway_member_role_persists_last_administrator_demotion(fake_gateway):
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")

    updated_member, previous_role, changed = GatewayMember.objects.update_gateway_member_role(
        fake_gateway.id,
        member.id,
        GatewayRoleEnum.OPERATOR,
        "operator-user",
    )

    assert changed
    assert previous_role == GatewayRoleEnum.ADMINISTRATOR.value
    updated_member.refresh_from_db()
    assert updated_member.role == GatewayRoleEnum.OPERATOR.value


def test_delete_gateway_member(fake_gateway):
    operator = G(
        GatewayMember,
        gateway=fake_gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    deleted_member = GatewayMember.objects.delete_gateway_member(fake_gateway.id, operator.id)

    assert deleted_member.id == operator.id
    assert not GatewayMember.objects.filter(id=operator.id).exists()


def test_delete_gateway_member_persists_last_administrator_deletion(fake_gateway):
    member = GatewayMember.objects.get(gateway=fake_gateway, username="admin")

    deleted_member = GatewayMember.objects.delete_gateway_member(fake_gateway.id, member.id)

    assert deleted_member.id == member.id
    assert not GatewayMember.objects.filter(id=member.id).exists()


def test_delete_gateway_member_rejects_member_from_another_gateway(fake_gateway):
    another_gateway = G(Gateway)
    member = G(
        GatewayMember,
        gateway=another_gateway,
        username="other",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    with pytest.raises(GatewayMember.DoesNotExist):
        GatewayMember.objects.delete_gateway_member(fake_gateway.id, member.id)


def test_delete_gateway_members_by_usernames_deletes_matches_and_skips_missing(fake_gateway):
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["second-admin"], "operator-user")
    operator = G(
        GatewayMember,
        gateway=fake_gateway,
        username="operator",
        role=GatewayRoleEnum.OPERATOR.value,
    )

    deleted = GatewayMember.objects.delete_gateway_members_by_usernames(
        fake_gateway.id,
        ["second-admin", "operator", "missing", "operator"],
    )

    assert [member.username for member in deleted] == ["operator", "second-admin"]
    assert GatewayMember.objects.list_gateway_administrators(fake_gateway.id) == ["admin"]
    assert not GatewayMember.objects.filter(id=operator.id).exists()


def test_delete_gateway_members_by_usernames_persists_deleting_all_administrators(fake_gateway):
    GatewayMember.objects.add_gateway_administrators(fake_gateway.id, ["second-admin"], "operator-user")

    deleted = GatewayMember.objects.delete_gateway_members_by_usernames(
        fake_gateway.id,
        ["admin", "second-admin"],
    )

    assert [member.username for member in deleted] == ["admin", "second-admin"]
    assert not GatewayMember.objects.filter(gateway=fake_gateway).exists()
