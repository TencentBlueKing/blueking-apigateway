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
"""校验和渲染用到的常量。

网关名、资源名、环境名的规则，HTTP_METHOD_ANY、RESOURCE_KIND_STANDARD，以及名称、描述、标签、版本号的规则
是 apigateway.common、apigateway.core、apigateway.apps.skill 里同名常量的副本：generator 不能导入它们，
两边是否一致由 tests/biz/skill/generator/test_constants.py 检查。
"""

import re

# Agent Skills 规范名：小写字母、数字、单个连字符，1–64，不以连字符开头或结尾；步骤 id 同规则
SKILL_NAME_PATTERN = re.compile(r"^(?!.*--)[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

SKILL_BODY_MAX_LINES = 500

SKILL_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

SKILL_BODY_TEMPLATE_NAME = "SKILL.md.j2"

HTTP_METHOD_ANY = "ANY"
RESOURCE_KIND_STANDARD = "standard"

GATEWAY_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9-]{2,29}$")
RESOURCE_NAME_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{0,255}$")
STAGE_NAME_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,19}$")

SKILL_NAME_MAX_LENGTH = 64
SKILL_DISPLAY_NAME_MAX_LENGTH = 64
SKILL_DESCRIPTION_MAX_LENGTH = 1024
SKILL_VERSION_MAX_LENGTH = 64
SKILL_VERSION_PATTERN = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
SKILL_TAG_NAME_MAX_LENGTH = 64
SKILL_TAGS_MAX_COUNT = 10

# frontmatter 的 metadata.type、metadata.source；是 SkillTypeEnum.GATEWAY、biz.skill.constants.SKILL_SOURCE 的副本
SKILL_TYPE_GATEWAY = "gateway"
SKILL_SOURCE = "apigateway"
