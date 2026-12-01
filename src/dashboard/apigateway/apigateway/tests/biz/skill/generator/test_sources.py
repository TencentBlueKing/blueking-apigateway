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

from apigateway.biz.skill.generator.resource import ResourceMeta
from apigateway.biz.skill.generator.sources import ResourceSourceError, parse_open_api_detail, parse_openapi_document

SCHEMA = {"parameters": [{"name": "id", "in": "query", "schema": {"type": "integer"}}]}

DETAIL = {
    "id": 1,
    "name": "get_task",
    "kind": "standard",
    "description": "查询任务",
    "method": "GET",
    "path": "/tasks/",
    "is_public": True,
    "schema": SCHEMA,
    "auth_config": {
        "user_verified_required": True,
        "app_verified_required": True,
        "resource_perm_required": False,
        "oauth2_public_client_enabled": True,
        "oauth2_personal_client_enabled": False,
    },
}

DETAIL_META = ResourceMeta(
    name="get_task",
    method="GET",
    path="/tasks/",
    description="查询任务",
    verified_app_required=True,
    verified_user_required=True,
    resource_perm_required=False,
    oauth2_public_client_enabled=True,
)


class TestParseOpenApiDetail:
    @pytest.mark.parametrize(
        "payload",
        [
            {"data": DETAIL},
            {"ok": True, "status": 200, "data": {"data": DETAIL}},
            {
                "status_code": 200,
                "request_id": "r",
                "trace_id": "t",
                "x_request_id": "x",
                "response_body": {"data": DETAIL},
            },
        ],
    )
    def test_unwrap(self, payload):
        meta, schema = parse_open_api_detail(payload)

        assert meta == DETAIL_META
        assert schema == SCHEMA
        assert schema is not SCHEMA

    def test_null_description(self):
        meta, _ = parse_open_api_detail({"data": {**DETAIL, "description": None}})

        assert meta.description == ""

    @pytest.mark.parametrize(
        "payload, message",
        [
            ({"ok": False, "status": 404, "data": {"error": {"message": "资源【x】不存在"}}}, "资源【x】不存在"),
            (
                {
                    "ok": False,
                    "status": 403,
                    "data": {"code": 1640301, "data": None, "message": "App has no permission"},
                },
                "App has no permission",
            ),
            ({"status_code": 404, "response_body": {"error": {"message": "资源【x】不存在"}}}, "资源【x】不存在"),
            ({"error": {"code": "NOT_FOUND", "message": "资源【x】不存在"}}, "资源【x】不存在"),
        ],
    )
    def test_errors(self, payload, message):
        with pytest.raises(ResourceSourceError) as err:
            parse_open_api_detail(payload)

        assert str(err.value) == message


def _operation(name, is_public=True, app_verified=True, **extension):
    return {
        "operationId": name,
        "description": f"{name} 描述",
        "tags": ["label"],
        **SCHEMA,
        "responses": {"default": {"description": ""}},
        "x-bk-apigateway-resource": {
            "isPublic": is_public,
            "allowApplyPermission": True,
            "backend": {"name": "default"},
            "authConfig": {
                "userVerifiedRequired": False,
                "appVerifiedRequired": app_verified,
                "resourcePermissionRequired": app_verified,
                "oauth2PublicClientEnabled": False,
                "oauth2PersonalClientEnabled": False,
            },
            **extension,
        },
    }


class TestParseOpenapiDocument:
    def test_parse(self):
        document = {
            "openapi": "3.0.1",
            "paths": {
                "/tasks/": {
                    "get": _operation("list_tasks"),
                    "x-bk-apigateway-method-any": _operation(
                        "any_tasks", is_public=False, app_verified=False, kind="ai", noneSchema=True
                    ),
                },
            },
        }

        definitions = parse_openapi_document(document)

        assert sorted(definitions) == ["any_tasks", "list_tasks"]
        meta, schema = definitions["list_tasks"]
        assert meta == ResourceMeta(
            name="list_tasks",
            method="GET",
            path="/tasks/",
            description="list_tasks 描述",
            verified_app_required=True,
            verified_user_required=False,
            resource_perm_required=True,
        )
        assert schema == {**SCHEMA, "responses": {"default": {"description": ""}}}

        meta, schema = definitions["any_tasks"]
        assert (meta.method, meta.is_public, meta.kind) == ("ANY", False, "ai")
        assert (meta.verified_app_required, meta.resource_perm_required) == (False, False)
        assert schema["none_schema"] is True
