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
from datetime import datetime
from io import StringIO
from unittest import mock

import pytest
from django_dynamic_fixture import G

from apigateway.biz.access_log import ES_LOG_FIELDS, TOOLBOX_LOG_FIELD_MAPPINGS
from apigateway.core.models import Gateway

pytestmark = pytest.mark.django_db


class TestLogTimeChartRetrieveApi:
    @pytest.mark.parametrize(
        "mocked_time_chart",
        [
            {
                "series": [7, 7],
                "timeline": [1579054140, 1579054200],
            },
        ],
    )
    def test_retrieve(self, request_view, mocker, fake_stage, mocked_time_chart):
        mocker.patch(
            "apigateway.apis.web.access_log.views.LogSearchClient.get_time_chart",
            return_value=mocked_time_chart,
        )

        fake_gateway = fake_stage.gateway

        response = request_view(
            "GET",
            "access_log.logs.time_chart",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "stage_id": fake_stage.id,
                "time_range": 300,
                "query": "api_id: 2",
            },
        )
        result = response.json()
        assert response.status_code == 200
        assert result["data"] == {
            "series": [7, 7],
            "timeline": [1579054140, 1579054200],
        }


class TestSearchLogListApi:
    def test_list(self, mocker, request_view, fake_stage):
        llm_summary = {
            "request_model": "",
            "prompt_tokens": 107,
            "completion_tokens": 1718,
            "upstream_response_time": 11662,
            "model": "deepseek-v4-flash",
            "duration": 11662,
        }
        mocker.patch(
            "apigateway.apis.web.access_log.views.LogSearchClient.search_logs",
            return_value=(3, [{"a": 1, "llm_summary": llm_summary}, {"a": 2}, {"a": 3}]),
        )

        fake_gateway = fake_stage.gateway

        response = request_view(
            "GET",
            "access_log.logs",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "stage_id": fake_stage.id,
                "time_range": 300,
                "offset": 0,
                "limit": 3,
                "query": "api_id: 2",
            },
        )
        result = response.json()

        assert response.status_code == 200
        assert result["data"]["count"] == 3
        assert len(result["data"]["results"]) == 3
        assert not result["data"]["has_next"]
        assert not result["data"]["has_previous"]
        assert result["data"]["fields"] == ES_LOG_FIELDS
        assert result["data"]["results"][0]["llm_summary"] == llm_summary
        assert any(field["field"] == "llm_summary" for field in result["data"]["fields"])


class TestLogDetailListApi:
    def test_list(self, mocker, request_view, fake_gateway):
        request_id = "2230d0e25b274cb98b57ca5d0946d0f7"
        llm_summary = {
            "request_model": "",
            "prompt_tokens": 107,
            "completion_tokens": 1718,
            "upstream_response_time": 11662,
            "model": "deepseek-v4-flash",
            "duration": 11662,
        }
        mocker.patch(
            "apigateway.apis.web.access_log.views.LogSearchClient.search_logs",
            return_value=(1, [{"api_id": fake_gateway.id, "llm_summary": llm_summary}]),
        )

        mocker.patch("apigateway.apis.web.access_log.views.SignatureValidator.is_valid")

        response = request_view(
            "GET",
            "access_log.logs.detail",
            path_params={"gateway_id": fake_gateway.id, "request_id": request_id},
            gateway=fake_gateway,
            data={
                "bk_nonce": 12345,
                "bk_timestamp": 1881403843,
                "shared_by": "admin",
            },
        )
        result = response.json()

        assert response.status_code == 200
        assert result["data"]["count"] == 1
        assert any(field["field"] == "gateway_name" for field in result["data"]["fields"])
        assert result["data"]["results"][0]["llm_summary"] == llm_summary

    @pytest.mark.parametrize("logs", [[{"api_name": "example-gateway"}], [{}], []])
    def test_matches_toolbox(self, mocker, request_view, fake_gateway, logs):
        logs = [{"api_id": fake_gateway.id, **log} for log in logs]

        def execute_search(query):
            hits = [
                {
                    "_source": {key: value for key, value in log.items() if key in query["_source"]},
                    "sort": [1700000000000],
                }
                for log in logs
            ]
            return {"hits": {"total": len(hits), "hits": hits}}

        mocker.patch("apigateway.service.es.BKLogESClient.execute_search", side_effect=execute_search)
        validator = mocker.patch("apigateway.apis.web.access_log.views.SignatureValidator.is_valid")
        shared = request_view(
            "GET",
            "access_log.logs.detail",
            path_params={"gateway_id": fake_gateway.id, "request_id": "rid"},
            gateway=fake_gateway,
        )
        validator.assert_called_once_with(raise_exception=True)
        toolbox = request_view("GET", "access_log.logs.query", path_params={"request_id": "rid"})

        assert shared.status_code == toolbox.status_code == 200
        assert shared.json()["data"] == toolbox.json()["data"]
        if logs:
            log = shared.json()["data"]["results"][0]
            assert log["gateway_name"] == logs[0].get("api_name")
            assert "api_name" not in log

    def test_requires_signature(self, mocker, request_view, fake_gateway):
        search = mocker.patch("apigateway.apis.web.access_log.views.LogSearchClient.search_logs")
        response = request_view(
            "GET",
            "access_log.logs.detail",
            path_params={"gateway_id": fake_gateway.id, "request_id": "rid"},
            gateway=fake_gateway,
        )

        assert response.status_code == 400
        search.assert_not_called()


class TestLogLinkRetrieveApi:
    def test_retrieve(self, request_view, fake_gateway):
        response = request_view(
            "GET",
            "access_log.logs.link",
            path_params={
                "gateway_id": fake_gateway.id,
                "request_id": "2230d0e25b274cb98b57ca5d0946d0f7",
            },
            gateway=fake_gateway,
        )
        result = response.json()

        assert response.status_code == 200
        assert result["data"]["link"]

    def test_retrieve_allows_non_member(self, request_view, fake_gateway):
        user = mock.MagicMock(username="guest", is_authenticated=True, is_anonymous=False)
        response = request_view(
            "GET",
            "access_log.logs.link",
            path_params={
                "gateway_id": fake_gateway.id,
                "request_id": "2230d0e25b274cb98b57ca5d0946d0f7",
            },
            gateway=fake_gateway,
            user=user,
        )

        assert response.status_code == 200
        assert response.json()["data"]["link"]


class TestLogDetailInfoApi:
    def test_retrieve(self, mocker, request_view):
        llm_summary = {
            "request_model": "",
            "prompt_tokens": 107,
            "completion_tokens": 1718,
            "upstream_response_time": 11662,
            "model": "deepseek-v4-flash",
            "duration": 11662,
        }
        mocker.patch(
            "apigateway.apis.web.access_log.views.LogHandler.search_display_logs_by_request_id",
            return_value=(
                1,
                [{"request_id": "rid", "gateway_name": "example-gateway", "llm_summary": llm_summary}],
            ),
        )

        response = request_view(
            "GET",
            "access_log.logs.query",
            path_params={"request_id": "rid"},
        )
        result = response.json()

        assert response.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["gateway_name"] == "example-gateway"
        assert result["data"]["results"][0]["llm_summary"] == llm_summary

        fields = result["data"]["fields"]
        expected_fields = deepcopy(ES_LOG_FIELDS)
        mapping = TOOLBOX_LOG_FIELD_MAPPINGS[0]
        expected_fields.insert(
            mapping["insert_at"],
            {
                "label": mapping["label"],
                "field": mapping["output_field"],
                "is_filter": mapping["is_filter"],
            },
        )
        assert fields == expected_fields


class TestLogExportApi:
    @pytest.mark.parametrize(
        "time_params, mock_time_start",
        [
            ({"time_range": 300}, 1721210581),
            ({"time_start": 1720606081, "time_end": 1721210881}, 1720606081),
            ({"time_start": 1720606081, "time_end": 1721210881, "time_range": 300}, 1720606081),
        ],
        ids=["relative", "absolute", "absolute-takes-precedence"],
    )
    def test_get(self, mocker, request_view, fake_stage, settings, time_params, mock_time_start):
        mock_time_end = 1721210881
        mocked_now = mocker.patch("apigateway.utils.time.now_timestamp", return_value=mock_time_end)
        llm_summary = {
            "request_model": "",
            "prompt_tokens": 107,
            "completion_tokens": 1718,
            "upstream_response_time": 11662,
            "model": "deepseek-v4-flash",
            "duration": 11662,
        }

        def execute_search(search):
            # The filename must keep the query boundaries even if the search takes time.
            mocked_now.return_value += 60
            return {
                "hits": {
                    "total": 3,
                    "hits": [
                        {"_source": {"a": 1, "llm_summary": llm_summary}},
                        {"_source": {"a": 2}},
                        {"_source": {"a": 3}},
                    ],
                }
            }

        mocked_search = mocker.patch(
            "apigateway.biz.access_log.log_search.BKLogESClient.execute_search",
            side_effect=execute_search,
        )

        fake_gateway = fake_stage.gateway

        response = request_view(
            "GET",
            "access_log.export",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "stage_id": fake_stage.id,
                "offset": 0,
                "limit": 3,
                "query": "api_id: 2",
                **time_params,
            },
        )
        time_start_dt = datetime.fromtimestamp(mock_time_start)
        time_end_dt = datetime.fromtimestamp(mock_time_end)

        formatted_time_start = time_start_dt.strftime("%Y%m%d%H%M%S")
        formatted_time_end = time_end_dt.strftime("%Y%m%d%H%M%S")
        assert response.status_code == 200
        mocked_search.assert_called_once()
        search = mocked_search.call_args.args[0]
        assert {
            "range": {
                settings.ACCESS_LOG_CONFIG["es_time_field_name"]: {
                    "gte": mock_time_start * 1000,
                    "lte": mock_time_end * 1000,
                }
            }
        } in search["query"]["bool"]["filter"]
        assert search["from"] == 0
        assert search["size"] == 10000
        assert response.headers["Content-Type"] == "application/octet-stream"
        assert (
            response["Content-Disposition"]
            == f'attachment;filename="{fake_gateway.name}-{formatted_time_start}-{formatted_time_end}-logs.csv"'
        )
        content = b"".join(response.streaming_content).decode("utf-8")
        reader = csv.DictReader(StringIO(content))
        rows = list(reader)
        assert len(rows) == 3
        assert json.loads(rows[0]["llm_summary"]) == llm_summary

    @pytest.mark.parametrize(
        "time_params",
        [{}, {"time_start": 1720606081}, {"time_end": 1721210881}, {"time_range": 0}, {"time_range": -1}],
        ids=["missing", "missing-end", "missing-start", "zero-range", "negative-range"],
    )
    def test_get_invalid_time(self, mocker, request_view, fake_stage, time_params):
        mocked_search = mocker.patch("apigateway.biz.access_log.log_search.BKLogESClient.execute_search")
        fake_gateway = fake_stage.gateway

        response = request_view(
            "GET",
            "access_log.export",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"stage_id": fake_stage.id, **time_params},
        )

        assert response.status_code == 400
        mocked_search.assert_not_called()


@pytest.mark.parametrize(
    ("owner_mode", "owner_tenant", "visible"),
    [
        ("global", "tenant-b", True),
        ("single", "tenant-a", True),
        ("single", "tenant-b", False),
        (None, None, False),
    ],
)
@pytest.mark.parametrize("shared", [False, True])
def test_ordinary_log_lookup_checks_owner_tenant(
    mocker, settings, request_view, django_user_model, owner_mode, owner_tenant, visible, shared
):
    settings.ENABLE_MULTI_TENANT_MODE = True
    user = django_user_model(username="viewer")
    user.tenant_id = "tenant-a"
    gateway = G(Gateway, tenant_mode=owner_mode or "single", tenant_id=owner_tenant or "tenant-a")
    source = {"request_id": "rid", "bk_tenant_id": "tenant-a"}
    if owner_mode:
        source["api_id"] = str(gateway.id)
    search = mocker.patch(
        "apigateway.service.es.BKLogESClient.execute_search",
        return_value={"hits": {"total": 1, "hits": [{"_source": source, "sort": [1700000000000]}]}},
    )
    if shared:
        mocker.patch("apigateway.apis.web.access_log.views.SignatureValidator.is_valid")
        response = request_view(
            "GET",
            "access_log.logs.detail",
            path_params={"gateway_id": gateway.id, "request_id": "rid"},
            user=user,
        )
        assert {"term": {"api_id": gateway.id}} in search.call_args.args[0]["query"]["bool"]["filter"]
    else:
        response = request_view("GET", "access_log.logs.query", path_params={"request_id": "rid"}, user=user)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["count"] == len(data["results"]) == int(visible)


@pytest.mark.parametrize(
    ("owner_id_offsets", "expected_count"),
    [
        pytest.param({"api_id": 1}, 0, id="another-gateway"),
        pytest.param({"api_id": 0, "gateway_id": 1}, 0, id="conflicting-gateway-ids"),
        pytest.param({"api_id": 0, "gateway_id": 0}, 1, id="matching-gateway-ids"),
    ],
)
def test_share_validates_log_ownership_without_multi_tenant_mode(
    mocker, settings, request_view, fake_gateway, owner_id_offsets, expected_count
):
    settings.ENABLE_MULTI_TENANT_MODE = False
    source = {"request_id": "rid", **{field: fake_gateway.id + offset for field, offset in owner_id_offsets.items()}}
    mocker.patch("apigateway.apis.web.access_log.views.SignatureValidator.is_valid")
    mocker.patch(
        "apigateway.service.es.BKLogESClient.execute_search",
        return_value={"hits": {"total": 1, "hits": [{"_source": source, "sort": [1700000000000]}]}},
    )

    response = request_view(
        "GET", "access_log.logs.detail", path_params={"gateway_id": fake_gateway.id, "request_id": "rid"}
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["count"] == len(data["results"]) == expected_count
