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


import pytest
from rest_framework.exceptions import ValidationError

from apigateway.apis.web.resource.serializers import (
    BackendPathCheckInputSLZ,
    HttpBackendConfigSLZ,
    ResourceAuthConfigSLZ,
    ResourceDataImportSLZ,
    ResourceImportCheckInputSLZ,
    ResourceImportInfoSLZ,
    ResourceInputSLZ,
)


class TestResourceAuthConfigSLZ:
    def test_omitted_fields_are_not_added(self):
        slz = ResourceAuthConfigSLZ(data={})
        slz.is_valid(raise_exception=True)

        assert slz.validated_data == {}

    @pytest.mark.parametrize(
        "oauth2_config",
        [
            {"oauth2_public_client_enabled": True},
            {"oauth2_personal_client_enabled": True},
        ],
    )
    def test_oauth2_client_requires_user_authentication(self, oauth2_config):
        slz = ResourceAuthConfigSLZ(
            data={
                "auth_verified_required": False,
                **oauth2_config,
            }
        )

        assert not slz.is_valid()
        assert "non_field_errors" in slz.errors


class TestHttpBackendConfigSLZ:
    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {
                    "method": "GET",
                    "path": "/test",
                },
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": None,
                    "legacy_transform_headers": None,
                },
            ),
            (
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": None,
                    "legacy_transform_headers": None,
                },
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": None,
                    "legacy_transform_headers": None,
                },
            ),
            (
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": {
                        "hosts": [{"host": "http://{env.foo}", "weight": 20}],
                        "loadbalance": "roundrobin",
                    },
                    "legacy_transform_headers": {"set": {"x-token": "test"}, "delete": ["x-token"]},
                },
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": {
                        "hosts": [{"host": "http://{env.foo}", "weight": 20}],
                        "loadbalance": "roundrobin",
                    },
                    "legacy_transform_headers": {"set": {"x-token": "test"}, "delete": ["x-token"]},
                },
            ),
        ],
    )
    def test_validate(self, data, expected):
        slz = HttpBackendConfigSLZ(data=data)
        slz.is_valid(raise_exception=True)
        assert slz.data == expected


class TestResourceDataImportSLZ:
    @pytest.mark.parametrize(
        "description_en, expected",
        [
            ("test", "test"),
            ("", None),
            (None, None),
        ],
    )
    def test_validate_description_en(self, description_en, expected):
        slz = ResourceDataImportSLZ()
        result = slz.validate_description_en(description_en)
        assert result == expected


class TestBackendPathCheckInputSLZ:
    def test_validate(self):
        data = {
            "path": "/foo/{color}",
            "backend_id": 1,
            "backend_path": "/bar/{color}",
        }

        slz = BackendPathCheckInputSLZ(data=data, context={"stages": []})
        slz.is_valid(raise_exception=True)

        assert slz.validated_data["path"] == data["path"]
        assert slz.validated_data["backend_config"]["path"] == data["backend_path"]


def test_web_import_preserves_yaml_during_preview_and_apply():
    content = "pluginConfigs:\n  - type: echo\n    yaml: |\n      body: |\n        hello  \n"
    check = ResourceImportCheckInputSLZ(data={"content": content})
    assert check.is_valid(), check.errors
    assert check.validated_data["content"] == content
    configs = [{"type": "echo", "yaml": "body: |\n  hello  \n"}]
    preview = ResourceImportInfoSLZ().fields["plugin_configs"].run_validation(configs)
    assert preview == configs
    assert ResourceDataImportSLZ().fields["plugin_configs"].run_validation(preview) == configs


class TestResourceInputSLZ:
    @pytest.mark.parametrize(
        "description_en, expected",
        [
            ("test", "test"),
            ("", None),
            (None, None),
        ],
    )
    def test_validate_description_en(self, description_en, expected):
        slz = ResourceInputSLZ()
        result = slz.validate_description_en(description_en)
        assert result == expected

    @pytest.mark.parametrize(
        "data",
        [
            {"match_subpath": True, "backend": {"config": {"match_subpath": False}}},
            {"match_subpath": False, "backend": {"config": {"match_subpath": True}}},
        ],
    )
    def test_validate_match_subpath__error(self, data):
        slz = ResourceInputSLZ()
        with pytest.raises(ValidationError, match="值必须相同"):
            slz._validate_match_subpath(data)
