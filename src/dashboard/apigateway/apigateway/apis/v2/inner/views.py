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
import logging
import operator
import re
from typing import Any, Dict

from blue_krill.async_utils.django_utils import apply_async_on_commit
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError

from apigateway.apis.v2.permissions import OpenAPIV2GatewayNamePermission, OpenAPIV2Permission
from apigateway.apis.v2.tenant import get_request_tenant_id
from apigateway.apis.validators import BKAppCodeValidator
from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.mcp_server.constants import (
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerPermissionActionEnum,
    MCPServerPermissionStatusEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission, MCPServerAppPermissionApply
from apigateway.apps.monitor.constants import AlarmStatusEnum, AlarmTypeEnum
from apigateway.apps.monitor.models import AlarmRecord
from apigateway.apps.permission.constants import GrantDimensionEnum, PermissionApplyExpireDaysEnum
from apigateway.apps.permission.models import AppPermissionRecord
from apigateway.apps.permission.tasks import send_mail_for_perm_apply
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.access_log import LogSearchClient
from apigateway.biz.audit import Auditor
from apigateway.biz.gateway import GatewayHandler, delete_gateway_members
from apigateway.biz.mcp_server import MCPServerHandler, MCPServerPermissionHandler
from apigateway.biz.permission import (
    AppPermissionBuilder,
    PermissionDimensionManager,
    ResourcePermissionBuilder,
    ResourcePermissionHandler,
)
from apigateway.biz.personal_workbench import WorkbenchPermissionHandler
from apigateway.biz.resource import ResourceHandler
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.common.error_codes import error_codes
from apigateway.common.pagination import BoundedLimitOffsetPagination
from apigateway.common.tenant.constants import TenantModeEnum
from apigateway.common.tenant.query import (
    gateway_filter_by_app_tenant_id,
    gateway_mcp_server_filter_by_user_tenant_id,
    mcp_server_related_filter_by_user_tenant_id,
)
from apigateway.components.bkauth import get_app_tenant_info
from apigateway.controller.publisher.publish import trigger_gateway_publish
from apigateway.core.constants import (
    GatewayKindNameEnum,
    GatewayStatusEnum,
    PublishSourceEnum,
    convert_gateway_kind_name_to_value,
)
from apigateway.core.models import Gateway, Release, Resource
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper
from apigateway.service.gateway_released_resource import get_gateway_released_resources
from apigateway.service.oauth2_client_scope import (
    get_oauth2_mcp_server_scope_gateways,
    get_oauth2_mcp_server_scope_map,
    get_oauth2_resource_scope_gateways,
    get_oauth2_resource_scope_map,
)
from apigateway.utils import time as time_utils
from apigateway.utils.responses import OKJsonResponse

from . import serializers
from .helpers import build_gateway_permission_approval_url

logger = logging.getLogger(__name__)


# 注意：请使用 OpenAPIV2Permission / OpenAPIV2GatewayNamePermission, 有特殊情况请在类注释中说明


# Inner list endpoints share the same bounded pagination contract documented in OpenAPI.
INNER_BOUNDED_LIST_DEFAULT_LIMIT = 10
INNER_BOUNDED_LIST_MAX_LIMIT = 1000


class OAuth2ClientScopePagination(BoundedLimitOffsetPagination):
    default_limit = INNER_BOUNDED_LIST_DEFAULT_LIMIT
    max_limit = INNER_BOUNDED_LIST_MAX_LIMIT


class MCPServerListPagination(BoundedLimitOffsetPagination):
    default_limit = INNER_BOUNDED_LIST_DEFAULT_LIMIT
    max_limit = INNER_BOUNDED_LIST_MAX_LIMIT


def _serialize_mcp_servers(mcp_servers, fields):
    include_all_fields = fields is None

    context = {}
    if include_all_fields or fields & {"stage", "gateway"}:
        context.update(MCPServerHandler.build_list_context(mcp_servers))

    mcp_server_ids = (
        [mcp_server.id for mcp_server in mcp_servers]
        if include_all_fields or fields & {"prompts_count", "categories"}
        else []
    )
    if include_all_fields or "prompts_count" in fields:
        context["prompts_count_map"] = MCPServerHandler.get_prompts_count_map(mcp_server_ids)

    if include_all_fields or "categories" in fields:
        context["categories"] = MCPServerHandler.build_categories_map(mcp_server_ids)

    if include_all_fields or "url" in fields:
        context["least_privileges_by_server"] = MCPServerHandler.get_least_privileges_by_server(mcp_servers)

    return serializers.MCPServerListOutputSLZ(mcp_servers, many=True, context=context, fields=fields).data


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 OAuth2 客户端可选的 MCP Server 范围",
        parameters=[serializers.OAuth2MCPServerScopeListInputSLZ],
        responses={status.HTTP_200_OK: serializers.OAuth2MCPServerScopeGatewayOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class OAuth2MCPServerScopeListApi(generics.ListAPIView):
    serializer_class = serializers.OAuth2MCPServerScopeGatewayOutputSLZ
    permission_classes = [OpenAPIV2Permission]
    pagination_class = OAuth2ClientScopePagination

    def list(self, request, *args, **kwargs):
        input_slz = serializers.OAuth2MCPServerScopeListInputSLZ(data=request.query_params)
        input_slz.is_valid(raise_exception=True)
        data = input_slz.validated_data

        queryset = get_oauth2_mcp_server_scope_gateways(
            oauth_client_type=data["oauth_client_type"],
            tenant_id=get_request_tenant_id(request),
            gateway_name=data.get("gateway_name", ""),
            mcp_server_name=data.get("mcp_server_name", ""),
        )
        page = self.paginate_queryset(queryset)
        scope_map = get_oauth2_mcp_server_scope_map(
            gateway_ids=[gateway.id for gateway in page],
            oauth_client_type=data["oauth_client_type"],
            mcp_server_name=data.get("mcp_server_name", ""),
        )
        context = {**self.get_serializer_context(), "scope_map": scope_map}
        output_slz = self.get_serializer(page, many=True, context=context)
        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取 OAuth2 客户端可选的 API 资源范围",
        parameters=[serializers.OAuth2ResourceScopeListInputSLZ],
        responses={status.HTTP_200_OK: serializers.OAuth2ResourceScopeGatewayOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class OAuth2ResourceScopeListApi(generics.ListAPIView):
    serializer_class = serializers.OAuth2ResourceScopeGatewayOutputSLZ
    permission_classes = [OpenAPIV2Permission]
    pagination_class = OAuth2ClientScopePagination

    def list(self, request, *args, **kwargs):
        input_slz = serializers.OAuth2ResourceScopeListInputSLZ(data=request.query_params)
        input_slz.is_valid(raise_exception=True)
        data = input_slz.validated_data

        queryset = get_oauth2_resource_scope_gateways(
            oauth_client_type=data["oauth_client_type"],
            tenant_id=get_request_tenant_id(request),
            gateway_name=data.get("gateway_name", ""),
            resource_name=data.get("resource_name", ""),
        )
        page = self.paginate_queryset(queryset)
        scope_map = get_oauth2_resource_scope_map(
            gateway_ids=[gateway.id for gateway in page],
            oauth_client_type=data["oauth_client_type"],
            resource_name=data.get("resource_name", ""),
        )
        context = {**self.get_serializer_context(), "scope_map": scope_map}
        output_slz = self.get_serializer(page, many=True, context=context)
        return self.get_paginated_response(output_slz.data)


def _validate_resource_ids_in_released_resources(resource_ids: list[int], released_resources: list[dict]):
    if not resource_ids:
        return

    released_resource_ids = {resource["id"] for resource in released_resources}
    if set(resource_ids) - released_resource_ids:
        raise ValidationError({"resource_ids": [_("指定的部分资源 ID 不属于当前网关已发布资源。")]})


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="按名称查询网关",
        parameters=[serializers.GatewayLookupInputSLZ],
        responses={status.HTTP_200_OK: serializers.GatewayLookupOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class GatewayLookupApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        input_slz = serializers.GatewayLookupInputSLZ(data=request.query_params)
        input_slz.is_valid(raise_exception=True)
        data = input_slz.validated_data

        queryset = Gateway.objects.filter(name__in=data["gateway_names"])
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_filter_by_app_tenant_id(queryset, tenant_id)
        queryset = queryset.order_by("name", "id")
        gateways = list(queryset)
        gateway_ids = [gateway.id for gateway in gateways]

        output_slz = serializers.GatewayLookupOutputSLZ(
            gateways,
            many=True,
            context={
                **self.get_serializer_context(),
                "gateway_administrators_map": GatewayMember.objects.build_gateway_administrators_map(gateway_ids),
            },
            fields=data.get("fields") or serializers.GATEWAY_LOOKUP_DEFAULT_FIELDS,
        )
        return OKJsonResponse(data=output_slz.data)


class GatewayReleasedResourcePagination(BoundedLimitOffsetPagination):
    default_limit = INNER_BOUNDED_LIST_DEFAULT_LIMIT
    max_limit = INNER_BOUNDED_LIST_MAX_LIMIT


class _GatewayReleasedResourceApiMixin:
    serializer_class = serializers.GatewayReleasedResourceOutputSLZ
    permission_classes = [OpenAPIV2GatewayNamePermission]

    def get_released_resources(self, request, resource_names=None):
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            visible = gateway_filter_by_app_tenant_id(
                Gateway.objects.filter(pk=request.gateway.pk),
                tenant_id,
            ).exists()
            if not visible:
                raise Http404

        return get_gateway_released_resources(
            gateway_id=request.gateway.id,
            resource_names=resource_names,
        )

    def serialize_released_resources(self, resources, fields):
        oauth2_app_enabled = self.request.gateway.oauth2_app_enabled
        items = [
            {
                "id": resource.resource_id,
                "name": resource.resource_name,
                "is_public": resource.is_public,
                "oauth2_public_client_enabled": resource.oauth2_public_client_enabled,
                "oauth2_personal_client_enabled": resource.oauth2_personal_client_enabled,
                "oauth2_app_delegated_enabled": oauth2_app_enabled and resource.oauth2_app_delegated_enabled,
                "oauth2_app_only_enabled": oauth2_app_enabled and resource.oauth2_app_only_enabled,
                "description": (resource.data or {}).get("description", ""),
                "description_en": (resource.data or {}).get("description_en"),
                "is_deprecated": (resource.data or {}).get("is_deprecated", False),
                "deprecated_note": (resource.data or {}).get("deprecated_note", ""),
            }
            for resource in resources
        ]
        return self.get_serializer(items, many=True, fields=fields).data


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取指定网关当前已发布资源",
        parameters=[serializers.GatewayReleasedResourceListInputSLZ],
        responses={status.HTTP_200_OK: serializers.GatewayReleasedResourceOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class GatewayReleasedResourceListApi(_GatewayReleasedResourceApiMixin, generics.ListAPIView):
    pagination_class = GatewayReleasedResourcePagination

    def list(self, request, gateway_name, *args, **kwargs):
        input_slz = serializers.GatewayReleasedResourceListInputSLZ(data=request.query_params)
        input_slz.is_valid(raise_exception=True)
        data = input_slz.validated_data

        queryset = self.get_released_resources(request)
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(self.serialize_released_resources(page, data.get("fields")))


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="按名称查询指定网关当前已发布资源",
        parameters=[serializers.GatewayReleasedResourceLookupInputSLZ],
        responses={status.HTTP_200_OK: serializers.GatewayReleasedResourceOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class GatewayReleasedResourceLookupApi(_GatewayReleasedResourceApiMixin, generics.ListAPIView):
    def list(self, request, gateway_name, *args, **kwargs):
        input_slz = serializers.GatewayReleasedResourceLookupInputSLZ(data=request.query_params)
        input_slz.is_valid(raise_exception=True)
        data = input_slz.validated_data

        resources = self.get_released_resources(request, resource_names=data["names"])
        return OKJsonResponse(data=self.serialize_released_resources(resources, data.get("fields")))


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关列表，网关需公开且已发布",
        parameters=[serializers.GatewayListInputSLZ],
        responses={status.HTTP_200_OK: serializers.GatewayListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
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
        - 4. 满足 name / kind 过滤条件
        """
        slz = serializers.GatewayListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        name = slz.validated_data.get("name")
        fuzzy = slz.validated_data.get("fuzzy")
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
        responses={status.HTTP_200_OK: serializers.GatewayRetrieveOutputSLZ()},
        tags=["OpenAPI.V2.Inner"],
    ),
)
@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="删除网关，仅支持 bp- 开头的网关",
        responses={status.HTTP_204_NO_CONTENT: None},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class GatewayRetrieveDestroyApi(generics.RetrieveDestroyAPIView):
    """
    获取/删除网关
    - 删除：网关必须处于停用状态才能删除
    - 删除：仅支持 bp- 开头的网关，避免误操作
    """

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

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()

        # 校验网关名称前缀
        _validate_gateway_name_prefix(instance.name)

        instance_id = instance.id

        # 网关为"停用"状态，才可以删除
        if instance.is_active:
            raise error_codes.FAILED_PRECONDITION.format(_("请先停用网关，然后再删除。"), replace=True)

        # 触发网关删除发布，只对已发布的 stage 进行下架
        # is_sync=True 因为需要先删除环境再删除数据库数据，否则异步任务会失败
        released_stage_ids = Release.objects.filter(gateway_id=instance_id).values_list("stage_id", flat=True)
        for stage_id in released_stage_ids:
            trigger_gateway_publish(
                PublishSourceEnum.GATEWAY_DELETE,
                request.user.username,
                instance_id,
                stage_id,
                is_sync=True,
                user_credentials=None,
            )

        # 删除网关及相关数据
        GatewayHandler.delete_gateway(instance_id, operated_by=request.user.username)

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


def _gateway_member_audit_records(members) -> list[dict[str, str]]:
    return [{"username": member.username, "role": member.role} for member in members]


@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="按用户名批量删除网关维护人",
        parameters=[serializers.GatewayMaintainerDeleteInputSLZ],
        responses={status.HTTP_200_OK: serializers.GatewayMaintainerDeleteOutputSLZ()},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class GatewayMaintainerDeleteApi(generics.GenericAPIView):
    permission_classes = [OpenAPIV2GatewayNamePermission]
    serializer_class = serializers.GatewayMaintainerDeleteInputSLZ

    def delete(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)

        username = request.user.username or settings.GATEWAY_DEFAULT_CREATOR
        members_before = GatewayMember.objects.list_gateway_members(request.gateway.id)
        deleted_members = delete_gateway_members(
            request.gateway,
            slz.validated_data["maintainers"],
            username,
        )
        deleted_usernames = [member.username for member in deleted_members]
        if deleted_usernames:
            members_after = GatewayMember.objects.list_gateway_members(request.gateway.id)
            Auditor.record_gateway_op_success(
                op_type=OpTypeEnum.DELETE,
                username=username,
                gateway_id=request.gateway.id,
                instance_id=request.gateway.id,
                instance_name=request.gateway.name,
                data_before={"maintainers": _gateway_member_audit_records(members_before)},
                data_after={"maintainers": _gateway_member_audit_records(members_after)},
                comment=_("移除网关维护人({app_code})").format(app_code=request.app.app_code),
            )

        output_slz = serializers.GatewayMaintainerDeleteOutputSLZ({"deleted": deleted_usernames})
        return OKJsonResponse(data=output_slz.data)


def _is_listed_permission_resource(resource: Dict[str, Any]) -> bool:
    """开发者中心按此列表展示、检索可调用的资源

    - 校验应用权限的资源：只列出允许主动申请且要求应用认证的资源（兼容层级约束落地前的存量数据）
    - 不校验应用权限的资源（含无需认证）：即使不允许申请也列出，permission_level 为 unlimited，
      提示调用方无需申请权限；调用时仍须满足资源的认证要求
    """
    if resource["resource_perm_required"]:
        return bool(resource["allow_apply_permission"] and resource["app_verified_required"])
    return True


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[serializers.AppResourcePermissionListInputSLZ],
        responses={status.HTTP_200_OK: serializers.GatewayPermissionResourceListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class GatewayPermissionResourceListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2GatewayNamePermission]

    def list(self, request, *args, **kwargs):
        if not request.gateway.is_active_and_public:
            return OKJsonResponse(data=[])

        slz = serializers.AppResourcePermissionListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        resources = ResourceVersionHandler.get_released_public_resources(request.gateway.id)

        resources = [resource for resource in resources if _is_listed_permission_resource(resource)]

        resource_permissions = ResourcePermissionBuilder(
            self.request.gateway,
            slz.validated_data["target_app_code"],
        ).build(resources)

        slz = serializers.GatewayPermissionResourceListOutputSLZ(
            sorted(resource_permissions, key=operator.itemgetter("permission_level", "name")),
            many=True,
        )
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[serializers.AppGatewayPermissionInputSLZ],
        responses={status.HTTP_200_OK: serializers.AppGatewayPermissionOutputSLZ()},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class GatewayAppPermissionIsAllowedApplyCheckApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2GatewayNamePermission]
    serializer_class = serializers.AppGatewayPermissionInputSLZ

    def get(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)

        allow, reason = PermissionDimensionManager.get_manager(GrantDimensionEnum.API.value).allow_apply_permission(
            request.gateway.id, slz.validated_data["target_app_code"]
        )

        return OKJsonResponse(
            data={
                "allow_apply_by_gateway": allow,
                "reason": reason,
            }
        )


@method_decorator(
    name="post",
    decorator=extend_schema(
        request=serializers.GatewayAppPermissionApplyCreateInputSLZ,
        responses={status.HTTP_201_CREATED: serializers.GatewayAppPermissionApplyCreateOutputSLZ()},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class GatewayAppPermissionApplyCreateApi(generics.CreateAPIView):
    """
    PaaS 中应用申请访问网关 API 的权限
    - 提供给 paas3 开发者中心的接口
    """

    permission_classes = [OpenAPIV2GatewayNamePermission]

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        """
        创建申请资源权限的申请单据
        """
        slz = serializers.GatewayAppPermissionApplyCreateInputSLZ(
            data=request.data,
            context={
                "request": request,
            },
        )
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        app_code = data["target_app_code"]
        # 全租户网关，谁都可以申请，单租户网关，只能本租户应用/全租户应用申请
        if settings.ENABLE_MULTI_TENANT_MODE and request.gateway.tenant_mode != TenantModeEnum.GLOBAL.value:
            gateway_tenant_id = request.gateway.tenant_id
            app_tenant_mode, app_tenant_id = get_app_tenant_info(app_code)
            if app_tenant_mode != TenantModeEnum.GLOBAL.value and app_tenant_id != gateway_tenant_id:
                raise error_codes.NO_PERMISSION.format(
                    f"app_code={app_code} is belongs to tenant {app_tenant_id}, should not apply the gateway of tenant {gateway_tenant_id}",
                    replace=True,
                )

        resource_ids = data.get("resource_ids") or []
        if resource_ids:
            released_resources = ResourceVersionHandler.get_released_public_resources(request.gateway.id)
            _validate_resource_ids_in_released_resources(resource_ids, released_resources)

        manager = PermissionDimensionManager.get_manager(data["grant_dimension"])
        record = manager.create_apply_record(
            app_code,
            request.gateway,
            data.get("resource_ids") or [],
            data["grant_dimension"],
            data["reason"],
            data.get("expire_days", PermissionApplyExpireDaysEnum.FOREVER.value),
            request.user.username,
        )

        # ITSM 单据创建成功后，不再发送邮件通知
        if not record.itsm_ticket_id:
            try:
                apply_async_on_commit(send_mail_for_perm_apply, args=[record.id])
            except Exception:  # pylint: disable=broad-except
                logger.exception("send mail to gateway manager fail. apply_record_id=%s", record.id)

        return OKJsonResponse(
            status=status.HTTP_201_CREATED,
            data={
                "record_id": record.id,
                "itsm_ticket_id": record.itsm_ticket_id or "",
                "itsm_ticket_url": ItsmPermissionApplyHelper.build_ticket_url(record.itsm_ticket_id),
                "approval_url": build_gateway_permission_approval_url(record.gateway_id, record.itsm_ticket_id),
            },
        )


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="权限续期",
        request=serializers.AppPermissionRenewInputSLZ,
        responses={status.HTTP_204_NO_CONTENT: None},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class AppPermissionRenewApi(generics.CreateAPIView):
    """
    权限续期
    """

    permission_classes = [OpenAPIV2Permission]

    def post(self, request, *args, **kwargs):
        slz = serializers.AppPermissionRenewInputSLZ(
            data=request.data,
            context={
                "request": request,
            },
        )
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        ResourcePermissionHandler.renew_resource_permissions_by_resource_ids(
            bk_app_code=data["target_app_code"],
            resource_ids=data["resource_ids"],
            expire_days=data["expire_days"],
        )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[serializers.AppPermissionListInputSLZ],
        responses={status.HTTP_200_OK: serializers.AppResourcePermissionListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class AppPermissionListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        """已申请权限列表"""
        slz = serializers.AppPermissionListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        permissions = AppPermissionBuilder(data["target_app_code"]).build()
        slz = serializers.AppResourcePermissionListOutputSLZ(permissions, many=True)
        output_data = sorted(slz.data, key=operator.itemgetter("gateway_name", "name"))
        return OKJsonResponse(data=output_data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[serializers.AppPermissionRecordListInputSLZ],
        responses={status.HTTP_200_OK: serializers.AppPermissionRecordListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class AppPermissionRecordListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.AppPermissionRecordListInputSLZ

    def list(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = AppPermissionRecord.objects.select_related("gateway")
        queryset = AppPermissionRecord.objects.filter_record(
            queryset,
            bk_app_code=data["target_app_code"],
            applied_by=data.get("applied_by"),
            applied_time_start=data.get("applied_time_start"),
            applied_time_end=data.get("applied_time_end"),
            status=data.get("apply_status"),
            query=data.get("query"),
            order_by="-id",
        )

        page = self.paginate_queryset(queryset)
        gateway_ids = {record.gateway_id for record in page}
        slz = serializers.AppPermissionRecordListOutputSLZ(
            page,
            many=True,
            context={
                "gateway_approvers_map": GatewayMember.objects.build_gateway_approvers_map(gateway_ids),
            },
        )
        return self.get_paginated_response(slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[serializers.AppPermissionRecordRetrieveInputSLZ],
        responses={status.HTTP_200_OK: serializers.AppPermissionRecordOutputSLZ()},
        tags=["OpenAPI.V2.Inner"],
    ),
)
@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="删除已取消的 API 网关权限申请记录",
        parameters=[serializers.PermissionApplyRecordOperateInputSLZ],
        responses={status.HTTP_204_NO_CONTENT: None},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class AppPermissionRecordRetrieveDestroyApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.AppPermissionRecordRetrieveInputSLZ
    lookup_field = "id"

    def get_queryset(self):
        return Gateway.objects.all()

    def get_object(self):
        record_id = self.kwargs["record_id"]

        slz = serializers.AppPermissionRecordRetrieveInputSLZ(data=self.request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        try:
            return AppPermissionRecord.objects.select_related("gateway").get(
                bk_app_code=data["target_app_code"],
                id=record_id,
            )
        except AppPermissionRecord.DoesNotExist:
            raise error_codes.NOT_FOUND

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()

        slz = serializers.AppPermissionRecordOutputSLZ(
            instance,
            context={
                "resource_id_map": ResourceHandler.get_id_to_resource(gateway_id=instance.gateway.id),
                "gateway_approvers_map": GatewayMember.objects.build_gateway_approvers_map([instance.gateway_id]),
            },
        )
        return OKJsonResponse(data=slz.data)

    def delete(self, request, record_id: int, *args, **kwargs):
        slz = serializers.PermissionApplyRecordOperateInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        WorkbenchPermissionHandler.delete_gateway_permission_apply_by_app(
            record_id=record_id,
            bk_app_code=data["target_app_code"],
            operated_by=data["operated_by"],
            tenant_id=get_request_tenant_id(request),
        )
        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="取消待审批的 API 网关权限申请",
        request=serializers.PermissionApplyRecordOperateInputSLZ,
        responses={status.HTTP_204_NO_CONTENT: None},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class AppPermissionRecordCancelApi(generics.CreateAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.PermissionApplyRecordOperateInputSLZ

    def post(self, request, record_id: int, *args, **kwargs):
        slz = self.get_serializer(data=request.data)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        WorkbenchPermissionHandler.cancel_gateway_permission_apply_by_app(
            record_id=record_id,
            bk_app_code=data["target_app_code"],
            operated_by=data["operated_by"],
            tenant_id=get_request_tenant_id(request),
        )
        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="查询应用维度告警记录列表",
        parameters=[serializers.AppAlarmRecordListInputSLZ],
        responses={status.HTTP_200_OK: serializers.AppAlarmRecordListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class AppAlarmRecordListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.AppAlarmRecordListInputSLZ

    def list(self, request, *args, **kwargs):
        app_code = kwargs["app_code"]
        BKAppCodeValidator()(app_code)

        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        queryset = AlarmRecord.objects.filter(
            app_code=app_code,
            alarm_type=AlarmTypeEnum.APP_REQUEST.value,
        ).select_related("gateway")

        if data.get("status"):
            queryset = queryset.filter(status=data["status"])

        if data.get("gateway_name"):
            queryset = queryset.filter(gateway__name=data["gateway_name"])

        if data.get("resource_name"):
            queryset = self._filter_by_resource_name(
                queryset,
                resource_name=data["resource_name"],
                gateway_name=data.get("gateway_name"),
            )

        if data.get("time_start") and data.get("time_end"):
            queryset = queryset.filter(created_time__range=(data["time_start"], data["time_end"]))

        queryset = queryset.order_by("-id")

        page = self.paginate_queryset(queryset)

        output_data = self._build_output_data(page)
        output_slz = serializers.AppAlarmRecordListOutputSLZ(output_data, many=True)
        return self.get_paginated_response(output_slz.data)

    def _build_output_data(self, records):
        resource_ids = set()
        for record in records:
            resource_id = record.resource_id
            if isinstance(resource_id, int):
                resource_ids.add(resource_id)

        resource_name_map = dict(Resource.objects.filter(id__in=resource_ids).values_list("id", "name"))

        output_data = []
        for record in records:
            resource_id = record.resource_id
            if not isinstance(resource_id, int):
                resource_id = None

            output_data.append(
                {
                    "id": record.id,
                    "alarm_id": record.alarm_id,
                    "status": record.status,
                    "status_display": AlarmStatusEnum.get_choice_label(record.status),
                    "created_time": record.created_time,
                    "gateway_name": record.gateway.name if record.gateway else "",
                    "stage": record.stage,
                    "resource_id": resource_id,
                    "resource_name": resource_name_map.get(resource_id, ""),
                    "request_id": self._extract_request_id(record.message),
                    "message": record.message,
                }
            )
        return output_data

    def _filter_by_resource_name(self, queryset, resource_name: str, gateway_name: str = ""):
        resource_id = (
            Resource.objects.filter(gateway__name=gateway_name, name=resource_name)
            .values_list("id", flat=True)
            .first()
        )
        if not resource_id:
            return queryset.none()

        return queryset.filter(resource_id=resource_id)

    def _extract_request_id(self, message: str) -> str:
        if not message:
            return ""

        request_id_pattern = re.compile(r"请求\s*ID[:：]\s*([^\s]+)")
        matched = request_id_pattern.search(message)
        if not matched:
            return ""

        return matched.group(1)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="查询应用维度调用流水日志列表（开发者视角）",
        parameters=[serializers.AppRequestLogListInputSLZ],
        responses={status.HTTP_200_OK: serializers.AppRequestLogPaginatedOutputSLZ()},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class AppRequestLogListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.AppRequestLogListInputSLZ
    pagination_class = None

    _output_fields = [
        "request_id",
        "timestamp",
        "gateway_name",
        "stage",
        "resource_id",
        "resource_name",
        "method",
        "http_host",
        "http_path",
        "status",
        "request_duration",
        "llm_summary",
        "code_name",
        "error",
        "response_desc",
    ]

    def list(self, request, *args, **kwargs):
        app_code = kwargs["app_code"]
        BKAppCodeValidator()(app_code)

        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        include_conditions = [("app_code", app_code)]
        if data.get("gateway_name"):
            include_conditions.append(("gateway_name", data["gateway_name"]))
        if data.get("resource_name"):
            include_conditions.append(("resource_name", data["resource_name"]))
        if data.get("request_id"):
            include_conditions.append(("request_id", data["request_id"]))
        if data.get("status"):
            include_conditions.append(("status", str(data["status"])))

        client = LogSearchClient(
            include_conditions=include_conditions,
            time_start=time_utils.timestamp(data["time_start"]),
            time_end=time_utils.timestamp(data["time_end"]),
            output_fields=self._output_fields,
        )
        total_count, logs = client.search_logs(offset=data["offset"], limit=data["limit"])
        output_data = self._build_output_data(logs)

        output_slz = serializers.AppRequestLogListOutputSLZ(output_data, many=True)
        return OKJsonResponse(data={"count": total_count, "results": output_slz.data})

    def _build_output_data(self, logs):
        return [
            {
                "request_id": log.get("request_id", ""),
                "timestamp": log.get("timestamp"),
                "gateway_name": log.get("gateway_name", ""),
                "stage": log.get("stage", ""),
                "resource_id": log.get("resource_id"),
                "resource_name": log.get("resource_name", ""),
                "method": log.get("method", ""),
                "http_host": log.get("http_host", ""),
                "http_path": log.get("http_path", ""),
                "status": log.get("status"),
                "request_duration": log.get("request_duration"),
                "llm_summary": log.get("llm_summary"),
                "code_name": log.get("code_name", ""),
                "error": log.get("error", ""),
                "response_desc": log.get("response_desc", ""),
            }
            for log in logs
        ]


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="MCPServer 权限列表",
        parameters=[serializers.MCPServerPermissionListInputSLZ],
        responses={status.HTTP_200_OK: serializers.MCPServerPermissionListOutputSLZ()},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class MCPServerPermissionListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = serializers.MCPServerPermissionListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = MCPServer.objects.filter(
            is_public=True,
            status=MCPServerStatusEnum.ACTIVE.value,
        ).select_related("gateway", "stage")
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)

        keyword = data.get("keyword")
        if keyword:
            queryset = queryset.filter(Q(name__icontains=keyword) | Q(description__icontains=keyword))

        mcp_servers = list(queryset)
        mcp_server_ids = [mcp_server.id for mcp_server in mcp_servers]
        gateway_approvers_map = GatewayMember.objects.build_gateway_approvers_map(
            {mcp_server.gateway_id for mcp_server in mcp_servers}
        )
        target_app_code = data["target_app_code"]

        # 1. 查询 MCPServerAppPermission（实际权限表），覆盖主动授权（grant）和申请通过（apply）两种场景
        granted_mcp_server_ids: set = set(
            MCPServerAppPermission.objects.filter(
                bk_app_code=target_app_code,
                mcp_server_id__in=mcp_server_ids,
            ).values_list("mcp_server_id", flat=True)
        )

        # 2. 查询 MCPServerAppPermissionApply（申请记录表），用于展示申请状态和处理人
        mcp_server_permission_status: Dict[int, str] = {}
        mcp_server_permission_apply_status = MCPServerAppPermissionApply.objects.filter(
            bk_app_code=target_app_code,
            mcp_server_id__in=mcp_server_ids,
            is_deleted=False,
        )
        mcp_server_permission_apply_status = mcp_server_permission_apply_status.order_by("-applied_time").values(
            "mcp_server_id", "status", "handled_by", "itsm_ticket_id"
        )

        mcp_server_permission_handled_by: Dict[int, str] = {}
        mcp_server_permission_itsm_ticket_id: Dict[int, str] = {}
        for obj in mcp_server_permission_apply_status:
            mcp_server_permission_handled_by[obj["mcp_server_id"]] = obj["handled_by"]
            if not mcp_server_permission_status.get(obj["mcp_server_id"]):
                mcp_server_permission_status[obj["mcp_server_id"]] = obj["status"]
                mcp_server_permission_itsm_ticket_id[obj["mcp_server_id"]] = obj.get("itsm_ticket_id") or ""

        # 3. 已有实际权限的 mcp_server，状态覆盖为 OWNED
        for mcp_server_id in granted_mcp_server_ids:
            mcp_server_permission_status[mcp_server_id] = MCPServerPermissionStatusEnum.OWNED.value

        mcp_server_permissions = []
        # Build categories map for queryset
        categories_map = MCPServerHandler.build_categories_map(mcp_server_ids)

        # 计算最低权限级别，用于判断是否展示应用态 URL
        least_privileges = MCPServerHandler.get_least_privileges_by_server(mcp_servers)

        for obj in mcp_servers:
            permission_status = mcp_server_permission_status.get(
                obj.id, MCPServerPermissionStatusEnum.NEED_APPLY.value
            )
            if permission_status == MCPServerAppPermissionApplyStatusEnum.CANCELED.value:
                permission_status = MCPServerPermissionStatusEnum.NEED_APPLY.value
            handled_by = mcp_server_permission_handled_by.get(obj.id)
            itsm_ticket_id = mcp_server_permission_itsm_ticket_id.get(obj.id, "")

            if permission_status in [
                MCPServerPermissionStatusEnum.REJECTED.value,
                MCPServerPermissionStatusEnum.NEED_APPLY.value,
            ]:
                action = MCPServerPermissionActionEnum.APPLY.value
            else:
                action = ""

            mcp_server_permissions.append(
                {
                    "mcp_server": obj,
                    "permission": {
                        "status": permission_status,
                        "action": action,
                        "expires_in": None,
                        "handled_by": [handled_by] if handled_by else gateway_approvers_map.get(obj.gateway_id, []),
                        "mcp_server_id": obj.id,
                        "gateway_id": obj.gateway_id,
                        "itsm_ticket_id": itsm_ticket_id,
                        "tenant_mode": obj.gateway.tenant_mode,
                        "tenant_id": obj.gateway.tenant_id,
                    },
                }
            )

        slz = serializers.MCPServerPermissionListOutputSLZ(
            mcp_server_permissions,
            many=True,
            context={
                "categories": categories_map,
                "least_privileges": least_privileges,
            },
        )
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="MCPServer 申请权限/批量申请权限",
        request=serializers.MCPServerAppPermissionApplyCreateInputSLZ,
        responses={status.HTTP_200_OK: serializers.MCPServerAppPermissionApplyCreateOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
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
            data["target_app_code"],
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
        return OKJsonResponse(status=status.HTTP_200_OK, data=output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="MCPServer 已申请权限列表",
        parameters=[serializers.MCPServerAppPermissionListInputSLZ],
        responses={status.HTTP_200_OK: serializers.MCPServerAppPermissionListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class MCPServerAppPermissionListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.MCPServerAppPermissionListInputSLZ

    def list(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)

        target_app_code = slz.validated_data["target_app_code"]

        # 1. 查询 MCPServerAppPermission 表，获取所有有实际权限的 mcp_server（包括主动授权和申请通过）
        # unique_together = ("bk_app_code", "mcp_server") 保证不会重复
        granted_permissions = MCPServerAppPermission.objects.filter(
            bk_app_code=target_app_code,
        ).select_related("mcp_server", "mcp_server__gateway", "mcp_server__stage")
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            granted_permissions = mcp_server_related_filter_by_user_tenant_id(granted_permissions, tenant_id)
        granted_permissions = list(granted_permissions)
        gateway_approvers_map = GatewayMember.objects.build_gateway_approvers_map(
            {permission.mcp_server.gateway_id for permission in granted_permissions}
        )

        # 2. 查询申请通过的记录，用于获取 handled_by 信息
        approved_applies = MCPServerAppPermissionApply.objects.filter(
            bk_app_code=target_app_code,
            status__in=[MCPServerAppPermissionApplyStatusEnum.APPROVED.value],
        ).order_by("-applied_time")
        if tenant_id:
            approved_applies = mcp_server_related_filter_by_user_tenant_id(approved_applies, tenant_id)
        handled_by_map = {obj.mcp_server_id: obj.handled_by for obj in approved_applies}

        mcp_servers = [perm.mcp_server for perm in granted_permissions]

        # 计算最低权限级别，用于判断是否展示应用态 URL
        least_privileges = MCPServerHandler.get_least_privileges_by_server(mcp_servers)

        # Build categories map
        categories_map = MCPServerHandler.build_categories_map([perm.mcp_server_id for perm in granted_permissions])

        mcp_server_permissions = [
            {
                "mcp_server": perm.mcp_server,
                "permission": {
                    "status": MCPServerPermissionStatusEnum.OWNED.value,
                    "action": "",
                    "expires_in": None,
                    "handled_by": [handled_by_map[perm.mcp_server_id]]
                    if handled_by_map.get(perm.mcp_server_id)
                    else gateway_approvers_map.get(perm.mcp_server.gateway_id, []),
                    "mcp_server_id": perm.mcp_server_id,
                    "gateway_id": perm.mcp_server.gateway_id,
                    "tenant_mode": perm.mcp_server.gateway.tenant_mode,
                    "tenant_id": perm.mcp_server.gateway.tenant_id,
                },
            }
            for perm in granted_permissions
        ]

        slz = serializers.MCPServerAppPermissionListOutputSLZ(
            mcp_server_permissions,
            many=True,
            context={
                "categories": categories_map,
                "least_privileges": least_privileges,
            },
        )
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="MCPServer 申请记录列表",
        parameters=[serializers.MCPServerAppPermissionRecordListInputSLZ],
        responses={status.HTTP_200_OK: serializers.MCPServerAppPermissionRecordListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class MCPServerAppPermissionRecordListApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.MCPServerAppPermissionRecordListInputSLZ

    def list(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = MCPServerPermissionHandler.filter_records(
            data["target_app_code"],
            data.get("applied_by"),
            data.get("apply_status"),
            data.get("query"),
            data.get("applied_time_start"),
            data.get("applied_time_end"),
        ).select_related(
            "mcp_server",
            "mcp_server__gateway",
            "mcp_server__stage",
        )
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = mcp_server_related_filter_by_user_tenant_id(queryset, tenant_id)
        records = list(queryset)
        gateway_approvers_map = GatewayMember.objects.build_gateway_approvers_map(
            {record.mcp_server.gateway_id for record in records}
        )

        mcp_server_permission_records = [
            {
                "mcp_server": obj.mcp_server,
                "record": {
                    "id": obj.id,
                    "bk_app_code": obj.bk_app_code,
                    "applied_by": obj.applied_by,
                    "applied_time": obj.applied_time,
                    "handled_by": [obj.handled_by]
                    if obj.handled_by
                    else gateway_approvers_map.get(obj.mcp_server.gateway_id, []),
                    "handled_time": obj.handled_time,
                    "apply_status": obj.status,
                    "apply_status_display": MCPServerAppPermissionApplyStatusEnum.get_choice_label(obj.status),
                    "comment": obj.comment,
                    "reason": obj.reason,
                    "expire_days": obj.expire_days,
                    "itsm_ticket_id": obj.itsm_ticket_id,
                    "mcp_server_id": obj.mcp_server_id,  # 添加 mcp_server_id 用于构建审批 URL
                    "gateway_id": obj.mcp_server.gateway_id,  # 在 record 中也添加 gateway_id
                    "tenant_mode": obj.mcp_server.gateway.tenant_mode,
                    "tenant_id": obj.mcp_server.gateway.tenant_id,
                },
            }
            for obj in records
        ]

        # Build categories map
        categories_map = MCPServerHandler.build_categories_map([obj.mcp_server_id for obj in records])

        # 计算最低权限级别，用于判断是否展示应用态 URL
        mcp_servers = [obj.mcp_server for obj in records]
        least_privileges = MCPServerHandler.get_least_privileges_by_server(mcp_servers)

        slz = serializers.MCPServerAppPermissionRecordListOutputSLZ(
            mcp_server_permission_records,
            many=True,
            context={
                "categories": categories_map,
                "least_privileges": least_privileges,
                "permission_display_names": ResourcePermissionHandler.build_permission_display_names(
                    [item["record"] for item in mcp_server_permission_records]
                ),
            },
        )

        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="MCPServer 申请记录详情",
        parameters=[serializers.MCPServerAppPermissionRecordRetrieveInputSLZ],
        responses={status.HTTP_200_OK: serializers.MCPServerAppPermissionRecordRetrieveOutputSLZ()},
        tags=["OpenAPI.V2.Inner"],
    ),
)
@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="删除已取消的 MCP Server 权限申请记录",
        parameters=[serializers.PermissionApplyRecordOperateInputSLZ],
        responses={status.HTTP_204_NO_CONTENT: None},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class MCPServerAppPermissionRecordRetrieveDestroyApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIV2Permission]
    queryset = MCPServerAppPermissionApply.objects.all()
    serializer_class = serializers.MCPServerAppPermissionRecordRetrieveOutputSLZ
    lookup_field = "id"

    def get_object(self):
        record_id = self.kwargs["record_id"]

        slz = serializers.MCPServerAppPermissionRecordRetrieveInputSLZ(data=self.request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        try:
            queryset = MCPServerAppPermissionApply.objects.select_related(
                "mcp_server",
                "mcp_server__gateway",
                "mcp_server__stage",
            ).filter(
                bk_app_code=data["target_app_code"],
                id=record_id,
            )
            tenant_id = get_request_tenant_id(self.request)
            if tenant_id:
                queryset = mcp_server_related_filter_by_user_tenant_id(queryset, tenant_id)
            return queryset.get()
        except MCPServerAppPermissionApply.DoesNotExist:
            raise error_codes.NOT_FOUND

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        gateway_approvers_map = GatewayMember.objects.build_gateway_approvers_map([instance.mcp_server.gateway_id])

        mcp_server_permission_record = {
            "mcp_server": instance.mcp_server,
            "record": {
                "id": instance.id,
                "bk_app_code": instance.bk_app_code,
                "applied_by": instance.applied_by,
                "applied_time": instance.applied_time,
                "handled_by": [instance.handled_by]
                if instance.handled_by
                else gateway_approvers_map.get(instance.mcp_server.gateway_id, []),
                "handled_time": instance.handled_time,
                "apply_status": instance.status,
                "apply_status_display": MCPServerAppPermissionApplyStatusEnum.get_choice_label(instance.status),
                "comment": instance.comment,
                "reason": instance.reason,
                "expire_days": instance.expire_days,
                "itsm_ticket_id": instance.itsm_ticket_id,
                "mcp_server_id": instance.mcp_server_id,  # 添加 mcp_server_id 用于构建审批 URL
                "gateway_id": instance.mcp_server.gateway_id,  # 在 record 中也添加 gateway_id
                "tenant_mode": instance.mcp_server.gateway.tenant_mode,
                "tenant_id": instance.mcp_server.gateway.tenant_id,
            },
        }

        # Build categories map
        categories_map = MCPServerHandler.build_categories_map([instance.mcp_server_id])

        # 计算最低权限级别，用于判断是否展示应用态 URL
        least_privileges = MCPServerHandler.get_least_privileges_by_server([instance.mcp_server])

        context = {
            **self.get_serializer_context(),
            "categories": categories_map,
            "least_privileges": least_privileges,
            "permission_display_names": ResourcePermissionHandler.build_permission_display_names(
                [mcp_server_permission_record["record"]]
            ),
        }
        slz = self.get_serializer(mcp_server_permission_record, context=context)
        return OKJsonResponse(data=slz.data)

    def delete(self, request, record_id: int, *args, **kwargs):
        slz = serializers.PermissionApplyRecordOperateInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        WorkbenchPermissionHandler.delete_mcp_permission_apply_by_app(
            record_id=record_id,
            bk_app_code=data["target_app_code"],
            operated_by=data["operated_by"],
            tenant_id=get_request_tenant_id(request),
        )
        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="取消待审批的 MCP Server 权限申请",
        request=serializers.PermissionApplyRecordOperateInputSLZ,
        responses={status.HTTP_204_NO_CONTENT: None},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class MCPServerAppPermissionRecordCancelApi(generics.CreateAPIView):
    permission_classes = [OpenAPIV2Permission]
    serializer_class = serializers.PermissionApplyRecordOperateInputSLZ

    def post(self, request, record_id: int, *args, **kwargs):
        slz = self.get_serializer(data=request.data)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        WorkbenchPermissionHandler.cancel_mcp_permission_apply_by_app(
            record_id=record_id,
            bk_app_code=data["target_app_code"],
            operated_by=data["operated_by"],
            tenant_id=get_request_tenant_id(request),
        )
        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取全量的 MCPServer 列表（应用态接口）",
        parameters=[serializers.MCPServerListInputSLZ],
        responses={status.HTTP_200_OK: serializers.MCPServerListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class MCPServerListApi(generics.ListAPIView):
    """
    获取全量 MCP Server 列表
    - 应用态接口，返回所有的 MCP Server（包括公开和非公开）
    - 只返回活跃状态：status=ACTIVE, gateway.status=ACTIVE, stage.status=ACTIVE
    - 返回格式参考 v2_open_list_mcp_server，新增 prompt 相关数据
    """

    permission_classes = [OpenAPIV2Permission]
    pagination_class = MCPServerListPagination

    def list(self, request, *args, **kwargs):
        slz = serializers.MCPServerListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = MCPServerHandler.build_list_queryset(
            keyword=slz.validated_data.get("keyword"),
            order_by=slz.validated_data.get("order_by", "-updated_time"),
        )
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)

        page = self.paginate_queryset(queryset)
        fields = slz.validated_data.get("fields")
        return self.get_paginated_response(_serialize_mcp_servers(page, fields))


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="按 ID 或名称查询 MCPServer",
        parameters=[serializers.MCPServerLookupInputSLZ],
        responses={status.HTTP_200_OK: serializers.MCPServerListOutputSLZ(many=True)},
        tags=["OpenAPI.V2.Inner"],
    ),
)
class MCPServerLookupApi(generics.ListAPIView):
    permission_classes = [OpenAPIV2Permission]

    def list(self, request, *args, **kwargs):
        slz = serializers.MCPServerLookupInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = MCPServerHandler.build_list_queryset(
            ids=slz.validated_data.get("ids") or None,
            names=slz.validated_data.get("names") or None,
        )
        tenant_id = get_request_tenant_id(request)
        if tenant_id:
            queryset = gateway_mcp_server_filter_by_user_tenant_id(queryset, tenant_id)
        mcp_servers = list(queryset)
        fields = slz.validated_data.get("fields")
        return OKJsonResponse(data=_serialize_mcp_servers(mcp_servers, fields))


# ===================== 网关状态变更/删除 API =====================

# 状态变更和删除操作限制只能操作 bp- 开头的网关，避免误操作
GATEWAY_STATUS_CHANGE_AND_DELETE_ALLOWED_PREFIX = "bp-"


def _validate_gateway_name_prefix(gateway_name: str) -> None:
    """校验网关名称前缀，状态变更和删除操作只允许操作 bp- 开头的网关"""
    if not gateway_name.startswith(GATEWAY_STATUS_CHANGE_AND_DELETE_ALLOWED_PREFIX):
        raise error_codes.INVALID_ARGUMENT.format(
            _("只允许操作以 '{prefix}' 开头的网关，当前网关名称：{name}").format(
                prefix=GATEWAY_STATUS_CHANGE_AND_DELETE_ALLOWED_PREFIX, name=gateway_name
            ),
            replace=True,
        )


@method_decorator(
    name="put",
    decorator=extend_schema(
        description="更新网关状态（停用/启用），仅支持 bp- 开头的网关",
        request=serializers.GatewayUpdateStatusInputSLZ,
        responses={status.HTTP_204_NO_CONTENT: None},
        tags=["OpenAPI.V2.Inner"],
    ),
)
@extend_schema(tags=["OpenAPI.V2.Inner"])
class GatewayUpdateStatusApi(generics.UpdateAPIView):
    """
    更新网关状态
    - 停用网关：status=0
    - 启用网关：status=1
    - 仅支持 bp- 开头的网关，避免误操作
    """

    schema_request_partial = False

    permission_classes = [OpenAPIV2GatewayNamePermission]
    serializer_class = serializers.GatewayUpdateStatusInputSLZ
    lookup_url_kwarg = "gateway_name"
    lookup_field = "name"

    def get_queryset(self):
        return Gateway.objects.all()

    def update(self, request, *args, **kwargs):
        instance = self.get_object()

        # 校验网关名称前缀
        _validate_gateway_name_prefix(instance.name)

        slz = self.get_serializer(data=request.data)
        slz.is_valid(raise_exception=True)

        new_status = slz.validated_data["status"]
        is_need_publish = new_status != instance.status

        # 更新网关状态
        instance.status = new_status
        instance.save(update_fields=["status", "updated_time"])

        # 网关停用时，将网关下所有 MCPServer 设置为停用
        if new_status == GatewayStatusEnum.INACTIVE.value:
            MCPServerHandler.disable_servers(
                gateway_id=instance.id,
                username=request.user.username or settings.GATEWAY_DEFAULT_CREATOR,
                comment=_("网关停用，同步停用其 MCP Server"),
            )

        # 触发网关发布
        if is_need_publish:
            source = PublishSourceEnum.GATEWAY_ENABLE if instance.is_active else PublishSourceEnum.GATEWAY_DISABLE
            trigger_gateway_publish(source, request.user.username, instance.id, user_credentials=None)

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)
