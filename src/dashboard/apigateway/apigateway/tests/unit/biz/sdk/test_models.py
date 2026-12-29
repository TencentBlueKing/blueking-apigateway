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

from apigateway.apps.support.models import GatewaySDK
from apigateway.biz.sdk import SDKDocContext
from apigateway.biz.sdk.models import PythonSDK
from apigateway.utils.time import now_datetime


class TestSDKDocContext:
    def test_as_dict(self):
        now = now_datetime()
        context = SDKDocContext(
            gateway_name="foo-bar",
            stage_name="prod",
            resource_name="get_color",
            bk_api_url_tmpl="http://{api_name}.example.com",
            sdk_created_time=now,
        )
        result = context.as_dict()

        assert result["sdk_created_time"] == now
        assert result["gateway_name_with_underscore"] == "foo_bar"


@pytest.mark.parametrize(
    ("project_config", "expected_project"),
    [
        ({}, "bkapi-bp-e2e-docs"),
        ({"pypi_project_name": "bkapi-bp-e-2e-docs"}, "bkapi-bp-e-2e-docs"),
    ],
)
def test_python_sdk_install_command_preserves_legacy_records(project_config, expected_project, settings):
    settings.PYPI_MIRRORS_CONFIG = {"default": {"index_url": "https://pypi.example/simple/"}}
    sdk = PythonSDK(
        instance=GatewaySDK(
            name="bkapi-bp-e2e-docs",
            version_number="1.0.0",
            config={"python": {"repository": "default", **project_config}},
        )
    )

    assert sdk.name == "bkapi-bp-e2e-docs"
    assert (
        sdk.install_command == f"pip install --extra-index-url=https://pypi.example/simple/ {expected_project}==1.0.0"
    )
