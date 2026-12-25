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


import fakeredis
import pytest
from ddf import G

from apigateway.apps.bk_itsm.models import ItsmSystemConfig
from apigateway.common.error_codes import APIError
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper

pytestmark = pytest.mark.django_db


@pytest.fixture
def fake_redis(mocker):
    client = fakeredis.FakeRedis()
    mocker.patch("apigateway.service.bk_itsm.get_default_redis_client", return_value=client)
    return client


class TestItsmPermissionApplyHelper:
    def test_create_permission_apply_ticket(self, mocker):
        config = G(
            ItsmSystemConfig,
            system_code="bk-apigateway",
            itsm_system_id="bk-apigateway",
            system_token="token-001",
            workflow_key_map={"gateway": "wf-001", "resource": "wf-001"},
            is_registered=True,
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)

        mock_create_ticket = mocker.patch("apigateway.service.bk_itsm.create_ticket", return_value={"id": "t-001"})
        mocker.patch.object(helper, "_build_callback_url", return_value="http://example.com/callback")
        mocker.patch.object(helper, "generate_callback_token", return_value="cb-token-123")

        helper.create_permission_apply_ticket(
            bk_app_code="bk-test",
            gateway_name="demo-gateway",
            grant_dimension="resource",
            apply_resource_names=["resource-a", "resource-b"],
            applied_by="admin",
            apply_record_id=123,
            apply_reason="  need access for daily ops  ",
            approvers=["u1", "u2"],
            tenant_id="tenant-1",
        )

        _, kwargs = mock_create_ticket.call_args
        assert kwargs["workflow_key"] == "wf-001"
        assert kwargs["system_id"] == "bk-apigateway"
        assert kwargs["system_token"] == "token-001"
        assert kwargs["callback_token"] == "cb-token-123"
        assert kwargs["tenant_id"] == "tenant-1"
        assert kwargs["form_data"]["apply_record_id"] == 123
        assert kwargs["form_data"]["grant_dimension"] == "resource"
        assert kwargs["form_data"]["apply_resources"] == "resource-a, resource-b"
        assert kwargs["form_data"]["apply_reason"] == "need access for daily ops"
        assert kwargs["form_data"]["instance_approvers"] == ["u1", "u2"]
        assert kwargs["options"] == {
            "grant_dimension": [{"name": "资源", "key": "resource", "parent": None}],
        }
        assert "reason" not in kwargs["form_data"]
        assert "expire_days" not in kwargs["form_data"]

    def test_cancel_permission_apply_ticket(self, mocker, fake_redis):
        config = G(
            ItsmSystemConfig,
            system_code="bk-apigateway",
            itsm_system_id="bk-apigateway",
            system_token="token-001",
            is_registered=True,
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)
        canceling_operators = []

        def fake_cancel_ticket(**kwargs):
            canceling_operators.append(ItsmPermissionApplyHelper.get_canceling_operator(kwargs["ticket_id"]))
            return True

        mock_cancel_ticket = mocker.patch("apigateway.service.bk_itsm.cancel_ticket", side_effect=fake_cancel_ticket)

        helper.cancel_permission_apply_ticket("t-001", "admin", tenant_id="tenant-1")

        mock_cancel_ticket.assert_called_once_with(
            system_id="bk-apigateway",
            ticket_id="t-001",
            system_token="token-001",
            tenant_id="tenant-1",
        )
        assert canceling_operators == ["admin"]
        assert fake_redis.ttl("bk_apigw:itsm_ticket_canceling:t-001") > 0

    @pytest.mark.parametrize(
        "cancel_ticket_kwargs",
        [
            {"return_value": False},
            {"side_effect": Exception("ITSM unavailable")},
        ],
    )
    def test_cancel_permission_apply_ticket_failed_keeps_canceling_marker(
        self, mocker, fake_redis, cancel_ticket_kwargs
    ):
        config = G(ItsmSystemConfig, system_code="bk-apigateway", is_registered=True)
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)
        mocker.patch("apigateway.service.bk_itsm.cancel_ticket", **cancel_ticket_kwargs)

        with pytest.raises(Exception):
            helper.cancel_permission_apply_ticket("t-001", "admin")

        assert ItsmPermissionApplyHelper.get_canceling_operator("t-001") == "admin"
        assert fake_redis.ttl("bk_apigw:itsm_ticket_canceling:t-001") > 0

    def test_cancel_permission_apply_ticket_when_redis_unavailable(self, mocker):
        config = G(ItsmSystemConfig, system_code="bk-apigateway", is_registered=True)
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)
        mocker.patch("apigateway.service.bk_itsm.get_default_redis_client", return_value=None)
        mock_cancel_ticket = mocker.patch("apigateway.service.bk_itsm.cancel_ticket", return_value=True)

        helper.cancel_permission_apply_ticket("t-001", "admin")

        mock_cancel_ticket.assert_called_once()
        assert ItsmPermissionApplyHelper.get_canceling_operator("t-001") == ""

    def test_cancel_permission_apply_ticket_when_canceling_marker_exists(self, mocker, fake_redis):
        config = G(ItsmSystemConfig, system_code="bk-apigateway", is_registered=True)
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)
        fake_redis.set("bk_apigw:itsm_ticket_canceling:t-001", "first-operator", ex=60)
        mock_cancel_ticket = mocker.patch("apigateway.service.bk_itsm.cancel_ticket", return_value=False)

        with pytest.raises(APIError) as exc_info:
            helper.cancel_permission_apply_ticket("t-001", "second-operator")

        assert exc_info.value.code.code_name == "FAILED_PRECONDITION"
        mock_cancel_ticket.assert_not_called()
        assert ItsmPermissionApplyHelper.get_canceling_operator("t-001") == "first-operator"

    def test_create_permission_apply_ticket_normalizes_none_apply_reason(self, mocker):
        config = G(
            ItsmSystemConfig,
            system_code="bk-apigateway",
            itsm_system_id="bk-apigateway",
            system_token="token-001",
            workflow_key_map={"gateway": "wf-001", "resource": "wf-001"},
            is_registered=True,
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)

        mock_create_ticket = mocker.patch("apigateway.service.bk_itsm.create_ticket", return_value={"id": "t-001"})
        mocker.patch.object(helper, "_build_callback_url", return_value="http://example.com/callback")

        helper.create_permission_apply_ticket(
            bk_app_code="bk-test",
            gateway_name="demo-gateway",
            grant_dimension="resource",
            apply_resource_names=["resource-a"],
            applied_by="admin",
            apply_record_id=123,
            # Exercise the fallback for None outside the declared input type.
            apply_reason=None,  # ty: ignore[invalid-argument-type]
            approvers=["u1"],
        )

        _, kwargs = mock_create_ticket.call_args
        assert kwargs["form_data"]["apply_reason"] == ""

    def test_create_permission_apply_ticket_use_mcp_workflow_key(self, mocker):
        config = G(
            ItsmSystemConfig,
            system_code="bk-apigateway",
            itsm_system_id="bk-apigateway",
            system_token="token-001",
            workflow_key_map={"gateway": "wf-resource-001", "resource": "wf-resource-001", "mcp_server": "wf-mcp-001"},
            is_registered=True,
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)

        mock_create_ticket = mocker.patch("apigateway.service.bk_itsm.create_ticket", return_value={"id": "t-001"})
        mocker.patch.object(helper, "_build_callback_url", return_value="http://example.com/callback")
        mocker.patch.object(helper, "generate_callback_token", return_value="cb-token-123")

        helper.create_permission_apply_ticket(
            bk_app_code="bk-test",
            gateway_name="demo-gateway",
            grant_dimension="mcp_server",
            apply_resource_names=["mcp-a"],
            applied_by="admin",
            apply_record_id=123,
            approvers=["u1", "u2"],
        )

        _, kwargs = mock_create_ticket.call_args
        assert kwargs["workflow_key"] == "wf-mcp-001"
        assert kwargs["form_data"]["apply_resources"] == "mcp-a"

    def test_create_permission_apply_ticket_normalize_prefixed_workflow_key(self, mocker):
        config = G(
            ItsmSystemConfig,
            system_code="bk-apigateway",
            itsm_system_id="bk-apigateway",
            system_token="token-001",
            workflow_key_map={
                "gateway": "$Workflow20260507144500022801",
                "resource": "$Workflow20260507144500022801",
                "mcp_server": "$Workflow20260507120400022701",
            },
            is_registered=True,
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)

        mock_create_ticket = mocker.patch("apigateway.service.bk_itsm.create_ticket", return_value={"id": "t-001"})
        mocker.patch.object(helper, "_build_callback_url", return_value="http://example.com/callback")
        mocker.patch.object(helper, "generate_callback_token", return_value="cb-token-123")

        helper.create_permission_apply_ticket(
            bk_app_code="bk-test",
            gateway_name="demo-gateway",
            grant_dimension="resource",
            apply_resource_names=["resource-a"],
            applied_by="admin",
            apply_record_id=123,
            approvers=["u1", "u2"],
        )

        _, kwargs = mock_create_ticket.call_args
        assert kwargs["workflow_key"] == "20260507144500022801"

    def test_create_permission_apply_ticket_use_gateway_name_as_apply_resources(self, mocker):
        config = G(
            ItsmSystemConfig,
            system_code="bk-apigateway",
            itsm_system_id="bk-apigateway",
            system_token="token-001",
            workflow_key_map={"gateway": "wf-001", "resource": "wf-001", "mcp_server": "wf-mcp-001"},
            is_registered=True,
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)

        mock_create_ticket = mocker.patch("apigateway.service.bk_itsm.create_ticket", return_value={"id": "t-001"})
        mocker.patch.object(helper, "_build_callback_url", return_value="http://example.com/callback")
        mocker.patch.object(helper, "generate_callback_token", return_value="cb-token-123")

        helper.create_permission_apply_ticket(
            bk_app_code="bk-test",
            gateway_name="demo-gateway",
            grant_dimension="gateway",
            apply_resource_names=["resource-a", "resource-b"],
            applied_by="admin",
            apply_record_id=123,
            approvers=["u1", "u2"],
        )

        _, kwargs = mock_create_ticket.call_args
        assert kwargs["form_data"]["apply_resources"] == "demo-gateway"

    def test_create_permission_apply_ticket_raise_when_approvers_empty(self, mocker):
        config = G(
            ItsmSystemConfig,
            system_code="bk-apigateway",
            itsm_system_id="bk-apigateway",
            system_token="token-001",
            workflow_key_map={"gateway": "wf-001", "resource": "wf-001"},
            is_registered=True,
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)

        mock_create_ticket = mocker.patch("apigateway.service.bk_itsm.create_ticket", return_value={"id": "t-001"})
        mocker.patch.object(helper, "_build_callback_url", return_value="http://example.com/callback")

        with pytest.raises(Exception, match="ITSM approvers is required"):
            helper.create_permission_apply_ticket(
                bk_app_code="bk-test",
                gateway_name="demo-gateway",
                grant_dimension="resource",
                apply_resource_names=["resource-a"],
                applied_by="admin",
                apply_record_id=123,
                approvers=[],
            )

        mock_create_ticket.assert_not_called()

    def test_create_permission_apply_ticket_raise_when_applied_by_empty(self, mocker):
        config = G(
            ItsmSystemConfig,
            system_code="bk-apigateway",
            itsm_system_id="bk-apigateway",
            system_token="token-001",
            workflow_key_map={"gateway": "wf-001", "resource": "wf-001"},
            is_registered=True,
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)

        mock_create_ticket = mocker.patch("apigateway.service.bk_itsm.create_ticket", return_value={"id": "t-001"})
        mocker.patch.object(helper, "_build_callback_url", return_value="http://example.com/callback")

        with pytest.raises(Exception, match="ITSM applied_by is required"):
            helper.create_permission_apply_ticket(
                bk_app_code="bk-test",
                gateway_name="demo-gateway",
                grant_dimension="resource",
                apply_resource_names=["resource-a"],
                applied_by="  ",
                apply_record_id=123,
                approvers=["u1"],
            )

        mock_create_ticket.assert_not_called()

    def test_is_ready_false_when_config_not_exists(self, caplog):
        caplog.set_level("WARNING", logger="apigateway.service.bk_itsm")
        helper = ItsmPermissionApplyHelper(system_code="not-exists")
        assert helper.is_ready() is False
        records = [record for record in caplog.records if record.name == "apigateway.service.bk_itsm"]
        assert len(records) == 1
        assert "system config not found" in records[0].getMessage()
        assert "system_code=not-exists" in records[0].getMessage()
        assert "register_to_itsm" in records[0].getMessage()
        assert records[0].exc_info is None

    def test_config_still_raises_when_not_exists(self):
        with pytest.raises(APIError, match="please run register_to_itsm command first"):
            _ = ItsmPermissionApplyHelper(system_code="not-exists").config

    def test_is_ready_reuses_cached_config(self, django_assert_num_queries):
        config = G(
            ItsmSystemConfig,
            system_code="ready",
            is_registered=True,
            workflow_key_map={"gateway": "wf-001", "resource": "wf-001"},
        )
        helper = ItsmPermissionApplyHelper(system_code=config.system_code)

        with django_assert_num_queries(1):
            assert helper.is_ready() is True
            assert helper.is_ready() is True
            assert helper.config.pk == config.pk

    @pytest.mark.parametrize(
        ("is_registered", "workflow_key_map", "expected_log"),
        [
            (False, {"gateway": "wf-001", "resource": "wf-001"}, "is_registered=False"),
            (True, {"resource": "wf-001"}, "gateway_workflow_configured=False"),
            (True, {"gateway": "wf-001"}, "resource_workflow_configured=False"),
        ],
    )
    def test_is_ready_logs_incomplete_registration(self, caplog, is_registered, workflow_key_map, expected_log):
        caplog.set_level("WARNING", logger="apigateway.service.bk_itsm")
        config = G(
            ItsmSystemConfig,
            system_code="incomplete",
            system_token="secret-system-token",
            is_registered=is_registered,
            workflow_key_map=workflow_key_map,
        )

        assert ItsmPermissionApplyHelper(system_code=config.system_code).is_ready() is False

        assert expected_log in caplog.text
        assert "system_code=incomplete" in caplog.text
        assert "secret-system-token" not in caplog.text
