# -*- coding: utf-8 -*-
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
import re
import textwrap
from typing import TYPE_CHECKING

from django.conf import settings

from apigateway.common.doc_link import get_doc_link
from apigateway.core.utils import get_path_display
from apigateway.service.resource import get_resource_url_tmpl
from apigateway.service.utils import get_resource_url
from apigateway.utils.jinja2 import render_to_string

from .constants import BKAPI_AUTHORIZATION_DESCRIPTIONS, RESOURCE_URL_PARTS, APIDocTypeEnum

if TYPE_CHECKING:
    from apigateway.biz.released_resource import ReleasedResourceData
    from apigateway.core.models import Gateway

    from .released_resource_doc import ResourceDocData


class DocGenerator:
    def __init__(
        self,
        gateway: Gateway,
        stage_name: str,
        resource_data: ReleasedResourceData,
        doc_data: ResourceDocData,
        language: str,
        with_resource_url_part: bool = True,
        with_common_request_params_part: bool = True,
    ):
        self.gateway = gateway
        self.stage_name = stage_name
        self.resource_data = resource_data
        self.doc_data = doc_data
        self.language = language
        self.with_resource_url_part = with_resource_url_part
        self.with_common_request_params_part = with_common_request_params_part

    def get_doc(self) -> dict:
        resource_url_content = self._get_resource_url_part() if self.with_resource_url_part else ""
        auth_content = self._get_common_request_params_part() if self.with_common_request_params_part else ""
        body_content = self._replace_bkapi_authorization_description(self.doc_data.content)
        return {
            "type": APIDocTypeEnum.MARKDOWN.value,
            "content": "\n\n".join(filter(None, [resource_url_content, auth_content, body_content])),
            "is_deprecated": self.resource_data.is_deprecated,
            "deprecated_note": self.resource_data.deprecated_note,
            "method": self.resource_data.method,
            "resource_url": self._get_resource_url(),
            "auth_content": auth_content,
            "body_content": body_content,
            "updated_time": self.doc_data.updated_time,
        }

    def _get_resource_url_part(self) -> str:
        part = RESOURCE_URL_PARTS.get(self.language, "")
        part = part.format(
            stage_name=self.stage_name,
            method=self.resource_data.method,
            resource_url=self._get_resource_url(),
        )

        return textwrap.dedent(part).strip()

    def _get_common_request_params_part(self) -> str:
        """公共请求参数"""
        personal_token_enabled = self.resource_data.oauth2_personal_client_enabled
        public_client_enabled = self.resource_data.oauth2_public_client_enabled
        oauth2_authorization_enabled = (
            self.gateway.oauth2_app_enabled and self.resource_data.oauth2_app_delegated_enabled
        )
        bearer_token_enabled = personal_token_enabled or public_client_enabled or oauth2_authorization_enabled
        description = render_to_string(
            BKAPI_AUTHORIZATION_DESCRIPTIONS.get(self.language, ""),
            verified_app_required=self.resource_data.verified_app_required,
            verified_user_required=self.resource_data.verified_user_required,
            personal_token_enabled=personal_token_enabled,
            public_client_enabled=public_client_enabled,
            oauth2_authorization_enabled=oauth2_authorization_enabled,
            bearer_token_enabled=bearer_token_enabled,
            personal_token_doc_url=get_doc_link("PERSONAL_TOKEN") if bearer_token_enabled else "",
            docs_urls=getattr(settings, "DOCS_URLS", {}),
            settings=settings,
        )
        return description.strip()

    def _replace_bkapi_authorization_description(self, content: str) -> str:
        if not content:
            return ""

        return re.sub(r"{{ *bkapi_authorization_description *}}", "", content)

    def _get_resource_url(self):
        return get_resource_url(
            resource_url_tmpl=get_resource_url_tmpl(),
            gateway_name=self.gateway.name,
            stage_name=self.stage_name,
            resource_path=get_path_display(self.resource_data.path, self.resource_data.match_subpath),
        )
