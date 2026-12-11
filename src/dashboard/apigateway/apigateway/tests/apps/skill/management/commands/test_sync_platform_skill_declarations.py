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
import json
import shutil
from io import StringIO

import pytest
import yaml
from django.core.management import call_command

from apigateway.apps.skill.management.commands.sync_platform_skill_declarations import get_edition_gateway_names
from apigateway.apps.skill.models import SkillMetadata, SkillVersionRelation
from apigateway.biz.skill import SKILL_DECLARATIONS_DIR
from apigateway.tests.biz.skill.conftest import (
    DECLARATIONS_DIR,
    FIXTURES_DIR,
    release_fixture_gateway,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def te_edition(settings):
    """fixture 资源和声明用的是内部名 jobv3-cloud"""
    settings.EDITION = "te"


def _call(*args) -> str:
    out = StringIO()
    call_command("sync_platform_skill_declarations", *args, stdout=out, no_color=True)
    return out.getvalue()


@pytest.fixture
def declarations_dir(tmp_path):
    directory = tmp_path / "declarations"
    directory.mkdir()
    source = DECLARATIONS_DIR / "job-plan-run-and-log.yaml"
    shutil.copy(source, directory)
    missing = copy.deepcopy(yaml.safe_load(source.read_text(encoding="utf-8")))
    missing["name"] = "job-plan-missing"
    missing["orchestration"]["steps"][0]["uses"] = "jobv3-cloud/not_released@prod"
    (directory / "job-plan-missing.yaml").write_text(
        yaml.safe_dump(missing, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    (directory / "broken.yaml").write_text("name: [\n", encoding="utf-8")
    return directory


@pytest.fixture
def published_resources():
    resources_data = json.loads((FIXTURES_DIR / "resources.json").read_text(encoding="utf-8"))
    release_fixture_gateway(resources_data, "jobv3-cloud")


class TestSyncPlatformSkillDeclarationsCommand:
    def test_sync(self, declarations_dir, published_resources):
        output = _call("--dir", str(declarations_dir))

        lines = output.splitlines()
        assert lines[0].startswith("[跳过] broken: ")
        assert lines[1].startswith("[跳过] job-plan-missing: ")
        assert lines[2] == "[新建] job-plan-run-and-log"
        assert "total 3: 新建 1, 跳过 2" in output
        assert "changed metadata ids" not in output
        assert SkillMetadata.objects.filter(name="job-plan-run-and-log").exists()

    def test_dry_run_and_name(self, declarations_dir, published_resources):
        output = _call(
            "--dir",
            str(declarations_dir),
            "--name",
            "job-plan-run-and-log",
            "--dry-run",
        )

        assert output.splitlines() == [
            "[新建] job-plan-run-and-log",
            "total 1: 新建 1",
            "Dry run: no changes made.",
        ]
        assert not SkillMetadata.objects.exists()

    def test_dry_run_does_not_overwrite(self, declarations_dir, published_resources):
        _call("--dir", str(declarations_dir), "--name", "job-plan-run-and-log")
        path = declarations_dir / "job-plan-run-and-log.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        original = data["display_name"]
        data["display_name"] = "不会写入"
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

        output = _call("--dir", str(declarations_dir), "--name", "job-plan-run-and-log", "--dry-run")

        assert output.splitlines() == [
            "[发布] job-plan-run-and-log",
            "total 1: 发布 1",
            "Dry run: no changes made.",
        ]
        metadata = SkillMetadata.objects.get(name="job-plan-run-and-log")
        assert metadata.display_name == original
        assert metadata.versions.count() == 1

    def test_empty_dir(self, tmp_path):
        missing = tmp_path / "missing"
        assert _call("--dir", str(tmp_path)) == f"No skill declarations found in {tmp_path}, skip.\n"
        assert _call("--dir", str(missing)) == f"No skill declarations found in {missing}, skip.\n"

    def test_default_dir(self):
        """默认目录：没有已发布资源时声明全部跳过，不写库"""
        names = sorted(path.stem for path in SKILL_DECLARATIONS_DIR.glob("*.yaml"))
        assert names == [
            "bcs-workload-pod",
            "bkdata-dataquery-sync",
            "bkflow-batch-states-detail",
            "bkflow-create-track",
            "bkflow-operate-track",
            "bkiam-direct-auth",
            "costops-gpu-usage",
            "devops-app-build-list-status-detail",
            "devops-app-build-variables",
            "devops-build-artifact-download",
            "devops-build-list-detail-log",
            "devops-build-log-download",
            "devops-codecc-defect-metrics",
            "devops-codecc-gongfeng-defect",
            "devops-codecc-task-repos",
            "devops-pipeline-app-build-detail",
            "devops-pipeline-build-artifact-url",
            "devops-pipeline-recent-builds",
            "devops-v3-build-list-status-detail",
            "gse-proc-operate",
            "iam-group-belong-auth",
            "iam-policy-query-by-actions",
            "itsm4-ticket-list-detail",
            "job-plan-run-and-log",
            "job-plan-status-batch-log",
            "job-script-status-log",
            "job-transfer-status-log",
            "job-v4-status-object-log",
            "monitor-promql-strategy-alert",
            "nodeman-install-track",
            "oncall-incident-post-note",
            "paasv3-deploy-track",
            "sops-create-and-start",
            "sops-create-start-track",
            "sops-node-job-log",
            "sops-task-diagnose",
            "sops-task-list-and-status",
            "sops-task-list-batch-status",
            "sops-task-operate",
            "sops-template-recent-tasks",
        ]

        output = _call()

        lines = [line.split(": ", 1)[0] for line in output.splitlines() if line.startswith("[")]
        assert lines == [f"[跳过] {name}" for name in names]
        assert "total 40: 跳过 40" in output
        assert not SkillMetadata.objects.exists()

    def test_name_not_found(self, declarations_dir):
        output = _call("--dir", str(declarations_dir), "--name", "missing-skill")

        assert output == f"No skill declaration named missing-skill in {declarations_dir}.\n"

    def test_ee_localizes_gateway_name(self, settings, declarations_dir):
        settings.EDITION = "ee"
        resources_data = json.loads((FIXTURES_DIR / "resources.json").read_text(encoding="utf-8"))
        resources_data["resources"] = [
            {**item, "gateway": "bk-job"} if item["gateway"] == "jobv3-cloud" else item
            for item in resources_data["resources"]
        ]
        release_fixture_gateway(resources_data, "bk-job")

        output = _call("--dir", str(declarations_dir), "--name", "job-plan-run-and-log")

        assert output.splitlines()[0] == "[新建] job-plan-run-and-log"
        metadata = SkillMetadata.objects.get(name="job-plan-run-and-log")
        relations = SkillVersionRelation.objects.filter(metadata=metadata)
        assert set(relations.values_list("gateway_name", flat=True)) == {"bk-job"}


@pytest.mark.parametrize(
    "edition, expected",
    [
        ("te", {"jobv3-cloud": "jobv3-cloud", "bk-job": "jobv3-cloud", "bkaidev": "bkaidev", "bk-aidev": "bkaidev"}),
        ("ee", {"jobv3-cloud": "bk-job", "bk-job": "bk-job", "bkaidev": "bk-aidev", "bk-aidev": "bk-aidev"}),
    ],
)
def test_get_edition_gateway_names(edition, expected):
    names = get_edition_gateway_names(edition)

    assert {name: names[name] for name in expected} == expected
    assert names["paasv3"] == names["bkpaas3"] == ("paasv3" if edition == "te" else "bkpaas3")
