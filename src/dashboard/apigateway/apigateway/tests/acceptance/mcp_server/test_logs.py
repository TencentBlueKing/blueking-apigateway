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
import csv
from io import StringIO

import pytest
from django.urls import reverse


@pytest.mark.acceptance("mcp-server.log-status-during-rollout")
def test_status_in_list_and_export_during_rollout(fake_gateway, gateway_admin_client, mocker):
    # 模拟同一时间段内的新旧 HTTP 日志与 MCP 协议层日志
    sources = [
        {"__ext_json": {"method": "GET", "status": "405"}},
        {"method": "GET", "status": "failed", "http_status": 405},
        {"mcp_method": "tools/call", "status": "failed"},
    ]
    hits = [{"_source": {"gateway_id": fake_gateway.id, **source}, "sort": [1700000000000]} for source in sources]
    mocker.patch(
        "apigateway.components.bklog.do_legacy_blueking_http_request",
        return_value={"hits": {"total": len(hits), "hits": hits}},
    )
    admin = gateway_admin_client(fake_gateway)
    kwargs = {"gateway_id": fake_gateway.id}
    params = {"status": "failed", "time_start": 1699999900, "time_end": 1700000100}
    response = admin.get(reverse("mcp_server_log.logs", kwargs=kwargs), params=params)
    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert "http_status" in [field["field"] for field in data["fields"]]
    assert [(row["status"], row["http_status"]) for row in data["results"]] == [
        ("failed", 405),
        ("failed", 405),
        ("failed", None),
    ]

    export = admin.get(reverse("mcp_server_log.export", kwargs=kwargs), params=params)
    assert export.status_code == 200, export.content
    rows = csv.DictReader(StringIO(export.content.decode("utf-8-sig")))
    assert [(row["status"], row["http_status"]) for row in rows] == [
        ("failed", "405"),
        ("failed", "405"),
        ("failed", ""),
    ]
