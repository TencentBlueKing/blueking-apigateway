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
import copy
import io
import json
import zipfile
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple, Union

import pytest
import yaml
from ddf import G

from apigateway.apps.openapi.models import OpenAPIResourceSchemaVersion
from apigateway.apps.skill.constants import SkillTypeEnum
from apigateway.biz.skill.declaration import parse_declaration
from apigateway.biz.skill.writer import save_skill_version
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, ReleasedResource, ResourceVersion, Stage
from apigateway.tests.utils.static_provider import (
    StaticResourceProvider,
    fixture_resource_schema,
    released_resource_payload,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from apigateway.apps.skill.models import SkillMetadata

FIXTURES_DIR = Path(__file__).parent / "fixtures"
DECLARATIONS_DIR = FIXTURES_DIR / "declarations"
EXPECTED_DIR = FIXTURES_DIR / "expected"
GOLDEN_NAMES = sorted(path.stem for path in DECLARATIONS_DIR.glob("*.yaml"))


def load_declaration_data(name: str) -> dict:
    # Tests edit nested steps and arguments, so never expose the cached template.
    return copy.deepcopy(_declaration_template(name))


@cache
def _declaration_template(name: str) -> dict:
    return yaml.safe_load((DECLARATIONS_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


def set_version(data: dict, version: str) -> dict:
    """改 version，changelog 换成这个版本的说明"""
    data["version"] = version
    data["changelog"] = {"date": "2026-11-12", "content": f"发布 {version}"}
    return data


def create_skill(
    name: str,
    gateway: Optional[Gateway] = None,
    version: str = "1.0.0",
    operator: str = "admin",
    body: Optional[str] = None,
    **fields,
) -> SkillMetadata:
    """用 golden 声明写一条 Skill：gateway 为空时是内置 Skill，否则是该网关的网关 Skill；fields 覆盖声明字段"""
    data = set_version(load_declaration_data("job-plan-run-and-log"), version)
    data.update(name=name, **fields)
    declaration = parse_declaration(data)
    skill_type = SkillTypeEnum.GATEWAY.value if gateway else SkillTypeEnum.PLATFORM.value
    body = body if body is not None else f"# {declaration.display_name}\n\n正文\n"
    return save_skill_version(declaration, body, skill_type=skill_type, gateway=gateway, operator=operator).metadata


def build_skill_zip(
    data: dict,
    root: Optional[str] = None,
    declaration_text: Optional[str] = None,
    extra_files: Mapping[str, str | bytes] | None = None,
    exclude: Tuple[str, ...] = (),
) -> io.BytesIO:
    """按声明 data 打一个上传包：默认只有 declaration.yaml，extra_files 加其他文件；root 默认为声明的 name"""
    root = root or data["name"]
    files: Dict[str, Union[str, bytes]] = {
        "declaration.yaml": declaration_text
        if declaration_text is not None
        else yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
    }
    files.update(extra_files or {})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, content in files.items():
            if path in exclude:
                continue
            archive.writestr(f"{root}/{path}", content)
    buffer.seek(0)
    return buffer


def gateway_skill_data(job_plan_data: dict, gateway_name: str = "jobv3-cloud") -> dict:
    """把 golden 声明改成网关 gateway_name 的网关 Skill：步骤都调用该网关"""
    data = set_version(copy.deepcopy(job_plan_data), "1.0.0")
    for step in data["orchestration"]["steps"]:
        step["uses"] = step["uses"].replace("jobv3-cloud/", f"{gateway_name}/", 1)
    return data


def add_fixture_resource(resources_data: dict, resource: str, gateway: str = "jobv3-cloud", **item) -> None:
    """给 resources.json 的数据加一个 prod 资源，默认 POST /api/v3/<resource>；参数、响应等按 item 写"""
    resources_data["resources"].append(
        {
            "gateway": gateway,
            "stage": "prod",
            "resource": resource,
            "method": "POST",
            "path": f"/api/v3/{resource}",
            **item,
        }
    )


def add_step(data: dict, step_id: str, resource: str, with_: dict, gateway: str = "jobv3-cloud") -> None:
    """给声明数据末尾加一步，调用 <gateway>/<resource>@prod"""
    data["orchestration"]["steps"].append(
        {"id": step_id, "uses": f"{gateway}/{resource}@prod", "description": "测试步骤", "with": with_}
    )


def release_resources(
    gateway_name: str,
    stage_name: str,
    resources: List[Dict[str, Any]],
    schemas: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Gateway:
    """建网关、环境、资源版本和发布，并写入 ReleasedResource 投影；schemas 按资源名给 OpenAPI schema"""
    gateway = Gateway.objects.filter(name=gateway_name).first() or G(
        Gateway, name=gateway_name, status=GatewayStatusEnum.ACTIVE.value
    )
    gateway.status = GatewayStatusEnum.ACTIVE.value
    gateway.save(update_fields=["status"])
    stage = G(Stage, gateway=gateway, name=stage_name, status=StageStatusEnum.ACTIVE.value)
    resource_version = G(ResourceVersion, gateway=gateway)
    G(Release, gateway=gateway, stage=stage, resource_version=resource_version)

    schema_items = []
    for index, item in enumerate(resources, start=1):
        data = released_resource_payload(item, index)
        G(
            ReleasedResource,
            gateway=gateway,
            resource_version_id=resource_version.id,
            resource_id=index,
            resource_name=item["resource"],
            resource_method=item["method"],
            resource_path=item["path"],
            is_public=data["is_public"],
            data=data,
        )
        if schemas and item["resource"] in schemas:
            schema_items.append({"resource_id": index, "schema": schemas[item["resource"]]})

    if schema_items:
        G(OpenAPIResourceSchemaVersion, resource_version=resource_version, schema=schema_items)
    return gateway


def release_fixture_gateway(resources_data: dict, gateway_name: str, stage_name: str = "prod") -> List[dict]:
    """把 resources.json 里该网关的资源及其 OpenAPI schema 发布到数据库。"""
    resources = [item for item in resources_data["resources"] if item["gateway"] == gateway_name]
    schemas = {item["resource"]: fixture_resource_schema(item) for item in resources}
    release_resources(gateway_name, stage_name, resources, schemas)
    return resources


@pytest.fixture
def resources_data() -> dict:
    return json.loads((FIXTURES_DIR / "resources.json").read_text(encoding="utf-8"))


@pytest.fixture
def static_provider(resources_data) -> StaticResourceProvider:
    return StaticResourceProvider.from_dict(resources_data)


@pytest.fixture
def job_plan_data() -> dict:
    """三步编排：run-plan -> wait-result（说明里写轮询）-> collect-log（说明里写执行条件，with 用 `[]` 逐个调用）。规则测试都改这一份"""
    return load_declaration_data("job-plan-run-and-log")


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
