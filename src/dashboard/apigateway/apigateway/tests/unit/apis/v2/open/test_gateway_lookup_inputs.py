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

from apigateway.apis.v2.open.serializers import GatewayLookupInputSLZ


@pytest.mark.parametrize("field", ["ids", "names"])
def test_gateway_lookup_accepts_50_entries(field):
    entries = list(range(1, 51)) if field == "ids" else [f"gateway-{i}" for i in range(1, 51)]
    serializer = GatewayLookupInputSLZ(data={field: ",".join(map(str, entries))})

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data[field] == entries


@pytest.mark.parametrize("field", ["ids", "names"])
def test_gateway_lookup_rejects_51_entries_even_with_other_lookup_key(field):
    data = {"ids": "1", "names": "gateway-1"}
    prefix = "gateway-" if field == "names" else ""
    data[field] = ",".join(f"{prefix}{index}" for index in range(1, 52))
    serializer = GatewayLookupInputSLZ(data=data)

    assert not serializer.is_valid()
    assert set(serializer.errors) == {field}


def test_gateway_lookup_rejects_noninteger_id_even_with_names():
    serializer = GatewayLookupInputSLZ(data={"ids": "1,not-an-id", "names": "gateway-1"})

    assert not serializer.is_valid()
    assert set(serializer.errors) == {"ids"}


@pytest.mark.parametrize("data", [{}, {"ids": "", "names": ""}])
def test_gateway_lookup_requires_at_least_one_key(data):
    serializer = GatewayLookupInputSLZ(data=data)
    assert not serializer.is_valid()
    assert set(serializer.errors) == {"non_field_errors"}
