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
from collections import Counter
from pathlib import Path
from typing import Dict, List

from django.conf import settings
from django.core.management.base import BaseCommand

from apigateway.biz.skill import (
    SKILL_DECLARATIONS_DIR,
    SkillSyncResult,
    SkillSyncStatusEnum,
    check_platform_declarations,
    save_platform_skills,
)

# 内外版网关名不同：(内部名, 外部名)，te 用内部名，其他版本用外部名
EDITION_GATEWAY_NAME_PAIRS = [
    ("jobv3-cloud", "bk-job"),
    ("paasv3", "bkpaas3"),
    ("bkaidev", "bk-aidev"),
]


def get_edition_gateway_names(edition: str) -> Dict[str, str]:
    """内部名、外部名 -> 当前版本的网关名"""
    return {
        name: internal if edition == "te" else external
        for internal, external in EDITION_GATEWAY_NAME_PAIRS
        for name in (internal, external)
    }


class Command(BaseCommand):
    """将内置 Skill 声明同步到数据库"""

    help = "Sync platform skills from declaration files into the database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dir",
            type=Path,
            default=SKILL_DECLARATIONS_DIR,
            help="Directory of skill declaration YAML files.",
        )
        parser.add_argument(
            "--name",
            type=str,
            default="",
            help="Only sync the declaration whose file name (without extension) equals this skill name.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate and render only, do not write to the database.",
        )

    def handle(self, *args, **options):
        declarations_dir: Path = options["dir"]
        name = options["name"]
        dry_run = options["dry_run"]

        results = check_platform_declarations(
            declarations_dir,
            name=name or None,
            gateway_names=get_edition_gateway_names(settings.EDITION),
        )
        if not results:
            if name:
                self.stdout.write(f"No skill declaration named {name} in {declarations_dir}.")
            else:
                self.stdout.write(f"No skill declarations found in {declarations_dir}, skip.")
            return

        if not dry_run:
            save_platform_skills(results)

        self._write_results(results)
        if dry_run:
            self.stdout.write(self.style.SUCCESS("Dry run: no changes made."))

    def _write_results(self, results: List[SkillSyncResult]) -> None:
        labels = dict(SkillSyncStatusEnum.get_choices())
        for result in results:
            line = f"[{labels[result.status]}] {result.name}"
            if result.reasons:
                line += ": " + "; ".join(result.reasons)
            self.stdout.write(self._style(result.status)(line))
            for warning in result.warnings:
                self.stdout.write(self.style.WARNING(f"  warning: {warning}"))

        counts = Counter(result.status for result in results)
        summary = ", ".join(f"{labels[status]} {counts[status]}" for status in labels if counts[status])
        self.stdout.write(f"total {len(results)}: {summary or 'none'}")

    def _style(self, status: str):
        if status in (SkillSyncStatusEnum.CREATED.value, SkillSyncStatusEnum.RELEASED.value):
            return self.style.SUCCESS
        return self.style.WARNING
