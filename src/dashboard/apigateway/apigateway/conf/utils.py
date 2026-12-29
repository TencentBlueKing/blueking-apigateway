# -*- coding: utf-8 -*-
#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关 (BlueKing - APIGateway) available.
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
import socket
from typing import Optional

from django.core.exceptions import ImproperlyConfigured
from django.utils.functional import cached_property

from apigateway.common.env import Env

BK_CLI_REPO_URL = "https://github.com/TencentBlueKing/bk-cli"


def get_default_keepalive_options() -> Optional[dict]:
    """Mac OS's socket module does not has below attrs, return empty options instead"""
    try:
        return {
            socket.TCP_KEEPIDLE: 60,
            socket.TCP_KEEPINTVL: 10,
            socket.TCP_KEEPCNT: 6,
        }
    except AttributeError:
        return None


class PatchFeatures:
    @cached_property
    def minimum_database_version(self):
        if self.connection.mysql_is_mariadb:
            return (10, 4)
        return (5, 7)


def get_plugin_metadata_config(env: Env) -> dict:
    return {
        "file-logger": {
            "log_format": {
                # 请求信息
                "proto": "$server_protocol",
                "method": "$request_method",
                "http_host": "$host",
                "http_path": "$uri",
                # "headers": "-",
                "params": "$args",
                "body": "$bk_log_request_body",
                # 请求总长度（字节），包含请求行、请求头和已接收的请求体
                "request_size": "$request_length",
                # Content-Length 变量（字节），不保证等于实际完整接收的请求体大小
                "content_length": "$content_length",
                "app_code": "$bk_app_code",
                "client_ip": "$remote_addr",
                "request_id": "$bk_request_id",
                "x_request_id": "$x_request_id",
                "request_duration": "$bk_log_request_duration",
                "bk_username": "$bk_username",
                "bk_tenant_id": "$bk_tenant_id",
                # 网关信息
                # FIXME: remove api_id and api_name, from 1.23
                # FIXME: change the access_log filter / metrics filter to gateway_id and gateway_name, from 1.23
                "api_id": "$bk_gateway_id",
                "api_name": "$bk_gateway_name",
                # rename to gateway_id and gateway_name, from 1.19
                "gateway_id": "$bk_gateway_id",
                "gateway_name": "$bk_gateway_name",
                "resource_id": "$bk_resource_id",
                "resource_name": "$bk_resource_name",
                "stage": "$bk_stage_name",
                # 后端服务
                "backend_name": "$bk_backend_name",
                "backend_scheme": "$upstream_scheme",
                "backend_method": "$method",
                # 后端服务 Host，即后端服务配置中的域名或 IP+Port
                "backend_host": "$bk_backend_host",
                # 后端服务地址，请求后端时，实际请求的 IP+Port，若后端服务配置中为域名，则为域名解析后的地址
                "backend_addr": "$upstream_addr",
                "backend_path": "$bk_log_backend_path",
                "backend_duration": "$bk_log_upstream_duration",
                # 响应
                "response_body": "$bk_log_response_body",
                "response_size": "$body_bytes_sent",
                "status": "$status",
                # 其它
                "msg": "-",
                "level": "info",
                "code_name": "$bk_apigw_error_code_name",
                "error": "$bk_apigw_error_message",
                "proxy_error": "$proxy_error",
                "instance": "$instance_id",
                "timestamp": "$bk_log_request_timestamp",
                # 临时字段，用于记录请求时，认证参数的位置，便于推动认证参数优化
                "auth_location": "$auth_params_location",
                # 网关选择的认证链路
                "auth_flow": "$bk_auth_flow",
                # opentelemetry traceparent
                "traceparent": "$http_traceparent",
            }
        },
        "bk-concurrency-limit": {
            "conn": env.int("GATEWAY_CONCURRENCY_LIMIT_CONN", 2000),
            "burst": env.int("GATEWAY_CONCURRENCY_LIMIT_BURST", 1000),
            "default_conn_delay": env.int("GATEWAY_CONCURRENCY_LIMIT_DEFAULT_CONN_DELAY", 1),  # second
            "key_type": "var",
            "key": "bk_concurrency_limit_key",
            "policy": "local",
            "allow_degradation": True,
        },
        "bk-real-ip": {
            "recursive": env.bool("GATEWAY_REAL_IP_RECURSIVE", False),
            "source": env.str("GATEWAY_REAL_IP_SOURCE", "http_x_forwarded_for"),
            "trusted_addresses": env.list("GATEWAY_REAL_IP_TRUSTED_ADDRESSES", default=["127.0.0.1", "::1"]),
        },
        "bk-opentelemetry": {
            "sampler": {
                # change to always_off/always_on/parent_base if needed!
                "name": env.str("GATEWAY_OTEL_SAMPLER_NAME", "always_off"),
                "options": {
                    "root": {
                        "name": "trace_id_ratio",
                        "options": {"fraction": env.float("GATEWAY_OTEL_ROOT_SAMPLER_RATIO", default=0.01)},
                    }
                },
            },
            "additional_attributes": [],
        },
    }


def get_gateway_quota_config(env: Env) -> dict:
    max_stage_count_per_gateway = env.int("MAX_STAGE_COUNT_PER_GATEWAY", 20)

    api_gateway_resource_limits = {
        "max_gateway_count_per_app": env.int("MAX_GATEWAY_COUNT_PER_APP", 10),  # 每个 app 最多创建的网关数量
        "max_resource_count_per_gateway": env.int(
            "MAX_RESOURCE_COUNT_PER_GATEWAY", 1000
        ),  # 每个网关最多创建的 api 数量
        "max_gateway_count_per_app_whitelist": {
            "bk_sops": 1000000,  # 标准运维网关数量无限制
            "data": 1000000,
        },
        "max_resource_count_per_gateway_whitelist": {
            "bk-esb": 5000,
            "bk-base": 2000,
        },
    }
    for k, v in env.dict("MAX_GATEWAY_COUNT_PER_APP_WHITELIST", default={}).items():
        api_gateway_resource_limits["max_gateway_count_per_app_whitelist"][k] = int(v)
    for k, v in env.dict("MAX_RESOURCE_COUNT_PER_GATEWAY_WHITELIST", default={}).items():
        api_gateway_resource_limits["max_resource_count_per_gateway_whitelist"][k] = int(v)

    return {
        "MAX_STAGE_COUNT_PER_GATEWAY": max_stage_count_per_gateway,
        "API_GATEWAY_RESOURCE_LIMITS": api_gateway_resource_limits,
        "MAX_LABEL_COUNT_PER_GATEWAY": env.int("MAX_LABEL_COUNT_PER_GATEWAY", 100),
        "MAX_BACKEND_TIMEOUT_IN_SECOND": env.int("MAX_BACKEND_TIMEOUT_IN_SECOND", 600),
        "MAX_PYTHON_SDK_COUNT_PER_RESOURCE_VERSION": env.int("MAX_PYTHON_SDK_COUNT_PER_RESOURCE_VERSION", 99),
    }


def get_default_feature_flags(
    env: Env,
    enable_bk_notice: bool,
    enable_multi_tenant_mode: bool,
    ai_open_api_base_url: str,
    enable_gateway_operation_status: bool,
    enable_run_data_metrics: bool,
    enable_itsm4_permission_apply: bool,
) -> dict:
    return {
        # 是否展示"监控告警"子菜单
        "ENABLE_MONITOR": env.bool("FEATURE_FLAG_ENABLE_MONITOR", False),
        # 是否展示"运行数据"子菜单
        "ENABLE_RUN_DATA": env.bool("FEATURE_FLAG_ENABLE_RUN_DATA", False),
        # 是否展示 "运行数据" => 仪表盘 子菜单
        "ENABLE_RUN_DATA_METRICS": enable_run_data_metrics,
        # 网关编辑页，是否支持填写网关"绑定应用"
        "GATEWAY_APP_BINDING_ENABLED": env.bool("FEATURE_FLAG_GATEWAY_APP_BINDING_ENABLED", False),
        # FIXME: 为什么有两个 SDK 特性变量，并且容器化版本有 bkrepo 配置的话，默认应该都是 true?
        # 为 False，表示不启用 SDK 功能，网关 API 文档、组件 API 文档中，不展示 SDK 相关页面，
        # 隐藏"网关 APISDK"、"组件 APISDK"菜单项，隐藏网关中 SDK 创建、SDK 列表等功能项
        "ENABLE_SDK": env.bool("FEATURE_FLAG_ENABLE_SDK", False),
        # 隐藏 SDK 列表 相关功能
        "ALLOW_UPLOAD_SDK_TO_REPOSITORY": env.bool("FEATURE_FLAG_ALLOW_UPLOAD_SDK_TO_REPOSITORY", False),
        # 是否展示网关 SDK 相关功能
        "ENABLE_GATEWAY_SDK": env.bool("FEATURE_FLAG_ENABLE_GATEWAY_SDK", False),
        # 是否允许创建企业微信群，上云版一键拉群功能
        "ALLOW_CREATE_APPCHAT": env.bool("FEATURE_FLAG_ALLOW_CREATE_APPCHAT", False),
        # ----------------------------------------------------------------------------
        # 是否展示蓝鲸通知中心组件
        "ENABLE_BK_NOTICE": enable_bk_notice,
        # 是否开启多租户模式
        "ENABLE_MULTI_TENANT_MODE": enable_multi_tenant_mode,
        # 是否开启网关 AI 相关功能
        "ENABLE_AI_COMPLETION": ai_open_api_base_url != "",
        # 前端是否渲染 display_name
        "ENABLE_DISPLAY_NAME_RENDER": (
            enable_multi_tenant_mode or env.bool("FEATURE_FLAG_ENABLE_DISPLAY_NAME_RENDER", True)
        ),
        # 是否展示网关运营状态
        "ENABLE_GATEWAY_OPERATION_STATUS": enable_gateway_operation_status,
        # 是否启用 MCP Prompt 功能
        "ENABLE_MCP_SERVER_PROMPT": env.bool("FEATURE_FLAG_ENABLE_MCP_SERVER_PROMPT", False),
        # 是否开启 MCP 可观测功能
        "ENABLE_MCP_SERVER_OBSERVABILITY": env.bool("FEATURE_FLAG_ENABLE_MCP_SERVER_OBSERVABILITY", False),
        # 前端是否展示 Skill 相关功能（网关 Skill 管理、Skill 市场）；不限制后端接口访问
        "ENABLE_SKILL": env.bool("FEATURE_FLAG_ENABLE_SKILL", False),
        # 前端是否启用资源路径冲突检测；不限制后端检测接口访问
        "ENABLE_RESOURCE_PATH_CONFLICT_CHECK": env.bool("FEATURE_FLAG_ENABLE_RESOURCE_PATH_CONFLICT_CHECK", False),
        # 是否启用健康检查
        "ENABLE_HEALTH_CHECK": env.bool("FEATURE_FLAG_ENABLE_HEALTH_CHECK", False),
        # 是否开启 MCP Server OAuth2 公开客户端模式
        "ENABLE_MCP_SERVER_OAUTH2_PUBLIC_CLIENT": env.bool(
            "FEATURE_FLAG_ENABLE_MCP_SERVER_OAUTH2_PUBLIC_CLIENT", True
        ),
        # 是否开启 MCP Server OAuth2 个人客户端模式
        "ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT": env.bool(
            "FEATURE_FLAG_ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT", True
        ),
        # 是否开启 BK CLI 展示
        "ENABLE_BK_CLI": True,
        # 是否开启 ITSM 权限申请
        "ENABLE_ITSM4_PERMISSION_APPLY": enable_itsm4_permission_apply,
    }


def get_frontend_encrypt_key_pair(env: Env, enabled: bool) -> tuple[str, str]:
    """获取前端加密的 RSA 密钥对 (public_key, private_key)，环境变量值为 Base64 编码的 PEM

    未启用时不读取，避免遗留的无效配置影响启动
    """
    if not enabled:
        return "", ""

    keys = []
    for name in ("FRONTEND_ENCRYPT_PUBLIC_KEY_BASE64", "FRONTEND_ENCRYPT_PRIVATE_KEY_BASE64"):
        try:
            key = base64.b64decode(env.str(name, ""), validate=True).decode()
        except ValueError:
            # 异常信息可能包含密钥内容，不做关联
            raise ImproperlyConfigured(f"{name} should be a base64 encoded PEM") from None
        if not key:
            raise ImproperlyConfigured(f"ENABLE_FRONTEND_ENCRYPT is true, so the {name} can not be empty")
        keys.append(key)
    return keys[0], keys[1]


def get_frontend_env_vars(
    env: Env,
    edition: str,
    bk_app_code: str,
    default_test_app_code: str,
    bk_api_url_tmpl: str,
    bk_component_api_url: str,
    dashboard_fe_url: str,
    dashboard_url: str,
    csrf_cookie_name: str,
    csrf_cookie_domain: str,
    bk_apigateway_version: str,
    bk_docs_url_prefix: str,
    bk_login_url: str,
    bk_sdk_languages: list,
    bk_paas3_url: str,
    enable_frontend_encrypt: bool,
    frontend_encrypt_public_key: str,
) -> dict:
    bk_paas3_url = bk_paas3_url.rstrip("/")

    # 前端敏感字段加密配置，未启用时不下发公钥
    frontend_encrypt: dict = {"enabled": enable_frontend_encrypt}
    if enable_frontend_encrypt:
        frontend_encrypt["public_key"] = frontend_encrypt_public_key

    return {
        "EDITION": edition,
        "BK_APP_CODE": bk_app_code,
        "BK_DEFAULT_TEST_APP_CODE": default_test_app_code,
        "BK_API_RESOURCE_URL_TMPL": bk_api_url_tmpl + "/{stage_name}/{resource_path}",
        "BK_COMPONENT_API_URL": bk_component_api_url,
        "BK_PAAS_APP_REPO_URL_TMPL": env.str(
            "BK_PAAS_APP_REPO_URL_TMPL", "https://example.com/groups/blueking-plugins/apigw/{{gateway_name}}.git"
        ),
        "BK_DASHBOARD_FE_URL": dashboard_fe_url,
        "BK_DASHBOARD_URL": dashboard_url,
        "BK_DASHBOARD_CSRF_COOKIE_NAME": csrf_cookie_name,
        "BK_DASHBOARD_CSRF_COOKIE_DOMAIN": csrf_cookie_domain,
        "BK_DASHBOARD_COOKIE_DOMAIN": csrf_cookie_domain,
        "BK_APIGATEWAY_VERSION": bk_apigateway_version,
        "BK_DOCS_URL_PREFIX": bk_docs_url_prefix,
        "BK_USER_WEB_API_URL": bk_api_url_tmpl.format(api_name="bk-user-web") + "/prod",
        "BK_LOGIN_URL": bk_login_url,
        "PAAS_DEVELOPER_CENTER_LINK": f"{bk_paas3_url}/developer-center",
        "PAAS_APP_CREATE_LINK": f"{bk_paas3_url}/developer-center/app/create",
        "BK_USER_PERSONAL_CENTER_LINK": env.str("BK_USER_URL", default="") + "/personal-center",
        "BK_APISIX_URL": env.str("BK_APISIX_URL", default=""),
        "BK_APISIX_DOC_URL": env.str("BK_APISIX_DOC_URL", default=""),
        "BK_ANALYSIS_SCRIPT_SRC": env.str("BK_ANALYSIS_SCRIPT_SRC", default=""),
        "CREATE_CHAT_API": env.str("CREATE_CHAT_API", default=""),
        "SEND_CHAT_API": env.str("SEND_CHAT_API", default=""),
        "HELPER": {
            "name": env.str("HELPER_NAME", default=""),
            "href": env.str("HELPER_HREF", default=""),
        },
        "BK_SHARED_RES_URL": env.str("BK_SHARED_RES_URL", default=""),
        "BK_SDK_LANGUAGES": bk_sdk_languages,
        "FRONTEND_ENCRYPT": frontend_encrypt,
        "CLI": {
            "DETAIL_URL": BK_CLI_REPO_URL,
            "USER_KEY": env.str("CLI_USER_KEY", default="bk_token"),
            "USER_KEY_EXPIRE_DAYS": env.int("CLI_USER_KEY_EXPIRE_DAYS", default=1),
            "ACCESS_TOKEN_EXPIRE_DAYS": env.int("CLI_ACCESS_TOKEN_EXPIRE_DAYS", default=1),
            "BK_API_URL_TMPL": bk_api_url_tmpl.replace("{api_name}", "{gateway_name}"),
            "GIT_REPO_URL": BK_CLI_REPO_URL,
            "NPM_INSTALL_CMD": "npm i -g @blueking/bk-cli",
            "SKILL_NPM_INSTALL_CMD": f"npx skills add {BK_CLI_REPO_URL}",
        },
    }


def get_bkrepo_config(env: Env) -> dict:
    return {
        "BKREPO_ENDPOINT_URL": env.str("BKREPO_ENDPOINT_URL", ""),
        "BKREPO_USERNAME": env.str("BKREPO_USERNAME", "bk_apigateway"),
        "BKREPO_PASSWORD": env.str("BKREPO_PASSWORD", ""),
        "BKREPO_PROJECT": env.str("BKREPO_PROJECT", "bk_apigateway"),
        "BKREPO_GENERIC_BUCKET": env.str("BKREPO_GENERIC_BUCKET", "generic"),
        "PYPI_MIRRORS_CONFIG": {
            "default": {
                "repository_url": env.str("DEFAULT_PYPI_REPOSITORY_URL", ""),
                "index_url": env.str("DEFAULT_PYPI_INDEX_URL", ""),
                "username": env.str("DEFAULT_PYPI_USERNAME", ""),
                "password": env.str("DEFAULT_PYPI_PASSWORD", ""),
            }
        },
        "PYPI_MIRRORS_REPOSITORY": env.str("PYPI_INDEX_URL", "https://pypi.org/simple/"),
        "MAVEN_MIRRORS_CONFIG": {
            "default": {
                "repository_url": env.str("DEFAULT_MAVEN_REPOSITORY_URL", ""),
                "repository_id": env.str("DEFAULT_MAVEN_REPOSITORY_ID", "bkpaas-maven"),
                "username": env.str("DEFAULT_MAVEN_USERNAME", "bk_apigateway"),
                "password": env.str("DEFAULT_MAVEN_PASSWORD", "bk_apigateway"),
                "ssl_insecure": env.bool("DEFAULT_MAVEN_SSL_INSECURE", False),
                "mirror_url": env.str("DEFAULT_MAVEN_MIRROR_URL", "https://repo.maven.apache.org/maven2"),
            }
        },
    }


def get_doc_links(bk_apigw_version: str, bk_docs_url_prefix: str, lang: str = "ZH") -> dict:
    env = Env()
    version = ".".join(bk_apigw_version.split(".")[:2])
    doc_link_prefix = f"{bk_docs_url_prefix}/markdown/{lang}/APIGateway/{version}"
    return {
        # 使用指南
        "GUIDE": env.str("DOC_LINK_GUIDE", default=f"{doc_link_prefix}/UserGuide/README.md"),
        #  “请求流水查询规则”
        "QUERY_USE": env.str("DOC_LINK_QUERY_USE", default=f"{doc_link_prefix}/UserGuide/Explanation/access-log.md"),
        # 蓝鲸用户认证
        "USER_VERIFY": env.str(
            "DOC_LINK_USER_VERIFY", default=f"{doc_link_prefix}/UserGuide/Explanation/authorization.md"
        ),
        # API 资源模板变量
        "TEMPLATE_VARS": env.str(
            "DOC_LINK_TEMPLATE_VARS", default=f"{doc_link_prefix}/UserGuide/Explanation/template-var.md"
        ),
        # 路由匹配规则
        "ROUTE_MATCH_RULES": env.str(
            "DOC_LINK_ROUTE_MATCH_RULES", default=f"{doc_link_prefix}/UserGuide/Explanation/route-match-rules.md"
        ),
        # 网关认证
        "AUTH": env.str("DOC_LINK_AUTH", default=f"{doc_link_prefix}/UserGuide/Explanation/authorization.md"),
        # 个人令牌认证
        "AUTH_PERSONAL_TOKEN": env.str(
            "DOC_LINK_AUTH_PERSONAL_TOKEN",
            default=f"{doc_link_prefix}/UserGuide/Explanation/personal-token.md",
        ),
        # 负载均衡
        "LOADBALANCE": env.str(
            "DOC_LINK_LOADBALANCE", default=f"{doc_link_prefix}/UserGuide/Explanation/loadbalance.md"
        ),
        # Swagger 说明文档
        "SWAGGER": env.str(
            "DOC_LINK_SWAGGER", default=f"{doc_link_prefix}/UserGuide/HowTo/Connect/swagger-explain.md"
        ),
        # 跨域资源共享 (CORS)
        "CORS": env.str("DOC_LINK_CORS", default=f"{doc_link_prefix}/UserGuide/HowTo/Plugins/cors.md"),
        # 频率控制
        "RATELIMIT": env.str("DOC_LINK_RATELIMIT", default=f"{doc_link_prefix}/UserGuide/HowTo/Plugins/rate-limit.md"),
        # JWT
        "JWT": env.str("DOC_LINK_JWT", default=f"{doc_link_prefix}/UserGuide/Explanation/jwt.md"),
        # API 网关错误码
        "ERROR_CODE": env.str("DOC_LINK_ERROR_CODE", default=f"{doc_link_prefix}/UserGuide/FAQ/error-response.md"),
        # 文档导入详情
        "IMPORT_RESOURCE_DOCS": env.str(
            "DOC_LINK_IMPORT_RESOURCE_DOCS", default=f"{doc_link_prefix}/UserGuide/HowTo/Connect/manage-document.md"
        ),
        # 调用 API
        "USER_API": env.str("DOC_LINK_USER_API", default=f"{doc_link_prefix}/UserGuide/HowTo/call-gateway-api.md"),
        # 升级到 1.13 的指引说明
        "UPGRADE_TO_113_TIP": env.str("DOC_LINK_UPGRADE_TO_113_TIP", default=""),
        # mcp 权限申请指引
        "MCP_SERVER_PERMISSION_APPLY": env.str(
            "DOC_LINK_MCP_SERVER_PERMISSION_APPLY",
            default=f"{doc_link_prefix}/UserGuide/HowTo/apply-mcp-server-permission.md",
        ),
        # 个人令牌
        "PERSONAL_TOKEN": env.str(
            "DOC_LINK_PERSONAL_TOKEN",
            default=f"{doc_link_prefix}/UserGuide/Explanation/personal-token.md",
        ),
        # bk-cors
        "PLUGIN_BK_CORS": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-cors.md",
        # bk-ip-restriction
        "PLUGIN_BK_IP_RESTRICTION": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-ip-restriction.md",
        # bk-rate-limit
        "PLUGIN_BK_RATE_LIMIT": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-rate-limit.md",
        # bk-header-rewrite
        "PLUGIN_BK_HEADER_REWRITE": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-header-rewrite.md",
        # bk-mock
        "PLUGIN_BK_MOCK": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-mock.md",
        # api-breaker
        "PLUGIN_API_BREAKER": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/api-breaker.md",
        # request-validation
        "PLUGIN_REQUEST_VALIDATION": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/request-validation.md",
        # fault-injection
        "PLUGIN_FAULT_INJECTION": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/fault-injection.md",
        # response-rewrite
        "PLUGIN_RESPONSE_REWRITE": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/response-rewrite.md",
        # redirect
        "PLUGIN_REDIRECT": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/redirect.md",
        # bk-access-token-source
        "PLUGIN_BK_ACCESS_TOKEN_SOURCE": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-access-token-source.md",
        # bk-username-required
        "PLUGIN_BK_USERNAME_REQUIRED": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-username-required.md",
        # bk-request-body-limit
        "PLUGIN_BK_REQUEST_BODY_LIMIT": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-request-body-limit.md",
        # bk-user-restriction
        "PLUGIN_BK_USER_RESTRICTION": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-user-restriction.md",
        # proxy-cache
        "PLUGIN_PROXY_CACHE": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/proxy-cache.md",
        # ai-proxy
        "PLUGIN_AI_PROXY": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/ai-proxy.md",
        # ai-rate-limiting
        "PLUGIN_AI_RATE_LIMITING": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/ai-rate-limiting.md",
        # uri-blocker
        "PLUGIN_URI_BLOCKER": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/uri-blocker.md",
        # bk-oauth2-protected-resource
        "PLUGIN_BK_OAUTH2_PROTECTED_RESOURCE": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-oauth2-protected-resource.md",
        # bk-oauth2-verify
        "PLUGIN_BK_OAUTH2_VERIFY": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-oauth2-verify.md",
        # bk-oauth2-audience-validate
        "PLUGIN_BK_OAUTH2_AUDIENCE_VALIDATE": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-oauth2-audience-validate.md",
        # bk-query-string-rewrite
        "PLUGIN_BK_QUERY_STRING_REWRITE": f"{doc_link_prefix}/UserGuide/HowTo/Plugins/bk-query-string-rewrite.md",
    }


def get_cli_function_overview(lang: str = "ZH") -> list[dict]:
    if lang == "EN":
        return [
            {"service": "API Gateway", "title": "Discover All Gateways and Interfaces, Query Logs"},
            {
                "service": "Monitor",
                "title": (
                    "Search logs, query metrics, alerts and events, analyze traces and performance profiles, "
                    "and configure dashboards, alert rules, data collection, uptime checks and recording rules"
                ),
            },
            {
                "service": "AIDev",
                "title": (
                    "Spaces, Skills, MCP, Prompts, agents, knowledge bases and documents, "
                    "credentials and artifact upload"
                ),
            },
            {
                "service": "CMDB",
                "title": (
                    "Host management, business topology, cluster modules, dynamic groups, "
                    "attribute management, association queries"
                ),
            },
            {
                "service": "Job",
                "title": (
                    "Script execution, file distribution, job templates, scheduled tasks, execution history queries"
                ),
            },
            {
                "service": "SOPS",
                "title": (
                    "Find projects, workflow templates and plugins, select execution schemes, set parameters, "
                    "run tasks, check status and execution time, troubleshoot nodes and manage recurring tasks"
                ),
            },
            {
                "service": "NodeMan",
                "title": "Agent installation, Agent status, plugin management, task history, cloud area management",
            },
            {
                "service": "Developer Center",
                "title": "Create Application, Deploy Application, View Access Address",
            },
        ]

    return [
        {"service": "API 网关", "title": "发现所有网关及接口，查询日志"},
        {
            "service": "监控平台",
            "title": (
                "检索日志，查询指标、告警和事件，追踪调用链，剖析应用性能，"
                "配置仪表盘、告警策略、数据采集、拨测任务和预计算规则"
            ),
        },
        {
            "service": "AIDev",
            "title": "空间、Skill、MCP、Prompt、智能体、知识库与知识文档、凭证与制品上传",
        },
        {"service": "配置平台", "title": "主机管理、业务拓扑、集群模块、动态分组、属性管理、关联查询"},
        {"service": "作业平台", "title": "脚本执行、文件分发、作业模板、定时任务、执行历史查询"},
        {
            "service": "标准运维",
            "title": (
                "查找项目、流程模板和插件，选择执行方案，设置参数并运行任务，"
                "查看任务状态和执行耗时，排查节点故障，管理周期任务"
            ),
        },
        {"service": "节点管理", "title": "Agent 安装、Agent 状态、插件管理、任务历史、云区域管理"},
        {"service": "开发者中心", "title": "创建应用、部署应用、查看访问地址"},
    ]


def get_esb_board_configs(env: Env, *, bk_component_api_url: str) -> dict:
    # django translation, 避免循环引用
    gettext = lambda s: s  # noqa

    return {
        "default": {
            "name": "default",
            "label": gettext("蓝鲸智云"),
            "api_envs": [
                {
                    "name": "prod",
                    "label": gettext("正式环境"),
                    "host": env.str("ESB_DEFAULT_BOARD_PROD_URL", "") or bk_component_api_url,
                    "description": gettext("访问后端正式环境"),
                },
                {
                    "name": "test",
                    "label": gettext("测试环境"),
                    "host": env.str("ESB_DEFAULT_BOARD_TEST_URL", ""),
                    "description": gettext("访问后端测试环境"),
                },
            ],
            "has_sdk": env.bool("ESB_DEFAULT_BOARD_HAS_SDK", True),
            "sdk_name": "bkapi-component-open",
            "sdk_package_prefix": "bkapi_component.open",
            "sdk_doc_templates": {
                "python_sdk_usage_example": "python_sdk_usage_example_v2.md",
            },
            "sdk_description": gettext("访问蓝鲸智云组件 API"),
        },
    }
