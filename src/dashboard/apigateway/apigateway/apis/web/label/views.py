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

from apigateway.apis.request_context import get_request_gateway
from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.label.models import APILabel
from apigateway.biz.audit import Auditor
from apigateway.utils.django import get_model_dict
from apigateway.utils.responses import OKJsonResponse

from .serializers import GatewayLabelInputSLZ, GatewayLabelOutputSLZ


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取网关标签列表",
        responses={status.HTTP_200_OK: GatewayLabelOutputSLZ(many=True)},
        tags=["WebAPI.GatewayLabel"],
    ),
)
@method_decorator(
    name="post",
    decorator=extend_schema(
        description="新建网关标签",
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=GatewayLabelInputSLZ,
        tags=["WebAPI.GatewayLabel"],
    ),
)
class GatewayLabelListCreateApi(generics.ListCreateAPIView):
    serializer_class = GatewayLabelInputSLZ

    def get_queryset(self):
        return APILabel.objects.filter(gateway=get_request_gateway(self.request))

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        slz = GatewayLabelOutputSLZ(queryset, many=True)
        return OKJsonResponse(data=slz.data)

    def create(self, request, gateway_id):
        slz = self.get_serializer(data=request.data)
        slz.is_valid(raise_exception=True)

        instance: APILabel = slz.save(
            created_by=request.user.username,
            updated_by=request.user.username,
        )

        Auditor.record_gateway_label_op_success(
            op_type=OpTypeEnum.CREATE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=instance.id,
            instance_name=instance.name,
            data_before={},
            data_after=get_model_dict(instance),
        )

        return OKJsonResponse(data=GatewayLabelOutputSLZ(instance).data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取指定的网关标签",
        responses={status.HTTP_200_OK: GatewayLabelOutputSLZ()},
        tags=["WebAPI.GatewayLabel"],
    ),
)
@method_decorator(
    name="put",
    decorator=extend_schema(
        description="更新网关标签",
        responses={status.HTTP_204_NO_CONTENT: None},
        request=GatewayLabelInputSLZ,
        tags=["WebAPI.GatewayLabel"],
    ),
)
@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="删除网关标签", responses={status.HTTP_204_NO_CONTENT: None}, tags=["WebAPI.GatewayLabel"]
    ),
)
@extend_schema(tags=["WebAPI.GatewayLabel"])
class GatewayLabelRetrieveUpdateDestroyApi(generics.RetrieveUpdateDestroyAPIView):
    schema_request_partial = False
    serializer_class = GatewayLabelInputSLZ
    lookup_field = "id"

    def get_queryset(self):
        return APILabel.objects.filter(gateway=get_request_gateway(self.request))

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        slz = GatewayLabelOutputSLZ(instance)
        return OKJsonResponse(data=slz.data)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        data_before = get_model_dict(instance)

        slz = self.get_serializer(instance, data=request.data)
        slz.is_valid(raise_exception=True)

        saved_instance: APILabel = slz.save(
            updated_by=request.user.username,
        )

        Auditor.record_gateway_label_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=saved_instance.id,
            instance_name=saved_instance.name,
            data_before=data_before,
            data_after=get_model_dict(saved_instance),
        )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        data_before = get_model_dict(instance)

        instance_id = instance.id

        instance.delete()

        Auditor.record_gateway_label_op_success(
            op_type=OpTypeEnum.DELETE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=instance_id,
            instance_name=instance.name,
            data_before=data_before,
            data_after={},
        )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)
