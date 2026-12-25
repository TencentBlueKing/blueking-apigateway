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

from apigateway.biz.skill.resource_loader import (
    MergedSchema,
    merge_supplement,
)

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
