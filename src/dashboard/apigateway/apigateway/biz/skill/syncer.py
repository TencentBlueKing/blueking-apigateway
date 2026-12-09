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
"""内置 Skill 注入：data/skill/declarations/*.yaml（声明型）和 data/skill/bundles/<name>/（目录型）-> 数据库

分两步：check_* 只读库和仓库文件，得出每个 Skill 能否写入及待写入的内容；save_platform_skills 把能写入的写库。
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from django.conf import settings
from django.utils.translation import gettext as _

from apigateway.apps.skill.constants import SkillTypeEnum
from apigateway.apps.skill.models import SkillMetadata

from .bundle import SkillBundleError, load_skill_bundle
from .constants import SKILL_BUNDLE_MANIFEST_FILE_NAME, SkillSyncStatusEnum
from .declaration import SkillDeclaration, SkillDeclarationError, parse_declaration
from .renderer import render_skill_body
from .resource_loader import ReleasedResourceProvider
from .validator import validate_declaration
from .writer import (
    SkillVersionContent,
    SkillVersionExistsError,
    SkillVersionNotNewerError,
    build_declaration_content,
    check_version,
    save_skill_version_content,
)

if TYPE_CHECKING:
    from .resource_loader import ResourceProvider

logger = logging.getLogger(__name__)

DECLARATION_FILE_PATTERN = "*.yaml"


@dataclass
class SkillSyncResult:
    name: str
    status: str
    reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    metadata_id: Optional[int] = None
    # 检查通过、待写库的版本内容；跳过时为 None
    content: Optional[SkillVersionContent] = None


def check_platform_declarations(
    declarations_dir: Path,
    name: Optional[str] = None,
    gateway_names: Optional[Dict[str, str]] = None,
) -> List[SkillSyncResult]:
    """逐条检查目录下的声明文件，不写库；name 按文件名（不含扩展名，与声明的 name 相同）只处理一条

    gateway_names：声明中的网关名 -> 当前版本的网关名，不在其中的网关名保持不变

    例如：目录下 5 个声明返回 5 条结果，能写入的 status 为预计的 created/released 且带 content；
    name="job-plan-run-and-log" 时只处理 job-plan-run-and-log.yaml
    """
    paths = sorted(Path(declarations_dir).glob(DECLARATION_FILE_PATTERN))
    if name:
        paths = [path for path in paths if path.stem == name]

    provider = ReleasedResourceProvider()
    return [check_platform_declaration(path, provider, gateway_names) for path in paths]


def check_platform_declaration(
    path: Path,
    provider: ResourceProvider,
    gateway_names: Optional[Dict[str, str]] = None,
) -> SkillSyncResult:
    """检查一个声明文件并返回结果；任何异常都只记进本条结果，不影响其他声明，也不让部署失败

    例如：声明引用的资源在环境里未发布 -> status 为 skipped，reasons 写明哪个资源不可编排、原因是什么
    """
    result = SkillSyncResult(name=path.stem, status=SkillSyncStatusEnum.SKIPPED.value)
    try:
        _check_declaration(path, provider, gateway_names or {}, result)
    except Exception as err:  # pylint: disable=broad-except
        logger.exception("check platform skill %s failed", path)
        _mark_failed(result, err)
        return result
    _log_skipped(result)
    return result


def check_platform_bundles(bundles_dir: Path, name: Optional[str] = None) -> List[SkillSyncResult]:
    """逐个检查 bundles_dir 下带 skill.yaml 的子目录，不写库；name 按目录名只处理一个

    例如：bundles/ 下只有 bk-apigateway-skill-creator -> 返回 1 条结果
    """
    paths = sorted(path.parent for path in Path(bundles_dir).glob(f"*/{SKILL_BUNDLE_MANIFEST_FILE_NAME}"))
    if name:
        paths = [path for path in paths if path.name == name]
    return [check_platform_bundle(path) for path in paths]


def check_platform_bundle(path: Path) -> SkillSyncResult:
    """检查一个目录型 Skill 并返回结果；规则同 check_platform_declaration，异常只记进本条结果

    例如：缺少 SKILL.md -> status 为 skipped，reasons 为「缺少 SKILL.md」；
    版本号没变、文件变了 -> status 为 released，content 为目录里的新文件
    """
    result = SkillSyncResult(name=path.name, status=SkillSyncStatusEnum.SKIPPED.value)
    try:
        _check_bundle(path, result)
    except Exception as err:  # pylint: disable=broad-except
        logger.exception("check platform skill bundle %s failed", path)
        _mark_failed(result, err)
        return result
    _log_skipped(result)
    return result


def save_platform_skills(results: List[SkillSyncResult]) -> None:
    """把检查通过（带 content）的结果逐条写库，按实际写入更新 status 和 metadata_id；跳过的结果不动

    每条在自己的事务里写，失败只记进本条结果，不影响其他 Skill，也不让部署失败。

    例如：检查时预计 created，写库时版本已被别处写入 -> 事务内版本检查不通过，status 改为 skipped，reasons 写明原因
    """
    for result in results:
        if result.content is None:
            continue
        try:
            saved = save_skill_version_content(
                result.content,
                skill_type=SkillTypeEnum.PLATFORM.value,
                gateway=None,
                operator=settings.GATEWAY_DEFAULT_CREATOR,
                overwrite_existing=True,
            )
        except Exception as err:  # pylint: disable=broad-except
            logger.exception("save platform skill %s failed", result.name)
            _mark_failed(result, err)
            continue
        result.status = SkillSyncStatusEnum.CREATED.value if saved.created else SkillSyncStatusEnum.RELEASED.value
        result.metadata_id = saved.metadata.id


def _mark_failed(result: SkillSyncResult, err: Exception) -> None:
    """异常记进本条结果：status 改为 skipped，不再写库

    例如：RuntimeError("boom") -> reasons 追加「RuntimeError: boom」，content 清空
    """
    result.status = SkillSyncStatusEnum.SKIPPED.value
    result.content = None
    result.reasons.append(f"{type(err).__name__}: {err}")


def _log_skipped(result: SkillSyncResult) -> None:
    """跳过时记日志：版本已存在但不是当前版本时带 metadata_id，记为信息；其余跳过记为警告"""
    if result.status == SkillSyncStatusEnum.SKIPPED.value:
        level = logging.INFO if result.metadata_id else logging.WARNING
        logger.log(level, "skip platform skill %s: %s", result.name, "; ".join(result.reasons))


def _localize_gateway_names(declaration: SkillDeclaration, names: Dict[str, str]) -> None:
    """内外版名字不同的网关，换成当前版本的网关名；就地修改 steps[].uses、tags 和 orchestration.resources 的键，
    补写的键与 uses 保持一致

    例如：names 为 {"bk-job": "jobv3-cloud"} 时，uses "bk-job/execute_job_plan@prod" 改为
    "jobv3-cloud/execute_job_plan@prod"，resources 的同名键一并改写，标签 "bk-job" 改为 "jobv3-cloud"
    """
    orchestration = declaration.orchestration
    for step in orchestration.steps:
        step.uses = _localize_uses(step.uses, names)
    # 没写 resources 时不赋值，避免存库的编排里多出 resources: {}
    if orchestration.resources:
        orchestration.resources = {_localize_uses(uses, names): item for uses, item in orchestration.resources.items()}
    declaration.tags = [names.get(tag, tag) for tag in declaration.tags]


def _localize_uses(uses: str, names: Dict[str, str]) -> str:
    """把 `<网关>/<资源>@<环境>` 里的网关名按 names 换成当前版本的网关名，不在 names 里的原样保留

    例如：names 为 {"bk-job": "jobv3-cloud"} 时，"bk-job/execute_job_plan@prod" -> "jobv3-cloud/execute_job_plan@prod"
    """
    gateway, rest = uses.split("/", 1)
    return f"{names.get(gateway, gateway)}/{rest}"


def _check_declaration(
    path: Path,
    provider: ResourceProvider,
    gateway_names: Dict[str, str],
    result: SkillSyncResult,
) -> None:
    """解析、校验并渲染一条声明，把状态、原因和待写入的内容写进 result；任一步不通过时停在这一步

    例如：
        没有这个 Skill -> status 为 created，content 有值
        版本与当前版本相同 -> status 为 released（覆盖当前版本），content 有值
        版本已存在但不是当前版本 -> status 为 skipped，result.metadata_id 有值
    """
    try:
        declaration = parse_declaration(path.read_text(encoding="utf-8"))
    except SkillDeclarationError as err:
        result.reasons += err.errors
        return
    result.name = declaration.name
    if path.stem != declaration.name:
        result.reasons.append(
            _("文件名 {file_name} 与声明的 name {name} 不一致").format(file_name=path.stem, name=declaration.name)
        )
        return
    _localize_gateway_names(declaration, gateway_names)

    # 先判断一次，不能写入的版本不必校验和渲染；写库时在事务内按同一规则再判断
    writable, metadata = _precheck_version(declaration.name, declaration.version, result)
    if not writable:
        return

    validation = validate_declaration(declaration, provider)
    result.warnings += validation.warnings
    if validation.missing_resources:
        result.reasons += [
            _("{gateway}.{resource}（环境 {stage}）不可编排：{reason}").format(
                gateway=item.gateway, resource=item.resource, stage=item.stage, reason=item.reason
            )
            for item in validation.missing_resources
        ]
        return
    if validation.errors:
        result.reasons += validation.errors
        return

    rendered = render_skill_body(declaration, provider)
    result.warnings += rendered.warnings
    _set_writable(result, build_declaration_content(declaration, rendered.body), metadata)


def _check_bundle(path: Path, result: SkillSyncResult) -> None:
    """读取一个目录型 Skill，把状态、原因和待写入的内容写进 result；目录不合规或版本不能写入时停下

    例如：缺少 SKILL.md -> 停在读取，status 保持 skipped；版本与当前版本相同 -> status 为 released，content 有值
    """
    try:
        content = load_skill_bundle(path)
    except SkillBundleError as err:
        result.reasons += err.errors
        return
    writable, metadata = _precheck_version(content.basic_info.name, content.basic_info.version, result)
    if not writable:
        return
    _set_writable(result, content, metadata)


def _set_writable(result: SkillSyncResult, content: SkillVersionContent, metadata: Optional[SkillMetadata]) -> None:
    """检查通过：记下待写入的内容，status 为预计的写库结果

    例如：metadata 为 None -> created；已有 metadata -> released
    """
    result.content = content
    result.status = SkillSyncStatusEnum.RELEASED.value if metadata else SkillSyncStatusEnum.CREATED.value


def _precheck_version(name: str, version: str, result: SkillSyncResult) -> Tuple[bool, Optional[SkillMetadata]]:
    """写库前按 check_version 判断一次版本能否写入，返回 (能否写入, 已有的 metadata)；不能写入时原因写进 result

    例如：没有这个 Skill -> (True, None)；版本与当前版本相同 -> (True, metadata)；
    版本已存在但不是当前版本 -> (False, metadata)，result.metadata_id 有值
    """
    metadata = SkillMetadata.objects.filter(type=SkillTypeEnum.PLATFORM.value, gateway__isnull=True, name=name).first()
    if metadata is None:
        return True, None
    try:
        check_version(metadata, version, overwrite_existing=True)
    except SkillVersionExistsError:
        result.reasons.append(_("版本 {version} 已存在").format(version=version))
        result.metadata_id = metadata.id
        return False, metadata
    except SkillVersionNotNewerError as err:
        result.reasons.append(str(err))
        return False, metadata
    return True, metadata
