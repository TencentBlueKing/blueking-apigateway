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
import json
import time
from unittest import mock

import pytest
from django.urls import resolve, reverse
from django_dynamic_fixture import G

from apigateway.apis.v2.inner import monitor_views
from apigateway.apis.v2.inner.serializers import MonitorCallbackInputSLZ
from apigateway.apps.monitor.constants import AlarmStatusEnum, AlarmTypeEnum
from apigateway.apps.monitor.models import AlarmRecord
from apigateway.core.models import Resource


@pytest.mark.parametrize(
    "view_name, path",
    [
        (
            "openapi.v2.inner.monitor.app_alarm_records",
            "/backend/api/v2/inner/apps/bk-test-app/monitor/alarm-records/",
        ),
        (
            "openapi.v2.inner.monitor.app_request_logs",
            "/backend/api/v2/inner/apps/bk-test-app/monitor/request-logs/",
        ),
    ],
)
def test_app_monitor_query_routes_require_gateway_request(request_factory, view_name, path):
    assert reverse(view_name, kwargs={"app_code": "bk-test-app"}) == path
    resolved = resolve(path)
    assert resolved.view_name == view_name

    request = request_factory.get(path)
    response = resolved.func(request, *resolved.args, **resolved.kwargs)

    assert response.status_code == 403


@pytest.mark.parametrize(
    "view_name",
    [
        "openapi.v2.inner.monitor.app_alarm_records",
        "openapi.v2.inner.monitor.app_request_logs",
    ],
)
@pytest.mark.parametrize("app_code", ["BK-test-app", "a" * 33])
def test_app_monitor_queries_reject_invalid_app_code(request_view, mocker, view_name, app_code):
    search_logs = mocker.patch("apigateway.apis.v2.inner.monitor_views.LogSearchClient.search_logs")
    alarm_records = mocker.patch("apigateway.apis.v2.inner.monitor_views.AlarmRecord.objects.filter")
    now = int(time.time())

    response = request_view(
        method="GET",
        view_name=view_name,
        path_params={"app_code": app_code},
        data={"time_start": now - 3600, "time_end": now + 60},
        app=mock.MagicMock(app_code="bk-test-app"),
    )

    assert response.status_code == 400
    search_logs.assert_not_called()
    alarm_records.assert_not_called()


class TestMonitorCallbackInputSLZ:
    """参考 V1 的 TestMonitorCallbackSLZ，测试 V2 的序列化器 token 校验"""

    @pytest.mark.parametrize("configured, valid", [(None, False), ("测试令牌", True)])
    def test_unicode_token(self, settings, configured, valid):
        settings.BKMONITOR_CALLBACK_TOKEN = configured
        slz = MonitorCallbackInputSLZ(data={"token": "测试令牌"})
        assert slz.is_valid() is valid

    @pytest.mark.parametrize(
        "params, expected_is_valid",
        [
            ({}, False),
            ({"token": ""}, False),
            ({"token": "error"}, False),
            ({"token": "my-token"}, True),
        ],
    )
    def test_validate(self, settings, params, expected_is_valid):
        settings.BKMONITOR_CALLBACK_TOKEN = "my-token"

        slz = MonitorCallbackInputSLZ(data=params)
        result = slz.is_valid(raise_exception=False)
        assert result == expected_is_valid


class TestAlarmCallbackApi:
    @pytest.fixture()
    def setup_settings(self, settings):
        settings.BKMONITOR_CALLBACK_TOKEN = "my-token"

    @pytest.mark.parametrize(
        "alarm_type",
        ["resource_backend", "app_request", "nginx_error"],
    )
    def test_callback_success(self, request_view, setup_settings, mocker, alarm_type):
        mock_task = mocker.patch(f"apigateway.apis.v2.inner.monitor_views.monitor_{alarm_type}.apply_async")

        response = request_view(
            method="POST",
            view_name="openapi.v2.inner.monitor.alarm_callback",
            path_params={"alarm_type": alarm_type},
            data={"alert_name": "test-alert"},
            format="json",
            QUERY_STRING="token=my-token",
        )

        assert response.status_code == 200
        assert response.json() == {"code": 0, "result": True, "message": "OK", "data": None}
        mock_task.assert_called_once()

    def test_reject_when_token_missing(self, request_view, setup_settings, mocker):
        mocker.patch("apigateway.apis.v2.inner.monitor_views.monitor_resource_backend.apply_async")

        response = request_view(
            method="POST",
            view_name="openapi.v2.inner.monitor.alarm_callback",
            path_params={"alarm_type": "resource_backend"},
            data={"alert_name": "test-alert"},
            format="json",
        )

        assert response.status_code == 400

    def test_reject_when_token_empty(self, request_view, setup_settings, mocker):
        mocker.patch("apigateway.apis.v2.inner.monitor_views.monitor_resource_backend.apply_async")

        response = request_view(
            method="POST",
            view_name="openapi.v2.inner.monitor.alarm_callback",
            path_params={"alarm_type": "resource_backend"},
            data={"alert_name": "test-alert"},
            format="json",
            QUERY_STRING="token=",
        )

        assert response.status_code == 400

    def test_reject_when_token_invalid(self, request_view, setup_settings, mocker):
        mocker.patch("apigateway.apis.v2.inner.monitor_views.monitor_resource_backend.apply_async")

        response = request_view(
            method="POST",
            view_name="openapi.v2.inner.monitor.alarm_callback",
            path_params={"alarm_type": "resource_backend"},
            data={"alert_name": "test-alert"},
            format="json",
            QUERY_STRING="token=wrong-token",
        )

        assert response.status_code == 400

    def test_reject_when_alarm_type_invalid(self, request_view, setup_settings, mocker):
        mocker.patch("apigateway.apis.v2.inner.monitor_views.monitor_resource_backend.apply_async")

        response = request_view(
            method="POST",
            view_name="openapi.v2.inner.monitor.alarm_callback",
            path_params={"alarm_type": "invalid_type"},
            data={"alert_name": "test-alert"},
            format="json",
            QUERY_STRING="token=my-token",
        )

        assert response.status_code == 400


class TestAppAlarmRecordListApi:
    def _get_time_range_params(self):
        now = int(time.time())
        return {
            "time_start": now - 3600,
            "time_end": now + 60,
        }

    def test_list(self, request_view, fake_gateway):
        app_code = "bk-test-app"
        resource = G(Resource, gateway=fake_gateway, name="test-resource")

        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=resource.id,
            stage="prod",
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-1",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
            message="请求 ID: req-001",
        )
        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code="other-app",
            resource_id=resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-2",
            status=AlarmStatusEnum.FAILURE.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": resource.id,
                    "stage": "prod",
                    "app_code": "other-app",
                }
            ),
            message="请求 ID: req-002",
        )
        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=resource.id,
            alarm_type=AlarmTypeEnum.RESOURCE_BACKEND.value,
            alarm_id="alarm-resource-backend",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": app_code},
            data=self._get_time_range_params(),
            app=mock.MagicMock(app_code=app_code),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        record = result["data"]["results"][0]
        assert record["alarm_id"] == "alarm-1"
        assert record["request_id"] == "req-001"
        assert record["resource_name"] == "test-resource"
        assert record["gateway_name"] == fake_gateway.name
        assert record["stage"] == "prod"

    def test_reject_missing_time_range(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": "current-app"},
            app=mock.MagicMock(app_code="current-app"),
        )
        assert resp.status_code == 400

    def test_filter_by_resource_name(self, request_view, fake_gateway):
        app_code = "bk-test-app"
        target_resource = G(Resource, gateway=fake_gateway, name="target-resource")
        other_resource = G(Resource, gateway=fake_gateway, name="other-resource")

        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=target_resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-target",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": target_resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )
        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=other_resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-other",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": other_resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": app_code},
            data={
                "gateway_name": fake_gateway.name,
                "resource_name": "target-resource",
                **self._get_time_range_params(),
            },
            app=mock.MagicMock(app_code=app_code),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["alarm_id"] == "alarm-target"
        assert result["data"]["results"][0]["resource_name"] == "target-resource"

    def test_filter_by_resource_name_with_resource_id_prefix(self, request_view, fake_gateway):
        app_code = "bk-test-app"
        target_resource = G(Resource, id=120001, gateway=fake_gateway, name="target-resource-prefix")
        other_resource = G(Resource, id=1200019, gateway=fake_gateway, name="other-resource-prefix")

        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=target_resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-target-prefix",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": target_resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )
        _ = G(
            AlarmRecord,
            gateway=fake_gateway,
            app_code=app_code,
            resource_id=other_resource.id,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
            alarm_id="alarm-other-prefix",
            status=AlarmStatusEnum.SUCCESS.value,
            match_dimension=json.dumps(
                {
                    "api_id": fake_gateway.id,
                    "resource_id": other_resource.id,
                    "stage": "prod",
                    "app_code": app_code,
                }
            ),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": app_code},
            data={
                "gateway_name": fake_gateway.name,
                "resource_name": "target-resource-prefix",
                **self._get_time_range_params(),
            },
            app=mock.MagicMock(app_code=app_code),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["alarm_id"] == "alarm-target-prefix"
        assert result["data"]["results"][0]["resource_id"] == target_resource.id

    def test_reject_resource_name_without_gateway_name(self, request_view):
        app_code = "bk-test-app"

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_alarm_records",
            path_params={"app_code": app_code},
            data={
                "resource_name": "target-resource",
                **self._get_time_range_params(),
            },
            app=mock.MagicMock(app_code=app_code),
        )

        assert resp.status_code == 400


class TestAppRequestLogListApi:
    def _get_time_range_params(self):
        now = int(time.time())
        return {
            "time_start": now - 3600,
            "time_end": now - 60,
        }

    def test_list(self, request_view, mocker):
        mock_search_logs = mocker.patch(
            "apigateway.apis.v2.inner.monitor_views.LogSearchClient.search_logs",
            return_value=(
                1,
                [
                    {
                        "request_id": "req-001",
                        "timestamp": 1751366500,
                        "gateway_name": "bk-user-api",
                        "stage": "prod",
                        "resource_id": 12,
                        "resource_name": "list_users",
                        "method": "GET",
                        "http_host": "bk-user-api.example.com",
                        "http_path": "/prod/users",
                        "status": 200,
                        "request_duration": 32,
                        "llm_summary": {
                            "request_model": "",
                            "prompt_tokens": 107,
                            "completion_tokens": 1718,
                            "upstream_response_time": 11662,
                            "model": "deepseek-v4-flash",
                            "duration": 11662,
                        },
                        "code_name": "",
                        "error": "",
                        "response_desc": "OK",
                        "backend_host": "private-backend.example.com",
                    }
                ],
            ),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "bk-test-app"},
            data=self._get_time_range_params(),
            app=mock.MagicMock(app_code="bk-test-app"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert set(result["data"]) == {"count", "results"}
        assert result["data"]["count"] == 1
        record = result["data"]["results"][0]
        assert record["request_id"] == "req-001"
        assert record["gateway_name"] == "bk-user-api"
        assert record["llm_summary"] == mock_search_logs.return_value[1][0]["llm_summary"]
        assert "backend_host" not in record
        assert "llm_summary" in monitor_views.AppRequestLogListApi._output_fields
        mock_search_logs.assert_called_once()

    def test_list_returns_null_llm_summary_for_standard_log(self, request_view, mocker):
        mocker.patch(
            "apigateway.apis.v2.inner.monitor_views.LogSearchClient.search_logs",
            return_value=(1, [{"request_id": "req-001"}]),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "bk-test-app"},
            data=self._get_time_range_params(),
            app=mock.MagicMock(app_code="bk-test-app"),
        )

        assert resp.status_code == 200
        assert resp.json()["data"]["results"][0]["llm_summary"] is None

    def test_allow_path_app_code_different_from_request_app(self, request_view, mocker):
        mock_search_logs = mocker.patch(
            "apigateway.apis.v2.inner.monitor_views.LogSearchClient.search_logs",
            return_value=(0, []),
        )

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "another-app"},
            data=self._get_time_range_params(),
            app=mock.MagicMock(app_code="current-app"),
        )

        assert resp.status_code == 200
        mock_search_logs.assert_called_once()

    @pytest.mark.parametrize(
        "case",
        [
            "missing_time_range",
            "time_start_too_old",
            "time_end_not_greater",
            "time_end_in_future",
        ],
    )
    def test_reject_invalid_time_range(self, request_view, case):
        now = int(time.time())
        data = {
            "missing_time_range": {},
            "time_start_too_old": {"time_start": now - 181 * 24 * 3600, "time_end": now - 60},
            "time_end_not_greater": {"time_start": now - 3600, "time_end": now - 3600},
            "time_end_in_future": {"time_start": now - 3600, "time_end": now + 60},
        }[case]

        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "current-app"},
            data=data,
            app=mock.MagicMock(app_code="current-app"),
        )
        assert resp.status_code == 400

    def test_reject_limit_greater_than_100(self, request_view):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.inner.monitor.app_request_logs",
            path_params={"app_code": "current-app"},
            data={**self._get_time_range_params(), "limit": 101},
            app=mock.MagicMock(app_code="current-app"),
        )
        assert resp.status_code == 400
