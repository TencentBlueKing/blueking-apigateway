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
"""按网关上传预检的规则校验网关 Skill 声明。

用法：
    uv run scripts/validate.py <name>/declaration.yaml --resources <资源定义文件或目录> [...] [--gateway <网关名>]

资源定义是 bk-cli 读到的资源详情（每个资源一个 JSON 文件），或「资源版本」页导出的 OpenAPI 文件。
输出和页面预检同样的 error、warning；有 error 时退出码为 1，资源定义读不出时为 2。
"""

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from generator.local_check import check_declaration, load_resource_definitions  # noqa: E402
from generator.sources import ResourceSourceError  # noqa: E402

TEMPLATE_DIR = SKILL_ROOT / "assets" / "templates"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="校验网关 Skill 声明，规则同网关上传预检")
    parser.add_argument("declaration", type=Path, help="<name>/declaration.yaml")
    parser.add_argument(
        "--resources",
        type=Path,
        nargs="+",
        required=True,
        help="资源定义：bk-cli 读到的资源详情 JSON，或资源版本导出的 OpenAPI 文件；可以是目录",
    )
    parser.add_argument("--gateway", help="要上传到的网关名，默认取第一个步骤的网关")
    return parser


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
    print(f"{len(result.errors)} error(s), {len(result.warnings)} warning(s)")
    return 1 if result.errors else 0


if __name__ == "__main__":
    sys.exit(main())
