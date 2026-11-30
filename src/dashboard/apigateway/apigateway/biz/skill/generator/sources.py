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
- 开放接口「获取网关资源详情」（bk-cli retrieve_gateway_api_details）的返回：只有公开资源，
  认证取网关实际生效的值，schema 和网关上传时读到的相同。
- 「资源版本」页导出的 OpenAPI 文件（YAML 或 JSON）：含非公开资源；认证取资源配置的原值，
  没写的项按导出的默认值（用户认证、资源权限默认开启），不考虑 skip_auth_verification。
两者都不带环境是否禁用该资源，网关、环境是否启用也要以网关上传时的校验为准。
"""

from __future__ import annotations

import copy
from typing import Any, Dict, Mapping, Tuple

from .constants import HTTP_METHOD_ANY
from .i18n import gettext as _
from .resource import ResourceMeta

ResourceDefinition = Tuple[ResourceMeta, Dict[str, Any]]

OPENAPI_METHOD_ANY_EXTENSION = "x-bk-apigateway-method-any"
OPENAPI_RESOURCE_EXTENSION = "x-bk-apigateway-resource"
_OPENAPI_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace", OPENAPI_METHOD_ANY_EXTENSION)
# 导出时并进 operation 的 schema 键；其余键（operationId、tags、扩展字段等）不属于资源的 OpenAPI schema
_OPENAPI_SCHEMA_KEYS = ("parameters", "requestBody", "responses")


class ResourceSourceError(Exception):
    """资源定义文件读不出资源，消息是具体原因"""


def parse_open_api_detail(payload: Mapping[str, Any]) -> ResourceDefinition:
    """开放接口资源详情的返回 -> (ResourceMeta, schema)；接受 bk-cli 的完整输出，或其中 data.data 这一层

    例如：
        {"ok": true, "data": {"data": {"name": "get_task", "method": "GET", ..., "auth_config": {...}}}}
            -> (ResourceMeta(name="get_task", ...), {"parameters": [...], "responses": {...}})
        {"ok": false, "data": {"error": {"message": "资源【x】不存在"}}} -> ResourceSourceError("资源【x】不存在")
    """
    detail = _unwrap_open_api_detail(payload)
    auth = detail.get("auth_config") or {}
    meta = ResourceMeta(
        name=detail["name"],
        method=detail["method"],
        path=detail["path"],
        description=detail.get("description") or "",
        is_public=bool(detail.get("is_public", True)),
        kind=detail.get("kind") or "standard",
        verified_app_required=bool(auth.get("app_verified_required", True)),
        verified_user_required=bool(auth.get("user_verified_required", False)),
        resource_perm_required=bool(auth.get("resource_perm_required", False)),
        oauth2_public_client_enabled=bool(auth.get("oauth2_public_client_enabled", False)),
        oauth2_personal_client_enabled=bool(auth.get("oauth2_personal_client_enabled", False)),
    )
    return meta, copy.deepcopy(detail.get("schema") or {})


def _unwrap_open_api_detail(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """剥掉 bk-cli 输出和网关响应的外层，返回资源详情；返回的是失败结果时抛 ResourceSourceError

    例如：{"ok": true, "data": {"data": {"name": ...}}} -> {"name": ...}；{"name": ...} -> 原样
    """
    current: Any = payload
    for _level in range(3):
        if not isinstance(current, Mapping):
            break
        if current.get("ok") is False or current.get("result") is False:
            raise ResourceSourceError(_error_message(current))
        if "name" in current and "method" in current:
            return current
        current = current.get("data")
    raise ResourceSourceError(_("不是资源详情接口的返回：缺少 name、method"))


def _error_message(payload: Mapping[str, Any]) -> str:
    """失败结果里的错误信息

    例如：{"ok": false, "data": {"error": {"code": "NOT_FOUND", "message": "资源【x】不存在"}}} -> "资源【x】不存在"
    """
    data = payload.get("data")
    error = data.get("error") if isinstance(data, Mapping) else payload.get("error")
    if isinstance(error, Mapping) and error.get("message"):
        return str(error["message"])
    if payload.get("message"):
        return str(payload["message"])
    return _("接口返回失败")


def parse_openapi_document(document: Mapping[str, Any]) -> Dict[str, ResourceDefinition]:
    """导出的 OpenAPI 文档 -> {资源名: (ResourceMeta, schema)}；资源名取 operationId

    导出时去掉的 none_schema 按扩展字段 noneSchema 还原；方法键 x-bk-apigateway-method-any 还原为 ANY。

    例如：paths["/tasks/{id}/"]["get"] 的 operationId 为 get_task -> {"get_task": (ResourceMeta(method="GET",
        path="/tasks/{id}/", ...), {"parameters": [...], "responses": {...}})}；没有 paths -> ResourceSourceError
    """
    paths = document.get("paths")
    if not isinstance(paths, Mapping):
        raise ResourceSourceError(_("不是 OpenAPI 文档：缺少 paths"))
    definitions: Dict[str, ResourceDefinition] = {}
    for path, operations in paths.items():
        if not isinstance(operations, Mapping):
            continue
        for method_key, operation in operations.items():
            if method_key not in _OPENAPI_METHODS or not isinstance(operation, Mapping):
                continue
            name = operation.get("operationId")
            if not name:
                raise ResourceSourceError(
                    _("{method} {path} 没有 operationId，不是网关导出的资源版本").format(
                        method=method_key.upper(), path=path
                    )
                )
            definitions[name] = _operation_definition(str(path), method_key, operation)
    return definitions


def _operation_definition(path: str, method_key: str, operation: Mapping[str, Any]) -> ResourceDefinition:
    """一个 operation -> (ResourceMeta, schema)

    例如：("/tasks/", "x-bk-apigateway-method-any", {...}) -> ResourceMeta(method="ANY", path="/tasks/", ...)
    """
    extension = operation.get(OPENAPI_RESOURCE_EXTENSION) or {}
    auth = extension.get("authConfig") or {}
    app_verified = bool(auth.get("appVerifiedRequired", True))
    meta = ResourceMeta(
        name=str(operation["operationId"]),
        method=HTTP_METHOD_ANY if method_key == OPENAPI_METHOD_ANY_EXTENSION else method_key.upper(),
        path=path,
        description=operation.get("description") or "",
        is_public=bool(extension.get("isPublic", True)),
        kind=extension.get("kind") or "standard",
        verified_app_required=app_verified,
        verified_user_required=bool(auth.get("userVerifiedRequired", True)),
        resource_perm_required=app_verified and bool(auth.get("resourcePermissionRequired", True)),
        oauth2_public_client_enabled=bool(auth.get("oauth2PublicClientEnabled", False)),
        oauth2_personal_client_enabled=bool(auth.get("oauth2PersonalClientEnabled", False)),
    )
    schema = {key: copy.deepcopy(operation[key]) for key in _OPENAPI_SCHEMA_KEYS if key in operation}
    if extension.get("noneSchema"):
        schema["none_schema"] = True
    return meta, schema
