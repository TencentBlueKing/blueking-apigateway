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

from apigateway.biz.skill.constants import SkillReferencePlaceholderEnum
from apigateway.biz.skill.package import (
    load_references,
    replace_title,
)


class TestReplaceTitle:
    @pytest.mark.parametrize(
        "body, expected",
        [
            ("# 旧名\n\n正文\n", "# 新名\n\n正文\n"),
            ("# 旧名", "# 新名\n"),
            ("## 输入\n", "## 输入\n"),
            ("正文\n", "正文\n"),
        ],
    )
    def test_replace_title(self, body, expected):
        assert replace_title(body, "新名") == expected


class TestLoadReferences:
    def test_placeholders_filled(self, settings):
        settings.BK_PAAS3_URL = "http://paas.example.com"

        references = dict(load_references("http://bkapi.example.com/api/{api_name}"))

        assert sorted(references) == ["references/how-to-call-apis.md", "references/permissions.md"]
        text = "".join(references.values())
        for name in SkillReferencePlaceholderEnum.get_values():
            assert f"{{{{ {name} }}}}" not in text
        assert "http://bkapi.example.com/api/{gateway_name}/<stage><path>" in text
        assert "http://bkapi.example.com/api/bk-sops/prod/get_task_list/2/?limit=5" in text
        assert "http://paas.example.com/developer-center" in text

    def test_settings_not_configured(self, settings):
        settings.BK_PAAS3_URL = ""

        text = "".join(content for _, content in load_references(""))

        assert "{{ gateway_url_template }}" not in text
        assert "网关访问地址" in text
        assert "蓝鲸开发者中心地址" in text
