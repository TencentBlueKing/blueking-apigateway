# -*- coding: utf-8 -*-
#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关 (BlueKing - APIGateway) available.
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


class ApplyStatusEnum(StructuredEnum):
    PARTIAL_APPROVED = enum_field("partial_approved", label=_("部分通过"))
    APPROVED = enum_field("approved", label=_("全部通过"))
    REJECTED = enum_field("rejected", label=_("全部驳回"))
    PENDING = enum_field("pending", label=_("待审批"))
    CANCELED = enum_field("canceled", label=_("已取消"))


# Restricted Enum subclassing
# https://docs.python.org/3/library/enum.html#restricted-subclassing-of-enumerations
class PermissionStatusEnum(StructuredEnum):
    UNLIMITED = EnumField("unlimited", label="无限制")
    APPROVED = EnumField("approved", label="已审批")
    REJECTED = EnumField("rejected", label="已拒绝")
    PENDING = EnumField("pending", label="申请中")
    NEED_APPLY = EnumField("need_apply", label="待申请")
    OWNED = EnumField("owned", label="已申请，且未过期")
    EXPIRED = EnumField("expired", label="已过期")


class PermissionActionEnum(StructuredEnum):
    APPLY = EnumField("apply")
    RENEW = EnumField("renew")


class PermissionLevelEnum(StructuredEnum):
    UNLIMITED = enum_field("unlimited", label=_("无限制"))
    NORMAL = enum_field("normal", label=_("普通"))
    SENSITIVE = enum_field("sensitive", label=_("敏感"))
    SPECIAL = enum_field("special", label=_("特殊"))


class PermissionApplyExpireDaysEnum(StructuredEnum):
    FOREVER = enum_field(0, label=_("永久"))
    SIX_MONTH = enum_field(180, label=_("6个月"))
    TWELVE_MONTH = enum_field(360, label=_("12个月"))


class GrantTypeEnum(StructuredEnum):
    # 初始化方式主动授权
    INITIALIZE = enum_field("initialize", label=_("主动授权"))
    # 申请审批方式授权
    APPLY = enum_field("apply", label=_("申请审批"))
    # 续期
    RENEW = enum_field("renew", label=_("续期"))
    # 自动续期
    AUTO_RENEW = enum_field("auto_renew", label=_("自动续期"))
    # 资源权限同步自按网关权限
    SYNC = enum_field("sync", label=_("按网关授权同步"))
    # OAuth2 public/personal 内置应用授权
    OAUTH2_BUILTIN = enum_field("oauth2_builtin", label=_("OAuth2 内置应用授权"))


class GrantDimensionEnum(StructuredEnum):
    """
    授权维度
    """

    API = enum_field("api", label=_("按网关"))
    RESOURCE = enum_field("resource", label=_("按资源"))


class FormattedGrantDimensionEnum(StructuredEnum):
    """
    格式化后的授权维度，放在 v2 api 中使用，仅对外，往 db 中写入还是得用 GrantDimensionEnum(存量数据)
    """

    GATEWAY = enum_field("gateway", label=_("网关"))
    RESOURCE = enum_field("resource", label=_("资源"))
    MCP_SERVER = enum_field("mcp_server", label=_("MCPServer"))


# v2 api 对外的授权维度 -> db 中使用的授权维度
FORMATTED_TO_DB_GRANT_DIMENSION = {
    FormattedGrantDimensionEnum.GATEWAY.value: GrantDimensionEnum.API.value,
    FormattedGrantDimensionEnum.RESOURCE.value: GrantDimensionEnum.RESOURCE.value,
}


# 默认的权限有效期天数
DEFAULT_PERMISSION_EXPIRE_DAYS = 180
# 可续期的过期天数，权限有效期小于此值，允许续期，否则，不允许
RENEWABLE_EXPIRE_DAYS = 360

# 虚拟应用前缀
VIRTUAL_APP_CODE_PREFIX = "v_mcp_"

# 保留完整任务名，兼容已经入队的 ITSM 审批人回填消息。
GATEWAY_BACKFILL_TASK_NAME = "apigateway.apps.permission.tasks.async_fill_gateway_or_resource_itsm_approver"
MCP_BACKFILL_TASK_NAME = "apigateway.apps.permission.tasks.async_fill_mcp_server_itsm_approver"

# OAuth2 public/personal 内置应用，其 API 权限由系统管理
OAUTH2_PUBLIC_CLIENT_APP_CODE = "public"
OAUTH2_PERSONAL_CLIENT_APP_CODE = "personal"
OAUTH2_BUILTIN_APP_CODES = frozenset(
    {
        OAUTH2_PUBLIC_CLIENT_APP_CODE,
        OAUTH2_PERSONAL_CLIENT_APP_CODE,
    }
)
