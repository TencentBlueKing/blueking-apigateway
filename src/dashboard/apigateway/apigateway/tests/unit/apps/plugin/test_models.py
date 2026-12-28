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

from apigateway.apps.plugin.models import PluginBinding, PluginConfig


class TestPluginBinding:
    def test_missing_configuration_is_printable_but_cannot_be_published(self):
        binding = PluginBinding(pk=9, config=None, scope_type="stage", scope_id=3)

        assert str(binding) == "<PluginBinding 9/stage/3/None>"
        with pytest.raises(ValueError, match="Plugin binding 9 has no configuration"):
            binding.snapshot()

    def test_missing_type_is_printable_but_cannot_be_published(self):
        config = PluginConfig(pk=7, type=None)
        binding = PluginBinding(config=config, scope_type="stage", scope_id=3)

        assert str(config) == "<PluginConfig 7/None>"
        with pytest.raises(ValueError, match="Plugin configuration 7 has no type"):
            binding.snapshot()
