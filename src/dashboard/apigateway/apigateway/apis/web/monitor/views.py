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
from apigateway.apps.monitor.models import AlarmRecord, AlarmStrategy
from apigateway.apps.rbac.constants import GatewayActionEnum
from apigateway.common.factories import SchemaFactory
from apigateway.utils.responses import OKJsonResponse
from apigateway.utils.time import now_datetime

from . import filters
from .serializers import (
    AlarmRecordQueryInputSLZ,
    AlarmRecordQueryOutputSLZ,
    AlarmStrategyInputSLZ,
    AlarmStrategyListOutputSLZ,
    AlarmStrategyQueryInputSLZ,
    AlarmStrategyUpdateStatusInputSLZ,
)


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[AlarmStrategyQueryInputSLZ],
        responses={status.HTTP_200_OK: AlarmStrategyListOutputSLZ(many=True)},
        description="获取告警策略列表",
        tags=["WebAPI.Monitor"],
    ),
)
@method_decorator(
    name="post",
    decorator=extend_schema(
        request=AlarmStrategyInputSLZ,
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        description="创建告警策略",
        tags=["WebAPI.Monitor"],
    ),
)
class AlarmStrategyListCreateApi(generics.ListCreateAPIView):
    gateway_action_map = {"GET": GatewayActionEnum.OPERATE_GATEWAY.value}

    serializer_class = AlarmStrategyInputSLZ

    def get_queryset(self):
        return AlarmStrategy.objects.filter(gateway=get_request_gateway(self.request))

    def create(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.data)
        slz.is_valid(raise_exception=True)

        gateway_label_ids = slz.validated_data.pop("gateway_label_ids", [])

        instance: AlarmStrategy = slz.save(
            created_by=request.user.username,
            schema=SchemaFactory().get_monitor_alarm_strategy_schema(),
        )

        # 存储关联的标签
        instance.api_labels.set(gateway_label_ids)

        return OKJsonResponse(status=status.HTTP_201_CREATED)

    def list(self, request, *args, **kwargs):
        slz = AlarmStrategyQueryInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = AlarmStrategy.objects.filter_alarm_strategy(
            gateway=request.gateway,
            gateway_label_id=data.get("gateway_label_id"),
            keyword=data.get("keyword"),
            order_by=data.get("order_by") or "-id",
        )

        page = self.paginate_queryset(queryset)
        serializer = AlarmStrategyListOutputSLZ(page, many=True)
        return self.get_paginated_response(serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取告警策略",
        tags=["WebAPI.Monitor"],
    ),
)
@method_decorator(
    name="put",
    decorator=extend_schema(
        responses={status.HTTP_204_NO_CONTENT: None},
        description="更新告警策略",
        tags=["WebAPI.Monitor"],
    ),
)
@method_decorator(
    name="delete",
    decorator=extend_schema(
        responses={status.HTTP_204_NO_CONTENT: None},
        description="删除告警策略",
        tags=["WebAPI.Monitor"],
    ),
)
@extend_schema(tags=["WebAPI.Monitor"])
class AlarmStrategyRetrieveUpdateDestroyApi(generics.RetrieveUpdateDestroyAPIView):
    schema_request_partial = False
    serializer_class = AlarmStrategyInputSLZ
    lookup_field = "id"

    def get_queryset(self):
        return AlarmStrategy.objects.filter(gateway=get_request_gateway(self.request))

    def update(self, request, *args, **kwargs):
        instance = self.get_object()

        slz = self.get_serializer(instance, data=request.data)
        slz.is_valid(raise_exception=True)

        gateway_label_ids = slz.validated_data.pop("gateway_label_ids", [])

        saved_instance: AlarmStrategy = slz.save(
            updated_by=request.user.username,
        )

        saved_instance.api_labels.set(gateway_label_ids)

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        slz = self.get_serializer(instance)
        return OKJsonResponse(data=slz.data)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.delete()
        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="put",
    decorator=extend_schema(
        responses={status.HTTP_204_NO_CONTENT: None},
        request=AlarmStrategyUpdateStatusInputSLZ,
        description="更新告警策略状态",
        tags=["WebAPI.Monitor"],
    ),
)
@method_decorator(
    name="patch",
    decorator=extend_schema(
        responses={status.HTTP_204_NO_CONTENT: None},
        request=AlarmStrategyUpdateStatusInputSLZ,
        description="更新告警策略状态",
        tags=["WebAPI.Monitor"],
    ),
)
class AlarmStrategyUpdateStatusApi(generics.UpdateAPIView):
    lookup_field = "id"

    serializer_class = AlarmStrategyUpdateStatusInputSLZ

    def get_queryset(self):
        return AlarmStrategy.objects.filter(gateway=get_request_gateway(self.request))

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        slz = self.get_serializer(instance, data=request.data)
        slz.is_valid(raise_exception=True)

        slz.save(
            updated_by=request.user.username,
            updated_time=now_datetime(),
        )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[AlarmRecordQueryInputSLZ],
        responses={status.HTTP_200_OK: AlarmRecordQueryOutputSLZ(many=True)},
        description="获取告警记录列表",
        tags=["WebAPI.Monitor"],
    ),
)
class AlarmRecordListApi(generics.ListAPIView):
    gateway_action = GatewayActionEnum.OPERATE_GATEWAY.value
    serializer_class = AlarmRecordQueryOutputSLZ
    filter_backends = [filters.AlarmRecordFilterBackend]

    def get_queryset(self):
        return AlarmRecord.objects.all()

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset()).prefetch_related("alarm_strategies")
        queryset = queryset.order_by("-id")

        page = self.paginate_queryset(queryset)

        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: AlarmRecordQueryOutputSLZ()},
        description="获取某条告警记录详情",
        tags=["WebAPI.Monitor"],
    ),
)
class AlarmRecordRetrieveApi(generics.RetrieveAPIView):
    gateway_action = GatewayActionEnum.OPERATE_GATEWAY.value
    serializer_class = AlarmRecordQueryOutputSLZ
    filter_backends = [filters.AlarmRecordFilterBackend]

    lookup_field = "id"

    def get_queryset(self):
        return AlarmRecord.objects.all()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        slz = self.get_serializer(instance)
        return OKJsonResponse(data=slz.data)
