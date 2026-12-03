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

"""Type adapters for request context in Dashboard views.

With ty 1.0.0 and django-types, the type checker can see a DRF view's
`self.request` as Django's `HttpRequest`. The query-parameter helper types
DRF's `query_params` as `QueryDict`. The typing-only view base describes
the methods that concrete DRF views supply to their mixins.

Once a ty release supports django-stubs, replace django-types with
djangorestframework-stubs in the development dependencies. Verify that ty
infers the DRF request and its query parameters before restoring direct
`self.request.query_params` access and removing the helper. Recheck the
typing-only view base against the new stubs.

The gateway helper represents a Dashboard request contract. Permission classes
attach a Gateway to gateway-scoped requests. Views that need it more than once
can read it into a local variable and reuse that typed value.
"""

from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    from django.http import HttpRequest, QueryDict
    from rest_framework.generics import GenericAPIView as GenericAPIViewBaseForTyping
    from rest_framework.request import Request

    from apigateway.core.models import Gateway
else:
    # Concrete DRF views supply the methods used by the mixins at runtime.
    GenericAPIViewBaseForTyping = object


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
