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
from ddf import G

from apigateway.apps.plugin.constants import PluginBindingScopeEnum
from apigateway.apps.plugin.models import PluginBinding, PluginConfig, PluginType
from apigateway.biz.plugin import PluginConfigData, PluginSynchronizer
from apigateway.utils.yaml import yaml_loads


class TestPluginSynchronizer:
    def test_sync(self, fake_gateway):
        type_1 = G(PluginType, schema=None)
        type_2 = G(PluginType, schema=None)

        scope_id_to_plugin_configs = {
            1: [PluginConfigData(type=type_1.code, yaml="foo"), PluginConfigData(type=type_2.code, yaml="bar")],
            2: [PluginConfigData(type=type_1.code, yaml="baz")],
        }

        synchronizer = PluginSynchronizer()

        # add
        synchronizer.sync(
            gateway_id=fake_gateway.id,
            scope_type=PluginBindingScopeEnum.RESOURCE,
            scope_id_to_plugin_configs=scope_id_to_plugin_configs,
        )

        assert PluginConfig.objects.filter(gateway=fake_gateway).count() == 3
        assert PluginBinding.objects.filter(gateway=fake_gateway).count() == 3

        # update
        synchronizer.sync(
            gateway_id=fake_gateway.id,
            scope_type=PluginBindingScopeEnum.RESOURCE,
            scope_id_to_plugin_configs=scope_id_to_plugin_configs,
        )

        assert PluginConfig.objects.filter(gateway=fake_gateway).count() == 3
        assert PluginBinding.objects.filter(gateway=fake_gateway).count() == 3

        # delete
        scope_id_to_plugin_configs = {
            1: [PluginConfigData(type=type_1.code, yaml="another")],
            2: [],
        }
        synchronizer.sync(
            gateway_id=fake_gateway.id,
            scope_type=PluginBindingScopeEnum.RESOURCE,
            scope_id_to_plugin_configs=scope_id_to_plugin_configs,
        )

        assert PluginConfig.objects.filter(gateway=fake_gateway).count() == 1
        assert PluginBinding.objects.filter(gateway=fake_gateway).count() == 1
        assert PluginConfig.objects.get(gateway=fake_gateway).yaml == "another"

        # do nothing
        scope_id_to_plugin_configs = {}
        synchronizer.sync(
            gateway_id=fake_gateway.id,
            scope_type=PluginBindingScopeEnum.RESOURCE,
            scope_id_to_plugin_configs=scope_id_to_plugin_configs,
        )

        assert PluginConfig.objects.filter(gateway=fake_gateway).count() == 1
        assert PluginBinding.objects.filter(gateway=fake_gateway).count() == 1


def test_invalid_batch_preserves_existing_bindings(fake_gateway):
    valid = G(PluginType, schema=None, scope="stage", is_public=False)
    invalid = G(PluginType, schema=None, scope="resource")
    sync = PluginSynchronizer()
    sync.sync(fake_gateway.id, PluginBindingScopeEnum.STAGE, {1: [PluginConfigData(type=valid.code, yaml="{}")]})
    with pytest.raises(ValueError, match=invalid.code):
        sync.sync(
            fake_gateway.id,
            PluginBindingScopeEnum.STAGE,
            {1: [], 2: [PluginConfigData(type=invalid.code, yaml="{}")]},
        )
    assert PluginBinding.objects.get(gateway=fake_gateway).scope_id == 1


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (r"uri: /echo\n", "uri: /echo\n"),
        (r"uri: /echo\r\n", "uri: /echo\n"),
        (r"label: 中文\n", "label: 中文\n"),
        (r"label: first\ncount: 2\n", "label: first\ncount: 2\n"),
        (r"pattern: foo\\n", r"pattern: foo\\n"),
        (r"pattern: foo\\r\n", r"pattern: foo\\r\n"),
        (r"label: 'first\n'\n", "label: 'first\\n'\n"),
        (r"label: 'first\n'\ncount: 2\n", "label: 'first\\n'\ncount: 2\n"),
        (r'pattern: "foo\n"\r\ncount: 2\r\n', 'pattern: "foo\\n"\ncount: 2\n'),
        (r"pattern: foo\\n\ncount: 2\n", "pattern: foo\\\\n\ncount: 2\n"),
        (r"label: don't\ncount: 'two'\n", "label: don't\ncount: 'two'\n"),
        (r"label: first\ncount: 2", "label: first\ncount: 2"),
        (r"flags:\n  enabled: true\n", "flags:\n  enabled: true\n"),
        (r"label: '中文\n'", r"label: '中文\n'"),
        (r"pattern: '^\d+\\test$'", r"pattern: '^\d+\\test$'"),
    ],
)
def test_imported_plugin_yaml(fake_gateway, raw, expected):
    plugin = G(PluginType, schema=None, scope="resource")
    config = PluginConfigData(type=plugin.code, yaml=raw)
    PluginSynchronizer().sync(fake_gateway.id, PluginBindingScopeEnum.RESOURCE, {1: [config]})
    assert PluginConfig.objects.get(gateway=fake_gateway).yaml == expected


def test_legacy_mock_response_example():
    config = PluginConfigData(type="bk-mock", yaml=r"""response_example: '{\"hello\": \"world\"}'""")
    assert config.yaml == """response_example: '{"hello": "world"}'"""


def test_legacy_mock_preserves_json_escapes():
    body = {"msg": '中文 "quote"', "text": "don't", "path": r"foo\bar"}
    example = json.dumps(body, ensure_ascii=False)
    escaped = json.dumps(example, ensure_ascii=False)[1:-1].replace("'", "''")
    config = PluginConfigData(type="bk-mock", yaml=f"response_example: '{escaped}'")
    assert json.loads(yaml_loads(config.yaml)["response_example"]) == body
