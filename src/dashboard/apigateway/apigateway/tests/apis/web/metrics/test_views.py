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
import datetime
import time
from io import StringIO

import pytest
from ddf import G
from django.utils import timezone

from apigateway.apps.metrics.models import StatisticsAppRequestByDay, StatisticsGatewayRequestByDay
from apigateway.core.models import Resource, Stage
from apigateway.utils.time import utctime


class TestQueryRangeApi:
    def test_get(self, mocker, fake_stage, request_view):
        data = {
            "metrics": [],
            "series": [
                {
                    "alias": "_result_",
                    "metric_field": "_result_",
                    "unit": "",
                    "target": 'resource_name="testname001"',
                    "dimensions": {"resource_name": "testname001"},
                    "datapoints": [],
                },
                {
                    "alias": "_result_",
                    "metric_field": "_result_",
                    "unit": "",
                    "target": 'resource_name="testname002"',
                    "dimensions": {"resource_name": "testname002"},
                    "datapoints": [],
                },
                {
                    "alias": "_result_",
                    "metric_field": "_result_",
                    "unit": "",
                    "target": "",
                    "dimensions": {},
                    "datapoints": [],
                },
            ],
        }

        mocker.patch(
            "apigateway.apis.web.metrics.views.MetricsRangeFactory.create_metrics",
            return_value=mocker.Mock(query_range=mocker.Mock(return_value=data)),
        )

        response = request_view(
            "GET",
            "metrics.query_range",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "stage_id": fake_stage.id,
                "metrics": "ingress",
                "time_range": 300,
            },
        )
        result = response.json()

        assert response.status_code == 200
        assert result["data"]["series"][0]["target"] == 'resource_name="testname001"'
        assert result["data"]["series"][1]["target"] == 'resource_name="testname002"'
        assert len(result["data"]["series"]) == 2

        mocker.patch(
            "apigateway.apis.web.metrics.views.MetricsRangeFactory.create_metrics",
            return_value=mocker.Mock(query_range=mocker.Mock(return_value={"foo": "bar"})),
        )

        response = request_view(
            "GET",
            "metrics.query_range",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "stage_id": fake_stage.id,
                "metrics": "requests",
                "time_range": 300,
            },
        )
        result = response.json()
        assert response.status_code == 200
        assert result["data"] == {"foo": "bar"}

        # stage not found
        response = request_view(
            "GET",
            "metrics.query_range",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "stage_id": 0,
                "metrics": "requests",
                "time_range": 300,
            },
        )
        assert response.status_code == 404


class TestQueryInstantApi:
    def test_get(self, mocker, fake_stage, request_view):
        mocker.patch(
            "apigateway.apis.web.metrics.views.MetricsInstantFactory.create_metrics",
            return_value=mocker.Mock(query_instant=mocker.Mock(return_value={"instant": 0})),
        )

        response = request_view(
            "GET",
            "metrics.query_instant",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "stage_id": fake_stage.id,
                "metrics": "requests_total",
                "time_range": 300,
            },
        )
        result = response.json()
        assert response.status_code == 200
        assert result["data"] == {"instant": 0}  # 没有数据的情况

        # stage not found
        response = request_view(
            "GET",
            "metrics.query_instant",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "stage_id": 0,
                "metrics": "requests_total",
                "time_range": 300,
            },
        )
        assert response.status_code == 404


class TestQuerySummaryApi:
    @pytest.fixture(autouse=True)
    def setup_fixtures(self, fake_stage):
        self.resource_obj1 = G(Resource, name="test1", gateway=fake_stage.gateway)
        self.resource_obj2 = G(Resource, name="test2", gateway=fake_stage.gateway)
        G(
            StatisticsGatewayRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=self.resource_obj1.id,
            total_count=100,
            failed_count=10,
            total_msecs=600,
            start_time=utctime(int(time.time())).datetime,
            end_time=utctime(int(time.time())).datetime,
        )
        G(
            StatisticsGatewayRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=self.resource_obj2.id,
            total_count=200,
            failed_count=20,
            total_msecs=800,
            start_time=utctime(int(time.time())).datetime,
            end_time=utctime(int(time.time())).datetime,
        )

    def test_get_requests_total(self, fake_stage, request_view):
        response = request_view(
            "GET",
            "metrics.query_summary",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "type": "gateway",
                "stage_id": fake_stage.id,
                "metrics": "requests_total",
                "time_dimension": "day",
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int(time.time()),
            },
        )
        result = response.json()
        assert response.status_code == 200
        assert len(result["data"]["series"]) == 1
        assert result["data"]["series"][0]["datapoints"][0][0] == 300

    def test_get_requests_total_by_week(self, fake_stage, request_view):
        response = request_view(
            "GET",
            "metrics.query_summary",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "type": "gateway",
                "stage_id": fake_stage.id,
                "metrics": "requests_total",
                "time_dimension": "week",
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int(time.time()),
            },
        )
        result = response.json()
        assert response.status_code == 200
        assert len(result["data"]["series"]) == 1

    def test_get_requests_total_by_month(self, fake_stage, request_view):
        response = request_view(
            "GET",
            "metrics.query_summary",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "type": "gateway",
                "stage_id": fake_stage.id,
                "metrics": "requests_total",
                "time_dimension": "month",
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int(time.time()),
            },
        )
        result = response.json()
        assert response.status_code == 200
        assert len(result["data"]["series"]) == 1

    def test_get_requests_failed_total(self, fake_stage, request_view):
        response = request_view(
            "GET",
            "metrics.query_summary",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "type": "gateway",
                "stage_id": fake_stage.id,
                "metrics": "requests_failed_total",
                "time_dimension": "day",
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int(time.time()),
            },
        )
        result = response.json()
        assert response.status_code == 200
        assert len(result["data"]["series"]) == 1
        assert result["data"]["series"][0]["datapoints"][0][0] == 30

    def test_get_resource_id(self, fake_stage, request_view):
        response = request_view(
            "GET",
            "metrics.query_summary",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "type": "gateway",
                "stage_id": fake_stage.id,
                "metrics": "requests_total",
                "time_dimension": "day",
                "resource_id": self.resource_obj1.id,
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int(time.time()),
            },
        )
        result = response.json()
        assert response.status_code == 200
        assert len(result["data"]["series"]) == 1
        assert result["data"]["series"][0]["datapoints"][0][0] == 100

    def test_get_bk_app_code(self, fake_stage, request_view):
        resource_obj3 = G(Resource, name="test3", gateway=fake_stage.gateway)
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=resource_obj3.id,
            bk_app_code="app1",
            total_count=100,
            failed_count=10,
            total_msecs=600,
            start_time=utctime(int(time.time())).datetime,
            end_time=utctime(int(time.time())).datetime,
        )
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=resource_obj3.id,
            bk_app_code="app2",
            total_count=200,
            failed_count=20,
            total_msecs=800,
            start_time=utctime(int(time.time())).datetime,
            end_time=utctime(int(time.time())).datetime,
        )

        response = request_view(
            "GET",
            "metrics.query_summary",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "metrics": "requests_total",
                "time_dimension": "day",
                "stage_id": fake_stage.id,
                "bk_app_code": "app1",
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int(time.time()),
            },
        )
        result = response.json()

        assert response.status_code == 200
        assert len(result["data"]["series"]) == 1
        assert result["data"]["series"][0]["datapoints"][0][0] == 100

    def test_get_empty_metrics(self, fake_stage, request_view):
        response = request_view(
            "GET",
            "metrics.query_summary",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "metrics": "",
                "time_dimension": "day",
                "stage_id": fake_stage.id,
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int((datetime.datetime.now()).timestamp()),
            },
        )
        assert response.status_code == 400


class TestQuerySummaryCallerListApi:
    def test_get(self, request_view, fake_stage):
        resource_obj = G(Resource, name="test", gateway=fake_stage.gateway)
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=resource_obj.id,
            bk_app_code="app1",
            total_count=100,
            failed_count=10,
            total_msecs=600,
            start_time=utctime(int(time.time())).datetime,
            end_time=utctime(int(time.time())).datetime,
        )
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=resource_obj.id,
            bk_app_code="app1",
            total_count=150,
            failed_count=15,
            total_msecs=660,
            start_time=utctime(int(time.time())).datetime,
            end_time=utctime(int(time.time())).datetime,
        )
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=resource_obj.id,
            bk_app_code="app2",
            total_count=200,
            failed_count=20,
            total_msecs=800,
            start_time=utctime(int(time.time())).datetime,
            end_time=utctime(int(time.time())).datetime,
        )

        response = request_view(
            "GET",
            "metrics.query_summary_caller",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "stage_id": fake_stage.id,
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int(time.time()),
            },
        )

        result = response.json()

        assert response.status_code == 200
        assert result["data"]["app_codes"] == ["app1", "app2"]


class TestQuerySummaryExportApi:
    @pytest.fixture(autouse=True)
    def setup_fixtures(self, fake_stage):
        self.now = int(time.time())
        self.stage_obj2 = G(Stage, gateway=fake_stage.gateway, name="stage2")
        self.resource_obj1 = G(Resource, name="resource1", path="/resource1/", gateway=fake_stage.gateway)
        self.resource_obj2 = G(Resource, name="resource2", path="/resource2/", gateway=fake_stage.gateway)
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=self.resource_obj1.id,
            bk_app_code="app1",
            total_count=100,
            failed_count=10,
            start_time=utctime(self.now).datetime,
            end_time=utctime(self.now).datetime,
        )
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=self.resource_obj1.id,
            bk_app_code="app1",
            total_count=50,
            failed_count=5,
            start_time=utctime(self.now).datetime,
            end_time=utctime(self.now).datetime,
        )
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=self.resource_obj1.id,
            bk_app_code="app2",
            total_count=200,
            failed_count=20,
            start_time=utctime(self.now).datetime,
            end_time=utctime(self.now).datetime,
        )
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=fake_stage.name,
            resource_id=self.resource_obj2.id,
            bk_app_code="app1",
            total_count=300,
            failed_count=30,
            start_time=utctime(self.now).datetime,
            end_time=utctime(self.now).datetime,
        )
        G(
            StatisticsAppRequestByDay,
            gateway_id=fake_stage.gateway.id,
            stage_name=self.stage_obj2.name,
            resource_id=self.resource_obj1.id,
            bk_app_code="app1",
            total_count=400,
            failed_count=40,
            start_time=utctime(self.now).datetime,
            end_time=utctime(self.now).datetime,
        )

    def _request_export(self, request_view, fake_stage, with_stage=True, **params):
        data = {
            "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
            "time_end": int(time.time()),
        }
        if with_stage:
            data["stage_id"] = fake_stage.id
        data.update(params)
        return request_view(
            "GET",
            "metrics.query_summary_export",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data=data,
        )

    def _get_csv_rows(self, response):
        content = b"".join(response.streaming_content).decode(response.charset)
        return list(csv.DictReader(StringIO(content)))

    def test_get(self, request_view, fake_stage):
        time_start = int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp())
        time_end = int(time.time())
        response = self._request_export(request_view, fake_stage, time_start=time_start, time_end=time_end)

        assert response.status_code == 200
        formatted_time_start = timezone.datetime.fromtimestamp(
            time_start,
            timezone.get_current_timezone(),
        ).strftime("%Y%m%d%H%M%S")
        formatted_time_end = timezone.datetime.fromtimestamp(
            time_end,
            timezone.get_current_timezone(),
        ).strftime("%Y%m%d%H%M%S")
        assert (
            response["Content-Disposition"]
            == f'attachment;filename="bk_apigw_resource_app_metrics_{fake_stage.gateway.name}_{formatted_time_start}_{formatted_time_end}.csv"'
        )
        rows = self._get_csv_rows(response)
        assert len(rows) == 3
        assert rows[0]["网关"] == fake_stage.gateway.name
        assert rows[0]["环境"] == fake_stage.name
        assert rows[0]["资源名称"] == "resource1"
        assert rows[0]["资源路径"] == "/resource1/"
        assert rows[0]["蓝鲸应用"] == "app1"
        assert rows[0]["请求总数"] == "150"
        assert rows[0]["成功次数"] == "135"
        assert rows[0]["失败次数"] == "15"
        assert "时间范围" not in rows[0]

    def test_get_by_resource_id(self, request_view, fake_stage):
        response = self._request_export(request_view, fake_stage, resource_id=self.resource_obj1.id)

        assert response.status_code == 200
        rows = self._get_csv_rows(response)
        assert len(rows) == 2
        assert {row["资源名称"] for row in rows} == {"resource1"}

    def test_get_by_bk_app_code(self, request_view, fake_stage):
        response = self._request_export(request_view, fake_stage, bk_app_code="app1")

        assert response.status_code == 200
        rows = self._get_csv_rows(response)
        assert len(rows) == 2
        assert {row["蓝鲸应用"] for row in rows} == {"app1"}

    def test_get_without_stage_id(self, request_view, fake_stage):
        response = self._request_export(request_view, fake_stage, with_stage=False, bk_app_code="app1")

        assert response.status_code == 200
        rows = self._get_csv_rows(response)
        assert len(rows) == 3
        assert {row["环境"] for row in rows} == {fake_stage.name, self.stage_obj2.name}

    def test_get_empty(self, request_view, fake_stage):
        response = self._request_export(request_view, fake_stage, bk_app_code="not-exist")

        assert response.status_code == 200
        assert self._get_csv_rows(response) == []

    def test_stage_not_found(self, request_view, fake_stage):
        response = request_view(
            "GET",
            "metrics.query_summary_export",
            path_params={
                "gateway_id": fake_stage.gateway.id,
            },
            data={
                "stage_id": 0,
                "time_start": int((datetime.datetime.now() + datetime.timedelta(days=-1)).timestamp()),
                "time_end": int(time.time()),
            },
        )

        assert response.status_code == 404


@pytest.mark.parametrize(("query", "metric"), [("query_range", "requests"), ("query_instant", "requests_total")])
@pytest.mark.parametrize(
    ("endpoint", "module", "gateway_label", "field", "value"),
    [
        ("metrics", "dimension", "api_name", "backend_name", "legacy_backend"),
        ("mcp_server_metrics", "mcp_server_dimension", "gateway_name", "mcp_server_name", "demo-1"),
        ("mcp_server_metrics", "mcp_server_dimension", "gateway_name", "app_code", "Legacy_App"),
    ],
)
def test_metrics_label_filters(
    mocker, fake_stage, request_view, query, metric, endpoint, module, gateway_label, field, value
):
    monitor = mocker.patch(
        f"apigateway.service.prometheus.{module}.query_range", return_value={"metrics": [], "series": []}
    )
    params = {"metrics": metric, "time_range": 300}
    if endpoint == "metrics":
        params["stage_id"] = fake_stage.id

    def request_with_filter(label):
        return request_view(
            "GET",
            f"{endpoint}.{query}",
            path_params={"gateway_id": fake_stage.gateway.id},
            data={**params, field: label},
        )

    limit = 32 if field == "app_code" else 64
    assert request_with_filter("x" * (limit + 1)).status_code == 400
    assert request_with_filter("invalid\nvalue").status_code == 400
    if field == "mcp_server_name":
        assert request_with_filter("invalid value").status_code == 400
    monitor.assert_not_called()

    assert request_with_filter(value).status_code == 200
    promql = monitor.call_args.kwargs["promql"]
    assert f'{gateway_label}="{fake_stage.gateway.name}"' in promql
    assert f'{field}="{value}"' in promql

    assert request_with_filter("").status_code == 200
    assert f"{field}=" not in monitor.call_args.kwargs["promql"]
