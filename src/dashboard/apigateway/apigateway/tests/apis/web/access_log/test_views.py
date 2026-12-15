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

from apigateway.account.middlewares import ApiGatewayJWTUserMiddleware
from apigateway.biz.access_log import ES_LOG_FIELDS, TOOLBOX_LOG_FIELD_MAPPINGS, LogHandler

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
            return_value=(1, [{"a": 1, "llm_summary": llm_summary}]),
        )
        search_logs = mocker.spy(LogHandler, "search_logs_by_request_id_for_toolbox")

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
        search_logs.assert_called_once_with(request_id, gateway_id=fake_gateway.id, user_tenant_id=mock.ANY)

    @pytest.mark.parametrize("logs", [[{"api_name": "example-gateway"}], [{}], []])
    def test_matches_toolbox(self, mocker, request_view, fake_gateway, logs):
        mocker.patch(
            "apigateway.apis.web.access_log.views.LogSearchClient.search_logs",
            side_effect=lambda: (len(logs), deepcopy(logs)),
        )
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

    def test_retrieve_denies_non_member(self, request_view, fake_gateway):
        user = mock.MagicMock(username="guest", is_authenticated=True, is_anonymous=False, is_superuser=False)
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

        assert response.status_code == 403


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
            "apigateway.apis.web.access_log.views.LogHandler.search_logs_by_request_id_for_toolbox",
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
    def test_get(self, mocker, request_view, fake_stage):
        mock_time_start = 1720606081
        mock_time_end = 1721210881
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
            "access_log.export",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "stage_id": fake_stage.id,
                "time_range": 300,
                "offset": 0,
                "time_start": mock_time_start,
                "time_end": mock_time_end,
                "limit": 3,
                "query": "api_id: 2",
            },
        )
        time_start_dt = datetime.fromtimestamp(mock_time_start)
        time_end_dt = datetime.fromtimestamp(mock_time_end)

        formatted_time_start = time_start_dt.strftime("%Y%m%d%H%M%S")
        formatted_time_end = time_end_dt.strftime("%Y%m%d%H%M%S")
        assert response.status_code == 200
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


@pytest.mark.parametrize("shared", [True, False])
@pytest.mark.parametrize(
    "mode, tenant, visible", [("single", "a", True), ("single", "b", False), ("global", "b", True)]
)
def test_log_visibility(
    mocker, settings, request_view, fake_gateway, django_user_model, shared, mode, tenant, visible
):
    settings.ENABLE_MULTI_TENANT_MODE = True
    fake_gateway.tenant_mode = mode
    fake_gateway.tenant_id = tenant
    fake_gateway.save()
    user = django_user_model(username="viewer")
    user.tenant_id = "a"
    hits = [{"_source": source, "sort": [1700000000000]} for source in [{"api_id": str(fake_gateway.id)}, {}]]
    search = mocker.patch(
        "apigateway.service.es.BKLogESClient.execute_search", return_value={"hits": {"total": 2, "hits": hits}}
    )
    if shared:
        mocker.patch("apigateway.apis.web.access_log.views.SignatureValidator.is_valid")
        response = request_view(
            "GET",
            "access_log.logs.detail",
            user=user,
            path_params={"gateway_id": fake_gateway.id, "request_id": "rid"},
        )
        assert {"term": {"api_id": fake_gateway.id}} in search.call_args.args[0]["query"]["bool"]["filter"]
    else:
        response = request_view("GET", "access_log.logs.query", user=user, path_params={"request_id": "rid"})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["count"] == len(data["results"]) == int(visible)
    if visible:
        assert "api_id" not in data["results"][0]


def test_toolbox_requires_tenant_context(mocker, settings, request_view):
    settings.ENABLE_MULTI_TENANT_MODE = True
    user = ApiGatewayJWTUserMiddleware.User(username="viewer", is_active=True, is_authenticated=True)
    search = mocker.patch("apigateway.service.es.BKLogESClient.execute_search")
    response = request_view("GET", "access_log.logs.query", path_params={"request_id": "rid"}, user=user)

    assert response.status_code == 403
    search.assert_not_called()
