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
import json

import pytest
from ddf import G
from django.utils import translation

from apigateway.biz.released_resource import ReleasedResourceData
from apigateway.biz.released_resource_doc import DocGenerator, DummyResourceDocData, ReleasedResourceDocData
from apigateway.core.models import Gateway, Stage


class TestDocGenerator:
    def test_get_doc_with_release_doc(self, fake_gateway, fake_released_resource, fake_released_resource_doc):
        resource_data = ReleasedResourceData.from_data(fake_released_resource.data)
        doc_data = ReleasedResourceDocData.from_data(fake_released_resource_doc.data)
        doc_data.content = "### 请求参数\n正文内容"

        stage_name = "prod"
        # fake a stage with name => for get_resource_url_tmpl
        G(Stage, gateway=fake_gateway, status=1, name=stage_name, description="fake description")

        generator = DocGenerator(
            gateway=fake_gateway,
            stage_name=stage_name,
            resource_data=resource_data,
            doc_data=doc_data,
            language="zh",
        )
        doc = generator.get_doc()
        assert doc["content"]
        assert doc["updated_time"]
        assert doc["method"] == resource_data.method
        assert doc["resource_url"] in doc["content"]
        assert doc["auth_content"] in doc["content"]
        assert doc["body_content"] == doc_data.content
        assert doc_data.content in doc["content"]

        # MCP callers intentionally omit the common authentication section.
        generator.with_common_request_params_part = False
        doc = generator.get_doc()
        assert doc["auth_content"] == ""
        assert "X-Bkapi-Authorization" not in doc["content"]
        assert doc["body_content"] == doc_data.content

    def test_get_doc_with_dummy_doc(self, fake_gateway, fake_released_resource):
        resource_data = ReleasedResourceData.from_data(
            {
                **fake_released_resource.data,
                "contexts": {
                    "resource_auth": {
                        "config": json.dumps({"app_verified_required": False, "auth_verified_required": False})
                    }
                },
            }
        )
        doc_data = DummyResourceDocData.create("zh")

        stage_name = "prod"
        # fake a stage with name => for get_resource_url_tmpl
        G(Stage, gateway=fake_gateway, status=1, name=stage_name, description="fake description")

        generator = DocGenerator(
            gateway=fake_gateway,
            stage_name=stage_name,
            resource_data=resource_data,
            doc_data=doc_data,
            language="zh",
        )
        doc = generator.get_doc()
        assert doc["content"]
        assert not doc["updated_time"]
        assert doc["auth_content"] == doc["body_content"] == ""
        assert doc["resource_url"] in doc["content"]

    @pytest.mark.parametrize("language", ["zh", "en"])
    def test_get_resource_url_part(self, fake_gateway, fake_released_resource, fake_released_resource_doc, language):
        resource_data = ReleasedResourceData.from_data(fake_released_resource.data)
        doc_data = ReleasedResourceDocData.from_data(fake_released_resource_doc.data)

        stage_name = "prod"
        # fake a stage with name => for get_resource_url_tmpl
        G(Stage, gateway=fake_gateway, status=1, name=stage_name, description="fake description")

        generator = DocGenerator(
            gateway=fake_gateway,
            stage_name=stage_name,
            resource_data=resource_data,
            doc_data=doc_data,
            language=language,
        )

        part = generator._get_resource_url_part()
        assert part

    @pytest.mark.parametrize("language", ["zh", "en"])
    def test_get_common_request_params_part(
        self, fake_gateway, fake_released_resource, fake_released_resource_doc, language
    ):
        resource_data = ReleasedResourceData.from_data(fake_released_resource.data)
        doc_data = ReleasedResourceDocData.from_data(fake_released_resource_doc.data)

        generator = DocGenerator(
            gateway=fake_gateway,
            stage_name="prod",
            resource_data=resource_data,
            doc_data=doc_data,
            language=language,
        )

        part = generator._get_common_request_params_part()
        assert part

    @pytest.mark.no_meta_schema
    @pytest.mark.parametrize(("language", "link_label"), [("zh", "个人令牌说明"), ("en", "Personal Token Guide")])
    @pytest.mark.parametrize("multi_tenant", [False, True])
    @pytest.mark.parametrize(
        ("app_required", "client_flags", "oauth2_app_enabled", "plugins", "expect_bearer"),
        [
            pytest.param(False, {"oauth2_personal_client_enabled": True}, False, [], True, id="personal"),
            pytest.param(False, {"oauth2_public_client_enabled": True}, False, [], True, id="public"),
            pytest.param(True, {}, True, [], True, id="delegated"),
            pytest.param(True, {}, False, [], False, id="app-channel-disabled"),
            pytest.param(True, {}, True, [{"type": "bk-access-token-source"}], False, id="access-token-source"),
            pytest.param(False, {}, True, [], False, id="legacy-user-auth"),
        ],
    )
    def test_auth_content(
        self,
        settings,
        monkeypatch,
        language,
        link_label,
        multi_tenant,
        app_required,
        client_flags,
        oauth2_app_enabled,
        plugins,
        expect_bearer,
    ):
        settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
        personal_token_doc_url = "https://docs.example.com/personal-token"
        monkeypatch.setenv("DOC_LINK_PERSONAL_TOKEN", personal_token_doc_url)
        resource_data = ReleasedResourceData.from_data(
            {
                "id": 1,
                "name": "example",
                "method": "GET",
                "path": "/example",
                "is_public": True,
                "api_labels": [],
                "plugins": plugins,
                "contexts": {
                    "resource_auth": {
                        "config": json.dumps(
                            {"auth_verified_required": True, "app_verified_required": app_required, **client_flags}
                        )
                    }
                },
            }
        )
        generator = DocGenerator(
            gateway=Gateway(name="example", oauth2_app_enabled=oauth2_app_enabled),
            stage_name="prod",
            resource_data=resource_data,
            doc_data=DummyResourceDocData.create(language),
            language=language,
        )

        with translation.override(language):
            auth_content = generator.get_doc()["auth_content"]

        assert "X-Bkapi-Authorization" in auth_content
        assert ('"bk_app_code": "x"' in auth_content) == app_required
        assert ("X-Bk-Tenant-Id" in auth_content) == multi_tenant
        legacy_curl_example = next(line for line in auth_content.splitlines() if line.startswith("curl -H 'X-Bkapi-"))
        assert (" -H 'X-Bk-Tenant-Id:" in legacy_curl_example) == multi_tenant
        legacy_python_example = auth_content.split("```python\n", 1)[1].split("```", 1)[0]
        compile(legacy_python_example, "<legacy authentication example>", "exec")
        assert ('"X-Bk-Tenant-Id":' in legacy_python_example) == multi_tenant
        assert (" -H 'Authorization: Bearer " in auth_content) == expect_bearer
        assert (f"[{link_label}]({personal_token_doc_url})" in auth_content) == expect_bearer
        if expect_bearer:
            bearer_example = next(
                line for line in auth_content.splitlines() if line.startswith("curl -H 'Authorization:")
            )
            assert "X-Bkapi-Authorization" not in bearer_example
            assert ("X-Bk-Tenant-Id" in bearer_example) == multi_tenant
