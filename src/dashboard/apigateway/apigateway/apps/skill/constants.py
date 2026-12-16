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
import re

from blue_krill.data_types.enum import StructuredEnum
from django.utils.translation import gettext_lazy as _

from apigateway.utils.enum import enum_field


class SkillTypeEnum(StructuredEnum):
    """Skill 来源类型"""

    PLATFORM = enum_field("platform", label=_("平台内置"))
    GATEWAY = enum_field("gateway", label=_("网关"))


class SkillStatusEnum(StructuredEnum):
    """Skill 状态；unpublished 只作模型默认值，写库流程在同一事务里改为 published"""

    UNPUBLISHED = enum_field("unpublished", label=_("未发布"))
    PUBLISHED = enum_field("published", label=_("使用中"))
    ARCHIVED = enum_field("archived", label=_("已归档"))


SKILL_CODE_PREFIXES = {
    SkillTypeEnum.PLATFORM.value: "p_",
    SkillTypeEnum.GATEWAY.value: "g_",
}

SKILL_NAME_MAX_LENGTH = 64
SKILL_DISPLAY_NAME_MAX_LENGTH = 64
SKILL_DESCRIPTION_MAX_LENGTH = 1024
SKILL_VERSION_MAX_LENGTH = 64
SKILL_VERSION_PATTERN = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
SKILL_TAG_NAME_MAX_LENGTH = 64
SKILL_TAGS_MAX_COUNT = 10
