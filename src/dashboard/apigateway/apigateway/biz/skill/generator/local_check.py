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
"""Skill Creator 脚本的本地校验：按网关上传预检的顺序校验 {name}/declaration.yaml，资源取本地的资源定义文件。

顺序同上传预检，前一步有 error 就停止：目录名和声明 YAML -> 声明字段 -> 网关规则 -> 声明和资源交叉校验 -> 渲染。
本地拿不到的信息（网关、环境是否启用，资源是否在环境里禁用，版本号是否已存在，同名 Skill 是否归档）以页面预检为准。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, Iterable, List, Optional

import yaml

from .declaration import SkillDeclaration, SkillDeclarationError, load_declaration_yaml, parse_declaration
from .i18n import gettext as _
from .renderer import render_skill_body
from .resource import MappingResourceProvider, ResourceKey
from .rules import check_gateway_rules, validation_errors
from .sources import ResourceDefinition, ResourceSourceError, parse_open_api_detail, parse_openapi_document
from .validator import validate_declaration

if TYPE_CHECKING:
    from pathlib import Path

DECLARATION_FILE_NAME = "declaration.yaml"
SKILL_FILE_NAME = "SKILL.md"
RESOURCE_FILE_SUFFIXES = (".json", ".yaml", ".yml")


@dataclass
class CheckMessage:
    """一条 error 或 warning，字段同页面预检：所在文件、字段路径、说明"""

    file: Optional[str]
    field: Optional[str]
    message: str

    def __str__(self) -> str:
        """「文件: 字段: 说明」，没有的部分省略

        例如：CheckMessage("demo/declaration.yaml", "version", "缺少必填字段") -> "demo/declaration.yaml: version: 缺少必填字段"
        """
        return ": ".join(part for part in (self.file, self.field, self.message) if part)


@dataclass
class CheckResult:
    errors: List[CheckMessage] = field(default_factory=list)
    warnings: List[CheckMessage] = field(default_factory=list)
    declaration: Optional[SkillDeclaration] = None
    # 校验全部通过时为渲染出的 SKILL.md 正文（不含 frontmatter）
    body: str = ""


def load_resource_definitions(paths: Iterable[Path]) -> Dict[str, ResourceDefinition]:
    """读资源定义文件，返回 {资源名: (ResourceMeta, schema)}；目录读其下的 .json、.yaml、.yml，按文件名顺序，同名资源后读的为准

    每个文件是开放接口资源详情的返回（bk-cli 或 MCP 工具 retrieve_gateway_api_details 的输出），或「资源版本」页导出的 OpenAPI 文件。

    例如：[resources/]，其下 get_task.json、execute_task.json -> {"execute_task": ..., "get_task": ...}；
    [export.yaml] -> 文件里全部资源；文件不是两种格式之一 -> ResourceSourceError
    """
    definitions: Dict[str, ResourceDefinition] = {}
    for path in paths:
        files = (
            sorted(item for item in path.iterdir() if item.is_file() and item.suffix in RESOURCE_FILE_SUFFIXES)
            if path.is_dir()
            else [path]
        )
        for file in files:
            definitions.update(_load_resource_file(file))
    return definitions


def _load_resource_file(path: Path) -> Dict[str, ResourceDefinition]:
    """一个资源定义文件 -> {资源名: (ResourceMeta, schema)}；有 paths 的是导出的 OpenAPI 文件，否则按资源详情读

    例如：get_task.json（bk-cli 输出）-> {"get_task": ...}；读不出时 ResourceSourceError 的消息带上文件名
    """
    try:
        text = path.read_text(encoding="utf-8")
        data: Any = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
        if "paths" in data:
            return parse_openapi_document(data)
        meta, schema = parse_open_api_detail(data)
        return {meta.name: (meta, schema)}
    except ResourceSourceError as err:
        raise ResourceSourceError(f"{path}: {err}") from None
    except KeyError as err:
        message = _("不是资源详情接口的输出，也不是资源版本导出文件：缺少字段 {key}").format(key=err)
        raise ResourceSourceError(f"{path}: {message}") from None
    except (OSError, ValueError, yaml.YAMLError) as err:
        raise ResourceSourceError(f"{path}: {type(err).__name__}: {err}") from None


def check_declaration(
    declaration_path: Path,
    definitions: Dict[str, ResourceDefinition],
    template_dir: Path,
    gateway_name: Optional[str] = None,
) -> CheckResult:
    """按上传预检的顺序校验声明，前一步有 error 就停止；全部通过时渲染正文

    gateway_name 为要上传到的网关，不传时取第一个步骤的网关；资源定义都视为该网关、步骤所用环境当前发布的资源。

    例如：
        demo/declaration.yaml 合规、资源齐全 -> errors 为空，body 为渲染出的正文
        声明的 name 是 other -> 一条「顶层目录名 demo 与声明的 name other 不一致」
        引用的资源不在资源定义里 -> 一条「demo.get_task（环境 prod）不可编排：资源定义中没有资源 get_task；…」
    """
    root = declaration_path.resolve().parent.name
    declaration_file = f"{root}/{declaration_path.name}"
    result = CheckResult()

    try:
        data = load_declaration_yaml(declaration_path.read_text(encoding="utf-8"))
    except SkillDeclarationError as err:
        result.errors += [CheckMessage(declaration_file, item.field, item.message) for item in err.items]
        return result
    if data.get("name") != root:
        result.errors.append(
            CheckMessage(
                declaration_file,
                "name",
                _("顶层目录名 {root} 与声明的 name {name} 不一致").format(root=root, name=data.get("name")),
            )
        )
        return result

    try:
        declaration = parse_declaration(data)
    except SkillDeclarationError as err:
        result.errors += [CheckMessage(declaration_file, item.field, item.message) for item in err.items]
        return result
    result.declaration = declaration

    steps = declaration.orchestration.steps
    gateway = gateway_name or (steps[0].gateway if steps else "")
    result.errors += [
        CheckMessage(declaration_file, field_name, text)
        for field_name, text in check_gateway_rules(declaration, gateway)
    ]
    if result.errors:
        return result

    provider = _build_provider(definitions, gateway, {step.stage for step in steps})
    validation = validate_declaration(declaration, provider)
    result.warnings += [CheckMessage(declaration_file, None, text) for text in validation.warnings]
    result.errors += [CheckMessage(declaration_file, None, text) for text in validation_errors(validation)]
    if result.errors:
        return result

    rendered = render_skill_body(declaration, provider, template_dir)
    result.warnings += [CheckMessage(f"{root}/{SKILL_FILE_NAME}", None, text) for text in rendered.warnings]
    result.body = rendered.body
    return result


def _build_provider(
    definitions: Dict[str, ResourceDefinition], gateway: str, stages: Iterable[str]
) -> MappingResourceProvider:
    """资源定义按 (网关, 环境, 资源名) 放进 MappingResourceProvider，每个环境一份

    例如：({"get_task": ...}, "demo", {"prod"}) -> 键 ("demo", "prod", "get_task")
    """
    keyed: Dict[ResourceKey, ResourceDefinition] = {
        (gateway, stage, name): definition for stage in stages for name, definition in definitions.items()
    }
    return MappingResourceProvider(keyed)
