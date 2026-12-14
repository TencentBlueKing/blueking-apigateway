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
import datetime

import pytest
import yaml
from django.utils.translation import override

from apigateway.biz.skill.constants import SKILL_STEPS_MAX_COUNT
from apigateway.biz.skill.declaration import (
    SkillDeclarationError,
    load_declaration_yaml,
    normalize_tag_name,
    parse_declaration,
)
from apigateway.tests.biz.skill.conftest import DECLARATIONS_DIR, GOLDEN_NAMES
from apigateway.tests.utils.testing import require_value

pytestmark = pytest.mark.no_meta_schema


def _errors(data: dict) -> list:
    with pytest.raises(SkillDeclarationError) as exc_info:
        parse_declaration(data)
    return exc_info.value.errors


class TestParseDeclaration:
    @pytest.mark.parametrize("name", GOLDEN_NAMES)
    def test_golden_declarations(self, name):
        declaration = parse_declaration((DECLARATIONS_DIR / f"{name}.yaml").read_text(encoding="utf-8"))

        assert declaration.name == name
        assert declaration.normalized_tags

    def test_yaml_text_and_dict(self, job_plan_data):
        from_text = parse_declaration(yaml.safe_dump(job_plan_data, allow_unicode=True))
        from_dict = parse_declaration(job_plan_data)

        assert from_text == from_dict

    @pytest.mark.parametrize("text", ["", "- a\n- b\n", "name: [\n"])
    def test_not_a_mapping(self, text):
        errors = _errors(text)

        assert errors
        assert all("\n" not in error for error in errors)

    @pytest.mark.parametrize(
        "text, message",
        [
            ("a: &x [1, 2]\nb: *x\n", "锚点和别名"),
            ("- 1\n", "声明应为键值对"),
            ("name: [\n", "YAML 解析失败"),
            ("date: 2026-99-99\n", "YAML 解析失败"),
            ("date: 2026-02-30 10:00:00\n", "YAML 解析失败"),
            ("a: " + "1" * 5000 + "\n", "YAML 解析失败"),
            ("extra: " + "[" * 600 + "]" * 600 + "\n", "YAML 解析失败"),
        ],
    )
    def test_load_yaml_errors_have_no_field(self, text, message):
        with pytest.raises(SkillDeclarationError) as exc_info:
            load_declaration_yaml(text)

        [item] = exc_info.value.items
        assert item.loc == ()
        assert item.field is None
        assert message in item.message
        assert str(item) == item.message

    def test_load_yaml(self):
        assert load_declaration_yaml("name: demo\n") == {"name": "demo"}

    def test_field_error_keeps_loc(self, job_plan_data):
        job_plan_data["orchestration"]["steps"][0]["if"] = "x"

        with pytest.raises(SkillDeclarationError) as exc_info:
            parse_declaration(job_plan_data)

        [item] = exc_info.value.items
        assert item.loc == ("orchestration", "steps", 0, "if")
        assert item.field == "orchestration.steps[0].if"
        assert exc_info.value.errors == ["orchestration.steps[0].if: 未知字段"]

    def test_orchestration_data_keeps_unset_fields_out(self, job_plan_data):
        data = parse_declaration(job_plan_data).orchestration_data()

        assert data["outputs"]["job_instance_id"]["value"] == "${{ steps.run-plan.outputs.data.job_instance_id }}"
        # global_var_list 没写 default，不能导出成 default: null
        assert "default" not in data["inputs"]["global_var_list"]
        assert data["inputs"]["job_plan_id"]["type"] == "integer"
        assert data["outputs"]["failed_host_logs"]["type"] == "array<object>"
        # with 按原键名导出
        assert data["steps"][1]["with"]["return_ip_result"] is True
        assert data == job_plan_data["orchestration"]

    def test_has_default(self, job_plan_data):
        orchestration = parse_declaration(job_plan_data).orchestration

        assert require_value(orchestration.get_input("bk_scope_type")).has_default
        assert not require_value(orchestration.get_input("global_var_list")).has_default
        assert orchestration.is_omittable_input_ref("${{ inputs.global_var_list }}")
        assert not orchestration.is_omittable_input_ref("${{ inputs.bk_scope_id }}")
        assert not orchestration.is_omittable_input_ref("inputs.global_var_list")

    def test_step_target(self, job_plan_data):
        step = parse_declaration(job_plan_data).orchestration.steps[0]

        assert step.key == ("jobv3-cloud", "prod", "execute_job_plan")
        assert (step.gateway, step.stage, step.resource) == step.key


class TestTopLevelRules:
    @pytest.mark.parametrize(
        "field, value",
        [
            ("name", "Bad_Name"),
            ("name", "a" * 65),
            ("name", "job-plan-run-and-log\n"),
            ("display_name", ""),
            ("display_name", "   "),
            ("display_name", "x" * 65),
            ("display_name", "执行\n作业方案"),
            ("display_name", "执行\r作业方案"),
            ("display_name_en", "   "),
            ("display_name_en", "x" * 65),
            ("display_name_en", "Run\nJob"),
            ("description", ""),
            ("version", "1.0"),
            ("version", 1.0),
            ("version", "1.0.0\n"),
            ("version", "v1.0.0"),
            ("version", "01.0.0"),
            ("version", "1.0.0.0"),
            ("version", "1.0.0-rc1"),
            ("version", "1.0.0+build"),
            ("version", "1١.0.0"),
            ("tags", []),
            ("tags", ["JOB", " job "]),
            ("tags", ["x" * 65]),
            ("tags", [f"tag-{index}" for index in range(11)]),
        ],
    )
    def test_invalid_field(self, job_plan_data, field, value):
        job_plan_data[field] = value

        errors = _errors(job_plan_data)

        assert any(error.startswith(f"{field}") for error in errors), errors

    @pytest.mark.parametrize("field", ["featured", "categories"])
    def test_unknown_field(self, job_plan_data, field):
        job_plan_data[field] = True

        assert _errors(job_plan_data)

    def test_tags_normalized(self, job_plan_data):
        job_plan_data["tags"] = [" JOB ", "写操作"]

        assert parse_declaration(job_plan_data).normalized_tags == ["job", "写操作"]
        assert normalize_tag_name("  Job ") == "job"

    def test_changelog_data(self, job_plan_data):
        declaration = parse_declaration(job_plan_data)

        # YAML 里不加引号的日期会被解析成 date，统一转成文本；版本号取声明的 version
        assert declaration.changelog_data() == {
            "version": "1.0.0",
            "date": "2026-11-11 11:00:00",
            "content": "首个官方版本：execute_job_plan → get_job_instance_status → batch_get_job_instance_ip_log。",
        }

    @pytest.mark.parametrize(
        "changelog, message",
        [
            (None, "缺少必填字段"),
            ("首个版本", "应为对象"),
            ([{"date": "2026-11-11", "content": "x"}], "应为对象"),
        ],
    )
    def test_invalid_changelog(self, job_plan_data, changelog, message):
        if changelog is None:
            job_plan_data.pop("changelog")
        else:
            job_plan_data["changelog"] = changelog

        assert _errors(job_plan_data) == [f"changelog: {message}"]

    def test_changelog_has_no_version(self, job_plan_data):
        job_plan_data["changelog"]["version"] = "1.0.0"

        assert _errors(job_plan_data) == ["changelog.version: 未知字段"]

    @pytest.mark.parametrize(
        "field, value",
        [
            ("date", "2026/11/11"),
            ("date", "2026-02-30"),
            ("date", "20261111"),
            ("date", 20261111),
            ("date", "2026-11-11 10:30"),
            ("date", "2026-11-11 25:00:00"),
            ("date", "2026-11-11T10:30:00+08:00"),
            ("date", datetime.datetime(2026, 11, 11, 10, 30, tzinfo=datetime.timezone.utc)),
            ("date", datetime.datetime(2026, 11, 11, 10, 30, 0, 500)),
            ("content", " "),
        ],
    )
    def test_invalid_changelog_field(self, job_plan_data, field, value):
        job_plan_data["changelog"][field] = value

        errors = _errors(job_plan_data)

        assert any(error.startswith(f"changelog.{field}") for error in errors), errors

    @pytest.mark.parametrize(
        "date_yaml, expected",
        [
            ("2026-11-11", "2026-11-11"),
            ("'2026-11-11'", "2026-11-11"),
            ("2026-11-11 10:30:05", "2026-11-11 10:30:05"),
            ("2026-11-11T10:30:05", "2026-11-11 10:30:05"),
            ("'2026-11-11T10:30:05'", "2026-11-11 10:30:05"),
        ],
    )
    def test_changelog_date_with_time(self, job_plan_data, date_yaml, expected):
        job_plan_data["changelog"]["date"] = yaml.safe_load(f"date: {date_yaml}")["date"]

        assert parse_declaration(job_plan_data).changelog.date == expected

    def test_changelog_fields_required(self, job_plan_data):
        job_plan_data["changelog"] = {}

        assert _errors(job_plan_data) == ["changelog.date: 缺少必填字段", "changelog.content: 缺少必填字段"]

    def test_display_name_en_null(self, job_plan_data):
        job_plan_data["display_name_en"] = None

        assert parse_declaration(job_plan_data).display_name_en is None

    def test_display_name_strips_and_allows_punctuation(self, job_plan_data):
        job_plan_data["display_name"] = "  作业_方案（生产）/日志 𠀀\n"
        job_plan_data["display_name_en"] = "  Run_Job (prod)\n"

        declaration = parse_declaration(job_plan_data)

        assert declaration.display_name == "作业_方案（生产）/日志 𠀀"
        assert declaration.display_name_en == "Run_Job (prod)"


class TestOrchestrationRules:
    def test_step_id_trailing_newline(self, job_plan_data):
        job_plan_data["orchestration"]["steps"][0]["id"] = "run-plan\n"

        assert _errors(job_plan_data)

    def test_duplicate_step_id(self, job_plan_data):
        steps = job_plan_data["orchestration"]["steps"]
        steps[1]["id"] = steps[0]["id"]

        errors = _errors(job_plan_data)

        assert any("步骤 id 重复：run-plan" in error for error in errors), errors

    def test_step_count_at_limit(self, job_plan_data):
        step = job_plan_data["orchestration"]["steps"][0]
        job_plan_data["orchestration"]["steps"] = [
            {**copy.deepcopy(step), "id": f"step-{index}"} for index in range(SKILL_STEPS_MAX_COUNT)
        ]

        parse_declaration(job_plan_data)

    def test_step_count_over_limit(self, job_plan_data):
        """超过上限时只报步骤数，不再逐步校验"""
        job_plan_data["orchestration"]["steps"] = [{}] * (SKILL_STEPS_MAX_COUNT + 1)

        errors = _errors(job_plan_data)

        assert errors == [f"orchestration.steps: 步骤不能超过 {SKILL_STEPS_MAX_COUNT} 个"]

    @pytest.mark.parametrize("field", ["id", "uses", "description"])
    def test_step_required_field(self, job_plan_data, field):
        job_plan_data["orchestration"]["steps"][0].pop(field)

        errors = _errors(job_plan_data)

        assert f"orchestration.steps[0].{field}: 缺少必填字段" in errors

    @pytest.mark.parametrize("field", ["name", "description"])
    def test_step_text_not_empty(self, job_plan_data, field):
        job_plan_data["orchestration"]["steps"][2][field] = " "

        errors = _errors(job_plan_data)

        assert any(error.startswith(f"orchestration.steps[2].{field}") for error in errors), errors

    def test_name_with_optional(self, job_plan_data):
        step = job_plan_data["orchestration"]["steps"][1]
        for field in ("name", "with"):
            step.pop(field, None)

        parsed = parse_declaration(job_plan_data).orchestration.steps[1]

        assert (parsed.name, parsed.with_) == (None, {})

    @pytest.mark.parametrize(
        "uses",
        [
            "jobv3-cloud/execute_job_plan",
            "jobv3-cloud@prod",
            "jobv3-cloud/execute_job_plan@prod/x",
            "../../etc/execute_job_plan@prod",
            "Job/execute_job_plan@prod",
            "jobv3-cloud/get-task@prod",
            "jobv3-cloud/execute_job_plan@../prod",
        ],
    )
    def test_invalid_uses(self, job_plan_data, uses):
        job_plan_data["orchestration"]["steps"][0]["uses"] = uses

        errors = _errors(job_plan_data)

        assert any(error.startswith("orchestration.steps[0].uses") for error in errors), errors

    @pytest.mark.parametrize(
        "value",
        [
            "${{ inputs.job_plan_id }} ",
            "id-${{ inputs.job_plan_id }}",
            "${{ inputs.a }}${{ inputs.b }}",
            "${{ env.JOB_PLAN_ID }}",
            "${{ steps.run-plan.data.job_instance_id }}",
            "${{ steps.run-plan.outputs. }}",
            "${{ inputs.作业 }}",
            {"id": "${{ inputs.job_plan_id }}"},
            ["${{ inputs.job_plan_id }}"],
        ],
    )
    def test_invalid_ref(self, job_plan_data, value):
        job_plan_data["orchestration"]["steps"][0]["with"]["job_plan_id"] = value

        errors = _errors(job_plan_data)

        assert any(error.startswith("orchestration.steps[0].with.job_plan_id") for error in errors), errors

    @pytest.mark.parametrize("value", [1, "inputs.job_plan_id", {"value": 1}, [1, 2], None, "${ip_list}"])
    def test_literal_value(self, job_plan_data, value):
        job_plan_data["orchestration"]["steps"][0]["with"]["job_plan_id"] = value
        job_plan_data["orchestration"]["inputs"].pop("job_plan_id")

        step = parse_declaration(job_plan_data).orchestration.steps[0]

        assert step.with_["job_plan_id"] == value

    @pytest.mark.parametrize("value", [1, "data.job_instance_id", "x ${{ inputs.bk_scope_id }}"])
    def test_output_must_be_ref(self, job_plan_data, value):
        job_plan_data["orchestration"]["outputs"]["job_instance_id"]["value"] = value

        errors = _errors(job_plan_data)

        assert any(error.startswith("orchestration.outputs.job_instance_id.value") for error in errors), errors

    @pytest.mark.parametrize("name", ["1st", "业务", "a.b"])
    def test_invalid_input_name(self, job_plan_data, name):
        job_plan_data["orchestration"]["inputs"][name] = copy.deepcopy(
            job_plan_data["orchestration"]["inputs"]["bk_scope_id"]
        )

        errors = _errors(job_plan_data)

        assert any("输入名不合规" in error for error in errors), errors

    def test_inputs_must_be_mapping(self, job_plan_data):
        job_plan_data["orchestration"]["inputs"] = [{"name": "bk_scope_id"}]

        errors = _errors(job_plan_data)

        assert errors == ["orchestration.inputs: 应为对象"]

    def test_outputs_not_empty(self, job_plan_data):
        job_plan_data["orchestration"]["outputs"] = {}

        errors = _errors(job_plan_data)

        assert errors == ["orchestration.outputs: 至少需要一个，写用户最终需要的结果"]

    @pytest.mark.parametrize("section, name", [("inputs", "bk_scope_id"), ("outputs", "job_instance_id")])
    def test_type_required(self, job_plan_data, section, name):
        job_plan_data["orchestration"][section][name].pop("type")

        errors = _errors(job_plan_data)

        assert errors == [f"orchestration.{section}.{name}.type: 缺少必填字段"]

    @pytest.mark.parametrize(
        "type_text",
        [
            "",
            "str",
            "Integer",
            "array<>",
            "array<str>",
            "string|",
            "string|string",
            "list<string>",
            "array<object",
            "array|array<string>",
            "integer|string>",
            1,
        ],
    )
    def test_invalid_type(self, job_plan_data, type_text):
        job_plan_data["orchestration"]["outputs"]["job_instance_id"]["type"] = type_text

        errors = _errors(job_plan_data)

        assert len(errors) == 1
        assert errors[0].startswith("orchestration.outputs.job_instance_id.type: "), errors

    @pytest.mark.parametrize(
        "type_text",
        [
            "integer|null",
            "array",
            "array<array<string>>",
            "number",
            "object",
            "array<object>|null",
            "array<integer|string>",
        ],
    )
    def test_valid_output_type(self, job_plan_data, type_text):
        job_plan_data["orchestration"]["outputs"]["job_instance_id"]["type"] = type_text

        assert parse_declaration(job_plan_data).orchestration.outputs["job_instance_id"].type == type_text

    @pytest.mark.parametrize(
        "name, field, value",
        [
            ("job_plan_id", "example", "1024"),
            ("job_plan_id", "example", True),
            ("job_plan_id", "example", 1024.5),
            ("bk_scope_id", "example", 2),
            ("bk_scope_type", "default", None),
            ("global_var_list", "example", {"name": "version"}),
            ("global_var_list", "example", [{"name": "version"}, "x"]),
        ],
    )
    def test_value_not_match_type(self, job_plan_data, name, field, value):
        item = job_plan_data["orchestration"]["inputs"][name]
        item[field] = value

        errors = _errors(job_plan_data)

        assert errors == [f"orchestration.inputs.{name}: {field} 与类型 {item['type']} 不符"]

    @pytest.mark.parametrize(
        "type_text, example",
        [
            ("integer|null", None),
            ("number", 1),
            ("array", [1, "a"]),
            ("array<integer>", []),
            ("object", {}),
            ("array<integer>|null", None),
        ],
    )
    def test_value_match_type(self, job_plan_data, type_text, example):
        item = job_plan_data["orchestration"]["inputs"]["job_plan_id"]
        item.update(type=type_text, example=example)

        assert (
            require_value(parse_declaration(job_plan_data).orchestration.get_input("job_plan_id")).example == example
        )

    def test_input_description_optional(self, job_plan_data):
        assert "description" not in job_plan_data["orchestration"]["inputs"]["bk_scope_id"]

        assert require_value(parse_declaration(job_plan_data).orchestration.get_input("bk_scope_id")).description == ""

    def test_input_must_be_bound(self, job_plan_data):
        job_plan_data["orchestration"]["inputs"]["unused"] = {"type": "integer", "required": False, "example": 1}

        errors = _errors(job_plan_data)

        assert errors == ["orchestration: 输入没有绑定到任何步骤的 with，类型无从校验、说明无从取得：unused"]

    def test_guide_fields_required(self, job_plan_data):
        job_plan_data["orchestration"]["guide"]["example"] = ""

        assert _errors(job_plan_data)

    @pytest.mark.parametrize("field", ["if", "calls", "params", "poll", "for_each", "reads", "run", "env"])
    def test_unknown_step_field(self, job_plan_data, field):
        job_plan_data["orchestration"]["steps"][0][field] = 1

        errors = _errors(job_plan_data)

        assert errors == [f"orchestration.steps[0].{field}: 未知字段"]

    def test_errors_translated(self, job_plan_data):
        job_plan_data["orchestration"]["steps"][0]["if"] = 1
        job_plan_data["version"] = "v1"

        with override("en"):
            errors = _errors(job_plan_data)

        assert errors == [
            "version: version should be major.minor.patch (e.g. 1.0.0), got: v1",
            "orchestration.steps[0].if: unknown field",
        ]


RUN_PLAN_USES = "jobv3-cloud/execute_job_plan@prod"
RESPONSES = {"200": {"content": {"application/json": {"schema": {"type": "object"}}}}}


class TestResourceSupplement:
    def test_valid(self, job_plan_data):
        job_plan_data["orchestration"]["resources"] = {
            RUN_PLAN_USES: {
                "parameters": [{"name": "X-Trace", "in": "header", "schema": {"type": "string"}, "description": "x"}],
                "requestBody": {"content": {"application/json": {"schema": {"type": "array"}}}},
                # YAML 里不加引号的状态码是整数键
                "responses": {200: RESPONSES["200"]},
            }
        }

        orchestration = parse_declaration(job_plan_data).orchestration

        assert orchestration.get_supplement(RUN_PLAN_USES) == {
            "parameters": [{"name": "X-Trace", "in": "header", "schema": {"type": "string"}, "description": "x"}],
            "requestBody": {"content": {"application/json": {"schema": {"type": "array"}}}},
            "responses": RESPONSES,
        }
        assert orchestration.get_supplement("jobv3-cloud/get_job_instance_status@prod") is None

    def test_only_written_parts_exported(self, job_plan_data):
        job_plan_data["orchestration"]["resources"] = {RUN_PLAN_USES: {"parameters": []}}

        declaration = parse_declaration(job_plan_data)

        assert declaration.orchestration.get_supplement(RUN_PLAN_USES) == {"parameters": []}
        assert declaration.orchestration_data()["resources"] == {RUN_PLAN_USES: {"parameters": []}}

    def test_not_written_not_exported(self, job_plan_data):
        assert "resources" not in parse_declaration(job_plan_data).orchestration_data()

    @pytest.mark.parametrize(
        "supplement, expected",
        [
            (
                {"parameters": [{"name": "x", "in": "body", "schema": {}}]},
                f"orchestration.resources.{RUN_PLAN_USES}.parameters: "
                "parameters[0] 的 in 应为 path, query, header 之一，请求体写在 requestBody",
            ),
            (
                {"parameters": [{"name": "x", "in": "query"}]},
                f"orchestration.resources.{RUN_PLAN_USES}.parameters: parameters[0] 缺少 schema 或 schema 不是对象",
            ),
            (
                {"parameters": [{"in": "query", "schema": {}}]},
                f"orchestration.resources.{RUN_PLAN_USES}.parameters: parameters[0] 缺少 name",
            ),
            (
                {
                    "parameters": [
                        {"name": "a", "in": "query", "schema": {}},
                        {"name": "a", "in": "header", "schema": {}},
                        {"name": "a", "in": "query", "schema": {"type": "string"}},
                    ]
                },
                f"orchestration.resources.{RUN_PLAN_USES}.parameters: parameters[2] 重复：a（query）前面已经写过",
            ),
            (
                {"requestBody": {"required": True}},
                f"orchestration.resources.{RUN_PLAN_USES}.requestBody: requestBody 缺少 content",
            ),
            (
                {"requestBody": {}},
                f"orchestration.resources.{RUN_PLAN_USES}.requestBody: requestBody 缺少 content",
            ),
            (
                {"requestBody": {"content": {}}},
                f"orchestration.resources.{RUN_PLAN_USES}.requestBody: requestBody 缺少 content",
            ),
            (
                {"responses": []},
                f"orchestration.resources.{RUN_PLAN_USES}.responses: 应为对象",
            ),
            (
                {},
                f"orchestration.resources.{RUN_PLAN_USES}: 至少写 parameters、requestBody、responses 中的一项",
            ),
            (
                {"x-extra": 1},
                f"orchestration.resources.{RUN_PLAN_USES}.x-extra: 未知字段",
            ),
        ],
    )
    def test_invalid_structure(self, job_plan_data, supplement, expected):
        job_plan_data["orchestration"]["resources"] = {RUN_PLAN_USES: supplement}

        assert _errors(job_plan_data) == [expected]

    @pytest.mark.parametrize(
        "supplement, expected",
        [
            (
                {"requestBody": {"content": {"application/json": {"schema": "invalid"}}}},
                "requestBody: requestBody.content.application/json.schema 应为对象",
            ),
            (
                {"requestBody": {"content": {"application/json": "object"}}},
                "requestBody: requestBody.content.application/json 应为对象",
            ),
            (
                {"requestBody": {"content": {"application/json": {"schema": True}}}},
                "requestBody: requestBody.content.application/json.schema 应为对象",
            ),
            (
                {"requestBody": {"description": 1, "content": {"application/json": {}}}},
                "requestBody: requestBody.description 应为字符串",
            ),
            (
                {"requestBody": {"content": {"application/json": {"schema": {"properties": {"id": "integer"}}}}}},
                "requestBody: requestBody.content.application/json.schema.properties.id 应为对象",
            ),
            (
                {"responses": {"200": {"content": "application/json"}}},
                "responses: responses.200.content 应为对象",
            ),
            (
                {"responses": {"200": {"content": {"application/json": {"schema": {"properties": []}}}}}},
                "responses: responses.200.content.application/json.schema.properties 应为对象",
            ),
            (
                {"responses": {"200": {"content": {"application/json": {"schema": {"items": [{}]}}}}}},
                "responses: responses.200.content.application/json.schema.items 应为对象",
            ),
            (
                {"parameters": [{"name": "ids", "in": "query", "schema": {"type": "array", "items": {"type": 1}}}]},
                "parameters: parameters[0].schema.items.type 应为字符串或字符串数组",
            ),
            (
                {"parameters": [{"name": "x", "in": "query", "schema": {"required": "id"}}]},
                "parameters: parameters[0].schema.required 应为字符串数组",
            ),
            (
                {"parameters": [{"name": "x", "in": "query", "schema": {}, "description": ["说明"]}]},
                "parameters: parameters[0].description 应为字符串",
            ),
        ],
    )
    def test_invalid_inner_structure(self, job_plan_data, supplement, expected):
        """转换参数和响应字段时读取的内部结构不对，报带补写内位置的字段错误，不留到读取资源时抛异常"""
        job_plan_data["orchestration"]["resources"] = {RUN_PLAN_USES: supplement}

        assert _errors(job_plan_data) == [f"orchestration.resources.{RUN_PLAN_USES}.{expected}"]

    def test_valid_inner_structure(self, job_plan_data):
        schema = {
            "type": ["array", "null"],
            "items": {"type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}}},
        }
        job_plan_data["orchestration"]["resources"] = {
            RUN_PLAN_USES: {
                "requestBody": {"required": True, "content": {"application/json; charset=utf-8": {"schema": schema}}},
                "responses": {"200": {"content": {"application/octet-stream": {}}}, "204": {"description": "无内容"}},
            }
        }

        supplement = parse_declaration(job_plan_data).orchestration.get_supplement(RUN_PLAN_USES)
        assert supplement is not None
        assert supplement["requestBody"] == {
            "required": True,
            "content": {"application/json; charset=utf-8": {"schema": schema}},
        }

    def test_invalid_key(self, job_plan_data):
        job_plan_data["orchestration"]["resources"] = {"jobv3-cloud/execute_job_plan": {"responses": RESPONSES}}

        assert _errors(job_plan_data) == [
            "orchestration.resources: 应为 <网关>/<资源>@<环境>，当前为：jobv3-cloud/execute_job_plan"
        ]

    def test_key_not_used_by_steps(self, job_plan_data):
        job_plan_data["orchestration"]["resources"] = {"jobv3-cloud/get_job_detail@prod": {"responses": RESPONSES}}

        assert _errors(job_plan_data) == [
            "orchestration: resources 里的资源没有被任何步骤使用：jobv3-cloud/get_job_detail@prod"
        ]
