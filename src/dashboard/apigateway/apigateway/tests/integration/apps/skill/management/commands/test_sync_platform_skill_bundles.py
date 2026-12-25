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
from io import StringIO

import pytest
import yaml
from django.core.management import call_command

from apigateway.apps.skill.models import SkillMetadata

pytestmark = pytest.mark.django_db


def _call(*args) -> str:
    out = StringIO()
    call_command("sync_platform_skill_bundles", *args, stdout=out, no_color=True)
    return out.getvalue()


def _make_bundle(bundles_dir, name, skill_md=True, **manifest):
    directory = bundles_dir / name
    directory.mkdir(parents=True)
    data = {
        "name": name,
        "display_name": "示例目录型 Skill",
        "description": "测试用的目录型 Skill",
        "tags": ["demo"],
        "version": "1.0.0",
        "changelog": {"date": "2026-11-30", "content": "首个版本"},
        **manifest,
    }
    (directory / "skill.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    if skill_md:
        (directory / "SKILL.md").write_text("# 示例目录型 Skill\n", encoding="utf-8")


@pytest.fixture
def bundles_dir(tmp_path):
    directory = tmp_path / "bundles"
    _make_bundle(directory, "demo-bundle")
    _make_bundle(directory, "broken-bundle", skill_md=False)
    return directory


class TestSyncPlatformSkillBundlesCommand:
    def test_sync(self, bundles_dir):
        output = _call("--dir", str(bundles_dir))

        assert output.splitlines() == [
            "[跳过] broken-bundle: 缺少 SKILL.md",
            "[新建] demo-bundle",
            "total 2: 新建 1, 跳过 1",
        ]
        assert list(SkillMetadata.objects.values_list("name", flat=True)) == ["demo-bundle"]

    def test_dry_run_and_name(self, bundles_dir):
        output = _call("--dir", str(bundles_dir), "--name", "demo-bundle", "--dry-run")

        assert output.splitlines() == [
            "[新建] demo-bundle",
            "total 1: 新建 1",
            "Dry run: no changes made.",
        ]
        assert not SkillMetadata.objects.exists()

    def test_dry_run_does_not_overwrite(self, bundles_dir):
        _call("--dir", str(bundles_dir), "--name", "demo-bundle")
        manifest = bundles_dir / "demo-bundle" / "skill.yaml"
        data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        data["display_name"] = "不会写入"
        manifest.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")

        output = _call("--dir", str(bundles_dir), "--name", "demo-bundle", "--dry-run")

        assert output.splitlines() == [
            "[发布] demo-bundle",
            "total 1: 发布 1",
            "Dry run: no changes made.",
        ]
        assert SkillMetadata.objects.get(name="demo-bundle").display_name == "示例目录型 Skill"

    def test_dry_run_skip_keeps_its_reason(self, bundles_dir):
        output = _call("--dir", str(bundles_dir), "--name", "broken-bundle", "--dry-run")

        assert output.splitlines() == [
            "[跳过] broken-bundle: 缺少 SKILL.md",
            "total 1: 跳过 1",
            "Dry run: no changes made.",
        ]
        assert not SkillMetadata.objects.exists()

    def test_empty_dir(self, tmp_path):
        missing = tmp_path / "missing"
        (tmp_path / ".cache").mkdir()

        assert _call("--dir", str(tmp_path)) == f"No skill bundles found in {tmp_path}, skip.\n"
        assert _call("--dir", str(missing)) == f"No skill bundles found in {missing}, skip.\n"

    def test_default_dir(self):
        """默认目录：目录型 Skill 不依赖已发布资源，直接新建"""
        output = _call()

        assert output.splitlines() == ["[新建] bk-apigateway-skill-creator", "total 1: 新建 1"]
        assert list(SkillMetadata.objects.values_list("name", flat=True)) == ["bk-apigateway-skill-creator"]

    def test_name_not_found(self, bundles_dir):
        output = _call("--dir", str(bundles_dir), "--name", "missing-skill")

        assert output == f"No skill bundle named missing-skill in {bundles_dir}.\n"
