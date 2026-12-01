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
import yaml

from apigateway.biz.released_resource import ReleasedResourceData
from apigateway.biz.skill.constants import SKILL_TEMPLATES_DIR
from apigateway.biz.skill.generator.local_check import CheckMessage, check_declaration, load_resource_definitions
from apigateway.biz.skill.generator.sources import ResourceSourceError
from apigateway.biz.skill.resource_loader import to_resource_meta
from apigateway.tests.biz.skill.conftest import EXPECTED_DIR
from apigateway.tests.biz.skill.static_provider import fixture_resource_schema, released_resource_payload


def _detail(name, description=""):
    auth_config = {
        "user_verified_required": False,
        "app_verified_required": True,
        "resource_perm_required": True,
        "oauth2_public_client_enabled": False,
        "oauth2_personal_client_enabled": False,
    }
    detail = {
        "name": name,
        "kind": "standard",
        "description": description,
        "method": "GET",
        "path": f"/{name}/",
        "is_public": True,
        "schema": {},
        "auth_config": auth_config,
    }
    return {"ok": True, "status": 200, "data": {"data": detail}}


def _export(name):
    auth_config = {
        "userVerifiedRequired": False,
        "appVerifiedRequired": True,
        "resourcePermissionRequired": True,
        "oauth2PublicClientEnabled": False,
        "oauth2PersonalClientEnabled": False,
    }
    operation = {
        "operationId": name,
        "description": "",
        "x-bk-apigateway-resource": {"isPublic": True, "authConfig": auth_config},
    }
    return {"openapi": "3.0.1", "paths": {"/x/": {"post": operation}}}


@pytest.fixture
def definitions(resources_data):
    """jobv3-cloud 的 fixture 资源 -> {资源名: (ResourceMeta, schema)}"""
    return {
        item["resource"]: (
            to_resource_meta(ReleasedResourceData.from_data(released_resource_payload(item, index))),
            fixture_resource_schema(item),
        )
        for index, item in enumerate(resources_data["resources"], start=1)
        if item["gateway"] == "jobv3-cloud"
    }


@pytest.fixture
def write_declaration(tmp_path, job_plan_data):
    def write(data=None, root=None, text=None):
        data = data if data is not None else job_plan_data
        directory = tmp_path / (root or data["name"])
        directory.mkdir()
        path = directory / "declaration.yaml"
        path.write_text(
            text if text is not None else yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        return path

    return write


class TestLoadResourceDefinitions:
    def test_dir_and_files(self, tmp_path):
        resources = tmp_path / "resources"
        resources.mkdir()
        (resources / "b.json").write_text(json.dumps(_detail("get_task", "b")), encoding="utf-8")
        (resources / "a.yaml").write_text(yaml.safe_dump(_detail("get_task", "a")), encoding="utf-8")
        (resources / "notes.txt").write_text("ignored", encoding="utf-8")
        export = tmp_path / "export.json"
        export.write_text(json.dumps(_export("create_task")), encoding="utf-8")

        definitions = load_resource_definitions([resources, export])

        assert sorted(definitions) == ["create_task", "get_task"]
        assert definitions["get_task"][0].description == "b"
        assert definitions["create_task"][0].method == "POST"

    @pytest.mark.parametrize(
        "file_name, content, message",
        [
            (
                "other.json",
                json.dumps({"name": "get_task"}),
                "不是资源详情接口的输出，也不是资源版本导出文件：缺少字段 'data'",
            ),
            (
                "operation.json",
                json.dumps({"paths": {"/x/": {"post": {"operationId": "create_task"}}}}),
                "缺少字段 'x-bk-apigateway-resource'",
            ),
            ("bad.json", "{", "JSONDecodeError: "),
            ("bad.yaml", "a: [", "Error: "),
            (
                "failed.json",
                json.dumps({"ok": False, "data": {"error": {"message": "资源【x】不存在"}}}),
                "资源【x】不存在",
            ),
        ],
    )
    def test_errors(self, tmp_path, file_name, content, message):
        path = tmp_path / file_name
        path.write_text(content, encoding="utf-8")

        with pytest.raises(ResourceSourceError) as err:
            load_resource_definitions([path])

        assert str(err.value).startswith(f"{path}: ")
        assert message in str(err.value)

    def test_missing_file(self, tmp_path):
        with pytest.raises(ResourceSourceError) as err:
            load_resource_definitions([tmp_path / "missing.json"])

        assert str(err.value).startswith(f"{tmp_path / 'missing.json'}: FileNotFoundError")


class TestCheckDeclaration:
    def test_ok(self, write_declaration, definitions):
        result = check_declaration(write_declaration(), definitions, SKILL_TEMPLATES_DIR)

        assert result.errors == []
        assert result.warnings == []
        assert result.declaration.name == "job-plan-run-and-log"
        assert result.body == (EXPECTED_DIR / "job-plan-run-and-log.md").read_text(encoding="utf-8")

    def test_yaml_error(self, write_declaration):
        result = check_declaration(write_declaration(root="demo", text="name: [\n"), {}, SKILL_TEMPLATES_DIR)

        assert len(result.errors) == 1
        assert result.errors[0].file == "demo/declaration.yaml"

    def test_name_mismatch(self, write_declaration, definitions):
        result = check_declaration(write_declaration(root="demo"), definitions, SKILL_TEMPLATES_DIR)

        assert [str(item) for item in result.errors] == [
            "demo/declaration.yaml: name: 顶层目录名 demo 与声明的 name job-plan-run-and-log 不一致"
        ]

    def test_declaration_error(self, write_declaration, job_plan_data, definitions):
        job_plan_data["version"] = "1.0"

        result = check_declaration(write_declaration(job_plan_data), definitions, SKILL_TEMPLATES_DIR)

        assert [(item.file, item.field) for item in result.errors] == [
            ("job-plan-run-and-log/declaration.yaml", "version")
        ]

    def test_gateway_rules(self, write_declaration, definitions):
        result = check_declaration(write_declaration(), definitions, SKILL_TEMPLATES_DIR, gateway_name="bk-sops")

        assert result.errors[0] == CheckMessage(
            "job-plan-run-and-log/declaration.yaml",
            "orchestration.steps[0].uses",
            "只能调用当前网关 bk-sops 的接口：jobv3-cloud/execute_job_plan@prod",
        )
        assert result.body == ""

    def test_missing_resource(self, write_declaration, definitions):
        definitions.pop("execute_job_plan")

        result = check_declaration(write_declaration(), definitions, SKILL_TEMPLATES_DIR)

        assert [str(item) for item in result.errors] == [
            "job-plan-run-and-log/declaration.yaml: jobv3-cloud.execute_job_plan（环境 prod）不可编排："
            "资源定义中没有资源 execute_job_plan；请先发布该资源或补充请求参数和响应定义"
        ]
