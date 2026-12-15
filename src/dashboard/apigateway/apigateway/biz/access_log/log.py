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

from typing import Dict, List, Tuple

from django.conf import settings
from django.utils.translation import gettext as _

from apigateway.common.tenant.query import gateway_filter_by_app_tenant_id
from apigateway.core.models import Gateway

from .constants import ES_OUTPUT_FIELDS, TOOLBOX_LOG_FIELD_MAPPINGS
from .data_scrubber import DataScrubber
from .log_search import LogSearchClient


def _get_log_gateway_ids(logs: List[Dict]) -> set[int]:
    """从 ES 日志中提取可用于数据库查询的网关 ID。"""
    gateway_ids = set()
    for log in logs:
        raw_id = str(log.get("api_id"))
        # 有符号 BIGINT 最多 19 位，转换前先排除超长值。
        if len(raw_id) > 19 or not raw_id.isdecimal():
            continue
        gateway_id = int(raw_id)
        if gateway_id <= 2**63 - 1:
            gateway_ids.add(gateway_id)
    return gateway_ids


class LogHandler:
    @staticmethod
    def add_or_refine_fields(logs: List[Dict]):
        """为日志添加扩展字段"""
        for log in logs:
            if log.get("error"):
                log["response_desc"] = _("网关未请求或请求后端接口异常，响应内容由网关提供。")
            else:
                log["response_desc"] = _("网关已请求后端接口，并将其响应原样返回。")

            if log.get("status") == 200 and log.get("response_body") == "":
                log["response_body"] = _("当状态码为 200 时，不记录响应正文")

        return logs

    @staticmethod
    def search_logs_by_request_id(request_id: str) -> Tuple[int, List[Dict]]:
        """
        根据 request_id 查询日志
        """
        client = LogSearchClient(request_id=request_id)

        total_count, logs = client.search_logs()
        # 去除 params、body 中的敏感数据
        logs = DataScrubber().scrub_sensitive_data(logs)
        logs = LogHandler.add_or_refine_fields(logs)

        return total_count, logs

    @staticmethod
    def search_logs_by_request_id_for_toolbox(
        request_id: str, *, user_tenant_id: str, gateway_id: int | None = None
    ) -> Tuple[int, List[Dict]]:
        """工具箱按 request_id 查询日志，并按字段映射规则补充展示字段。"""
        mapping_fields = [item["es_field"] for item in TOOLBOX_LOG_FIELD_MAPPINGS]
        output_fields = ES_OUTPUT_FIELDS + mapping_fields
        if settings.ENABLE_MULTI_TENANT_MODE:
            output_fields.append("api_id")
        client = LogSearchClient(request_id=request_id, gateway_id=gateway_id, output_fields=output_fields)

        total_count, logs = client.search_logs()
        if settings.ENABLE_MULTI_TENANT_MODE:
            # 以日志所属网关的租户模式判断可见性，不能用调用者的 bk_tenant_id 代替网关归属。
            gateways = Gateway.objects.filter(pk__in=_get_log_gateway_ids(logs))
            visible = gateway_filter_by_app_tenant_id(gateways, user_tenant_id)
            visible_ids = {str(pk) for pk in visible.values_list("pk", flat=True)}
            logs = [log for log in logs if str(log.get("api_id")) in visible_ids]
            total_count = len(logs)

        logs = DataScrubber().scrub_sensitive_data(logs)
        logs = LogHandler.add_or_refine_fields(logs)

        for log in logs:
            log.pop("api_id", None)
            for mapping in TOOLBOX_LOG_FIELD_MAPPINGS:
                log[mapping["output_field"]] = log.get(mapping["es_field"])
                log.pop(mapping["es_field"], None)

        return total_count, logs
