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
import yaml

from apigateway.apps.skill.constants import SkillTypeEnum
from apigateway.apps.skill.models import SkillMetadata, SkillVersionRelation
from apigateway.biz.skill import (
    SKILL_BUNDLES_DIR,
    SkillHandler,
    SkillSyncStatusEnum,
    check_platform_bundles,
    save_platform_skills,
)
from apigateway.biz.skill.bundle import SkillBundleError, load_skill_bundle
from apigateway.biz.skill.constants import SkillReferencePlaceholderEnum
from apigateway.biz.skill.package import build_skill_package_files, build_skill_package_zip

CREATOR_NAME = "bk-apigateway-skill-creator"


def sync_platform_bundles(bundles_dir, name=None):
    results = check_platform_bundles(bundles_dir, name=name)
    save_platform_skills(results)
    return results


MANIFEST = {
    "name": "demo-bundle",
    "display_name": "示例目录型 Skill",
    "description": "测试用的目录型 Skill",
    "tags": ["demo"],
    "version": "1.0.0",
    "changelog": {"date": "2026-11-30", "content": "首个版本"},
}


@pytest.fixture
def bundles_dir(tmp_path):
    directory = tmp_path / "bundles"
    directory.mkdir()
    return directory


@pytest.fixture
def make_bundle(bundles_dir):
    def make(manifest=None, files=None, name="demo-bundle"):
        directory = bundles_dir / name
        directory.mkdir(parents=True, exist_ok=True)
        data = {**MANIFEST, **(manifest or {})}
        (directory / "skill.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        for path, content in (files if files is not None else {"SKILL.md": "# 示例目录型 Skill\n\n正文\n"}).items():
            target = directory / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(content, encoding="utf-8")
        return directory

    return make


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


@pytest.mark.django_db
class TestSyncPlatformBundles:
    def test_create_overwrite_and_skip(self, make_bundle, bundles_dir):
        directory = make_bundle(files={"SKILL.md": "# 示例\n", "scripts/run.py": "v1\n"})

        [created] = sync_platform_bundles(bundles_dir)

        assert (created.status, created.name) == (SkillSyncStatusEnum.CREATED.value, "demo-bundle")
        metadata = SkillMetadata.objects.get(type=SkillTypeEnum.PLATFORM.value, name="demo-bundle")
        version = metadata.current_version
        assert version.artifact == {"SKILL.md": "# 示例\n", "scripts/run.py": "v1\n"}
        assert version.orchestration == {}
        assert not SkillVersionRelation.objects.filter(metadata=metadata).exists()
        assert SkillHandler.build_detail_context(metadata)["apis"] == []

        # 文件变了、版本号没变：同版本覆盖
        (directory / "scripts/run.py").write_text("v2\n", encoding="utf-8")
        [released] = sync_platform_bundles(bundles_dir)

        assert released.status == SkillSyncStatusEnum.RELEASED.value
        version.refresh_from_db()
        assert version.artifact["scripts/run.py"] == "v2\n"
        assert metadata.versions.count() == 1

        make_bundle({"version": "0.9.0"})
        [skipped] = sync_platform_bundles(bundles_dir)

        assert skipped.status == SkillSyncStatusEnum.SKIPPED.value
        assert skipped.reasons == ["demo-bundle 的版本 0.9.0 不高于当前版本 1.0.0"]

    def test_name_filter(self, make_bundle, bundles_dir):
        make_bundle()
        make_bundle(name="other-bundle", manifest={"name": "other-bundle"})

        results = sync_platform_bundles(bundles_dir, name="demo-bundle")

        assert [(item.name, item.status) for item in results] == [("demo-bundle", SkillSyncStatusEnum.CREATED.value)]
        assert list(SkillMetadata.objects.values_list("name", flat=True)) == ["demo-bundle"]

    def test_check_does_not_write(self, make_bundle, bundles_dir):
        make_bundle()

        [result] = check_platform_bundles(bundles_dir)

        assert result.status == SkillSyncStatusEnum.CREATED.value
        assert result.content is not None
        assert result.content.artifact == {"SKILL.md": "# 示例目录型 Skill\n\n正文\n"}
        assert not SkillMetadata.objects.exists()

    def test_invalid_bundle_skipped(self, make_bundle, bundles_dir):
        make_bundle(files={"README.md": "x"})

        [result] = sync_platform_bundles(bundles_dir)

        assert result.status == SkillSyncStatusEnum.SKIPPED.value
        assert result.reasons == ["缺少 SKILL.md"]
        assert not SkillMetadata.objects.exists()

    def test_only_dirs_with_manifest(self, tmp_path):
        (tmp_path / "no-manifest").mkdir()

        assert sync_platform_bundles(tmp_path) == []
        assert sync_platform_bundles(tmp_path / "missing") == []


@pytest.mark.django_db
class TestCreatorPackage:
    @pytest.fixture
    def creator(self):
        [result] = sync_platform_bundles(SKILL_BUNDLES_DIR, name=CREATOR_NAME)
        assert result.status == SkillSyncStatusEnum.CREATED.value, result.reasons
        return SkillMetadata.objects.get(id=result.metadata_id)

    def test_files(self, settings, creator):
        settings.BK_API_URL_TMPL = "http://bkapi.example.com/api/{api_name}"
        settings.BK_PAAS3_URL = "http://paas.example.com"
        version = creator.current_version

        files = dict(build_skill_package_files(creator, version))

        artifact = version.artifact
        assert set(files) == {*artifact, "references/how-to-call-apis.md", "references/permissions.md"}
        assert files["SKILL.md"].startswith("---\nname: bk-apigateway-skill-creator\n")
        assert files["SKILL.md"].endswith(artifact["SKILL.md"])
        assert files["assets/declaration.yaml"] == artifact["assets/declaration.yaml"]
        references = files["references/how-to-call-apis.md"] + files["references/permissions.md"]
        for name in SkillReferencePlaceholderEnum.get_values():
            assert f"{{{{ {name} }}}}" not in references
        assert "http://bkapi.example.com/api/{gateway_name}/<stage><path>" in references
        assert "http://paas.example.com/developer-center" in references

    def test_zip_deterministic(self, creator):
        version = creator.current_version

        assert build_skill_package_zip(creator, version) == build_skill_package_zip(creator, version)

    def test_context(self, creator):
        assert SkillHandler.build_detail_context(creator) == {"apis": [], "stage": None, "version_count": 1}
        assert SkillHandler.build_list_context([creator]) == {"related_gateways": {creator.id: []}}
