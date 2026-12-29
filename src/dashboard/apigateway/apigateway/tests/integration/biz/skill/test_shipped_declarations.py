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
import json

import pytest

from apigateway.biz.skill import SKILL_BUNDLES_DIR, SKILL_DECLARATIONS_DIR
from apigateway.biz.skill.constants import SKILL_BUNDLE_MANIFEST_FILE_NAME
from apigateway.biz.skill.declaration import SkillDeclaration, parse_declaration
from apigateway.biz.skill.renderer import render_skill_body
from apigateway.biz.skill.resource_loader import ReleasedResourceProvider
from apigateway.biz.skill.validator import load_resources, validate_declaration
from apigateway.tests.utils.skill import FIXTURES_DIR
from apigateway.tests.utils.skill_db import release_fixture_gateway

pytestmark = pytest.mark.django_db

SHIPPED_NAMES = sorted(path.stem for path in SKILL_DECLARATIONS_DIR.glob("*.yaml"))

# 以下资源在 te（shipped_resources.json）已有完整 OpenAPI schema，但 ee 环境尚未补齐；
# 声明中为兼容 ee 保留了补充，在 te 下会报「声明补充的这部分被忽略」。网关补齐后应一并移除。
EE_ONLY_SUPPLEMENTS = frozenset(
    {
        "bk-cmdb/open_search_business@prod",
        "bk-cmdb/open_list_biz_hosts@prod",
        "jobv3-cloud/execute_job_plan@prod",
        "paasv3/deploy_with_module@prod",
        "paasv3/get_deployment_result@prod",
        "bk-sops/get_tasks_status@prod",
    }
)


def _load_shipped(name: str) -> SkillDeclaration:
    return parse_declaration((SKILL_DECLARATIONS_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


@pytest.fixture
def shipped_resources_data() -> dict:
    """发布声明用到的资源：线上当前发布的方法、路径、认证和 OpenAPI schema，缺定义的部分照样缺着"""
    return json.loads((FIXTURES_DIR / "shipped_resources.json").read_text(encoding="utf-8"))


@pytest.fixture
def shipped_provider(shipped_resources_data):
    for gateway in sorted({item["gateway"] for item in shipped_resources_data["resources"]}):
        release_fixture_gateway(shipped_resources_data, gateway)
    return ReleasedResourceProvider()


def test_shipped_resources_match_declarations(shipped_resources_data):
    """shipped_resources.json 只收发布声明用到的资源，且一个不缺"""
    used = {step.key for name in SHIPPED_NAMES for step in _load_shipped(name).orchestration.steps}
    listed = {(item["gateway"], item["stage"], item["resource"]) for item in shipped_resources_data["resources"]}
    assert listed == used


def test_shipped_names_unique_across_sources():
    """声明型和目录型内置 Skill 写入同一个 (platform, None, name)，同名时后同步的目录型会覆盖声明型"""
    bundle_names = {path.parent.name for path in SKILL_BUNDLES_DIR.glob(f"*/{SKILL_BUNDLE_MANIFEST_FILE_NAME}")}
    assert bundle_names
    assert not set(SHIPPED_NAMES) & bundle_names


class TestShippedDeclarations:
    @pytest.mark.parametrize("name", SHIPPED_NAMES)
    def test_validate_and_render(self, shipped_provider, name):
        declaration = _load_shipped(name)
        assert declaration.name == name

        result = validate_declaration(declaration, shipped_provider)

        assert result.errors == [], result.errors
        assert result.missing_resources == []
        # 每处补写要么补上网关确实缺的定义，要么属于已知兼容 ee 的补充（在 te 下被忽略）；不能有其他 warning
        resources, _missing = load_resources(declaration.orchestration, shipped_provider)
        supplemented = {
            f"{gateway}/{resource_name}@{stage}"
            for (gateway, stage, resource_name), resource in resources.items()
            if resource and resource.supplemented
        }
        declared_supplements = set(declaration.orchestration.resources)
        ee_only = declared_supplements & EE_ONLY_SUPPLEMENTS
        assert supplemented == declared_supplements - ee_only
        assert len(result.warnings) == len(declared_supplements), result.warnings
        for warning in result.warnings:
            assert "来自声明补充" in warning or "声明补充的这部分被忽略" in warning, warning

        rendered = render_skill_body(declaration, shipped_provider)

        assert rendered.body
        assert rendered.warnings == []
