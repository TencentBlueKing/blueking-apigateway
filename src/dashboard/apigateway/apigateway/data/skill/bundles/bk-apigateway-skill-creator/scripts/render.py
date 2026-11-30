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
# /// script
# requires-python = ">=3.14"
# dependencies = ["pyyaml>=6", "pydantic>=2", "jinja2>=3"]
# ///
"""校验通过后渲染网关 Skill 的 SKILL.md，连同 references/ 输出到预览目录，用于本地自测。

用法：
    uv run scripts/render.py <name>/declaration.yaml --resources <资源定义文件或目录> [...]
        [--out <预览目录>] [--author <作者>] [--gateway <网关名>]

预览目录默认是声明所在目录旁边的 <name>-preview/，里面是 SKILL.md 和 references/，结构同网关下载的包。
上传时网关会按声明重新渲染，预览只用于自测，不要放进上传的 ZIP。
"""

import argparse
import datetime
import getpass
import shutil
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from generator.constants import SKILL_SOURCE, SKILL_TYPE_GATEWAY  # noqa: E402
from generator.frontmatter import render_frontmatter  # noqa: E402
from generator.local_check import SKILL_FILE_NAME, check_declaration, load_resource_definitions  # noqa: E402
from generator.sources import ResourceSourceError  # noqa: E402

TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"
REFERENCES_DIR = SKILL_ROOT / "assets" / "references"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="渲染网关 Skill 的 SKILL.md 到预览目录")
    parser.add_argument("declaration", type=Path, help="<name>/declaration.yaml")
    parser.add_argument(
        "--resources",
        type=Path,
        nargs="+",
        required=True,
        help="资源定义：bk-cli 读到的资源详情 JSON，或资源版本导出的 OpenAPI 文件；可以是目录",
    )
    parser.add_argument("--out", type=Path, help="预览目录，默认为声明所在目录旁边的 <name>-preview/")
    parser.add_argument("--author", help="frontmatter 的 metadata.author，默认取本机用户名")
    parser.add_argument("--gateway", help="要上传到的网关名，默认取第一个步骤的网关")
    return parser


def _default_author() -> str:
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001
        return "local"


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        definitions = load_resource_definitions(args.resources)
    except ResourceSourceError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2

    result = check_declaration(args.declaration, definitions, TEMPLATE_DIR, args.gateway)
    for message in result.errors:
        print(f"error: {message}")
    for message in result.warnings:
        print(f"warning: {message}")
    declaration = result.declaration
    if result.errors or declaration is None:
        print(f"{len(result.errors)} error(s), not rendered")
        return 1

    skill_dir = args.declaration.resolve().parent
    out = args.out or skill_dir.parent / f"{declaration.name}-preview"
    if out.resolve() == skill_dir:
        print("error: --out 不能是声明所在目录，预览文件不能进上传的 ZIP", file=sys.stderr)
        return 2
    frontmatter = render_frontmatter(
        name=declaration.name,
        description=declaration.description,
        display_name=declaration.display_name,
        display_name_en=declaration.display_name_en,
        type=SKILL_TYPE_GATEWAY,
        version=declaration.version,
        author=args.author or _default_author(),
        source=SKILL_SOURCE,
        published_at=datetime.datetime.now(datetime.timezone.utc),
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / SKILL_FILE_NAME).write_text(f"{frontmatter}\n{result.body}", encoding="utf-8")
    if REFERENCES_DIR.is_dir():
        shutil.copytree(REFERENCES_DIR, out / "references", dirs_exist_ok=True)
    print(f"rendered: {out / SKILL_FILE_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
