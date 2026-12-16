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

import base64

import pytest
from django.core.exceptions import ImproperlyConfigured
from environ import Env

from apigateway.conf.utils import (
    get_cli_function_overview,
    get_default_feature_flags,
    get_doc_links,
    get_frontend_encrypt_key_pair,
    get_frontend_env_vars,
    get_plugin_metadata_config,
)


def test_get_plugin_metadata_config_uses_local_concurrency_policy():
    config = get_plugin_metadata_config(Env())

    assert config["bk-concurrency-limit"]["policy"] == "local"


def test_get_plugin_metadata_config_includes_request_size_fields():
    log_format = get_plugin_metadata_config(Env())["file-logger"]["log_format"]

    assert log_format["request_size"] == "$request_length"
    assert log_format["content_length"] == "$content_length"
    assert log_format["response_size"] == "$body_bytes_sent"


def test_get_default_feature_flags_mcp_server_oauth2_personal_client(monkeypatch):
    env = Env()
    kwargs = {
        "enable_bk_notice": False,
        "enable_multi_tenant_mode": False,
        "ai_open_api_base_url": "",
        "enable_gateway_operation_status": False,
        "enable_run_data_metrics": False,
        "enable_itsm4_permission_apply": False,
    }

    flags = get_default_feature_flags(env, **kwargs)
    assert flags["ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT"] is True

    monkeypatch.setenv("FEATURE_FLAG_ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT", "false")
    flags = get_default_feature_flags(env, **kwargs)
    assert flags["ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT"] is False


def test_get_default_feature_flags_skill(monkeypatch):
    env = Env()
    kwargs = {
        "enable_bk_notice": False,
        "enable_multi_tenant_mode": False,
        "ai_open_api_base_url": "",
        "enable_gateway_operation_status": False,
        "enable_run_data_metrics": False,
        "enable_itsm4_permission_apply": False,
    }

    monkeypatch.delenv("FEATURE_FLAG_ENABLE_SKILL", raising=False)
    flags = get_default_feature_flags(env, **kwargs)
    assert flags["ENABLE_SKILL"] is False

    monkeypatch.setenv("FEATURE_FLAG_ENABLE_SKILL", "true")
    flags = get_default_feature_flags(env, **kwargs)
    assert flags["ENABLE_SKILL"] is True


FRONTEND_ENV_VARS_KWARGS = {
    "edition": "ce",
    "bk_app_code": "bk-apigateway",
    "default_test_app_code": "demo-app",
    "bk_api_url_tmpl": "https://bkapi.example.com/api/{api_name}",
    "bk_component_api_url": "https://components.example.com",
    "dashboard_fe_url": "https://dashboard-fe.example.com",
    "dashboard_url": "https://dashboard.example.com",
    "csrf_cookie_name": "csrftoken",
    "csrf_cookie_domain": ".example.com",
    "bk_apigateway_version": "1.22.0",
    "bk_docs_url_prefix": "https://docs.example.com",
    "bk_login_url": "https://login.example.com",
    "bk_sdk_languages": ["python"],
    "bk_paas3_url": "https://paas.example.com/",
    "enable_frontend_encrypt": False,
    "frontend_encrypt_public_key": "",
}


def test_get_frontend_env_vars_includes_paas_developer_center_link(monkeypatch):
    monkeypatch.setenv("BK_USER_URL", "https://user.example.com")

    env_vars = get_frontend_env_vars(env=Env(), **FRONTEND_ENV_VARS_KWARGS)

    assert env_vars["PAAS_DEVELOPER_CENTER_LINK"] == "https://paas.example.com/developer-center"
    assert env_vars["PAAS_APP_CREATE_LINK"] == "https://paas.example.com/developer-center/app/create"
    assert env_vars["BK_USER_PERSONAL_CENTER_LINK"] == "https://user.example.com/personal-center"


@pytest.mark.parametrize(
    "enabled, expected",
    [
        (False, {"enabled": False}),
        (True, {"enabled": True, "public_key": "public-key"}),
    ],
)
def test_get_frontend_env_vars_frontend_encrypt(enabled, expected):
    env_vars = get_frontend_env_vars(
        env=Env(),
        **{
            **FRONTEND_ENV_VARS_KWARGS,
            "enable_frontend_encrypt": enabled,
            "frontend_encrypt_public_key": "public-key",
        },
    )

    assert env_vars["FRONTEND_ENCRYPT"] == expected


def _b64(value: bytes) -> str:
    return base64.b64encode(value).decode()


def test_get_frontend_encrypt_key_pair(monkeypatch):
    monkeypatch.setenv("FRONTEND_ENCRYPT_PUBLIC_KEY_BASE64", _b64(b"public-pem"))
    monkeypatch.setenv("FRONTEND_ENCRYPT_PRIVATE_KEY_BASE64", _b64(b"private-pem"))

    assert get_frontend_encrypt_key_pair(Env(), enabled=True) == ("public-pem", "private-pem")


@pytest.mark.parametrize("key", ["PUBLIC", "PRIVATE"])
@pytest.mark.parametrize("value", ["", "not-base64!", _b64(b"\xff")])
def test_get_frontend_encrypt_key_pair_invalid(monkeypatch, key, value):
    monkeypatch.setenv("FRONTEND_ENCRYPT_PUBLIC_KEY_BASE64", _b64(b"public-pem"))
    monkeypatch.setenv("FRONTEND_ENCRYPT_PRIVATE_KEY_BASE64", _b64(b"private-pem"))
    monkeypatch.setenv(f"FRONTEND_ENCRYPT_{key}_KEY_BASE64", value)

    # 未启用时不读取，遗留的无效配置不影响启动
    assert get_frontend_encrypt_key_pair(Env(), enabled=False) == ("", "")

    with pytest.raises(ImproperlyConfigured, match=f"FRONTEND_ENCRYPT_{key}_KEY_BASE64") as exc_info:
        get_frontend_encrypt_key_pair(Env(), enabled=True)
    assert exc_info.value.__cause__ is None


def test_get_cli_function_overview_includes_developer_center():
    overview = get_cli_function_overview("ZH")

    assert [item["service"] for item in overview] == [
        "API 网关",
        "监控平台",
        "AIDev",
        "配置平台",
        "作业平台",
        "标准运维",
        "节点管理",
        "开发者中心",
    ]


def test_get_cli_function_overview_english():
    overview = get_cli_function_overview("EN")

    assert [item["service"] for item in overview] == [
        "API Gateway",
        "Monitor",
        "AIDev",
        "CMDB",
        "Job",
        "SOPS",
        "NodeMan",
        "Developer Center",
    ]


def test_get_doc_links_includes_personal_token():
    links = get_doc_links("1.24.0", "https://docs.example.com", "ZH")

    assert (
        links["PERSONAL_TOKEN"]
        == "https://docs.example.com/markdown/ZH/APIGateway/1.24/UserGuide/Explanation/personal-token.md"
    )

    en_links = get_doc_links("1.24.0", "https://docs.example.com", "EN")
    assert (
        en_links["PERSONAL_TOKEN"]
        == "https://docs.example.com/markdown/EN/APIGateway/1.24/UserGuide/Explanation/personal-token.md"
    )


def test_get_doc_links_route_match_rules(monkeypatch):
    monkeypatch.delenv("DOC_LINK_ROUTE_MATCH_RULES", raising=False)
    for lang in ("ZH", "EN"):
        links = get_doc_links("1.24.0-beta.1", "https://docs.example.com", lang)
        assert links["ROUTE_MATCH_RULES"] == (
            f"https://docs.example.com/markdown/{lang}/APIGateway/1.24/UserGuide/Explanation/route-match-rules.md"
        )

    monkeypatch.setenv("DOC_LINK_ROUTE_MATCH_RULES", "https://docs.example.com/custom-route-rules")
    links = get_doc_links("1.24.0", "https://docs.example.com", "ZH")
    assert links["ROUTE_MATCH_RULES"] == "https://docs.example.com/custom-route-rules"
