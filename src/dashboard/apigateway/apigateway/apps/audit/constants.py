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

from blue_krill.data_types.enum import StructuredEnum
from django.utils.translation import gettext_lazy as _

from apigateway.utils.enum import enum_field


class OpTypeEnum(StructuredEnum):
    CREATE = enum_field("create", label=_("创建"))
    DELETE = enum_field("delete", label=_("删除"))
    MODIFY = enum_field("modify", label=_("修改"))
    QUERY = enum_field("query", label=_("查询"))


class OpStatusEnum(StructuredEnum):
    SUCCESS = enum_field("success", label=_("成功"))
    FAIL = enum_field("fail", label=_("失败"))
    UNKNOWN = enum_field("unknown", label=_("未知"))


class OpObjectTypeEnum(StructuredEnum):
    GATEWAY = enum_field("gateway", label=_("网关"))
    STAGE = enum_field("stage", label=_("环境"))
    BACKEND = enum_field("backend", label=_("后端服务"))
    STAGE_BACKEND = enum_field("stage_backend", label=_("环境后端配置"))
    RESOURCE = enum_field("resource", label=_("资源"))
    RESOURCE_VERSION = enum_field("resource_version", label=_("资源版本"))
    RELEASE = enum_field("release", label=_("发布"))
    GATEWAY_LABEL = enum_field("gateway_label", label=_("网关标签"))
    PLUGIN = enum_field("plugin", label=_("插件"))
    RESOURCE_DOC = enum_field("resource_doc", label=_("资源文档"))
    MCP_SERVER = enum_field("mcp_server", label=_("MCPServer"))
    MCP_SERVER_PERMISSION = enum_field("mcp_server_permission", label=_("MCPServer 应用权限"))
    PERMISSION = enum_field("permission", label=_("应用权限"))
    SKILL = enum_field("skill", label=_("Skill"))


# for translation only
COMMENTS = (
    _("创建网关"),
    _("更新网关"),
    _("删除网关"),
    _("启用网关"),
    _("停用网关"),
    _("创建网关标签"),
    _("更新网关标签"),
    _("删除网关标签"),
    _("创建资源文档"),
    _("更新资源文档"),
    _("删除资源文档"),
    _("创建资源"),
    _("更新资源"),
    _("删除资源"),
    _("创建后端服务"),
    _("更新后端服务"),
    _("删除后端服务"),
    _("创建微网关实例"),
    _("更新微网关实例"),
    _("删除微网关实例"),
    _("创建插件"),
    _("更新插件"),
    _("删除插件"),
    _("创建环境"),
    _("更新环境"),
    _("删除环境"),
    _("版本发布"),
    _("生成版本"),
    # MCPServer
    _("创建 MCPServer"),
    _("更新 MCPServer"),
    _("删除 MCPServer"),
    _("创建 MCPServer 应用权限"),
    _("更新 MCPServer 应用权限"),
    _("删除 MCPServer 应用权限"),
    # Skill
    _("创建 Skill"),
    _("发布 Skill 新版本"),
    _("覆盖 Skill 版本"),
    _("更新 Skill 基本信息"),
    _("切换 Skill 线上版本"),
    _("归档 Skill"),
    _("恢复 Skill"),
    _("删除 Skill"),
    # extras
    _("环境状态变更"),
    _("更新环境变量"),
    _("发布环境"),
    _("下架环境"),
    _("批量更新资源"),
    _("批量删除资源"),
    _("创建环境后端配置"),
    _("更新环境后端配置"),
    _("删除环境后端配置"),
)
