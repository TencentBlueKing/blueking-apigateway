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
import pytest
from ddf import G
from django.utils.translation import override

from apigateway.biz.skill.resource_loader import (
    MergedSchema,
    ReleasedResourceProvider,
    SkillResourceUnavailableError,
    merge_supplement,
)
from apigateway.biz.skill.schema_converter import WHOLE_BODY_PARAM, ResourceParam, ResponseField, SchemaType
from apigateway.core.constants import GatewayStatusEnum, ResourceKindEnum, StageStatusEnum
from apigateway.core.models import Stage
from apigateway.tests.biz.skill.conftest import release_resources

pytestmark = pytest.mark.django_db

T = SchemaType.from_schema

NO_REQUEST = "OpenAPI schema 未定义请求参数"
NO_RESPONSE = "OpenAPI schema 的响应未定义字段"
ANY_CONTENT_RESPONSE = "OpenAPI schema 的 2xx 响应只有 */*，无法判断返回 JSON 还是文件"

RESOURCE_AUTH = {"app_verified_required": True, "user_verified_required": True, "resource_perm_required": True}
RESOURCE = {
    "resource": "get_task_status",
    "method": "GET",
    "path": "/get_task_status/{task_id}/",
    "description": "查询任务状态",
    "auth": RESOURCE_AUTH,
}
RESPONSE_SCHEMA = {"type": "object", "properties": {"result": {"type": "boolean"}}}
PARAMETERS = [{"name": "task_id", "in": "path", "required": True, "schema": {"type": "integer"}}]
SCHEMA = {
    "parameters": PARAMETERS,
    "responses": {
        "200": {
            "description": "ok",
            "content": {"application/json": {"schema": RESPONSE_SCHEMA}},
        }
    },
}


def _assert_unavailable(gateway: str, stage: str, resource: str, reason: str) -> None:
    """资源本身不可用（不是缺定义），补写解决不了"""
    with pytest.raises(SkillResourceUnavailableError) as err:
        ReleasedResourceProvider().get_resource(gateway, stage, resource)
    assert (str(err.value), err.value.supplementable) == (reason, False)


class TestReleasedResourceProvider:
    def test_from_schema(self):
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": SCHEMA})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert (definition.data.method, definition.data.path, definition.data.description) == (
            "GET",
            "/get_task_status/{task_id}/",
            "查询任务状态",
        )
        assert (
            definition.data.verified_app_required,
            definition.data.verified_user_required,
            definition.data.resource_perm_required,
            definition.data.oauth2_public_client_enabled,
            definition.data.oauth2_personal_client_enabled,
        ) == (True, True, True, False, False)
        assert definition.params == [
            ResourceParam(name="task_id", location="path", required=True, schema={"type": "integer"})
        ]
        assert definition.responses == [ResponseField(field="result", type=T({"type": "boolean"}))]
        assert definition.response_schema == RESPONSE_SCHEMA
        assert definition.warnings == []
        assert definition.errors == []

    def test_nullable_array_response_lookup(self):
        tags = {"type": ["array", "null"], "items": {"type": "string", "enum": ["a", "b"]}}
        schema = {
            **SCHEMA,
            "responses": {"200": {"content": {"application/json": {"schema": {"properties": {"tags": tags}}}}}},
        }
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": schema})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert str(definition.response_type("tags")) == "array<string>|null"
        assert str(definition.response_type("tags[0]")) == "string"
        assert definition.has_response_field("tags[]")
        assert not definition.has_response_field("tags[].name")
        assert definition.response_schema["properties"]["tags"] == tags

    def test_no_schema(self):
        release_resources("bk-sops", "prod", [RESOURCE])

        with pytest.raises(SkillResourceUnavailableError) as err:
            ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert str(err.value) == f"{NO_REQUEST}; {NO_RESPONSE}"

    @pytest.mark.parametrize(
        "schema, reason",
        [
            pytest.param({}, f"{NO_REQUEST}; {NO_RESPONSE}", id="empty"),
            pytest.param({"none_schema": True}, NO_RESPONSE, id="no-request-params-no-response"),
            pytest.param({"parameters": PARAMETERS}, NO_RESPONSE, id="request-only"),
            pytest.param({"responses": SCHEMA["responses"]}, NO_REQUEST, id="response-only"),
            pytest.param(
                {"parameters": PARAMETERS, "responses": {"204": {"description": "ok"}}},
                NO_RESPONSE,
                id="response-without-fields",
            ),
            pytest.param(
                {
                    "parameters": PARAMETERS,
                    "responses": {
                        "200": {
                            "description": "ok",
                            "content": {
                                "*/*": {"schema": {"type": "object", "properties": {"result": {"type": "boolean"}}}}
                            },
                        }
                    },
                },
                ANY_CONTENT_RESPONSE,
                id="any-content-response",
            ),
        ],
    )
    def test_requires_request_and_response(self, schema, reason):
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": schema})

        with pytest.raises(SkillResourceUnavailableError) as err:
            ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert (str(err.value), err.value.supplementable) == (reason, True)

    def test_declared_no_request_params_with_response(self):
        schema = {"none_schema": True, "responses": SCHEMA["responses"]}
        release_resources(
            "bk-sops", "prod", [{**RESOURCE, "path": "/get_task_status/"}], schemas={"get_task_status": schema}
        )

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.params == []
        assert definition.responses == [ResponseField(field="result", type=T({"type": "boolean"}))]
        assert definition.errors == []

    def test_oauth2_clients_from_auth_config(self):
        resource = {
            **RESOURCE,
            "auth": {**RESOURCE_AUTH, "oauth2_public_client_enabled": True, "oauth2_personal_client_enabled": True},
        }
        release_resources("bk-sops", "prod", [resource], schemas={"get_task_status": SCHEMA})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.data.oauth2_public_client_enabled is True
        assert definition.data.oauth2_personal_client_enabled is True

    def test_not_public_warning(self):
        release_resources("bk-sops", "prod", [{**RESOURCE, "is_public": False}], schemas={"get_task_status": SCHEMA})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.warnings == ["bk-sops.get_task_status：资源未公开，调用方无法申请权限"]

    def test_non_json_request_body_is_error(self):
        schema = {
            "parameters": [{"name": "task_id", "in": "path", "required": True, "schema": {"type": "integer"}}],
            "requestBody": {
                "content": {
                    "multipart/form-data": {"schema": {"type": "object", "properties": {"file": {"type": "string"}}}}
                }
            },
            "responses": SCHEMA["responses"],
        }
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": schema})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.warnings == []
        assert definition.errors == [
            "bk-sops.get_task_status：请求体不是 application/json，SKILL.md 只能描述 JSON 请求体"
        ]

    def test_non_object_json_body_is_whole_body_param(self):
        body = {"type": "array", "items": {"type": "integer"}}
        schema = {**SCHEMA, "requestBody": {"required": True, "content": {"application/json": {"schema": body}}}}
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": schema})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.errors == []
        assert definition.body_required is True
        assert definition.whole_body_param == ResourceParam(
            name=WHOLE_BODY_PARAM, location="body", required=True, schema=body, whole_body=True
        )

    @pytest.mark.parametrize(
        "content",
        [
            {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
            {"text/plain": {"schema": {"type": "string"}}},
        ],
    )
    def test_file_response(self, content):
        schema = {**SCHEMA, "responses": {"200": {"description": "ok", "content": content}}}
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": schema})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert (definition.file_response, definition.responses, definition.response_schema) == (content, [], {})
        assert definition.errors == []

    @pytest.mark.parametrize("required, expected", [(True, True), (False, False), (None, False)])
    def test_body_required_independent_of_properties(self, required, expected):
        request_body = {
            "content": {"application/json": {"schema": {"type": "object", "properties": {"note": {"type": "string"}}}}}
        }
        if required is not None:
            request_body["required"] = required
        schema = {**SCHEMA, "requestBody": request_body}
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": schema})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.body_required is expected
        assert [param.required for param in definition.params if param.location == "body"] == [False]

    @pytest.mark.parametrize(
        "extra, locations",
        [
            pytest.param({"name": "task_id", "in": "query", "schema": {"type": "integer"}}, "path, query", id="query"),
            pytest.param(
                {"requestBody": {"content": {"application/json": {"schema": {"properties": {"task_id": {}}}}}}},
                "path, body",
                id="body",
            ),
        ],
    )
    def test_same_name_in_different_locations_is_error(self, extra, locations):
        schema = {**SCHEMA, **extra} if "requestBody" in extra else {**SCHEMA, "parameters": [*PARAMETERS, extra]}
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": schema})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.errors == [f"bk-sops.get_task_status：参数 task_id 同时出现在 {locations}，with 无法区分"]

    def test_any_method_is_error(self):
        release_resources("bk-sops", "prod", [{**RESOURCE, "method": "ANY"}], schemas={"get_task_status": SCHEMA})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.errors == ["bk-sops.get_task_status：方法为 ANY，SKILL.md 无法确定调用方法"]

    def test_path_placeholder_without_path_param_is_error(self):
        schema = {**SCHEMA, "parameters": [{"name": "task_id", "in": "query", "schema": {"type": "integer"}}]}
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": schema})

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status")

        assert definition.errors == ["bk-sops.get_task_status：路径中的 task_id 在资源定义中没有对应的 path 参数"]

    @pytest.mark.parametrize(
        "gateway, stage, resource, reason",
        [
            ("bk-other", "prod", "get_task_status", "网关 bk-other 不存在"),
            ("bk-sops", "test", "get_task_status", "环境 test 不存在"),
            ("bk-sops", "prod", "get_task_list", "当前发布版本中没有资源 get_task_list"),
        ],
    )
    def test_missing(self, gateway, stage, resource, reason):
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": SCHEMA})

        _assert_unavailable(gateway, stage, resource, reason)

    def test_stage_without_release(self):
        gateway = release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": SCHEMA})
        G(Stage, gateway=gateway, name="test", status=StageStatusEnum.ACTIVE.value)

        _assert_unavailable("bk-sops", "test", "get_task_status", "环境 test 未发布")

    def test_inactive_gateway(self):
        gateway = release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": SCHEMA})
        gateway.status = GatewayStatusEnum.INACTIVE.value
        gateway.save(update_fields=["status"])

        _assert_unavailable("bk-sops", "prod", "get_task_status", "网关 bk-sops 未启用")

    def test_inactive_stage(self):
        gateway = release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": SCHEMA})
        Stage.objects.filter(gateway=gateway, name="prod").update(status=StageStatusEnum.INACTIVE.value)

        _assert_unavailable("bk-sops", "prod", "get_task_status", "环境 prod 未启用")

    @pytest.mark.parametrize("kind", [ResourceKindEnum.AI.value, "unknown"])
    def test_not_standard_resource(self, kind):
        release_resources("bk-sops", "prod", [{**RESOURCE, "kind": kind}], schemas={"get_task_status": SCHEMA})

        _assert_unavailable("bk-sops", "prod", "get_task_status", f"资源类型为 {kind}，只有普通资源可以编排")

    def test_disabled_stage(self):
        release_resources(
            "bk-sops", "prod", [{**RESOURCE, "disabled_stages": ["prod"]}], schemas={"get_task_status": SCHEMA}
        )

        _assert_unavailable("bk-sops", "prod", "get_task_status", "资源在环境 prod 已禁用")

    def test_reason_translated(self):
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": SCHEMA})

        with override("en"):
            _assert_unavailable(
                "bk-sops", "prod", "get_task_list", "resource get_task_list is not in the currently released version"
            )

    def test_cached_per_stage(self, django_assert_num_queries):
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": SCHEMA})
        provider = ReleasedResourceProvider()
        provider.get_resource("bk-sops", "prod", "get_task_status")
        with pytest.raises(SkillResourceUnavailableError):
            provider.get_resource("bk-sops", "test", "get_task_status")

        with django_assert_num_queries(0):
            provider.get_resource("bk-sops", "prod", "get_task_status")
            with pytest.raises(SkillResourceUnavailableError, match="get_task_list"):
                provider.get_resource("bk-sops", "prod", "get_task_list")
            with pytest.raises(SkillResourceUnavailableError, match="环境 test 不存在"):
                provider.get_resource("bk-sops", "test", "get_task_list")

    def test_supplement_fills_missing_definitions(self):
        release_resources("bk-sops", "prod", [RESOURCE])
        supplement = {"parameters": SCHEMA["parameters"], "responses": SCHEMA["responses"]}

        definition = ReleasedResourceProvider().get_resource("bk-sops", "prod", "get_task_status", supplement)

        assert definition.params == [
            ResourceParam(name="task_id", location="path", required=True, schema={"type": "integer"})
        ]
        assert definition.responses == [ResponseField(field="result", type=T({"type": "boolean"}))]
        assert (definition.supplemented, definition.response_supplemented) == (["参数 task_id（path）", "响应"], True)
        assert definition.warnings == [
            "bk-sops.get_task_status：参数 task_id（path）、响应 来自声明补充，网关资源定义中没有"
        ]

    def test_supplemented_definitions_follow_all_rules(self):
        """补写在原始 schema 层合并，数组请求体、文件响应、非 JSON 请求体的规则照常适用"""
        release_resources(
            "bk-sops",
            "prod",
            [RESOURCE, {**RESOURCE, "resource": "upload", "method": "POST"}],
            schemas={"get_task_status": {"parameters": [TASK_ID]}, "upload": {"parameters": [TASK_ID]}},
        )
        array_body = {"type": "array", "items": {"type": "string"}}
        file_content = {"application/zip": {"schema": {"type": "string", "format": "binary"}}}
        provider = ReleasedResourceProvider()

        definition = provider.get_resource(
            "bk-sops",
            "prod",
            "get_task_status",
            {
                "requestBody": {"content": {"application/json": {"schema": array_body}}},
                "responses": {"200": {"content": file_content}},
            },
        )
        upload = provider.get_resource(
            "bk-sops",
            "prod",
            "upload",
            {
                "requestBody": {"content": {"multipart/form-data": {"schema": {"type": "object"}}}},
                "responses": RESPONSES,
            },
        )

        body_param = definition.get_param(WHOLE_BODY_PARAM)
        assert body_param is not None
        assert body_param.schema == array_body
        assert (definition.file_response, definition.response_supplemented) == (file_content, True)
        assert upload.errors == ["bk-sops.upload：请求体不是 application/json，SKILL.md 只能描述 JSON 请求体"]

    def test_supplemented_body_keeps_gateway_required(self):
        request_body = {"required": True, "content": {"application/json": {"schema": {"type": "object"}}}}
        release_resources(
            "bk-sops", "prod", [RESOURCE], schemas={"get_task_status": {**SCHEMA, "requestBody": request_body}}
        )

        definition = ReleasedResourceProvider().get_resource(
            "bk-sops", "prod", "get_task_status", {"requestBody": SUPPLEMENT_BODY}
        )

        assert definition.body_required is True
        assert [(param.name, param.required) for param in definition.params if param.location == "body"] == [
            ("name", False)
        ]

    def test_supplement_cannot_make_unreleased_resource_available(self):
        release_resources("bk-sops", "prod", [RESOURCE], schemas={"get_task_status": SCHEMA})

        with pytest.raises(SkillResourceUnavailableError, match="get_task_list"):
            ReleasedResourceProvider().get_resource(
                "bk-sops", "prod", "get_task_list", {"responses": SCHEMA["responses"]}
            )


RESPONSES = SCHEMA["responses"]
TASK_ID = {"name": "task_id", "in": "path", "required": True, "schema": {"type": "integer"}}


SUPPLEMENT_BODY = {"content": {"application/json": {"schema": {"properties": {"name": {"type": "string"}}}}}}


class TestMergeSupplement:
    def test_without_supplement(self):
        assert merge_supplement(SCHEMA, None) == MergedSchema(SCHEMA)

    def test_fill_missing(self):
        result = merge_supplement({}, {"parameters": [TASK_ID], "responses": RESPONSES})

        assert result == MergedSchema(
            schema={"parameters": [TASK_ID], "responses": RESPONSES},
            supplemented=["参数 task_id（path）", "响应"],
            response_supplemented=True,
        )

    def test_gateway_definition_wins(self):
        gateway_param = {"name": "task_id", "in": "path", "required": True, "schema": {"type": "string"}}
        body = {"content": {"application/json": {"schema": {"properties": {"note": {"type": "string"}}}}}}
        schema = {"parameters": [gateway_param], "requestBody": body, "responses": RESPONSES}
        supplement = {
            "parameters": [TASK_ID, {"name": "scope", "in": "query", "schema": {"type": "string"}}],
            "requestBody": {"content": {"application/json": {"schema": {"type": "array"}}}},
            "responses": {"200": {"content": {"text/plain": {}}}},
        }

        result = merge_supplement(schema, supplement)

        assert result.schema["parameters"] == [gateway_param, supplement["parameters"][1]]
        assert (result.schema["requestBody"], result.schema["responses"]) == (body, RESPONSES)
        assert result.supplemented == ["参数 scope（query）"]
        assert result.ignored == ["参数 task_id（path）", "请求体", "响应"]
        assert result.response_supplemented is False

    @pytest.mark.parametrize(
        "request_body",
        [
            pytest.param({"content": {"application/json": {"schema": {"type": "array"}}}}, id="whole-body"),
            pytest.param({"content": {"multipart/form-data": {"schema": {"type": "object"}}}}, id="non-json"),
        ],
    )
    def test_defined_request_body_wins(self, request_body):
        result = merge_supplement({"requestBody": request_body}, {"requestBody": SUPPLEMENT_BODY})

        assert (result.schema["requestBody"], result.ignored) == (request_body, ["请求体"])

    @pytest.mark.parametrize(
        "request_body",
        [
            pytest.param({"description": ""}, id="no-content"),
            pytest.param({"content": {"application/json": {"schema": {"type": "object"}}}}, id="object-placeholder"),
            pytest.param({"content": {"application/json": {"schema": {}}}}, id="empty-schema"),
        ],
    )
    def test_undefined_request_body_replaced(self, request_body):
        result = merge_supplement({"requestBody": request_body}, {"requestBody": SUPPLEMENT_BODY})

        assert (result.schema["requestBody"], result.supplemented) == (SUPPLEMENT_BODY, ["请求体"])

    @pytest.mark.parametrize(
        "responses",
        [
            pytest.param({"default": {"description": ""}}, id="placeholder"),
            pytest.param(
                {"default": {"description": "", "content": {"application/json": {"schema": {}}}}},
                id="default-empty-schema",
            ),
            pytest.param({"200": {"content": {"*/*": {"schema": {"type": "object"}}}}}, id="any-content"),
            pytest.param({"200": {"content": {"application/json": {"schema": {"type": "object"}}}}}, id="no-fields"),
        ],
    )
    def test_undefined_responses_replaced(self, responses):
        result = merge_supplement({"responses": responses}, {"responses": RESPONSES})

        assert (result.schema["responses"], result.supplemented) == (RESPONSES, ["响应"])
        assert result.response_supplemented is True

    def test_default_response_with_fields_is_defined(self):
        default_responses = {
            "default": {"description": "", "content": {"application/json": {"schema": RESPONSE_SCHEMA}}}
        }

        result = merge_supplement({"responses": default_responses}, {"responses": RESPONSES})

        assert (result.schema["responses"], result.ignored) == (default_responses, ["响应"])
        assert result.response_supplemented is False

    def test_file_response_with_schema_is_defined(self):
        file_responses = {"200": {"content": {"application/octet-stream": {"schema": {"format": "binary"}}}}}

        result = merge_supplement({"responses": file_responses}, {"responses": RESPONSES})

        assert (result.schema["responses"], result.ignored) == (file_responses, ["响应"])
        assert result.response_supplemented is False

    @pytest.mark.parametrize("content_type", ["text/plain", "application/xml", "application/octet-stream"])
    def test_non_json_response_without_schema_replaced(self, content_type):
        """content type 写得不准的空占位不算定义；不补写时仍按文件响应处理，见 test_file_response"""
        responses = {"200": {"description": "ok", "content": {content_type: {}}}}

        result = merge_supplement({"responses": responses}, {"responses": RESPONSES})

        assert (result.schema["responses"], result.supplemented, result.ignored) == (RESPONSES, ["响应"], [])
        assert result.response_supplemented is True

    @pytest.mark.parametrize(
        "gateway_required, supplement_required, expected, ignored",
        [
            pytest.param(True, None, True, [], id="gateway-required-kept"),
            pytest.param(True, False, True, ["请求体的 required"], id="gateway-required-wins"),
            pytest.param(False, True, False, ["请求体的 required"], id="gateway-optional-wins"),
            pytest.param(True, True, True, [], id="same"),
            pytest.param(None, True, True, [], id="gateway-unset"),
            pytest.param(None, None, None, [], id="both-unset"),
        ],
    )
    def test_replaced_request_body_keeps_gateway_required(
        self, gateway_required, supplement_required, expected, ignored
    ):
        request_body = {"content": {"application/json": {"schema": {"type": "object"}}}}
        if gateway_required is not None:
            request_body["required"] = gateway_required
        supplement_body = dict(SUPPLEMENT_BODY)
        if supplement_required is not None:
            supplement_body["required"] = supplement_required

        result = merge_supplement({"requestBody": request_body}, {"requestBody": supplement_body})

        assert result.schema["requestBody"].get("required") == expected
        assert result.schema["requestBody"]["content"] == SUPPLEMENT_BODY["content"]
        assert (result.supplemented, result.ignored) == (["请求体"], ignored)

    def test_empty_parameters_means_no_request_params(self):
        result = merge_supplement({"responses": RESPONSES}, {"parameters": []})

        assert result.schema["parameters"] == []
        assert result.supplemented == ["请求参数（无）"]

    @pytest.mark.parametrize(
        "schema",
        [
            pytest.param({"none_schema": True, "responses": RESPONSES}, id="none-schema"),
            pytest.param({"requestBody": SUPPLEMENT_BODY, "responses": RESPONSES}, id="body-only"),
        ],
    )
    def test_empty_parameters_adds_nothing_when_request_defined(self, schema):
        assert merge_supplement(schema, {"parameters": []}) == MergedSchema(schema)

    def test_none_schema_accepts_request_supplement(self):
        schema = {"none_schema": True}
        body = {"content": {"application/json": {"schema": {"type": "object"}}}}

        result = merge_supplement(schema, {"parameters": [TASK_ID], "requestBody": body, "responses": RESPONSES})

        assert result.schema == {
            "none_schema": True,
            "parameters": [TASK_ID],
            "requestBody": body,
            "responses": RESPONSES,
        }
        assert (result.supplemented, result.ignored) == (["参数 task_id（path）", "请求体", "响应"], [])

    def test_published_schema_not_modified(self):
        schema = {"parameters": [{"name": "scope", "in": "query", "schema": {"type": "string"}}]}
        supplement = {"parameters": [TASK_ID], "responses": RESPONSES}

        merged = merge_supplement(schema, supplement).schema
        merged["parameters"][1]["schema"]["type"] = "string"
        merged["responses"]["200"]["description"] = "changed"

        assert schema == {"parameters": [{"name": "scope", "in": "query", "schema": {"type": "string"}}]}
        assert (TASK_ID["schema"], RESPONSES["200"]["description"]) == ({"type": "integer"}, "ok")
