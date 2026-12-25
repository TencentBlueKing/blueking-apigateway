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
from apigateway.biz.mcp_server_log.es_query import search_all_layers, search_by_upstream_request_id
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

    result = search_chain_by_any_id("request-id", gateway_id=123)

    assert result["spans"]
    assert client_class.call_args_list == [
        call(request_id="request-id", gateway_id=123),
        call(x_request_id="request-id", gateway_id=123),
        call(upstream_request_id="request-id", gateway_id=123),
    ]


def test_search_gateway_log_queries_by_request_id(mocker):
    log_client = mocker.patch("apigateway.biz.mcp_server_log.gateway_log.LogSearchClient")
    log_client.return_value.search_logs.return_value = (0, [])

    search_gateway_log("request-id")

    log_client.assert_called_once_with(
        request_id="request-id",
        time_range=7 * 24 * 60 * 60,
    )


def test_upstream_request_fallback_requires_an_mcp_log_before_returning_gateway_logs(mocker):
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

    assert result["downstream_gateway_log"] is None
    search_gateway.assert_not_called()


def test_upstream_request_fallback_keeps_matched_mcp_log_when_chain_lookup_is_empty(mocker):
    mocker.patch("apigateway.biz.mcp_server_log.chain_search.BKLogESClient")
    mocker.patch(
        "apigateway.biz.mcp_server_log.chain_search.search_by_upstream_request_id",
        return_value=[
            {
                "request_id": "mcp-request-id",
                "upstream_request_id": "downstream-request-id",
                "mcp_method": "tools/call",
                "tool_name": "example",
                "gateway_id": 123,
            }
        ],
    )
    mocker.patch("apigateway.biz.mcp_server_log.chain_search.search_all_layers", return_value=[])
    downstream_log = {"request_id": "downstream-request-id"}
    mocker.patch("apigateway.biz.mcp_server_log.chain_search.search_gateway_log", return_value=downstream_log)
    client = MCPServerLogChainSearchClient(upstream_request_id="downstream-request-id", gateway_id=123)

    result = client.search_chain_by_upstream_request_id()

    assert [span["detail"]["request_id"] for span in result["spans"]] == ["mcp-request-id"]
    assert result["downstream_gateway_log"] == downstream_log


def test_log_search_reuses_gateway_filter_helper(mocker):
    mocker.patch("apigateway.biz.mcp_server_log.log_search.BKLogESClient")

    query = json.dumps(MCPServerLogSearchClient(gateway_id=123)._build_base_search().to_dict())
    assert '"gateway_id": 123' in query
    assert '"__ext_json.gateway_id": "123"' in query


@pytest.mark.parametrize("id_field", ["request_id", "x_request_id", "upstream_request_id"])
def test_chain_es_queries_filter_gateway_and_validate_log_ownership(mocker, id_field):
    es = mocker.Mock()
    es.execute_search.return_value = {
        "hits": {
            "hits": [
                {"_source": {"mcp_method": "tools/call", "gateway_id": 123}},
                {"_source": {"__ext_json": {"gateway_id": "123", "method": "POST"}}},
                {"_source": {"__ext_json": {"gateway_id": "123"}, "gateway_id": 456, "mcp_method": "tools/call"}},
                {"_source": {"mcp_method": "tools/call"}},
            ]
        }
    }
    search = search_by_upstream_request_id if id_field == "upstream_request_id" else search_all_layers

    logs = search(es, "timestamp", gateway_id=123, **{id_field: "the-id"})

    assert [str(log["gateway_id"]) for log in logs] == ["123", "123"]
    filters = es.execute_search.call_args.args[0]["query"]["bool"]["filter"]
    assert {
        "bool": {
            "minimum_should_match": 1,
            "should": [
                {"term": {"gateway_id": 123}},
                {"term": {"__ext_json.gateway_id": 123}},
                {"term": {"__ext_json.gateway_id": "123"}},
            ],
        }
    } in filters
