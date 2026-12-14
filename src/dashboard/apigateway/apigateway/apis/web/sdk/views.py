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
from typing import Any, Dict, cast

from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status

from apigateway.apis.request_context import get_request_gateway, get_request_username
from apigateway.apis.web.sdk import serializers
from apigateway.apps.support.models import GatewaySDK
from apigateway.biz.sdk import SDKFactory, SDKHelper, exceptions
from apigateway.common.error_codes import error_codes
from apigateway.core.models import ResourceVersion
from apigateway.utils.responses import OKJsonResponse


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[serializers.GatewaySDKQueryInputSLZ()],
        responses={status.HTTP_200_OK: serializers.GatewaySDKListOutputSLZ(many=True)},
        tags=["WebAPI.SDK"],
        description="sdk列表查询接口",
    ),
)
@method_decorator(
    name="post",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: {"type": "object", "additionalProperties": True}},
        request=serializers.GatewaySDKGenerateInputSLZ,
        tags=["WebAPI.SDK"],
        description="sdk创建接口",
    ),
)
class GatewaySDKListCreateApi(generics.ListCreateAPIView):
    serializer_class = serializers.GatewaySDKListOutputSLZ
    lookup_field = "id"

    def list(self, request, *args, **kwargs):
        slz = serializers.GatewaySDKQueryInputSLZ(data=request.query_params, context={"request": request})
        slz.is_valid(raise_exception=True)

        queryset = self._filter_sdk(
            gateway=get_request_gateway(self.request),
            language=slz.validated_data.get("language"),
            version_number=slz.validated_data.get("version_number"),
            resource_version_id=slz.validated_data.get("resource_version_id"),
            order_by="-id",
            fuzzy=True,
            keyword=slz.validated_data.get("keyword"),
        )

        page = self.paginate_queryset(queryset)
        if page is None:
            raise ImproperlyConfigured("This view requires pagination.")

        sdks = [SDKFactory.create(model=i) for i in page]
        slz = self.get_serializer(sdks, many=True)
        return self.get_paginated_response(slz.data)

    def _filter_sdk(
        self,
        gateway,
        language=None,
        order_by=None,
        version_number="",
        resource_version_id=None,
        fuzzy=False,
        keyword=None,
    ) -> QuerySet[GatewaySDK]:
        queryset = GatewaySDK.objects.filter(gateway=gateway)

        if keyword:
            queryset = queryset.filter(
                Q(language__icontains=keyword)
                | Q(version_number__contains=keyword)
                | Q(resource_version__version__contains=keyword)
            )

        if language:
            queryset = queryset.filter(language=language)

        if version_number:
            if fuzzy:
                queryset = queryset.filter(version_number__contains=version_number)
            else:
                queryset = queryset.filter(version_number=version_number)

        if resource_version_id is not None:
            queryset = queryset.filter(resource_version_id=resource_version_id)

        if order_by:
            queryset = queryset.order_by(order_by)

        return queryset

    @transaction.atomic
    def create(self, request, gateway_id):
        """
        生成 SDK
        """
        slz = serializers.GatewaySDKGenerateInputSLZ(
            data=request.data,
            context={
                "request": request,
            },
        )
        slz.is_valid(raise_exception=True)

        data = cast("Dict[str, Any]", slz.validated_data)
        resource_version = get_object_or_404(ResourceVersion, gateway=request.gateway, id=data["resource_version_id"])

        with SDKHelper(resource_version=resource_version) as helper:
            try:
                info = helper.create(
                    data["language"],
                    version=data["version"],
                    operator=get_request_username(self.request),
                )
            except exceptions.ResourcesIsEmpty:
                raise error_codes.INTERNAL.format(
                    _("网关下无符合条件(请求方法为非ANY)的资源，无法生成 SDK。"), replace=True
                )
            except exceptions.SDKRepoConfigError:
                raise error_codes.INTERNAL.format(_("网关 SDK 仓库配置异常。"), replace=True)
            except exceptions.GenerateError:
                raise error_codes.INTERNAL.format(_("网关 SDK 生成失败。"), replace=True)
            except exceptions.PackError:
                raise error_codes.INTERNAL.format(_("网关 SDK 打包失败。"), replace=True)
            except exceptions.DistributeError:
                raise error_codes.INTERNAL.format(_("网关 SDK 发布失败。"), replace=True)
            except exceptions.TooManySDKVersion as err:
                raise error_codes.INTERNAL.format(
                    _("同一资源版本，最多只能生成 {count} 个 SDK。").format(count=err.max_count),
                    replace=True,
                )

        slz = self.get_serializer(SDKFactory.create(info.sdk))
        return OKJsonResponse(data=slz.data)
