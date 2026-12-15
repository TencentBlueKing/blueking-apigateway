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
from typing import Dict, Optional

from django.utils.translation import gettext as _
from jsonschema import ValidationError as JsonSchemaValidationError
from jsonschema import validate
from ruamel.yaml.error import YAMLError

from apigateway.utils.yaml import yaml_loads

from .checker import PluginConfigYamlChecker
from .convertor import PluginConvertorFactory


def _load_plugin_config(payload: str) -> Dict:
    try:
        config = yaml_loads(payload)
    except YAMLError as err:
        raise ValueError(_("插件配置不是有效的 YAML。")) from err

    if isinstance(config, dict):
        return config
    raise ValueError(_("插件配置必须是 YAML 对象。"))


class PluginConfigYamlValidator:
    """
    插件配置校验
    先检查 YAML 对象，再校验插件语义和转换后的 schema。
    """

    def validate(self, plugin_type_code: str, payload: str, schema: Optional[Dict] = None):
        """
        :param plugin_type_code: 插件类型
        :param payload: 插件 yaml 格式配置字符串
        :param schema: 插件 schema 规则
        """
        config = _load_plugin_config(payload)

        # 校验 apisix 额外规则，这个报错的可读性更好，有一些 json schema 中的报错信息不够直观可以重复在这里处理
        checker = PluginConfigYamlChecker(plugin_type_code)
        checker.check(payload)

        # 校验 schema 规则
        if schema:
            convertor = PluginConvertorFactory.get_convertor(plugin_type_code)
            try:
                validate(convertor.convert(config), schema=schema)
            except JsonSchemaValidationError as err:
                raise ValueError(f"{err.message}, path {list(err.absolute_path)}")
