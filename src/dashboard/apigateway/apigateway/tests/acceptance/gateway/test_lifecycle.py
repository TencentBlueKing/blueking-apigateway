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
from ddf import G
from django.urls import reverse

from apigateway.core.models import Gateway
from apigateway.service.gateway_jwt import GatewayJWTHandler
from apigateway.tests.conftest import FAKE_USERNAME


@pytest.mark.acceptance("gateway.handover-requires-an-administrator")
def test_last_administrator_must_hand_over_before_removal(fake_gateway, user_client, app_client):
    owner = user_client(FAKE_USERNAME)
    successor = user_client("successor")
    manager = app_client("platform")
    gateway = {"gateway_id": fake_gateway.id}
    members = reverse("gateway_member.list_create", kwargs=gateway)
    (original,) = owner.get(members).json()["data"]
    update = reverse("gateway_member.update_destroy", kwargs={**gateway, "member_id": original["id"]})
    remove = reverse("openapi.v2.inner.gateway.maintainer.delete", kwargs={"gateway_name": fake_gateway.name})

    def remove_owner():
        return manager.delete(remove, params={"maintainers": FAKE_USERNAME})

    demotion = owner.patch(update, json={"role": "operator"})
    assert demotion.status_code == 400, demotion.content
    assert demotion.json()["error"]["code"] == "FAILED_PRECONDITION"
    blocked = remove_owner()
    assert blocked.status_code == 400, blocked.content
    assert owner.get(members).json()["data"] == [original]
    assert successor.get(members).status_code == 403

    added = owner.post(members, json=[{"username": "successor", "role": "administrator"}])
    assert added.status_code == 201, added.content
    removed = remove_owner()
    assert removed.status_code == 200, removed.content
    assert removed.json()["data"]["deleted"] == [FAKE_USERNAME]
    assert owner.get(members).status_code == 403
    (remaining,) = successor.get(members).json()["data"]
    assert (remaining["username"], remaining["role"]) == ("successor", "administrator")
    audit = successor.get(reverse("audit.logs.list", kwargs=gateway), params={"op_type": "delete"})
    assert audit.status_code == 200, audit.content
    (event,) = audit.json()["data"]["results"]
    assert {row["username"] for row in event["data_before"]["maintainers"]} == {FAKE_USERNAME, "successor"}
    assert [row["username"] for row in event["data_after"]["maintainers"]] == ["successor"]


@pytest.mark.acceptance("gateway.disable-before-delete")
def test_gateway_must_be_disabled_before_removal(fake_gateway, app_client, gateway_admin_client):
    fake_gateway.name = "bp-remove-me"
    fake_gateway.save(update_fields=["name"])
    GatewayJWTHandler.create_jwt(fake_gateway)
    other = G(Gateway, name="bp-control", tenant_id=fake_gateway.tenant_id, status=1)
    admin = gateway_admin_client(fake_gateway)
    service = app_client("platform")
    target = {"gateway_name": fake_gateway.name}
    detail = reverse("openapi.v2.inner.gateway.retrieve", kwargs=target)
    web = reverse("gateways.retrieve_update_destroy", kwargs={"gateway_id": fake_gateway.id})

    def lookup():
        result = service.get(
            reverse("openapi.v2.inner.gateway.lookup"),
            params={"gateway_names": f"{fake_gateway.name},{other.name}", "fields": "id,name"},
        )
        assert result.status_code == 200, result.content
        return {row["name"]: row["id"] for row in result.json()["data"]}

    blocked = service.delete(detail)
    assert blocked.status_code == 400, blocked.content
    assert blocked.json()["error"]["code"] == "FAILED_PRECONDITION"
    assert lookup() == {fake_gateway.name: fake_gateway.id, other.name: other.id}
    disabled = service.put(reverse("openapi.v2.inner.gateway.update_status", kwargs=target), json={"status": 0})
    assert disabled.status_code == 204, disabled.content
    assert admin.get(web).json()["data"]["status"] == 0
    deleted = service.delete(detail)
    assert deleted.status_code == 204, deleted.content
    assert service.get(detail).status_code == 404
    assert admin.get(web).status_code == 404
    assert lookup() == {other.name: other.id}
