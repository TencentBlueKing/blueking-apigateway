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

import fakeredis
import pytest
from django.urls import reverse

from apigateway.apps.permission.constants import GATEWAY_BACKFILL_TASK_NAME, MCP_BACKFILL_TASK_NAME
from apigateway.tests.acceptance.helpers import data

from .http_helpers import (
    APPLICANT,
    REQUESTER,
    app_grants,
    mcp_grants,
    mcp_request,
    mcp_resource_grants,
    record_detail,
    record_url,
    resource_request,
)

BACKFILL_TASKS = (GATEWAY_BACKFILL_TASK_NAME, MCP_BACKFILL_TASK_NAME)


def _check_ticket(calls, record_id, kind, auto_approve, tenant_id):
    (creation,) = calls
    sent = json.loads(creation.request.body)
    form = sent["form_data"]
    assert (form["apply_record_id"], form["grant_dimension"]) == (record_id, kind)
    if auto_approve:
        assert creation.request.headers["X-Bk-Tenant-Id"] == tenant_id
        assert form["instance_approvers"] == [APPLICANT]
        assert form["ticket__title"].startswith("【免审批】")
    return sent


def _acknowledge_callback(itsm, url, body):
    response = itsm.post(url, json=body)
    assert response.status_code == 200, response.content
    assert response.json()["result"] is True


def _assert_approval_grants(issued, projected, kind, resource, server):
    (grant,) = issued
    if kind == "resource":
        assert grant["resource_name"] == resource.name
    else:
        assert grant["mcp_server"]["id"] == server.id
        assert [(item["resource_name"], item["grant_type"]) for item in projected] == [(resource.name, "sync")]


@pytest.mark.acceptance("permission.itsm-validates-and-applies-callback-once")
@pytest.mark.parametrize(("kind", "auto_approve"), [("resource", False), ("mcp_server", False), ("mcp_server", True)])
@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_itsm_callback_validates_ticket_and_ignores_duplicates(
    app_client,
    itsm_transport,
    fake_gateway,
    fake_resource1,
    permission_server,
    broker_sends,
    mocker,
    kind,
    auto_approve,
    decision,
):
    # Redis only carries the external cancellation marker; no cancellation is in progress.
    mocker.patch.dict("apigateway.utils.redis_utils.REDIS_CLIENTS", {"default": fakeredis.FakeRedis()})
    requester = app_client(REQUESTER)
    itsm = app_client("acceptance-itsm")
    platform = app_client("developer-center")
    calls, enqueue_tickets = itsm_transport
    enqueue_tickets("acceptance-ticket")
    if kind == "resource":
        record_id = data(resource_request(requester, fake_gateway, fake_resource1))["record_id"]
        expected_task = GATEWAY_BACKFILL_TASK_NAME
        expected_kwargs = {"grant_dimension": kind, "record_id": record_id}
    else:
        permission_server.permission_auto_approve_enabled = auto_approve
        permission_server.save(update_fields=["permission_auto_approve_enabled"])
        record_id = data(mcp_request(requester, permission_server))[0]["record_id"]
        expected_task = MCP_BACKFILL_TASK_NAME
        expected_kwargs = {"apply_id": record_id}

    def grants():
        if kind == "resource":
            return app_grants(requester), []
        return mcp_grants(requester), mcp_resource_grants(platform, permission_server)

    sent = _check_ticket(calls, record_id, kind, auto_approve, fake_gateway.tenant_id)
    url = reverse("openapi.v2.inner.itsm.callback")
    ticket = {"id": "acceptance-ticket", "approve_result": decision == "approved", "form_data": sent["form_data"]}
    body = {"ticket": ticket, "callback_token": sent["callback_token"]}

    before = record_detail(platform, kind, record_id)
    assert before["apply_status"] == "pending"
    assert before["itsm_ticket_id"] == ticket["id"]
    assert grants() == ([], [])
    for client, invalid in (
        (requester, body),
        (itsm, {**body, "callback_token": "incorrect-token"}),
        (itsm, {**body, "ticket": {**ticket, "id": "wrong-ticket"}}),
    ):
        rejected = client.post(url, json=invalid)
        assert rejected.status_code == 400, rejected.content
        assert rejected.json()["error"]["code"] == "INVALID_ARGUMENT"
        assert record_detail(platform, kind, record_id) == before
        assert grants() == ([], [])
        assert broker_sends(*BACKFILL_TASKS) == []

    _acknowledge_callback(itsm, url, body)
    after = record_detail(platform, kind, record_id)
    assert after["apply_status"] == decision
    issued, projected = grants()
    if decision == "approved":
        _assert_approval_grants(issued, projected, kind, fake_resource1, permission_server)
    else:
        assert (issued, projected) == ([], [])
    expected_backfills = [(expected_task, (), {**expected_kwargs, "ticket_id": ticket["id"]})]
    assert broker_sends(*BACKFILL_TASKS) == expected_backfills

    conflicting = {**body, "ticket": {**ticket, "approve_result": not ticket["approve_result"]}}
    for replay in (body, conflicting):
        _acknowledge_callback(itsm, url, replay)
        assert broker_sends(*BACKFILL_TASKS) == expected_backfills
        assert record_detail(platform, kind, record_id) == after
        assert grants() == (issued, projected)


@pytest.mark.acceptance("permission.unknown-itsm-ticket-creates-no-history")
def test_unknown_callback_acknowledged_without_record(app_client, itsm_transport, broker_sends):
    itsm = app_client("acceptance-itsm")
    platform = app_client("developer-center")
    requester = app_client(REQUESTER)
    history = record_url("resource", "apply-records")
    params = {"target_app_code": REQUESTER}
    assert data(platform.get(history, params=params))["count"] == 0
    unknown_id = 2147483647
    response = itsm.post(
        reverse("openapi.v2.inner.itsm.callback"),
        json={
            "ticket": {
                "id": "unknown",
                "approve_result": True,
                "form_data": {"grant_dimension": "resource", "apply_record_id": unknown_id},
            },
            "callback_token": "unknown-token",
        },
    )
    assert response.status_code == 200, response.content
    assert response.json()["result"] is True
    missing = platform.get(record_url("resource", "apply-record-detail", record_id=unknown_id), params=params)
    assert missing.status_code == 404, missing.content
    assert data(platform.get(history, params=params))["count"] == 0
    assert app_grants(requester) == []
    calls, _ = itsm_transport
    assert not calls
    assert broker_sends(*BACKFILL_TASKS) == []
