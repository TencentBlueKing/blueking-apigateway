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

import pytest
from django.test import RequestFactory

from apigateway.common.middlewares.request_id import RequestIDMiddleware
from apigateway.utils.local import local


@pytest.mark.no_meta_schema
def test_middleware_releases_request_context_if_handler_raises():
    request = RequestFactory().get("/")

    def handle(incoming_request):
        assert incoming_request is request
        assert local.request is request
        raise RuntimeError("handler failed")

    try:
        with pytest.raises(RuntimeError, match="handler failed"):
            RequestIDMiddleware(handle)(request)
        assert local.request is None
    finally:
        local.release()
