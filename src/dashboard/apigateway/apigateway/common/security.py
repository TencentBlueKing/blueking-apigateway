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

from ipaddress import IPv6Address, ip_address
from urllib.parse import urlsplit

from django.conf import settings


def is_forbidden_host(host: str) -> bool:
    """检查主机或主机与端口组合，保留部署方针对特定端口的限制。"""
    forbidden_hosts = {str(item).casefold() for item in settings.FORBIDDEN_HOSTS}
    if host.casefold() in forbidden_hosts:
        return True

    # 调用方也会直接传入不带方括号的 IPv6 地址。
    if host.count(":") > 1 and not host.startswith("["):
        host = f"[{host}]"

    try:
        parsed = urlsplit(f"//{host}")
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return True
    if not hostname or host.endswith(":") or parsed.username is not None:
        return True
    if hostname.casefold() in forbidden_hosts or port == 0 or port in settings.FORBIDDEN_PORTS:
        return True

    try:
        address = ip_address(hostname)
    except ValueError:
        return False

    if isinstance(address, IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_loopback or address.is_unspecified
