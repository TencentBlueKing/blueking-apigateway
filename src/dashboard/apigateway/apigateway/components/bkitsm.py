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
import logging
from typing import Any, ClassVar, Dict, Optional

from django.conf import settings
from pydantic import BaseModel, Field, field_validator

from apigateway.utils.url import url_join

from .http import http_get, http_post
from .utils import do_blueking_http_request, gen_gateway_headers

logger = logging.getLogger(__name__)

SYSTEM_TICKET_LIST_MAX_PAGE_SIZE = 50


class ItsmSystemNotFoundError(Exception):
    """ITSM system has not been registered yet."""


class ItsmWorkflow(BaseModel):
    form_schema: Dict[str, Any]


class ItsmWorkflowList(BaseModel):
    count: int
    results: list[ItsmWorkflow]

    @classmethod
    def empty(cls) -> "ItsmWorkflowList":
        return cls(count=0, results=[])

    @classmethod
    def from_response(cls, resp: Any) -> "ItsmWorkflowList":
        return cls.model_validate(resp)

    @property
    def workflows(self) -> list[ItsmWorkflow]:
        return self.results

    @property
    def is_registered(self) -> bool:
        return self.count > 0


class ItsmFormModelMeta(BaseModel):
    fields: Dict[str, Any]


class ItsmFormModelUpdateResult(BaseModel):
    meta: ItsmFormModelMeta

    @classmethod
    def from_response(cls, resp: Any) -> "ItsmFormModelUpdateResult":
        return cls.model_validate(resp)

    @property
    def updated_field_keys(self) -> frozenset[str]:
        return frozenset(self.meta.fields.keys())


class ItsmApprovalTask(BaseModel):
    """ITSM 审批任务。只建模回填审批人需要的字段，其余响应字段忽略。"""

    APPROVED_STATUS: ClassVar[str] = "approve"
    USER_OPERATOR_TYPE: ClassVar[str] = "user"

    status: str = ""
    operator: Optional[str] = None
    operator_type: Optional[str] = None


class ItsmApprovalTaskList(BaseModel):
    items: list[ItsmApprovalTask] = Field(default_factory=list)

    @classmethod
    def from_response(cls, resp: Any) -> "ItsmApprovalTaskList":
        return cls.model_validate(resp or {})

    def get_actual_approver(self) -> str:
        """取 items 中最后一个同意任务的用户操作人；不满足则返回空串。"""
        approved_tasks = [task for task in self.items if task.status == ItsmApprovalTask.APPROVED_STATUS]
        if not approved_tasks:
            return ""

        last_approved = approved_tasks[-1]
        if last_approved.operator_type != ItsmApprovalTask.USER_OPERATOR_TYPE:
            return ""

        return (last_approved.operator or "").strip()


class ItsmTicket(BaseModel):
    """ITSM 工单。只建模状态对账需要的字段，其余响应字段忽略。"""

    FINISHED_STATUS: ClassVar[str] = "finished"
    REVOKED_STATUS: ClassVar[str] = "revoked"
    TERMINATED_STATUS: ClassVar[str] = "terminated"

    id: str
    status: str = ""
    approve_result: bool = False

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_status(cls, value: Any) -> str:
        # 列表接口返回小写，详情接口返回大写，统一按小写比较
        return str(value or "").lower()


class ItsmTicketList(BaseModel):
    results: list[ItsmTicket] = Field(default_factory=list)

    @classmethod
    def from_response(cls, resp: Any) -> "ItsmTicketList":
        return cls.model_validate(resp or {})


def _call_bkitsm_api(
    http_func,
    path: str,
    data: Optional[Dict[str, Any]] = None,
    more_headers: Optional[Dict[str, str]] = None,
    timeout: int = 30,
    keep_json_content_type: bool = True,
    **kwargs,
) -> Any:
    """
    统一调用 bk-itsm4 网关 API
    """
    headers = gen_gateway_headers(with_operation_tenant_headers=True)
    if not keep_json_content_type:
        headers.pop("Content-Type", None)
    if more_headers:
        headers.update(more_headers)

    url = url_join(settings.BK_ITSM4_URL_PREFIX, path)

    return do_blueking_http_request("bkitsm", http_func, url, data, headers, timeout, **kwargs)


def system_migrate(workflow_template: Dict[str, Any]) -> Dict[str, Any]:
    """
    在 ITSM 中通过模板导入系统初始化资源

    调用接口: system_migrate (POST)
    路径: /api/v1/system/migrate/
    """
    template_content = json.dumps(workflow_template, ensure_ascii=False, indent=2).encode("utf-8")

    return _call_bkitsm_api(
        http_post,
        "/api/v1/system/migrate/",
        data=None,
        timeout=180,
        keep_json_content_type=False,
        files={"file": template_content},
    )


def _system_workflow_list_http_get(system_id: str):
    def request(*args, **kwargs):
        ok, resp_data = http_get(*args, **kwargs)
        if not ok:
            response_data = resp_data.get("response_data") or {}
            try:
                raw_code = response_data.get("code")
                code = int(raw_code) if raw_code is not None else None
            except TypeError, ValueError:
                code = None

            if resp_data.get("status_code") == 400 and code == 40000:
                raise ItsmSystemNotFoundError(f"ITSM system does not exist, system_id={system_id}")

        return ok, resp_data

    request.__name__ = http_get.__name__
    return request


def system_workflow_list(
    system_id: str,
    system_token: str = "",
    page: int = 1,
    page_size: int = 100,
) -> ItsmWorkflowList:
    """
    获取 ITSM 系统下的流程列表

    调用接口: system_workflow_list (GET)
    路径: /api/v1/system_workflow/list/

    系统尚未注册时 ITSM 会返回 HTTP 400 且 code=40000，按未注册（空列表）处理。
    """
    data = {
        "system_id": system_id,
        "page": page,
        "page_size": page_size,
    }

    more_headers = {}
    if system_token:
        more_headers["SYSTEM-TOKEN"] = system_token
    elif settings.BK_ITSM4_SYSTEM_TOKEN:
        more_headers["SYSTEM-TOKEN"] = settings.BK_ITSM4_SYSTEM_TOKEN

    try:
        resp = _call_bkitsm_api(
            _system_workflow_list_http_get(system_id),
            "/api/v1/system_workflow/list/",
            data,
            more_headers=more_headers,
            timeout=settings.BK_ITSM4_API_TIMEOUT,
        )
    except ItsmSystemNotFoundError:
        logger.info("ITSM system not found, treat as not registered, system_id=%s", system_id)
        return ItsmWorkflowList.empty()

    return ItsmWorkflowList.from_response(resp)


def update_form_model(
    key: str,
    name: str,
    meta: Dict[str, Any],
    desc: str = "",
    app_id: str = "",
    system_id: str = "",
) -> ItsmFormModelUpdateResult:
    """
    更新 ITSM 表单模型

    调用接口: form_models_update (POST)
    路径: /api/v1/form_models/update/
    """
    data: Dict[str, Any] = {
        "key": key,
        "name": name,
        "meta": meta,
    }
    if desc:
        data["desc"] = desc
    if app_id:
        data["app_id"] = app_id
    if system_id:
        data["system_id"] = system_id

    more_headers = {}
    if system_id and settings.BK_ITSM4_SYSTEM_TOKEN:
        more_headers["SYSTEM-TOKEN"] = settings.BK_ITSM4_SYSTEM_TOKEN

    resp = _call_bkitsm_api(
        http_post,
        "/api/v1/form_models/update/",
        data,
        more_headers=more_headers,
        timeout=settings.BK_ITSM4_API_TIMEOUT,
    )
    return ItsmFormModelUpdateResult.from_response(resp)


def create_ticket(
    workflow_key: str,
    form_data: Dict[str, Any],
    operator: str = "",
    callback_url: str = "",
    callback_token: str = "",
    system_id: str = "",
    system_token: str = "",
    options: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    在 ITSM 中创建工单

    调用接口: ticket_create (POST)
    路径: /api/v1/ticket/create/
    """
    data: Dict[str, Any] = {
        "workflow_key": workflow_key,
        "form_data": form_data,
    }
    if operator:
        data["operator"] = operator
    if callback_url:
        data["callback_url"] = callback_url
    if callback_token:
        data["callback_token"] = callback_token
    if system_id:
        data["system_id"] = system_id
    if options:
        data["options"] = options

    more_headers = {}
    if system_token:
        more_headers["SYSTEM-TOKEN"] = system_token
    elif system_id and settings.BK_ITSM4_SYSTEM_TOKEN:
        more_headers["SYSTEM-TOKEN"] = settings.BK_ITSM4_SYSTEM_TOKEN

    return _call_bkitsm_api(
        http_post,
        "/api/v1/ticket/create/",
        data,
        more_headers=more_headers,
        timeout=settings.BK_ITSM4_API_TIMEOUT,
    )


def cancel_ticket(
    system_id: str,
    ticket_id: str,
    system_token: str = "",
) -> bool:
    """
    撤销 ITSM 工单

    调用接口: tickets_revoked (POST)
    路径: /api/v1/tickets/revoked/
    """
    more_headers = {}
    if system_token:
        more_headers["SYSTEM-TOKEN"] = system_token
    elif settings.BK_ITSM4_SYSTEM_TOKEN:
        more_headers["SYSTEM-TOKEN"] = settings.BK_ITSM4_SYSTEM_TOKEN

    resp = _call_bkitsm_api(
        http_post,
        "/api/v1/tickets/revoked/",
        {
            "system_id": system_id,
            "ticket_id": ticket_id,
        },
        more_headers=more_headers,
        timeout=settings.BK_ITSM4_API_TIMEOUT,
    )
    return bool(resp and resp.get("result"))


def list_system_tickets(system_id: str, ticket_ids: list[str], system_token: str = "") -> list[ItsmTicket]:
    """
    按工单 ID 批量查询系统下的工单，调用方负责按 SYSTEM_TICKET_LIST_MAX_PAGE_SIZE 分批

    调用接口: system_ticket_list (GET)
    路径: /api/v1/system_ticket/list/
    """
    if not ticket_ids:
        return []
    if len(ticket_ids) > SYSTEM_TICKET_LIST_MAX_PAGE_SIZE:
        raise ValueError(f"ticket_ids exceeds the max page size {SYSTEM_TICKET_LIST_MAX_PAGE_SIZE}")

    more_headers = {}
    if system_token:
        more_headers["SYSTEM-TOKEN"] = system_token
    elif settings.BK_ITSM4_SYSTEM_TOKEN:
        more_headers["SYSTEM-TOKEN"] = settings.BK_ITSM4_SYSTEM_TOKEN

    resp = _call_bkitsm_api(
        http_get,
        "/api/v1/system_ticket/list/",
        {
            "system_id": system_id,
            "id__in": ",".join(ticket_ids),
            "page": 1,
            "page_size": len(ticket_ids),
        },
        more_headers=more_headers,
        timeout=settings.BK_ITSM4_API_TIMEOUT,
    )
    return ItsmTicketList.from_response(resp).results


def list_approval_tasks(ticket_id: str) -> ItsmApprovalTaskList:
    """
    按工单 ID 查询审批任务列表，用于回填真实审批人。

    调用接口: approval_tasks (POST)
    路径: /api/v1/approval_tasks/
    """
    resp = _call_bkitsm_api(
        http_post,
        "/api/v1/approval_tasks/",
        {"ticket_id": ticket_id},
        timeout=settings.BK_ITSM4_API_TIMEOUT,
    )
    return ItsmApprovalTaskList.from_response(resp)
