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
from blue_krill.data_types.enum import EnumField, StructuredEnum

from apigateway.apps.support.constants import DocLanguageEnum


class APIDocTypeEnum(StructuredEnum):
    MARKDOWN = EnumField("markdown")


BKAPI_AUTHORIZATION_DESCRIPTION_ZH = """
{%- if verified_app_required or verified_user_required %}
### X-Bkapi-Authorization 认证
{%- if settings.ENABLE_MULTI_TENANT_MODE %}

公共请求参数是用于标识租户、应用和用户的参数，如果云 API 接口需要识别租户，认证应用或用户，则请求时需要携带这些参数，才能正常发起请求。

公共请求参数包括认证参数和租户参数
- 认证参数，可通过请求头 `X-Bkapi-Authorization` 传递，值为 JSON 格式字符串。{%- if docs_urls.USE_GATEWAY_API %}详情请查看 [调用网关 API]({{ docs_urls.USE_GATEWAY_API }}){%- endif %}
- 租户参数，可通过请求头 `X-Bk-Tenant-Id` 传递，如果应用为单租户应用，值为应用所属租户 ID, 如果应用为全租户应用，必须指定租户 ID。
{%- else %}

公共请求参数是用于标识应用和用户的参数，如果云 API 接口需要认证应用或用户，则请求时需要携带这些参数，才能正常发起请求。公共请求参数，可通过请求头 `X-Bkapi-Authorization` 传递，值为 JSON 格式字符串。{%- if docs_urls.USE_GATEWAY_API %}详情请查看 [调用网关 API]({{ docs_urls.USE_GATEWAY_API }}){%- endif %}
{%- endif %}

**示例：** 使用 curl 命令，请求时携带认证请求头{% if settings.ENABLE_MULTI_TENANT_MODE %}和租户头{% endif %}

```shell
{%- if verified_app_required and verified_user_required %}
curl -H 'X-Bkapi-Authorization: {"bk_app_code": "x", "bk_app_secret": "y", "{{ settings.BK_LOGIN_TICKET_KEY }}": "z"}'
{%- elif verified_app_required %}
curl -H 'X-Bkapi-Authorization: {"bk_app_code": "x", "bk_app_secret": "y"}'
{%- elif verified_user_required %}
curl -H 'X-Bkapi-Authorization: {"{{ settings.BK_LOGIN_TICKET_KEY }}": "z"}'
{%- endif %}{% if settings.ENABLE_MULTI_TENANT_MODE %} -H 'X-Bk-Tenant-Id: your_app_tenant_id'{% endif %} "http://example.com/api"
```

**示例：** 使用 Python 语言和 requests 模块

```python
import json
import requests

requests.get(
    "http://example.com/api",
    headers={
        {%- if verified_app_required and verified_user_required %}
        "X-Bkapi-Authorization": json.dumps({"bk_app_code": "x", "bk_app_secret": "y", "{{ settings.BK_LOGIN_TICKET_KEY }}": "z"}),
        {%- elif verified_app_required %}
        "X-Bkapi-Authorization": json.dumps({"bk_app_code": "x", "bk_app_secret": "y"}),
        {%- elif verified_user_required %}
        "X-Bkapi-Authorization": json.dumps({"{{ settings.BK_LOGIN_TICKET_KEY }}": "z"}),
        {%- endif %}
        {%- if settings.ENABLE_MULTI_TENANT_MODE %}
        "X-Bk-Tenant-Id": "your_app_tenant_id",
        {%- endif %}
    },
)
```

`X-Bkapi-Authorization` 请求头所支持的全部字段如下表所示：

| 字段  | 类型 | 必选 |  描述 |
|-----------|------------|--------|------------|
{%- if verified_app_required %}
| bk_app_code   | string  |  是 | 应用 ID，可以通过`蓝鲸开发者中心 -> 应用设置 -> 基本信息 -> 密钥信息`获取 |
| bk_app_secret | string  |  是 | 安全秘钥，可以通过`蓝鲸开发者中心 -> 应用设置 -> 基本信息 -> 密钥信息`获取 |
{%- endif %}
{%- if verified_user_required %}
| {{ settings.BK_LOGIN_TICKET_KEY }}      | string  |  否 | 用户登录态，用于认证用户；登录蓝鲸，对应 Cookies 中 {{ settings.BK_LOGIN_TICKET_KEY }} 字段的值 |
{%- endif %}
{%- if verified_app_required and verified_user_required %}
| access_token  | string  |  否 | 用户 access_token{%- if docs_urls.ACCESS_TOKEN_API %}，详情参考 [AccessToken API]({{ docs_urls.ACCESS_TOKEN_API }}){%- endif %}；提供 access_token 时，不需要再提供 bk_app_code/bk_app_secret/{{ settings.BK_LOGIN_TICKET_KEY }} |
{%- endif %}
{%- endif %}
{%- if bearer_token_enabled %}

### Bearer Token 认证

将该资源支持的令牌通过 `Authorization: Bearer <token>` 请求头传递。每次请求使用一种认证方式。
{%- if personal_token_enabled %}
- 个人令牌
{%- endif %}
{%- if public_client_enabled %}
- 公开客户端获取的访问令牌
{%- endif %}
{%- if oauth2_authorization_enabled %}
- 蓝鲸应用经用户 OAuth2 授权后获取的访问令牌
{%- endif %}
{%- if personal_token_doc_url %}

[个人令牌说明]({{ personal_token_doc_url }})
{%- endif %}
{%- if settings.ENABLE_MULTI_TENANT_MODE %}

使用 `X-Bk-Tenant-Id` 请求头指定令牌对应的用户租户 ID。
{%- endif %}

```shell
curl -H 'Authorization: Bearer <token>'{% if settings.ENABLE_MULTI_TENANT_MODE %} -H 'X-Bk-Tenant-Id: your_tenant_id'{% endif %} "https://example.com/api"
```
{%- endif %}
"""  # noqa


BKAPI_AUTHORIZATION_DESCRIPTION_EN = """
{%- if verified_app_required or verified_user_required %}
### X-Bkapi-Authorization Authentication
{%- if settings.ENABLE_MULTI_TENANT_MODE %}

Public request parameters are parameters used to identify the tenant, application, and user. If the cloud API requires identifying the tenant, authenticating the application or user, the request needs to carry these parameters in order to initiate the request properly.

Public request parameters include authentication parameters and tenant parameters:
- Authentication parameters can be passed through the request header `X-Bkapi-Authorization`, with the value as a JSON formatted string.{% if docs_urls.USE_GATEWAY_API %} For more details see [Call Gateway API]({{ docs_urls.USE_GATEWAY_API }}).{%- endif %}
- Tenant parameters can be passed through the request header `X-Bk-Tenant-Id`. If the application is a single-tenant application, the value is the tenant ID to which the application belongs. If the application is a multi-tenant application, the tenant ID must be specified.
{%- else %}

Public request parameters are parameters used to identify the application and user. If the cloud API requires authentication of the application or user, the request needs to carry these parameters in order to initiate the request properly. The public request parameters, which can be passed through the request header `X-Bkapi-Authorization`, have the value as a JSON formatted string.{% if docs_urls.USE_GATEWAY_API %} For more details see [Call Gateway API]({{ docs_urls.USE_GATEWAY_API }}){%- endif %}
{%- endif %}

**Example：** Use `curl` to carry the authorization header{% if settings.ENABLE_MULTI_TENANT_MODE %} and the tenant header{% endif %}

```shell
{%- if verified_app_required and verified_user_required %}
curl -H 'X-Bkapi-Authorization: {"bk_app_code": "x", "bk_app_secret": "y", "{{ settings.BK_LOGIN_TICKET_KEY }}": "z"}'
{%- elif verified_app_required %}
curl -H 'X-Bkapi-Authorization: {"bk_app_code": "x", "bk_app_secret": "y"}'
{%- elif verified_user_required %}
curl -H 'X-Bkapi-Authorization: {"{{ settings.BK_LOGIN_TICKET_KEY }}": "z"}'
{%- endif %}{% if settings.ENABLE_MULTI_TENANT_MODE %} -H 'X-Bk-Tenant-Id: your_app_tenant_id'{% endif %} "http://example.com/api"
```

**Example：** Use Python and the `requests` module

```python
import json
import requests

requests.get(
    "http://example.com/api",
    headers={
        {%- if verified_app_required and verified_user_required %}
        "X-Bkapi-Authorization": json.dumps({"bk_app_code": "x", "bk_app_secret": "y", "{{ settings.BK_LOGIN_TICKET_KEY }}": "z"}),
        {%- elif verified_app_required %}
        "X-Bkapi-Authorization": json.dumps({"bk_app_code": "x", "bk_app_secret": "y"}),
        {%- elif verified_user_required %}
        "X-Bkapi-Authorization": json.dumps({"{{ settings.BK_LOGIN_TICKET_KEY }}": "z"}),
        {%- endif %}
        {%- if settings.ENABLE_MULTI_TENANT_MODE %}
        "X-Bk-Tenant-Id": "your_app_tenant_id",
        {%- endif %}
    },
)
```

The supported fields of the header `X-Bkapi-Authorization` are shown in the following table:

| Field  | Type | Required |  Description |
|-----------|------------|--------|------------|
{%- if verified_app_required %}
| bk_app_code   | string  |  Yes | App ID, can get from `Developer Center -> App Settings -> Basic Information -> Secret Information` |
| bk_app_secret | string  |  Yes | App Secret, can get from `Developer Center -> App Settings -> Basic Information -> Secret Information` |
{%- endif %}
{%- if verified_user_required %}
| {{ settings.BK_LOGIN_TICKET_KEY }}      | string  |  No | User login token, used to authenticate user; login to BlueKing, corresponding to the value of the {{ settings.BK_LOGIN_TICKET_KEY }} field in Cookies |
{%- endif %}
{%- if verified_app_required and verified_user_required %}
| access_token  | string  |  No | User access_token{%- if docs_urls.ACCESS_TOKEN_API %}, details [AccessToken API]({{ docs_urls.ACCESS_TOKEN_API }}){%- endif %}; when providing access_token, there is no need to provide bk_app_code/bk_app_secret/{{ settings.BK_LOGIN_TICKET_KEY }} |
{%- endif %}
{%- endif %}
{%- if bearer_token_enabled %}

### Bearer Token Authentication

Send a token supported by this resource in the `Authorization: Bearer <token>` request header. Use one authentication method per request.
{%- if personal_token_enabled %}
- Personal token
{%- endif %}
{%- if public_client_enabled %}
- Access token obtained by a public client
{%- endif %}
{%- if oauth2_authorization_enabled %}
- Access token obtained by a BlueKing app through user OAuth2 authorization
{%- endif %}
{%- if personal_token_doc_url %}

[Personal Token Guide]({{ personal_token_doc_url }})
{%- endif %}
{%- if settings.ENABLE_MULTI_TENANT_MODE %}

Use the `X-Bk-Tenant-Id` header to specify the tenant ID of the user associated with the token.
{%- endif %}

```shell
curl -H 'Authorization: Bearer <token>'{% if settings.ENABLE_MULTI_TENANT_MODE %} -H 'X-Bk-Tenant-Id: your_tenant_id'{% endif %} "https://example.com/api"
```
{%- endif %}
"""  # noqa


BKAPI_AUTHORIZATION_DESCRIPTIONS = {
    DocLanguageEnum.ZH.value: BKAPI_AUTHORIZATION_DESCRIPTION_ZH,
    DocLanguageEnum.EN.value: BKAPI_AUTHORIZATION_DESCRIPTION_EN,
}


RESOURCE_URL_PART_ZH = """
### API地址
| 环境   | 请求方法  | 请求地址  |
| ------ | --------- | ---------- |
| {stage_name} | {method} | {resource_url} |
"""


RESOURCE_URL_PART_EN = """
### API Path
| Stage   | Request method  | Request url  |
| ------ | --------- | ---------- |
| {stage_name} | {method} | {resource_url} |
"""

RESOURCE_URL_PARTS = {
    DocLanguageEnum.ZH.value: RESOURCE_URL_PART_ZH,
    DocLanguageEnum.EN.value: RESOURCE_URL_PART_EN,
}
