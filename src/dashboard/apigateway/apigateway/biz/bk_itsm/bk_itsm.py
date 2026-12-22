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
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

from celery import signature
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.mcp_server.constants import (
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
)
from apigateway.apps.mcp_server.models import MCPServerAppPermission, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import (
    GATEWAY_BACKFILL_TASK_NAME,
    MCP_BACKFILL_TASK_NAME,
    ApplyStatusEnum,
    FormattedGrantDimensionEnum,
)
from apigateway.apps.permission.models import AppPermissionApply
from apigateway.biz.audit import Auditor
from apigateway.biz.mcp_server import MCPServerHandler, MCPServerPermissionHandler
from apigateway.biz.mcp_server.permission import MCP_SERVER_AUTO_APPROVE_HANDLER
from apigateway.biz.permission import PermissionDimensionManager
from apigateway.common.error_codes import error_codes
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper
from apigateway.utils.crypto import secrets_match
from apigateway.utils.django import get_model_dict
from apigateway.utils.time import now_datetime

logger = logging.getLogger(__name__)

ITSM_PERMISSION_APPROVAL_HANDLER = "itsm"
# 有界入队重试（总额外等待上限约 1.9s），扛住瞬时 broker 抖动且避免阻塞回调请求
ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY = {
    "max_retries": 3,
    "interval_start": 0.2,
    "interval_step": 0.5,
    "interval_max": 1.0,
}


class ItsmApprovalOutcome(str, Enum):
    """ITSM 工单终态：通过 / 驳回 / 取消"""

    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELED = "canceled"


@dataclass(frozen=True)
class ItsmResolvedResult:
    """解析后的 ITSM 审批结果；canceled 时 operated_by 为取消操作人"""

    outcome: ItsmApprovalOutcome
    operated_by: str = ""


class ItsmCallbackResultHandler:
    """处理 ITSM 回调审批结果"""

    def handle(self, ticket: Dict[str, Any], callback_token: str):
        form_data = ticket["form_data"]
        ticket_id = ticket["id"]
        approve_result = ticket["approve_result"]
        apply_record_id = form_data["apply_record_id"]
        result = self._resolve_callback_result(approve_result, ticket_id)
        is_mcp_server = form_data["grant_dimension"] == FormattedGrantDimensionEnum.MCP_SERVER.value

        with transaction.atomic():
            if is_mcp_server:
                apply = self._lock_mcp_server_apply(apply_record_id)
                if not apply:
                    return
                self._validate_callback_token(
                    local_callback_token=apply.itsm_callback_token,
                    callback_token=callback_token,
                    log_prefix="ITSM mcp",
                    log_id_field="apply_id",
                    log_id_value=apply_record_id,
                )
                self._apply_mcp_server_approval(apply, ticket_id, result)
                return

            apply = self._lock_gateway_apply(apply_record_id)
            if not apply:
                return
            self._validate_callback_token(
                local_callback_token=apply.itsm_callback_token,
                callback_token=callback_token,
                log_prefix="ITSM gateway",
                log_id_field="record_id",
                log_id_value=apply_record_id,
            )
            self._apply_gateway_approval(apply, apply_record_id, ticket_id, result)

    def handle_synced_result(
        self,
        is_mcp_server: bool,
        apply_record_id: int,
        ticket_id: str,
        result: ItsmResolvedResult,
    ):
        """处理主动查询 ITSM 得到的审批结果，不校验回调 token"""
        with transaction.atomic():
            if is_mcp_server:
                apply = self._lock_mcp_server_apply(apply_record_id)
                if not apply:
                    return
                self._apply_mcp_server_approval(apply, ticket_id, result)
                return

            apply = self._lock_gateway_apply(apply_record_id)
            if not apply:
                return
            self._apply_gateway_approval(apply, apply_record_id, ticket_id, result)

    @staticmethod
    def _lock_gateway_apply(apply_record_id: int) -> Optional[AppPermissionApply]:
        apply = (
            AppPermissionApply.objects.select_for_update()
            .select_related("gateway")
            .filter(apply_record_id=apply_record_id)
            .first()
        )
        if not apply:
            logger.info("Gateway apply already consumed or not found, record_id=%s", apply_record_id)
        return apply

    @staticmethod
    def _lock_mcp_server_apply(apply_record_id: int) -> Optional[MCPServerAppPermissionApply]:
        apply = (
            MCPServerAppPermissionApply.objects.select_for_update()
            .filter(id=apply_record_id)
            .select_related("mcp_server")
            .first()
        )
        if not apply:
            logger.info("MCP apply already consumed or not found, apply_id=%s", apply_record_id)
        return apply

    @staticmethod
    def _mask_token(token: str) -> str:
        if not token:
            return ""
        if len(token) <= 8:
            return "****"
        return f"{token[:4]}****{token[-4:]}"

    @staticmethod
    def _validate_callback_token(
        local_callback_token: str,
        callback_token: str,
        log_prefix: str,
        log_id_field: str,
        log_id_value: int,
    ):
        # 校验回调 token: 为空或不一致，则抛出异常；仅回调入口调用
        if not secrets_match(callback_token, local_callback_token):
            logger.warning(
                "%s callback token mismatch, %s=%s, local_callback_token=%s",
                log_prefix,
                log_id_field,
                log_id_value,
                ItsmCallbackResultHandler._mask_token(local_callback_token),
            )
            raise error_codes.INVALID_ARGUMENT.format("invalid callback_token")

    @staticmethod
    def _validate_ticket_id(
        local_ticket_id: str,
        callback_ticket_id: str,
        log_prefix: str,
        log_id_field: str,
        log_id_value: int,
    ):
        # 校验 ticket_id: 为空或不一致，则抛出异常
        if not local_ticket_id or local_ticket_id != callback_ticket_id:
            logger.warning(
                "%s callback ticket mismatch, %s=%s, local_ticket_id=%s, callback_ticket_id=%s",
                log_prefix,
                log_id_field,
                log_id_value,
                local_ticket_id,
                callback_ticket_id,
            )
            raise error_codes.INVALID_ARGUMENT.format("ticket id mismatch")

    @staticmethod
    def _backfill_ticket_id_if_empty(apply, ticket_id: str):
        if not apply.itsm_ticket_id:
            apply.itsm_ticket_id = ticket_id
            apply.save(update_fields=["itsm_ticket_id"])

    @staticmethod
    def _resolve_callback_result(approve_result: bool, ticket_id: str) -> ItsmResolvedResult:
        # ITSM 取消工单时以 approve_result=false 回调，需借助取消标记与审批驳回区分。
        # 已知限制：标记存在时，审批驳回会落库为已取消；取消请求超时或失败后标记仍保留至 TTL。
        # Redis 不可用且回调先到时仍落库为驳回。
        if approve_result:
            return ItsmResolvedResult(ItsmApprovalOutcome.APPROVED)

        canceled_by = ItsmPermissionApplyHelper.get_canceling_operator(ticket_id)
        if canceled_by:
            return ItsmResolvedResult(ItsmApprovalOutcome.CANCELED, operated_by=canceled_by)
        return ItsmResolvedResult(ItsmApprovalOutcome.REJECTED)

    @staticmethod
    def _enqueue_approver_backfill_task(celery_task, task_kwargs: Dict[str, Any]):
        # ticket_id 为空时跳过入队
        if not task_kwargs.get("ticket_id"):
            logger.warning(
                "skip enqueue itsm approver backfill task because ticket_id is empty, task_kwargs=%s",
                task_kwargs,
            )
            return

        def _safe_apply_async():
            try:
                celery_task.apply_async(
                    kwargs=task_kwargs,
                    ignore_result=True,
                    retry=True,
                    retry_policy=ITSM_APPROVER_BACKFILL_ENQUEUE_RETRY_POLICY,
                )
            except Exception:
                logger.warning(
                    "enqueue itsm approver backfill task failed, task_kwargs=%s",
                    task_kwargs,
                    exc_info=True,
                )

        transaction.on_commit(_safe_apply_async)

    def _apply_gateway_approval(
        self,
        apply: AppPermissionApply,
        apply_record_id: int,
        ticket_id: str,
        result: ItsmResolvedResult,
    ):
        self._backfill_ticket_id_if_empty(apply, ticket_id)
        self._validate_ticket_id(
            local_ticket_id=apply.itsm_ticket_id,
            callback_ticket_id=ticket_id,
            log_prefix="ITSM gateway",
            log_id_field="record_id",
            log_id_value=apply_record_id,
        )

        if apply.status != ApplyStatusEnum.PENDING.value:
            logger.info(
                "Ignore repeated gateway callback, record_id=%s, current_status=%s",
                apply_record_id,
                apply.status,
            )
            return

        if result.outcome == ItsmApprovalOutcome.CANCELED:
            PermissionDimensionManager.cancel_permission_apply(
                apply, result.operated_by or ITSM_PERMISSION_APPROVAL_HANDLER
            )
            logger.info("ITSM gateway cancel callback handled: record_id=%s, ticket_id=%s", apply_record_id, ticket_id)
            return

        status_value = (
            ApplyStatusEnum.APPROVED.value
            if result.outcome == ItsmApprovalOutcome.APPROVED
            else ApplyStatusEnum.REJECTED.value
        )
        manager = PermissionDimensionManager.get_manager(apply.grant_dimension)
        manager.handle_permission_apply(
            gateway=apply.gateway,
            apply=apply,
            status=status_value,
            comment="",
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            part_resource_ids=None,
        )

        self._enqueue_approver_backfill_task(
            signature(GATEWAY_BACKFILL_TASK_NAME),
            task_kwargs={
                "grant_dimension": apply.grant_dimension,
                "record_id": apply_record_id,
                "ticket_id": ticket_id,
            },
        )
        apply.delete()

        logger.info(
            "ITSM gateway approval result handled: record_id=%s, outcome=%s, ticket_id=%s",
            apply_record_id,
            result.outcome.value,
            ticket_id,
        )

    def _apply_mcp_server_approval(
        self,
        apply: MCPServerAppPermissionApply,
        ticket_id: str,
        result: ItsmResolvedResult,
    ):
        apply_record_id = apply.id
        self._backfill_ticket_id_if_empty(apply, ticket_id)
        self._validate_ticket_id(
            local_ticket_id=apply.itsm_ticket_id,
            callback_ticket_id=ticket_id,
            log_prefix="ITSM mcp",
            log_id_field="apply_id",
            log_id_value=apply_record_id,
        )

        if apply.status != MCPServerAppPermissionApplyStatusEnum.PENDING.value:
            logger.info(
                "Ignore repeated mcp callback, apply_id=%s, current_status=%s",
                apply_record_id,
                apply.status,
            )
            return

        if result.outcome == ItsmApprovalOutcome.CANCELED:
            MCPServerPermissionHandler.cancel_apply(apply, result.operated_by or ITSM_PERMISSION_APPROVAL_HANDLER)
            logger.info("ITSM mcp cancel callback handled: apply_id=%s, ticket_id=%s", apply_record_id, ticket_id)
            return

        approved = result.outcome == ItsmApprovalOutcome.APPROVED
        verified_resource_version = None
        if approved and apply.is_auto_approve:
            verified_resource_version = MCPServerHandler.get_auto_approve_resource_version(apply.mcp_server_id)
            if verified_resource_version is None:
                data_before = get_model_dict(apply)
                apply.status = MCPServerAppPermissionApplyStatusEnum.REJECTED.value
                apply.handled_by = MCP_SERVER_AUTO_APPROVE_HANDLER
                apply.handled_time = now_datetime()
                apply.comment = str(_("免审批资格已失效，请重新提交申请"))
                apply.save(update_fields=["status", "handled_by", "handled_time", "comment"])
                Auditor.record_mcp_server_permission_op_success(
                    op_type=OpTypeEnum.MODIFY,
                    username=MCP_SERVER_AUTO_APPROVE_HANDLER,
                    gateway_id=apply.mcp_server.gateway_id,
                    instance_id=apply.id,
                    instance_name=apply.bk_app_code,
                    data_before=data_before,
                    data_after=get_model_dict(apply),
                    comment="免审批资格已失效，拒绝 MCP Server 权限申请",
                )
                logger.warning(
                    "Reject ITSM auto-approve mcp server apply because eligibility is no longer valid: "
                    "apply_id=%s, mcp_server_id=%s, ticket_id=%s",
                    apply_record_id,
                    apply.mcp_server_id,
                    ticket_id,
                )
                return

        status_value = (
            MCPServerAppPermissionApplyStatusEnum.APPROVED.value
            if approved
            else MCPServerAppPermissionApplyStatusEnum.REJECTED.value
        )
        apply.status = status_value
        apply.handled_by = ITSM_PERMISSION_APPROVAL_HANDLER
        apply.handled_time = now_datetime()
        apply.save(update_fields=["status", "handled_by", "handled_time"])

        if approved:
            MCPServerAppPermission.objects.save_permission(
                mcp_server_id=apply.mcp_server_id,
                bk_app_code=apply.bk_app_code,
                grant_type=MCPServerAppPermissionGrantTypeEnum.APPLY.value,
                expire_days=None,
            )
            if verified_resource_version is not None:
                MCPServerHandler.sync_permissions(
                    apply.mcp_server_id,
                    resource_version=verified_resource_version,
                )
            else:
                MCPServerHandler.sync_permissions(apply.mcp_server_id)

        self._enqueue_approver_backfill_task(
            signature(MCP_BACKFILL_TASK_NAME),
            task_kwargs={
                "apply_id": apply.id,
                "ticket_id": ticket_id,
            },
        )

        logger.info(
            "ITSM mcp server approval result handled: apply_id=%s, outcome=%s, ticket_id=%s",
            apply_record_id,
            result.outcome.value,
            ticket_id,
        )
