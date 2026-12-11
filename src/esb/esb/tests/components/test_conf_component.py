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

from common.errors import APIError, error_codes
from components.component import ConfComponent
from esb.component import CompRequest
from esb.utils.base import PathVars


@pytest.mark.parametrize("value", [".", "..", "a/b", "a?b", "a#b"])
@pytest.mark.parametrize("from_route", [False, True])
def test_conf_component_rejects_invalid_path_segment(value, from_route):
    if from_route:
        request = CompRequest(path_vars=PathVars({"item": value}))
    else:
        request = CompRequest(input={"item": value})
    component = ConfComponent(request=request)
    component.setup_conf({"dest_path": "/items/{item}/details/", "dest_http_method": "GET"})

    with pytest.raises(APIError) as exc:
        component.get_request_info()

    assert exc.value.code.code == error_codes.ARGUMENT_ERROR.code.code


@pytest.mark.parametrize("value", [23, "item.name", "item..name"])
def test_conf_component_preserves_valid_path_segment_and_query(value):
    request = CompRequest(input={"item": value, "filter": "a/b?c#d"})
    component = ConfComponent(request=request)
    component.setup_conf({"dest_path": "/items/{item}/details/", "dest_http_method": "GET"})

    request_info = component.get_request_info()

    assert request_info["path"] == "/items/{}/details/".format(value)
    assert request_info["params"] == {"filter": "a/b?c#d"}
