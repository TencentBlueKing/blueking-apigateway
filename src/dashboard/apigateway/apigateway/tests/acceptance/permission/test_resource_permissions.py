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
from datetime import datetime, timedelta

import pytest
from ddf import G
from django.urls import reverse

from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission
from apigateway.core.models import Gateway, Resource
from apigateway.tests.acceptance.helpers import data

from .http_helpers import APPLICANT, REQUESTER, app_grants, resource_request


@pytest.mark.acceptance("permission.partial-approval-is-visible-to-owner")
def test_only_approved_resources_reach_the_workbench_and_grants(
    settings, app_client, user_client, gateway_admin_client, fake_gateway, fake_resource1, fake_resource2
):
    settings.ENABLE_ITSM4_PERMISSION_APPLY = False
    requester = app_client(REQUESTER)
    owner = user_client(APPLICANT)
    admin = gateway_admin_client(fake_gateway)
    gateway = {"gateway_id": fake_gateway.id}
    pending = reverse("permissions.app-permission-apply", kwargs=gateway)
    applied = reverse("workbench.permissions.gateway.applied")
    approval = reverse("permissions.app-permission-apply.approval", kwargs=gateway)
    rejected = resource_request(app_client(REQUESTER, username=APPLICANT), fake_gateway, fake_resource1)
    assert rejected.status_code == 403, rejected.content
    assert rejected.json()["error"]["code"] == "NO_PERMISSION"
    assert data(admin.get(pending))["results"] == []
    assert data(owner.get(applied))["results"] == []

    record_id = data(resource_request(requester, fake_gateway, fake_resource1, fake_resource2))["record_id"]
    (application,) = data(admin.get(pending))["results"]
    (before,) = data(owner.get(applied))["results"]
    assert before["id"] == record_id
    assert {r["id"] for r in before["resources"]} == {fake_resource1.id, fake_resource2.id}
    assert app_grants(requester) == []

    decision = {
        "ids": [application["id"]],
        "status": "partial_approved",
        "part_resource_ids": {str(application["id"]): [fake_resource1.id]},
        "comment": "Only the first resource",
    }
    response = admin.post(approval, json=decision)
    assert response.status_code == 201, response.content
    assert data(admin.get(pending))["results"] == []
    history = reverse("permissions.app-permission-records.detail", kwargs={**gateway, "id": record_id})
    record = data(admin.get(history))
    assert record["status"] == "partial_approved"
    assert {r["name"]: r["apply_status"] for r in record["handled_resources"]} == {
        fake_resource1.name: "approved",
        fake_resource2.name: "rejected",
    }
    (after,) = data(owner.get(applied))["results"]
    assert (after["id"], after["status"]) == (record_id, "partial_approved")
    assert [r["id"] for r in after["resources"]] == [fake_resource1.id]
    grants = app_grants(requester)
    assert [g["resource_name"] for g in grants] == [fake_resource1.name]

    # A stale approval from an already open tab cannot grant the second resource.
    replay = admin.post(approval, json={"ids": decision["ids"], "status": "approved", "comment": "Approve both"})
    assert replay.status_code == 201, replay.content
    assert data(admin.get(history)) == record
    assert app_grants(requester) == grants


@pytest.mark.acceptance("permission.renew-and-revoke-only-selected-resource")
def test_renew_and_revoke_keep_other_grants(
    app_client, gateway_admin_client, fake_gateway, fake_resource1, fake_resource2
):
    admin = gateway_admin_client(fake_gateway)
    requester = app_client(REQUESTER)
    other = app_client("control-app")
    platform = app_client("developer-center")
    other_gateway = G(Gateway, name="other-orders", status=1)
    foreign_resource = G(Resource, gateway=other_gateway, name="foreign-orders")
    for resource, app in [
        (fake_resource1, REQUESTER),
        (fake_resource2, REQUESTER),
        (fake_resource1, "control-app"),
        (foreign_resource, REQUESTER),
    ]:
        AppResourcePermission.objects.create(
            gateway=resource.gateway, resource_id=resource.id, bk_app_code=app, grant_type="initialize"
        )
    AppGatewayPermission.objects.create(bk_app_code=REQUESTER, gateway=fake_gateway)
    builtin = AppResourcePermission.objects.create(
        gateway=fake_gateway, resource_id=fake_resource1.id, bk_app_code="public", grant_type="oauth2_builtin"
    )
    public = app_client("public")

    def resources():
        return {grant["resource_name"]: grant for grant in app_grants(requester)}

    before = resources()
    assert set(before) == {fake_resource1.name, fake_resource2.name, foreign_resource.name}
    other_grants = app_grants(other)
    gateway_grants = app_grants(requester, "gateway")
    builtin_grants = app_grants(public)
    assert len(other_grants) == len(gateway_grants) == len(builtin_grants) == 1
    renew = platform.post(
        reverse("openapi.v2.inner.permission.renew"),
        json={
            "target_app_code": REQUESTER,
            "resource_ids": [fake_resource1.id],
            "expire_days": 180,
        },
    )
    assert renew.status_code == 204, renew.content
    prior = before[fake_resource1.name]
    updated = resources()
    renewed = updated[fake_resource1.name]
    assert (renewed["id"], renewed["grant_type"]) == (prior["id"], "renew")
    assert datetime.fromisoformat(renewed["expires"]) == datetime.fromisoformat(prior["expires"]) + timedelta(days=180)
    assert updated == {**before, fake_resource1.name: renewed}

    url = reverse("permissions.app-permissions.batch_destroy", kwargs={"gateway_id": fake_gateway.id})
    forbidden = admin.request("DELETE", url, json={"resource_dimension_ids": [renewed["id"], builtin.id]})
    assert forbidden.status_code == 400, forbidden.content
    assert forbidden.json()["error"]["code"] == "INVALID_ARGUMENT"
    assert resources() == updated
    assert app_grants(public) == builtin_grants

    # Foreign IDs are ignored by the gateway-scoped queryset, unlike protected grants.
    revoke = admin.request(
        "DELETE",
        url,
        json={
            "resource_dimension_ids": [renewed["id"], before[foreign_resource.name]["id"]],
        },
    )
    assert revoke.status_code == 204, revoke.content
    assert resources() == {name: grant for name, grant in before.items() if name != fake_resource1.name}
    assert app_grants(requester, "gateway") == gateway_grants
    assert app_grants(other) == other_grants
