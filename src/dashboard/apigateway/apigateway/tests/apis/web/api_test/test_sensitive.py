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
import shlex
from urllib.parse import quote, quote_plus, urlencode

import pytest

from apigateway.apis.web.api_test.sensitive import DebugDataSanitizer, sanitize_history

pytestmark = pytest.mark.no_meta_schema


@pytest.mark.parametrize("secret", ["personal-token", "token'with\"quotes", "token+with/slashes="])
def test_scrub_echoes_and_curl_body(secret):
    sanitizer = DebugDataSanitizer()
    sanitizer.add_headers({"Authorization": f"Bearer {secret}"})
    body = json.dumps({"echo": secret, "ordinary": "value"})
    curl = shlex.join(["curl", "-H", f"Authorization: Bearer {secret}", "-d", body, "http://example.com"])
    result = sanitizer.clean_curl(curl)
    args = shlex.split(result)
    assert args[2] == "Authorization: ***"
    assert json.loads(args[4]) == {"echo": "***", "ordinary": "value"}
    assert sanitizer.clean(quote(secret, safe="")) == "***"


@pytest.mark.parametrize("secret", ['token"with\\quotes', "***", None])
@pytest.mark.parametrize("header_name", ["X-Bkapi-Authorization", "x-bkapi-authorization"])
def test_curl_preserves_non_sensitive_auth_fields_across_repeated_cleaning(secret, header_name):
    authorization = {"bk_app_code": "demo-app", "client_label": "中文标签"}
    if secret is not None:
        authorization["bk_app_secret"] = secret
    headers = {header_name: json.dumps(authorization)}
    sanitizer = DebugDataSanitizer()
    sanitizer.add_headers(headers)
    curl = shlex.join(["curl", "-H", f"{header_name}: {headers[header_name]}", "http://example.com"])
    expected = {"bk_app_code": "demo-app", "client_label": "中文标签"}
    if secret is not None:
        expected["bk_app_secret"] = "***"
    cleaned = sanitizer.clean_curl(curl)
    # The view cleans the whole response, then history reads clean the curl again.
    cleaned = sanitizer.clean({"curl": cleaned})["curl"]
    _, response = sanitize_history({}, {"data": {"curl": cleaned}})
    for result in [cleaned, response["data"]["curl"]]:
        header = shlex.split(result)[2]
        assert json.loads(header.partition(":")[2]) == expected
        assert "中文标签" in result


@pytest.mark.parametrize("value", ["invalid-json", "[]", "null", '"token"'])
def test_curl_masks_unparseable_or_non_object_auth_header(value):
    curl = shlex.join(["curl", "-H", f"X-Bkapi-Authorization: {value}", "http://example.com"])
    assert shlex.split(DebugDataSanitizer().clean_curl(curl))[2] == "X-Bkapi-Authorization: ***"


def test_json_redaction_preserves_readable_chinese():
    body = '{"message": "中文内容", "bk_token": "login-ticket"}'
    cleaned = DebugDataSanitizer().clean(body)
    assert json.loads(cleaned) == {"message": "中文内容", "bk_token": "***"}
    assert "中文内容" in cleaned


def test_cookie_values_and_json_escaped_echoes():
    sanitizer = DebugDataSanitizer()
    sanitizer.add_headers({"Cookie": "bk_token=cookie-token; session=session-token"})
    sanitizer.add_authorization({"bk_app_secret": 'secret"with-quotes'})
    clean = sanitizer.clean(
        {
            "body": json.dumps({"echo": 'secret"with-quotes', "cookies": "cookie-token/session-token"}),
            "headers": {"Set-Cookie": "bk_token=cookie-token", "X-Trace": "trace"},
        }
    )
    assert json.loads(clean["body"]) == {"echo": "***", "cookies": "***/session-token"}
    assert clean["headers"] == {"Set-Cookie": "***", "X-Trace": "trace"}


@pytest.mark.parametrize(
    "headers",
    [
        {"X-Bkapi-Authorization": json.dumps({"bk_app_secret": "old-app-secret", "access_token": "old-token"})},
        {"Authorization": "Bearer old-token"},
        {"Cookie": "bk_token=old-token"},
    ],
)
def test_history_removes_credentials_without_mutating_source(headers):
    request = {"headers": {**headers, "X-Trace": "trace"}, "body": "old-token", "query_params": {"page": "2"}}
    response = {
        "data": {
            "body": "old-token",
            "curl": shlex.join(
                [
                    "curl",
                    "-H",
                    f"{next(iter(headers))}: {next(iter(headers.values()))}",
                    "http://example.com",
                ]
            ),
        }
    }
    before = json.dumps([request, response])
    clean_request, clean_response = sanitize_history(request, response)
    assert clean_request["headers"] == {"X-Trace": "trace"}
    assert clean_request["query_params"] == {"page": "2"}
    assert "old-token" not in json.dumps([clean_request, clean_response])
    assert "old-app-secret" not in json.dumps([clean_request, clean_response])
    assert before == json.dumps([request, response])


@pytest.mark.parametrize(
    "secret_key", ["access_token", "BK_APP_SECRET", "app_secret", "bk_token", "bk_ticket", "skey"]
)
@pytest.mark.parametrize("secret", ["query-only-token", "query+token/with space="])
def test_history_removes_query_credentials_without_mutating_source(secret_key, secret):
    query_params = {secret_key: secret, "page": "2"}
    url = f"http://example.com/?{urlencode(query_params)}"
    request = {"headers": {}, "query_params": query_params, "body": secret}
    response = {"error": f"request failed for {url}", "data": {"body": secret, "curl": shlex.join(["curl", url])}}
    before = json.dumps([request, response])
    clean_request, clean_response = sanitize_history(request, response)
    assert clean_request["query_params"] == {secret_key: "***", "page": "2"}
    assert clean_request["body"] == "***"
    assert clean_response["error"] == f"request failed for http://example.com/?{secret_key}=***&page=2"
    assert clean_response["data"]["body"] == "***"
    assert f"{secret_key}=***&page=2" in clean_response["data"]["curl"]
    for value in (secret, quote(secret, safe=""), quote_plus(secret)):
        assert value not in json.dumps([clean_request, clean_response])
    assert before == json.dumps([request, response])


@pytest.mark.parametrize(
    "secret_key", ["access_token", "BK_APP_SECRET", "app_secret", "bk_token", "bk_ticket", "skey"]
)
@pytest.mark.parametrize("secret", ["legacy-query-token", "legacy+token/with space="])
@pytest.mark.parametrize("successful", [False, True])
def test_history_with_masked_query_fields_removes_url_credentials(secret_key, secret, successful):
    url = f"http://example.com/?{urlencode({secret_key: secret, 'page': '2'})}"
    request = {"headers": {}, "query_params": {secret_key: "***", "page": "2"}}
    response = (
        {"error": None, "data": {"curl": shlex.join(["curl", url]), "body": secret}}
        if successful
        else {"error": f"request failed for {url} (connection refused)", "data": None}
    )
    before = json.dumps([request, response])
    cleaned_request, cleaned_response = sanitize_history(request, response)
    assert cleaned_request == request
    if successful:
        assert cleaned_response["data"]["body"] == "***"
        assert f"{secret_key}=***&page=2" in cleaned_response["data"]["curl"]
    else:
        assert cleaned_response["error"] == (
            f"request failed for http://example.com/?{secret_key}=***&page=2 (connection refused)"
        )
    for value in (secret, quote(secret, safe=""), quote_plus(secret)):
        assert value not in json.dumps([cleaned_request, cleaned_response])
    assert before == json.dumps([request, response])


def test_history_recovers_repeated_encoded_query_keys_and_preserves_ordinary_values():
    url = (
        "http://example.com/?page=2&ACCESS%5fTOKEN=first%2btoken&access_token=second-token"
        "&bk_ticket=***&skey=&label=visible#section"
    )
    request = {"headers": {}, "query_params": {"access_token": "***", "page": "2"}}
    response = {
        "data": {"curl": shlex.join(["curl", url]), "body": ' {"echo": ["first+token", "second-token"]}'},
        "error": f"request failed for {url}",
    }
    before = json.dumps([request, response])
    cleaned_request, cleaned_response = sanitize_history(request, response)
    expected_url = (
        "http://example.com/?page=2&ACCESS%5fTOKEN=***&access_token=***&bk_ticket=***&skey=&label=visible#section"
    )
    assert cleaned_request == request
    assert shlex.split(cleaned_response["data"]["curl"]) == ["curl", expected_url]
    assert json.loads(cleaned_response["data"]["body"]) == {"echo": ["***", "***"]}
    assert cleaned_response["error"] == f"request failed for {expected_url}"
    assert before == json.dumps([request, response])


def test_history_curl_without_request_headers():
    request, response = sanitize_history(
        {},
        {
            "data": {
                "curl": "curl -H 'Authorization: Bearer legacy-token' http://example.com",
                "body": "legacy-token",
            }
        },
    )
    assert "legacy-token" not in json.dumps(response)
    assert request == {"headers": {}}


def test_malformed_historical_curl_is_not_returned():
    _, response = sanitize_history({}, {"data": {"curl": "curl -H 'Authorization: Bearer token"}})
    assert response["data"]["curl"] == ""


def test_history_metadata_and_ordinary_cookies_are_preserved():
    request, response = sanitize_history(
        {"request_method": "GET", "type": "HTTP", "headers": {"Cookie": "bk_token=GET; foo=1"}},
        {"data": {"body": '{"value": 123, "echo": "GET"}'}},
    )
    assert request["request_method"] == "GET"
    assert request["type"] == "HTTP"
    assert json.loads(response["data"]["body"]) == {"value": 123, "echo": "***"}


def test_json_body_semantics_and_format_are_preserved_without_credentials():
    body = '{"foo":  1, "language": "zh-cn"}'
    sanitizer = DebugDataSanitizer()
    sanitizer.add_headers({"Cookie": "foo=1; blueking_language=zh-cn"})
    assert sanitizer.clean(body) == body


def test_custom_login_cookie_name_is_sensitive(settings):
    settings.BK_LOGIN_TICKET_KEY_TO_COOKIE_NAME = {"bk_ticket": "custom_login_ticket"}
    sanitizer = DebugDataSanitizer()
    sanitizer.add_headers({"Cookie": "custom_login_ticket=custom-ticket; theme=dark"})
    assert sanitizer.clean("custom-ticket and dark") == "*** and dark"


def test_response_authentication_headers_are_always_masked():
    sanitizer = DebugDataSanitizer()
    assert sanitizer.clean(
        {
            "headers": {
                "Set-Cookie": "session=newly-issued-session",
                "Authorization": "Bearer new-token",
                "X-Trace": "trace",
            }
        }
    ) == {"headers": {"Set-Cookie": "***", "Authorization": "***", "X-Trace": "trace"}}


@pytest.mark.parametrize("header_name", ["X-Api-Key", "X-Auth-Token", "X-Token", "X-Access-Token"])
def test_history_masks_additional_credential_headers_and_echoes(header_name):
    request, response = sanitize_history(
        {"headers": {header_name.swapcase(): "header-secret", "X-Trace": "trace"}},
        {"data": {"body": "echo: header-secret", "headers": {header_name: "response-secret"}}},
    )
    assert request["headers"] == {"X-Trace": "trace"}
    assert response["data"]["headers"] == {header_name: "***"}
    assert response["data"]["body"] == "echo: ***"


def test_nested_authorization_credentials_and_echoes():
    authorization = {
        "bk_app_code": "debug-app",
        "nested": [{"BK_APP_SECRET": "nested-secret", "TOKEN": ["nested-token"]}, "ordinary", 1],
    }
    sanitizer = DebugDataSanitizer()
    sanitizer.add_headers({"X-Bkapi-Authorization": json.dumps(authorization)})
    assert sanitizer.clean(authorization) == {
        "bk_app_code": "debug-app",
        "nested": [{"BK_APP_SECRET": "***", "TOKEN": "***"}, "ordinary", 1],
    }
    assert sanitizer.clean("nested-secret and nested-token") == "*** and ***"


@pytest.mark.parametrize("key", ["token", "refresh_token", "id_token", "password", "client_secret", "api_key"])
def test_history_masks_nested_sensitive_keys(key):
    request, response = sanitize_history(
        {"body": json.dumps({"items": [{key.upper(): "body-secret", "name": "ordinary"}]})},
        {"data": {"body": json.dumps({key: "response-secret", "count": 1})}},
    )
    assert json.loads(request["body"]) == {"items": [{key.upper(): "***", "name": "ordinary"}]}
    assert json.loads(response["data"]["body"]) == {key: "***", "count": 1}


def test_history_masks_response_authorization_echoes_without_mutating_source():
    response = {
        "data": {
            "headers": {"aUtHoRiZaTiOn": "Bearer newly-issued-token", "X-Trace": "trace"},
            "body": "issued: newly-issued-token",
        }
    }
    before = json.dumps(response)
    _, cleaned = sanitize_history({}, response)
    assert cleaned["data"] == {
        "headers": {"aUtHoRiZaTiOn": "***", "X-Trace": "trace"},
        "body": "issued: ***",
    }
    assert json.dumps(response) == before


def test_history_collects_response_body_credentials_before_cleaning_echoes():
    request = {"body": json.dumps({"echo": "response-only-secret"})}
    response = {
        "data": {
            "body": json.dumps(
                {"access_token": "response-only-secret", "nested": [{"echo": "response-only-secret"}], "count": 1}
            ),
            "headers": {"X-Echo": "Bearer response-only-secret"},
        }
    }
    before = json.dumps([request, response])
    cleaned_request, cleaned_response = sanitize_history(request, response)
    assert json.loads(cleaned_request["body"]) == {"echo": "***"}
    assert json.loads(cleaned_response["data"]["body"]) == {
        "access_token": "***",
        "nested": [{"echo": "***"}],
        "count": 1,
    }
    assert cleaned_response["data"]["headers"] == {"X-Echo": "Bearer ***"}
    assert json.dumps([request, response]) == before


@pytest.mark.parametrize("name", ["bk_token", "BK_TICKET", "custom_login_ticket"])
def test_set_cookie_registers_recognized_ticket_value_only(name, settings):
    settings.BK_LOGIN_TICKET_KEY_TO_COOKIE_NAME = {"bk_ticket": "custom_login_ticket"}
    _, response = sanitize_history(
        {},
        {
            "data": {
                "headers": {"sEt-CoOkIe": f'{name}="issued-cookie-ticket"; Path=/; HttpOnly; SameSite=Lax'},
                "body": json.dumps({"echo": "issued-cookie-ticket", "ordinary": "Lax Path HttpOnly"}),
            }
        },
    )
    assert response["data"]["headers"] == {"sEt-CoOkIe": "***"}
    assert json.loads(response["data"]["body"]) == {"echo": "***", "ordinary": "Lax Path HttpOnly"}


def test_combined_set_cookie_with_expires_registers_both_tickets():
    _, response = sanitize_history(
        {},
        {
            "data": {
                "headers": {
                    "Set-Cookie": "bk_token=first-ticket; Expires=Wed, 21 Oct 2030 07:28:00 GMT, bk_ticket=second-ticket; Path=/; HttpOnly"
                },
                "body": json.dumps(
                    {"first": "first-ticket", "second": "second-ticket", "ordinary": "Wed GMT HttpOnly"}
                ),
            }
        },
    )
    assert json.loads(response["data"]["body"]) == {"first": "***", "second": "***", "ordinary": "Wed GMT HttpOnly"}


@pytest.mark.parametrize("secret", ["a", "on", "test", "0.01"])
def test_credentials_use_value_boundaries_and_preserve_response_metadata(secret):
    request = {
        "request_url": "http://example.com/connection/testing",
        "query_params": {"token": secret, "name": "connection testing"},
        "body": json.dumps({"token": secret, "echo": secret, "name": "connection testing", "count": 1}),
    }
    response = {
        "data": {
            "body": json.dumps({"echo": secret, "sentence": f"issued: {secret}", "name": "connection testing"}),
            "headers": {"Content-Type": "application/json", "X-Trace": "connection testing"},
            "size": secret,
            "status_code": 200,
            "proxy_time": 1,
            "curl": shlex.join(
                [
                    "curl",
                    "-X",
                    "POST",
                    "-H",
                    "Content-Type: application/json",
                    "-d",
                    request["body"],
                    request["request_url"],
                ]
            ),
        }
    }
    cleaned_request, cleaned_response = sanitize_history(request, response)
    assert cleaned_request["request_url"] == request["request_url"]
    assert cleaned_request["query_params"] == {"token": "***", "name": "connection testing"}
    assert json.loads(cleaned_request["body"]) == {
        "token": "***",
        "echo": "***",
        "name": "connection testing",
        "count": 1,
    }
    assert json.loads(cleaned_response["data"]["body"]) == {
        "echo": "***",
        "sentence": "issued: ***",
        "name": "connection testing",
    }
    assert cleaned_response["data"]["headers"] == response["data"]["headers"]
    assert cleaned_response["data"]["size"] == secret
    assert cleaned_response["data"]["status_code"] == 200
    assert cleaned_response["data"]["proxy_time"] == 1
    args = shlex.split(cleaned_response["data"]["curl"])
    assert args[:5] == ["curl", "-X", "POST", "-H", "Content-Type: application/json"]
    assert json.loads(args[6])["echo"] == "***"
    assert args[7] == request["request_url"]


def test_curl_structure_and_names_are_not_treated_as_credential_values():
    sanitizer = DebugDataSanitizer()
    sanitizer.add_authorization({"token": ["curl", "Content", "POST"]})
    curl = shlex.join(
        ["curl", "-X", "POST", "-H", "Content-Type: application/json", "-d", '{"echo":"curl"}', "http://example.com"]
    )
    result = sanitizer.clean_curl(curl)
    args = shlex.split(result)
    assert args[:5] == ["curl", "-X", "POST", "-H", "Content-Type: application/json"]
    assert json.loads(args[6]) == {"echo": "***"}
