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

import inspect

import pytest
from celery import current_app
from django.db import DatabaseError

from apigateway.apps.permission.tasks import (
    AppPermissionExpiringSoonAlerter,
    async_fill_gateway_or_resource_itsm_approver,
    async_fill_mcp_server_itsm_approver,
    sync_pending_itsm_ticket_status,
)
from apigateway.biz.bk_itsm import fill_gateway_or_resource_itsm_approver, fill_mcp_server_itsm_approver
from apigateway.common.error_codes import APIError


@pytest.mark.parametrize(
    ("task", "business_function", "legacy_name", "kwargs"),
    [
        (
            async_fill_gateway_or_resource_itsm_approver,
            fill_gateway_or_resource_itsm_approver,
            "apigateway.apps.permission.tasks.async_fill_gateway_or_resource_itsm_approver",
            {"grant_dimension": "api", "record_id": 1, "ticket_id": "ticket-001"},
        ),
        (
            async_fill_mcp_server_itsm_approver,
            fill_mcp_server_itsm_approver,
            "apigateway.apps.permission.tasks.async_fill_mcp_server_itsm_approver",
            {"apply_id": 1, "ticket_id": "ticket-001"},
        ),
    ],
)
def test_itsm_backfill_task_contract(task, business_function, legacy_name, kwargs):
    assert task.name == legacy_name
    assert task.ignore_result is True
    assert task.autoretry_for == (APIError, DatabaseError)
    assert task.max_retries == 5
    assert task.retry_backoff == 10
    assert task.retry_backoff_max == 300
    assert task.retry_jitter is True
    assert list(inspect.signature(task.run).parameters) == list(kwargs)
    assert inspect.unwrap(current_app.tasks[legacy_name].run) is business_function


@pytest.mark.parametrize("enabled", [True, False])
def test_sync_pending_itsm_ticket_status(settings, mocker, enabled):
    settings.ENABLE_ITSM4_PERMISSION_APPLY = enabled
    mock_syncer = mocker.patch("apigateway.apps.permission.tasks.ItsmTicketStatusSyncer")

    sync_pending_itsm_ticket_status()

    assert mock_syncer.return_value.sync.called is enabled


class TestAppPermissionExpiringSoonAlerter:
    def test_send_alert_skip_failed_app(self, mocker):
        alerter = AppPermissionExpiringSoonAlerter(30, [])
        permissions = {
            "missing-app": [{"gateway_name": "gateway", "grant_dimension": 1, "resource_name": "resource"}],
            "valid-app": [{"gateway_name": "gateway", "grant_dimension": 1, "resource_name": "resource"}],
        }

        mocker.patch(
            "apigateway.apps.permission.tasks.get_app_maintainers",
            side_effect=[Exception("not found"), ["maintainer"]],
        )
        get_tenant_id = mocker.patch(
            "apigateway.apps.permission.tasks.get_tenant_id_for_app_developers",
            return_value="tenant-1",
        )
        mocker.patch("apigateway.apps.permission.tasks.render_to_string", return_value="mail-content")
        mocker.patch("apigateway.apps.permission.tasks.read_file", return_value=b"logo")
        send_mail = mocker.patch("apigateway.apps.permission.tasks.cmsi_component.send_mail")
        log_exception = mocker.patch("apigateway.apps.permission.tasks.logger.exception")

        alerter._send_alert(permissions)

        log_exception.assert_called_once_with(
            "failed to send app permission expiring soon alert for bk_app_code=%s",
            "missing-app",
        )
        get_tenant_id.assert_called_once_with("valid-app")
        send_mail.assert_called_once()

    def test_send_alert_skips_app_without_maintainers_and_continues(self, mocker):
        alerter = AppPermissionExpiringSoonAlerter(30, [])
        permissions = {
            "missing-app": [{"gateway_name": "gateway", "grant_dimension": 1, "resource_name": "resource"}],
            "valid-app": [{"gateway_name": "gateway", "grant_dimension": 1, "resource_name": "resource"}],
        }

        mocker.patch(
            "apigateway.apps.permission.tasks.get_app_maintainers",
            side_effect=[[], ["maintainer"]],
        )
        get_tenant_id = mocker.patch(
            "apigateway.apps.permission.tasks.get_tenant_id_for_app_developers",
            return_value="tenant-1",
        )
        mocker.patch("apigateway.apps.permission.tasks.render_to_string", return_value="mail-content")
        mocker.patch("apigateway.apps.permission.tasks.read_file", return_value=b"logo")
        send_mail = mocker.patch("apigateway.apps.permission.tasks.cmsi_component.send_mail")
        log_exception = mocker.patch("apigateway.apps.permission.tasks.logger.exception")

        alerter._send_alert(permissions)

        log_exception.assert_not_called()
        get_tenant_id.assert_called_once_with("valid-app")
        send_mail.assert_called_once()
