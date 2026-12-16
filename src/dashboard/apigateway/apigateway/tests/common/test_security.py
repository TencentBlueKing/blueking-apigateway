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

import runpy
from unittest.mock import patch

from apigateway.common.security import is_forbidden_host
from apigateway.conf import default


class TestIsForbiddenHost:
    """Test cases for is_forbidden_host function"""

    def test_default_forbidden_hosts(self):
        assert is_forbidden_host("LOCALHOST:8000")
        assert is_forbidden_host("169.254.169.254:80")
        assert not is_forbidden_host("10.0.0.1:8080")
        assert not is_forbidden_host("[fd00::1]:8080")

    def test_custom_forbidden_hosts(self, settings, monkeypatch):
        monkeypatch.setenv("FORBIDDEN_HOSTS", "Blocked.example.com,example.com:8443")
        settings.FORBIDDEN_HOSTS = runpy.run_path(default.__file__)["FORBIDDEN_HOSTS"]
        assert is_forbidden_host("LOCALHOST:8000")
        assert is_forbidden_host("169.254.169.254:80")
        assert is_forbidden_host("blocked.example.com:443")
        assert is_forbidden_host("EXAMPLE.COM:8443")
        assert not is_forbidden_host("example.com:443")

    def test_local_addresses_are_always_forbidden(self, settings):
        settings.FORBIDDEN_HOSTS = []
        assert is_forbidden_host("127.0.0.2:8080")
        assert is_forbidden_host("0.0.0.0")
        assert is_forbidden_host("::1")
        assert is_forbidden_host("[::]:8080")
        assert is_forbidden_host("[::ffff:127.0.0.1]:8080")

    @patch("apigateway.common.security.settings")
    def test_hosts_with_forbidden_ports(self, mock_settings):
        """Test hosts with ports that are in FORBIDDEN_PORTS"""
        # Mock FORBIDDEN_PORTS to contain common forbidden ports
        mock_settings.FORBIDDEN_PORTS = [22, 3306]
        mock_settings.FORBIDDEN_HOSTS = ["localhost", "127.0.0.1", "0.0.0.0"]

        test_cases = [
            ("example.com", False),
            ("example.com:abc", True),
            ("example.com:22", True),
            ("192.168.1.1:3306", True),
            ("[2001:4860:4860::8888]:22", True),
            ("app.example.com:8080", False),
            ("2001:4860:4860::8888", False),
            ("localhost", True),
            ("LOCALHOST", True),
            ("127.0.0.1", True),
            ("0.0.0.0", True),
        ]

        for host, expected in test_cases:
            assert is_forbidden_host(host) == expected
