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
from apigateway.biz.skill import SKILL_BUNDLES_DIR, SkillHandler, SkillSyncStatusEnum, sync_platform_bundles
from apigateway.biz.skill.bundle import SkillBundleError, load_skill_bundle
from apigateway.biz.skill.constants import SKILL_SOURCE_ROOT, SkillReferencePlaceholderEnum
from apigateway.biz.skill.package import build_skill_package_files, build_skill_package_zip

CREATOR_NAME = "bk-apigateway-skill-creator"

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
    def test_files_and_include(self, make_bundle):
        directory = make_bundle(
            {
                "include": {
                    "assets/templates/SKILL.md.j2": "data/skill/templates/SKILL.md.j2",
                    "lib": "biz/skill/generator",
                }
            },
            {"SKILL.md": "# 示例\n", "scripts/run.py": "print(1)\n", "scripts/__pycache__/run.cpython-314.pyc": b"\0"},
        )

        bundle = load_skill_bundle(directory)

        assert list(bundle.files) == sorted(bundle.files)
        assert "skill.yaml" not in bundle.files
        assert bundle.files["scripts/run.py"] == "print(1)\n"
        assert not any("__pycache__" in path or path.endswith(".pyc") for path in bundle.files)
        template = (SKILL_SOURCE_ROOT / "data/skill/templates/SKILL.md.j2").read_text(encoding="utf-8")
        assert bundle.files["assets/templates/SKILL.md.j2"] == template
        assert "lib/declaration.py" in bundle.files
        content = bundle.to_content()
        assert content.orchestration == {}
        assert content.relations == []
        assert content.changelog == {"version": "1.0.0", "date": "2026-11-30", "content": "首个版本"}

    @pytest.mark.parametrize(
        "manifest, files, expected",
        [
            ({"version": "1.0"}, None, "skill.yaml: version: 版本号应为 major.minor.patch，如 1.0.0：1.0"),
            ({"orchestration": {}}, None, "skill.yaml: orchestration: 未知字段"),
            ({"name": "other"}, None, "目录名 demo-bundle 与 skill.yaml 的 name other 不一致"),
            ({}, {"README.md": "x"}, "缺少 SKILL.md"),
            ({}, {"SKILL.md": "---\nname: x\n---\n# 示例\n"}, "SKILL.md 第一行应为一级标题，不能带 frontmatter"),
            (
                {},
                {"SKILL.md": "# 示例\n", "references/permissions.md": "x"},
                "references/permissions.md：和通用 references 同路径",
            ),
            ({}, {"SKILL.md": "# 示例\n", "logo.png": b"\x89PNG\xff"}, "logo.png：不是 UTF-8 文本"),
            (
                {"include": {"conf.py": "conf/default.py"}},
                None,
                "include conf.py：源路径 conf/default.py 不在 data/skill、biz/skill/generator 下",
            ),
            (
                {"include": {"x": "data/skill/../../conf/default.py"}},
                None,
                "include x：源路径 data/skill/../../conf/default.py 不在 data/skill、biz/skill/generator 下",
            ),
            ({"include": {"x": "data/skill/missing.md"}}, None, "include x：源路径 data/skill/missing.md 不存在"),
            (
                {"include": {"../x": "data/skill/templates"}},
                None,
                "include ../x：包内路径不合法，不能是绝对路径或包含 ..",
            ),
            (
                {"include": {"SKILL.md": "data/skill/templates/SKILL.md.j2"}},
                None,
                "SKILL.md：包内路径重复",
            ),
        ],
    )
    def test_errors(self, make_bundle, manifest, files, expected):
        directory = make_bundle(manifest, files)

        with pytest.raises(SkillBundleError) as err:
            load_skill_bundle(directory)

        assert expected in err.value.errors

    def test_missing_manifest(self, bundles_dir):
        (bundles_dir / "demo-bundle").mkdir()

        with pytest.raises(SkillBundleError) as err:
            load_skill_bundle(bundles_dir / "demo-bundle")

        assert err.value.errors == ["缺少 skill.yaml"]

    def test_creator(self):
        bundle = load_skill_bundle(SKILL_BUNDLES_DIR / CREATOR_NAME)

        manifest = bundle.manifest
        assert (manifest.display_name, manifest.display_name_en) == ("网关 Skill 创建助手", "APIGateway Skill Creator")
        assert manifest.tags == ["skill-creator", "apigateway"]
        assert {
            "SKILL.md",
            "assets/declaration.yaml",
            "assets/templates/SKILL.md.j2",
            "assets/references/how-to-call-apis.md",
            "assets/references/permissions.md",
            "scripts/validate.py",
            "scripts/render.py",
            "scripts/generator/__init__.py",
            "scripts/generator/local_check.py",
        } <= set(bundle.files)
        assert not any(path.startswith("references/") for path in bundle.files)
        assert len(bundle.files["SKILL.md"].splitlines()) <= 500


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

        # include 的源文件变了、版本号没变：同版本覆盖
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

    def test_dry_run_and_name(self, make_bundle, bundles_dir):
        make_bundle()
        make_bundle(name="other-bundle", manifest={"name": "other-bundle"})

        results = sync_platform_bundles(bundles_dir, name="demo-bundle", dry_run=True)

        assert [(item.name, item.status, item.reasons) for item in results] == [
            ("demo-bundle", SkillSyncStatusEnum.CREATED.value, ["dry-run，未写库"])
        ]
        assert not SkillMetadata.objects.exists()

    def test_invalid_bundle_skipped(self, make_bundle, bundles_dir):
        make_bundle({"include": {"x": "data/skill/missing.md"}})

        [result] = sync_platform_bundles(bundles_dir)

        assert result.status == SkillSyncStatusEnum.SKIPPED.value
        assert result.reasons == ["include x：源路径 data/skill/missing.md 不存在"]
        assert not SkillMetadata.objects.exists()

    def test_missing_dir(self, tmp_path):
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
        assert set(files) == set(artifact)
        assert files["SKILL.md"].startswith("---\nname: bk-apigateway-skill-creator\n")
        assert files["SKILL.md"].endswith(artifact["SKILL.md"])
        assert files["scripts/validate.py"] == artifact["scripts/validate.py"]
        references = files["assets/references/how-to-call-apis.md"] + files["assets/references/permissions.md"]
        for name in SkillReferencePlaceholderEnum.get_values():
            assert f"{{{{ {name} }}}}" not in references
        assert "http://paas.example.com/developer-center" in references
        assert "{{ gateway_url_template }}" in artifact["assets/references/how-to-call-apis.md"]

    def test_zip_deterministic(self, creator):
        version = creator.current_version

        assert build_skill_package_zip(creator, version) == build_skill_package_zip(creator, version)

    def test_context(self, creator):
        assert SkillHandler.build_detail_context(creator) == {"apis": [], "stage": None, "version_count": 1}
        assert SkillHandler.build_list_context([creator]) == {"related_gateways": {creator.id: []}}
