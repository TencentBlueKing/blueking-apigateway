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

import pytest
from pydantic import ValidationError

from apigateway.common.error_codes import error_codes
from apigateway.components.bkitsm import (
    ItsmApprovalTaskList,
    ItsmFormModelUpdateResult,
    ItsmTicket,
    ItsmTicketList,
    ItsmWorkflowList,
    _build_system_token_headers,
    _call_bkitsm_api,
    cancel_ticket,
    create_ticket,
    list_approval_tasks,
    list_system_tickets,
    system_workflow_list,
    update_form_model,
)


def test_call_bkitsm_api_with_default_and_custom_tenant_headers(settings, mocker):
    settings.BK_ITSM4_URL_PREFIX = "http://bk-itsm4.example.com/prod"

    mock_gen_headers = mocker.patch(
        "apigateway.components.bkitsm.gen_gateway_headers",
        side_effect=lambda: {"Content-Type": "application/json"},
    )
    mock_request = mocker.patch("apigateway.components.bkitsm.do_blueking_http_request", return_value={"ok": True})

    _call_bkitsm_api(mocker.Mock(), "/api/v1/demo/", {"k": "v"})
    assert mock_request.call_args.args[4]["X-Bk-Tenant-Id"] == "system"

    _call_bkitsm_api(mocker.Mock(), "/api/v1/demo/", {"k": "v"}, tenant_id="tenant-1")
    assert mock_request.call_args.args[4]["X-Bk-Tenant-Id"] == "tenant-1"

    assert mock_gen_headers.call_count == 2
    for call in mock_gen_headers.call_args_list:
        assert call == mocker.call()


def test_itsm_workflow_list_requires_results_shape():
    workflow_list = ItsmWorkflowList.from_response({"count": 1, "results": [{"form_schema": {"properties": {}}}]})

    assert len(workflow_list.workflows) == 1

    with pytest.raises(ValidationError):
        ItsmWorkflowList.from_response({"count": 1, "data": []})

    with pytest.raises(ValidationError):
        ItsmWorkflowList.from_response({"count": 1, "results": ["invalid"]})


def test_system_workflow_list_returns_empty_when_system_not_found(settings, mocker):
    settings.BK_ITSM4_URL_PREFIX = "http://bk-itsm4.example.com/prod"
    settings.BK_ITSM4_API_TIMEOUT = 30
    settings.BK_ITSM4_SYSTEM_TOKEN = ""

    mock_http_get = mocker.patch(
        "apigateway.components.bkitsm.http_get",
        return_value=(
            False,
            {
                "error": "status_code is 400, not 2xx!",
                "status_code": 400,
                "response_data": {
                    "result": False,
                    "code": "40000",
                    "message": "message text should not be parsed",
                    "data": {"detail": "message text should not be parsed"},
                },
            },
        ),
    )
    mock_http_get.__name__ = "http_get"

    result = system_workflow_list(system_id="bk-apigateway")

    assert result.is_registered is False
    assert result.count == 0
    assert result.workflows == []
    assert "ignored_error_status_codes" not in mock_http_get.call_args.kwargs


@pytest.mark.parametrize(
    "status_code, code",
    [
        (400, "40001"),
        (500, "40000"),
    ],
)
def test_system_workflow_list_keeps_unexpected_remote_error(settings, mocker, status_code, code):
    settings.BK_ITSM4_URL_PREFIX = "http://bk-itsm4.example.com/prod"
    settings.BK_ITSM4_API_TIMEOUT = 30
    settings.BK_ITSM4_SYSTEM_TOKEN = ""

    mock_http_get = mocker.patch(
        "apigateway.components.bkitsm.http_get",
        return_value=(
            False,
            {
                "error": f"status_code is {status_code}, not 2xx!",
                "status_code": status_code,
                "response_data": {"result": False, "code": code, "message": "remote error"},
            },
        ),
    )
    mock_http_get.__name__ = "http_get"

    with pytest.raises(error_codes.REMOTE_REQUEST_ERROR.__class__):
        system_workflow_list(system_id="bk-apigateway")


def test_itsm_form_model_update_result_extract_updated_fields():
    result = ItsmFormModelUpdateResult.from_response({"meta": {"fields": {"apply_reason": {}, "gateway_name": {}}}})

    assert result.updated_field_keys == frozenset({"apply_reason", "gateway_name"})


def test_itsm_approval_task_list_extracts_approver_from_real_payload():
    result = ItsmApprovalTaskList.from_response(
        {
            "items": [
                {
                    "id": "task-001",
                    "name": "审批节点: 任务[task-001]",
                    "activity_key": "activityobject_1",
                    "desc": "提单人自动审批同意",
                    "type": "APPROVE_TASK",
                    "status": "approve",
                    "status_display": "同意",
                    "operator": "admin",
                    "operator_type": "user",
                    "operator_at": "2026-01-01T00:00:00+08:00",
                    "current_processors": [],
                }
            ]
        }
    )

    assert result.get_actual_approver() == "admin"


def test_itsm_approval_task_list_uses_last_approved_user():
    result = ItsmApprovalTaskList.from_response(
        {
            "items": [
                {
                    "status": "approve",
                    "operator": "admin",
                    "operator_type": "user",
                },
                {
                    "status": "approve",
                    "operator": "admin_user",
                    "operator_type": "user",
                },
            ]
        }
    )

    assert result.get_actual_approver() == "admin_user"


def test_itsm_approval_task_list_returns_empty_when_last_approve_is_not_user():
    result = ItsmApprovalTaskList.from_response(
        {
            "items": [
                {
                    "status": "approve",
                    "operator": "admin",
                    "operator_type": "user",
                },
                {
                    "status": "approve",
                    "operator": "gateway-maintainers",
                    "operator_type": "group",
                },
            ]
        }
    )

    assert result.get_actual_approver() == ""


def test_itsm_approval_task_list_returns_empty_without_approve_task():
    result = ItsmApprovalTaskList.from_response(
        {
            "items": [
                {
                    "status": "reject",
                    "operator": "admin",
                    "operator_type": "user",
                }
            ]
        }
    )

    assert result.get_actual_approver() == ""


def test_itsm_approval_task_list_returns_empty_when_operator_blank():
    result = ItsmApprovalTaskList.from_response(
        {
            "items": [
                {
                    "status": "approve",
                    "operator": "  ",
                    "operator_type": "user",
                }
            ]
        }
    )

    assert result.get_actual_approver() == ""


def test_itsm_approval_task_list_returns_empty_when_ticket_revoked():
    result = ItsmApprovalTaskList.from_response(
        {
            "items": [
                {
                    "id": "task-001",
                    "type": "APPROVE_TASK",
                    "status": "revoke",
                    "status_display": "撤销",
                    "operator": None,
                    "operator_type": None,
                    "operator_at": None,
                    "current_processors": [],
                }
            ]
        }
    )

    assert result.get_actual_approver() == ""


def test_itsm_approval_task_list_returns_empty_when_operator_null():
    result = ItsmApprovalTaskList.from_response(
        {
            "items": [
                {
                    "status": "approve",
                    "operator": None,
                    "operator_type": "user",
                }
            ]
        }
    )

    assert result.get_actual_approver() == ""


def test_itsm_approval_task_list_ignores_non_approve_after_user_approve():
    result = ItsmApprovalTaskList.from_response(
        {
            "items": [
                {
                    "status": "approve",
                    "operator": "admin",
                    "operator_type": "user",
                },
                {
                    "status": "running",
                    "operator": "admin",
                    "operator_type": "user",
                },
            ]
        }
    )

    assert result.get_actual_approver() == "admin"


def test_itsm_approval_task_list_requires_items_list():
    with pytest.raises(ValidationError):
        ItsmApprovalTaskList.from_response({"items": {}})


def test_create_ticket_prefers_system_token(settings, mocker):
    settings.BK_ITSM4_URL_PREFIX = "http://bk-itsm4.example.com/prod"
    settings.BK_ITSM4_API_TIMEOUT = 30
    settings.BK_ITSM4_SYSTEM_TOKEN = "fallback-token"

    mock_call = mocker.patch("apigateway.components.bkitsm._call_bkitsm_api", return_value={"id": "t-001"})

    create_ticket(
        workflow_key="wf-001",
        form_data={"ticket__title": "test"},
        system_id="bk_apigateway",
        system_token="explicit-token",
        tenant_id="tenant-1",
    )

    _, kwargs = mock_call.call_args
    assert kwargs["more_headers"] == {"SYSTEM-TOKEN": "explicit-token"}
    assert kwargs["tenant_id"] == "tenant-1"


def test_create_ticket_fallback_to_global_token(settings, mocker):
    settings.BK_ITSM4_URL_PREFIX = "http://bk-itsm4.example.com/prod"
    settings.BK_ITSM4_API_TIMEOUT = 30
    settings.BK_ITSM4_SYSTEM_TOKEN = "fallback-token"

    mock_call = mocker.patch("apigateway.components.bkitsm._call_bkitsm_api", return_value={"id": "t-001"})

    create_ticket(
        workflow_key="wf-001",
        form_data={"ticket__title": "test"},
        system_id="bk_apigateway",
    )

    _, kwargs = mock_call.call_args
    assert kwargs["more_headers"] == {"SYSTEM-TOKEN": "fallback-token"}


def test_cancel_ticket(settings, mocker):
    settings.BK_ITSM4_API_TIMEOUT = 30
    settings.BK_ITSM4_SYSTEM_TOKEN = "fallback-token"
    mock_call = mocker.patch(
        "apigateway.components.bkitsm._call_bkitsm_api",
        return_value={"result": True},
    )

    result = cancel_ticket(
        system_id="bk-apigateway",
        ticket_id="t-001",
        system_token="explicit-token",
        tenant_id="tenant-1",
    )

    args, kwargs = mock_call.call_args
    assert args[1] == "/api/v1/tickets/revoked/"
    assert args[2] == {
        "system_id": "bk-apigateway",
        "ticket_id": "t-001",
    }
    assert kwargs["more_headers"] == {"SYSTEM-TOKEN": "explicit-token"}
    assert kwargs["timeout"] == 30
    assert kwargs["tenant_id"] == "tenant-1"
    assert result is True


def test_list_system_tickets(settings, mocker):
    settings.BK_ITSM4_API_TIMEOUT = 30
    settings.BK_ITSM4_SYSTEM_TOKEN = "fallback-token"
    mock_call = mocker.patch(
        "apigateway.components.bkitsm._call_bkitsm_api",
        return_value={
            "results": [
                {"id": "t-001", "status": "finished", "approve_result": True, "form_data": {}},
                {"id": "t-002", "status": "running", "approve_result": False},
            ],
            "page": 1,
            "page_size": 2,
            "count": 2,
        },
    )

    tickets = list_system_tickets(
        system_id="bk-apigateway",
        ticket_ids=["t-001", "t-002"],
        system_token="token",
        tenant_id="tenant-1",
    )

    args, kwargs = mock_call.call_args
    assert args[1] == "/api/v1/system_ticket/list/"
    assert args[2] == {"system_id": "bk-apigateway", "id__in": "t-001,t-002", "page": 1, "page_size": 2}
    assert kwargs["more_headers"] == {"SYSTEM-TOKEN": "token"}
    assert kwargs["timeout"] == 30
    assert kwargs["tenant_id"] == "tenant-1"
    assert tickets == [
        ItsmTicket(id="t-001", status=ItsmTicket.FINISHED_STATUS, approve_result=True),
        ItsmTicket(id="t-002", status="running", approve_result=False),
    ]


def test_itsm_ticket_normalizes_status_case():
    assert ItsmTicket(id="t-001", status="FINISHED").status == ItsmTicket.FINISHED_STATUS


def test_itsm_ticket_list_coerces_numeric_id():
    tickets = ItsmTicketList.from_response(
        {
            "results": [
                {"id": 102025092210362600001802, "status": "FINISHED", "approve_result": True},
                {"id": "t-002", "status": "running"},
            ]
        }
    ).results

    assert [ticket.id for ticket in tickets] == ["102025092210362600001802", "t-002"]
    assert tickets[0].status == ItsmTicket.FINISHED_STATUS
    assert tickets[0].approve_result is True


def test_list_system_tickets_keeps_absent_approve_result(mocker):
    mocker.patch(
        "apigateway.components.bkitsm._call_bkitsm_api",
        return_value={
            "results": [
                {"id": "t-001", "status": "running", "approve_result": None},
                {"id": "t-002", "status": "finished"},
            ],
        },
    )

    tickets = list_system_tickets(system_id="bk-apigateway", ticket_ids=["t-001", "t-002"])

    assert [ticket.approve_result for ticket in tickets] == [None, None]


@pytest.mark.parametrize(
    "system_token, global_token, expected",
    [
        ("token", "fallback-token", {"SYSTEM-TOKEN": "token"}),
        ("", "fallback-token", {"SYSTEM-TOKEN": "fallback-token"}),
        ("", "", {}),
    ],
)
def test_build_system_token_headers(settings, system_token, global_token, expected):
    settings.BK_ITSM4_SYSTEM_TOKEN = global_token

    assert _build_system_token_headers(system_token) == expected


def test_update_form_model_fallback_to_global_token(settings, mocker):
    settings.BK_ITSM4_URL_PREFIX = "http://bk-itsm4.example.com/prod"
    settings.BK_ITSM4_API_TIMEOUT = 30
    settings.BK_ITSM4_SYSTEM_TOKEN = "fallback-token"

    mock_call = mocker.patch(
        "apigateway.components.bkitsm._call_bkitsm_api",
        return_value={"meta": {"fields": {"apply_reason": {}}}},
    )

    result = update_form_model(
        key="fm-001",
        name="bk-apigateway",
        meta={"fields": {}},
        system_id="bk-apigateway",
    )

    _, kwargs = mock_call.call_args
    assert kwargs["more_headers"] == {"SYSTEM-TOKEN": "fallback-token"}
    assert result.updated_field_keys == frozenset({"apply_reason"})


def test_list_approval_tasks(settings, mocker):
    settings.BK_ITSM4_URL_PREFIX = "http://bk-itsm4.example.com/prod"
    settings.BK_ITSM4_API_TIMEOUT = 30

    mock_call = mocker.patch(
        "apigateway.components.bkitsm._call_bkitsm_api",
        return_value={
            "items": [
                {
                    "status": "approve",
                    "operator": "admin",
                    "operator_type": "user",
                }
            ]
        },
    )

    result = list_approval_tasks("t-001", tenant_id="tenant-1")

    args, kwargs = mock_call.call_args
    assert args[1] == "/api/v1/approval_tasks/"
    assert args[2] == {"ticket_id": "t-001"}
    assert kwargs["timeout"] == 30
    assert kwargs["tenant_id"] == "tenant-1"
    assert result.get_actual_approver() == "admin"
