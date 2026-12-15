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
from unittest.mock import call

import pytest

from apigateway.biz.mcp_server_log.chain_query import search_chain_by_any_id
from apigateway.biz.mcp_server_log.chain_search import MCPServerLogChainSearchClient
from apigateway.biz.mcp_server_log.gateway_log import search_gateway_log
from apigateway.biz.mcp_server_log.log_search import MCPServerLogSearchClient


def test_search_chain_by_any_id_tries_id_fallbacks(mocker):
    request_client = mocker.MagicMock()
    request_client.search_chain.return_value = {"spans": []}
    x_request_client = mocker.MagicMock()
    x_request_client.search_chain_by_x_request_id.return_value = {"spans": []}
    upstream_client = mocker.MagicMock()
    upstream_client.search_chain_by_upstream_request_id.return_value = {"spans": [{"id": "span"}]}
    client_class = mocker.patch(
        "apigateway.biz.mcp_server_log.chain_query.MCPServerLogChainSearchClient",
        side_effect=[request_client, x_request_client, upstream_client],
    )

    result = search_chain_by_any_id("request-id")

    assert result["spans"]
    assert client_class.call_args_list == [
        call(request_id="request-id", gateway_id=None),
        call(x_request_id="request-id", gateway_id=None),
        call(upstream_request_id="request-id", gateway_id=None),
    ]


def test_search_gateway_log_queries_by_request_id(mocker):
    log_client = mocker.patch("apigateway.biz.mcp_server_log.gateway_log.LogSearchClient")
    log_client.return_value.search_logs.return_value = (0, [])

    search_gateway_log("request-id")

    log_client.assert_called_once_with(
        request_id="request-id",
        time_range=7 * 24 * 60 * 60,
    )


def test_upstream_request_fallback_queries_gateway_log_when_mcp_log_missing(mocker):
    mocker.patch("apigateway.biz.mcp_server_log.chain_search.BKLogESClient")
    mocker.patch(
        "apigateway.biz.mcp_server_log.chain_search.search_by_upstream_request_id",
        return_value=[],
    )
    search_gateway = mocker.patch(
        "apigateway.biz.mcp_server_log.chain_search.search_gateway_log",
        return_value={"request_id": "request-id"},
    )
    client = MCPServerLogChainSearchClient(upstream_request_id="request-id")

    result = client.search_chain_by_upstream_request_id()

    assert result["downstream_gateway_log"] == {"request_id": "request-id"}
    search_gateway.assert_called_once_with("request-id", gateway_type="downstream")


def test_log_search_reuses_gateway_filter_helper(mocker):
    mocker.patch("apigateway.biz.mcp_server_log.log_search.BKLogESClient")

    query = json.dumps(MCPServerLogSearchClient(gateway_id=123)._build_base_search().to_dict())
    assert '"gateway_id": 123' in query
    assert '"__ext_json.gateway_id": "123"' in query


@pytest.mark.django_db
@pytest.mark.parametrize("action, key", [("detail", "request_id"), ("trace", "x_request_id"), ("chain", "request_id")])
def test_gateway_chain_scope(mocker, request_view, fake_gateway, action, key):
    search = mocker.patch("apigateway.service.es.BKLogESClient.execute_search", return_value={"hits": {"hits": []}})
    linked = mocker.patch("apigateway.biz.mcp_server_log.chain_search.search_gateway_log", return_value=None)
    response = request_view(
        "GET",
        f"mcp_server_log.logs.{action}",
        path_params={"gateway_id": fake_gateway.id, key: "rid"},
        gateway=fake_gateway,
    )
    assert response.status_code == 200
    assert search.call_count == 3
    for query in search.call_args_list:
        assert f'"gateway_id": {fake_gateway.id}' in json.dumps(query.args[0]["query"])
    linked.assert_not_called()


def test_scoped_chain_preserves_linked_gateways(mocker):
    source = {
        "mcp_method": "tools/call",
        "request_id": "entry",
        "upstream_request_id": "downstream",
        "__ext_json": {"gateway_id": "42"},
    }
    hits = [{"_source": dict(source, gateway_id=99, upstream_request_id="unrelated")}, {"_source": source}]
    mocker.patch("apigateway.service.es.BKLogESClient.execute_search", return_value={"hits": {"hits": hits}})
    mocker.patch(
        "apigateway.biz.mcp_server_log.chain_search.search_gateway_log",
        side_effect=lambda request_id, gateway_type: {"request_id": request_id, "gateway_id": 123},
    )

    chain = search_chain_by_any_id("entry", gateway_id=42)

    assert len(chain["spans"]) == 1
    assert chain["upstream_gateway_log"]["request_id"] == "entry"
    assert chain["downstream_gateway_log"]["request_id"] == "downstream"


def test_scoped_chain_keeps_matched_span_when_second_lookup_is_empty(mocker):
    source = {"mcp_method": "tools/call", "request_id": "entry", "upstream_request_id": "downstream", "gateway_id": 42}
    search = mocker.patch(
        "apigateway.service.es.BKLogESClient.execute_search",
        side_effect=[{"hits": {"hits": [{"_source": source}]}}, {"hits": {"hits": []}}],
    )
    mocker.patch(
        "apigateway.biz.mcp_server_log.chain_search.search_gateway_log", return_value={"request_id": "downstream"}
    )
    client = MCPServerLogChainSearchClient(upstream_request_id="downstream", gateway_id=42)

    chain = client.search_chain_by_upstream_request_id()

    assert len(chain["spans"]) == 1
    assert chain["downstream_gateway_log"]["request_id"] == "downstream"
    assert '"gateway_id": 42' in json.dumps(search.call_args.args[0]["query"])
