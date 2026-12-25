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
import csv
import json
from copy import deepcopy
from io import StringIO

import pytest

from apigateway.apis.web.mcp_server.views import GatewayMCPServerAppPermissionExportApi
from apigateway.apis.web.metrics.views import QuerySummaryExportApi
from apigateway.apis.web.permission.views import AppPermissionExportApi


@pytest.mark.django_db
@pytest.mark.parametrize("export_kind", ["access", "mcp"])
@pytest.mark.parametrize("user_agent", ["Windows", "Linux"])
def test_log_csv_download(request_view, mocker, fake_stage, export_kind, user_agent):
    text_fields = (
        ["http_path", "app_code", "error"]
        if export_kind == "access"
        else ["tool_name", "prompt_name", "params", "response", "app_code", "error"]
    )
    multiline = '中文,"引号"\r\n下一行'
    # Access logs reserialize embedded JSON before CSV escaping.
    embedded = '\n{"name": "sample"}'
    cases = [
        ("=1+1", "'=1+1"),
        (multiline, multiline),
        (embedded, embedded.strip() if export_kind == "access" else embedded),
        (None, ""),
    ]
    logs = []
    for value, _ in cases:
        log: dict[str, object] = dict.fromkeys(text_fields, value)
        log["status"] = 500
        if export_kind == "access":
            payload = json.dumps({"name": value, "password": "sample-credential"})
            log.update(
                params=payload, body=payload, response_body=payload, llm_summary={"model": "=1+1", "中文": '"\n'}
            )
        logs.append(log)
    logs.append({"status": -42, "response_size": -1.5})
    source = deepcopy(logs)
    if export_kind == "access":
        es_client = mocker.patch("apigateway.biz.access_log.log_search.BKLogESClient").return_value
        es_client.execute_search.return_value = {
            "hits": {"total": len(logs), "hits": [{"_source": log} for log in logs]}
        }
    else:
        client = mocker.patch("apigateway.apis.web.mcp_server_log.views.build_mcp_server_log_client").return_value
        client.search_logs.return_value = (len(logs), logs)

    response = request_view(
        "GET",
        "access_log.export" if export_kind == "access" else "mcp_server_log.export",
        path_params={"gateway_id": fake_stage.gateway.id},
        gateway=fake_stage.gateway,
        data={"stage_id": fake_stage.id, "time_start": 1720606081, "time_end": 1721210881},
        headers={"User-Agent": user_agent},
    )

    assert response.status_code == 200
    assert response.charset == ("utf-8-sig" if user_agent == "Windows" else "utf-8")
    rows = list(csv.DictReader(StringIO(b"".join(response.streaming_content).decode(response.charset))))
    assert len(rows) == len(source)
    for row, original, (value, expected) in zip(rows[:-1], source[:-1], cases, strict=True):
        for field in text_fields:
            assert row[field] == expected
        assert row["status"] == "500"
        if export_kind == "access":
            assert json.loads(row["llm_summary"]) == original["llm_summary"]
            payload_name = expected if value == embedded else value
            for field in ("params", "body", "response_body"):
                assert json.loads(row[field]) == {"name": payload_name, "password": "***"}
    assert rows[-1]["status"] == "-42"
    if export_kind == "access":
        assert rows[-1]["response_size"] == "-1.5"
    assert logs == source


@pytest.mark.django_db
@pytest.mark.parametrize("value", ["=1+1", "+1", "-1", "@sample"])
@pytest.mark.parametrize("export_kind", ["metrics", "permissions", "mcp_permissions"])
def test_other_csv_exports(value, export_kind):
    if export_kind == "metrics":
        data = [{"stage_name": value, "resource_path": value, "bk_app_code": value, "total_count": -42}]
        content = QuerySummaryExportApi()._get_csv_content("gateway", 1, 2, data)
        fields = ["环境", "资源路径", "蓝鲸应用"]
    elif export_kind == "permissions":
        data = [{"bk_app_code": value, "resource_name": "resource", "resource_path": value}]
        content = AppPermissionExportApi()._get_csv_content(data)
        fields = ["蓝鲸应用ID", "请求路径"]
    else:
        data = [
            {
                "mcp_server": {"name": "server"},
                "bk_app_code": value,
                "applied_by": value,
                "handled_by": value,
                "effective_time": "永久",
                "grant_type": "grant",
            }
        ]
        content = GatewayMCPServerAppPermissionExportApi()._get_csv_content(data)
        fields = ["蓝鲸应用ID", "申请人", "审批人/授权人"]
    rows = list(csv.DictReader(StringIO(content)))
    assert len(rows) == 1
    for field in fields:
        assert rows[0][field] == "'" + value
    if export_kind == "metrics":
        assert rows[0]["请求总数"] == "-42"
