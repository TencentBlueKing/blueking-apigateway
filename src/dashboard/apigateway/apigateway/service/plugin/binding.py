#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
# https://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#
"""Validate user-configured stage and resource plugin bindings."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.conf import settings
from django.utils.translation import gettext as _

from apigateway.apps.plugin.constants import PluginBindingScopeEnum, PluginTypeCodeEnum, PluginTypeScopeEnum

from .compatibility import CONTROLLER_MANAGED_PLUGIN_CODES

if TYPE_CHECKING:
    from apigateway.apps.plugin.models import PluginType


def get_plugin_binding_error(plugin_type: PluginType, scope_type: PluginBindingScopeEnum) -> str | None:
    """检查用户指定的绑定。is_public 只限制 Web 手工创建，自动化可使用隐藏插件。"""
    if plugin_type.code in CONTROLLER_MANAGED_PLUGIN_CODES:
        return _("插件 {code} 由控制器管理，不允许手动绑定。").format(code=plugin_type.code)

    if plugin_type.scope not in (scope_type.value, PluginTypeScopeEnum.STAGE_AND_RESOURCE.value):
        return _("插件 {code} 不支持绑定到 {scope}。").format(code=plugin_type.code, scope=scope_type.value)

    if (
        settings.ENABLE_MULTI_TENANT_MODE
        and plugin_type.code == PluginTypeCodeEnum.BK_VERIFIED_USER_EXEMPTED_APPS.value
    ):
        return _("多租户模式，不支持免用户认证应用白名单插件 {code}。").format(code=plugin_type.code)

    return None
