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
"""文案翻译：在网关进程里用 Django 的翻译，在 Skill Creator 脚本里原样返回中文。

generator 里只有这个模块可以导入 Django，导入失败（脚本环境没装 Django）时退回原文。
"""

try:
    from django.conf import settings as _settings
    from django.utils.translation import gettext as _django_gettext
except ImportError:
    _settings = None  # type: ignore[assignment]
    _django_gettext = None  # type: ignore[assignment]


def gettext(message: str) -> str:
    """翻译文案；没有 Django 或 Django 的 settings 未配置时原样返回

    例如：网关进程、界面语言为英文时 "未知字段" -> "unknown field"；Skill Creator 脚本里 "未知字段" -> "未知字段"
    """
    if _django_gettext is not None and _settings is not None and _settings.configured:
        return _django_gettext(message)
    return message


def gettext_noop(message: str) -> str:
    """只标记要翻译的文案、原样返回，用于模块级常量；使用时再交给 gettext

    例如："未知字段" -> "未知字段"，makemessages 仍会提取它
    """
    return message
