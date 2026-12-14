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

from django.core.exceptions import ImproperlyConfigured
from django.db.models import Q
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status

from apigateway.apis.web.docs.gateway.mixins import GatewayDocsPermissionMixin
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.gateway import GatewayHandler
from apigateway.biz.sdk import GatewaySDKHandler
from apigateway.common.tenant.query import gateway_filter_by_app_tenant_id
from apigateway.common.tenant.request import get_user_tenant_id
from apigateway.core.constants import PLUGIN_GATEWAY_PREFIX
from apigateway.utils.responses import OKJsonResponse

from .serializers import GatewayOutputSLZ, GatewayQueryInputSLZ


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关列表，仅显示公开的、已发布的网关",
        parameters=[GatewayQueryInputSLZ],
        responses={status.HTTP_200_OK: GatewayOutputSLZ(many=True)},
        tags=["WebAPI.Docs.Gateway"],
    ),
)
class GatewayListApi(generics.ListAPIView):
    serializer_class = GatewayQueryInputSLZ

    def list(self, request, *args, **kwargs):
        """获取网关列表"""
        slz = self.get_serializer(data=request.query_params)
        slz.is_valid(raise_exception=True)

        user_tenant_id = get_user_tenant_id(request)

        queryset = GatewayHandler.list_public_released_gateways()

        # 根据租户过滤 => app 开发者 可以看到本租户 + 全租户的网关列表及文档 => 所以这里以 user_tenant_id 当成 app_tenant_id 过滤
        queryset = gateway_filter_by_app_tenant_id(queryset, user_tenant_id)

        # 根据网关名称、描述过滤
        keyword = slz.validated_data.get("keyword")
        if keyword:
            queryset = queryset.filter(
                Q(name__icontains=keyword) | Q(description__icontains=keyword) | Q(display_name__icontains=keyword)
            )

        show_plugin_gateway = slz.validated_data["show_plugin_gateway"]
        if not show_plugin_gateway:
            queryset = queryset.exclude(name__startswith=PLUGIN_GATEWAY_PREFIX)

        gateway_candidates = list(queryset.values("id", "name", "is_official"))

        sorted_candidates = sorted(
            gateway_candidates,
            key=lambda gateway: (
                -gateway["is_official"],
                gateway["name"],
            ),
        )

        # id__in 查询不能保证按 id 顺序返回结果，因此要做一层转换
        page = self.paginate_queryset(sorted_candidates)
        if page is None:
            raise ImproperlyConfigured("This view requires pagination.")
        page_gateway_ids = [gateway["id"] for gateway in page]
        gateway_map = {gateway.id: gateway for gateway in queryset.filter(id__in=page_gateway_ids)}
        gateways = [gateway_map[gateway_id] for gateway_id in page_gateway_ids]

        # FIXME: gateway maintainers to display_name, only ee edition
        output_slz = GatewayOutputSLZ(
            gateways,
            many=True,
            context={
                "gateway_administrators": GatewayMember.objects.build_gateway_administrators_map(page_gateway_ids),
                "gateway_id_to_bk_api_url_tmpl": GatewayHandler.get_gateway_id_to_bk_api_url_tmpl(page_gateway_ids),
                "gateway_sdks": GatewaySDKHandler.get_sdks(page_gateway_ids),
            },
        )

        return self.get_paginated_response(output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关详情，仅显示公开的、已发布的网关",
        responses={status.HTTP_200_OK: GatewayOutputSLZ},
        tags=["WebAPI.Docs.Gateway"],
    ),
)
class GatewayRetrieveApi(GatewayDocsPermissionMixin, generics.RetrieveAPIView):
    def retrieve(self, request, gateway_name: str, *args, **kwargs):
        """根据网关名称，获取网关详情"""
        gateway_administrators = GatewayMember.objects.list_gateway_administrators(request.gateway.id)
        slz = GatewayOutputSLZ(
            request.gateway,
            context={
                "gateway_administrators": {request.gateway.id: gateway_administrators},
                "gateway_id_to_bk_api_url_tmpl": GatewayHandler.get_gateway_id_to_bk_api_url_tmpl(
                    [request.gateway.id]
                ),
                "gateway_sdks": GatewaySDKHandler.get_sdks([request.gateway.id]),
            },
        )
        return OKJsonResponse(data=slz.data)
