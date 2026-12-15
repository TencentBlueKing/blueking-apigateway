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
import datetime
from typing import Optional

import pytest
from ddf import G

from apigateway.apps.mcp_server.constants import MCPServerAppPermissionApplyStatusEnum
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermissionApply
from apigateway.utils.time import now_datetime

pytestmark = pytest.mark.django_db


def _create_apply(
    mcp_server: MCPServer,
    itsm_ticket_id: str,
    status: str = MCPServerAppPermissionApplyStatusEnum.PENDING.value,
    applied_time: Optional[datetime.datetime] = None,
    is_deleted: bool = False,
) -> MCPServerAppPermissionApply:
    return G(
        MCPServerAppPermissionApply,
        mcp_server=mcp_server,
        status=status,
        applied_time=applied_time or now_datetime(),
        itsm_ticket_id=itsm_ticket_id,
        is_deleted=is_deleted,
    )


class TestMCPServerAppPermissionApplyManager:
    def test_filter_pending_itsm_tickets(self, fake_gateway, fake_stage):
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        since = now_datetime() - datetime.timedelta(days=7)

        matched = _create_apply(mcp_server, "ticket-1")
        _create_apply(mcp_server, "")
        _create_apply(mcp_server, "ticket-2", status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value)
        _create_apply(mcp_server, "ticket-3", is_deleted=True)
        _create_apply(mcp_server, "ticket-4", applied_time=since - datetime.timedelta(seconds=1))

        queryset = MCPServerAppPermissionApply.objects.filter_pending_itsm_tickets(since)

        assert list(queryset.values_list("id", flat=True)) == [matched.id]
