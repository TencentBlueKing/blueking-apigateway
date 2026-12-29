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
import re
from dataclasses import dataclass, field
from string import Formatter
from typing import Any, Dict, Optional
from urllib.parse import quote, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext as _
from requests.structures import CaseInsensitiveDict

from apigateway.common.constants import HEADER_BKAPI_AUTHORIZATION
from apigateway.common.tenant.constants import TenantModeEnum
from apigateway.service.resource import get_resource_url_tmpl
from apigateway.service.utils import get_resource_url
from apigateway.utils.sensitive_cleaner import SensitiveCleaner

_INVALID_PATH_CHARACTERS = re.compile(r"[/\\\x00-\x1f\x7f]")
_INVALID_URL_CHARACTERS = re.compile(r"[\\?#\x00-\x1f\x7f]")
_PERCENT_ESCAPE = re.compile(r"%[0-9a-fA-F]{2}")
_DEFAULT_PORTS = {"http": 80, "https": 443}


def _decode_path_segment(value: str) -> str:
    segment = unquote(value, errors="strict")
    # A remaining escape could change the segment if another hop decodes it.
    if segment in {".", ".."} or _INVALID_PATH_CHARACTERS.search(segment) or _PERCENT_ESCAPE.search(segment):
        raise ValueError("Invalid debug URL path segment")
    return segment


def _request_url_scope(url: str) -> tuple[tuple[str, str, int], list[str]]:
    if _INVALID_URL_CHARACTERS.search(url):
        raise ValueError("Invalid debug URL")
    parsed = urlsplit(url)
    if parsed.scheme not in _DEFAULT_PORTS or not parsed.hostname or parsed.username is not None:
        raise ValueError("Invalid debug URL origin")
    port = parsed.port if parsed.port is not None else _DEFAULT_PORTS[parsed.scheme]
    segments = [_decode_path_segment(segment) for segment in parsed.path.rstrip("/").split("/")]
    return (parsed.scheme, parsed.hostname, port), segments


def render_path(path, path_params):
    for key, value in path_params.items():
        tpl_key = "{%s}" % key
        if path.find(tpl_key) >= 0:
            path = path.replace(tpl_key, quote(value, safe=""))
    return path


class PreparedRequestHeaders:
    def __init__(self, headers=None):
        self._headers = CaseInsensitiveDict(headers or {})
        self._sensitive_cleaner = SensitiveCleaner(
            ["bk_app_secret", "app_secret", "bk_token", "bk_ticket", "skey", "access_token"]
        )

    def prepare_headers(
        self,
        headers: Optional[Dict[str, str]] = None,
        authorization: Optional[Dict[str, Any]] = None,
        authorization_from_cookies: Optional[Dict[str, Any]] = None,
        *,
        gateway_tenant_mode: Optional[str] = None,
        gateway_tenant_id: str = "",
    ):
        self._headers = CaseInsensitiveDict(headers or {})
        self._headers.pop("Host", None)
        # 单租户网关只使用网关所属租户，不能由调试表单指定。
        if gateway_tenant_mode == TenantModeEnum.SINGLE.value and gateway_tenant_id:
            self._headers["X-Bk-Tenant-Id"] = gateway_tenant_id
        elif gateway_tenant_mode != TenantModeEnum.GLOBAL.value:
            self._headers.pop("X-Bk-Tenant-Id", None)

        authorization = self._prepare_bkapi_authorization(authorization or {}, authorization_from_cookies or {})
        if authorization:
            self._headers[HEADER_BKAPI_AUTHORIZATION] = json.dumps(authorization)

    def _prepare_bkapi_authorization(self, authorization, authorization_from_cookies) -> Dict[str, Any]:
        authorization = copy.deepcopy(authorization)
        authorization.update(authorization_from_cookies)
        authorization.update(self._get_bkapi_authorization_from_headers())

        return authorization

    def _get_bkapi_authorization_from_headers(self) -> Dict[str, Any]:
        authorization = self._headers.get(HEADER_BKAPI_AUTHORIZATION)
        if not authorization:
            return {}

        try:
            return json.loads(authorization)
        except Exception:  # pylint: disable=broad-except
            raise ValueError(_("Header X-Bkapi-Authorization 不是一个有效的 Json 格式字符串。"))

    @property
    def headers(self):
        return copy.deepcopy(self._headers)

    @property
    def headers_without_sensitive(self) -> CaseInsensitiveDict:
        headers = copy.deepcopy(self._headers)

        authorization = self._get_bkapi_authorization_from_headers()
        if authorization:
            headers[HEADER_BKAPI_AUTHORIZATION] = json.dumps(self._sensitive_cleaner.clean(authorization))

        return headers


@dataclass
class PreparedRequestURL:
    resource_path: str = ""
    subpath: str = ""
    match_subpath: bool = False
    path_params: Dict[str, str] = field(default_factory=dict)
    gateway_name: str = ""
    stage_name: str = ""
    request_url: str = field(init=False)

    def __post_init__(self):
        self.request_url = self._prepare_request_url()

    def _prepare_request_url(self) -> str:
        resource_url_tmpl = get_resource_url_tmpl()
        try:
            fields = {name for _, name, _, _ in Formatter().parse(resource_url_tmpl)}
            if not {"api_name", "stage_name", "resource_path"} <= fields or not resource_url_tmpl.endswith(
                "/{resource_path}"
            ):
                raise ValueError("Debug URL template must end with the resource path")
            base_url = get_resource_url(resource_url_tmpl, self.gateway_name, self.stage_name, "")
            base_origin, base_path = _request_url_scope(base_url)
        except IndexError, KeyError, ValueError:
            raise ImproperlyConfigured("Invalid API_RESOURCE_URL_TMPL for online debugging") from None

        for value in self.path_params.values():
            _decode_path_segment(value)
        resource_path = render_path(self._merge_subpath(), self.path_params)
        request_url = get_resource_url(resource_url_tmpl, self.gateway_name, self.stage_name, resource_path)
        origin, path = _request_url_scope(request_url)
        if origin != base_origin or path[: len(base_path)] != base_path:
            raise ValueError("Debug URL is outside the selected gateway or stage")
        return request_url

    def _merge_subpath(self):
        """
        将请求路径与子路径合并，获取完整的请求路径
        """
        if self.match_subpath:
            return f"{self.resource_path.rstrip('/')}/{self.subpath.lstrip('/')}"

        return self.resource_path
