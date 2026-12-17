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

from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status

from apigateway.apis.web.docs.gateway.mixins import GatewayDocsPermissionMixin
from apigateway.biz.released_resource import ReleasedResourceHandler
from apigateway.biz.sdk import GatewaySDKHandler
from apigateway.common.error_codes import error_codes
from apigateway.utils.responses import OKJsonResponse

from .serializers import SDKListInputSLZ, SDKUsageExampleInputSLZ, SDKUsageExampleOutputSLZ, StageSDKOutputSLZ


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关 SDK 列表",
        parameters=[SDKListInputSLZ],
        responses={status.HTTP_200_OK: StageSDKOutputSLZ(many=True)},
        tags=["WebAPI.Docs.Gateway.SDK"],
    ),
)
class SDKListApi(GatewayDocsPermissionMixin, generics.ListAPIView):
    def list(self, request, gateway_name: str, *args, **kwargs):
        """获取网关SDK列表"""
        slz = SDKListInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        sdks = GatewaySDKHandler.get_stage_sdks(
            gateway_id=request.gateway.id,
            language=slz.validated_data["language"],
        )
        output_slz = StageSDKOutputSLZ(sdks, many=True)
        return OKJsonResponse(data=output_slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关 SDK 调用示例",
        parameters=[SDKUsageExampleInputSLZ],
        responses={status.HTTP_200_OK: SDKUsageExampleOutputSLZ},
        tags=["WebAPI.Docs.Gateway.SDK"],
    ),
)
class SDKUsageExampleApi(GatewayDocsPermissionMixin, generics.RetrieveAPIView):
    def retrieve(self, request, gateway_name: str, *args, **kwargs):
        """获取网关SDK示例"""
        slz = SDKUsageExampleInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        stage_name = slz.validated_data["stage_name"]
        resource = ReleasedResourceHandler.get_released_resource(
            request.gateway.id, stage_name, slz.validated_data["resource_name"], public_only=True
        )
        if not resource:
            raise error_codes.NOT_FOUND

        resource_id = slz.validated_data.get("resource_id")
        if resource_id is not None and resource_id != resource.resource_id:
            raise error_codes.NOT_FOUND

        content = GatewaySDKHandler.render_usage_example(
            request.gateway, stage_name, resource, slz.validated_data["language"]
        )

        output_slz = SDKUsageExampleOutputSLZ({"content": content})
        return OKJsonResponse(data=output_slz.data)
