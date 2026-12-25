# -*- coding: utf-8 -*-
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
from django.urls import reverse


@pytest.mark.acceptance("gateway.role-changes-affect-existing-session")
def test_membership_changes_take_effect_without_logging_in_again(fake_gateway, gateway_admin_client, user_client):
    admin = gateway_admin_client(fake_gateway)
    colleague = user_client("colleague", tenant_id=fake_gateway.tenant_id)
    gateway = {"gateway_id": fake_gateway.pk}
    members = reverse("gateway_member.list_create", kwargs=gateway)
    role = reverse("gateway.user_role.retrieve", kwargs=gateway)
    assert colleague.get(role).status_code == 403

    added = admin.post(members, json=[{"username": "colleague", "role": "operator"}])
    assert added.status_code == 201, added.content
    (member,) = added.json()["data"]["created"]
    update = reverse("gateway_member.update_destroy", kwargs={**gateway, "member_id": member["id"]})

    def assert_role(expected, member_list_status):
        response = colleague.get(role)
        assert response.status_code == 200, response.content
        assert response.json()["data"]["role"] == expected
        assert colleague.get(members).status_code == member_list_status

    assert_role("operator", 403)
    for new_role, status in [("administrator", 200), ("operator", 403)]:
        changed = admin.patch(update, json={"role": new_role})
        assert changed.status_code == 200, changed.content
        assert_role(new_role, status)

    assert admin.delete(update).status_code == 204
    assert colleague.get(role).status_code == 403
