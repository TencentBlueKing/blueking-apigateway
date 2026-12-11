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
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from django.utils.translation import gettext as _
from requests.structures import CaseInsensitiveDict

from apigateway.common.constants import HEADER_BKAPI_AUTHORIZATION
from apigateway.service.resource import get_resource_url_tmpl
from apigateway.service.utils import get_resource_url

from .sensitive import SENSITIVE_HEADER_NAMES, SENSITIVE_KEYS, DebugDataSanitizer


def render_path(path, path_params):
    for key, value in path_params.items():
        tpl_key = "{%s}" % key
        if path.find(tpl_key) >= 0:
            path = path.replace(tpl_key, value)
    return path


class PreparedRequestHeaders:
    def __init__(self, headers=None):
        self._headers = CaseInsensitiveDict(headers or {})

    def prepare_headers(
        self,
        headers: Optional[Dict[str, str]] = None,
        authorization: Optional[Dict[str, Any]] = None,
        authorization_from_cookies: Optional[Dict[str, Any]] = None,
        *,
        allow_tenant_header: bool = False,
    ):
        self._headers = CaseInsensitiveDict(headers or {})
        self._headers.pop("Host", None)
        if not allow_tenant_header:
            self._headers.pop("X-Bk-Tenant-Id", None)

        if self.bearer_token:
            # bk-access-token-source gives Bearer precedence over the bkapi header.
            self._headers.pop(HEADER_BKAPI_AUTHORIZATION, None)
            return

        authorization = self._prepare_bkapi_authorization(authorization or {}, authorization_from_cookies or {})
        if authorization:
            self._headers[HEADER_BKAPI_AUTHORIZATION] = json.dumps(authorization)

    def _prepare_bkapi_authorization(self, authorization, authorization_from_cookies) -> Dict[str, Any]:
        authorization = copy.deepcopy(authorization)
        authorization.update(authorization_from_cookies)
        authorization.update(self.get_bkapi_authorization())

        if authorization.get("access_token"):
            return {"access_token": authorization["access_token"]}

        return authorization

    def get_bkapi_authorization(self) -> Dict[str, Any]:
        authorization = self._headers.get(HEADER_BKAPI_AUTHORIZATION)
        if not authorization:
            return {}

        try:
            data = json.loads(authorization)
            if not isinstance(data, dict):
                raise TypeError
            return data
        except ValueError, TypeError:
            raise ValueError(_("Header X-Bkapi-Authorization 不是一个有效的 Json 格式字符串。"))

    @property
    def uses_access_token(self) -> bool:
        return bool(self.bearer_token or self.get_bkapi_authorization().get("access_token"))

    @property
    def bearer_token(self) -> str:
        authorization = self._headers.get("Authorization", "")
        if authorization.startswith(("Bearer ", "bearer ")):
            return authorization[7:]
        return ""

    @property
    def headers(self):
        return copy.deepcopy(self._headers)

    @property
    def headers_without_sensitive(self) -> CaseInsensitiveDict:
        headers = copy.deepcopy(self._headers)
        for key in headers:
            if (
                key.lower() in SENSITIVE_HEADER_NAMES | SENSITIVE_KEYS
                and key.lower() != HEADER_BKAPI_AUTHORIZATION.lower()
            ):
                headers[key] = "***"

        authorization = self.get_bkapi_authorization()
        if authorization:
            headers[HEADER_BKAPI_AUTHORIZATION] = json.dumps(DebugDataSanitizer().clean(authorization))

        return headers


@dataclass
class PreparedRequestURL:
    resource_path: str = ""
    subpath: str = ""
    match_subpath: bool = False
    path_params: Dict[str, Any] = field(default_factory=dict)
    gateway_name: str = ""
    stage_name: str = ""
    request_url: str = field(init=False)

    def __post_init__(self):
        self.request_url = self._prepare_request_url()

    def _prepare_request_url(self) -> str:
        resource_path = self._merge_subpath()

        if self.path_params:
            resource_path = render_path(resource_path, self.path_params)

        return get_resource_url(
            resource_url_tmpl=get_resource_url_tmpl(),
            gateway_name=self.gateway_name,
            stage_name=self.stage_name,
            resource_path=resource_path,
        )

    def _merge_subpath(self):
        """
        将请求路径与子路径合并，获取完整的请求路径
        """
        if self.match_subpath:
            return f"{self.resource_path.rstrip('/')}/{self.subpath.lstrip('/')}"

        return self.resource_path
