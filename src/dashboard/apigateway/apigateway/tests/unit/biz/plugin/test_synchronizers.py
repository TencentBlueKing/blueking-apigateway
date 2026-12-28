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
import json

import pytest

from apigateway.biz.plugin import PluginConfigData
from apigateway.utils.yaml import yaml_loads


@pytest.mark.parametrize("prefix", ["", "response_status: 200\n"])
def test_mock_response_example_is_not_unescaped(prefix):
    raw = prefix + r"""response_example: '{\"hello\": \"world\"}'"""
    assert PluginConfigData(type="bk-mock", yaml=raw).yaml == raw


def test_mock_preserves_json_escapes():
    body = {"msg": '中文 "quote"', "text": "don't", "path": r"foo\bar"}
    example = json.dumps(body, ensure_ascii=False).replace("'", "''")
    config = PluginConfigData(type="bk-mock", yaml=f"response_example: '{example}'")
    assert json.loads(yaml_loads(config.yaml)["response_example"]) == body
