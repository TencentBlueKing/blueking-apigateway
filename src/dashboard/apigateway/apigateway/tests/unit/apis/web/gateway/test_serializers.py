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
from django.http import QueryDict
from rest_framework.exceptions import ValidationError

from apigateway.apis.web.gateway.serializers import (
    GatewayAPIDocMaintainerSLZ,
    GatewayCreateInputSLZ,
    GatewayUpdateStatusInputSLZ,
    ProgrammableGatewayGitInfoSLZ,
)


class TestGatewayAPIDocMaintainerSLZ:
    @pytest.mark.parametrize(
        "data, expected, will_error",
        [
            (
                {
                    "type": "",
                    "contacts": [],
                    "service_account": {
                        "name": "",
                        "link": "",
                    },
                },
                {
                    "type": "",
                    "contacts": [],
                    "service_account": {
                        "name": "",
                        "link": "",
                    },
                },
                False,
            ),
            (
                {
                    "type": "user",
                    "contacts": ["admin1", "admin2", "admin3"],
                    "service_account": {
                        "name": "",
                        "link": "",
                    },
                },
                {
                    "type": "user",
                    "contacts": ["admin1", "admin2", "admin3"],
                    "service_account": {
                        "name": "",
                        "link": "",
                    },
                },
                False,
            ),
            (
                {
                    "type": "service_account",
                    "contacts": [],
                    "service_account": {
                        "name": "admin1",
                        "link": "wxwork://message?xxx",
                    },
                },
                {
                    "type": "service_account",
                    "contacts": [],
                    "service_account": {
                        "name": "admin1",
                        "link": "wxwork://message?xxx",
                    },
                },
                False,
            ),
            (
                {
                    "type": "user",
                    "contacts": [],
                    "service_account": {
                        "name": "",
                        "link": "",
                    },
                },
                None,
                True,
            ),
            (
                {
                    "type": "service_account",
                    "contacts": [],
                    "service_account": {
                        "name": "",
                        "link": "wxwork://message?xxx",
                    },
                },
                None,
                True,
            ),
            (
                {
                    "type": "service_account",
                    "contacts": [],
                    "service_account": {
                        "name": "admin",
                        "link": "",
                    },
                },
                None,
                True,
            ),
            (
                {
                    "type": "service_account",
                    "contacts": [],
                    "service_account": {
                        "name": "admin",
                        "link": "wxxxwork://message?xxx",
                    },
                },
                None,
                True,
            ),
        ],
    )
    def test_validate(self, data, expected, will_error):
        slz = GatewayAPIDocMaintainerSLZ(data=data)

        if not will_error:
            slz.is_valid(raise_exception=True)
            assert slz.validated_data == expected
            return

        with pytest.raises(ValidationError):
            slz.is_valid(raise_exception=True)


class TestGatewayUpdateStatusInputSLZ:
    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {
                    "status": 0,
                },
                {
                    "status": 0,
                },
            ),
            # input include is_public
            (
                {
                    "status": 1,
                    "is_public": True,
                },
                {
                    "status": 1,
                },
            ),
            # status invalid
            (
                {
                    "status": 100,
                },
                None,
            ),
        ],
    )
    def test_validate(self, data, expected):
        slz = GatewayUpdateStatusInputSLZ(data=data)
        slz.is_valid()

        if expected is None:
            assert slz.errors
            return

        assert slz.validated_data == expected


class TestProgrammableGatewayGitInfoSLZ:
    def test_valid_http_git_repo(self):
        data = {"repository": "http://github.com/user/repo.git", "account": "user", "password": "pass"}
        slz = ProgrammableGatewayGitInfoSLZ(data=data)
        assert slz.is_valid()

    def test_missing_git_suffix(self):
        data = {"repository": "https://github.com/user/repo", "account": "user", "password": "pass"}
        slz = ProgrammableGatewayGitInfoSLZ(data=data)
        with pytest.raises(ValidationError) as e:
            slz.is_valid(raise_exception=True)
        assert "必须以 .git 结尾" in str(e.value)

    @pytest.mark.parametrize(
        "repository",
        [
            "",
            "https://user:pass@git.example.com/project.git",
            "https://git.example.com/project?ref=main.git",
            "https://git.example.com/project#ref.git",
            "https://git.example.com:65536/project.git",
            "https://git.example.com:0/project.git",
            "https://git.example.com:/project.git",
        ],
    )
    def test_invalid_repository(self, repository):
        slz = ProgrammableGatewayGitInfoSLZ(data={"repository": repository, "account": "", "password": ""})
        assert not slz.is_valid()
        assert "repository" in slz.errors

    @pytest.mark.parametrize("kind", ["0", "1", "2"])
    def test_nested_form_input(self, settings, kind):
        settings.EDITION = "ee"
        data = QueryDict(mutable=True)
        data.update(
            {
                "kind": kind,
                "name": "bkai-demo" if kind == "2" else "demo",
                "tenant_mode": "single",
                "tenant_id": "default",
                "programmable_gateway_git_info.repository": "",
                "programmable_gateway_git_info.account": "",
                "programmable_gateway_git_info.password": "",
            }
        )
        slz = GatewayCreateInputSLZ(context={"created_by": "admin"})
        if kind == "1":
            with pytest.raises(ValidationError) as exc:
                slz.to_internal_value(data)
            assert "repository" in exc.value.detail["programmable_gateway_git_info"]
        else:
            assert "programmable_gateway_git_info" not in slz.to_internal_value(data)
