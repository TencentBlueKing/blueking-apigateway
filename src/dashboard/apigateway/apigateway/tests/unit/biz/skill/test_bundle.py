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

from apigateway.biz.skill import (
    SKILL_BUNDLES_DIR,
)
from apigateway.biz.skill.bundle import SkillBundleError, load_skill_bundle

CREATOR_NAME = "bk-apigateway-skill-creator"


class TestLoadSkillBundle:
    def test_files(self, make_bundle):
        directory = make_bundle(
            files={"SKILL.md": "# 示例\n", "scripts/run.py": "print(1)\n", "assets/skill.yaml": "nested: true\n"},
        )

        content = load_skill_bundle(directory)

        assert content.artifact == {
            "SKILL.md": "# 示例\n",
            "assets/skill.yaml": "nested: true\n",
            "scripts/run.py": "print(1)\n",
        }
        assert (content.basic_info.name, content.basic_info.version) == ("demo-bundle", "1.0.0")
        assert content.orchestration == {}
        assert content.relations == []

    @pytest.mark.parametrize(
        "manifest, files, expected",
        [
            ({"version": "1.0"}, None, "skill.yaml: version: 版本号应为 major.minor.patch（如 1.0.0），当前为：1.0"),
            ({"orchestration": {}}, None, "skill.yaml: orchestration: 未知字段"),
            ({"include": {"x": "data/skill/references"}}, None, "skill.yaml: include: 未知字段"),
            ({"name": "other"}, None, "目录名 demo-bundle 与 skill.yaml 的 name other 不一致"),
            ({}, {"README.md": "x"}, "缺少 SKILL.md"),
            ({}, {"SKILL.md": "---\nname: x\n---\n# 示例\n"}, "SKILL.md 第一行应为一级标题，不能带 frontmatter"),
            (
                {},
                {"SKILL.md": "# 示例\n", "references/how-to-call-apis.md": "x"},
                "references/how-to-call-apis.md 与下载包附带的 references/ 冲突，请放到 assets/references/",
            ),
        ],
    )
    def test_errors(self, make_bundle, manifest, files, expected):
        directory = make_bundle(manifest, files)

        with pytest.raises(SkillBundleError) as err:
            load_skill_bundle(directory)

        assert expected in err.value.errors

    def test_creator(self):
        content = load_skill_bundle(SKILL_BUNDLES_DIR / CREATOR_NAME)

        info = content.basic_info
        assert (info.display_name, info.display_name_en) == ("网关 Skill 创建助手", "APIGateway Skill Creator")
        assert info.normalized_tags == ["skill-creator", "apigateway"]
        assert set(content.artifact) == {"SKILL.md", "assets/declaration.yaml"}
        assert len(content.artifact["SKILL.md"].splitlines()) <= 500
