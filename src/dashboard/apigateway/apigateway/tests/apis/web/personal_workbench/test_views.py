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

import fakeredis
import pytest
from ddf import G
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils.translation import override

from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.bk_itsm.constants import DEFAULT_ITSM_SYSTEM_CODE
from apigateway.apps.bk_itsm.models import ItsmSystemConfig
from apigateway.apps.mcp_server.constants import MCPServerAppPermissionApplyStatusEnum, MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermissionApply
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum
from apigateway.apps.permission.models import AppPermissionApply, AppPermissionApplyStatus, AppPermissionRecord
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.bk_itsm import ITSM_PERMISSION_APPROVAL_HANDLER, ItsmCallbackResultHandler
from apigateway.common.error_codes import error_codes
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Gateway, Resource, Stage
from apigateway.utils.time import now_datetime, timestamp

pytestmark = pytest.mark.django_db


FAKE_USERNAME = "admin"


@pytest.mark.parametrize("kind", ["gateway", "mcp"])
@pytest.mark.parametrize("source", ["pending", "applied"])
@pytest.mark.parametrize(
    ("multi_tenant", "tenant_mode", "expected_tenant"),
    [(True, "global", "system"), (True, "single", "tenant-a"), (False, "single", "default")],
)
@pytest.mark.parametrize("lookup_result", ["found", "missing", "error"])
def test_approver_display_names(
    request_view,
    fake_gateway,
    make_mcp_server,
    fake_request,
    settings,
    mocker,
    kind,
    source,
    multi_tenant,
    tenant_mode,
    expected_tenant,
    lookup_result,
):
    """审批人按网关成员租户转换，保留顺序，并在查询失败时回退账号。"""
    settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
    fake_gateway.tenant_mode = tenant_mode
    fake_gateway.tenant_id = "tenant-a" if multi_tenant else "default"
    fake_gateway.save()
    user = fake_request.user
    user.tenant_id = expected_tenant if source == "pending" else fake_gateway.tenant_id
    G(GatewayMember, gateway=fake_gateway, username="operator", role=GatewayRoleEnum.OPERATOR.value)
    mocker.patch(
        "apigateway.biz.permission.ResourcePermissionHandler.convert_applied_by_to_display_name",
        return_value=FAKE_USERNAME,
    )
    query_names = mocker.patch("apigateway.components.bkuser.query_display_names_cached")
    if lookup_result == "error":
        query_names.side_effect = RuntimeError("bk-user unavailable")
    else:
        # 逆序返回，且缺少 operator，验证映射保持输入顺序并逐个回退。
        query_names.return_value = (
            [{"bk_username": "admin", "display_name": "管理员"}]
            if lookup_result == "missing"
            else [
                {"bk_username": "operator", "display_name": "运营人员"},
                {"bk_username": "admin", "display_name": "管理员"},
            ]
        )
    if kind == "mcp":
        model = MCPServerAppPermissionApply
        relation = {"mcp_server": make_mcp_server(fake_gateway)}
    else:
        model = AppPermissionApply if source == "pending" else AppPermissionRecord
        relation = {"gateway": fake_gateway}
    for _ in range(2):
        G(model, **relation, bk_app_code="app1", applied_by=FAKE_USERNAME, status=ApplyStatusEnum.PENDING.value)

    response = request_view(method="GET", view_name=f"workbench.permissions.{kind}.{source}", user=user)

    assert response.status_code == 200
    rows = response.json()["data"]["results"]
    assert len(rows) == 2
    expected = ["admin", "operator"]
    if multi_tenant and lookup_result == "found":
        expected = ["管理员", "运营人员"]
    elif multi_tenant and lookup_result == "missing":
        expected = ["管理员", "operator"]
    assert all(row["approvers"] == expected for row in rows)
    if multi_tenant:
        query_names.assert_called_once_with(expected_tenant, "admin,operator")
    else:
        query_names.assert_not_called()


@pytest.fixture
def fake_other_gateway(faker):
    """创建一个当前用户不是 maintainer 的网关"""
    gateway = G(
        Gateway,
        name=faker.pystr(),
        status=GatewayStatusEnum.ACTIVE.value,
        is_public=True,
        tenant_mode="single",
        tenant_id="default",
    )
    G(
        GatewayMember,
        gateway=gateway,
        username="other_user",
        role=GatewayRoleEnum.ADMINISTRATOR.value,
    )
    return gateway


@pytest.fixture
def fake_substring_gateway(faker):
    """创建一个 maintainer 包含当前用户名子串的网关（superadmin 包含 admin），用于验证精确匹配"""
    gateway = G(
        Gateway,
        name=faker.pystr(),
        status=GatewayStatusEnum.ACTIVE.value,
        is_public=True,
        tenant_mode="single",
        tenant_id="default",
    )
    G(
        GatewayMember,
        gateway=gateway,
        username="superadmin",
        role=GatewayRoleEnum.ADMINISTRATOR.value,
    )
    return gateway


@pytest.fixture
def fake_mcp_server(fake_gateway, fake_stage, faker):
    """创建一个 MCP Server"""
    fake_gateway.status = GatewayStatusEnum.ACTIVE.value
    fake_gateway.save()
    fake_stage.status = StageStatusEnum.ACTIVE.value
    fake_stage.save()

    return G(
        MCPServer,
        name=faker.pystr()[:20],
        gateway=fake_gateway,
        stage=fake_stage,
        status=MCPServerStatusEnum.ACTIVE.value,
        description=faker.pystr(),
        is_public=True,
        _resource_names="resource1;resource2",
    )


@pytest.fixture
def make_mcp_server(faker):
    """创建指定网关下的 MCP Server"""

    def _make_mcp_server(gateway):
        stage = G(
            Stage,
            gateway=gateway,
            status=StageStatusEnum.ACTIVE.value,
            name=faker.pystr()[:20],
            description=faker.pystr(),
        )
        return G(
            MCPServer,
            name=faker.pystr()[:20],
            gateway=gateway,
            stage=stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            description=faker.pystr(),
            is_public=True,
            _resource_names="resource1;resource2",
        )

    return _make_mcp_server


# ==================== 筛选下拉选项 - 网关 ====================


class TestWorkbenchGatewayFilterOptionListApi:
    def test_pending_returns_gateways_from_pending_applies(self, request_view, fake_gateway):
        """pending 类型：返回我的待办权限列表关联的网关"""
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "pending"},
        )
        result = resp.json()

        assert resp.status_code == 200
        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id in gateway_ids

    def test_pending_excludes_gateways_without_pending_apply(self, request_view, fake_gateway):
        """pending 类型：不返回没有待审批申请的网关"""
        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "pending"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id not in gateway_ids

    def test_pending_excludes_non_maintainer_gateways(self, request_view, fake_other_gateway):
        """pending 类型：不返回非 maintainer 的网关"""
        G(
            AppPermissionApply,
            gateway=fake_other_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "pending"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_other_gateway.id not in gateway_ids

    def test_applied_returns_gateways_from_my_applies(self, request_view, fake_gateway, fake_other_gateway):
        """applied 类型：返回当前用户申请过的网关（即使不是 maintainer）"""
        G(
            AppPermissionRecord,
            gateway=fake_other_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "applied"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_other_gateway.id in gateway_ids
        # 没有申请过的网关不应出现
        assert fake_gateway.id not in gateway_ids

    def test_handled_returns_gateways_from_my_handled_records(self, request_view, fake_gateway):
        """handled 类型：返回当前用户处理过的网关"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "handled"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id in gateway_ids

    def test_handled_returns_itsm_records_for_maintainer(self, request_view, fake_gateway, fake_other_gateway):
        """handled 类型：ITSM 回调无实际审批人，返回当前用户维护网关下的 ITSM 已办记录"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
        )
        G(
            AppPermissionRecord,
            gateway=fake_other_gateway,
            bk_app_code="app2",
            applied_by="applicant2",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "handled"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id in gateway_ids
        assert fake_other_gateway.id not in gateway_ids

    def test_default_type_is_pending(self, request_view, fake_gateway):
        """默认 type 为 pending"""
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
        )
        result = resp.json()

        assert resp.status_code == 200
        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id in gateway_ids

    def test_no_pagination(self, request_view):
        """下拉选项不分页，响应为标准格式 {"data": [...]}"""
        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert isinstance(result["data"], list)

    def test_invalid_type_returns_400(self, request_view):
        """传入无效 type 值应返回 400"""
        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "invalid_value"},
        )
        assert resp.status_code == 400

    def test_applied_deduplicates_multiple_applies(self, request_view, fake_gateway, fake_other_gateway):
        """applied 类型：同一网关多条申请记录应去重"""
        for _ in range(3):
            G(
                AppPermissionRecord,
                gateway=fake_other_gateway,
                bk_app_code="app1",
                applied_by=FAKE_USERNAME,
                applied_time=now_datetime(),
                status=ApplyStatusEnum.PENDING.value,
            )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "applied"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert gateway_ids.count(fake_other_gateway.id) == 1

    def test_pending_sorted_by_name(self, request_view, fake_gateway, faker):
        """pending 类型：结果应按名称排序"""
        gw_z = G(
            Gateway,
            name="z_gateway",
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
            tenant_mode="single",
            tenant_id="default",
        )
        gw_a = G(
            Gateway,
            name="a_gateway",
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
            tenant_mode="single",
            tenant_id="default",
        )
        for gateway in [gw_z, gw_a]:
            G(
                GatewayMember,
                gateway=gateway,
                username=FAKE_USERNAME,
                role=GatewayRoleEnum.ADMINISTRATOR.value,
            )
            G(
                AppPermissionApply,
                gateway=gateway,
                bk_app_code="app1",
                applied_by="applicant1",
                status=ApplyStatusEnum.PENDING.value,
            )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.gateways",
            data={"type": "pending"},
        )
        result = resp.json()

        names = [item["name"] for item in result["data"]]
        assert names.index("a_gateway") < names.index("z_gateway")


# ==================== 筛选下拉选项 - MCP Server ====================


class TestWorkbenchMCPServerFilterOptionListApi:
    def test_pending_returns_mcp_servers_from_pending_applies(self, request_view, fake_gateway, fake_mcp_server):
        """pending 类型：返回我的待办权限列表关联的 MCP Server"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "pending"},
        )
        result = resp.json()

        assert resp.status_code == 200
        mcp_ids = [item["id"] for item in result["data"]]
        assert fake_mcp_server.id in mcp_ids
        # 验证返回了 gateway_id 和 gateway_name
        mcp_item = next(item for item in result["data"] if item["id"] == fake_mcp_server.id)
        assert mcp_item["gateway_id"] == fake_gateway.id
        assert mcp_item["gateway_name"] == fake_gateway.name

    def test_pending_excludes_mcp_servers_without_pending_apply(self, request_view, fake_mcp_server):
        """pending 类型：不返回没有待审批申请的 MCP Server"""
        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "pending"},
        )
        result = resp.json()

        mcp_ids = [item["id"] for item in result["data"]]
        assert fake_mcp_server.id not in mcp_ids

    def test_pending_excludes_non_maintainer_mcp_servers(self, request_view, fake_other_gateway, make_mcp_server):
        """pending 类型：不返回非 maintainer 网关下存在待审批申请的 MCP Server"""
        mcp_server = make_mcp_server(fake_other_gateway)
        G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "pending"},
        )
        result = resp.json()

        mcp_ids = [item["id"] for item in result["data"]]
        assert mcp_server.id not in mcp_ids

    def test_applied_returns_mcp_servers_from_my_applies(self, request_view, fake_gateway, fake_mcp_server):
        """applied 类型：返回当前用户申请过的 MCP Server"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "applied"},
        )
        result = resp.json()

        mcp_ids = [item["id"] for item in result["data"]]
        assert fake_mcp_server.id in mcp_ids
        mcp_item = next(item for item in result["data"] if item["id"] == fake_mcp_server.id)
        assert mcp_item["gateway_id"] == fake_gateway.id
        assert mcp_item["gateway_name"] == fake_gateway.name

    def test_handled_returns_mcp_servers_from_my_handled(self, request_view, fake_gateway, fake_mcp_server):
        """handled 类型：返回当前用户处理过的 MCP Server"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "handled"},
        )
        result = resp.json()

        mcp_ids = [item["id"] for item in result["data"]]
        assert fake_mcp_server.id in mcp_ids
        mcp_item = next(item for item in result["data"] if item["id"] == fake_mcp_server.id)
        assert mcp_item["gateway_id"] == fake_gateway.id
        assert mcp_item["gateway_name"] == fake_gateway.name

    def test_handled_returns_itsm_records_for_maintainer(
        self,
        request_view,
        fake_mcp_server,
        fake_other_gateway,
        make_mcp_server,
    ):
        """handled 类型：ITSM 回调无实际审批人，返回当前用户维护网关下的 MCP Server"""
        other_mcp_server = make_mcp_server(fake_other_gateway)
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=other_mcp_server,
            bk_app_code="app2",
            applied_by="applicant2",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "handled"},
        )
        result = resp.json()

        mcp_ids = [item["id"] for item in result["data"]]
        assert fake_mcp_server.id in mcp_ids
        assert other_mcp_server.id not in mcp_ids

    def test_applied_excludes_deleted(self, request_view, fake_gateway, fake_mcp_server):
        """applied 类型：不返回已删除申请对应的 MCP Server"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=True,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "applied"},
        )
        result = resp.json()

        mcp_ids = [item["id"] for item in result["data"]]
        assert fake_mcp_server.id not in mcp_ids

    def test_invalid_type_returns_400(self, request_view):
        """传入无效 type 值应返回 400"""
        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "invalid_value"},
        )
        assert resp.status_code == 400

    def test_applied_deduplicates_multiple_applies(self, request_view, fake_gateway, fake_mcp_server):
        """applied 类型：同一 MCP Server 多条申请记录应去重"""
        for _ in range(3):
            G(
                MCPServerAppPermissionApply,
                mcp_server=fake_mcp_server,
                bk_app_code="app1",
                applied_by=FAKE_USERNAME,
                applied_time=now_datetime(),
                status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
                is_deleted=False,
            )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_servers",
            data={"type": "applied"},
        )
        result = resp.json()

        mcp_ids = [item["id"] for item in result["data"]]
        assert mcp_ids.count(fake_mcp_server.id) == 1


# ==================== 筛选下拉选项 - MCP Server 维度网关 ====================


class TestWorkbenchMCPGatewayFilterOptionListApi:
    def test_pending_returns_gateways_from_pending_mcp_applies(self, request_view, fake_gateway, fake_mcp_server):
        """pending 类型：返回我的待办权限列表关联的网关"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_gateways",
            data={"type": "pending"},
        )
        result = resp.json()

        assert resp.status_code == 200
        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id in gateway_ids

    def test_pending_excludes_gateways_without_pending_mcp_apply(self, request_view, fake_gateway):
        """pending 类型：不返回没有待审批 MCP 申请的网关"""
        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_gateways",
            data={"type": "pending"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id not in gateway_ids

    def test_pending_excludes_non_maintainer_gateways(self, request_view, fake_other_gateway, make_mcp_server):
        """pending 类型：不返回非 maintainer 网关下存在待审批 MCP 申请的网关"""
        mcp_server = make_mcp_server(fake_other_gateway)
        G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_gateways",
            data={"type": "pending"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_other_gateway.id not in gateway_ids

    def test_applied_returns_gateways_from_mcp_applies(self, request_view, fake_gateway, fake_mcp_server):
        """applied 类型：返回当前用户 MCP 申请关联的网关"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_gateways",
            data={"type": "applied"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id in gateway_ids

    def test_handled_returns_gateways_from_mcp_handled(self, request_view, fake_gateway, fake_mcp_server):
        """handled 类型：返回当前用户处理过的 MCP 申请关联的网关"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_gateways",
            data={"type": "handled"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id in gateway_ids

    def test_handled_returns_itsm_records_for_maintainer(self, request_view, fake_mcp_server, fake_other_gateway):
        """handled 类型：ITSM 回调无实际审批人，返回当前用户维护网关下的 MCP 记录网关"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_gateways",
            data={"type": "handled"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_mcp_server.gateway_id in gateway_ids
        assert fake_other_gateway.id not in gateway_ids

    def test_applied_excludes_deleted(self, request_view, fake_gateway, fake_mcp_server):
        """applied 类型：不返回已删除申请对应的网关"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=True,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_gateways",
            data={"type": "applied"},
        )
        result = resp.json()

        gateway_ids = [item["id"] for item in result["data"]]
        assert fake_gateway.id not in gateway_ids

    def test_invalid_type_returns_400(self, request_view):
        """传入无效 type 值应返回 400"""
        resp = request_view(
            method="GET",
            view_name="workbench.filter_options.mcp_gateways",
            data={"type": "invalid_value"},
        )
        assert resp.status_code == 400


# ==================== 我的待办计数 ====================


class TestWorkbenchPendingPermissionCountApi:
    def test_count_empty(self, request_view):
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.pending_count",
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "gateways": 0,
            "mcp_servers": 0,
            "total": 0,
        }

    def test_count_gateway_pending(self, request_view, fake_gateway):
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.pending_count",
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "gateways": 1,
            "mcp_servers": 0,
            "total": 1,
        }

    def test_count_mcp_pending(self, request_view, fake_mcp_server):
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.pending_count",
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "gateways": 0,
            "mcp_servers": 1,
            "total": 1,
        }

    def test_count_combines_gateway_and_mcp_pending(self, request_view, fake_gateway, fake_mcp_server):
        for bk_app_code in ["app1", "app2"]:
            G(
                AppPermissionApply,
                gateway=fake_gateway,
                bk_app_code=bk_app_code,
                applied_by="applicant",
                status=ApplyStatusEnum.PENDING.value,
            )
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app3",
            applied_by="applicant",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.pending_count",
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "gateways": 2,
            "mcp_servers": 1,
            "total": 3,
        }

    def test_count_excludes_non_maintainer_gateway(
        self,
        request_view,
        fake_other_gateway,
        make_mcp_server,
    ):
        G(
            AppPermissionApply,
            gateway=fake_other_gateway,
            bk_app_code="app1",
            applied_by="applicant",
            status=ApplyStatusEnum.PENDING.value,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=make_mcp_server(fake_other_gateway),
            bk_app_code="app2",
            applied_by="applicant",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.pending_count",
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "gateways": 0,
            "mcp_servers": 0,
            "total": 0,
        }

    def test_count_excludes_non_pending(self, request_view, fake_gateway, fake_mcp_server):
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant",
            status=ApplyStatusEnum.APPROVED.value,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app2",
            applied_by="applicant",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.pending_count",
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "gateways": 0,
            "mcp_servers": 0,
            "total": 0,
        }

    def test_count_excludes_deleted_mcp_pending(self, request_view, fake_mcp_server):
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=True,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.pending_count",
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "gateways": 0,
            "mcp_servers": 0,
            "total": 0,
        }


# ==================== 我的待办 - API 网关 ====================


class TestWorkbenchPendingGatewayPermissionListApi:
    def test_list(self, request_view, fake_gateway):
        """测试我的待办 - API 网关：当前用户是 maintainer 的网关下有待审批的申请单"""
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            status=ApplyStatusEnum.PENDING.value,
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            reason="need access",
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "app1"
        assert result["data"]["results"][0]["gateway_id"] == fake_gateway.id
        assert result["data"]["results"][0]["gateway_name"] == fake_gateway.name

    def test_list_excludes_non_maintainer_gateway(self, request_view, fake_gateway, fake_other_gateway):
        """测试我的待办 - 不返回非 maintainer 网关的申请"""
        G(
            AppPermissionApply,
            gateway=fake_other_gateway,
            bk_app_code="app2",
            applied_by="applicant2",
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_excludes_substring_maintainer_gateway(self, request_view, fake_substring_gateway):
        """测试我的待办 - 用户名 admin 不应匹配 maintainer 为 superadmin 的网关（子串精确过滤）"""
        G(
            AppPermissionApply,
            gateway=fake_substring_gateway,
            bk_app_code="app_substring",
            applied_by="applicant_sub",
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_excludes_non_pending(self, request_view, fake_gateway):
        """测试我的待办 - 不返回已审批或已驳回的申请"""
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app3",
            applied_by="applicant3",
            status=ApplyStatusEnum.APPROVED.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_filter_by_bk_app_code(self, request_view, fake_gateway):
        """测试我的待办 - 按 bk_app_code 筛选"""
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="target_app",
            applied_by="applicant",
            status=ApplyStatusEnum.PENDING.value,
        )
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="other_app",
            applied_by="applicant",
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
            data={"bk_app_code": "target"},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "target_app"

    def test_list_filter_by_applied_time_range(self, request_view, fake_gateway):
        """测试我的待办 - API 网关按申请时间范围筛选"""
        current_time = now_datetime()
        old_time = current_time - datetime.timedelta(days=2)
        old_apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="old_app",
            applied_by="applicant",
            status=ApplyStatusEnum.PENDING.value,
        )
        AppPermissionApply.objects.filter(id=old_apply.id).update(created_time=old_time)
        current_apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="current_app",
            applied_by="applicant",
            status=ApplyStatusEnum.PENDING.value,
        )
        AppPermissionApply.objects.filter(id=current_apply.id).update(created_time=current_time)

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
            data={
                "time_start": timestamp(current_time - datetime.timedelta(minutes=1)),
                "time_end": timestamp(current_time + datetime.timedelta(minutes=1)),
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "current_app"

    def test_list_invalid_time_range(self, request_view):
        """测试我的待办 - API 网关申请时间范围参数非法"""
        current_time = now_datetime()
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
            data={
                "time_start": timestamp(current_time + datetime.timedelta(minutes=1)),
                "time_end": timestamp(current_time - datetime.timedelta(minutes=1)),
            },
        )

        assert resp.status_code == 400

    def test_list_empty(self, request_view):
        """测试我的待办 - 空数据"""
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0
        assert result["data"]["results"] == []

    def test_list_with_resource_dimension_returns_resources(self, request_view, fake_gateway):
        """资源维度的申请应返回资源详情列表"""
        resource = G(Resource, gateway=fake_gateway, name="get_apis", path="/api/v1/apis/", method="GET")
        apply_obj = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            status=ApplyStatusEnum.PENDING.value,
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
        )
        apply_obj.resource_ids = [resource.id]
        apply_obj.save(update_fields=["_resource_ids"])

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        resources = result["data"]["results"][0]["resources"]
        assert len(resources) == 1
        assert resources[0]["name"] == "get_apis"
        assert resources[0]["path"] == "/api/v1/apis/"
        assert resources[0]["method"] == "GET"

    def test_list_with_gateway_dimension_returns_empty_resources(self, request_view, fake_gateway):
        """网关维度的申请应返回空资源列表"""
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            status=ApplyStatusEnum.PENDING.value,
            grant_dimension=GrantDimensionEnum.API.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["resources"] == []


# ==================== 我的待办 - MCP Server ====================


class TestWorkbenchPendingMCPPermissionListApi:
    def test_list(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的待办 - MCP Server：当前用户是 maintainer 的网关下有待审批的 MCP 申请"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "app1"
        assert result["data"]["results"][0]["mcp_server"]["id"] == fake_mcp_server.id
        assert result["data"]["results"][0]["mcp_server"]["gateway_id"] == fake_gateway.id
        assert result["data"]["results"][0]["mcp_server"]["gateway_name"] == fake_gateway.name

    def test_list_excludes_substring_maintainer_gateway(self, request_view, fake_substring_gateway, fake_stage, faker):
        """测试我的待办 - MCP Server：用户名 admin 不应匹配 maintainer 为 superadmin 的网关"""
        fake_stage.status = StageStatusEnum.ACTIVE.value
        fake_stage.save()

        mcp_server_sub = G(
            MCPServer,
            name=faker.pystr()[:20],
            gateway=fake_substring_gateway,
            stage=fake_stage,
            status=MCPServerStatusEnum.ACTIVE.value,
            description=faker.pystr(),
            is_public=True,
            _resource_names="resource1",
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=mcp_server_sub,
            bk_app_code="app_substring",
            applied_by="applicant_sub",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_excludes_deleted(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的待办 - 不返回已删除的 MCP 申请"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app2",
            applied_by="applicant2",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=True,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_empty(self, request_view):
        """测试我的待办 - MCP Server 空数据"""
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.pending",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0
        assert result["data"]["results"] == []

    def test_list_filter_by_gateway_id(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的待办 - MCP Server 按 gateway_id 筛选"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        # 使用正确的 gateway_id 筛选
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.pending",
            data={"gateway_id": fake_gateway.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1

        # 使用不存在的 gateway_id 筛选
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.pending",
            data={"gateway_id": 99999},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_filter_by_applied_time_range(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的待办 - MCP Server 按申请时间范围筛选"""
        current_time = now_datetime()
        old_time = current_time - datetime.timedelta(days=2)
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="old_app",
            applied_by="applicant",
            applied_time=old_time,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="current_app",
            applied_by="applicant",
            applied_time=current_time,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.pending",
            data={
                "time_start": timestamp(current_time - datetime.timedelta(minutes=1)),
                "time_end": timestamp(current_time + datetime.timedelta(minutes=1)),
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "current_app"

    def test_list_invalid_time_range(self, request_view):
        """测试我的待办 - MCP Server 申请时间范围参数非法"""
        current_time = now_datetime()
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.pending",
            data={
                "time_start": timestamp(current_time + datetime.timedelta(minutes=1)),
                "time_end": timestamp(current_time - datetime.timedelta(minutes=1)),
            },
        )

        assert resp.status_code == 400


# ==================== 我的申请 - API 网关 ====================


class TestWorkbenchMyApplyGatewayPermissionListApi:
    def test_list(self, request_view, fake_gateway, mocker):
        """测试我的申请 - API 网关：返回当前用户提交的申请"""
        mocker.patch(
            "apigateway.service.bk_itsm.ItsmPermissionApplyHelper.build_ticket_url",
            return_value="https://itsm.example.com/ticket-1",
        )
        G(
            GatewayMember,
            gateway=fake_gateway,
            username="operator",
            role=GatewayRoleEnum.OPERATOR.value,
        )
        applied_time = now_datetime()
        record = G(
            AppPermissionRecord,
            id=1001,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=applied_time,
            status=ApplyStatusEnum.PENDING.value,
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            itsm_ticket_id="ticket-1",
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        item = result["data"]["results"][0]
        assert item["id"] == record.id
        assert item["applied_by"] == FAKE_USERNAME
        assert item["approvers"] == ["admin", "operator"]
        assert item["gateway_id"] == fake_gateway.id
        assert item["gateway_name"] == fake_gateway.name
        assert item["applied_time"] == item["created_time"]
        assert item["itsm_ticket_id"] == "ticket-1"
        assert item["itsm_ticket_url"] == "https://itsm.example.com/ticket-1"
        assert "handled_by" not in item

    def test_list_excludes_other_user_apply(self, request_view, fake_gateway):
        """测试我的申请 - 不返回其他用户提交的申请"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app2",
            applied_by="other_user",
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_includes_all_status(self, request_view, fake_gateway):
        """测试我的申请 - 包含各种状态的申请"""
        for status_val in [
            ApplyStatusEnum.PENDING.value,
            ApplyStatusEnum.APPROVED.value,
            ApplyStatusEnum.PARTIAL_APPROVED.value,
            ApplyStatusEnum.REJECTED.value,
            ApplyStatusEnum.CANCELED.value,
        ]:
            G(
                AppPermissionRecord,
                gateway=fake_gateway,
                bk_app_code="app",
                applied_by=FAKE_USERNAME,
                applied_time=now_datetime(),
                status=status_val,
            )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 5
        assert not AppPermissionApply.objects.filter(applied_by=FAKE_USERNAME).exists()

    def test_list_filter_by_status(self, request_view, fake_gateway):
        """测试我的申请 - API 网关按状态筛选"""
        for status_val in [ApplyStatusEnum.PENDING.value, ApplyStatusEnum.APPROVED.value]:
            G(
                AppPermissionRecord,
                gateway=fake_gateway,
                bk_app_code=status_val,
                applied_by=FAKE_USERNAME,
                applied_time=now_datetime(),
                status=status_val,
            )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
            data={"status": ApplyStatusEnum.APPROVED.value},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["status"] == ApplyStatusEnum.APPROVED.value

    def test_list_filter_by_applied_time_range(self, request_view, fake_gateway):
        """测试我的申请 - API 网关按申请时间范围筛选"""
        current_time = now_datetime()
        old_time = current_time - datetime.timedelta(days=2)
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="old_app",
            applied_by=FAKE_USERNAME,
            applied_time=old_time,
            status=ApplyStatusEnum.PENDING.value,
        )
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="current_app",
            applied_by=FAKE_USERNAME,
            applied_time=current_time,
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
            data={
                "time_start": timestamp(current_time - datetime.timedelta(minutes=1)),
                "time_end": timestamp(current_time + datetime.timedelta(minutes=1)),
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "current_app"

    def test_list_with_resource_dimension_returns_resources(self, request_view, fake_gateway):
        """测试我的申请 - 资源维度应返回资源详情列表"""
        resource = G(Resource, gateway=fake_gateway, name="get_apps", path="/api/v1/apps/", method="GET")
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
        )
        record.resource_ids = [resource.id]
        record.save()

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        resources = result["data"]["results"][0]["resources"]
        assert len(resources) == 1
        assert resources[0]["name"] == "get_apps"
        assert resources[0]["path"] == "/api/v1/apps/"
        assert resources[0]["method"] == "GET"

    def test_list_with_gateway_dimension_returns_empty_resources(self, request_view, fake_gateway):
        """测试我的申请 - 网关维度应返回空资源列表"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
            grant_dimension=GrantDimensionEnum.API.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["resources"] == []

    def test_list_ordered_by_applied_time_desc(self, request_view, fake_gateway):
        """测试我的申请 - 默认按申请时间倒序、同时间按 ID 倒序分页"""
        latest_time = now_datetime()
        older_time = latest_time - datetime.timedelta(days=365)

        first_latest = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="latest_first",
            applied_by=FAKE_USERNAME,
            applied_time=latest_time,
            status=ApplyStatusEnum.APPROVED.value,
        )
        second_latest = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="latest_second",
            applied_by=FAKE_USERNAME,
            applied_time=latest_time,
            status=ApplyStatusEnum.PENDING.value,
        )
        older_with_larger_id = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="older_larger_id",
            applied_by=FAKE_USERNAME,
            applied_time=older_time,
            status=ApplyStatusEnum.APPROVED.value,
        )
        assert first_latest.id < second_latest.id < older_with_larger_id.id

        page_1_resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
            data={"limit": 2, "offset": 0},
        )
        page_1 = page_1_resp.json()
        assert page_1_resp.status_code == 200
        assert page_1["data"]["count"] == 3
        assert [item["id"] for item in page_1["data"]["results"]] == [second_latest.id, first_latest.id]

        page_2_resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.applied",
            data={"limit": 2, "offset": 2},
        )
        page_2 = page_2_resp.json()
        assert page_2_resp.status_code == 200
        assert page_2["data"]["count"] == 3
        assert [item["id"] for item in page_2["data"]["results"]] == [older_with_larger_id.id]


class TestWorkbenchMyApplyGatewayPermissionCancelApi:
    def test_cancel_pending_apply(self, request_view, fake_gateway, mocker):
        record = G(
            AppPermissionRecord,
            id=1001,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
        )
        apply = G(
            AppPermissionApply,
            id=2001,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
        )
        G(
            AppPermissionApplyStatus,
            apply=apply,
            gateway=fake_gateway,
            bk_app_code="app1",
            status=ApplyStatusEnum.PENDING.value,
        )
        mocked_record = mocker.patch(
            "apigateway.biz.personal_workbench.permission.Auditor.record_permission_op_success"
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.gateway.applied.cancel",
            path_params={"record_id": record.id},
        )

        assert resp.status_code == 204
        apply.refresh_from_db()
        record.refresh_from_db()
        assert apply.status == ApplyStatusEnum.CANCELED.value
        assert record.status == ApplyStatusEnum.CANCELED.value
        assert record.handled_by == FAKE_USERNAME
        assert record.handled_time is not None
        assert not AppPermissionApplyStatus.objects.filter(apply_id=apply.id).exists()
        mocked_record.assert_called_once()
        assert mocked_record.call_args.kwargs["op_type"] == OpTypeEnum.MODIFY
        assert mocked_record.call_args.kwargs["username"] == FAKE_USERNAME
        assert mocked_record.call_args.kwargs["gateway_id"] == fake_gateway.id
        assert mocked_record.call_args.kwargs["instance_id"] == apply.id
        assert mocked_record.call_args.kwargs["instance_name"] == "app1"
        assert mocked_record.call_args.kwargs["comment"] == "取消权限申请"

    def test_cancel_itsm_apply(self, request_view, fake_gateway, mocker):
        record = G(
            AppPermissionRecord,
            id=1002,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
            itsm_ticket_id="t-001",
        )
        apply = G(
            AppPermissionApply,
            id=2002,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
            itsm_ticket_id="t-001",
        )
        mock_cancel = mocker.patch(
            "apigateway.biz.personal_workbench.permission.ItsmPermissionApplyHelper.cancel_permission_apply_ticket"
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.gateway.applied.cancel",
            path_params={"record_id": record.id},
        )

        assert resp.status_code == 204
        mock_cancel.assert_called_once_with("t-001", FAKE_USERNAME, tenant_id="default")
        apply.refresh_from_db()
        assert apply.status == ApplyStatusEnum.CANCELED.value

    def test_cancel_itsm_apply_uses_gateway_tenant_in_multi_tenant_mode(
        self, request_view, fake_request, fake_gateway, settings, mocker
    ):
        settings.ENABLE_MULTI_TENANT_MODE = True
        fake_gateway.tenant_mode = "single"
        fake_gateway.tenant_id = "tenant-1"
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
        fake_request.user.tenant_id = "tenant-1"

        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
            itsm_ticket_id="t-tenant-1",
        )
        G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
            itsm_ticket_id="t-tenant-1",
        )
        mock_cancel = mocker.patch(
            "apigateway.biz.personal_workbench.permission.ItsmPermissionApplyHelper.cancel_permission_apply_ticket"
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.gateway.applied.cancel",
            path_params={"record_id": record.id},
            user=fake_request.user,
        )

        assert resp.status_code == 204
        mock_cancel.assert_called_once_with("t-tenant-1", FAKE_USERNAME, tenant_id="tenant-1")

    def test_cancel_itsm_apply_handled_by_sync_cancel_callback(self, request_view, fake_gateway, mocker):
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
            itsm_ticket_id="t-002",
        )
        apply = G(
            AppPermissionApply,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
            itsm_ticket_id="t-002",
            itsm_callback_token="cb-token-002",
        )
        G(ItsmSystemConfig, system_code=DEFAULT_ITSM_SYSTEM_CODE, is_registered=True)
        mocker.patch("apigateway.service.bk_itsm.get_default_redis_client", return_value=fakeredis.FakeRedis())
        mocked_record = mocker.patch("apigateway.biz.permission.manager.Auditor.record_permission_op_success")

        def cancel_with_sync_callback(**kwargs):
            ItsmCallbackResultHandler().handle(
                ticket={
                    "id": kwargs["ticket_id"],
                    "approve_result": False,
                    "form_data": {"apply_record_id": record.id, "grant_dimension": "gateway"},
                },
                callback_token="cb-token-002",
            )
            return True

        mocker.patch("apigateway.service.bk_itsm.cancel_ticket", side_effect=cancel_with_sync_callback)

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.gateway.applied.cancel",
            path_params={"record_id": record.id},
        )

        assert resp.status_code == 204
        apply.refresh_from_db()
        record.refresh_from_db()
        assert apply.status == ApplyStatusEnum.CANCELED.value
        assert record.status == ApplyStatusEnum.CANCELED.value
        assert record.handled_by == FAKE_USERNAME
        mocked_record.assert_called_once()

    def test_cancel_other_user_apply_returns_not_found(self, request_view, fake_gateway):
        record = G(
            AppPermissionRecord,
            id=1003,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="other-user",
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
        )
        apply = G(
            AppPermissionApply,
            id=2003,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="other-user",
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.gateway.applied.cancel",
            path_params={"record_id": record.id},
        )

        assert resp.status_code == 404
        assert AppPermissionApply.objects.filter(id=apply.id).exists()

    def test_cancel_itsm_failure_keeps_local_apply(self, request_view, fake_gateway, mocker):
        record = G(
            AppPermissionRecord,
            id=1004,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
            itsm_ticket_id="t-001",
        )
        apply = G(
            AppPermissionApply,
            id=2004,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
            itsm_ticket_id="t-001",
        )
        mocker.patch(
            "apigateway.biz.personal_workbench.permission.ItsmPermissionApplyHelper.cancel_permission_apply_ticket",
            side_effect=error_codes.REMOTE_REQUEST_ERROR.format("ITSM unavailable"),
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.gateway.applied.cancel",
            path_params={"record_id": record.id},
        )

        assert resp.status_code == 500
        apply.refresh_from_db()
        assert apply.status == ApplyStatusEnum.PENDING.value
        assert AppPermissionApply.objects.filter(id=apply.id).exists()

    def test_cancel_processed_apply_is_rejected(self, request_view, fake_gateway):
        record = G(
            AppPermissionRecord,
            id=1005,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.gateway.applied.cancel",
            path_params={"record_id": record.id},
        )

        assert resp.status_code == 404
        assert AppPermissionRecord.objects.filter(id=record.id).exists()


class TestWorkbenchMyApplyGatewayPermissionDestroyApi:
    def test_delete_canceled_apply(self, request_view, fake_gateway, mocker):
        record = G(
            AppPermissionRecord,
            id=1006,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.CANCELED.value,
        )
        apply = G(
            AppPermissionApply,
            id=2006,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            status=ApplyStatusEnum.CANCELED.value,
            apply_record_id=record.id,
        )
        mocked_record = mocker.patch(
            "apigateway.biz.personal_workbench.permission.Auditor.record_permission_op_success"
        )

        resp = request_view(
            method="DELETE",
            view_name="workbench.permissions.gateway.applied.destroy",
            path_params={"record_id": record.id},
        )

        assert resp.status_code == 204
        assert not AppPermissionApply.objects.filter(id=apply.id).exists()
        assert not AppPermissionRecord.objects.filter(id=record.id).exists()
        mocked_record.assert_called_once()
        assert mocked_record.call_args.kwargs["op_type"] == OpTypeEnum.DELETE
        assert mocked_record.call_args.kwargs["username"] == FAKE_USERNAME
        assert mocked_record.call_args.kwargs["gateway_id"] == fake_gateway.id
        assert mocked_record.call_args.kwargs["instance_id"] == apply.id
        assert mocked_record.call_args.kwargs["instance_name"] == "app1"
        assert mocked_record.call_args.kwargs["data_after"] == {}
        assert mocked_record.call_args.kwargs["comment"] == "删除已取消的权限申请"

    def test_delete_pending_apply_is_rejected(self, request_view, fake_gateway):
        record = G(
            AppPermissionRecord,
            id=1007,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
        )
        apply = G(
            AppPermissionApply,
            id=2007,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            status=ApplyStatusEnum.PENDING.value,
            apply_record_id=record.id,
        )

        resp = request_view(
            method="DELETE",
            view_name="workbench.permissions.gateway.applied.destroy",
            path_params={"record_id": record.id},
        )

        assert resp.status_code == 400
        assert AppPermissionApply.objects.filter(id=apply.id).exists()


# ==================== 我的申请 - MCP Server ====================


class TestWorkbenchMyApplyMCPPermissionListApi:
    def test_list(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的申请 - MCP Server：返回当前用户提交的 MCP 权限申请"""
        G(
            GatewayMember,
            gateway=fake_gateway,
            username="operator",
            role=GatewayRoleEnum.OPERATOR.value,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.applied",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["applied_by"] == FAKE_USERNAME
        assert result["data"]["results"][0]["approvers"] == ["admin", "operator"]
        assert result["data"]["results"][0]["mcp_server"]["gateway_id"] == fake_gateway.id
        assert result["data"]["results"][0]["mcp_server"]["gateway_name"] == fake_gateway.name

    def test_list_excludes_other_user_apply(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的申请 - MCP Server 不返回其他用户的申请"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app2",
            applied_by="other_user",
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.applied",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_includes_canceled_apply(self, request_view, fake_mcp_server):
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="canceled-app",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.CANCELED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.applied",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["status"] == MCPServerAppPermissionApplyStatusEnum.CANCELED.value

    def test_list_filter_by_status(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的申请 - MCP Server 按状态筛选"""
        for status_val in [
            MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
        ]:
            G(
                MCPServerAppPermissionApply,
                mcp_server=fake_mcp_server,
                bk_app_code=status_val,
                applied_by=FAKE_USERNAME,
                applied_time=now_datetime(),
                status=status_val,
                is_deleted=False,
            )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.applied",
            data={"status": MCPServerAppPermissionApplyStatusEnum.APPROVED.value},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["status"] == MCPServerAppPermissionApplyStatusEnum.APPROVED.value

    def test_list_filter_by_applied_time_range(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的申请 - MCP Server 按申请时间范围筛选"""
        current_time = now_datetime()
        old_time = current_time - datetime.timedelta(days=2)
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="old_app",
            applied_by=FAKE_USERNAME,
            applied_time=old_time,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="current_app",
            applied_by=FAKE_USERNAME,
            applied_time=current_time,
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.applied",
            data={
                "time_start": timestamp(current_time - datetime.timedelta(minutes=1)),
                "time_end": timestamp(current_time + datetime.timedelta(minutes=1)),
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "current_app"


class TestWorkbenchMyApplyMCPPermissionCancelApi:
    def test_cancel_pending_apply(self, request_view, fake_mcp_server, mocker):
        apply = G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )
        mocked_record = mocker.patch(
            "apigateway.biz.personal_workbench.permission.Auditor.record_mcp_server_permission_op_success"
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.mcp.applied.cancel",
            path_params={"apply_id": apply.id},
        )

        assert resp.status_code == 204
        apply.refresh_from_db()
        assert apply.status == MCPServerAppPermissionApplyStatusEnum.CANCELED.value
        assert apply.handled_by == FAKE_USERNAME
        assert apply.handled_time is not None
        mocked_record.assert_called_once()
        assert mocked_record.call_args.kwargs["op_type"] == OpTypeEnum.MODIFY
        assert mocked_record.call_args.kwargs["username"] == FAKE_USERNAME
        assert mocked_record.call_args.kwargs["gateway_id"] == fake_mcp_server.gateway_id
        assert mocked_record.call_args.kwargs["instance_id"] == apply.id
        assert mocked_record.call_args.kwargs["instance_name"] == "app1"
        assert mocked_record.call_args.kwargs["comment"] == "取消 MCP Server 权限申请"

    def test_cancel_itsm_apply(self, request_view, fake_mcp_server, mocker):
        apply = G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
            itsm_ticket_id="t-mcp-001",
        )
        mock_cancel = mocker.patch(
            "apigateway.biz.personal_workbench.permission.ItsmPermissionApplyHelper.cancel_permission_apply_ticket"
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.mcp.applied.cancel",
            path_params={"apply_id": apply.id},
        )

        assert resp.status_code == 204
        mock_cancel.assert_called_once_with("t-mcp-001", FAKE_USERNAME, tenant_id="default")
        apply.refresh_from_db()
        assert apply.handled_by == FAKE_USERNAME
        assert apply.handled_time is not None

    def test_cancel_itsm_apply_uses_gateway_tenant_in_multi_tenant_mode(
        self, request_view, fake_request, fake_mcp_server, settings, mocker
    ):
        settings.ENABLE_MULTI_TENANT_MODE = True
        gateway = fake_mcp_server.gateway
        gateway.tenant_mode = "single"
        gateway.tenant_id = "tenant-1"
        gateway.save(update_fields=["tenant_mode", "tenant_id"])
        fake_request.user.tenant_id = "tenant-1"

        apply = G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
            itsm_ticket_id="t-mcp-tenant-1",
        )
        mock_cancel = mocker.patch(
            "apigateway.biz.personal_workbench.permission.ItsmPermissionApplyHelper.cancel_permission_apply_ticket"
        )

        resp = request_view(
            method="POST",
            view_name="workbench.permissions.mcp.applied.cancel",
            path_params={"apply_id": apply.id},
            user=fake_request.user,
        )

        assert resp.status_code == 204
        mock_cancel.assert_called_once_with("t-mcp-tenant-1", FAKE_USERNAME, tenant_id="tenant-1")


class TestWorkbenchMyApplyMCPPermissionDestroyApi:
    def test_delete_canceled_apply(self, request_view, fake_mcp_server, mocker):
        apply = G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.CANCELED.value,
            is_deleted=False,
        )
        mocked_record = mocker.patch(
            "apigateway.biz.personal_workbench.permission.Auditor.record_mcp_server_permission_op_success"
        )

        resp = request_view(
            method="DELETE",
            view_name="workbench.permissions.mcp.applied.destroy",
            path_params={"apply_id": apply.id},
        )

        assert resp.status_code == 204
        assert not MCPServerAppPermissionApply.objects.filter(id=apply.id).exists()
        mocked_record.assert_called_once()
        assert mocked_record.call_args.kwargs["op_type"] == OpTypeEnum.DELETE
        assert mocked_record.call_args.kwargs["username"] == FAKE_USERNAME
        assert mocked_record.call_args.kwargs["gateway_id"] == fake_mcp_server.gateway_id
        assert mocked_record.call_args.kwargs["instance_id"] == apply.id
        assert mocked_record.call_args.kwargs["instance_name"] == "app1"
        assert mocked_record.call_args.kwargs["data_after"] == {}
        assert mocked_record.call_args.kwargs["comment"] == "删除已取消的 MCP Server 权限申请"

    def test_delete_pending_apply_is_rejected(self, request_view, fake_mcp_server):
        apply = G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by=FAKE_USERNAME,
            applied_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="DELETE",
            view_name="workbench.permissions.mcp.applied.destroy",
            path_params={"apply_id": apply.id},
        )

        assert resp.status_code == 400
        assert MCPServerAppPermissionApply.objects.filter(id=apply.id).exists()


# ==================== 我的已办 - API 网关 ====================


class TestWorkbenchHandledGatewayPermissionListApi:
    def test_list(self, request_view, fake_gateway):
        """测试我的已办 - API 网关：返回当前用户处理过的记录"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["handled_by"] == FAKE_USERNAME
        assert result["data"]["results"][0]["gateway_id"] == fake_gateway.id
        assert result["data"]["results"][0]["gateway_name"] == fake_gateway.name

    def test_list_excludes_canceled_apply(self, request_view, fake_gateway):
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="canceled-app",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.CANCELED.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_includes_itsm_records_for_maintainer(self, request_view, fake_gateway, fake_other_gateway):
        """测试我的已办 - API 网关：ITSM 回调无实际审批人，按当前用户维护网关补充可见记录"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
        )
        G(
            AppPermissionRecord,
            gateway=fake_other_gateway,
            bk_app_code="app2",
            applied_by="applicant2",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "app1"
        assert result["data"]["results"][0]["handled_by"] == ITSM_PERMISSION_APPROVAL_HANDLER

    def test_list_filter_by_status(self, request_view, fake_gateway):
        """测试我的已办 - API 网关：按 status 筛选"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="approved_app",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
        )
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="rejected_app",
            applied_by="applicant2",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.REJECTED.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
            data={"status": ApplyStatusEnum.REJECTED.value},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "rejected_app"

    def test_list_filter_by_applied_time_range(self, request_view, fake_gateway):
        """测试我的已办 - API 网关按申请时间范围筛选"""
        current_time = now_datetime()
        old_time = current_time - datetime.timedelta(days=2)
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="old_app",
            applied_by="applicant1",
            applied_time=old_time,
            handled_by=FAKE_USERNAME,
            handled_time=current_time,
            status=ApplyStatusEnum.APPROVED.value,
        )
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="current_app",
            applied_by="applicant2",
            applied_time=current_time,
            handled_by=FAKE_USERNAME,
            handled_time=current_time,
            status=ApplyStatusEnum.APPROVED.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
            data={
                "time_start": timestamp(current_time - datetime.timedelta(minutes=1)),
                "time_end": timestamp(current_time + datetime.timedelta(minutes=1)),
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "current_app"

    def test_list_excludes_pending(self, request_view, fake_gateway):
        """测试我的已办 - 不返回 pending 状态的记录"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app2",
            applied_by="applicant2",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.PENDING.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_excludes_other_handler(self, request_view, fake_gateway):
        """测试我的已办 - 不返回其他人处理的记录"""
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app3",
            applied_by="applicant3",
            applied_time=now_datetime(),
            handled_by="other_handler",
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_empty(self, request_view):
        """测试我的已办 - 空数据"""
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0
        assert result["data"]["results"] == []

    def test_list_with_resource_dimension_returns_resources(self, request_view, fake_gateway):
        """已办-资源维度的记录应返回资源详情列表"""
        resource = G(Resource, gateway=fake_gateway, name="create_user", path="/api/v1/users/", method="POST")
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=ApplyStatusEnum.APPROVED.value,
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
        )
        record.resource_ids = [resource.id]
        record.save(update_fields=["_resource_ids"])

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.gateway.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        resources = result["data"]["results"][0]["resources"]
        assert len(resources) == 1
        assert resources[0]["name"] == "create_user"
        assert resources[0]["path"] == "/api/v1/users/"
        assert resources[0]["method"] == "POST"


# ==================== 我的已办 - MCP Server ====================


class TestWorkbenchHandledMCPPermissionListApi:
    def test_list(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的已办 - MCP Server：返回当前用户处理过的 MCP 审批"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["handled_by"] == FAKE_USERNAME
        assert result["data"]["results"][0]["mcp_server"]["id"] == fake_mcp_server.id
        assert result["data"]["results"][0]["mcp_server"]["gateway_id"] == fake_gateway.id
        assert result["data"]["results"][0]["mcp_server"]["gateway_name"] == fake_gateway.name

    def test_list_excludes_canceled_apply(self, request_view, fake_mcp_server):
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="canceled-app",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.CANCELED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_includes_itsm_records_for_maintainer(
        self,
        request_view,
        fake_mcp_server,
        fake_other_gateway,
        make_mcp_server,
    ):
        """测试我的已办 - MCP Server：ITSM 回调无实际审批人，按当前用户维护网关补充可见记录"""
        other_mcp_server = make_mcp_server(fake_other_gateway)
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="applicant1",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=other_mcp_server,
            bk_app_code="app2",
            applied_by="applicant2",
            applied_time=now_datetime(),
            handled_by=ITSM_PERMISSION_APPROVAL_HANDLER,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "app1"
        assert result["data"]["results"][0]["handled_by"] == ITSM_PERMISSION_APPROVAL_HANDLER

    def test_list_includes_rejected(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的已办 - 包含已驳回的记录"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app2",
            applied_by="applicant2",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.REJECTED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1

    def test_list_filter_by_applied_time_range(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的已办 - MCP Server 按申请时间范围筛选"""
        current_time = now_datetime()
        old_time = current_time - datetime.timedelta(days=2)
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="old_app",
            applied_by="applicant1",
            applied_time=old_time,
            handled_by=FAKE_USERNAME,
            handled_time=current_time,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="current_app",
            applied_by="applicant2",
            applied_time=current_time,
            handled_by=FAKE_USERNAME,
            handled_time=current_time,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.handled",
            data={
                "time_start": timestamp(current_time - datetime.timedelta(minutes=1)),
                "time_end": timestamp(current_time + datetime.timedelta(minutes=1)),
            },
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 1
        assert result["data"]["results"][0]["bk_app_code"] == "current_app"

    def test_list_excludes_pending(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的已办 - 不返回 pending 状态的记录"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app3",
            applied_by="applicant3",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_excludes_deleted(self, request_view, fake_gateway, fake_mcp_server):
        """测试我的已办 - 不返回已删除的记录"""
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app4",
            applied_by="applicant4",
            applied_time=now_datetime(),
            handled_by=FAKE_USERNAME,
            handled_time=now_datetime(),
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=True,
        )

        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0

    def test_list_empty(self, request_view):
        """测试我的已办 - MCP Server 空数据"""
        resp = request_view(
            method="GET",
            view_name="workbench.permissions.mcp.handled",
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["count"] == 0
        assert result["data"]["results"] == []


@pytest.mark.parametrize(
    "view_name",
    [
        "workbench.permissions.gateway.pending",
        "workbench.permissions.gateway.applied",
        "workbench.permissions.gateway.handled",
        "workbench.permissions.mcp.pending",
        "workbench.permissions.mcp.applied",
        "workbench.permissions.mcp.handled",
        "workbench.filter_options.gateways",
        "workbench.filter_options.mcp_gateways",
        "workbench.filter_options.mcp_servers",
    ],
)
@pytest.mark.parametrize(
    "language,english,expected", [("zh-cn", "English", "默认名"), ("en", "English", "English"), ("en", None, "默认名")]
)
def test_workbench_all_gateway_projection_routes(
    request_view, fake_gateway, fake_mcp_server, view_name, language, english, expected
):
    fake_gateway.display_name = "默认名"
    fake_gateway.display_name_en = english
    fake_gateway.save(update_fields=["display_name", "display_name_en"])
    G(
        AppPermissionApply,
        gateway=fake_gateway,
        bk_app_code="app1",
        applied_by="admin",
        status=ApplyStatusEnum.PENDING.value,
        grant_dimension=GrantDimensionEnum.API.value,
    )
    for status in [ApplyStatusEnum.PENDING.value, ApplyStatusEnum.APPROVED.value]:
        G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="app1",
            applied_by="admin",
            handled_by="admin",
            handled_time=now_datetime(),
            status=status,
            grant_dimension=GrantDimensionEnum.API.value,
        )
        G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            bk_app_code="app1",
            applied_by="admin",
            handled_by="admin",
            handled_time=now_datetime(),
            applied_time=now_datetime(),
            status=status,
            is_deleted=False,
        )
    with override(language):
        response = request_view(method="GET", view_name=view_name)
    assert response.status_code == 200, response.json()
    data = response.json()["data"]
    items = data["results"] if isinstance(data, dict) else data
    assert items
    for row in items:
        item = row["mcp_server"] if ".permissions.mcp." in view_name else row
        field = (
            "display_name"
            if view_name in ["workbench.filter_options.gateways", "workbench.filter_options.mcp_gateways"]
            else "gateway_display_name"
        )
        assert item[field] == expected


@pytest.mark.parametrize("kind", ["pending", "applied", "handled"])
@pytest.mark.parametrize("keyword", ["默认", "English"])
def test_workbench_gateway_record_keyword_search(request_view, fake_gateway, kind, keyword):
    fake_gateway.display_name = "默认名"
    fake_gateway.display_name_en = "English"
    fake_gateway.save(update_fields=["display_name", "display_name_en"])
    G(
        AppPermissionApply,
        gateway=fake_gateway,
        applied_by="admin",
        status=ApplyStatusEnum.PENDING.value,
        grant_dimension=GrantDimensionEnum.API.value,
    )
    G(
        AppPermissionRecord,
        gateway=fake_gateway,
        applied_by="admin",
        handled_by="admin",
        handled_time=now_datetime(),
        status=ApplyStatusEnum.APPROVED.value,
        grant_dimension=GrantDimensionEnum.API.value,
    )
    response = request_view(method="GET", view_name=f"workbench.permissions.gateway.{kind}", data={"keyword": keyword})
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["count"] == (0 if keyword == "English" else 1)


@pytest.mark.parametrize("kind", ["gateway", "mcp"])
def test_workbench_localized_projection_has_no_per_row_queries(request_view, fake_gateway, fake_mcp_server, kind):
    fake_gateway.display_name_en = "English"
    fake_gateway.save(update_fields=["display_name_en"])

    def create_record():
        if kind == "gateway":
            return G(
                AppPermissionRecord,
                gateway=fake_gateway,
                applied_by="admin",
                status=ApplyStatusEnum.PENDING.value,
                grant_dimension=GrantDimensionEnum.API.value,
            )
        return G(
            MCPServerAppPermissionApply,
            mcp_server=fake_mcp_server,
            applied_by="admin",
            status=ApplyStatusEnum.PENDING.value,
            is_deleted=False,
        )

    create_record()
    route = f"workbench.permissions.{kind}.applied"
    with override("en"), CaptureQueriesContext(connection) as first:
        response = request_view(method="GET", view_name=route)
    assert response.status_code == 200, response.json()
    for _ in range(5):
        create_record()
    with override("en"), CaptureQueriesContext(connection) as larger:
        response = request_view(method="GET", view_name=route)
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["count"] == 6
    assert len(larger) == len(first)
