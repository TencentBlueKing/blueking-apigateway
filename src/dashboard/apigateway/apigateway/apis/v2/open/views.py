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
import io
import logging
import operator
import time
from datetime import datetime
from typing import TYPE_CHECKING, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from blue_krill.async_utils.django_utils import apply_async_on_commit
from django.conf import settings
from django.db import transaction
from django.db.models import Exists, OuterRef, Q, QuerySet, Subquery
from django.http import Http404, JsonResponse
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, status

from apigateway.apis.request_context import get_request_gateway
from apigateway.apis.v2.permissions import OpenAPIV2GatewayNamePermission, OpenAPIV2Permission
from apigateway.apis.v2.tenant import get_request_tenant_id
from apigateway.apps.mcp_server.constants import MCPServerStatusEnum
from apigateway.apps.mcp_server.models import (
    MCPServer,
    MCPServerAppPermission,
    MCPServerAppPermissionApply,
    MCPServerCategory,
)
from apigateway.apps.permission.constants import GrantDimensionEnum, PermissionApplyExpireDaysEnum
from apigateway.apps.permission.tasks import send_mail_for_perm_apply
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.access_log import LogHandler
from apigateway.biz.gateway import GatewayHandler
from apigateway.biz.mcp_server import MCPServerHandler, MCPServerPermissionHandler
from apigateway.biz.permission import PermissionDimensionManager
from apigateway.biz.released_resource_doc import DocGenerator, ReleasedResourceDocHandler
from apigateway.biz.resource import ResourceOpenAPISchemaHandler
from apigateway.biz.resource_doc import ResourceDocHandler
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.biz.skill import (
    SkillHandler,
    build_skill_package_zip,
    check_declaration_yaml,
    get_skill_package_filename,
)
from apigateway.common.django.translation import get_current_language_code
from apigateway.common.error_codes import error_codes
from apigateway.common.pagination import require_page
from apigateway.common.tenant.query import (
    gateway_filter_by_app_tenant_id,
    gateway_mcp_server_filter_by_user_tenant_id,
    gateway_related_filter_by_user_tenant_id,
    mcp_server_related_filter_by_user_tenant_id,
)
from apigateway.core.constants import (
    GatewayKindNameEnum,
    GatewayStatusEnum,
    StageStatusEnum,
    convert_gateway_kind_name_to_value,
)
from apigateway.core.models import Gateway, Release, ReleasedResource, Resource, Stage
from apigateway.service.app_tenant import check_app_can_apply_permission_for_gateways
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper
from apigateway.service.contexts import ResourceAuthContext
from apigateway.service.resource import get_resource_id_to_labels, get_resource_url_tmpl
from apigateway.service.resource_version import get_resource_schema
from apigateway.utils.responses import DownloadableResponse, FailJsonResponse, OKJsonResponse

from . import serializers
from .permissions import GatewayAppPermissionApplyPermission
from .serializers import (
    GatewayAppPermissionApplyOutputSLZ,
    GatewayResourceDetailInputSLZ,
    GatewayResourceDetailOutputSLZ,
    GatewayResourceListInputSLZ,
    GatewayResourceListOutputSLZ,
    GetCurrentUnixTimestampOutputSLZ,
    GetDatetimeInputSLZ,
    GetDatetimeOutputSLZ,
    LogSearchByRequestIdInputSLZ,
    LogSearchByRequestIdOutputSLZ,
    MCPServerAppPermissionApplyRecordListOutputSLZ,
    MCPServerAppPermissionListInputSLZ,
    MCPServerAppPermissionListOutputSLZ,
    MCPServerAppPermissionRecordListInputSLZ,
    MCPServerBatchQueryInputSLZ,
    MCPServerBatchQueryOutputSLZ,
    MCPServerCategoryListOutputSLZ,
    MCPServerListInputSLZ,
    MCPServerListOutputSLZ,
    MCPServerPermissionListOutputSLZ,
    MCPServerRetrieveOutputSLZ,
    OAuthProtectedResourceInputSLZ,
    ParseDatetimeStrToTimestampInputSLZ,
    ParseDatetimeStrToTimestampOutputSLZ,
    UserMCPServerListInputSLZ,
    UserMCPServerListOutputSLZ,
    UserMCPServerRetrieveOutputSLZ,
)

if TYPE_CHECKING:
    from rest_framework.serializers import ListSerializer

    from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission

# 注意：请使用 OpenAPIV2Permission / OpenAPIV2GatewayNamePermission, 有特殊情况请在类注释中说明

logger = logging.getLogger(__name__)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关列表，网关需公开且已发布",
        parameters=[serializers.GatewayListInputSLZ],
        responses={status.HTTP_200_OK: serializers.GatewayListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayListApi(generics.ListAPIView):
    serializer_class = serializers.GatewayListOutputSLZ
    permission_classes = [OpenAPIV2Permission]

    def get_queryset(self):
        return Gateway.objects.all()

    def list(self, request, *args, **kwargs):
        """
        获取可用的网关列表
        - 1. 已启用
        - 2. 公开
        - 3. 已发布
        - 4. 满足 name / keyword / kind 过滤条件
        """
        slz = serializers.GatewayListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        name = slz.validated_data.get("name")
        fuzzy = slz.validated_data.get("fuzzy")
        keyword = slz.validated_data.get("keyword")
        kind = slz.validated_data.get("kind")

        queryset = GatewayHandler.list_public_released_gateways()

        # 可以看到 全租户网关 + 本租户网关
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_filter_by_app_tenant_id(queryset, tenant_id)

        if name:
            # 模糊匹配，查询名称中包含 name 的网关 or 精确匹配，查询名称为 name 的网关
            queryset = (
                queryset.filter(Q(name__contains=name) | Q(display_name__contains=name))
                if fuzzy
                else queryset.filter(name=name)
            )

        if keyword:
            queryset = queryset.filter(
                Q(name__icontains=keyword) | Q(description__icontains=keyword) | Q(display_name__icontains=keyword)
            )

        if kind:
            kind_query = Q(kind=convert_gateway_kind_name_to_value(kind))
            if kind == GatewayKindNameEnum.NORMAL.value:
                kind_query |= Q(kind__isnull=True)
            queryset = queryset.filter(kind_query)

        gateways = list(queryset)
        gateway_ids = [gateway.id for gateway in gateways]
        output_slz = self.get_serializer(
            gateways,
            many=True,
            context={
                **self.get_serializer_context(),
                "gateway_administrators_map": GatewayMember.objects.build_gateway_administrators_map(gateway_ids),
            },
        )
        output_data = sorted(output_slz.data, key=operator.itemgetter("name"))

        return OKJsonResponse(data=output_data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="按 ID 或名称查询公开且已发布的网关",
        parameters=[serializers.GatewayLookupInputSLZ],
        responses={status.HTTP_200_OK: serializers.GatewayListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayLookupApi(generics.ListAPIView):
    serializer_class = serializers.GatewayListOutputSLZ
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = serializers.GatewayLookupInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        queryset = GatewayHandler.list_public_released_gateways()
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_filter_by_app_tenant_id(queryset, tenant_id)
        if data.get("ids"):
            queryset = queryset.filter(id__in=data["ids"])
        if data.get("names"):
            queryset = queryset.filter(name__in=data["names"])

        queryset = queryset.order_by("name", "id")
        gateways = list(queryset)
        gateway_ids = [gateway.id for gateway in gateways]
        output_slz = self.get_serializer(
            gateways,
            many=True,
            context={
                **self.get_serializer_context(),
                "gateway_administrators_map": GatewayMember.objects.build_gateway_administrators_map(gateway_ids),
            },
        )
        return OKJsonResponse(data=output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: serializers.GatewayRetrieveOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayRetrieveApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2GatewayNamePermission]
    serializer_class = serializers.GatewayRetrieveOutputSLZ
    lookup_url_kwarg = "gateway_name"
    lookup_field = "name"

    def get_queryset(self):
        return Gateway.objects.all()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        slz = self.get_serializer(
            instance,
            context={
                **self.get_serializer_context(),
                "gateway_administrators_map": GatewayMember.objects.build_gateway_administrators_map([instance.id]),
            },
        )
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="创建申请资源权限的申请单据",
        request=serializers.GatewayAppPermissionApplyInputSLZ,
        responses={status.HTTP_200_OK: GatewayAppPermissionApplyOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayAppPermissionApplyAPI(generics.CreateAPIView):
    permission_classes = [OpenAPIV2GatewayNamePermission, GatewayAppPermissionApplyPermission]
    serializer_class = serializers.GatewayAppPermissionApplyInputSLZ

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        """
        创建申请资源权限的申请单据
        """
        slz = self.get_serializer_class()(
            data=request.data,
            context={
                "request": request,
            },
        )
        slz.is_valid(raise_exception=True)

        data = slz.validated_data
        app_code = data["target_app_code"]

        allowed, reason = check_app_can_apply_permission_for_gateways(app_code, (request.gateway,))
        if not allowed:
            raise error_codes.NO_PERMISSION.format(reason, replace=True)

        resource_ids = data.get("resource_ids") or []

        manager = PermissionDimensionManager.get_manager(data["grant_dimension"])
        record = manager.create_apply_record(
            app_code,
            request.gateway,
            resource_ids,
            data["grant_dimension"],
            data["reason"],
            data.get("expire_days", PermissionApplyExpireDaysEnum.FOREVER.value),
            data["applicant"],
        )

        # ITSM 单据创建成功后，不再发送邮件通知
        if not record.itsm_ticket_id:
            try:
                apply_async_on_commit(send_mail_for_perm_apply, args=[record.id])
            except Exception:  # pylint: disable=broad-except
                logger.exception("send mail to gateway manager fail. apply_record_id=%s", record.id)

        output_slz = GatewayAppPermissionApplyOutputSLZ(
            {
                "record_id": record.id,
                "itsm_ticket_id": record.itsm_ticket_id or "",
                "itsm_ticket_url": ItsmPermissionApplyHelper.build_ticket_url(record.itsm_ticket_id),
            }
        )

        return OKJsonResponse(data=output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取当前应用的网关 API 权限列表",
        parameters=[serializers.CurrentAppPermissionListInputSLZ],
        responses={status.HTTP_200_OK: serializers.AppPermissionListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class CurrentAppPermissionListApi(generics.ListAPIView):
    serializer_class = serializers.AppPermissionListOutputSLZ
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        """获取当前应用的网关 API 权限列表"""
        slz = serializers.CurrentAppPermissionListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        model = PermissionDimensionManager.get_permission_model(data["grant_dimension"])
        queryset: QuerySet[AppGatewayPermission | AppResourcePermission] = model.objects.filter(
            bk_app_code=request.app.app_code
        )

        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_related_filter_by_user_tenant_id(queryset, tenant_id)

        if data.get("gateway_name"):
            queryset = queryset.filter(gateway__name=data["gateway_name"])

        if data.get("resource_name") and data["grant_dimension"] == GrantDimensionEnum.RESOURCE.value:
            queryset = queryset.filter(
                Exists(Resource.objects.filter(id=OuterRef("resource_id"), name=data["resource_name"]))
            )

        page = require_page(self.paginate_queryset(queryset.select_related("gateway").order_by("id")))

        resource_names = {}
        if data["grant_dimension"] == GrantDimensionEnum.RESOURCE.value:
            # The selected permission model matches the requested grant dimension.
            resource_ids = [cast("AppResourcePermission", perm).resource_id for perm in page]
            resource_names = dict(Resource.objects.filter(id__in=resource_ids).values_list("id", "name"))

        output_slz = self.get_serializer(page, many=True, context={"resource_names": resource_names})
        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取指定应用的网关 API 权限列表",
        parameters=[serializers.GatewayAppPermissionListInputSLZ],
        responses={status.HTTP_200_OK: serializers.AppPermissionListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayAppPermissionListApi(generics.ListAPIView):
    serializer_class = serializers.AppPermissionListOutputSLZ
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        """获取指定应用的网关 API 权限列表"""
        slz = serializers.GatewayAppPermissionListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        model = PermissionDimensionManager.get_permission_model(data["grant_dimension"])
        queryset: QuerySet[AppGatewayPermission | AppResourcePermission] = model.objects.filter(
            bk_app_code=data["target_app_code"]
        )

        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_related_filter_by_user_tenant_id(queryset, tenant_id)

        if data.get("gateway_name"):
            queryset = queryset.filter(gateway__name=data["gateway_name"])

        if data.get("resource_name") and data["grant_dimension"] == GrantDimensionEnum.RESOURCE.value:
            queryset = queryset.filter(
                Exists(Resource.objects.filter(id=OuterRef("resource_id"), name=data["resource_name"]))
            )

        page = require_page(self.paginate_queryset(queryset.select_related("gateway").order_by("id")))

        resource_names = {}
        if data["grant_dimension"] == GrantDimensionEnum.RESOURCE.value:
            # The selected permission model matches the requested grant dimension.
            resource_ids = [cast("AppResourcePermission", perm).resource_id for perm in page]
            resource_names = dict(Resource.objects.filter(id__in=resource_ids).values_list("id", "name"))

        output_slz = self.get_serializer(page, many=True, context={"resource_names": resource_names})
        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="搜索公开的 MCP Server 并获取安装指引",
        parameters=[MCPServerListInputSLZ],
        responses={status.HTTP_200_OK: MCPServerListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = MCPServerListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = MCPServerHandler.build_list_queryset(
            category=slz.validated_data.get("category"),
            is_public=True,
            order_by="-updated_time",
        )
        queryset = MCPServerHandler.apply_official_filter(queryset, slz.validated_data.get("is_official"))
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)

        keyword = slz.validated_data.get("keyword")
        if keyword:
            queryset = queryset.filter(
                Q(name__icontains=keyword)
                | Q(title__icontains=keyword)
                | Q(description__icontains=keyword)
                | Q(_labels__icontains=keyword)
                | Q(_resource_names__icontains=keyword)
            )

        page = require_page(self.paginate_queryset(queryset))
        context = MCPServerHandler.build_list_context(page, include_least_privileges=True)

        # Add categories map
        context["categories"] = MCPServerHandler.build_categories_map([mcp_server.id for mcp_server in page])

        context["tenant_id"] = tenant_id
        output_slz = MCPServerListOutputSLZ(page, many=True, context=context)
        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 MCPServer 分类列表",
        responses={status.HTTP_200_OK: MCPServerCategoryListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerCategoryListApi(generics.ListAPIView):
    """获取所有已激活的 MCPServer 分类"""

    permission_classes = [OpenAPIV2Permission]
    serializer_class = MCPServerCategoryListOutputSLZ

    def list(self, request, *args, **kwargs):
        queryset = MCPServerCategory.objects.filter(is_active=True).order_by("name")
        output_slz = self.get_serializer(queryset, many=True)
        return OKJsonResponse(data=output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 app_code 的权限列表",
        parameters=[MCPServerAppPermissionListInputSLZ],
        responses={status.HTTP_200_OK: MCPServerAppPermissionListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerAppPermissionListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = MCPServerAppPermissionListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = MCPServerAppPermission.objects.filter(bk_app_code=slz.validated_data["bk_app_code"])
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = mcp_server_related_filter_by_user_tenant_id(queryset, tenant_id)
        page = require_page(self.paginate_queryset(queryset))

        # Build categories map
        categories_map = MCPServerHandler.build_categories_map([perm.mcp_server_id for perm in page])

        output_slz = MCPServerAppPermissionListOutputSLZ(page, many=True, context={"categories": categories_map})

        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 MCPServer 的权限列表",
        responses={status.HTTP_200_OK: MCPServerPermissionListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerPermissionListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]
    lookup_url_kwarg = "mcp_server_id"

    def get_queryset(self):
        queryset = MCPServer.objects.all()
        tenant_id = get_request_tenant_id(self.request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)
        return queryset

    def list(self, request, *args, **kwargs):
        instance = self.get_object()

        queryset = MCPServerAppPermission.objects.filter(mcp_server=instance)
        page = self.paginate_queryset(queryset)

        # Build categories map
        categories_map = MCPServerHandler.build_categories_map([instance.id])

        output_slz = MCPServerPermissionListOutputSLZ(page, many=True, context={"categories": categories_map})

        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="指定应用发起 MCPServer 权限申请",
        request=serializers.MCPServerAppPermissionApplyCreateInputSLZ,
        responses={status.HTTP_200_OK: serializers.MCPServerAppPermissionApplyCreateOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerAppPermissionApplyCreateApi(generics.CreateAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.MCPServerAppPermissionApplyCreateInputSLZ

    def create(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = MCPServerPermissionHandler.create_apply(
            data["bk_app_code"],
            data["mcp_server_ids"],
            data["reason"],
            data["applied_by"],
            tenant_id=get_request_tenant_id(request),
        )

        if queryset.count() == 0:
            raise error_codes.NOT_FOUND.format(
                "请检查对应 mcp server /环境/网关是否都已启用。",
                replace=True,
            )

        output_slz = serializers.MCPServerAppPermissionApplyCreateOutputSLZ(queryset, many=True)
        return OKJsonResponse(data=output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取指定应用的 MCPServer 权限申请记录列表",
        parameters=[MCPServerAppPermissionRecordListInputSLZ],
        responses={status.HTTP_200_OK: MCPServerAppPermissionApplyRecordListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerAppPermissionRecordListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = MCPServerAppPermissionRecordListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = MCPServerAppPermissionApply.objects.filter(
            bk_app_code=data["bk_app_code"],
        )
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = mcp_server_related_filter_by_user_tenant_id(queryset, tenant_id)

        if data.get("mcp_server_id"):
            queryset = queryset.filter(mcp_server_id=data["mcp_server_id"])

        if data.get("record_id"):
            queryset = queryset.filter(id=data["record_id"])

        latest_record_id = (
            queryset.filter(mcp_server_id=OuterRef("mcp_server_id")).order_by("-applied_time", "-id").values("id")[:1]
        )
        queryset = queryset.filter(id=Subquery(latest_record_id)).order_by("-applied_time", "-id")

        # 状态过滤在取最新记录之后，只返回当前申请状态匹配的 mcp_server
        if data.get("status"):
            queryset = queryset.filter(status=data["status"])

        # TODO: bk_aidev 切换分页协议后，删除此临时开关及下方旧版响应分支，恢复直接分页。
        use_legacy_response = request.app.app_code == "bk_aidev" and settings.ENABLE_BK_AIDEV_MCP_APPLY_RECORDS_COMPAT
        page = queryset if use_legacy_response else require_page(self.paginate_queryset(queryset))

        # Build categories map
        categories_map = MCPServerHandler.build_categories_map([obj.mcp_server_id for obj in page])

        output_slz = MCPServerAppPermissionApplyRecordListOutputSLZ(
            page, many=True, context={"categories": categories_map}
        )
        if use_legacy_response:
            return OKJsonResponse(data=output_slz.data)
        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="按 ID 查询指定应用的 MCPServer 权限申请记录",
        parameters=[serializers.MCPServerAppPermissionRecordLookupInputSLZ],
        responses={status.HTTP_200_OK: MCPServerAppPermissionApplyRecordListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerAppPermissionRecordLookupApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = serializers.MCPServerAppPermissionRecordLookupInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        queryset = MCPServerAppPermissionApply.objects.filter(
            bk_app_code=data["bk_app_code"],
            id__in=data["ids"],
        ).order_by("id")
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = mcp_server_related_filter_by_user_tenant_id(queryset, tenant_id)
        categories_map = MCPServerHandler.build_categories_map(list(queryset.values_list("mcp_server_id", flat=True)))
        output_slz = MCPServerAppPermissionApplyRecordListOutputSLZ(
            queryset,
            many=True,
            context={"categories": categories_map},
        )
        return OKJsonResponse(data=output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 MCPServer 列表",
        parameters=[UserMCPServerListInputSLZ],
        responses={status.HTTP_200_OK: UserMCPServerListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class UserMCPServerListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = UserMCPServerListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = MCPServer.objects.filter(
            status=MCPServerStatusEnum.ACTIVE.value,
            gateway__status=GatewayStatusEnum.ACTIVE.value,
            stage__status=StageStatusEnum.ACTIVE.value,
        )
        queryset = MCPServerHandler.apply_official_filter(queryset, slz.validated_data.get("is_official"))
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)

        is_public = slz.validated_data.get("is_public", None)
        if is_public is None:
            # 查询全部
            queryset = queryset.filter(
                Q(is_public=True)
                | Q(
                    is_public=False,
                    gateway_id__in=[
                        gateway.id for gateway in GatewayHandler.list_gateways_by_user(request.user.username)
                    ],
                )
            )
        elif not is_public:
            queryset = queryset.filter(
                is_public=False,
                gateway_id__in=[gateway.id for gateway in GatewayHandler.list_gateways_by_user(request.user.username)],
            )
        else:
            queryset = queryset.filter(is_public=True)

        if slz.validated_data.get("keyword"):
            queryset = queryset.filter(
                Q(name__icontains=slz.validated_data["keyword"])
                | Q(title__icontains=slz.validated_data["keyword"])
                | Q(description__icontains=slz.validated_data["keyword"])
            )

        # optimize query by using select_related
        queryset = queryset.select_related("gateway", "stage")

        # note: the stage offline will update related mcp server status to inactive,
        # the stage publish will update the mcp server resource_names,
        # so we don't need to care about is the mcp server stage is correctly published here

        page = require_page(self.paginate_queryset(queryset))

        gateway_ids = list({mcp_server.gateway.id for mcp_server in page})
        gateway_administrators_map = GatewayMember.objects.build_gateway_administrators_map(gateway_ids)
        gateways = {
            gateway.id: {
                "id": gateway.id,
                "name": gateway.name,
                "display_name": gateway.display_name_or_name,
                "maintainers": gateway_administrators_map.get(gateway.id, []),
                "is_official": gateway.is_official,
            }
            for gateway in Gateway.objects.filter(id__in=gateway_ids)
        }

        stage_ids = [mcp_server.stage.id for mcp_server in page]
        stages = {
            stage.id: {
                "id": stage.id,
                "name": stage.name,
            }
            for stage in Stage.objects.filter(id__in=stage_ids)
        }

        least_privileges = MCPServerHandler.get_least_privileges_by_server(page)

        # Add categories map
        categories_map = MCPServerHandler.build_categories_map([mcp_server.id for mcp_server in page])

        output_slz = UserMCPServerListOutputSLZ(
            page,
            many=True,
            context={
                "tenant_id": tenant_id,
                "gateways": gateways,
                "stages": stages,
                "least_privileges": least_privileges,
                "categories": categories_map,
            },
        )

        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关下的所有资源列表",
        parameters=[GatewayResourceListInputSLZ],
        responses={status.HTTP_200_OK: GatewayResourceListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayResourceListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2GatewayNamePermission]
    serializer_class = GatewayResourceListOutputSLZ

    def get_queryset(self):
        return Resource.objects.all()

    def list(self, request, *args, **kwargs):
        """
        获取网关下的所有资源列表
        - 只返回公开的资源
        - 支持 fields 参数指定返回字段，如 fields=id,name
        - 支持 keyword 模糊搜索 name、description 和标签名称
        - 支持 has_openapi_schema 按是否已声明请求参数过滤
        """
        slz = GatewayResourceListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = Resource.objects.filter(
            gateway=request.gateway,
            is_public=True,
        ).order_by("-updated_time")

        if slz.validated_data.get("keyword"):
            queryset = queryset.filter(
                Q(name__icontains=slz.validated_data["keyword"])
                | Q(description__icontains=slz.validated_data["keyword"])
                | Q(resourcelabel__api_label__name__icontains=slz.validated_data["keyword"])
            ).distinct()

        resource_ids_with_openapi_schema = ResourceOpenAPISchemaHandler.get_resource_ids_with_openapi_schema(
            request.gateway.id
        )
        has_openapi_schema = slz.validated_data.get("has_openapi_schema")
        if has_openapi_schema is True:
            queryset = queryset.filter(id__in=resource_ids_with_openapi_schema)
        elif has_openapi_schema is False:
            queryset = queryset.exclude(id__in=resource_ids_with_openapi_schema)

        resources = list(queryset)
        fields_str = slz.validated_data.get("fields")

        resource_ids = [resource.id for resource in resources]
        output_slz = self.get_serializer(
            resources,
            many=True,
            context={
                "labels": get_resource_id_to_labels(resource_ids),
                "auth_configs": ResourceAuthContext().get_resource_id_to_auth_config(resource_ids),
                "resource_ids_with_openapi_schema": set(
                    resource_ids_with_openapi_schema.filter(resource_id__in=resource_ids)
                ),
            },
        )

        data = output_slz.data
        allowed_fields = {"id", "name"}
        if fields_str:
            allowed_fields = {f.strip() for f in fields_str.split(",") if f.strip()}
        data = [{k: v for k, v in item.items() if k in allowed_fields} for item in data]

        return OKJsonResponse(data=data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关资源的详细信息，包含文档和 Schema",
        parameters=[GatewayResourceDetailInputSLZ()],
        responses={status.HTTP_200_OK: GatewayResourceDetailOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayResourceDetailApi(generics.RetrieveAPIView):
    """获取网关资源详情接口"""

    permission_classes = [OpenAPIV2GatewayNamePermission]
    serializer_class = GatewayResourceDetailOutputSLZ

    def get_queryset(self):
        return Resource.objects.all()

    def retrieve(self, request, *args, **kwargs):
        """
        获取网关资源的详细信息
        - 包含资源基本信息
        - 包含资源文档（Markdown格式）
        - 包含资源 OpenAPI Schema 定义
        - 包含认证配置
        """
        # 验证查询参数
        slz = GatewayResourceDetailInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        stage_name = slz.validated_data["stage_name"]
        resource_name = self.kwargs.get("resource_name")

        # 获取该环境下已发布的资源版本 ID
        resource_version_id = Release.objects.get_released_resource_version_id(request.gateway.id, stage_name)
        if not resource_version_id:
            raise error_codes.NOT_FOUND.format(_("该环境下未找到已发布的资源版本"), replace=True)

        # 获取资源数据和文档数据
        resource_data, doc_data = ReleasedResourceDocHandler.get_released_resource_doc_data(
            gateway_id=request.gateway.id,
            stage_name=stage_name,
            resource_name=resource_name,
            language=ResourceDocHandler.get_doc_language(get_current_language_code()),
        )

        # 检查资源是否存在
        if not resource_data:
            raise error_codes.NOT_FOUND.format(
                _("资源【{resource_name}】不存在").format(resource_name=resource_name), replace=True
            )

        # 只返回公开的资源
        if not resource_data.is_public:
            raise error_codes.NOT_FOUND.format(
                _("资源【{resource_name}】不存在").format(resource_name=resource_name), replace=True
            )

        # 获取资源 OpenAPI Schema
        resource_schema = get_resource_schema(resource_version_id, resource_data.id)

        # 生成文档信息
        doc_info = self._generate_doc_info(request.gateway, stage_name, resource_data, doc_data)

        # 组装返回数据
        result = {
            "id": resource_data.id,
            "name": resource_data.name,
            "kind": resource_data.kind,
            "description": resource_data.description,
            "description_en": resource_data.description_en,
            "method": resource_data.method,
            "path": resource_data.path,
            "match_subpath": resource_data.match_subpath,
            "enable_websocket": resource_data.enable_websocket,
            "is_public": resource_data.is_public,
            "is_deprecated": resource_data.is_deprecated,
            "deprecated_note": resource_data.deprecated_note,
            "schema": resource_schema or {},
            "has_openapi_schema": ResourceOpenAPISchemaHandler.has_openapi_schema(resource_schema),
            "doc": doc_info,
            "auth_config": {
                "user_verified_required": resource_data.verified_user_required,
                "app_verified_required": resource_data.verified_app_required,
                "resource_perm_required": resource_data.resource_perm_required,
                "oauth2_public_client_enabled": resource_data.oauth2_public_client_enabled,
                "oauth2_personal_client_enabled": resource_data.oauth2_personal_client_enabled,
            },
        }

        output_slz = self.get_serializer(result)
        return OKJsonResponse(data=output_slz.data)

    def _generate_doc_info(self, gateway, stage_name, resource_data, doc_data):
        """生成文档信息"""
        if not doc_data:
            return None
        try:
            generator = DocGenerator(
                gateway=gateway,
                stage_name=stage_name,
                resource_data=resource_data,
                doc_data=doc_data,
                language=ResourceDocHandler.get_doc_language(get_current_language_code()),
            )
            doc = generator.get_doc()
            return {
                "type": doc.get("type"),
                "content": doc.get("content"),
                "updated_time": doc.get("updated_time"),
                "is_deprecated": doc.get("is_deprecated", False),
                "deprecated_note": doc.get("deprecated_note", ""),
            }
        except Exception:  # pylint: disable=broad-except
            logger.exception(
                "generate doc failed, gateway_id=%s, stage_name=%s, resource_name=%s",
                gateway.id,
                stage_name,
                resource_data.name,
            )
            return None


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="查询指定环境下已发布资源列表",
        responses={status.HTTP_200_OK: serializers.GatewayReleasedResourceListOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayReleasedResourceListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2GatewayNamePermission]

    def list(self, request, gateway_name, stage_name, *args, **kwargs):
        if not request.gateway.is_active_and_public:
            raise Http404

        resources = ResourceVersionHandler.get_released_public_resources(request.gateway.id, stage_name=stage_name)
        page = self.paginate_queryset(resources)
        output_slz = serializers.GatewayReleasedResourceListItemOutputSLZ(
            page,
            many=True,
            context={
                "resource_url_tmpl": get_resource_url_tmpl(),
                "gateway_name": request.gateway.name,
                "stage_name": stage_name,
            },
        )
        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="查询指定环境下已发布资源详情",
        responses={status.HTTP_200_OK: serializers.GatewayReleasedResourceOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GatewayReleasedResourceRetrieveApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2GatewayNamePermission]
    serializer_class = serializers.GatewayReleasedResourceOutputSLZ

    def get_object(self):
        gateway = get_request_gateway(self.request)
        if not gateway.is_active_and_public:
            raise Http404

        stage_name = self.kwargs["stage_name"]
        resource_name = self.kwargs["resource_name"]

        resource_version_id = Release.objects.get_released_resource_version_id(gateway.id, stage_name)
        if not resource_version_id:
            raise Http404

        resource = ReleasedResource.objects.get_released_resource(gateway.id, resource_version_id, resource_name)
        # 资源在已发布版本中不存在，或者资源未公开
        if not resource or not resource["is_public"]:
            raise Http404

        resource["schema"] = get_resource_schema(resource_version_id, resource["id"])
        return resource

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return OKJsonResponse(data=serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取公开的 MCP Server 详情",
        responses={status.HTTP_200_OK: MCPServerRetrieveOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerRetrieveApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = MCPServerRetrieveOutputSLZ
    lookup_url_kwarg = "mcp_server_id"

    def get_queryset(self):
        queryset = MCPServer.objects.all()
        tenant_id = get_request_tenant_id(self.request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)
        return queryset

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        context = MCPServerHandler.build_retrieve_context(instance, check_public=True, include_guideline=False)
        context["tenant_id"] = get_request_tenant_id(request)
        serializer = self.get_serializer(instance, context=context)
        return OKJsonResponse(data=serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取用户可见的 MCP Server 详情",
        responses={status.HTTP_200_OK: UserMCPServerRetrieveOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class UserMCPServerRetrieveApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = UserMCPServerRetrieveOutputSLZ
    lookup_url_kwarg = "mcp_server_id"

    def get_queryset(self):
        queryset = MCPServer.objects.all()
        tenant_id = get_request_tenant_id(self.request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)
        return queryset

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()

        context = MCPServerHandler.build_retrieve_context(
            instance,
            check_public=True,
            username=request.user.username,
        )
        context["tenant_id"] = get_request_tenant_id(request)

        serializer = self.get_serializer(instance, context=context)
        return OKJsonResponse(data=serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取当前时间",
        parameters=[GetDatetimeInputSLZ],
        responses={status.HTTP_200_OK: GetDatetimeOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GetDatetimeApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2Permission]

    def retrieve(self, request, *args, **kwargs):
        # get tz_name from request.params
        slz = GetDatetimeInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        tz_name = slz.validated_data.get("tz_name")
        # default tz_name is Asia/Shanghai
        if not tz_name:
            tz_name = settings.TIME_ZONE

        try:
            tz = ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            raise error_codes.INVALID_ARGUMENT.format(
                _("时区【{tz_name}】不存在").format(tz_name=tz_name), replace=True
            )

        current_time = datetime.now(tz)
        slz = GetDatetimeOutputSLZ({"datetime": current_time.strftime("%Y-%m-%d %H:%M:%S")})
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取当前时间",
        responses={status.HTTP_200_OK: GetCurrentUnixTimestampOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class GetCurrentUnixTimestampApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2Permission]

    def retrieve(self, request, *args, **kwargs):
        slz = GetCurrentUnixTimestampOutputSLZ({"unix_timestamp": int(time.time())})
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="将时间字符串转换为时间戳",
        request=ParseDatetimeStrToTimestampInputSLZ,
        responses={status.HTTP_200_OK: ParseDatetimeStrToTimestampOutputSLZ()},
        tags=["OpenAPI.V2.Open"],
    ),
)
class ParseDatetimeStrToTimestampApi(generics.CreateAPIView):
    permission_classes = [OpenAPIV2Permission]

    def post(self, request, *args, **kwargs):
        slz = ParseDatetimeStrToTimestampInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        datetime_str = slz.validated_data.get("datetime")
        datetime_format = slz.validated_data.get("datetime_format", "%Y-%m-%d %H:%M:%S")

        try:
            datetime_obj = datetime.strptime(datetime_str, datetime_format)
        except ValueError:
            raise error_codes.INVALID_ARGUMENT.format(
                _("时间字符串格式错误").format(datetime_str=datetime_str), replace=True
            )

        timestamp = int(time.mktime(datetime_obj.timetuple()))

        slz = ParseDatetimeStrToTimestampOutputSLZ({"timestamp": timestamp})
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="根据 request_id 查询日志",
        parameters=[LogSearchByRequestIdInputSLZ],
        responses={status.HTTP_200_OK: LogSearchByRequestIdOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class LogSearchByRequestIdApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2Permission]

    def retrieve(self, request, *args, **kwargs):
        slz = LogSearchByRequestIdInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        request_id = slz.validated_data.get("request_id")

        total_count, logs = LogHandler.search_logs_by_request_id(request_id)

        output_slz = LogSearchByRequestIdOutputSLZ(logs, many=True)
        return OKJsonResponse(data=output_slz.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="轻校验 Skill 声明：只校验 YAML 和声明字段，不校验网关、资源和版本；通过返回 200，"
        "不通过返回 400，error.details 列出全部错误",
        request=serializers.SkillDeclarationCheckInputSLZ,
        responses={
            status.HTTP_200_OK: None,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(
                response=serializers.SkillDeclarationErrorDetailOutputSLZ(many=True),
                description="error.details：声明的全部错误",
            ),
        },
        tags=["OpenAPI.V2.Open"],
    ),
)
class SkillDeclarationCheckApi(generics.CreateAPIView):
    permission_classes = [OpenAPIV2Permission]

    def create(self, request, *args, **kwargs):
        slz = serializers.SkillDeclarationCheckInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        errors = check_declaration_yaml(slz.validated_data["declaration"])
        if errors:
            details = serializers.SkillDeclarationErrorDetailOutputSLZ(errors, many=True)
            return FailJsonResponse(
                status=status.HTTP_400_BAD_REQUEST,
                code="INVALID_ARGUMENT",
                message=_("Skill 声明校验不通过"),
                details=cast("ListSerializer", details).data,
            )

        return OKJsonResponse(data={})


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="搜索 Skill 市场：使用中的内置 Skill，以及应用所在租户可见、网关启用中的网关 Skill",
        parameters=[serializers.SkillListInputSLZ],
        responses={status.HTTP_200_OK: serializers.SkillListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class SkillListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = serializers.SkillListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        queryset = SkillHandler.list_market_skills(
            get_request_tenant_id(request),
            keyword=data.get("keyword"),
            tag=data.get("tag"),
            skill_type=data.get("type"),
            order_by=data["order_by"],
        )

        page = require_page(self.paginate_queryset(queryset))
        context = SkillHandler.build_list_context(page)
        output_slz = serializers.SkillListOutputSLZ(page, many=True, context=context)
        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="下载 Skill 的 zip 包，不传 version 时下载线上版本；包内容与 Skill 市场页面下载的相同",
        parameters=[serializers.SkillDownloadInputSLZ],
        responses={status.HTTP_200_OK: OpenApiResponse(description="zip 文件")},
        tags=["OpenAPI.V2.Open"],
    ),
)
class SkillDownloadApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2Permission]

    def retrieve(self, request, *args, **kwargs):
        slz = serializers.SkillDownloadInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        metadata = SkillHandler.get_app_market_skill(kwargs["skill_id"], get_request_tenant_id(request))
        version = SkillHandler.get_version(metadata, slz.validated_data.get("version"))
        content = build_skill_package_zip(metadata, version)
        SkillHandler.increase_download_count(metadata.id)
        return DownloadableResponse(io.BytesIO(content), filename=get_skill_package_filename(metadata, version))


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="【已废弃，即将下线】批量按 MCPServer ID 或名称查询展示名称、描述和分类。",
        deprecated=True,
        request=MCPServerBatchQueryInputSLZ,
        responses={status.HTTP_200_OK: MCPServerBatchQueryOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Open"],
    ),
)
class MCPServerBatchQueryApi(generics.CreateAPIView):
    permission_classes = [OpenAPIV2Permission]

    def create(self, request, *args, **kwargs):
        slz = MCPServerBatchQueryInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        queryset = MCPServer.objects.filter(
            status=MCPServerStatusEnum.ACTIVE.value,
        )
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)

        if slz.validated_data.get("ids"):
            queryset = queryset.filter(id__in=slz.validated_data["ids"])
        if slz.validated_data.get("names"):
            queryset = queryset.filter(name__in=slz.validated_data["names"])

        queryset = queryset.prefetch_related("categories")

        categories_map = {
            mcp_server.id: [
                {"name": cat.name, "display_name": cat.display_name}
                for cat in mcp_server.categories.filter(is_active=True)
            ]
            for mcp_server in queryset
        }

        output_slz = MCPServerBatchQueryOutputSLZ(
            queryset,
            many=True,
            context={"categories": categories_map},
        )
        data = output_slz.data

        allowed_fields = {"id", "name"}
        fields_str = slz.validated_data.get("fields")
        if fields_str:
            allowed_fields = {f.strip() for f in fields_str.split(",") if f.strip()}
        data = [{k: v for k, v in item.items() if k in allowed_fields} for item in data]

        return OKJsonResponse(data=data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 OAuth 保护资源元数据",
        parameters=[OAuthProtectedResourceInputSLZ],
        responses={
            200: {
                "type": "object",
                "properties": {
                    "resource": {"type": "string"},
                    "authorization_servers": {"type": "array", "items": {"type": "string"}},
                    "bearer_methods_supported": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["resource", "authorization_servers", "bearer_methods_supported"],
            }
        },
        tags=["OpenAPI.V2.Open"],
    ),
)
class OAuthProtectedResourceApi(generics.RetrieveAPIView):
    """OAuth Protected Resource Metadata endpoint (RFC 9728)"""

    schema_response_envelope = False

    permission_classes = []  # No permission check required

    def retrieve(self, request, *args, **kwargs):
        slz = OAuthProtectedResourceInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        resource = slz.validated_data["resource"]

        return JsonResponse(
            {
                "resource": resource,
                "authorization_servers": [settings.BK_AUTH_SERVER_URL],
                "bearer_methods_supported": ["header"],
            }
        )
