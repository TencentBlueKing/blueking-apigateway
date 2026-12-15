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
from blue_krill.data_types.enum import EnumField, StructuredEnum
from django.utils.translation import gettext_lazy as _

from apigateway.utils.enum import enum_field


class AlarmTypeEnum(StructuredEnum):
    RESOURCE_BACKEND = enum_field("resource_backend", label=_("请求资源后端错误"))
    APP_REQUEST = enum_field("app_request", label=_("蓝鲸应用请求错误"))
    NGINX_ERROR = enum_field("nginx_error", label=_("Nginx错误"))


class ResourceBackendAlarmSubTypeEnum(StructuredEnum):
    """请求后端告警子类型"""

    # 后端响应状态码5XX
    STATUS_CODE_5XX = enum_field("status_code_5xx", label=_("后端响应状态码5xx"))
    # 请求后端超时
    GATEWAY_TIMEOUT = enum_field("gateway_timeout", label=_("请求后端响应超时"))
    # 请求后端错误
    BAD_GATEWAY = enum_field("bad_gateway", label=_("请求后端错误"))


# 请求记录中错误的 code_name 与告警子类型映射关系
ERROR_CODE_NAME_TO_ALARM_SUBTYPE = {
    "ERROR_REQUESTING_RESOURCE": "bad_gateway",
    "REQUEST_BACKEND_TIMEOUT": "gateway_timeout",
    "REQUEST_RESOURCE_5xx": "status_code_5xx",
}


# 网关告警规则，可供网关管理员选择，以配置网关告警策略
API_ALARM_TYPE_CHOICES = [(AlarmTypeEnum.RESOURCE_BACKEND.value, _("请求资源后端错误"))]


class AlarmStatusEnum(StructuredEnum):
    RECEIVED = enum_field("received", label=_("已接收"))
    SKIPPED = enum_field("skipped", label=_("已忽略"))
    SUCCESS = enum_field("success", label=_("告警成功"))
    FAILURE = enum_field("failure", label=_("告警失败"))


class NoticeWayEnum(StructuredEnum):
    WECHAT = EnumField("wechat")
    IM = EnumField("im")
    MAIL = EnumField("mail")


class AlarmFilterTypeEnum(StructuredEnum):
    BLACK_LIST = enum_field("black_list", label=_("黑名单"))
    WHITE_LIST = enum_field("white_list", label=_("白名单"))


class AlarmFilterMatchMethodEnum(StructuredEnum):
    CONTAINS = enum_field("contains", label=_("包含"))
    REGEX_MATCH = enum_field("regex_match", label=_("正则匹配"))


class NoticeRoleEnum(StructuredEnum):
    MAINTAINER = EnumField("maintainer")


DETECT_METHOD_CHOICES = [
    ("gt", ">"),
    ("gte", ">="),
    ("lt", "<"),
    ("lte", "<="),
    ("eq", "="),
]


# 查询bkmonitor事件，及请求日志源数据的时间偏移量
SOURCE_TIME_OFFSET_SECONDS = 300


API_ERRORLOG_OUTPUT_FIELDS = [
    "api_id",
    "api_name",
    "stage",
    "resource_id",
    "app_code",
    "backend_scheme",
    "backend_method",
    "backend_host",
    "backend_path",
    "response_body",
    "method",
    "http_host",
    "http_path",
    "client_ip",
    "status",
    "error",
    "time",
    "request_id",
]


NGINX_ERROR_OUTPUT_FIELDS = [
    "serverIp",
    "log",
]


# AlarmRecord 告警记录保存时间
ALARM_RECORD_RETENTION_DAYS = 360


DEFAULT_SENDER = "blueking"
