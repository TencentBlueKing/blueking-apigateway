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
"""Skill Creator 端到端：按下载的包装好 Skill Creator，用两种资源定义跑脚本，结果和网关上传预检一致"""

import json
import os
import shutil
import subprocess
import sys

import pytest
import yaml

from apigateway.apps.skill.models import SkillMetadata
from apigateway.biz.skill import SKILL_BUNDLES_DIR, SKILL_DECLARATIONS_DIR, sync_platform_bundles
from apigateway.biz.skill.package import build_skill_package_files
from apigateway.biz.skill.uploader import check_skill_package
from apigateway.core.models import Gateway
from apigateway.tests.biz.skill.conftest import DECLARATIONS_DIR, EXPECTED_DIR, release_fixture_gateway
from apigateway.tests.biz.skill.resource_sources import export_released_openapi, open_api_detail_output

pytestmark = pytest.mark.django_db

CREATOR_NAME = "bk-apigateway-skill-creator"
SHIPPED_NAMES = sorted(path.stem for path in SKILL_DECLARATIONS_DIR.glob("*.yaml"))
SOURCES = ["detail", "export"]


@pytest.fixture
def creator_dir(tmp_path, settings):
    """注入 Skill Creator 后按下载的包写到本地，同 npx 安装后的目录"""
    settings.BK_API_URL_TMPL = "http://bkapi.example.com/api/{api_name}"
    [result] = sync_platform_bundles(SKILL_BUNDLES_DIR, name=CREATOR_NAME)
    metadata = SkillMetadata.objects.get(id=result.metadata_id)
    directory = tmp_path / "skills" / CREATOR_NAME
    for path, content in build_skill_package_files(metadata, metadata.current_version):
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return directory


@pytest.fixture
def resource_files(resources_data, tmp_path, request_factory, request_to_view):
    """发布 fixture 的网关，按两种来源写资源定义：{(来源, 网关): 路径}"""
    files = {}
    for gateway in sorted({item["gateway"] for item in resources_data["resources"]}):
        resources = release_fixture_gateway(resources_data, gateway)
        detail_dir = tmp_path / "resources" / "detail" / gateway
        detail_dir.mkdir(parents=True)
        for item in resources:
            output = open_api_detail_output(request_factory, request_to_view, gateway, item["stage"], item["resource"])
            (detail_dir / f"{item['resource']}.json").write_text(json.dumps(output, ensure_ascii=False))
        export_file = tmp_path / "resources" / "export" / f"{gateway}.yaml"
        export_file.parent.mkdir(parents=True, exist_ok=True)
        export_file.write_text(export_released_openapi(gateway, "yaml"), encoding="utf-8")
        files[("detail", gateway)] = detail_dir
        files[("export", gateway)] = export_file
    return files


@pytest.fixture
def work_dir(tmp_path):
    directory = tmp_path / "work"
    directory.mkdir()
    return directory


def _put_declaration(work_dir, source_path, name=None):
    """声明放到 <work>/<name>/declaration.yaml"""
    data = yaml.safe_load(source_path.read_text(encoding="utf-8"))
    directory = work_dir / (name or data["name"])
    directory.mkdir()
    shutil.copy(source_path, directory / "declaration.yaml")
    return directory / "declaration.yaml", data


def _first_gateway(data):
    return data["orchestration"]["steps"][0]["uses"].split("/", 1)[0]


def _run(creator_dir, script, *args, cwd):
    """用隔离模式跑脚本：不读 PYTHON* 环境变量，sys.path 不含当前目录"""
    env = {key: value for key, value in os.environ.items() if key != "DJANGO_SETTINGS_MODULE"}
    return subprocess.run(
        [sys.executable, "-I", str(creator_dir / "scripts" / script), *map(str, args)],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("name", SHIPPED_NAMES)
def test_validate_shipped_declarations(creator_dir, resource_files, work_dir, name, source):
    declaration, data = _put_declaration(work_dir, SKILL_DECLARATIONS_DIR / f"{name}.yaml")

    process = _run(
        creator_dir,
        "validate.py",
        declaration,
        "--resources",
        resource_files[(source, _first_gateway(data))],
        cwd=work_dir,
    )

    assert process.returncode == 0, process.stdout + process.stderr
    assert process.stdout.strip().splitlines()[-1] == "0 error(s), 0 warning(s)"


# 开放接口资源详情的 description 目前恒为 null，接口清单的说明列和 golden 不同，只用导出文件
@pytest.mark.parametrize("source", ["export"])
def test_render_golden_and_upload(creator_dir, resource_files, work_dir, source):
    declaration, data = _put_declaration(work_dir, DECLARATIONS_DIR / "job-plan-run-and-log.yaml")
    name = data["name"]
    gateway = _first_gateway(data)

    process = _run(
        creator_dir,
        "render.py",
        declaration,
        "--resources",
        resource_files[(source, gateway)],
        "--author",
        "tester",
        cwd=work_dir,
    )

    assert process.returncode == 0, process.stdout + process.stderr
    preview = work_dir / f"{name}-preview"
    _, frontmatter_text, body = (preview / "SKILL.md").read_text(encoding="utf-8").split("---\n", 2)
    frontmatter = yaml.safe_load(frontmatter_text)
    assert frontmatter["name"] == name
    assert frontmatter["metadata"]["author"] == "tester"
    assert frontmatter["metadata"]["type"] == "gateway"
    # 同下载的包：frontmatter 和正文之间空一行
    assert body == "\n" + (EXPECTED_DIR / f"{name}.md").read_text(encoding="utf-8")
    for reference in ("how-to-call-apis.md", "permissions.md"):
        assert (preview / "references" / reference).read_text(encoding="utf-8") == (
            creator_dir / "assets" / "references" / reference
        ).read_text(encoding="utf-8")

    zip_process = subprocess.run(
        [sys.executable, "-m", "zipfile", "-c", f"{name}.zip", f"{name}/"],
        cwd=work_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert zip_process.returncode == 0, zip_process.stderr
    with (work_dir / f"{name}.zip").open("rb") as fileobj:
        result = check_skill_package(Gateway.objects.get(name=gateway), fileobj)
    assert result.errors == []
    assert result.warnings == []


@pytest.mark.parametrize("source", SOURCES)
def test_validate_errors(creator_dir, resource_files, work_dir, source):
    declaration, data = _put_declaration(work_dir, DECLARATIONS_DIR / "job-plan-run-and-log.yaml", name="other")
    resources = resource_files[(source, _first_gateway(data))]

    process = _run(creator_dir, "validate.py", declaration, "--resources", resources, cwd=work_dir)

    assert process.returncode == 1
    assert "error: other/declaration.yaml: name: 顶层目录名 other 与声明的 name job-plan-run-and-log 不一致" in (
        process.stdout
    )

    process = _run(
        creator_dir, "validate.py", declaration, "--resources", resources, "--gateway", "bk-sops", cwd=work_dir
    )
    assert process.returncode == 1


def test_validate_missing_resource(creator_dir, resource_files, work_dir):
    declaration, data = _put_declaration(work_dir, DECLARATIONS_DIR / "job-plan-run-and-log.yaml")

    process = _run(
        creator_dir, "validate.py", declaration, "--resources", resource_files[("export", "bk-sops")], cwd=work_dir
    )

    assert process.returncode == 1
    assert "资源定义中没有资源" in process.stdout


def test_bad_resource_file(creator_dir, work_dir):
    declaration, _ = _put_declaration(work_dir, DECLARATIONS_DIR / "job-plan-run-and-log.yaml")
    bad = work_dir / "bad.json"
    bad.write_text(json.dumps({"ok": False, "data": {"error": {"message": "资源【x】不存在"}}}), encoding="utf-8")

    for script in ("validate.py", "render.py"):
        process = _run(creator_dir, script, declaration, "--resources", bad, cwd=work_dir)

        assert process.returncode == 2
        assert f"error: {bad}: 资源【x】不存在" in process.stderr


def test_render_refuses_skill_dir(creator_dir, resource_files, work_dir):
    declaration, data = _put_declaration(work_dir, DECLARATIONS_DIR / "job-plan-run-and-log.yaml")

    process = _run(
        creator_dir,
        "render.py",
        declaration,
        "--resources",
        resource_files[("export", _first_gateway(data))],
        "--out",
        declaration.parent,
        cwd=work_dir,
    )

    assert process.returncode == 2
    assert not (declaration.parent / "SKILL.md").exists()
