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

from apigateway.apis.web.setting.views import EnvVarListApi, FeatureFlagListApi
from apigateway.common.env import Env
from apigateway.conf.utils import get_default_feature_flags
from apigateway.tests.utils.testing import get_response_json


class TestFeatureFlagListApi:
    @pytest.mark.parametrize("esb_enabled", [True, False])
    def test_list(self, settings, request_factory, mocker, esb_enabled):
        settings.ESB_ENABLED = esb_enabled
        settings.DEFAULT_FEATURE_FLAG = {"ENABLE_MONITOR": True, "ENABLE_RUN_DATA": False}
        mocker.patch(
            "apigateway.apis.web.setting.views.UserFeatureFlag.objects.get_feature_flags",
            return_value={"ENABLE_MONITOR": False, "CUSTOM_FLAG": True, "MENU_ITEM_ESB_API_DOC": not esb_enabled},
        )

        response = FeatureFlagListApi.as_view()(request_factory.get(""))

        assert get_response_json(response)["data"] == {
            "ENABLE_MONITOR": False,
            "ENABLE_RUN_DATA": False,
            "CUSTOM_FLAG": True,
            "MENU_ITEM_ESB_API_DOC": esb_enabled,
        }
        assert settings.DEFAULT_FEATURE_FLAG == {"ENABLE_MONITOR": True, "ENABLE_RUN_DATA": False}


@pytest.mark.parametrize("env_value, expected", [(None, False), ("false", False), ("true", True)])
def test_resource_path_conflict_flag_rendering(monkeypatch, settings, request_factory, mocker, env_value, expected):
    env_name = "FEATURE_FLAG_ENABLE_RESOURCE_PATH_CONFLICT_CHECK"
    monkeypatch.delenv(env_name, raising=False)
    if env_value is not None:
        monkeypatch.setenv(env_name, env_value)
    settings.DEFAULT_FEATURE_FLAG = get_default_feature_flags(
        Env(),
        enable_bk_notice=False,
        enable_multi_tenant_mode=False,
        ai_open_api_base_url="",
        enable_gateway_operation_status=False,
        enable_run_data_metrics=False,
        enable_itsm4_permission_apply=False,
    )
    mocker.patch("apigateway.apis.web.setting.views.UserFeatureFlag.objects.get_feature_flags", return_value={})
    request = request_factory.get("")
    request.user = mocker.MagicMock(username="tester", is_superuser=False)
    response = FeatureFlagListApi.as_view()(request)
    assert get_response_json(response)["data"]["ENABLE_RESOURCE_PATH_CONFLICT_CHECK"] is expected


@pytest.mark.parametrize("env_value, expected", [(None, False), ("false", False), ("true", True)])
def test_gateway_sdk_visibility_uses_deployment_flag(
    monkeypatch, settings, request_factory, mocker, env_value, expected
):
    env_name = "FEATURE_FLAG_ENABLE_GATEWAY_SDK"
    if env_value is None:
        monkeypatch.delenv(env_name, raising=False)
    else:
        monkeypatch.setenv(env_name, env_value)

    legacy_value = "false" if expected else "true"
    monkeypatch.setenv("FEATURE_FLAG_ENABLE_SDK", legacy_value)
    monkeypatch.setenv("FEATURE_FLAG_ALLOW_UPLOAD_SDK_TO_REPOSITORY", legacy_value)
    settings.DEFAULT_FEATURE_FLAG = get_default_feature_flags(
        Env(),
        enable_bk_notice=False,
        enable_multi_tenant_mode=False,
        ai_open_api_base_url="",
        enable_gateway_operation_status=False,
        enable_run_data_metrics=False,
        enable_itsm4_permission_apply=False,
    )
    mocker.patch(
        "apigateway.apis.web.setting.views.UserFeatureFlag.objects.get_feature_flags",
        return_value={},
    )

    response = FeatureFlagListApi.as_view()(request_factory.get(""))

    assert get_response_json(response)["data"]["ENABLE_GATEWAY_SDK"] is expected
    assert "ENABLE_GATEWAY_SDK" not in settings.ENV_VARS_FOR_FRONTEND


def test_env_var_list_adds_localized_cli_overview_without_mutating_settings(settings, request_factory, mocker):
    settings.ENV_VARS_FOR_FRONTEND = {"CLI": {"DETAIL_URL": "https://cli.example.com"}}
    settings.BK_APIGATEWAY_VERSION = "1.22.0"
    settings.BK_DOCS_URL_PREFIX = "https://docs.example.com"
    mocker.patch(
        "apigateway.apis.web.setting.views.DataPlane.objects.get_active_data_planes",
        return_value=[],
    )
    mocker.patch("apigateway.apis.web.setting.views.get_current_language_code", return_value="en")

    request = request_factory.get("")
    response = EnvVarListApi.as_view()(request)

    cli = get_response_json(response)["data"]["CLI"]
    assert cli["DETAIL_URL"] == "https://cli.example.com"
    assert cli["OVERVIEW"][-1] == {
        "service": "Developer Center",
        "title": "Create Application, Deploy Application, View Access Address",
    }
    assert settings.ENV_VARS_FOR_FRONTEND == {"CLI": {"DETAIL_URL": "https://cli.example.com"}}


@pytest.mark.parametrize(
    ("edition", "multi_tenant", "esb_enabled", "expected"),
    [
        ("ee", True, False, True),
        ("ee", False, True, False),
        ("ee", False, False, True),
        ("te", False, True, False),
        ("te", True, False, False),
    ],
)
def test_env_var_list_exposes_bk_user_web_switch(
    settings, request_factory, mocker, edition, multi_tenant, esb_enabled, expected
):
    settings.EDITION = edition
    settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
    settings.ESB_ENABLED = esb_enabled
    mocker.patch("apigateway.apis.web.setting.views.DataPlane.objects.get_active_data_planes", return_value=[])

    response = EnvVarListApi.as_view()(request_factory.get(""))

    assert get_response_json(response)["data"]["USE_BK_USER_WEB"] is expected
