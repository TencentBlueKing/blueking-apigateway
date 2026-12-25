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
import pytest

from apigateway.apps.bk_itsm.constants import DEFAULT_ITSM_SYSTEM_CODE
from apigateway.apps.bk_itsm.models import ItsmSystemConfig
from apigateway.apps.mcp_server.models import MCPServer


@pytest.fixture
def permission_server(fake_release, fake_resource1):
    server = MCPServer(
        gateway=fake_release.gateway,
        stage=fake_release.stage,
        name="permission-server",
        status=1,
        is_public=True,
        protocol_type="streamable_http",
    )
    server.update_resource_names([fake_resource1.name], ["list_orders"])
    server.save()
    return server


@pytest.fixture
def ticket_api(settings, mocker):
    """Only substitute the outbound ITSM API. Dashboard must create the pending record and callback token."""
    settings.ENABLE_ITSM4_PERMISSION_APPLY = True
    settings.BK_ITSM4_CALLBACK_ALLOWED_APP_CODES = ["acceptance-itsm"]
    ItsmSystemConfig.objects.create(
        system_code=DEFAULT_ITSM_SYSTEM_CODE,
        itsm_system_id="dashboard",
        system_token="test-system-token",
        workflow_key_map={"gateway": "gateway-flow", "resource": "resource-flow", "mcp_server": "mcp-flow"},
        is_registered=True,
    )
    return mocker.patch("apigateway.components.bkitsm._call_bkitsm_api", return_value={"id": "acceptance-ticket"})
