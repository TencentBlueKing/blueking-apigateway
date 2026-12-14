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

from typing import TYPE_CHECKING, cast

from django.http import Http404
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status

from apigateway.apis.open.permissions import (
    OpenAPIGatewayNamePermission,
)
from apigateway.apis.open.released import serializers
from apigateway.apis.request_context import get_request_gateway
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.core.models import Release, ReleasedResource
from apigateway.service.resource import get_resource_url_tmpl
from apigateway.service.resource_version import get_resource_schema
from apigateway.utils.paginator import LimitOffsetPaginator
from apigateway.utils.responses import V1OKJsonResponse

if TYPE_CHECKING:
    from rest_framework.serializers import ListSerializer


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: serializers.ReleasedResourceOutputSLZ()},
        tags=["OpenAPI.V1"],
    ),
)
class ReleasedResourceRetrieveApi(generics.RetrieveAPIView):
    permission_classes = [OpenAPIGatewayNamePermission]

    serializer_class = serializers.ReleasedResourceOutputSLZ
    lookup_field = "name"

    def get_queryset(self):
        return ReleasedResource.objects.filter(gateway=get_request_gateway(self.request))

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

        # 查询资源schema
        resource["schema"] = get_resource_schema(resource_version_id, resource["id"])

        return resource

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return V1OKJsonResponse("OK", data=serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: serializers.ReleasedResourceListV1InputSLZ(many=True)},
        tags=["OpenAPI.V1"],
    ),
)
class ReleasedResourceListByGatewayNameApi(generics.ListAPIView):
    permission_classes = [OpenAPIGatewayNamePermission]
    lookup_field = "id"

    def get_queryset(self):
        return ReleasedResource.objects.filter(gateway=get_request_gateway(self.request))

    def list(self, request, gateway_name, stage_name, *args, **kwargs):
        gateway = get_request_gateway(self.request)
        if not gateway.is_active_and_public:
            raise Http404

        resources = ResourceVersionHandler.get_released_public_resources(gateway.id, stage_name=stage_name)
        paginator = LimitOffsetPaginator(count=len(resources), offset=0, limit=len(resources))

        slz = serializers.ReleasedResourceListV1InputSLZ(
            resources,
            many=True,
            context={
                "resource_url_tmpl": get_resource_url_tmpl(),
                "api_name": gateway.name,
                "stage_name": stage_name,
            },
        )
        return V1OKJsonResponse("OK", data=paginator.get_paginated_data(cast("ListSerializer", slz).data))
