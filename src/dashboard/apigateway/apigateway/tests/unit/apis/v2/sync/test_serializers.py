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
from django.core.files.uploadedfile import SimpleUploadedFile

from apigateway.apis.v2.sync.serializers import (
    AIBackendConfigSLZ,
    AIBackendSLZ,
    DocImportByArchiveInputSLZ,
    GatewaySyncInputSLZ,
    PluginConfigSLZ,
    SDKGenerateInputSLZ,
)
from apigateway.core.constants import GatewayTypeEnum


@pytest.mark.parametrize("size", [10 * 1024 * 1024 - 1, 10 * 1024 * 1024, 10 * 1024 * 1024 + 1])
@pytest.mark.parametrize("filename", ["docs.zip", "docs.tgz"])
def test_archive_upload_size_limit(size, filename):
    upload = SimpleUploadedFile(filename, b"x" * size)
    slz = DocImportByArchiveInputSLZ(data={"file": upload})

    if size > 10 * 1024 * 1024:
        assert not slz.is_valid()
        assert "10MB" in str(slz.errors["file"])
    else:
        slz.is_valid(raise_exception=True)
        assert slz.validated_data["file"] is upload
        assert upload.tell() == 0


def _custom_instance(name):
    return {
        "name": name,
        "provider": "openai-compatible",
        "auth": {"header": {"X-Api-Key": "secret", "X-Tenant": "tenant"}},
        "override": {"endpoint": "https://llm.example.com/v1/chat/completions"},
    }


def test_ai_backend_config_rejects_non_mapping_instance():
    slz = AIBackendConfigSLZ(data={"instances": [[{}]]})

    assert not slz.is_valid()
    assert "instances" in slz.errors


def test_automation_defaults_weight_and_accepts_multiple_headers():
    slz = AIBackendConfigSLZ(data={"instances": [_custom_instance("primary")]})

    slz.is_valid(raise_exception=True)

    assert slz.validated_data["timeout"] == 300
    assert slz.validated_data["instances"][0]["weight"] == 0
    assert slz.validated_data["instances"][0]["auth"]["header"]["X-Tenant"] == "tenant"
    assert "options" not in slz.validated_data["instances"][0]


def test_automation_accepts_multiple_instances_with_fixed_weights():
    slz = AIBackendConfigSLZ(data={"instances": [_custom_instance("primary"), _custom_instance("fallback")]})

    slz.is_valid(raise_exception=True)
    assert all(item["weight"] == 1 and item["priority"] == 10 for item in slz.validated_data["instances"])
    assert slz.validated_data["fallback_strategy"] == ["http_429", "http_5xx"]


def test_ai_backend_ignores_unknown_outer_field():
    slz = AIBackendSLZ(
        data={
            "name": "openai-primary",
            "config": {
                "instances": [
                    {
                        "name": "primary",
                        "provider": "openai",
                        "weight": 1,
                        "auth": {"header": {"Authorization": "Bearer secret"}},
                        "options": {"model": "gpt-4o"},
                    }
                ]
            },
            "unknown": True,
        }
    )

    slz.is_valid(raise_exception=True)

    assert "unknown" not in slz.validated_data


class TestSDKGenerateInputSLZ:
    @pytest.mark.parametrize(
        "version, is_valid",
        [
            ("", True),
            ("1.2.3", True),
            ("1.2.3-beta.1+build.1", True),
            ("v1.2.3", False),
            ("1.2", False),
            ("1.0.0');__import__('os').system('touch /tmp/sdk-version-pwned')#", False),
        ],
    )
    def test_validate_version(self, version, is_valid):
        slz = SDKGenerateInputSLZ(
            data={
                "resource_version": "1.0.0",
                "languages": ["python"],
                "version": version,
            },
        )

        assert slz.is_valid() is is_valid
        if not is_valid:
            assert "version" in slz.errors


def test_stage_plugin_preserves_yaml_block_scalar():
    raw = "message: |\n  hello  \n"
    slz = PluginConfigSLZ(data={"type": "test-plugin", "yaml": raw})
    assert slz.is_valid(), slz.errors
    assert slz.validated_data["yaml"] == raw


class TestGatewaySyncInputSLZ:
    def test_official_name_error_uses_current_field(self):
        slz = GatewaySyncInputSLZ(data={"name": "gateway", "is_official": True})

        assert not slz.is_valid()
        assert "官方网关" in str(slz.errors["name"][0])
        assert "api_type" not in str(slz.errors["name"][0])

    def test_validate_name_allows_whitelisted_official_gateway(self, settings):
        settings.IGNORE_GATEWAY_NAME_CHECK_WHITELIST = ["paasv3"]
        settings.OFFICIAL_GATEWAY_NAME_PREFIXES = ["bk-"]

        slz = GatewaySyncInputSLZ()

        slz._validate_name("paasv3", GatewayTypeEnum.OFFICIAL_API.value)
