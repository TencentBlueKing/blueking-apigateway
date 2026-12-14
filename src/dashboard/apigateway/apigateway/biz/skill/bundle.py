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
"""目录型内置 Skill：data/skill/bundles/<name>/ -> 要写库的 SkillVersionContent。

skill.yaml 只有基本信息、版本号和 changelog，规则同声明；目录里 skill.yaml 以外的文件按原路径进包，都是 UTF-8 文本，
不能放在 references/ 下（下载包总会附带通用的 references/）。
SKILL.md 是手写的正文，不带 frontmatter（下载时生成），第一行是一级标题。目录型 Skill 没有编排，不关联资源。
"""

from typing import TYPE_CHECKING, Dict, List

from django.utils.translation import gettext as _

from .constants import SKILL_BUNDLE_MANIFEST_FILE_NAME, SKILL_FILE_NAME, SKILL_REFERENCES_PATH
from .declaration import SkillBasicInfo, SkillDeclarationError, load_declaration_yaml, parse_model
from .package import TITLE_PREFIX
from .writer import SkillVersionContent

if TYPE_CHECKING:
    from pathlib import Path


class SkillBundleError(Exception):
    def __init__(self, errors: List[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def load_skill_bundle(bundle_dir: Path) -> SkillVersionContent:
    """读一个目录型 Skill：校验 skill.yaml、目录名和 SKILL.md，转成写库的内容；不合规时抛 SkillBundleError，列出全部问题

    例如：
        bundles/bk-apigateway-skill-creator/ -> artifact 含 SKILL.md、assets/declaration.yaml，编排为空，不关联资源
        skill.yaml 多了 include -> SkillBundleError(["skill.yaml: include: 未知字段"])
        SKILL.md 以 --- 开头 -> SkillBundleError(["SKILL.md 第一行应为一级标题，不能带 frontmatter"])
        有 references/permissions.md -> SkillBundleError(["references/permissions.md 与下载包附带的 references/ 冲突..."])
    """
    manifest_path = bundle_dir / SKILL_BUNDLE_MANIFEST_FILE_NAME
    try:
        info = parse_model(SkillBasicInfo, load_declaration_yaml(manifest_path.read_text(encoding="utf-8")))
    except SkillDeclarationError as err:
        raise SkillBundleError([f"{SKILL_BUNDLE_MANIFEST_FILE_NAME}: {error}" for error in err.errors]) from None

    files = {
        path.relative_to(bundle_dir).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(bundle_dir.rglob("*"))
        if path.is_file() and path != manifest_path
    }
    errors = []
    if info.name != bundle_dir.name:
        errors.append(
            _("目录名 {dir_name} 与 skill.yaml 的 name {name} 不一致").format(dir_name=bundle_dir.name, name=info.name)
        )
    errors += _check_skill_md(files)
    errors += _check_reserved_paths(files)
    if errors:
        raise SkillBundleError(errors)
    return SkillVersionContent(basic_info=info, orchestration={}, artifact=files)


def _check_skill_md(files: Dict[str, str]) -> List[str]:
    """SKILL.md 必须有、不带 frontmatter、第一行是一级标题

    例如：{"SKILL.md": "# 网关 Skill 创建助手\\n..."} -> []；没有 SKILL.md -> ["缺少 SKILL.md"]
    """
    body = files.get(SKILL_FILE_NAME)
    if body is None:
        return [_("缺少 {file}").format(file=SKILL_FILE_NAME)]
    if not body.startswith(TITLE_PREFIX):
        return [_("{file} 第一行应为一级标题，不能带 frontmatter").format(file=SKILL_FILE_NAME)]
    return []


def _check_reserved_paths(files: Dict[str, str]) -> List[str]:
    """不能有 references/ 下的文件：下载包总会附带通用的 references/，同名文件会在 zip 里重复

    例如：{"assets/references/context-mcp.md": "..."} -> []；
        {"references/how-to-call-apis.md": "..."} -> ["references/how-to-call-apis.md 与下载包附带的 references/ 冲突..."]
    """
    prefix = f"{SKILL_REFERENCES_PATH}/"
    return [
        _("{path} 与下载包附带的 {dir}/ 冲突，请放到 assets/{dir}/").format(path=path, dir=SKILL_REFERENCES_PATH)
        for path in files
        if path.startswith(prefix)
    ]
