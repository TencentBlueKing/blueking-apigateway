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
"""网关 Skill 上传：预检和提交共用一套校验，提交在校验通过后写库。

校验按顺序执行，前一步有 error 就停止：包结构和大小 -> 叠加覆盖值 -> 声明字段 -> 目录名和网关规则 -> 资源读取
-> 完整校验 -> 渲染 -> 入库大小 -> 版本号。版本号只在提交时、前面都没有 error 时检查。
两者的校验输入不同：预检没有覆盖值，按包里的声明原样校验，包里的基本信息不合规也是 error；
提交时调用方传入的覆盖值替换包里同名的顶层字段后再校验，被覆盖的原值不再校验。覆盖哪些字段由调用方决定。
声明是来源：包里只导入 declaration.yaml，入库的正文是网关按声明和本网关当前发布的资源渲染的结果；
包里的 SKILL.md、references/ 等其他文件不读取，给一条 warning 列出。
YAML 和声明字段这一步由 check_declaration_yaml 对外提供，开放接口的轻校验只做这一步，error 和预检相同。
"""

from dataclasses import dataclass, field
from typing import IO, TYPE_CHECKING, Any, Dict, List, Optional, Tuple, cast

from django.utils.translation import gettext as _

from apigateway.apps.skill.constants import SkillStatusEnum, SkillTypeEnum
from apigateway.apps.skill.models import SkillMetadata

from .archive import SkillArchiveError, SkillPackage, ValidationMessage, read_skill_package
from .constants import SKILL_DECLARATION_FILE_NAME, SKILL_FILE_NAME
from .declaration import (
    DeclarationFieldError,
    SkillDeclaration,
    SkillDeclarationError,
    load_declaration_yaml,
    normalize_tag_name,
    parse_declaration,
)
from .renderer import render_skill_body
from .resource_loader import ReleasedResourceProvider, ResourceProvider
from .skill import SkillHandler
from .validator import MissingResource, ValidationResult, validate_declaration
from .writer import SavedSkillVersion, save_skill_version

if TYPE_CHECKING:
    from apigateway.core.models import Gateway

# 不导入的文件在 warning 里最多列出的个数，其余只给总数
_IGNORED_FILES_DISPLAY_LIMIT = 10


class SkillPackageInvalidError(Exception):
    def __init__(self, errors: List[ValidationMessage], warnings: List[ValidationMessage]):
        super().__init__("; ".join(error.message for error in errors))
        self.errors = errors
        self.warnings = warnings


@dataclass
class SkillPackageCheckResult:
    """预检结果：errors 不为空时不能提交；package、existing_skill、basic_info_diffs 给页面预填和提示"""

    errors: List[ValidationMessage] = field(default_factory=list)
    warnings: List[ValidationMessage] = field(default_factory=list)
    package: Optional[Dict[str, Any]] = None
    existing_skill: Optional[Dict[str, Any]] = None
    basic_info_diffs: List[str] = field(default_factory=list)


@dataclass
class _Validation:
    errors: List[ValidationMessage] = field(default_factory=list)
    warnings: List[ValidationMessage] = field(default_factory=list)
    # 通过字段校验的声明：预检时是包里原样的声明，用于预填；提交时叠加了覆盖值，没有 error 时入库
    declaration: Optional[SkillDeclaration] = None
    body: str = ""


def check_declaration_yaml(text: str, file: str = SKILL_DECLARATION_FILE_NAME) -> List[ValidationMessage]:
    """只校验声明 YAML 和声明字段，不读包、不查网关和资源；返回全部 error，为空表示通过

    和上传预检用同一套 YAML 读取、字段规则和错误转换；字段错误一次全部返回，YAML 解析失败只有一条。

    例如：合规的声明 -> []；
        version 写成 1.0、步骤多了 if -> [version 的 error, orchestration.steps[0].if 的 error]；
        缩进错误 -> [ValidationMessage("declaration.yaml", None, "YAML 解析失败：... line 3, column 5 ...")]
    """
    try:
        parse_declaration(text)
    except SkillDeclarationError as err:
        return [_to_message(item, file) for item in err.items]
    return []


def check_skill_package(
    gateway: Gateway,
    fileobj: IO[bytes],
    skill_name: Optional[str] = None,
    provider: Optional[ResourceProvider] = None,
) -> SkillPackageCheckResult:
    """上传预检：只校验、不写库；skill_name 为更新侧滑的 Skill 的 name，包里的 name 和它不一致时报 error

    不叠加覆盖值，包里的基本信息和版本格式须合法；不比较版本新旧或检查重复，
    在 existing_skill 里返回当前版本和已有的最高版本，供页面提示。
    本网关已有的同名 Skill 已归档时报 error，提交时也会被拒绝。

    例如：包里是 1.2.0、本网关已有这个 Skill、线上 1.1.0 -> errors 为空，
        existing_skill 为 {"skill_id": "g_demo_release-check", "current_version": "1.1.0", ...}；
        同名 Skill 已归档 -> errors 多一条「Skill release-check 已归档，请先恢复」
    """
    validation = _validate(gateway, fileobj, overrides=None, skill_name=skill_name, provider=provider)
    result = SkillPackageCheckResult(errors=validation.errors, warnings=validation.warnings)

    declaration = validation.declaration
    if declaration is None:
        return result
    result.package = _package_info(declaration)
    metadata = (
        SkillMetadata.objects.filter(type=SkillTypeEnum.GATEWAY.value, gateway=gateway, name=declaration.name)
        .select_related("gateway", "current_version")
        .prefetch_related("tags")
        .first()
    )
    if metadata is not None:
        current_version = metadata.current_version
        result.existing_skill = {
            "skill_id": metadata.code,
            "current_version": current_version.version if current_version is not None else "",
            "latest_version": SkillHandler.get_latest_version(metadata),
            "status": metadata.status,
        }
        result.basic_info_diffs = _basic_info_diffs(declaration, metadata)
        if metadata.status == SkillStatusEnum.ARCHIVED.value:
            result.errors.append(
                ValidationMessage(None, None, _("Skill {name} 已归档，请先恢复").format(name=metadata.name))
            )
    return result


def publish_gateway_skill(
    gateway: Gateway,
    fileobj: IO[bytes],
    overrides: Dict[str, Any],
    operator: str,
    overwrite: bool = False,
    skill_name: Optional[str] = None,
    provider: Optional[ResourceProvider] = None,
) -> SavedSkillVersion:
    """上传或发布新版本：校验通过后写库并设为线上版本；本网关没有包里的 name 就新建

    overrides 为覆盖声明顶层字段的值，替换包里的同名字段后再校验，被覆盖的原值不校验；其余字段取包里的声明。
    包或叠加覆盖值后的声明有 error 时抛 SkillPackageInvalidError；版本格式在声明解析时校验，
    重复版本和版本新旧在写库时、锁住已有 Skill 后判断，
    已存在且没带 overwrite 抛 SkillVersionExistsError，不大于最高版本抛 SkillVersionNotNewerError，
    同名 Skill 已归档抛 SkillArchivedError。

    例如：overrides 为 {"display_name": "发布核对", "version": "1.2.0"} -> 入库的展示名和版本号取覆盖值，
        正文为网关渲染结果，一级标题是「发布核对」
    """
    validation = _validate(gateway, fileobj, overrides=overrides, skill_name=skill_name, provider=provider)
    if validation.errors:
        raise SkillPackageInvalidError(validation.errors, validation.warnings)
    # Successful validation always assigns the declaration before returning.
    return save_skill_version(
        cast("SkillDeclaration", validation.declaration),
        validation.body,
        skill_type=SkillTypeEnum.GATEWAY.value,
        gateway=gateway,
        operator=operator,
        overwrite_existing=overwrite,
    )


def _validate(
    gateway: Gateway,
    fileobj: IO[bytes],
    overrides: Optional[Dict[str, Any]],
    skill_name: Optional[str],
    provider: Optional[ResourceProvider],
) -> _Validation:
    """按顺序校验包、声明字段（含版本格式）、网关规则和资源定义，再渲染正文；不比较版本新旧或检查重复

    前一步有 error 就停止；全部通过时 declaration、body 为要入库的声明和正文。

    例如：包结构不合规 -> 只有包结构的 error；资源未发布 -> 包、声明都通过，error 列出资源和原因；
        目录名与声明的 name 不同 -> 一条 error，declaration 仍是解析出的声明
    """
    result = _Validation()
    loaded = _load_package(result, fileobj)
    if loaded is None:
        return result
    package, data = loaded
    declaration_file = package.path_of(SKILL_DECLARATION_FILE_NAME)
    skill_file = package.path_of(SKILL_FILE_NAME)

    # 提交时用覆盖值替换声明的顶层字段，再校验声明字段
    overridden: Tuple[str, ...] = ()
    if overrides is not None:
        data = {**data, **overrides}
        overridden = tuple(overrides)
    try:
        result.declaration = declaration = parse_declaration(data)
    except SkillDeclarationError as err:
        result.errors += [_to_message(item, declaration_file, overridden) for item in err.items]
        return result

    # 目录名等于声明的 name，更新时还要等于当前 Skill 的 name；只能调用当前网关，且所有步骤用同一个环境
    result.errors += _check_names(package, declaration.name, skill_name, declaration_file)
    result.errors += _check_gateway_rules(declaration, gateway, declaration_file)
    if result.errors:
        return result

    # 按当前发布的资源定义校验编排
    provider = provider or ReleasedResourceProvider()
    validation = validate_declaration(declaration, provider)
    result.warnings += [ValidationMessage(declaration_file, None, text) for text in validation.warnings]
    result.errors += _validation_errors(validation, declaration_file)
    if result.errors:
        return result

    # 按声明渲染 SKILL.md 正文
    rendered = render_skill_body(declaration, provider)
    result.warnings += [ValidationMessage(skill_file, None, text) for text in rendered.warnings]

    result.body = rendered.body
    return result


def _load_package(result: _Validation, fileobj: IO[bytes]) -> Optional[Tuple[SkillPackage, Dict[str, Any]]]:
    """读包、解析声明 YAML；有 error 时写进 result 并返回 None

    包里有不导入的文件时加一条 warning，最多列出 _IGNORED_FILES_DISPLAY_LIMIT 个。

    例如：合规的包 -> (包, 声明 dict)；YAML 缩进错误 -> None，带一条 error；
    包里另有 SKILL.md -> 多一条 warning「只导入 declaration.yaml，以下文件不导入：release-check/SKILL.md」
    """
    try:
        package = read_skill_package(fileobj)
    except SkillArchiveError as err:
        result.errors = err.errors
        return None
    declaration_file = package.path_of(SKILL_DECLARATION_FILE_NAME)
    if package.ignored:
        files = "、".join(package.path_of(path) for path in package.ignored[:_IGNORED_FILES_DISPLAY_LIMIT])
        if len(package.ignored) > _IGNORED_FILES_DISPLAY_LIMIT:
            files = _("{files} 等 {count} 个文件").format(files=files, count=len(package.ignored))
        result.warnings.append(
            ValidationMessage(None, None, _("只导入 declaration.yaml，以下文件不导入：{files}").format(files=files))
        )

    try:
        data = load_declaration_yaml(package.declaration)
    except SkillDeclarationError as err:
        result.errors += [_to_message(item, declaration_file) for item in err.items]
        return None
    return package, data


def _validation_errors(validation: ValidationResult, declaration_file: str) -> List[ValidationMessage]:
    """声明和资源交叉校验的 error：有资源不可编排时只报这些资源（见 _missing_resource_error），否则报校验返回的其余 error

    例如：引用的资源未发布 -> 一条「…不可编排：当前发布版本中没有资源 …」；全部通过 -> []
    """
    if validation.missing_resources:
        return [
            ValidationMessage(declaration_file, None, _missing_resource_error(item))
            for item in validation.missing_resources
        ]
    return [ValidationMessage(declaration_file, None, text) for text in validation.errors]


def _missing_resource_error(item: MissingResource) -> str:
    """不可编排资源的 error 文案：只缺请求参数或响应定义时，提示在网关补上或在声明里补写；
    未发布、未启用、已禁用、不是普通资源等原因补写解决不了，只给原因

    例如：
        当前发布版本中没有资源 x -> 「demo.x（环境 prod）不可编排：当前发布版本中没有资源 x」
        响应未定义字段 -> 「demo.x（环境 prod）不可编排：OpenAPI schema 的响应未定义字段；请在网关补充…，或在声明…中补写」
    """
    if item.supplementable:
        message = _(
            "{gateway}.{resource}（环境 {stage}）不可编排：{reason}；"
            "请在网关补充请求参数和响应定义后重新发布，或在声明 orchestration.resources 中补写"
        )
    else:
        message = _("{gateway}.{resource}（环境 {stage}）不可编排：{reason}")
    return message.format(gateway=item.gateway, resource=item.resource, stage=item.stage, reason=item.reason)


def _check_names(
    package: SkillPackage, name: str, skill_name: Optional[str], declaration_file: str
) -> List[ValidationMessage]:
    """顶层目录名等于声明的 name；更新侧滑传了 skill_name 时声明的 name 还要等于它

    例如：目录 release-check、声明 name release-check -> []；
    更新 g_demo_release-check 却传了 name 为 other 的包 -> 一条 error
    """
    errors = []
    if name != package.root:
        errors.append(
            ValidationMessage(
                declaration_file,
                "name",
                _("顶层目录名 {root} 与声明的 name {name} 不一致").format(root=package.root, name=name),
            )
        )
    if skill_name is not None and name != skill_name:
        errors.append(
            ValidationMessage(
                declaration_file,
                "name",
                _("包里的 name {name} 与要更新的 Skill {skill_name} 不一致").format(name=name, skill_name=skill_name),
            )
        )
    return errors


def _to_message(error: DeclarationFieldError, file: str, overridden: Tuple[str, ...] = ()) -> ValidationMessage:
    """声明的一条错误 -> ValidationMessage；顶层字段被覆盖时 file 为空，错误归到覆盖值的字段

    例如：
        loc ("version",)，overridden 含 version -> ValidationMessage(None, "version", ...)
        loc ("orchestration", "steps", 0, "id") -> ValidationMessage("demo/declaration.yaml", "orchestration.steps[0].id", ...)
        YAML 解析失败，loc 为空 -> ValidationMessage("demo/declaration.yaml", None, "YAML 解析失败：...")
    """
    top_level = error.loc[0] if error.loc else None
    return ValidationMessage(None if top_level in overridden else file, error.field, error.message)


def _check_gateway_rules(declaration: SkillDeclaration, gateway: Gateway, file: str) -> List[ValidationMessage]:
    """网关 Skill 只能调用当前网关的接口，所有步骤用同一个环境

    例如：当前网关 demo，步骤用 demo/a@prod、demo/b@prod -> []；
    有一步用 bk-sops/x@prod -> 一条 error；一步 prod、一步 test -> 一条 error
    """
    errors = []
    for index, step in enumerate(declaration.orchestration.steps):
        if step.gateway != gateway.name:
            errors.append(
                ValidationMessage(
                    file,
                    f"orchestration.steps[{index}].uses",
                    _("不支持跨网关调用：当前网关为 {gateway}，配置中为网关 {step_gateway}（{uses}）").format(
                        gateway=gateway.name, step_gateway=step.gateway, uses=step.uses
                    ),
                )
            )
    stages = sorted({step.stage for step in declaration.orchestration.steps})
    if len(stages) > 1:
        errors.append(
            ValidationMessage(
                file,
                "orchestration.steps",
                _("所有步骤应使用同一个环境，但配置中使用了多个环境：{stages}").format(stages=", ".join(stages)),
            )
        )
    return errors


def _package_info(declaration: SkillDeclaration) -> Dict[str, Any]:
    """包里的基本信息、版本、changelog、环境和接口，给预检预填

    例如：两步都调 demo 的 prod -> {"name": ..., "stage": "prod", "apis": [{"gateway_name": "demo", ...}, ...]}
    """
    steps = declaration.orchestration.steps
    apis: List[Dict[str, str]] = []
    for step in steps:
        api = {"gateway_name": step.gateway, "resource_name": step.resource}
        if api not in apis:
            apis.append(api)
    return {
        "name": declaration.name,
        "display_name": declaration.display_name,
        "display_name_en": declaration.display_name_en,
        "description": declaration.description,
        "tags": declaration.tags,
        "version": declaration.version,
        "changelog": declaration.changelog_data(),
        "stage": steps[0].stage if steps else None,
        "apis": apis,
    }


def _basic_info_diffs(declaration: SkillDeclaration, metadata: SkillMetadata) -> List[str]:
    """包里和线上不同的基本信息字段；标签按规范化后的集合比较

    例如：包里描述改了、标签多了一个 -> ["description", "tags"]；英文名都没填 -> 不算差异
    """
    current = {
        "display_name": metadata.display_name,
        "display_name_en": metadata.display_name_en or None,
        "description": metadata.description,
        "tags": sorted(tag.name for tag in metadata.tags.all()),
    }
    uploaded = {
        "display_name": declaration.display_name,
        "display_name_en": declaration.display_name_en or None,
        "description": declaration.description,
        "tags": sorted(normalize_tag_name(tag) for tag in declaration.tags),
    }
    return [key for key in current if current[key] != uploaded[key]]
