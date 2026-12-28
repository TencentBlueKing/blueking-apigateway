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
from copy import deepcopy

import pytest
from django.contrib.auth.models import AnonymousUser
from django_dynamic_fixture import G

from apigateway.account.middlewares import ApiGatewayJWTUserMiddleware
from apigateway.biz.gateway import replace_gateway_administrators
from apigateway.core.models import Gateway


@pytest.mark.parametrize(
    ("fields", "code", "result"),
    [
        ({"status": "405"}, 405, "failed"),
        ({"status": "failed", "http_status": "405"}, 405, "failed"),
        ({"status": "success", "http_status": 200}, 200, "success"),
    ],
)
def test_http_chain_keeps_numeric_status(request_view, mocker, fake_gateway, fields, code, result):
    source = {"gateway_id": fake_gateway.id, "request_id": "entry-id", "__ext_json": {"method": "GET", **fields}}
    es = mocker.patch("apigateway.biz.mcp_server_log.chain_search.BKLogESClient").return_value
    es.execute_search.return_value = {"hits": {"hits": [{"_source": source, "sort": [1700000000000]}]}}
    mocker.patch("apigateway.biz.mcp_server_log.chain_search.search_gateway_log", return_value=None)
    params = {"gateway_id": fake_gateway.id, "request_id": "entry-id"}

    chain = request_view("GET", "mcp_server_log.logs.chain", path_params=params, gateway=fake_gateway)
    assert chain.status_code == 200
    data = chain.json()["data"]
    assert data["status"] == result
    assert data["spans"][0]["status"] == data["spans"][0]["detail"]["status"] == code
    assert "http_status" in es.execute_search.call_args.args[0]["_source"]

    detail = request_view("GET", "mcp_server_log.logs.detail", path_params=params, gateway=fake_gateway)
    assert detail.status_code == 200
    assert detail.json()["data"]["results"][0]["status"] == code


@pytest.fixture
def chain_logs(mocker, fake_gateway):
    logs = [
        {
            "gateway_id": fake_gateway.id,
            "request_id": "entry-gateway-id",
            "x_request_id": "trace-id",
            "upstream_request_id": "tool-gateway-id",
            "mcp_server_name": "example-server",
            "mcp_method": "tools/call",
            "tool_name": "example-tool",
            "latency": "10ms",
        }
    ]
    mocker.patch("apigateway.biz.mcp_server_log.chain_search.BKLogESClient")
    mocker.patch(
        "apigateway.biz.mcp_server_log.chain_search.search_all_layers",
        side_effect=lambda client, time_field, **ids: deepcopy(
            [log for log in logs if all(log.get(field) == value for field, value in ids.items() if value is not None)]
        ),
    )
    mocker.patch(
        "apigateway.biz.mcp_server_log.chain_search.search_by_upstream_request_id",
        side_effect=lambda client, time_field, request_id, gateway_id=None: deepcopy(
            [
                log
                for log in logs
                if log["upstream_request_id"] == request_id and gateway_id in (None, log["gateway_id"])
            ]
        ),
    )
    return mocker.patch("apigateway.biz.mcp_server_log.chain_search.search_gateway_log", return_value=None)


@pytest.mark.parametrize(
    "view_name",
    ["mcp_server_log.logs.query", "mcp_server_log.logs.query.summary", "mcp_server_log.logs.query.chain"],
)
@pytest.mark.parametrize(
    "request_id, expected_count",
    [("entry-gateway-id", 1), ("tool-gateway-id", 1), ("trace-id", 0), ("missing-id", 0)],
)
def test_toolbox_queries_only_gateway_request_ids(request_view, chain_logs, view_name, request_id, expected_count):
    response = request_view("GET", view_name, path_params={"request_id": request_id})

    assert response.status_code == 200
    data = response.json()["data"]
    if view_name == "mcp_server_log.logs.query":
        assert data["count"] == len(data["results"]) == expected_count
        if expected_count:
            assert data["results"][0]["x_request_id"] == "trace-id"
    else:
        assert data["span_count"] == expected_count
        assert data["x_request_id"] == ("trace-id" if expected_count else "")


@pytest.mark.parametrize("view_name", ["mcp_server_log.logs.detail", "mcp_server_log.logs.chain"])
def test_management_keeps_trace_id_fallback(request_view, fake_gateway, chain_logs, view_name):
    response = request_view(
        "GET", view_name, path_params={"gateway_id": fake_gateway.id, "request_id": "trace-id"}, gateway=fake_gateway
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data.get("count", data.get("span_count")) == 1
    if "results" in data:
        assert data["results"][0]["x_request_id"] == "trace-id"
    else:
        assert data["x_request_id"] == "trace-id"


@pytest.mark.parametrize(
    ("view_name", "id_field", "request_id", "count_field"),
    [
        ("mcp_server_log.logs.detail", "request_id", "entry-gateway-id", "count"),
        ("mcp_server_log.logs.chain", "request_id", "trace-id", "span_count"),
        ("mcp_server_log.logs.trace", "x_request_id", "trace-id", "count"),
        ("mcp_server_log.logs.trace", "x_request_id", "tool-gateway-id", "count"),
    ],
)
def test_management_hides_logs_without_matching_gateway(
    request_view, chain_logs, view_name, id_field, request_id, count_field
):
    other_gateway = G(Gateway)
    replace_gateway_administrators(other_gateway, ["admin"], "admin")
    chain_logs.return_value = {"request_id": "tool-gateway-id"}

    response = request_view("GET", view_name, path_params={"gateway_id": other_gateway.id, id_field: request_id})

    assert response.status_code == 200
    assert response.json()["data"][count_field] == 0
    chain_logs.assert_not_called()


@pytest.mark.parametrize(
    "view_name",
    ["mcp_server_log.logs.query", "mcp_server_log.logs.query.summary", "mcp_server_log.logs.query.chain"],
)
def test_toolbox_keeps_cross_tenant_chain(
    request_view, fake_gateway, chain_logs, settings, django_user_model, view_name
):
    settings.ENABLE_MULTI_TENANT_MODE = True
    fake_gateway.tenant_mode = "single"
    fake_gateway.tenant_id = "server-tenant"
    fake_gateway.save()
    user = django_user_model(username="viewer")
    user.tenant_id = "viewer-tenant"
    chain_logs.side_effect = lambda request_id, gateway_type: {
        "request_id": request_id,
        "layer": "gateway",
        "service": gateway_type,
        "request_duration": 400 if gateway_type == "upstream" else 20,
    }

    response = request_view("GET", view_name, path_params={"request_id": "tool-gateway-id"}, user=user)
    assert response.status_code == 200
    data = response.json()["data"]
    if "results" in data:
        assert {log["layer"] for log in data["results"]} == {"mcp", "gateway_upstream", "gateway_downstream"}
    else:
        assert data["span_count"] == 1
        assert data["total_latency_ms"] == 400
        if "downstream_gateway_log" in data:
            assert data["upstream_gateway_log"]["request_id"] == "entry-gateway-id"
            assert data["downstream_gateway_log"]["request_id"] == "tool-gateway-id"


def test_gateway_chain_keeps_both_related_gateway_logs(request_view, fake_gateway, chain_logs):
    chain_logs.side_effect = lambda request_id, gateway_type: {
        "request_id": request_id,
        "layer": "gateway",
        "service": gateway_type,
    }

    response = request_view(
        "GET",
        "mcp_server_log.logs.chain",
        path_params={"gateway_id": fake_gateway.id, "request_id": "tool-gateway-id"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["span_count"] == 1
    assert data["upstream_gateway_log"]["request_id"] == "entry-gateway-id"
    assert data["downstream_gateway_log"]["request_id"] == "tool-gateway-id"


@pytest.mark.parametrize(
    "view_name",
    ["mcp_server_log.logs.query", "mcp_server_log.logs.query.summary", "mcp_server_log.logs.query.chain"],
)
@pytest.mark.parametrize(
    ("user", "status_code"),
    [(AnonymousUser(), 401), (ApiGatewayJWTUserMiddleware.User("", True, True), 403)],
)
def test_toolbox_requires_dashboard_login(request_view, view_name, user, status_code):
    response = request_view("GET", view_name, path_params={"request_id": "entry-gateway-id"}, user=user)
    assert response.status_code == status_code
