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
import secrets
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional

from django.conf import settings
from django.utils.translation import gettext as _

from apigateway.apps.bk_itsm.constants import DEFAULT_ITSM_SYSTEM_CODE
from apigateway.apps.bk_itsm.models import ItsmSystemConfig
from apigateway.apps.permission.constants import FormattedGrantDimensionEnum
from apigateway.common.error_codes import error_codes
from apigateway.common.tenant.constants import TENANT_ID_OPERATION
from apigateway.components.bkitsm import cancel_ticket, create_ticket
from apigateway.utils.redis_utils import get_default_redis_client
from apigateway.utils.string import strip_template_ref_prefix
from apigateway.utils.url import url_join

if TYPE_CHECKING:
    import redis

logger = logging.getLogger(__name__)

# ITSM 取消工单时会同步回调审批结果，回调据此标记识别取消及其操作人
ITSM_TICKET_CANCELING_KEY = "bk_apigw:itsm_ticket_canceling:{ticket_id}"


class ItsmPermissionApplyHelper:
    """
    ITSM 权限申请辅助类
    用于在权限申请时创建 ITSM 工单
    """

    @staticmethod
    def build_ticket_url(ticket_id: str) -> str:
        ticket_id = str(ticket_id or "").strip()
        if not ticket_id:
            return ""

        template = settings.BK_ITSM4_TICKET_URL_TEMPLATE
        if not template:
            return ""

        return template.format(ticket_id=ticket_id)

    def __init__(self, system_code: str = DEFAULT_ITSM_SYSTEM_CODE):
        self.system_code = system_code
        self._config: Optional[ItsmSystemConfig] = None

    @property
    def config(self) -> ItsmSystemConfig:
        if self._config is None:
            try:
                self._config = ItsmSystemConfig.objects.get(system_code=self.system_code)
            except ItsmSystemConfig.DoesNotExist:
                raise error_codes.FAILED_PRECONDITION.format(
                    f"ITSM system config not found for {self.system_code}, please run register_to_itsm command first."
                )
        return self._config

    def is_ready(self) -> bool:
        """检查 ITSM 集成是否已就绪"""
        try:
            if self._config is None:
                self._config = ItsmSystemConfig.objects.get(system_code=self.system_code)
            cfg = self._config
            workflow_key_map = cfg.workflow_key_map or {}
            gateway_workflow_configured = bool(workflow_key_map.get("gateway"))
            resource_workflow_configured = bool(workflow_key_map.get("resource"))
            ready = cfg.is_registered and gateway_workflow_configured and resource_workflow_configured
            if not ready:
                logger.warning(
                    "ITSM integration is not ready: system_code=%s, is_registered=%s, "
                    "gateway_workflow_configured=%s, resource_workflow_configured=%s; "
                    "run register_to_itsm and check workflow mappings",
                    self.system_code,
                    cfg.is_registered,
                    gateway_workflow_configured,
                    resource_workflow_configured,
                )
            return ready
        except ItsmSystemConfig.DoesNotExist:
            logger.warning(
                "ITSM integration is not ready: system config not found, system_code=%s; run register_to_itsm",
                self.system_code,
            )
            return False
        except Exception:
            logger.warning(
                "Failed to check ITSM integration readiness, system_code=%s", self.system_code, exc_info=True
            )
            return False

    @staticmethod
    def generate_callback_token() -> str:
        """生成高熵回调 token"""
        return secrets.token_urlsafe(24)

    def create_permission_apply_ticket(
        self,
        bk_app_code: str,
        gateway_name: str,
        grant_dimension: str,
        apply_resource_names: List[str],
        applied_by: str = "",
        apply_record_id: int = 0,
        apply_reason: str = "",
        approvers: Optional[List[str]] = None,
        callback_token: str = "",
        tenant_id: str = TENANT_ID_OPERATION,
        is_auto_approve: bool = False,
    ) -> Dict[str, Any]:
        """
        创建网关权限申请 ITSM 工单

        :param bk_app_code: 申请权限的应用代码
        :param gateway_name: 网关名称
        :param grant_dimension: 授权维度 (gateway/resource/mcp_server)
        :param apply_resource_names: 申请的资源名称列表
        :param applied_by: 申请人（必填且不能为空）
        :param apply_record_id: 权限申请记录 ID
        :param apply_reason: 权限申请理由
        :param approvers: 审批人列表（必填且不能为空）
        :param is_auto_approve: MCP Server 是否按免审批路径提单
        :return: ITSM 工单创建响应
        """
        if not self.is_ready():
            raise error_codes.FAILED_PRECONDITION.format(
                "ITSM integration is not ready, please check system registration."
            )

        normalized_applied_by = str(applied_by).strip()
        if not normalized_applied_by:
            raise error_codes.FAILED_PRECONDITION.format("ITSM applied_by is required and cannot be empty.")

        normalized_approvers = [str(username).strip() for username in (approvers or []) if str(username).strip()]
        if not normalized_approvers:
            raise error_codes.FAILED_PRECONDITION.format("ITSM approvers is required and cannot be empty.")

        normalized_apply_reason = str(apply_reason or "").strip()
        apply_resources = self._build_apply_resources_display(
            grant_dimension=grant_dimension,
            gateway_name=gateway_name,
            apply_resource_names=apply_resource_names,
        )

        title = self._build_ticket_title(grant_dimension, gateway_name, bk_app_code, apply_resources)
        if grant_dimension == FormattedGrantDimensionEnum.MCP_SERVER.value and is_auto_approve:
            title = f"【免审批】{title}"
        form_data = {
            "ticket__title": title,
            "gateway_name": gateway_name,
            "grant_dimension": grant_dimension,
            "apply_resources": apply_resources,
            "apply_reason": normalized_apply_reason,
            "bk_app_code": bk_app_code,
            "apply_record_id": apply_record_id,
            "instance_approvers": normalized_approvers,
        }

        callback_url = self._build_callback_url()
        callback_token = callback_token or self.generate_callback_token()
        options = self._build_form_options(grant_dimension)

        workflow_key = self._get_workflow_key(grant_dimension)
        if not workflow_key:
            raise error_codes.FAILED_PRECONDITION.format(
                f"ITSM workflow key not configured for grant_dimension={grant_dimension}."
            )

        logger.info(
            "Creating ITSM ticket for permission apply: gateway=%s, app=%s, record_id=%s, grant_dimension=%s, workflow_key=%s",
            gateway_name,
            bk_app_code,
            apply_record_id,
            grant_dimension,
            workflow_key,
        )

        return create_ticket(
            workflow_key=workflow_key,
            form_data=form_data,
            operator=normalized_applied_by,
            callback_url=callback_url,
            callback_token=callback_token,
            system_id=self.config.itsm_system_id,
            system_token=self.config.system_token,
            options=options,
            tenant_id=tenant_id,
        )

    def cancel_permission_apply_ticket(
        self,
        ticket_id: str,
        operated_by: str,
        tenant_id: str = TENANT_ID_OPERATION,
    ) -> None:
        """取消权限申请关联的 ITSM 工单，取消期间记录取消标记供回调识别"""
        # 标记按工单共享，只有本次成功写入的请求可以调用 ITSM。
        # 请求超时或失败时不删除标记：ITSM 可能已经撤销并稍后回调，标记保留至 TTL。
        acquired = _mark_ticket_canceling(ticket_id, operated_by)
        if acquired is False:
            raise error_codes.FAILED_PRECONDITION.format(_("该申请正在取消中，请稍后刷新。"), replace=True)
        try:
            canceled = cancel_ticket(
                system_id=self.config.itsm_system_id,
                ticket_id=ticket_id,
                system_token=self.config.system_token,
                tenant_id=tenant_id,
            )
            if not canceled:
                raise error_codes.REMOTE_REQUEST_ERROR.format(f"failed to revoke ITSM ticket, ticket_id={ticket_id}")
        except Exception:
            logger.warning(
                "cancel itsm ticket failed, keep canceling marker until ttl, ticket_id=%s",
                ticket_id,
                exc_info=True,
            )
            raise

    @staticmethod
    def get_canceling_operator(ticket_id: str) -> str:
        """获取正在取消该工单的操作人，未在取消中返回空字符串"""
        operator = _access_canceling_marker(ticket_id, lambda client, key: client.get(key))
        return operator.decode() if operator else ""

    def _get_workflow_key(self, grant_dimension: str) -> str:
        workflow_key_map = self.config.workflow_key_map or {}
        workflow_key = str(workflow_key_map.get(grant_dimension, "")).strip()
        return self._normalize_workflow_key(workflow_key)

    @staticmethod
    def _normalize_workflow_key(workflow_key: str) -> str:
        return strip_template_ref_prefix(workflow_key, "$Workflow")

    @staticmethod
    def _build_form_options(grant_dimension: str) -> Dict[str, List[Dict[str, Optional[str]]]]:
        """构建 ITSM ticket_create 所需 options（选项型字段明细）"""
        grant_dimension_option_name_map = {
            FormattedGrantDimensionEnum.GATEWAY.value: "网关",
            FormattedGrantDimensionEnum.RESOURCE.value: "资源",
            FormattedGrantDimensionEnum.MCP_SERVER.value: "MCP Server",
        }
        return {
            "grant_dimension": [
                {
                    "name": grant_dimension_option_name_map.get(grant_dimension, grant_dimension),
                    "key": grant_dimension,
                    "parent": None,
                }
            ]
        }

    @staticmethod
    def _build_ticket_title(
        grant_dimension: str,
        gateway_name: str,
        bk_app_code: str,
        apply_resources: str,
    ) -> str:
        """根据授权维度构建工单标题"""
        if grant_dimension == FormattedGrantDimensionEnum.MCP_SERVER.value:
            return f"应用 [{bk_app_code}] 申请蓝鲸 MCP [{apply_resources}] 权限"
        return f"应用 [{bk_app_code}] 申请蓝鲸 API 网关 [{gateway_name}] 权限"

    def _build_apply_resources_display(
        self,
        grant_dimension: str,
        gateway_name: str,
        apply_resource_names: List[str],
        max_display: int = 5,
    ) -> str:
        """构建申请资源的展示文本"""
        if grant_dimension == FormattedGrantDimensionEnum.GATEWAY.value:
            return gateway_name

        normalized_names = [str(name).strip() for name in (apply_resource_names or []) if str(name).strip()]
        if not normalized_names:
            return gateway_name

        total = len(normalized_names)
        if total <= max_display:
            return ", ".join(normalized_names)

        return ", ".join(normalized_names[:max_display]) + f" 等 {total} 个资源"

    def _build_callback_url(self) -> str:
        """构建 ITSM 回调 URL。配置了 BK_ITSM4_CALLBACK_URL 时直接使用，否则由网关地址模板拼接。"""
        callback_url = settings.BK_ITSM4_CALLBACK_URL.strip()
        if callback_url:
            return callback_url

        bk_apigateway_url = settings.BK_API_URL_TMPL.format(api_name="bk-apigateway")
        return url_join(bk_apigateway_url, settings.BK_ITSM4_CALLBACK_PATH)


def _mark_ticket_canceling(ticket_id: str, operated_by: str) -> Optional[bool]:
    """写入取消标记。True 表示本次占有，False 表示已有取消在进行，None 表示 Redis 不可用"""
    # 标记需覆盖整个取消请求，过期时间不能短于 ITSM 接口超时
    try:
        client = get_default_redis_client()
        if client is None:
            raise ConnectionError("redis client is unavailable")
        wrote = client.set(
            ITSM_TICKET_CANCELING_KEY.format(ticket_id=ticket_id),
            operated_by,
            ex=settings.BK_ITSM4_API_TIMEOUT + 30,
            nx=True,
        )
        return bool(wrote)
    except Exception:
        logger.warning("mark itsm ticket canceling failed, ticket_id=%s", ticket_id, exc_info=True)
        return None


def _access_canceling_marker(ticket_id: str, command: Callable[[redis.Redis, str], Any]) -> Any:
    """取消标记仅用于修正回调状态，Redis 不可用时按无标记处理，不阻断取消"""
    try:
        client = get_default_redis_client()
        if client is None:
            raise ConnectionError("redis client is unavailable")
        return command(client, ITSM_TICKET_CANCELING_KEY.format(ticket_id=ticket_id))
    except Exception:
        logger.warning("access itsm ticket canceling marker failed, ticket_id=%s", ticket_id, exc_info=True)
        return None
