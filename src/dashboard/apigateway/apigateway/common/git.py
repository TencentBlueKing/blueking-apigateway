#  -*- coding: utf-8 -*-
#  #
#  TencentBlueKing is pleased to support the open source community by making
#  蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
#  Copyright (C) Tencent. All rights reserved.
#  Licensed under the MIT License (the "License"); you may not use this file except
#  in compliance with the License. You may obtain a copy of the License at
#  #
#      http://opensource.org/licenses/MIT
#  #
#  Unless required by applicable law or agreed to in writing, software distributed under
#  the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
#  either express or implied. See the License for the specific language governing permissions and
#  limitations under the License.
#  #
#  We undertake not to change the open source license (MIT license) applicable
#  to the current version of the project delivered to anyone in the future.
#  #
import os
import socket
import time
from contextlib import closing
from http.client import HTTPException
from ipaddress import IPv6Address, ip_address
from urllib.parse import SplitResult, quote, urlsplit

import idna
import requests.utils
import urllib3
from urllib3.connection import HTTPConnection, HTTPSConnection

from apigateway.common.security import is_forbidden_host

# 不在链路本地网段内的云平台特殊服务地址。
_METADATA_ADDRESSES = {"100.100.100.200", "fd00:ec2::254", "168.63.129.16"}
_GIT_PREFIXES = (b"001e# service=git-upload-pack\n0000", b"001d# service=git-upload-pack0000")


def parse_git_repository(url: str) -> SplitResult:
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.port == 0
        or parsed.netloc.endswith(":")
        or "%" in parsed.netloc
        or any(char in url for char in "?#\\\r\n\t")
        or not parsed.path.endswith(".git")
    ):
        raise ValueError("invalid Git repository URL")
    return parsed


def _authority(host: str, port: int | None) -> str:
    name = f"[{host}]" if ":" in host else host
    return f"{name}:{port}" if port is not None else name


def _resolve_git_host(host: str, port: int) -> list[str]:
    if is_forbidden_host(_authority(host, port)) or is_forbidden_host(_authority(host.removesuffix("."), port)):
        return []

    addresses = []
    for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        address = ip_address(item[4][0])
        if isinstance(address, IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if (
            address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or str(address) in _METADATA_ADDRESSES
            or is_forbidden_host(_authority(str(address), port))
        ):
            return []
        addresses.append(str(address))
    return addresses


def _connect(host: str, port: int, addresses: list[str], *, https: bool, deadline: float) -> HTTPConnection:
    # 双栈域名允许在建连失败时尝试下一个已校验的 IP，共用连接超时预算。
    for address in addresses:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if https:
            ca = (
                os.environ.get("REQUESTS_CA_BUNDLE")
                or os.environ.get("CURL_CA_BUNDLE")
                or requests.utils.DEFAULT_CA_BUNDLE_PATH
            )
            connection = HTTPSConnection(
                address,
                port,
                timeout=remaining,
                server_hostname=host,
                cert_reqs="CERT_REQUIRED",
                ca_certs=None if os.path.isdir(ca) else ca,
                ca_cert_dir=ca if os.path.isdir(ca) else None,
            )
        else:
            connection = HTTPConnection(address, port, timeout=remaining)

        try:
            connection.connect()
        except urllib3.exceptions.NewConnectionError, urllib3.exceptions.ConnectTimeoutError:
            connection.close()
            continue
        except Exception:
            connection.close()
            raise
        return connection
    raise TimeoutError("Git connection failed")


def check_git_credentials(repo_url: str, username: str, token: str) -> tuple[bool, str]:
    """仅返回成功标志和供日志使用的失败类别。"""
    try:
        parsed = parse_git_repository(repo_url)
        host = parsed.hostname or ""
        # 与 Requests 一致，避免国际化域名按 IDNA 2003 转换后指向其他主机。
        if not host.isascii():
            host = idna.encode(host, uts46=True).decode("ascii")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        # 代理可能重新解析域名，也不能绕过部署方配置的出站代理。
        if requests.utils.select_proxy(repo_url, requests.utils.get_environ_proxies(repo_url)):
            return False, "proxy_unsupported"
        addresses = _resolve_git_host(host, port)
        if not addresses:
            return False, "address_rejected"

        # 直接连接已校验的 IP，保留原始 Host、SNI 和证书校验域名。
        headers = urllib3.make_headers(basic_auth=f"{username}:{token}")
        headers["Host"] = _authority(host, parsed.port)
        deadline = time.monotonic() + 10
        # 仅当原路径返回 404 时尝试无后缀路径。两次探测共用已校验的地址和连接超时预算。
        for repo_path in (parsed.path, parsed.path.removesuffix(".git")):
            path = quote(repo_path, safe="/%:@!$&'()*+,;=-._~")
            target = f"{path}/info/refs?service=git-upload-pack"
            with closing(
                _connect(host, port, addresses, https=parsed.scheme == "https", deadline=deadline)
            ) as connection:
                connection.request("GET", target, headers=headers, preload_content=False, decode_content=False)
                with closing(connection.getresponse()) as response:
                    if response.status == 404:
                        continue
                    if response.status != 200:
                        break
                    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                    if content_type != "application/x-git-upload-pack-advertisement" or not response.read(
                        64
                    ).startswith(_GIT_PREFIXES):
                        return False, "invalid_response"
                    return True, ""
        return False, "http_error"
    except OSError, HTTPException, urllib3.exceptions.HTTPError, ValueError:
        return False, "request_failed"
