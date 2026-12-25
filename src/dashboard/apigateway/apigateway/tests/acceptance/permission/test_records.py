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

from apigateway.apps.mcp_server.models import MCPServer
from apigateway.tests.acceptance.helpers import data

from .http_helpers import (
    APPLICANT,
    REQUESTER,
    app_grants,
    mcp_grants,
    mcp_request,
    record_detail,
    record_url,
    resource_request,
)


@pytest.mark.acceptance("permission.owner-cancels-and-removes-only-selected-application")
@pytest.mark.parametrize("kind", ["resource", "mcp_server"])
def test_cancel_and_delete_pending_record(
    app_client, settings, fake_gateway, fake_resource1, fake_resource2, permission_server, kind
):
    settings.ENABLE_ITSM4_PERMISSION_APPLY = False
    requester = app_client(REQUESTER)
    platform = app_client("developer-center")
    if kind == "resource":
        selected = data(resource_request(requester, fake_gateway, fake_resource1))["record_id"]
        control = data(resource_request(requester, fake_gateway, fake_resource2))["record_id"]
        grants = app_grants
    else:
        other_server = G(
            MCPServer, name="control", gateway=fake_gateway, stage=permission_server.stage, is_public=True, status=1
        )
        selected = data(mcp_request(requester, permission_server))[0]["record_id"]
        control = data(mcp_request(requester, other_server))[0]["record_id"]
        grants = mcp_grants

    detail = record_url(kind, "apply-record-detail", record_id=selected)
    cancel = record_url(kind, "apply-record-cancel", record_id=selected)
    owner = {"target_app_code": REQUESTER, "operated_by": APPLICANT}
    other = {**owner, "target_app_code": "foreign-app"}

    def statuses():
        payload = data(platform.get(record_url(kind, "apply-records"), params={"target_app_code": REQUESTER}))
        rows = [item["record"] for item in payload] if kind == "mcp_server" else payload["results"]
        return {item["id"]: item["apply_status"] for item in rows}

    assert statuses() == {selected: "pending", control: "pending"}
    assert grants(requester) == []
    for response in (
        platform.get(detail, params={"target_app_code": other["target_app_code"]}),
        platform.post(cancel, json=other),
        platform.delete(detail, params=other),
    ):
        assert response.status_code == 404, response.content
        assert response.json()["error"]["code"] == "NOT_FOUND"
    blocked = platform.delete(detail, params=owner)
    assert blocked.status_code == 400, blocked.content
    assert blocked.json()["error"]["code"] == "FAILED_PRECONDITION"
    assert record_detail(platform, kind, selected)["apply_status"] == "pending"

    canceled = platform.post(cancel, json=owner)
    assert canceled.status_code == 204, canceled.content
    assert statuses() == {selected: "canceled", control: "pending"}
    assert grants(requester) == []
    repeated = platform.post(cancel, json=owner)
    assert repeated.status_code == 400, repeated.content
    assert repeated.json()["error"]["code"] == "FAILED_PRECONDITION"
    deleted = platform.delete(detail, params=owner)
    assert deleted.status_code == 204, deleted.content
    assert platform.get(detail, params={"target_app_code": REQUESTER}).status_code == 404
    assert statuses() == {control: "pending"}
    assert grants(requester) == []
