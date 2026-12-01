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
"""Skill Creator 两种资源来源的真实输出：由已发布到数据库的 fixture 资源经网关自己的代码生成。"""

import json
from typing import Any, Callable, Dict
from unittest import mock

from ddf import G

from apigateway.core.models import Backend, Gateway, ReleasedResource, ResourceVersion
from apigateway.service.resource_version import OpenAPIExportManager
from apigateway.tests.utils.testing import get_response_json

OPEN_API_DETAIL_VIEW = "openapi.v2.open.gateway.resources.detail"


def _call_open_api_detail(
    request_factory, request_to_view: Callable, gateway_name: str, stage_name: str, resource_name: str
):
    """调开放接口「获取网关资源详情」，返回 HTTP 响应"""
    request = request_factory.get("", data={"stage_name": stage_name})
    request.gateway = Gateway.objects.get(name=gateway_name)
    request.app = mock.MagicMock(app_code="test")
    return request_to_view(
        request,
        view_name=OPEN_API_DETAIL_VIEW,
        path_params={"gateway_name": gateway_name, "resource_name": resource_name},
    )


def open_api_detail_output(
    request_factory, request_to_view: Callable, gateway_name: str, stage_name: str, resource_name: str
) -> Dict[str, Any]:
    """调开放接口「获取网关资源详情」，按 bk-cli api 的输出包一层：{"ok", "status", "data": 网关响应}"""
    response = _call_open_api_detail(request_factory, request_to_view, gateway_name, stage_name, resource_name)
    return {"ok": response.status_code == 200, "status": response.status_code, "data": get_response_json(response)}


def mcp_detail_output(
    request_factory, request_to_view: Callable, gateway_name: str, stage_name: str, resource_name: str
) -> Dict[str, Any]:
    """调开放接口「获取网关资源详情」，按 mcp-proxy 工具结果的外层包一层：
    {"status_code", "request_id", "trace_id", "x_request_id", "response_body": 网关响应}
    """
    response = _call_open_api_detail(request_factory, request_to_view, gateway_name, stage_name, resource_name)
    return {
        "status_code": response.status_code,
        "request_id": "request-id",
        "trace_id": "trace-id",
        "x_request_id": "x-request-id",
        "response_body": get_response_json(response),
    }


def export_released_openapi(gateway_name: str, file_type: str) -> str:
    """把网关当前发布的资源版本按「资源版本」页的导出逻辑导出为 OpenAPI 文本

    fixture 只写了 ReleasedResource，这里补上导出需要的 resource_version.data（后端、代理配置、是否允许申请权限）。
    """
    gateway = Gateway.objects.get(name=gateway_name)
    resource_version = ResourceVersion.objects.filter(gateway=gateway).latest("id")
    backend = Backend.objects.filter(gateway=gateway).first() or G(Backend, gateway=gateway, name="default")
    data = []
    for released in ReleasedResource.objects.filter(resource_version_id=resource_version.id).order_by("resource_id"):
        proxy_config = {"method": released.resource_method, "path": released.resource_path, "match_subpath": False}
        data.append(
            {
                **released.data,
                "allow_apply_permission": True,
                "proxy": {"backend_id": backend.id, "config": json.dumps(proxy_config)},
            }
        )
    resource_version.data = data
    resource_version.save(update_fields=["_data"])
    return OpenAPIExportManager().export_resource_version_openapi(resource_version, file_type)
