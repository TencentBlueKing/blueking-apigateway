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
import json

import pytest
from ddf import G
from django.urls import reverse

from apigateway.apps.mcp_server.models import MCPServer
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.core.models import Gateway, Stage
from apigateway.tests.acceptance.helpers import data

from .http_helpers import REQUESTER, mcp_grants, mcp_request, mcp_resource_grants


@pytest.mark.acceptance("permission.mcp-decision-and-reapplication")
@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_mcp_authorization_matches_the_decision(
    settings, app_client, gateway_admin_client, permission_server, fake_resource1, decision
):
    settings.ENABLE_ITSM4_PERMISSION_APPLY = False
    requester = app_client(REQUESTER)
    platform = app_client("developer-center")
    admin = gateway_admin_client(permission_server.gateway)
    scope = {"gateway_id": permission_server.gateway_id, "mcp_server_id": permission_server.id}
    lookup = reverse("openapi.v2.open.mcp_server.app.permissions.apply-records.lookup")
    by_server = reverse("openapi.v2.open.mcp_server.permissions.list", kwargs={"mcp_server_id": permission_server.id})

    def record_status(record_id):
        (record,) = data(requester.get(lookup, params={"bk_app_code": REQUESTER, "ids": record_id}))
        assert (record["id"], record["mcp_server"]["id"]) == (record_id, permission_server.id)
        return record["status"]

    def permissions():
        by_app = mcp_grants(requester)
        assert data(requester.get(by_server))["results"] == by_app
        return by_app

    (submitted,) = data(mcp_request(requester, permission_server))
    record_id = submitted["record_id"]
    assert record_status(record_id) == "pending"
    duplicate = mcp_request(requester, permission_server)
    assert duplicate.status_code == 409, duplicate.content
    assert duplicate.json()["error"]["code"] == "CONFLICT"
    assert permissions() == []
    assert mcp_resource_grants(platform, permission_server) == []

    approval = reverse("mcp_server.app-permission-apply.update_status", kwargs={**scope, "id": record_id})
    response = admin.put(approval, json={"status": decision, "comment": "Reviewed"})
    assert response.status_code == 204, response.content
    assert record_status(record_id) == decision
    if decision == "approved":
        (grant,) = permissions()
        assert (grant["bk_app_code"], grant["mcp_server"]["id"], grant["grant_type"]) == (
            REQUESTER,
            permission_server.id,
            "apply",
        )
        assert [
            (item["resource_name"], item["grant_type"]) for item in mcp_resource_grants(platform, permission_server)
        ] == [
            (fake_resource1.name, "sync"),
        ]
        revoked = admin.delete(reverse("mcp_server.app-permission.destroy", kwargs={**scope, "id": grant["id"]}))
        assert revoked.status_code == 204, revoked.content
    assert permissions() == []
    assert mcp_resource_grants(platform, permission_server) == []
    (new_record,) = data(mcp_request(requester, permission_server))
    assert new_record["record_id"] != record_id
    assert record_status(new_record["record_id"]) == "pending"
    assert permissions() == []
    assert mcp_resource_grants(platform, permission_server) == []


@pytest.mark.acceptance("permission.mcp-batch-checks-all-tenants-before-ticket-creation")
def test_mcp_tenant_checks_are_atomic(app_client, permission_server, itsm_transport, settings, mocker):
    settings.ENABLE_MULTI_TENANT_MODE = True
    # A caller in the gateway tenant sees both servers while the target application
    # belongs to another tenant and may only apply to the global gateway.
    platform = app_client("developer-center", tenant_id=permission_server.gateway.tenant_id)
    global_gateway = G(Gateway, name="global-orders", tenant_mode="global", tenant_id="", status=1, is_public=True)
    G(GatewayMember, gateway=global_gateway, username="global-admin", role=GatewayRoleEnum.ADMINISTRATOR.value)
    stage = G(Stage, gateway=global_gateway, name="prod", status=1)
    shared = G(MCPServer, gateway=global_gateway, stage=stage, status=1, is_public=True, name="shared-orders")
    stopped = G(MCPServer, gateway=global_gateway, stage=stage, status=0, is_public=True, name="stopped-orders")

    def app_info(app_code):
        if app_code == REQUESTER:
            return {"bk_tenant": {"mode": "single", "id": "other-tenant"}}
        assert app_code == "global-app"
        return {"bk_tenant": {"mode": "global", "id": ""}}

    mocker.patch("apigateway.components.bkauth.get_app_info", side_effect=app_info)

    def records():
        url = reverse("openapi.v2.open.mcp_server.app.permissions.apply-records.list")
        return data(platform.get(url, params={"bk_app_code": REQUESTER}))["results"]

    calls, enqueue_tickets = itsm_transport
    for invalid, status, code in [(permission_server, 403, "NO_PERMISSION"), (stopped, 404, "NOT_FOUND")]:
        rejected = mcp_request(platform, shared, invalid)
        assert rejected.status_code == status, rejected.content
        assert rejected.json()["error"]["code"] == code
        assert records() == []
        assert mcp_grants(platform) == []
        assert not calls

    enqueue_tickets("shared-ticket", "local-ticket")
    (submitted,) = data(mcp_request(platform, shared))
    assert submitted["itsm_ticket_id"] == "shared-ticket"
    (pending,) = records()
    assert pending["id"] == submitted["record_id"]
    assert pending["status"] == "pending"
    assert pending["mcp_server"]["id"] == shared.id
    (allowed,) = data(mcp_request(platform, permission_server, app_code="global-app"))
    assert allowed["mcp_server_id"] == permission_server.id
    assert allowed["itsm_ticket_id"] == "local-ticket"
    assert [
        (json.loads(call.request.body)["form_data"]["bk_app_code"], call.request.headers["X-Bk-Tenant-Id"])
        for call in calls
    ] == [
        (REQUESTER, "system"),
        ("global-app", permission_server.gateway.tenant_id),
    ]


@pytest.mark.acceptance("permission.mcp-auto-approval-grants-tools-without-a-reviewer")
def test_mcp_auto_approval_grants_server_and_tools(
    settings, app_client, gateway_admin_client, permission_server, fake_resource1
):
    settings.ENABLE_ITSM4_PERMISSION_APPLY = False
    admin = gateway_admin_client(permission_server.gateway)
    requester = app_client(REQUESTER)
    platform = app_client("developer-center")
    url = reverse(
        "mcp_server.retrieve_update_destroy",
        kwargs={"gateway_id": permission_server.gateway_id, "mcp_server_id": permission_server.id},
    )

    def toggle(enabled):
        response = admin.patch(url, json={"permission_auto_approve_enabled": enabled})
        assert response.status_code == 204, response.content
        assert data(admin.get(url))["permission_auto_approve_enabled"] is enabled

    assert data(admin.get(url))["permission_auto_approve_enabled"] is False
    toggle(True)
    (submitted,) = data(mcp_request(requester, permission_server))
    lookup = reverse("openapi.v2.open.mcp_server.app.permissions.apply-records.lookup")
    (record,) = data(requester.get(lookup, params={"bk_app_code": REQUESTER, "ids": submitted["record_id"]}))
    assert (record["id"], record["status"], record["mcp_server"]["id"]) == (
        submitted["record_id"],
        "approved",
        permission_server.id,
    )
    (grant,) = mcp_grants(requester)
    assert (grant["mcp_server"]["id"], grant["grant_type"]) == (permission_server.id, "apply")
    assert [
        (item["resource_name"], item["grant_type"]) for item in mcp_resource_grants(platform, permission_server)
    ] == [(fake_resource1.name, "sync")]

    toggle(False)
    assert mcp_grants(requester) == [grant]
    second = app_client("second-app")
    (manual,) = data(mcp_request(second, permission_server, app_code="second-app"))
    (pending,) = data(second.get(lookup, params={"bk_app_code": "second-app", "ids": manual["record_id"]}))
    assert (pending["id"], pending["status"]) == (manual["record_id"], "pending")
    grants = reverse("openapi.v2.open.mcp_server.app.permissions.list")
    assert data(second.get(grants, params={"bk_app_code": "second-app"}))["results"] == []
