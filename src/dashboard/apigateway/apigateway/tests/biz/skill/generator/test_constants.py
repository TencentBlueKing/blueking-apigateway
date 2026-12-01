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
"""generator 里的常量、函数副本和网关代码里的原值一致"""

import pytest

from apigateway.apps.skill import constants as skill_constants
from apigateway.biz.openapi.constants import OpenAPIExtensionEnum
from apigateway.biz.resource import ResourceOpenAPISchemaHandler
from apigateway.biz.skill import constants as biz_constants
from apigateway.biz.skill.generator import constants as portable_constants
from apigateway.biz.skill.generator import local_check, sources
from apigateway.biz.skill.generator.resource import has_openapi_schema
from apigateway.common import constants as common_constants
from apigateway.core import constants as core_constants
from apigateway.core.constants import ResourceKindEnum
from apigateway.service.resource_version import has_openapi_schema as service_has_openapi_schema


@pytest.mark.parametrize(
    "copy, original",
    [
        (portable_constants.GATEWAY_NAME_PATTERN, common_constants.GATEWAY_NAME_PATTERN),
        (portable_constants.RESOURCE_NAME_PATTERN, core_constants.RESOURCE_NAME_PATTERN),
        (portable_constants.STAGE_NAME_PATTERN, core_constants.STAGE_NAME_PATTERN),
        (portable_constants.HTTP_METHOD_ANY, core_constants.HTTP_METHOD_ANY),
        (portable_constants.RESOURCE_KIND_STANDARD, ResourceKindEnum.STANDARD.value),
        (portable_constants.SKILL_NAME_MAX_LENGTH, skill_constants.SKILL_NAME_MAX_LENGTH),
        (portable_constants.SKILL_DISPLAY_NAME_MAX_LENGTH, skill_constants.SKILL_DISPLAY_NAME_MAX_LENGTH),
        (portable_constants.SKILL_DESCRIPTION_MAX_LENGTH, skill_constants.SKILL_DESCRIPTION_MAX_LENGTH),
        (portable_constants.SKILL_VERSION_MAX_LENGTH, skill_constants.SKILL_VERSION_MAX_LENGTH),
        (portable_constants.SKILL_VERSION_PATTERN, skill_constants.SKILL_VERSION_PATTERN),
        (portable_constants.SKILL_TAG_NAME_MAX_LENGTH, skill_constants.SKILL_TAG_NAME_MAX_LENGTH),
        (portable_constants.SKILL_TAGS_MAX_COUNT, skill_constants.SKILL_TAGS_MAX_COUNT),
        (sources.OPENAPI_METHOD_ANY_EXTENSION, OpenAPIExtensionEnum.METHOD_ANY.value),
        (sources.OPENAPI_RESOURCE_EXTENSION, OpenAPIExtensionEnum.RESOURCE.value),
        (local_check.SKILL_FILE_NAME, biz_constants.SKILL_FILE_NAME),
        (local_check.DECLARATION_FILE_NAME, biz_constants.SKILL_DECLARATION_FILE_NAME),
        (portable_constants.SKILL_TYPE_GATEWAY, skill_constants.SkillTypeEnum.GATEWAY.value),
        (portable_constants.SKILL_SOURCE, biz_constants.SKILL_SOURCE),
    ],
)
def test_same_as_original(copy, original):
    assert copy == original


@pytest.mark.parametrize(
    "schema, expected",
    [
        ({"none_schema": True}, True),
        ({"none_schema": False}, False),
        ({"none_schema": False, "parameters": [{"name": "id", "in": "query"}]}, True),
        ({"parameters": []}, True),
        ({"requestBody": {}}, True),
        ({"responses": {"200": {"description": "ok"}}}, False),
        ({}, False),
    ],
)
def test_has_openapi_schema_same_as_original(schema, expected):
    assert has_openapi_schema(schema) is expected
    assert service_has_openapi_schema(schema) is expected
    assert ResourceOpenAPISchemaHandler.has_openapi_schema(schema) is expected
