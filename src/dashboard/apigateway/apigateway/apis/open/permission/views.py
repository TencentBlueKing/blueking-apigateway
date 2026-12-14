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
import logging
import operator
from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, cast

from blue_krill.async_utils.django_utils import apply_async_on_commit
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apigateway.apis.open.permission.helpers import (
    AppPermissionBuilder,
    ResourcePermissionBuilder,
)
from apigateway.apis.open.permissions import (
    OpenAPIGatewayIdPermission,
    OpenAPIGatewayNamePermission,
    OpenAPIGatewayRelatedAppPermission,
    OpenAPIPermission,
)
from apigateway.apis.request_context import get_request_gateway
from apigateway.apps.permission.constants import (
    GrantDimensionEnum,
    GrantTypeEnum,
    PermissionApplyExpireDaysEnum,
)
from apigateway.apps.permission.models import (
    AppPermissionRecord,
    AppResourcePermission,
)
from apigateway.apps.permission.tasks import send_mail_for_perm_apply
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.permission import PermissionDimensionManager, ResourcePermissionHandler
from apigateway.biz.resource import ResourceHandler
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.common.error_codes import error_codes
from apigateway.common.pagination import StandardLimitOffsetPagination
from apigateway.common.tenant.constants import TenantModeEnum
from apigateway.components.bkauth import get_app_tenant_info
from apigateway.core.models import Gateway, Resource
from apigateway.utils.responses import V1OKJsonResponse

from . import serializers

if TYPE_CHECKING:
    from django.db.models import QuerySet
    from rest_framework.serializers import ListSerializer

logger = logging.getLogger(__name__)


def _validate_resource_ids_in_released_resources(resource_ids: list[int], released_resources: list[dict]):
    if not resource_ids:
        return

    released_resource_ids = {resource["id"] for resource in released_resources}
    if set(resource_ids) - released_resource_ids:
        raise ValidationError({"resource_ids": [_("指定的部分资源 ID 不属于当前网关已发布资源。")]})


class ResourceViewSet(viewsets.ViewSet):
    permission_classes = [OpenAPIGatewayIdPermission]

    @extend_schema(
        parameters=[serializers.AppResourcePermissionInputSLZ()],
        responses={status.HTTP_200_OK: serializers.AppResourcePermissionOutputSLZ(many=True)},
        tags=["OpenAPI.V1"],
    )
    def list(self, request, *args, **kwargs):
        gateway = get_request_gateway(self.request)
        if not gateway.is_active_and_public:
            return V1OKJsonResponse("OK", data=[])

        slz = serializers.AppResourcePermissionInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        resources = ResourceVersionHandler.get_released_public_resources(gateway.id)

        # 只按 allow_apply_permission 过滤，与 v2 inner 可申请资源列表不同（v2 同时按应用认证、应用权限校验筛选，
        # 并列出不校验应用权限的资源）；PaaS 已不依赖本接口，保留原口径。存量 P=0 资源经层级归一化并重新发布后
        # allow_apply_permission 变为 false，会从本列表退出
        resources = list(filter(lambda x: x["allow_apply_permission"], resources))

        resource_permissions = ResourcePermissionBuilder(
            gateway,
            slz.validated_data["target_app_code"],
        ).build(resources)

        slz = serializers.AppResourcePermissionOutputSLZ(
            sorted(resource_permissions, key=operator.itemgetter("permission_level", "name")),
            many=True,
        )
        return V1OKJsonResponse("OK", data=slz.data)


@extend_schema(tags=["OpenAPI.V1"])
class AppGatewayPermissionViewSet(viewsets.GenericViewSet):
    permission_classes = [OpenAPIGatewayIdPermission]
    serializer_class = serializers.AppGatewayPermissionInputSLZ

    def allow_apply_by_gateway(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)

        allow, reason = PermissionDimensionManager.get_manager(GrantDimensionEnum.API.value).allow_apply_permission(
            request.gateway.id, slz.validated_data["target_app_code"]
        )

        return V1OKJsonResponse(
            "OK",
            data={
                "allow_apply_by_api": allow,
                "reason": reason,
            },
        )


class BaseAppPermissionApplyAPIView(APIView, metaclass=ABCMeta):
    @abstractmethod
    def get_serializer_class(self):
        pass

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
            data["target_app_code"],
            request.gateway,
            data.get("resource_ids") or [],
            data["grant_dimension"],
            data["reason"],
            data.get("expire_days", PermissionApplyExpireDaysEnum.FOREVER.value),
            request.user.username,
        )

        try:
            apply_async_on_commit(send_mail_for_perm_apply, args=[record.id])
        except Exception:  # pylint: disable=broad-except
            logger.exception("send mail to gateway manager fail. apply_record_id=%s", record.id)

        return V1OKJsonResponse(
            "OK",
            data={
                "record_id": record.id,
            },
        )


@extend_schema(tags=["OpenAPI.V1"])
class PaaSAppPermissionApplyAPIView(BaseAppPermissionApplyAPIView):
    """
    PaaS 中应用申请访问网关 API 的权限
    - 提供给 paas3 开发者中心的接口
    """

    permission_classes = [OpenAPIGatewayIdPermission]

    def get_serializer_class(self):
        return serializers.PaaSAppPermissionApplyInputSLZ


@extend_schema(tags=["OpenAPI.V1"])
class AppPermissionApplyV1APIView(BaseAppPermissionApplyAPIView):
    """
    普通应用直接申请访问网关 API 的权限
    - 提供给普通应用的接口
    - 支持应用，申请网关 API 的权限
    - 暂支持按网关申请，不支持按资源申请
    """

    # 使用 GatewayRelatedAppPermission 中设置 request.gateway 的功能，而不需要校验权限
    permission_classes = [OpenAPIGatewayNamePermission]

    def get_serializer_class(self):
        return serializers.AppPermissionApplyV1InputSLZ


@extend_schema(tags=["OpenAPI.V1"])
class AppPermissionGrantViewSet(viewsets.ViewSet):
    """网关关联应用，主动为应用授权访问网关 API 的权限"""

    permission_classes = [OpenAPIGatewayRelatedAppPermission]

    @extend_schema(request=serializers.GrantAppPermissionInputSLZ, responses={200: {"type": "null"}})
    def grant(self, request, *args, **kwargs):
        slz = serializers.GrantAppPermissionInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        resource_ids = list(
            Resource.objects.filter(gateway=request.gateway, name__in=data.get("resource_names") or []).values_list(
                "id", flat=True
            )
        )

        permission_model = PermissionDimensionManager.get_permission_model(data["grant_dimension"])
        permission_model.objects.save_permissions(
            gateway=request.gateway,
            resource_ids=resource_ids,
            bk_app_code=data["target_app_code"],
            expire_days=data.get("expire_days"),
            grant_type=GrantTypeEnum.INITIALIZE.value,
        )

        return V1OKJsonResponse("OK")


@extend_schema(tags=["OpenAPI.V1"])
class RevokeAppPermissionViewSet(viewsets.ViewSet):
    """网关关联应用，回收应用访问网关 API 的权限"""

    permission_classes = [OpenAPIGatewayRelatedAppPermission]

    @extend_schema(request=serializers.RevokeAppPermissionInputSLZ, responses={200: {"type": "null"}})
    def revoke(self, request, *args, **kwargs):
        slz = serializers.RevokeAppPermissionInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        permission_model = PermissionDimensionManager.get_permission_model(data["grant_dimension"])
        permission_model.objects.filter(
            gateway=request.gateway,
            bk_app_code__in=data["target_app_codes"],
        ).delete()

        return V1OKJsonResponse("OK")


@extend_schema(tags=["OpenAPI.V1"])
class AppPermissionRenewAPIView(APIView):
    """
    权限续期
    """

    permission_classes = [OpenAPIPermission]

    @extend_schema(request=serializers.AppPermissionRenewInputSLZ, responses={200: {"type": "null"}})
    def post(self, request, *args, **kwargs):
        slz = serializers.AppPermissionRenewInputSLZ(
            data=request.data,
            context={
                "request": request,
            },
        )
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        for gateway_id, resource_ids in ResourceHandler.group_by_gateway_id(data["resource_ids"]).items():
            gateway = Gateway.objects.get(id=gateway_id)
            # 如果应用 - 资源权限不存在，则将按网关的权限同步到应用 - 资源权限
            ResourcePermissionHandler.sync_from_gateway_permission(
                gateway=gateway,
                bk_app_code=data["target_app_code"],
                resource_ids=resource_ids,
            )
            AppResourcePermission.objects.renew_by_resource_ids(
                gateway=gateway,
                bk_app_code=data["target_app_code"],
                resource_ids=resource_ids,
                grant_type=GrantTypeEnum.RENEW.value,
                expire_days=data["expire_days"],
            )

        return V1OKJsonResponse("OK")


@extend_schema(tags=["OpenAPI.V1"])
class AppPermissionViewSet(viewsets.ViewSet):
    permission_classes = [OpenAPIPermission]

    @extend_schema(
        parameters=[serializers.AppPermissionInputSLZ],
        responses={200: serializers.AppResourcePermissionOutputSLZ(many=True)},
    )
    def list(self, request, *args, **kwargs):
        """已申请权限列表"""
        slz = serializers.AppPermissionInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        permissions = AppPermissionBuilder(data["target_app_code"]).build()
        slz = serializers.AppResourcePermissionOutputSLZ(permissions, many=True)
        return V1OKJsonResponse("OK", data=sorted(slz.data, key=operator.itemgetter("api_name", "name")))


@extend_schema(tags=["OpenAPI.V1"])
class AppPermissionRecordViewSet(viewsets.GenericViewSet):
    permission_classes = [OpenAPIPermission]
    serializer_class = serializers.AppPermissionRecordInputSLZ

    def list(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = AppPermissionRecord.objects.select_related("gateway")
        queryset: QuerySet[AppPermissionRecord] = AppPermissionRecord.objects.filter_record(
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
        if page is None:
            raise ImproperlyConfigured("This view requires pagination.")
        gateway_ids = {record.gateway_id for record in page}
        slz = serializers.AppPermissionRecordSLZ(
            page,
            many=True,
            context={
                "gateway_approvers_map": GatewayMember.objects.build_gateway_approvers_map(gateway_ids),
            },
        )
        paginator = self.paginator
        if not isinstance(paginator, StandardLimitOffsetPagination):
            raise ImproperlyConfigured("This view requires the standard paginator.")
        return V1OKJsonResponse("OK", data=paginator.get_paginated_data(cast("ListSerializer", slz).data))

    def retrieve(self, request, record_id: int, *args, **kwargs):
        slz = serializers.AppPermissionRecordInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        try:
            record = AppPermissionRecord.objects.select_related("gateway").get(
                bk_app_code=data["target_app_code"],
                id=record_id,
            )
        except AppPermissionRecord.DoesNotExist:
            raise error_codes.NOT_FOUND

        slz = serializers.AppPermissionRecordOutputSLZ(
            record,
            context={
                "resource_id_map": ResourceHandler.get_id_to_resource(gateway_id=record.gateway.id),
                "gateway_approvers_map": GatewayMember.objects.build_gateway_approvers_map([record.gateway_id]),
            },
        )
        return V1OKJsonResponse("OK", data=slz.data)
