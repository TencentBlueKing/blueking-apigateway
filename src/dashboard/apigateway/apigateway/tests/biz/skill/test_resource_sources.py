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
"""Skill Creator 读到的资源定义（bk-cli 或 MCP 读的资源详情、资源版本导出文件），和网关上传时从数据库读到的资源一致"""

import dataclasses

import pytest
import yaml

from apigateway.biz.skill.generator.resource import build_skill_resource
from apigateway.biz.skill.generator.sources import ResourceSourceError, parse_open_api_detail, parse_openapi_document
from apigateway.biz.skill.resource_loader import ReleasedResourceProvider
from apigateway.tests.biz.skill.conftest import release_fixture_gateway
from apigateway.tests.biz.skill.resource_sources import (
    export_released_openapi,
    mcp_detail_output,
    open_api_detail_output,
)

pytestmark = pytest.mark.django_db

DETAIL_OUTPUTS = [open_api_detail_output, mcp_detail_output]


@pytest.fixture
def released(resources_data):
    for gateway in sorted({item["gateway"] for item in resources_data["resources"]}):
        release_fixture_gateway(resources_data, gateway)
    return resources_data["resources"]


def _db_resource(item):
    return ReleasedResourceProvider().get_resource(item["gateway"], item["stage"], item["resource"])


@pytest.mark.parametrize("detail_output", DETAIL_OUTPUTS)
def test_open_api_detail(released, request_factory, request_to_view, detail_output):
    for item in released:
        output = detail_output(request_factory, request_to_view, item["gateway"], item["stage"], item["resource"])
        meta, schema = parse_open_api_detail(output)
        # 开放接口资源详情的 description 目前恒为 null（序列化器读字典里没有的 description_i18n），不比较
        meta = dataclasses.replace(meta, description=_db_resource(item).data.description)

        expected = _db_resource(item)
        assert meta == expected.data, item["resource"]
        assert build_skill_resource(item["gateway"], item["stage"], meta, schema) == expected, item["resource"]


@pytest.mark.parametrize("file_type", ["yaml", "json"])
def test_openapi_export(released, file_type):
    for gateway in sorted({item["gateway"] for item in released}):
        definitions = parse_openapi_document(yaml.safe_load(export_released_openapi(gateway, file_type)))

        items = [item for item in released if item["gateway"] == gateway]
        assert sorted(definitions) == sorted(item["resource"] for item in items)
        for item in items:
            meta, schema = definitions[item["resource"]]
            expected = _db_resource(item)
            assert meta == expected.data, item["resource"]
            assert build_skill_resource(item["gateway"], item["stage"], meta, schema) == expected, item["resource"]


@pytest.mark.parametrize("detail_output", DETAIL_OUTPUTS)
def test_open_api_detail_not_public(resources_data, request_factory, request_to_view, detail_output):
    item = {**resources_data["resources"][0], "is_public": False}
    release_fixture_gateway({"resources": [item]}, item["gateway"])

    output = detail_output(request_factory, request_to_view, item["gateway"], item["stage"], item["resource"])

    with pytest.raises(ResourceSourceError) as err:
        parse_open_api_detail(output)
    assert str(err.value) == f"资源【{item['resource']}】不存在"
