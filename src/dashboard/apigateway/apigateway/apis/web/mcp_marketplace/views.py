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
from django.db.models import Count, Q, QuerySet
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status

from apigateway.apis.web.mcp_server.serializers import (
    MCPServerAppPermissionApplyCreateOutputSLZ,
    MCPServerConfigListOutputSLZ,
)
from apigateway.apps.mcp_server.constants import (
    UNCATEGORIZED_MCP_CATEGORY_NAME,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerCategory
from apigateway.biz.mcp_server import MCPServerHandler, MCPServerPermissionHandler
from apigateway.common.error_codes import error_codes
from apigateway.common.pagination import require_page
from apigateway.common.tenant.query import gateway_mcp_server_filter_by_user_tenant_id
from apigateway.common.tenant.request import get_user_tenant_id
from apigateway.common.tenant.validators import check_user_can_access_gateway
from apigateway.components.bkpaas import get_paas_apps_by_username
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.utils.responses import OKJsonResponse

from .serializers import (
    MCPMarketplaceServerAppPermissionApplyCreateInputSLZ,
    MCPMarketplaceStageListInputSLZ,
    MCPServerBatchConfigInputSLZ,
    MCPServerBatchConfigOutputSLZ,
    MCPServerCategoryOutputSLZ,
    MCPServerListInputSLZ,
    MCPServerListOutputSLZ,
    MCPServerRetrieveOutputSLZ,
    MCPServerStageOutputSLZ,
    MCPServerToolDocOutputSLZ,
)


def _build_marketplace_mcp_server_queryset(request, validated_data=None) -> QuerySet:
    """构建 MCP 市场可见的 MCPServer queryset，供列表、分类统计和环境统计共用"""
    validated_data = validated_data or {}

    # mcp server should be public and active
    queryset = MCPServer.objects.filter(is_public=True, status=MCPServerStatusEnum.ACTIVE.value)
    # gateway should be active
    queryset = queryset.filter(gateway__status=GatewayStatusEnum.ACTIVE.value)
    # the stage should be active and online
    queryset = queryset.filter(stage__status=StageStatusEnum.ACTIVE.value)

    keyword = validated_data.get("keyword")
    if keyword:
        queryset = queryset.filter(
            Q(name__icontains=keyword)
            | Q(title__icontains=keyword)
            | Q(description__icontains=keyword)
            | Q(_labels__icontains=keyword)
        )

    # 分类筛选 —— 使用 biz 层的通用方法
    categories = validated_data.get("categories")
    if categories:
        queryset = MCPServerHandler.apply_category_filter(queryset, categories)

    # 环境筛选
    stage_names = validated_data.get("stage_names")
    if stage_names:
        queryset = queryset.filter(stage__name__in=stage_names)

    # tenant_id filter here
    user_tenant_id = get_user_tenant_id(request)
    if user_tenant_id:
        queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, user_tenant_id)

    return queryset


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关的 MCPServer 列表",
        parameters=[MCPServerListInputSLZ],
        responses={status.HTTP_200_OK: MCPServerListOutputSLZ(many=True)},
        tags=["WebAPI.MCPMarketplace"],
    ),
)
class MCPMarketplaceServerListApi(generics.ListAPIView):
    def list(self, request, *args, **kwargs):
        slz = MCPServerListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = _build_marketplace_mcp_server_queryset(request, slz.validated_data)

        # optimize query by using select_related and prefetch_related
        queryset = queryset.select_related("gateway", "stage").prefetch_related("categories")

        # 排序
        order_by = slz.validated_data.get("order_by", "-updated_time")
        queryset = queryset.order_by(order_by)

        # note: the stage offline will update related mcp server status to inactive,
        # the stage publish will update the mcp server resource_names,
        # so we don't need to care about is the mcp server stage is correctly published here

        page = require_page(self.paginate_queryset(queryset))

        # 使用 biz 层的通用方法构建上下文
        context = MCPServerHandler.build_list_context(
            page,
            include_prompts_count=True,
            include_least_privileges=True,
        )

        slz = MCPServerListOutputSLZ(
            page,
            many=True,
            context=context,
        )

        return self.get_paginated_response(slz.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="发起 MCPServer 权限申请",
        request=MCPMarketplaceServerAppPermissionApplyCreateInputSLZ,
        responses={
            status.HTTP_201_CREATED: MCPServerAppPermissionApplyCreateOutputSLZ(many=True),
            status.HTTP_409_CONFLICT: {"type": "object", "additionalProperties": True},
        },
        tags=["WebAPI.MCPMarketplace"],
    ),
)
class MCPMarketplaceServerAppPermissionApplyCreateApi(generics.CreateAPIView):
    def create(self, request, *args, **kwargs):
        slz = MCPMarketplaceServerAppPermissionApplyCreateInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data
        mcp_server_ids = [kwargs["mcp_server_id"]]
        user_tenant_id = get_user_tenant_id(request)

        apps = get_paas_apps_by_username(request.user.username, user_tenant_id)
        if data["bk_app_code"] not in {app.get("code") for app in apps}:
            raise error_codes.INVALID_ARGUMENT.format(_("请选择当前用户有权限的蓝鲸应用。"))

        queryset = MCPServer.objects.filter(
            id__in=mcp_server_ids,
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            gateway__status=GatewayStatusEnum.ACTIVE.value,
            stage__status=StageStatusEnum.ACTIVE.value,
        )
        if user_tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, user_tenant_id)

        valid_ids = set(queryset.values_list("id", flat=True))
        invalid_ids = set(mcp_server_ids) - valid_ids
        if invalid_ids:
            raise error_codes.NOT_FOUND.format(
                _("请检查对应 MCPServer / 环境 / 网关是否都已启用，不可用 MCPServer ID：{ids}。").format(
                    ids=", ".join(map(str, sorted(invalid_ids)))
                ),
                replace=True,
            )

        queryset = MCPServerPermissionHandler.create_apply(
            bk_app_code=data["bk_app_code"],
            mcp_server_ids=mcp_server_ids,
            reason=data["reason"],
            applied_by=request.user.username,
        )

        output_slz = MCPServerAppPermissionApplyCreateOutputSLZ(queryset, many=True)
        return OKJsonResponse(status=status.HTTP_201_CREATED, data=output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 MCP 市场中某个 Server 的详情",
        responses={status.HTTP_200_OK: MCPServerRetrieveOutputSLZ()},
        tags=["WebAPI.MCPMarketplace"],
    ),
)
class MCPMarketplaceServerRetrieveApi(generics.RetrieveAPIView):
    queryset = MCPServer.objects.select_related("gateway", "stage").prefetch_related("categories")
    serializer_class = MCPServerRetrieveOutputSLZ
    lookup_url_kwarg = "mcp_server_id"

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()

        user_tenant_id = get_user_tenant_id(request)
        check_user_can_access_gateway(instance.gateway.tenant_mode, instance.gateway.tenant_id, user_tenant_id)

        # 使用 biz 层的通用方法完成访问校验和上下文构建
        context = MCPServerHandler.build_retrieve_context(
            instance,
            check_public=True,
            user_tenant_id=user_tenant_id,
        )

        serializer = self.get_serializer(instance, context=context)
        return OKJsonResponse(data=serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 MCP 市场中某个 Server 的某个工具的文档",
        responses={status.HTTP_200_OK: MCPServerToolDocOutputSLZ()},
        tags=["WebAPI.MCPMarketplace"],
    ),
)
class MCPMarketplaceServerToolDocRetrieveApi(generics.RetrieveAPIView):
    queryset = MCPServer.objects.all()
    serializer_class = MCPServerToolDocOutputSLZ
    lookup_url_kwarg = "mcp_server_id"

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()

        # 使用 biz 层的通用方法校验访问权限
        MCPServerHandler.validate_access(instance, check_public=True)

        user_tenant_id = get_user_tenant_id(request)
        check_user_can_access_gateway(instance.gateway.tenant_mode, instance.gateway.tenant_id, user_tenant_id)

        resource_name = kwargs["tool_name"]
        # 市场工具由 Server 选取，资源在 API 文档中心的公开性不影响工具展示。
        if resource_name not in instance.resource_names:
            raise error_codes.NOT_FOUND

        doc = MCPServerHandler.get_tool_doc(
            gateway_id=instance.gateway.id,
            stage_name=instance.stage.name,
            tool_name=resource_name,
        )

        slz = MCPServerToolDocOutputSLZ(doc)
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 MCP 市场中某个 Server 的配置列表（支持 WorkBuddy Code、Grok Build、Claude、VSCode 等工具的配置）",
        responses={status.HTTP_200_OK: MCPServerConfigListOutputSLZ()},
        tags=["WebAPI.MCPMarketplace"],
    ),
)
class MCPMarketplaceServerConfigListApi(generics.RetrieveAPIView):
    """获取 MCP 市场中某个 Server 的配置列表"""

    queryset = MCPServer.objects.all()
    serializer_class = MCPServerConfigListOutputSLZ
    lookup_url_kwarg = "mcp_server_id"

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()

        # 使用 biz 层的通用方法校验访问权限
        MCPServerHandler.validate_access(instance, check_public=True)

        user_tenant_id = get_user_tenant_id(request)
        check_user_can_access_gateway(instance.gateway.tenant_mode, instance.gateway.tenant_id, user_tenant_id)

        least_privileges = MCPServerHandler.get_least_privileges_by_server([instance])
        least_privilege = least_privileges.get(instance.id, "")

        configs = MCPServerHandler.build_agent_client_configs(instance, least_privilege, user_tenant_id=user_tenant_id)
        return OKJsonResponse(data={"configs": configs})


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 MCP 市场分类列表",
        parameters=[MCPServerListInputSLZ],
        responses={status.HTTP_200_OK: MCPServerCategoryOutputSLZ(many=True)},
        tags=["WebAPI.MCPMarketplace"],
    ),
)
class MCPMarketplaceCategoryListApi(generics.ListAPIView):
    """MCP 市场分类列表 API"""

    serializer_class = MCPServerCategoryOutputSLZ

    def list(self, request, *args, **kwargs):
        slz = MCPServerListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        # 与 MCPMarketplaceServerListApi 使用相同的过滤条件
        mcp_server_ids = _build_marketplace_mcp_server_queryset(request, slz.validated_data).values("id")

        # 使用 annotate 一次性统计每个分类的 MCPServer 数量，避免 N+1 查询
        queryset = (
            MCPServerCategory.objects.filter(is_active=True)
            .annotate(
                mcp_server_count=Count(
                    "mcp_servers",
                    filter=Q(mcp_servers__id__in=mcp_server_ids),
                    distinct=True,
                )
            )
            .order_by("sort_order", "id")
        )

        # Count adds mcp_server_count to each category at query time.
        category_stats = {
            category.id: category.mcp_server_count  # ty: ignore[missing-attribute]
            for category in queryset
        }

        # 未分类按语义统计（没有任何启用的常规分类），与按未分类筛选列表的结果保持一致
        for cat in queryset:
            if cat.name == UNCATEGORIZED_MCP_CATEGORY_NAME:
                category_stats[cat.id] = MCPServerHandler.apply_category_filter(
                    MCPServer.objects.filter(id__in=mcp_server_ids), [UNCATEGORIZED_MCP_CATEGORY_NAME]
                ).count()

        serializer = self.get_serializer(queryset, many=True, context={"category_stats": category_stats})
        return OKJsonResponse(data=serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 MCP 市场环境列表",
        parameters=[MCPMarketplaceStageListInputSLZ],
        responses={status.HTTP_200_OK: MCPServerStageOutputSLZ(many=True)},
        tags=["WebAPI.MCPMarketplace"],
    ),
)
class MCPMarketplaceStageListApi(generics.ListAPIView):
    """MCP 市场环境列表 API"""

    pagination_class = None
    serializer_class = MCPServerStageOutputSLZ

    def list(self, request, *args, **kwargs):
        slz = MCPMarketplaceStageListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        base_queryset = _build_marketplace_mcp_server_queryset(request)
        if slz.validated_data.get("keyword") or slz.validated_data.get("categories"):
            filtered_mcp_server_ids = _build_marketplace_mcp_server_queryset(request, slz.validated_data).values("id")
            count_expr = Count("id", filter=Q(id__in=filtered_mcp_server_ids))
        else:
            count_expr = Count("id")

        stage_rows = (
            base_queryset.values("stage__name")
            .annotate(mcp_server_count=count_expr)
            .order_by("-mcp_server_count", "stage__name")
        )
        stages = [
            {
                "name": row["stage__name"],
                "mcp_server_count": row["mcp_server_count"],
            }
            for row in stage_rows
        ]

        serializer = self.get_serializer(stages, many=True)
        return OKJsonResponse(data=serializer.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="批量获取 MCP 市场 MCPServer 配置（支持指定客户端类型：cursor, codebuddy, claude, vscode 等）",
        request=MCPServerBatchConfigInputSLZ,
        responses={status.HTTP_200_OK: MCPServerBatchConfigOutputSLZ()},
        tags=["WebAPI.MCPMarketplace"],
    ),
)
class MCPMarketplaceBatchConfigApi(generics.CreateAPIView):
    """批量获取 MCP 市场 MCPServer 配置，支持指定客户端类型"""

    def create(self, request, *args, **kwargs):
        slz = MCPServerBatchConfigInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        mcp_server_ids = slz.validated_data["mcp_server_ids"]
        client_type = slz.validated_data["client_type"]

        # 查询 MCPServer 列表（只查询公开的）
        queryset = MCPServer.objects.filter(
            id__in=mcp_server_ids,
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
            gateway__status=GatewayStatusEnum.ACTIVE.value,
            stage__status=StageStatusEnum.ACTIVE.value,
        ).select_related("gateway", "stage")

        # 租户过滤
        user_tenant_id = get_user_tenant_id(request)
        if user_tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, user_tenant_id)

        instances = list(queryset)

        if not instances:
            raise error_codes.NOT_FOUND.format(_("未找到有效的 MCPServer"), replace=True)

        # 校验访问权限
        for instance in instances:
            check_user_can_access_gateway(instance.gateway.tenant_mode, instance.gateway.tenant_id, user_tenant_id)

        # 获取最低权限信息（按 mcp_server.id 为 key）
        least_privileges = MCPServerHandler.get_least_privileges_by_server(instances)

        # 构建批量配置
        config = MCPServerHandler.build_batch_agent_client_config(
            instances, client_type, least_privileges, user_tenant_id=user_tenant_id
        )

        # 查找客户端显示名称
        display_name = MCPServerHandler.get_client_display_name(client_type)

        result = {
            "client_type": client_type,
            "display_name": display_name,
            "config": config,
        }

        output_slz = MCPServerBatchConfigOutputSLZ(result)
        return OKJsonResponse(data=output_slz.data)
