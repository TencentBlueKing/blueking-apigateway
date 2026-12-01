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
"""Skill Creator 本地读到的资源定义 -> (ResourceMeta, OpenAPI schema)，交给 MappingResourceProvider。

两种来源：
- 开放接口「获取网关资源详情」的返回，由 bk-cli 或蓝鲸网关-Context MCP 的 retrieve_gateway_api_details 读取：
  只有公开资源，认证取网关实际生效的值，schema 和网关上传时读到的相同。
- 「资源版本」页导出的 OpenAPI 文件（YAML 或 JSON）：含非公开资源；认证取资源配置的原值，
  没写的项按导出的默认值（用户认证、资源权限默认开启），不考虑 skip_auth_verification。
两者都不带环境是否禁用该资源，网关、环境是否启用也要以网关上传时的校验为准。
两种格式都由网关的代码生成，字段按生成方的约定直接读取；缺字段说明文件不是这两种格式，抛 KeyError。
"""

from __future__ import annotations

import copy
from typing import Any, Dict, Mapping, Tuple

from .constants import HTTP_METHOD_ANY
from .resource import ResourceMeta

ResourceDefinition = Tuple[ResourceMeta, Dict[str, Any]]

OPENAPI_METHOD_ANY_EXTENSION = "x-bk-apigateway-method-any"
OPENAPI_RESOURCE_EXTENSION = "x-bk-apigateway-resource"
# 导出时并进 operation 的 schema 键；其余键（operationId、tags、扩展字段等）不属于资源的 OpenAPI schema
_OPENAPI_SCHEMA_KEYS = ("parameters", "requestBody", "responses")


class ResourceSourceError(Exception):
    """资源定义文件读不出资源，消息是具体原因"""


def parse_open_api_detail(payload: Mapping[str, Any]) -> ResourceDefinition:
    """开放接口资源详情的返回 -> (ResourceMeta, schema)；接受 bk-cli 或 MCP 工具的完整输出，格式见 _unwrap_open_api_detail

    例如：
        {"ok": true, "data": {"data": {"name": "get_task", "method": "GET", ..., "auth_config": {...}}}}
            -> (ResourceMeta(name="get_task", ...), {"parameters": [...], "responses": {...}})
        {"ok": false, "data": {"error": {"message": "资源【x】不存在"}}} -> ResourceSourceError("资源【x】不存在")
    """
    detail = _unwrap_open_api_detail(payload)
    auth = detail["auth_config"]
    meta = ResourceMeta(
        name=detail["name"],
        method=detail["method"],
        path=detail["path"],
        # 开放接口返回的 description 可能是 null
        description=detail["description"] or "",
        is_public=detail["is_public"],
        kind=detail["kind"],
        verified_app_required=auth["app_verified_required"],
        verified_user_required=auth["user_verified_required"],
        resource_perm_required=auth["resource_perm_required"],
        oauth2_public_client_enabled=auth["oauth2_public_client_enabled"],
        oauth2_personal_client_enabled=auth["oauth2_personal_client_enabled"],
    )
    return meta, copy.deepcopy(detail["schema"])


def _unwrap_open_api_detail(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """剥掉工具输出和网关响应的外层，返回资源详情；返回的是失败结果时抛 ResourceSourceError

    三种格式：bk-cli 的 {"ok", "status", "data": 网关响应}；MCP 的 {"status_code", "request_id", ...,
    "response_body": 网关响应}；网关响应本身 {"data": 详情}（MCP raw 模式）。
    失败的网关响应：接口报错是 {"error": {"message", ...}}，网关自身报错（如没有接口权限）是 {"code", "message", ...}。

    例如：
        {"ok": true, "data": {"data": {"name": ...}}} -> {"name": ...}
        {"status_code": 200, "response_body": {"data": {"name": ...}}} -> {"name": ...}
        {"status_code": 404, "response_body": {"error": {"message": "资源【x】不存在"}}}
            -> ResourceSourceError("资源【x】不存在")
        {"ok": false, "status": 403, "data": {"code": 1640301, "message": "App has no permission ..."}}
            -> ResourceSourceError("App has no permission ...")
    """
    if "ok" in payload:
        succeeded, response = payload["ok"], payload["data"]
    elif "status_code" in payload:
        succeeded, response = 200 <= payload["status_code"] < 300, payload["response_body"]
    else:
        succeeded, response = "error" not in payload, payload

    if not succeeded:
        raise ResourceSourceError(response.get("error", response)["message"])
    return response["data"]


def parse_openapi_document(document: Mapping[str, Any]) -> Dict[str, ResourceDefinition]:
    """导出的 OpenAPI 文档 -> {资源名: (ResourceMeta, schema)}；资源名取 operationId

    导出时去掉的 none_schema 按扩展字段 noneSchema 还原；方法键 x-bk-apigateway-method-any 还原为 ANY。

    例如：paths["/tasks/{id}/"]["get"] 的 operationId 为 get_task -> {"get_task": (ResourceMeta(method="GET",
        path="/tasks/{id}/", ...), {"parameters": [...], "responses": {...}})}
    """
    return {
        operation["operationId"]: _operation_definition(path, method_key, operation)
        for path, operations in document["paths"].items()
        for method_key, operation in operations.items()
    }


def _operation_definition(path: str, method_key: str, operation: Mapping[str, Any]) -> ResourceDefinition:
    """一个 operation -> (ResourceMeta, schema)

    例如：("/tasks/", "x-bk-apigateway-method-any", {...}) -> ResourceMeta(method="ANY", path="/tasks/", ...)
    """
    extension = operation[OPENAPI_RESOURCE_EXTENSION]
    auth = extension["authConfig"]
    meta = ResourceMeta(
        name=operation["operationId"],
        method=HTTP_METHOD_ANY if method_key == OPENAPI_METHOD_ANY_EXTENSION else method_key.upper(),
        path=path,
        description=operation["description"],
        is_public=extension["isPublic"],
        # 导出只给 AI 资源写 kind
        kind=extension.get("kind", "standard"),
        verified_app_required=auth["appVerifiedRequired"],
        verified_user_required=auth["userVerifiedRequired"],
        resource_perm_required=auth["resourcePermissionRequired"],
        oauth2_public_client_enabled=auth["oauth2PublicClientEnabled"],
        oauth2_personal_client_enabled=auth["oauth2PersonalClientEnabled"],
    )
    schema = {key: copy.deepcopy(operation[key]) for key in _OPENAPI_SCHEMA_KEYS if key in operation}
    if extension.get("noneSchema"):
        schema["none_schema"] = True
    return meta, schema
