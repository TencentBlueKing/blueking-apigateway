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
import random
import time
from copy import deepcopy
from datetime import datetime
from io import StringIO
from typing import Optional
from urllib.parse import urlencode

from django.conf import settings
from django.http import Http404
from django.urls import reverse
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status

from apigateway.apis.permissions import GatewayActionPermission, IsDashboardUser
from apigateway.apps.rbac.constants import GatewayActionEnum
from apigateway.biz.access_log import (
    ES_LOG_FIELDS,
    LOG_LINK_EXPIRE_SECONDS,
    LOG_LINK_SHARED_PATH,
    TOOLBOX_LOG_FIELD_MAPPINGS,
    DataScrubber,
    LogHandler,
    LogSearchClient,
)
from apigateway.common.signature import SignatureGenerator, SignatureValidator
from apigateway.common.tenant.request import get_user_tenant_id
from apigateway.core.models import Stage
from apigateway.utils.csv import sanitize_csv_cell
from apigateway.utils.paginator import LimitOffsetPaginator
from apigateway.utils.responses import DownloadableResponse, OKJsonResponse
from apigateway.utils.time import SmartTimeRange

from .serializers import (
    LogDetailQueryInputSLZ,
    LogLinkOutputSLZ,
    RequestLogOutputSLZ,
    RequestLogQueryInputSLZ,
    TimeChartOutputSLZ,
)


def _get_log_detail_data(request, request_id: str, *, gateway_id: Optional[int] = None) -> dict:
    """查询日志并组装分享链接和工具箱共用的展示数据。"""
    total_count, logs = LogHandler.search_display_logs_by_request_id(
        request_id, gateway_id=gateway_id, user_tenant_id=get_user_tenant_id(request)
    )

    paginator = LimitOffsetPaginator(total_count, 0, total_count)

    # 将字段信息添加到结果中，便于前端展示
    results = paginator.get_paginated_data(logs)
    fields = deepcopy(ES_LOG_FIELDS)
    for mapping in TOOLBOX_LOG_FIELD_MAPPINGS:
        fields.insert(
            mapping["insert_at"],
            {
                "label": mapping["label"],
                "field": mapping["output_field"],
                "is_filter": mapping["is_filter"],
            },
        )
    results["fields"] = fields

    return results


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[RequestLogQueryInputSLZ],
        responses={status.HTTP_200_OK: TimeChartOutputSLZ()},
        tags=["WebAPI.Log"],
    ),
)
class LogTimeChartRetrieveApi(generics.RetrieveAPIView):
    gateway_action = GatewayActionEnum.OPERATE_GATEWAY.value

    def retrieve(self, request, *args, **kwargs):
        slz = RequestLogQueryInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        stage_name = Stage.objects.get_name(request.gateway.id, data["stage_id"])
        if not stage_name:
            raise Http404

        client = LogSearchClient(
            gateway_id=request.gateway.id,
            stage_name=stage_name,
            backend_name=data.get("backend_name"),
            resource_id=data.get("resource_id"),
            query=data.get("query"),
            include_conditions=data.get("include_conditions"),
            exclude_conditions=data.get("exclude_conditions"),
            time_start=data.get("time_start"),
            time_end=data.get("time_end"),
            time_range=data.get("time_range"),
        )
        slz = TimeChartOutputSLZ(instance=client.get_time_chart())
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: RequestLogOutputSLZ(many=True)},
        tags=["WebAPI.Log"],
    ),
)
class SearchLogListApi(generics.ListAPIView):
    gateway_action = GatewayActionEnum.OPERATE_GATEWAY.value

    def list(self, request, *args, **kwargs):
        slz = RequestLogQueryInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        stage_name = Stage.objects.get_name(request.gateway.id, data["stage_id"])
        if not stage_name:
            raise Http404

        client = LogSearchClient(
            gateway_id=request.gateway.id,
            stage_name=stage_name,
            backend_name=data.get("backend_name"),
            resource_id=data.get("resource_id"),
            query=data.get("query"),
            include_conditions=data.get("include_conditions"),
            exclude_conditions=data.get("exclude_conditions"),
            time_start=data.get("time_start"),
            time_end=data.get("time_end"),
            time_range=data.get("time_range"),
        )
        total_count, logs = client.search_logs(
            offset=data["offset"],
            limit=data["limit"],
        )

        # 去除 params、body 中的敏感数据
        logs = DataScrubber().scrub_sensitive_data(logs)
        # 添加扩展数据
        logs = LogHandler.add_or_refine_fields(logs)

        paginator = LimitOffsetPaginator(total_count, data["offset"], data["limit"])

        # 将字段信息添加到结果中，便于前端展示
        results = paginator.get_paginated_data(logs)
        results["fields"] = ES_LOG_FIELDS

        return OKJsonResponse(data=results)


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={(200, "application/octet-stream"): bytes},
        tags=["WebAPI.Log"],
    ),
)
class LogExportApi(generics.RetrieveAPIView):
    gateway_action = GatewayActionEnum.OPERATE_GATEWAY.value

    def get(self, request, *args, **kwargs):
        # 定义限制条数为10000条
        limit = 10000
        slz = RequestLogQueryInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        stage_name = Stage.objects.get_name(request.gateway.id, data["stage_id"])
        if not stage_name:
            raise Http404

        # 提前解析时间范围，确保查询与导出文件名使用相同的时间边界。
        # LogSearchClient 底层也使用 SmartTimeRange，当前存在重复的时间范围处理。
        # TODO: 后续重构需统一收归时间范围处理逻辑。
        time_start, time_end = SmartTimeRange(
            time_start=data.get("time_start"),
            time_end=data.get("time_end"),
            time_range=data.get("time_range"),
        ).get_head_and_tail()

        client = LogSearchClient(
            gateway_id=request.gateway.id,
            stage_name=stage_name,
            backend_name=data.get("backend_name"),
            resource_id=data.get("resource_id"),
            query=data.get("query"),
            include_conditions=data.get("include_conditions"),
            exclude_conditions=data.get("exclude_conditions"),
            time_start=time_start,
            time_end=time_end,
        )
        total_count, logs = client.search_logs(
            offset=0,
            limit=limit,
        )

        # 去除 params、body 中的敏感数据
        logs = DataScrubber().scrub_sensitive_data(logs)
        # 增加扩展数据
        logs = LogHandler.add_or_refine_fields(logs)

        # 准备文件名称数据
        gateway = request.gateway

        # 格式化时间
        time_start_dt = datetime.fromtimestamp(time_start)
        time_end_dt = datetime.fromtimestamp(time_end)

        formatted_time_start = time_start_dt.strftime("%Y%m%d%H%M%S")
        formatted_time_end = time_end_dt.strftime("%Y%m%d%H%M%S")

        output = StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_NONNUMERIC)

        # 写入CSV头部
        writer.writerow(field_dict["field"] for field_dict in ES_LOG_FIELDS)
        for log in logs:
            writer.writerow(
                [
                    json.dumps(log.get(field_dict["field"]), ensure_ascii=False)
                    if isinstance(log.get(field_dict["field"]), dict)
                    else sanitize_csv_cell(log.get(field_dict["field"]))
                    for field_dict in ES_LOG_FIELDS
                ]
            )

        content = output.getvalue()
        output.close()

        response = DownloadableResponse(
            content, filename=f"{gateway.name}-{formatted_time_start}-{formatted_time_end}-logs.csv"
        )
        # use utf-8-sig for windows
        response.charset = "utf-8-sig" if "windows" in request.headers.get("User-Agent", "").lower() else "utf-8"
        return response


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[LogDetailQueryInputSLZ],
        responses={status.HTTP_200_OK: RequestLogOutputSLZ(many=False)},
        tags=["WebAPI.Log"],
    ),
)
class LogDetailRetrieveApi(generics.RetrieveAPIView):
    permission_classes = (IsDashboardUser, GatewayActionPermission)
    # 分享页要求登录及签名校验，并按链接中的网关校验日志归属。接收者免查网关成员权限。
    gateway_permission_exempt = True

    def retrieve(self, request, request_id, *args, **kwargs):
        """
        获取指定 request_id 的日志内容
        """
        validator = SignatureValidator(settings.LOG_LINK_SECRET, request, LOG_LINK_EXPIRE_SECONDS)
        validator.is_valid(raise_exception=True)

        return OKJsonResponse(data=_get_log_detail_data(request, request_id, gateway_id=request.gateway.id))


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: RequestLogOutputSLZ(many=False)},
        tags=["WebAPI.Log"],
    ),
)
class LogDetailInfoApi(generics.RetrieveAPIView):
    permission_classes = (IsDashboardUser,)

    def retrieve(self, request, request_id, *args, **kwargs):
        """
        获取指定 request_id 日志的分享链接
        """
        return OKJsonResponse(data=_get_log_detail_data(request, request_id))


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: LogLinkOutputSLZ()},
        tags=["WebAPI.Log"],
    ),
)
class LogLinkRetrieveApi(generics.RetrieveAPIView):
    gateway_permission_exempt = True

    def retrieve(self, request, request_id, *args, **kwargs):
        """
        获取指定 request_id 日志的分享链接
        """
        shared_link_path = LOG_LINK_SHARED_PATH.format(gateway_id=request.gateway.id, request_id=request_id)
        query_string = self._get_query_string(request.user.username, request.gateway.id, request_id)
        slz = LogLinkOutputSLZ(instance={"link": f"{settings.DASHBOARD_FE_URL}{shared_link_path}?{query_string}"})
        return OKJsonResponse(data=slz.data)

    def _get_query_string(self, username: str, gateway_id: int, request_id: str):
        params = {
            "bk_timestamp": int(time.time()),
            "bk_nonce": random.randint(1, 999999),
            "shared_by": username,
        }

        log_detail_path = reverse(
            "access_log.logs.detail",
            kwargs={"gateway_id": gateway_id, "request_id": request_id},
        )
        params["bk_signature"] = SignatureGenerator(settings.LOG_LINK_SECRET).generate_signature(
            "GET", log_detail_path, params
        )
        return urlencode(params)
