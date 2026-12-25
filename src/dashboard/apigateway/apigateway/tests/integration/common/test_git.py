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

import pytest

from apigateway.common.git import check_git_credentials

pytestmark = pytest.mark.no_meta_schema

ADVERTISEMENT = b"001e# service=git-upload-pack\n00000000"


def test_http_wire_response(mocker):
    # 使用本地 socket 对，覆盖真实 HTTP 请求头和响应流读取，不访问外部服务。
    mocker.patch("requests.utils.get_environ_proxies", return_value={})
    mocker.patch("socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 443))])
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
