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

skill.yaml 是清单：基本信息、版本号、changelog 的规则同声明；include 把仓库里的文件或目录复制进包，
源路径相对 apigateway/apigateway/，只能取 SKILL_BUNDLE_INCLUDE_ROOTS 下的文件。目录里 skill.yaml 以外的文件按原路径进包。
包里只收 UTF-8 文本；SKILL.md 是手写的正文，不带 frontmatter（下载时生成），第一行是一级标题。
目录型 Skill 没有编排，不关联资源；include 的源文件变了而版本号没变时，注入按同版本覆盖，文件跟着更新。
"""

import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import AbstractSet, Dict, List, Optional

from django.utils.translation import gettext as _
from pydantic import Field, StrictStr

from .constants import (
    SKILL_BUNDLE_INCLUDE_ROOTS,
    SKILL_BUNDLE_MANIFEST_FILE_NAME,
    SKILL_FILE_NAME,
    SKILL_REFERENCE_FILE_NAMES,
    SKILL_REFERENCES_PATH,
    SKILL_SOURCE_ROOT,
)
from .generator.declaration import SkillBasicInfo, SkillDeclarationError, load_declaration_yaml, validate_model
from .package import TITLE_PREFIX
from .writer import SkillVersionContent

_SKIPPED_DIR_NAMES = frozenset({"__pycache__"})
_SKIPPED_FILE_SUFFIXES = (".pyc",)


class SkillBundleError(Exception):
    def __init__(self, errors: List[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


class SkillBundleManifest(SkillBasicInfo):
    """skill.yaml：基本信息、版本号、changelog 同声明，另有 include"""

    # 包内路径 -> 源路径（相对 SKILL_SOURCE_ROOT）；源路径是目录时整个目录复制到包内路径下
    include: Dict[StrictStr, StrictStr] = Field(default_factory=dict)


@dataclass
class SkillBundle:
    manifest: SkillBundleManifest
    # 包内相对路径 -> 文本内容，按路径排序
    files: Dict[str, str]

    def to_content(self) -> SkillVersionContent:
        """转成写库的内容：编排为空，不关联资源

        例如：bk-apigateway-skill-creator 1.0.0 -> artifact 含 SKILL.md、scripts/validate.py、scripts/generator/...
        """
        manifest = self.manifest
        return SkillVersionContent(
            name=manifest.name,
            display_name=manifest.display_name,
            display_name_en=manifest.display_name_en,
            description=manifest.description,
            tags=manifest.normalized_tags,
            version=manifest.version,
            changelog=manifest.changelog_data(),
            orchestration={},
            artifact=self.files,
        )


def load_skill_bundle(bundle_dir: Path) -> SkillBundle:
    """读一个目录型 Skill：校验清单，收集目录里的文件和 include 的文件；有任何问题时抛 SkillBundleError，列出全部问题

    例如：
        bundles/bk-apigateway-skill-creator/ -> SkillBundle，files 含 SKILL.md、assets/declaration.yaml、
            scripts/validate.py，以及 include 进来的 scripts/generator/*.py、assets/templates/SKILL.md.j2
        include 的源路径是 conf/default.py -> SkillBundleError(["include scripts/x：源路径 conf/default.py 不在 ... 下"])
        SKILL.md 以 --- 开头 -> SkillBundleError(["SKILL.md 第一行应为一级标题，不能带 frontmatter"])
    """
    manifest_path = bundle_dir / SKILL_BUNDLE_MANIFEST_FILE_NAME
    if not manifest_path.is_file():
        raise SkillBundleError([_("缺少 {file}").format(file=SKILL_BUNDLE_MANIFEST_FILE_NAME)])
    try:
        manifest = validate_model(
            SkillBundleManifest, load_declaration_yaml(manifest_path.read_text(encoding="utf-8"))
        )
    except SkillDeclarationError as err:
        raise SkillBundleError([f"{SKILL_BUNDLE_MANIFEST_FILE_NAME}: {error}" for error in err.errors]) from None
    except UnicodeDecodeError:
        raise SkillBundleError([_("{file} 不是 UTF-8 文本").format(file=SKILL_BUNDLE_MANIFEST_FILE_NAME)]) from None

    collector = _FileCollector()
    if manifest.name != bundle_dir.name:
        collector.errors.append(
            _("目录名 {dir_name} 与 skill.yaml 的 name {name} 不一致").format(
                dir_name=bundle_dir.name, name=manifest.name
            )
        )
    collector.add_dir(bundle_dir, "", skipped={SKILL_BUNDLE_MANIFEST_FILE_NAME})
    for package_path, source in manifest.include.items():
        collector.add_include(package_path, source)
    collector.errors += _check_files(collector.files)
    if collector.errors:
        raise SkillBundleError(collector.errors)
    return SkillBundle(manifest=manifest, files=dict(sorted(collector.files.items())))


class _FileCollector:
    def __init__(self):
        self.files: Dict[str, str] = {}
        self.errors: List[str] = []

    def add_include(self, package_path: str, source: str) -> None:
        """把 include 的一项加进包：源路径是文件时放到包内路径，是目录时整个目录放到包内路径下

        例如：("scripts/generator", "biz/skill/generator") -> scripts/generator/__init__.py、scripts/generator/refs.py ...
        """
        prefix = f"include {package_path}"
        if not _is_safe_relative_path(package_path):
            self.errors.append(_("{prefix}：包内路径不合法，不能是绝对路径或包含 ..").format(prefix=prefix))
            return
        source_path = self._resolve_source(source, prefix)
        if source_path is None:
            return
        if source_path.is_dir():
            self.add_dir(source_path, package_path)
        elif source_path.is_file():
            self.add_file(source_path, package_path)
        else:
            self.errors.append(_("{prefix}：源路径 {source} 不存在").format(prefix=prefix, source=source))

    def add_dir(self, directory: Path, package_prefix: str, skipped: AbstractSet[str] = frozenset()) -> None:
        """目录下的文件按相对路径加到 package_prefix 下，跳过 __pycache__、*.pyc 和 skipped 里的顶层文件

        例如：add_dir(bundles/demo, "") -> SKILL.md、scripts/validate.py；skill.yaml 在 skipped 里，不加
        """
        for root, dir_names, file_names in os.walk(directory):
            dir_names[:] = sorted(name for name in dir_names if name not in _SKIPPED_DIR_NAMES)
            root_path = Path(root)
            for name in sorted(file_names):
                path = root_path / name
                relative = path.relative_to(directory).as_posix()
                if name.endswith(_SKIPPED_FILE_SUFFIXES) or (root_path == directory and name in skipped):
                    continue
                self.add_file(path, f"{package_prefix}/{relative}" if package_prefix else relative)

    def add_file(self, path: Path, package_path: str) -> None:
        """读一个文件加到包内路径；符号链接、不是 UTF-8 文本、包内路径重复时记 error

        例如：add_file(data/skill/templates/SKILL.md.j2, "assets/templates/SKILL.md.j2")
        """
        if path.is_symlink():
            self.errors.append(_("{path}：不能是符号链接").format(path=package_path))
            return
        if package_path in self.files:
            self.errors.append(_("{path}：包内路径重复").format(path=package_path))
            return
        try:
            self.files[package_path] = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            self.errors.append(_("{path}：不是 UTF-8 文本").format(path=package_path))

    def _resolve_source(self, source: str, prefix: str) -> Optional[Path]:
        """include 的源路径 -> 绝对路径；不在 SKILL_BUNDLE_INCLUDE_ROOTS 下（含经符号链接跳出）时记 error 并返回 None

        例如："biz/skill/generator" -> <SKILL_SOURCE_ROOT>/biz/skill/generator；"conf/default.py"、"data/../conf" -> None
        """
        roots = [PurePosixPath(root) for root in SKILL_BUNDLE_INCLUDE_ROOTS]
        relative = PurePosixPath(source)
        allowed = _is_safe_relative_path(source) and any(
            relative == root or root in relative.parents for root in roots
        )
        if allowed:
            resolved = (SKILL_SOURCE_ROOT / source).resolve()
            allowed = any(resolved.is_relative_to((SKILL_SOURCE_ROOT / root).resolve()) for root in roots)
            if allowed:
                return resolved
        self.errors.append(
            _("{prefix}：源路径 {source} 不在 {roots} 下").format(
                prefix=prefix, source=source, roots="、".join(SKILL_BUNDLE_INCLUDE_ROOTS)
            )
        )
        return None


def _is_safe_relative_path(path: str) -> bool:
    """相对路径，用 / 分隔，不含空段、. 和 ..

    例如：合规 "scripts/generator"、"SKILL.md"；不合规 "/etc"、"a/../b"、"a\\b"、"a//b"
    """
    if not path or path.startswith("/") or "\\" in path:
        return False
    return all(part not in ("", ".", "..") for part in path.split("/"))


def _check_files(files: Dict[str, str]) -> List[str]:
    """SKILL.md 必须有、不带 frontmatter、第一行是一级标题；不能有和通用 references 同路径的文件

    例如：{"SKILL.md": "# 网关 Skill 创建助手\\n..."} -> []；没有 SKILL.md -> ["缺少 SKILL.md"]
    """
    errors = []
    body = files.get(SKILL_FILE_NAME)
    if body is None:
        errors.append(_("缺少 {file}").format(file=SKILL_FILE_NAME))
    elif not body.startswith(TITLE_PREFIX):
        errors.append(_("{file} 第一行应为一级标题，不能带 frontmatter").format(file=SKILL_FILE_NAME))
    reserved = {f"{SKILL_REFERENCES_PATH}/{name}" for name in SKILL_REFERENCE_FILE_NAMES}
    errors += [
        _("{path}：和通用 references 同路径").format(path=path) for path in sorted(reserved.intersection(files))
    ]
    return errors
