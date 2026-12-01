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
import operator
from typing import List, Optional

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status

from apigateway.apis.open.permissions import (
    OpenAPIGatewayIdPermission,
    OpenAPIGatewayNamePermission,
    OpenAPIGatewayRelatedAppPermission,
    OpenAPIPermission,
)
from apigateway.apis.validation import as_drf_validation_error
from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.audit import Auditor
from apigateway.biz.data_plane import DataPlaneHandler, DataPlanesNotFoundError
from apigateway.biz.gateway import GatewayHandler, GatewayRelatedAppHandler, replace_gateway_administrators
from apigateway.common.cache import cache_on_arguments
from apigateway.common.constants import (
    CACHE_TIME_5_MINUTES,
    CallSourceTypeEnum,
)
from apigateway.common.tenant.query import gateway_filter_by_app_tenant_id
from apigateway.components.bkauth import get_app_tenant_info
from apigateway.core.constants import (
    GatewayKindNameEnum,
    convert_gateway_kind_name_to_value,
    convert_gateway_kind_to_name,
)
from apigateway.core.models import JWT, Gateway
from apigateway.service.contexts import GatewayAuthContext
from apigateway.service.data_plane import GatewayDataPlaneCompatibilityError
from apigateway.service.gateway_name import GatewayNameKindError
from apigateway.utils.django import get_model_dict
from apigateway.utils.responses import V1OKJsonResponse

from .serializers import (
    GatewayListV1InputSLZ,
    GatewayListV1OutputSLZ,
    GatewayMaintainerUpdateInputSLZ,
    GatewayRelatedAppsAddInputSLZ,
    GatewayRetrieveV1OutputSLZ,
    GatewaySyncInputSLZ,
    GatewayUpdateStatusInputSLZ,
)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关列表，网关需公开且已发布",
        parameters=[GatewayListV1InputSLZ],
        responses={status.HTTP_200_OK: GatewayListV1OutputSLZ(many=True)},
        tags=["OpenAPI.V1"],
    ),
)
class GatewayListApi(generics.ListAPIView):
    pagination_class = None
    serializer_class = GatewayListV1OutputSLZ
    permission_classes = [OpenAPIPermission]

    def get_queryset(self):
        return Gateway.objects.all()

    def list(self, request, *args, **kwargs):
        slz = GatewayListV1InputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        # 多租户环境，需要获取 tenant_mode/tenant_id作为过滤条件，是必传的
        tenant_id = None
        if settings.ENABLE_MULTI_TENANT_MODE:
            if not request.tenant_id:
                raise serializers.ValidationError("tenant_id is required in multi-tenant mode")
            tenant_id = request.tenant_id

        gateway_ids = self._filter_list_gateway_ids(
            name=data.get("name"),
            query=data.get("query"),
            user_auth_type=data.get("user_auth_type"),
            fuzzy=data.get("fuzzy"),
            tenant_id=tenant_id,
            kind=data.get("kind"),
        )
        # 缓存期间网关可能被停用或取消公开，查询时需重新过滤
        gateways = list(GatewayHandler.list_public_released_gateways().filter(id__in=gateway_ids))

        slz = self.get_serializer(
            gateways,
            many=True,
            context={
                "gateway_auth_configs": GatewayAuthContext().get_gateway_id_to_auth_config(gateway_ids),
                "gateway_administrators_map": GatewayMember.objects.build_gateway_administrators_map(gateway_ids),
            },
        )
        return V1OKJsonResponse(data=sorted(slz.data, key=operator.itemgetter("name")))

    @cache_on_arguments(expiration_time=CACHE_TIME_5_MINUTES)
    def _filter_list_gateway_ids(
        self,
        name: Optional[str] = None,
        query: Optional[str] = None,
        user_auth_type: Optional[str] = None,
        fuzzy: Optional[bool] = None,
        tenant_id: Optional[str] = None,
        kind: Optional[str] = None,
    ) -> List[int]:
        """
        获取可用的网关 ID 列表
        - 1. 已启用
        - 2. 公开
        - 3. 已发布
        - 4. 满足 name、query, user_auth_type 等过滤条件
        """
        queryset = GatewayHandler.list_public_released_gateways()

        # 可以申请全租户网关接口 + 本租户网关接口的权限
        if tenant_id:
            queryset = gateway_filter_by_app_tenant_id(queryset, tenant_id)

        if name:
            # 模糊匹配，查询名称中包含 name 的网关 or 精确匹配，查询名称为 name 的网关
            queryset = (
                queryset.filter(Q(name__contains=name) | Q(display_name__contains=name))
                if fuzzy
                else queryset.filter(name=name)
            )

        if query and fuzzy:
            queryset = queryset.filter(
                Q(name__icontains=query) | Q(description__icontains=query) | Q(display_name__icontains=query)
            )

        if kind:
            kind_query = Q(kind=convert_gateway_kind_name_to_value(kind))
            if kind == GatewayKindNameEnum.NORMAL.value:
                kind_query |= Q(kind__isnull=True)
            queryset = queryset.filter(kind_query)

        # 过滤出用户类型为指定类型的网关
        gateway_ids = list(queryset.values_list("id", flat=True))
        if user_auth_type:
            gateway_auth_configs = GatewayAuthContext().get_gateway_id_to_auth_config(gateway_ids)
            gateway_ids = [
                gateway_id
                for gateway_id, auth_config in gateway_auth_configs.items()
                if auth_config.user_auth_type == user_auth_type
            ]

        return gateway_ids


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: GatewayRetrieveV1OutputSLZ()},
        tags=["OpenAPI.V1"],
    ),
)
class GatewayIdRetrieveApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIGatewayIdPermission]
    serializer_class = GatewayRetrieveV1OutputSLZ
    lookup_url_kwarg = "gateway_id"
    lookup_field = "id"

    def get_queryset(self):
        return Gateway.objects.all()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        slz = self.get_serializer(
            instance,
            context={
                "gateway_administrators_map": GatewayMember.objects.build_gateway_administrators_map([instance.id]),
            },
        )
        return V1OKJsonResponse(data=slz.data)


class GatewayPublicKeyRetrieveApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIGatewayNamePermission]

    @extend_schema(
        responses={status.HTTP_200_OK: {"type": "object", "additionalProperties": True}}, tags=["OpenAPI.V1"]
    )
    def get(self, request, gateway_name: str, *args, **kwargs):
        jwt = JWT.objects.get(gateway=request.gateway)
        return V1OKJsonResponse(
            "OK",
            data={
                "issuer": getattr(settings, "JWT_ISSUER", ""),
                "public_key": jwt.public_key,
            },
        )


class GatewaySyncApi(generics.CreateAPIView):
    permission_classes = [OpenAPIGatewayRelatedAppPermission]
    allow_gateway_not_exist = True
    serializer_class = GatewaySyncInputSLZ

    @extend_schema(request=GatewaySyncInputSLZ, tags=["OpenAPI.V1"])
    @transaction.atomic
    def post(self, request, gateway_name: str, *args, **kwargs):
        gateway = getattr(request, "gateway", None)

        data_before = get_model_dict(gateway) if gateway else {}

        request.data["name"] = gateway_name
        # gateway 为 None，则应为新建；非 None，则应为更新；
        # slz 中仅校验数据，不保存网关数据，利用 GatewaySaver 处理网关的保存；
        # 抽象出 GatewaySaver，是因 django command 中需要复用此 saver 中保存网关数据的逻辑
        slz = self.get_serializer(gateway, data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data
        # assign the tenant_mode and tenant_id
        tenant_mode, tenant_id = get_app_tenant_info(request.app.app_code)
        data["tenant_mode"] = tenant_mode
        data["tenant_id"] = tenant_id

        # save gateway
        username = request.user.username or settings.GATEWAY_DEFAULT_CREATOR

        with as_drf_validation_error(DataPlanesNotFoundError, "data_planes"):
            data_plane_ids = DataPlaneHandler.get_sync_data_plane_ids(
                gateway_name=gateway_name,
                data_plane_names=data.get("data_planes"),
            )

        with (
            as_drf_validation_error(GatewayNameKindError, "name"),
            as_drf_validation_error(GatewayDataPlaneCompatibilityError, "data_planes"),
        ):
            gateway = GatewayHandler.sync_gateway(
                gateway,
                data,
                request.app.app_code,
                username,
                CallSourceTypeEnum.OpenAPI,
                data_plane_ids,
            )

        # record audit log
        Auditor.record_gateway_op_success(
            op_type=OpTypeEnum.MODIFY if slz.instance else OpTypeEnum.CREATE,
            username=username,
            gateway_id=gateway.id,
            instance_id=gateway.id,
            instance_name=gateway.name,
            data_before=data_before,
            data_after=get_model_dict(gateway),
        )

        return V1OKJsonResponse(
            "OK",
            data={
                "id": gateway.id,
                "name": gateway.name,
                "display_name": gateway.display_name_or_name,
                "kind": convert_gateway_kind_to_name(gateway.kind),
                "is_official": gateway.is_official,
            },
        )


class GatewayRelatedAppUpdateStatusApi(generics.CreateAPIView):
    permission_classes = [OpenAPIGatewayRelatedAppPermission]
    serializer_class = GatewayUpdateStatusInputSLZ

    @extend_schema(request=GatewayUpdateStatusInputSLZ, tags=["OpenAPI.V1"])
    def post(self, request, *args, **kwargs):
        slz = self.get_serializer(request.gateway, data=request.data)
        slz.is_valid(raise_exception=True)
        slz.save(updated_by=request.user.username)

        # record audit log
        gateway = request.gateway
        username = request.user.username or settings.GATEWAY_DEFAULT_CREATOR
        Auditor.record_gateway_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=username,
            gateway_id=gateway.id,
            instance_id=gateway.id,
            instance_name=gateway.name,
            data_before={"status": gateway.status},
            data_after={"status": slz.validated_data["status"]},
        )

        return V1OKJsonResponse()


class GatewayRelatedAppAddApi(generics.CreateAPIView):
    permission_classes = [OpenAPIGatewayRelatedAppPermission]
    serializer_class = GatewayRelatedAppsAddInputSLZ

    @extend_schema(request=GatewayRelatedAppsAddInputSLZ, tags=["OpenAPI.V1"])
    @transaction.atomic
    def post(self, request, gateway_name: str, *args, **kwargs):
        slz = self.get_serializer(data=request.data)
        slz.is_valid(raise_exception=True)

        target_app_codes = slz.validated_data["target_app_codes"]

        if settings.ENABLE_MULTI_TENANT_MODE:
            # check if all the target_app_codes are in the same tenant
            for app_code in target_app_codes:
                _, app_tenant_id = get_app_tenant_info(app_code)
                if app_tenant_id != request.gateway.tenant_id:
                    raise serializers.ValidationError(
                        {
                            "target_app_codes": f"app_code {app_code} not belong to the tenant {request.gateway.tenant_id}"
                        }
                    )

        related_app_codes_before, related_app_codes_after = GatewayRelatedAppHandler.sync_related_apps(
            gateway_id=request.gateway.id,
            bk_app_codes=target_app_codes,
        )
        added_app_codes = list(set(related_app_codes_after) - set(related_app_codes_before))

        # record audit log
        gateway = request.gateway
        username = request.user.username or settings.GATEWAY_DEFAULT_CREATOR
        Auditor.record_gateway_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=username,
            gateway_id=gateway.id,
            instance_id=gateway.id,
            instance_name=gateway.name,
            data_before={"related_app_codes": related_app_codes_before},
            data_after={"added_related_app_codes": added_app_codes},
        )

        return V1OKJsonResponse()


@extend_schema(tags=["OpenAPI.V1"])
class GatewayMaintainerUpdateApi(generics.UpdateAPIView):
    permission_classes = [OpenAPIGatewayIdPermission]
    serializer_class = GatewayMaintainerUpdateInputSLZ

    lookup_url_kwarg = "gateway_id"
    lookup_field = "id"

    def get_queryset(self):
        return Gateway.objects.all()

    @extend_schema(request=GatewayMaintainerUpdateInputSLZ, tags=["OpenAPI.V1"])
    @transaction.atomic
    def put(self, request, *args, **kwargs):
        slz = self.get_serializer(request.gateway, data=request.data)
        slz.is_valid(raise_exception=True)

        maintainers = slz.validated_data["maintainers"]

        # record audit log
        # gateway = request.gateway
        instance = self.get_object()

        # FIXME: if multi tenant mode, the maintainers should be the same tenant of the gateway
        # currently, the gateway list filtered by tenant_id, so it's not so important for now

        data_before = GatewayMember.objects.list_gateway_administrators(instance.id)

        username = request.user.username or settings.GATEWAY_DEFAULT_CREATOR
        replace_gateway_administrators(instance, maintainers, username)
        Auditor.record_gateway_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=username,
            gateway_id=instance.id,
            instance_id=instance.id,
            instance_name=instance.name,
            data_before={"maintainers": data_before},
            data_after={"maintainers": maintainers},
        )

        return V1OKJsonResponse()


@extend_schema(tags=["OpenAPI.V1"])
class GatewayIdUpdateStatusApi(generics.UpdateAPIView):
    permission_classes = [OpenAPIGatewayIdPermission]
    serializer_class = GatewayUpdateStatusInputSLZ

    lookup_url_kwarg = "gateway_id"
    lookup_field = "id"

    def get_queryset(self):
        return Gateway.objects.all()

    @extend_schema(request=GatewayUpdateStatusInputSLZ, tags=["OpenAPI.V1"])
    def put(self, request, *args, **kwargs):
        # FIXME: should check it has the right to update the gateway status
        instance = self.get_object()

        status_before = instance.status

        slz = self.get_serializer(instance, data=request.data)
        slz.is_valid(raise_exception=True)
        slz.save(updated_by=request.user.username)

        # record audit log
        # gateway = request.gateway
        username = request.user.username or settings.GATEWAY_DEFAULT_CREATOR
        Auditor.record_gateway_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=username,
            gateway_id=instance.id,
            instance_id=instance.id,
            instance_name=instance.name,
            data_before={"status": status_before},
            data_after={"status": slz.validated_data["status"]},
        )

        return V1OKJsonResponse()
