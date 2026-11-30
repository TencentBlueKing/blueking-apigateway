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
"""Skill 发版写库：内置 Skill 注入和网关 Skill 上传共用"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from django.db import transaction
from django.utils.translation import gettext as _

from apigateway.apps.skill.constants import SkillStatusEnum, SkillTypeEnum
from apigateway.apps.skill.models import SkillConfig, SkillMetadata, SkillTag, SkillVersion, SkillVersionRelation
from apigateway.utils.django import get_model_dict

from .constants import SKILL_FILE_NAME
from .generator.declaration import parse_version

if TYPE_CHECKING:
    from apigateway.core.models import Gateway

    from .generator.declaration import SkillDeclaration


class SkillVersionExistsError(Exception):
    def __init__(self, message: str, version: SkillVersion):
        super().__init__(message)
        self.version = version


class SkillVersionNotNewerError(Exception):
    pass


class SkillArchivedError(Exception):
    pass


def check_version(metadata: SkillMetadata, version: str, overwrite_existing: bool = False) -> Optional[SkillVersion]:
    """判断 version 能否写入：返回要覆盖的当前版本，写入新版本时返回 None，不能写入时抛异常

    overwrite_existing 为真且 version 与当前版本一致时覆盖当前版本；否则新版本必须不存在，
    且按 major.minor.patch 高于当前版本。低版本若成为当前版本，之后再注入更高的版本时，
    那个版本已存在但不是当前版本，会被跳过，当前版本就停在低版本上。

    例如：已有 1.0.0、1.1.0，当前版本 1.1.0 时
        "1.2.0" -> None（写入新版本）
        "1.1.0"，overwrite_existing=True -> 当前版本 1.1.0；overwrite_existing=False -> SkillVersionExistsError
        "1.0.0" -> SkillVersionExistsError
        "1.0.10" -> SkillVersionNotNewerError
    """
    current = metadata.current_version
    if overwrite_existing and current is not None and current.version == version:
        return current
    existing = (
        SkillVersion.objects.filter(metadata=metadata, version=version).defer("artifact", "orchestration").first()
    )
    if existing is not None:
        raise SkillVersionExistsError(
            _("{name} 已有版本 {version}").format(name=metadata.name, version=version), version=existing
        )
    if current and parse_version(version) <= parse_version(current.version):
        raise SkillVersionNotNewerError(
            _("{name} 的版本 {version} 不高于当前版本 {current}").format(
                name=metadata.name, version=version, current=current.version
            )
        )
    return None


def check_gateway_version(metadata: SkillMetadata, version: str, overwrite: bool = False) -> Optional[SkillVersion]:
    """网关 Skill 的版本规则：返回要覆盖的版本，写入新版本时返回 None，不能写入时抛异常

    已有的版本号带 overwrite 才能写入，可以是任意已有版本（不限线上版本）；新版本号必须大于已有的最高版本，
    不是只和线上版本比，避免切回旧版本后再传入夹在中间的版本号。

    例如：已有 1.0.0、1.2.0，线上版本切回 1.0.0 时
        "1.3.0" -> None（写入新版本）
        "1.0.0"，overwrite=True -> 版本 1.0.0；overwrite=False -> SkillVersionExistsError，带上 1.0.0 这一版
        "1.1.0" -> SkillVersionNotNewerError（不大于最高版本 1.2.0）
    """
    versions = list(SkillVersion.objects.filter(metadata=metadata).defer("artifact", "orchestration"))
    for item in versions:
        if item.version == version:
            if overwrite:
                return item
            raise SkillVersionExistsError(_("版本 {version} 已存在").format(version=version), version=item)
    latest = max((item.version for item in versions), key=parse_version, default=None)
    if latest is not None and parse_version(version) <= parse_version(latest):
        raise SkillVersionNotNewerError(
            _("版本 {version} 需大于已有的最高版本 {latest}，或与已有版本相同（覆盖）").format(
                version=version, latest=latest
            )
        )
    return None


@dataclass
class SavedSkillVersion:
    metadata: SkillMetadata
    version: SkillVersion
    created: bool
    overwritten: bool = False
    data_before: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillVersionContent:
    """一个版本要写库的内容：声明型取声明和渲染出的正文，目录型取 skill.yaml 和目录里的文件（编排为空、没有关联资源）"""

    name: str
    display_name: str
    display_name_en: Optional[str]
    description: str
    # 规范化后的标签名，见 normalize_tag_name
    tags: List[str]
    version: str
    changelog: Dict[str, Any]
    orchestration: Dict[str, Any]
    # 包内相对路径 -> 文本内容，SKILL.md 是正文（含一级标题，不含 frontmatter）
    artifact: Dict[str, str]
    # 步骤用到的 (网关名, 资源名)，写入 SkillVersionRelation
    relations: List[Tuple[str, str]] = field(default_factory=list)


def save_skill_version(
    declaration: SkillDeclaration,
    body: str,
    skill_type: str,
    gateway: Optional[Gateway],
    operator: str,
    overwrite_existing: bool = False,
) -> SavedSkillVersion:
    """声明型 Skill 发版：声明加渲染出的正文转成 SkillVersionContent，交给 save_skill_version_content

    例如：首次写入 1.0.0 -> created 为真，artifact 只有 SKILL.md，关联资源按步骤顺序去重
    """
    content = SkillVersionContent(
        name=declaration.name,
        display_name=declaration.display_name,
        display_name_en=declaration.display_name_en,
        description=declaration.description,
        tags=declaration.normalized_tags,
        version=declaration.version,
        changelog=declaration.changelog_data(),
        orchestration=declaration.orchestration_data(),
        artifact={SKILL_FILE_NAME: body},
        relations=_get_relation_pairs(declaration),
    )
    return save_skill_version_content(content, skill_type, gateway, operator, overwrite_existing)


@transaction.atomic
def save_skill_version_content(
    content: SkillVersionContent,
    skill_type: str,
    gateway: Optional[Gateway],
    operator: str,
    overwrite_existing: bool = False,
) -> SavedSkillVersion:
    """按 (type, gateway, name) 找到或新建 metadata，写入版本并设为当前版本

    内置 Skill 的 gateway 为空，唯一约束拦不住同名，同名由这里在事务内先查再建保证；
    调用方需保证同一来源的写入串行执行。能否写入、覆盖哪一版：内置 Skill 由 check_version 判断（只能覆盖当前版本），
    网关 Skill 由 check_gateway_version 判断（可以覆盖任意已有版本），已归档的网关 Skill 抛 SkillArchivedError。
    覆盖时更新那一版的 changelog、编排、文件和关联资源，不新增版本行，created_by、created_time 保持不变。
    已有 metadata 时，返回值的 data_before 是加锁后、写入前的审计快照，见 get_skill_audit_data。

    例如：
        首次写入 1.0.0 -> created 为真，新建 metadata、编排、版本和关联资源，data_before 为空
        再写入 1.1.0 -> 新增版本行并设为当前版本，download_count 等统计不变，data_before 是 1.0.0 时的 metadata
        overwrite_existing 为真时再写入 1.1.0 -> 版本行和 created_time 不变
    """
    # 锁住 metadata 行，同一 Skill 的写入在这里串行，版本规则的结论在事务内不会变
    metadata = (
        SkillMetadata.objects.select_for_update().filter(type=skill_type, gateway=gateway, name=content.name).first()
    )
    created = metadata is None
    data_before = {} if metadata is None else get_skill_audit_data(metadata)
    existing_version: Optional[SkillVersion] = None
    if metadata is None:
        metadata = SkillMetadata(type=skill_type, gateway=gateway, name=content.name, created_by=operator)
    elif skill_type == SkillTypeEnum.GATEWAY.value:
        if metadata.status == SkillStatusEnum.ARCHIVED.value:
            raise SkillArchivedError(_("Skill {name} 已归档，请先恢复").format(name=metadata.name))
        existing_version = check_gateway_version(metadata, content.version, overwrite_existing)
    else:
        existing_version = check_version(metadata, content.version, overwrite_existing)

    metadata.display_name = content.display_name
    metadata.display_name_en = content.display_name_en
    metadata.description = content.description
    metadata.updated_by = operator
    if created:
        metadata.save()
    else:
        metadata.save(update_fields=["display_name", "display_name_en", "description", "updated_by", "updated_time"])
    metadata.tags.set(get_or_create_tags(content.tags))

    _save_config(metadata, content.orchestration, operator)

    if existing_version is None:
        version = SkillVersion.objects.create(
            metadata=metadata,
            version=content.version,
            changelog=content.changelog,
            orchestration=content.orchestration,
            artifact=content.artifact,
            created_by=operator,
            updated_by=operator,
        )
    else:
        version = existing_version
        version.changelog = content.changelog
        version.orchestration = content.orchestration
        version.artifact = content.artifact
        version.updated_by = operator
        version.save(update_fields=["changelog", "orchestration", "artifact", "updated_by", "updated_time"])
        version.relations.all().delete()
    SkillVersionRelation.objects.bulk_create(
        [
            SkillVersionRelation(
                metadata=metadata, version=version, gateway_name=gateway_name, resource_name=resource_name
            )
            for gateway_name, resource_name in content.relations
        ]
    )

    metadata.current_version = version
    metadata.status = SkillStatusEnum.PUBLISHED.value
    metadata.save(update_fields=["current_version", "status", "updated_time"])
    return SavedSkillVersion(
        metadata=metadata,
        version=version,
        created=created,
        overwritten=existing_version is not None,
        data_before=data_before,
    )


def get_or_create_tags(names: List[str]) -> List[SkillTag]:
    """按名字取标签，不存在的新建；标签在所有 Skill 之间共用

    例如：["运维", "job"]，「运维」已存在 -> 复用它，新建「job」
    """
    return [SkillTag.objects.get_or_create(name=name)[0] for name in names]


def get_skill_audit_data(metadata: SkillMetadata) -> Dict[str, Any]:
    """审计记录里的 Skill 快照：metadata 的字段加上标签名；get_model_dict 不含多对多字段，只改标签时也能看出变化

    例如：带标签「只读」「job」的 Skill -> {"id": 1, "name": "release-check", ..., "tags": ["job", "只读"]}
    """
    data = get_model_dict(metadata)
    data["tags"] = sorted(tag.name for tag in metadata.tags.all())
    return data


def _save_config(metadata: SkillMetadata, orchestration: dict, operator: str) -> None:
    """写入或更新 Skill 当前的编排；每个 Skill 只有一条 SkillConfig

    例如：首次注入时新建，created_by、updated_by 都是 operator；之后发版只更新 orchestration 和 updated_by
    """
    SkillConfig.objects.update_or_create(
        metadata=metadata,
        defaults={"orchestration": orchestration, "updated_by": operator},
        create_defaults={"orchestration": orchestration, "created_by": operator, "updated_by": operator},
    )


def _get_relation_pairs(declaration: SkillDeclaration) -> List[Tuple[str, str]]:
    """步骤用到的 (网关名, 资源名)，按步骤顺序去重，写入 SkillVersionRelation 供检索

    例如：三步依次用 execute_job_plan、get_job_instance_status、get_job_instance_status ->
        [("jobv3-cloud", "execute_job_plan"), ("jobv3-cloud", "get_job_instance_status")]
    """
    pairs: List[Tuple[str, str]] = []
    for step in declaration.orchestration.steps:
        pair = (step.gateway, step.resource)
        if pair not in pairs:
            pairs.append(pair)
    return pairs
