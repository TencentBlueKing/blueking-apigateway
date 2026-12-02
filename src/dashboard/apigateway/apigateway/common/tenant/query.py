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

from typing import Protocol, Self

from django.db.models import Q

from .constants import (
    TENANT_ID_OPERATION,
    TenantModeEnum,
)


class _Filterable(Protocol):
    def filter(self, *args: Q, **kwargs: object) -> Self: ...


def gateway_filter_by_maintainer_tenant_id[QSet: _Filterable](queryset: QSet, user_tenant_id: str) -> QSet:
    """网关管理员维度查看网关列表，运营租户能看到全租户网关 + 本租户网关，其他租户只能看到本租户网关

    Args:
        queryset (QuerySet): gateway queryset
        user_tenant_id (str): user tenant id

    Returns:
        QuerySet: filtered queryset
    """
    # 运营租户可以看到 全租户网关 + 自己租户网关
    if user_tenant_id == TENANT_ID_OPERATION:
        return queryset.filter(
            Q(tenant_mode=TenantModeEnum.GLOBAL.value)
            | Q(tenant_mode=TenantModeEnum.SINGLE.value, tenant_id=user_tenant_id)
        )
    # only list the gateways under the tenant
    return queryset.filter(tenant_mode=TenantModeEnum.SINGLE.value, tenant_id=user_tenant_id)


def gateway_filter_by_app_tenant_id[QSet: _Filterable](queryset: QSet, app_tenant_id: str) -> QSet:
    """应用维度/应用开发者 维度查看网关列表，能看到 全租户网关 + 本租户网关

    Args:
        queryset (QuerySet): gateway queryset
        app_tenant_id (str): app tenant id

    Returns:
        QuerySet: filtered queryset
    """
    return queryset.filter(
        Q(tenant_mode=TenantModeEnum.GLOBAL.value)
        | Q(tenant_mode=TenantModeEnum.SINGLE.value, tenant_id=app_tenant_id)
    )


def gateway_related_filter_by_maintainer_tenant_id[QSet: _Filterable](queryset: QSet, user_tenant_id: str) -> QSet:
    """按维护者租户 ID 过滤通过 gateway 外键关联的 QuerySet（如 AppPermissionApply、AppPermissionRecord）

    Args:
        queryset (QuerySet): 含 gateway 外键的 queryset
        user_tenant_id (str): user tenant id

    Returns:
        QuerySet: filtered queryset
    """
    if user_tenant_id == TENANT_ID_OPERATION:
        return queryset.filter(
            Q(gateway__tenant_mode=TenantModeEnum.GLOBAL.value)
            | Q(gateway__tenant_mode=TenantModeEnum.SINGLE.value, gateway__tenant_id=user_tenant_id)
        )
    return queryset.filter(gateway__tenant_mode=TenantModeEnum.SINGLE.value, gateway__tenant_id=user_tenant_id)


def gateway_related_filter_by_user_tenant_id[QSet: _Filterable](queryset: QSet, user_tenant_id: str) -> QSet:
    """按用户租户 ID 过滤通过 gateway 外键关联的 QuerySet（如 AppPermissionApply、AppPermissionRecord）

    Args:
        queryset (QuerySet): 含 gateway 外键的 queryset
        user_tenant_id (str): user tenant id

    Returns:
        QuerySet: filtered queryset
    """
    return queryset.filter(
        Q(gateway__tenant_mode=TenantModeEnum.GLOBAL.value)
        | Q(gateway__tenant_mode=TenantModeEnum.SINGLE.value, gateway__tenant_id=user_tenant_id)
    )


def mcp_server_related_filter_by_maintainer_tenant_id[QSet: _Filterable](queryset: QSet, user_tenant_id: str) -> QSet:
    """按维护者租户 ID 过滤通过 mcp_server__gateway 外键关联的 QuerySet（如 MCPServerAppPermissionApply）

    Args:
        queryset (QuerySet): 含 mcp_server__gateway 外键路径的 queryset
        user_tenant_id (str): user tenant id

    Returns:
        QuerySet: filtered queryset
    """
    if user_tenant_id == TENANT_ID_OPERATION:
        return queryset.filter(
            Q(mcp_server__gateway__tenant_mode=TenantModeEnum.GLOBAL.value)
            | Q(
                mcp_server__gateway__tenant_mode=TenantModeEnum.SINGLE.value,
                mcp_server__gateway__tenant_id=user_tenant_id,
            )
        )
    return queryset.filter(
        mcp_server__gateway__tenant_mode=TenantModeEnum.SINGLE.value,
        mcp_server__gateway__tenant_id=user_tenant_id,
    )


def mcp_server_related_filter_by_user_tenant_id[QSet: _Filterable](queryset: QSet, user_tenant_id: str) -> QSet:
    """按用户租户 ID 过滤通过 mcp_server__gateway 外键关联的 QuerySet（如 MCPServerAppPermissionApply）

    Args:
        queryset (QuerySet): 含 mcp_server__gateway 外键路径的 queryset
        user_tenant_id (str): user tenant id

    Returns:
        QuerySet: filtered queryset
    """
    return queryset.filter(
        Q(mcp_server__gateway__tenant_mode=TenantModeEnum.GLOBAL.value)
        | Q(
            mcp_server__gateway__tenant_mode=TenantModeEnum.SINGLE.value,
            mcp_server__gateway__tenant_id=user_tenant_id,
        )
    )


def gateway_mcp_server_filter_by_user_tenant_id[QSet: _Filterable](queryset: QSet, user_tenant_id: str) -> QSet:
    """按用户租户 ID 过滤 MCPServer QuerySet（通过 gateway 关联）

    用户能看到全租户网关 + 本租户网关的 MCP Server。

    Args:
        queryset (QuerySet): mcp_server queryset
        user_tenant_id (str): user tenant id

    Returns:
        QuerySet: filtered queryset
    """
    return queryset.filter(
        Q(gateway__tenant_mode=TenantModeEnum.GLOBAL.value)
        | Q(gateway__tenant_mode=TenantModeEnum.SINGLE.value, gateway__tenant_id=user_tenant_id)
    )


def skill_filter_by_user_tenant_id[QSet: _Filterable](queryset: QSet, user_tenant_id: str) -> QSet:
    """按用户租户 ID 过滤 SkillMetadata QuerySet

    内置 Skill 没有所属网关，所有人可见；网关 Skill 只保留全租户网关 + 本租户网关下的。

    Args:
        queryset (QuerySet): skill_metadata queryset
        user_tenant_id (str): user tenant id

    Returns:
        QuerySet: filtered queryset
    """
    return queryset.filter(
        Q(gateway__isnull=True)
        | Q(gateway__tenant_mode=TenantModeEnum.GLOBAL.value)
        | Q(gateway__tenant_mode=TenantModeEnum.SINGLE.value, gateway__tenant_id=user_tenant_id)
    )
