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

import socket
from base64 import b64encode
from http.client import BadStatusLine
from io import BytesIO

import pytest
import urllib3

from apigateway.common.git import check_git_credentials

REPO_URL = "https://git.example.com/repo.git"
ADVERTISEMENT = b"001e# service=git-upload-pack\n00000000"
CONTENT_TYPE = "application/x-git-upload-pack-advertisement"


def addresses(*ips):
    return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443)) for ip in ips]


@pytest.fixture
def dns(mocker):
    mocker.patch("requests.utils.get_environ_proxies", return_value={})
    return mocker.patch("socket.getaddrinfo", return_value=addresses("10.1.2.3"))


@pytest.fixture
def connection(mocker, dns):
    conn = mocker.patch("apigateway.common.git.HTTPSConnection").return_value
    response = conn.getresponse.return_value
    response.status = 200
    response.headers = {"Content-Type": f"{CONTENT_TYPE}; charset=utf-8"}
    response.read.side_effect = BytesIO(ADVERTISEMENT).read
    return conn


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.2",
        "0.0.0.0",
        "169.254.169.254",
        "224.0.0.1",
        "240.0.0.1",
        "::",
        "::1",
        "fe80::1",
        "ff02::1",
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
        "100.100.100.200",
        "fd00:ec2::254",
        "168.63.129.16",
    ],
)
def test_reject_entire_dns_result(dns, connection, ip):
    dns.return_value = addresses("10.1.2.3", ip)
    assert check_git_credentials(REPO_URL, "user", "token") == (False, "address_rejected")
    connection.request.assert_not_called()


@pytest.mark.parametrize("host", ["git.example.com", "10.1.2.3:443"])
def test_forbidden_host(settings, connection, host):
    settings.FORBIDDEN_HOSTS = [host]
    assert check_git_credentials(REPO_URL, "", "token") == (False, "address_rejected")
    connection.request.assert_not_called()


def test_forbidden_port(settings, connection):
    settings.FORBIDDEN_PORTS = [443]
    assert check_git_credentials(REPO_URL, "", "token") == (False, "address_rejected")
    connection.request.assert_not_called()


@pytest.mark.parametrize("username", ["", "user", "oauth2"])
@pytest.mark.parametrize("ip", ["10.1.2.3", "fd12::1", "93.184.216.34"])
def test_pinned_https_probe(mocker, dns, connection, username, ip):
    dns.return_value = addresses(ip)
    ctor = mocker.patch("apigateway.common.git.HTTPSConnection", return_value=connection)
    response = connection.getresponse.return_value
    response.read.side_effect = BytesIO(ADVERTISEMENT + b"x" * 1000).read
    assert check_git_credentials("https://git.example.com:8443/repo.git.git", username, "token") == (True, "")
    dns.assert_called_once_with("git.example.com", 8443, type=socket.SOCK_STREAM)
    assert ctor.call_args.args == (ip, 8443)
    assert ctor.call_args.kwargs["server_hostname"] == "git.example.com"
    assert ctor.call_args.kwargs["cert_reqs"] == "CERT_REQUIRED"
    connection.request.assert_called_once_with(
        "GET",
        "/repo.git.git/info/refs?service=git-upload-pack",
        headers={
            "Host": "git.example.com:8443",
            "authorization": "Basic " + b64encode(f"{username}:token".encode()).decode(),
        },
        preload_content=False,
        decode_content=False,
    )
    response.read.assert_called_once_with(64)
    response.close.assert_called_once()
    connection.close.assert_called_once()


def test_http_ipv6(mocker, dns, connection):
    dns.return_value = addresses("fd12::1")
    ctor = mocker.patch("apigateway.common.git.HTTPConnection", return_value=connection)
    connection.getresponse.return_value.read.side_effect = BytesIO(b"001d# service=git-upload-pack0000").read
    assert check_git_credentials("http://[fd12::1]:8080/repo;variant.git", "", "token") == (True, "")
    assert ctor.call_args.args == ("fd12::1", 8080)
    assert 0 < ctor.call_args.kwargs["timeout"] <= 10
    assert connection.request.call_args.kwargs["headers"]["Host"] == "[fd12::1]:8080"
    assert connection.request.call_args.args[1] == "/repo;variant.git/info/refs?service=git-upload-pack"


@pytest.mark.parametrize("status", [201, 204, 301, 302, 303, 304, 307, 308, 400, 401, 403, 429, 500, 502, 503])
def test_http_failure_never_follows_redirect_or_reads_body(connection, status):
    response = connection.getresponse.return_value
    response.status = status
    response.headers["Location"] = "https://other.example.com/secret"
    assert check_git_credentials(REPO_URL, "user", "token") == (False, "http_error")
    connection.request.assert_called_once()
    response.read.assert_not_called()
    response.close.assert_called_once()


@pytest.mark.parametrize(
    "fallback_status, expected",
    [(200, (True, "")), (404, (False, "http_error")), (301, (False, "http_error"))],
)
def test_probe_suffixless_path_after_not_found(mocker, dns, connection, fallback_status, expected):
    first = mocker.Mock()
    first_response = first.getresponse.return_value
    first_response.status = 404
    fallback_response = connection.getresponse.return_value
    fallback_response.status = fallback_status
    ctor = mocker.patch("apigateway.common.git.HTTPSConnection", side_effect=[first, connection])

    assert check_git_credentials(REPO_URL, "user", "token") == expected

    dns.assert_called_once_with("git.example.com", 443, type=socket.SOCK_STREAM)
    assert [call.args for call in ctor.call_args_list] == [("10.1.2.3", 443)] * 2
    assert all(call.kwargs["server_hostname"] == "git.example.com" for call in ctor.call_args_list)
    assert all(call.kwargs["cert_reqs"] == "CERT_REQUIRED" for call in ctor.call_args_list)
    first.request.assert_called_once()
    connection.request.assert_called_once()
    assert first.request.call_args.args == ("GET", "/repo.git/info/refs?service=git-upload-pack")
    assert connection.request.call_args.args == ("GET", "/repo/info/refs?service=git-upload-pack")
    assert connection.request.call_args.kwargs == first.request.call_args.kwargs
    first_response.read.assert_not_called()
    first_response.close.assert_called_once()
    first.close.assert_called_once()
    fallback_response.close.assert_called_once()
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    "content_type,body",
    [
        ("text/html", ADVERTISEMENT),
        (CONTENT_TYPE, b"<html>login</html>"),
        (CONTENT_TYPE, b""),
        ("", b""),
        ("application/x-git-receive-pack-advertisement", ADVERTISEMENT),
    ],
)
def test_invalid_git_response(connection, content_type, body):
    response = connection.getresponse.return_value
    response.headers["Content-Type"] = content_type
    response.read.side_effect = BytesIO(body).read
    assert check_git_credentials(REPO_URL, "user", "token") == (False, "invalid_response")


@pytest.mark.parametrize("error", [TimeoutError, BadStatusLine, urllib3.exceptions.SSLError, OSError])
def test_request_error(connection, caplog, error):
    connection.request.side_effect = error("secret")
    assert check_git_credentials(REPO_URL, "user", "token") == (False, "request_failed")
    assert "secret" not in caplog.text
    connection.close.assert_called_once()


def test_dns_failure(dns, connection):
    dns.side_effect = socket.gaierror()
    assert check_git_credentials(REPO_URL, "", "token") == (False, "request_failed")
    connection.request.assert_not_called()


def test_proxy_not_bypassed(mocker, connection):
    mocker.patch("requests.utils.get_environ_proxies", return_value={"https": "http://proxy.example.com"})
    assert check_git_credentials(REPO_URL, "", "token") == (False, "proxy_unsupported")
    connection.request.assert_not_called()


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://[invalid/secret.git",
        "https://user:password@git.example.com/repo.git",
        "https://git.example.com/repo.git?token=secret#fragment",
    ],
)
def test_invalid_repository_url(dns, url):
    assert check_git_credentials(url, "", "token") == (False, "request_failed")
    dns.assert_not_called()


def test_fallback_only_before_request(mocker, dns, connection):
    dns.return_value = addresses("fd12::1", "10.1.2.3")
    first = mocker.Mock()
    first.connect.side_effect = urllib3.exceptions.ConnectTimeoutError()
    ctor = mocker.patch("apigateway.common.git.HTTPSConnection", side_effect=[first, connection])
    assert check_git_credentials(REPO_URL, "", "token") == (True, "")
    assert [call.args[0] for call in ctor.call_args_list] == ["fd12::1", "10.1.2.3"]
    first.close.assert_called_once()
    first.request.assert_not_called()
    connection.request.assert_called_once()


def test_http_wire_response(mocker, dns):
    # 使用本地 socket 对，覆盖真实 HTTP 请求头和响应流读取，不访问外部服务。
    client, server = socket.socketpair()
    with client, server:
        mocker.patch("urllib3.util.connection.create_connection", return_value=client)
        server.sendall(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/x-git-upload-pack-advertisement\r\n"
            b"Content-Length: 1000000\r\n\r\n" + ADVERTISEMENT + b"x" * 64
        )
        assert check_git_credentials("http://git.example.com/repo.git", "user", "token") == (True, "")
        request = server.recv(4096)
        assert request.startswith(b"GET /repo.git/info/refs?service=git-upload-pack HTTP/1.1\r\n")
        assert b"Host: git.example.com\r\n" in request
        assert b"authorization: Basic dXNlcjp0b2tlbg==\r\n" in request


def test_international_hostname_matches_requests(dns, connection):
    assert check_git_credentials("https://straße.example/repo.git", "", "token") == (True, "")
    dns.assert_called_once_with("xn--strae-oqa.example", 443, type=socket.SOCK_STREAM)
    assert connection.request.call_args.kwargs["headers"]["Host"] == "xn--strae-oqa.example"


def test_forbidden_absolute_dns_name(settings, dns, connection):
    settings.FORBIDDEN_HOSTS = ["git.example.com:443"]
    assert check_git_credentials("https://git.example.com./repo.git", "", "token") == (False, "address_rejected")
    dns.assert_not_called()
    connection.request.assert_not_called()
