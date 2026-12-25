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
import fakeredis
import pytest
from django.urls import reverse

from .http_helpers import (
    REQUESTER,
    app_grants,
    data,
    mcp_grants,
    mcp_request,
    record_detail,
    record_url,
    resource_request,
)


@pytest.mark.acceptance("permission.itsm-validates-and-applies-callback-once")
@pytest.mark.parametrize("kind", ["resource", "mcp_server"])
@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_itsm_callback_validates_ticket_and_ignores_duplicates(
    app_client, ticket_api, fake_gateway, fake_resource1, permission_server, mocker, kind, decision
):
    # Redis only carries the external cancellation marker; no cancellation is in progress.
    mocker.patch.dict("apigateway.utils.redis_utils.REDIS_CLIENTS", {"default": fakeredis.FakeRedis()})
    requester = app_client(REQUESTER)
    itsm = app_client("acceptance-itsm")
    platform = app_client("developer-center")
    if kind == "resource":
        record_id = data(resource_request(requester, fake_gateway, fake_resource1))["record_id"]
        grants = app_grants
    else:
        record_id = data(mcp_request(requester, permission_server))[0]["record_id"]
        grants = mcp_grants

    ticket_api.assert_called_once()
    _, path, sent = ticket_api.call_args.args
    assert path == "/api/v1/ticket/create/"
    form = sent["form_data"]
    assert (form["apply_record_id"], form["grant_dimension"]) == (record_id, kind)
    url = reverse("openapi.v2.inner.itsm.callback")
    ticket = {"id": "acceptance-ticket", "approve_result": decision == "approved", "form_data": form}
    body = {"ticket": ticket, "callback_token": sent["callback_token"]}

    before = record_detail(platform, kind, record_id)
    assert before["apply_status"] == "pending"
    assert before["itsm_ticket_id"] == ticket["id"]
    assert grants(requester) == []
    for client, invalid in (
        (requester, body),
        (itsm, {**body, "callback_token": "incorrect-token"}),
        (itsm, {**body, "ticket": {**ticket, "id": "wrong-ticket"}}),
    ):
        rejected = client.post(url, json=invalid)
        assert rejected.status_code == 400, rejected.content
        assert rejected.json()["error"]["code"] == "INVALID_ARGUMENT"
        assert record_detail(platform, kind, record_id) == before
        assert grants(requester) == []

    accepted = itsm.post(url, json=body)
    assert accepted.status_code == 200, accepted.content
    assert accepted.json()["result"] is True
    after = record_detail(platform, kind, record_id)
    assert after["apply_status"] == decision
    issued = grants(requester)
    if decision == "approved":
        (grant,) = issued
        if kind == "resource":
            assert grant["resource_name"] == fake_resource1.name
        else:
            assert grant["mcp_server"]["id"] == permission_server.id
    else:
        assert issued == []

    repeated = itsm.post(url, json=body)
    assert repeated.status_code == 200, repeated.content
    assert repeated.json()["result"] is True
    assert record_detail(platform, kind, record_id) == after
    assert grants(requester) == issued


@pytest.mark.acceptance("permission.unknown-itsm-ticket-creates-no-history")
def test_unknown_callback_acknowledged_without_record(app_client, ticket_api):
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
    ticket_api.assert_not_called()
