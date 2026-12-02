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

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    from django.http import HttpRequest, QueryDict
    from rest_framework.generics import GenericAPIView as GenericAPIViewMixinHost
    from rest_framework.request import Request

    from apigateway.core.models import Gateway
else:
    # The concrete DRF view supplies the host methods at runtime.
    GenericAPIViewMixinHost = object


class _GatewayRequest(Protocol):
    @property
    def gateway(self) -> Gateway: ...


class _QueryRequest(Protocol):
    @property
    def query_params(self) -> QueryDict: ...


def get_request_gateway(request: HttpRequest | Request) -> Gateway:
    """Read the gateway set by the view's permission class."""
    return cast("_GatewayRequest", request).gateway


def get_request_query_params(request: HttpRequest | Request) -> QueryDict:
    """Read DRF's query parameters through Django's view request type."""
    return cast("_QueryRequest", request).query_params
