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

from unittest import mock

import pytest
from ddf import G
from django.db import transaction

from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum, GrantTypeEnum
from apigateway.apps.permission.models import (
    AppGatewayPermission,
    AppPermissionApply,
    AppPermissionApplyStatus,
    AppPermissionRecord,
    AppResourcePermission,
)
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.permission import (
    GatewayPermissionDimensionManager,
    PermissionDimensionManager,
    ResourcePermissionDimensionManager,
)
from apigateway.common.error_codes import APIError
from apigateway.common.exceptions import RequestValidationError
from apigateway.core.models import Resource
from apigateway.tests.utils.testing import require_value

pytestmark = pytest.mark.django_db


class TestPermissionDimensionManager:
    @pytest.mark.parametrize(
        "grant_dimension, expected",
        [
            ("api", GatewayPermissionDimensionManager),
            ("resource", ResourcePermissionDimensionManager),
        ],
    )
    def test_get_manager(self, grant_dimension, expected):
        manager = PermissionDimensionManager.get_manager(grant_dimension)
        assert isinstance(manager, expected)

    def test_apply_permission_creates_record_and_schedules_mail(self, mocker, fake_gateway):
        manager = ResourcePermissionDimensionManager()
        mocker.patch.object(manager, "allow_apply_permission", return_value=(True, ""))
        record = mock.Mock(id=1, itsm_ticket_id="")
        create_apply_record = mocker.patch.object(manager, "create_apply_record", return_value=record)
        apply_async_on_commit = mocker.patch("apigateway.biz.permission.manager.apply_async_on_commit")

        result = manager.apply_permission(
            bk_app_code="test-app",
            gateway=fake_gateway,
            resource_ids=[1],
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            reason="reason",
            expire_days=180,
            username="admin",
        )

        assert result is record
        create_apply_record.assert_called_once()
        apply_async_on_commit.assert_called_once()
        mail_task = apply_async_on_commit.call_args.args[0]
        assert mail_task.task == "apigateway.apps.permission.tasks.send_mail_for_perm_apply"
        assert apply_async_on_commit.call_args.kwargs == {"args": [record.id]}

    def test_apply_permission_does_not_send_mail_when_itsm_ticket_exists(self, mocker, fake_gateway):
        manager = ResourcePermissionDimensionManager()
        mocker.patch.object(manager, "allow_apply_permission", return_value=(True, ""))
        record = mock.Mock(id=1, itsm_ticket_id="ticket-1")
        mocker.patch.object(manager, "create_apply_record", return_value=record)
        apply_async_on_commit = mocker.patch("apigateway.biz.permission.manager.apply_async_on_commit")

        result = manager.apply_permission(
            bk_app_code="test-app",
            gateway=fake_gateway,
            resource_ids=[1],
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            reason="reason",
            expire_days=180,
            username="admin",
        )

        assert result is record
        apply_async_on_commit.assert_not_called()

    def test_apply_permission_rejects_conflict(self, mocker, fake_gateway):
        manager = ResourcePermissionDimensionManager()
        mocker.patch.object(manager, "allow_apply_permission", return_value=(False, "conflict"))
        create_apply_record = mocker.patch.object(manager, "create_apply_record")

        with pytest.raises(APIError):
            manager.apply_permission(
                bk_app_code="test-app",
                gateway=fake_gateway,
                resource_ids=[1],
                grant_dimension=GrantDimensionEnum.RESOURCE.value,
                reason="reason",
                expire_days=180,
                username="admin",
            )

        create_apply_record.assert_not_called()


class TestGatewayPermissionDimensionManager:
    def _make_fake_apply(self, fake_gateway):
        return G(
            AppPermissionApply,
            bk_app_code="test",
            gateway=fake_gateway,
            _resource_ids="",
            grant_dimension="api",
            status=ApplyStatusEnum.PENDING.value,
        )

    def _make_fake_apply_status(self, fake_apply):
        return G(
            AppPermissionApplyStatus,
            apply=fake_apply,
            bk_app_code=fake_apply.bk_app_code,
            gateway=fake_apply.gateway,
            resource=None,
            grant_dimension=GrantDimensionEnum.API.value,
            status=ApplyStatusEnum.PENDING.value,
        )

    def test_handle_permission_apply_approved(self, fake_gateway):
        # 审批同意
        apply = self._make_fake_apply(fake_gateway)
        self._make_fake_apply_status(apply)
        record = GatewayPermissionDimensionManager().handle_permission_apply(
            gateway=apply.gateway,
            apply=apply,
            status=ApplyStatusEnum.APPROVED.value,
            comment="",
            handled_by="admin",
            part_resource_ids=None,
        )
        assert record.id
        permission = AppGatewayPermission.objects.get(gateway=fake_gateway, bk_app_code=apply.bk_app_code)
        assert permission.grant_type == GrantTypeEnum.APPLY.value
        assert permission.handled_by == "admin"
        assert AppPermissionApplyStatus.objects.filter(gateway=fake_gateway).count() == 0

    def test_handle_permission_apply_rejected(self, fake_gateway):
        # 审批拒绝
        apply = self._make_fake_apply(fake_gateway)
        self._make_fake_apply_status(apply)

        record = GatewayPermissionDimensionManager().handle_permission_apply(
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.REJECTED.value,
            comment="",
            handled_by="admin",
            part_resource_ids=None,
        )
        assert record.id
        assert AppGatewayPermission.objects.filter(gateway=fake_gateway, bk_app_code=apply.bk_app_code).count() == 0
        assert AppPermissionApplyStatus.objects.filter(gateway=fake_gateway).count() == 0

    @pytest.mark.parametrize("app_code", ["public", "personal"])
    def test_handle_permission_apply_rejects_oauth2_builtin(self, app_code, fake_gateway):
        apply = self._make_fake_apply(fake_gateway)
        apply.bk_app_code = app_code
        apply.save(update_fields=["bk_app_code"])
        self._make_fake_apply_status(apply)

        with pytest.raises(RequestValidationError):
            GatewayPermissionDimensionManager().handle_permission_apply(
                gateway=fake_gateway,
                apply=apply,
                status=ApplyStatusEnum.APPROVED.value,
                comment="",
                handled_by="admin",
                part_resource_ids=None,
            )

        assert not AppGatewayPermission.objects.filter(gateway=fake_gateway, bk_app_code=app_code).exists()

        record = GatewayPermissionDimensionManager().handle_permission_apply(
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.REJECTED.value,
            comment="",
            handled_by="admin",
            part_resource_ids=None,
        )
        assert record.status == ApplyStatusEnum.REJECTED.value

    def test_save_permission_apply_status(self, fake_gateway):
        apply = self._make_fake_apply(fake_gateway)

        # 新建
        manager = GatewayPermissionDimensionManager()
        manager.save_permission_apply_status(
            bk_app_code=apply.bk_app_code,
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.PENDING.value,
        )

        assert (
            AppPermissionApplyStatus.objects.filter(
                bk_app_code=apply.bk_app_code,
                apply=apply,
                status=ApplyStatusEnum.PENDING.value,
                gateway=fake_gateway,
                resource=None,
            ).count()
            == 1
        )

        # 更新
        manager.save_permission_apply_status(
            bk_app_code=apply.bk_app_code,
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.REJECTED.value,
        )

        assert (
            AppPermissionApplyStatus.objects.filter(
                bk_app_code=apply.bk_app_code,
                apply=apply,
                status=ApplyStatusEnum.REJECTED.value,
                gateway=fake_gateway,
                resource=None,
            ).count()
            == 1
        )

    def test_allow_apply_permission(self, mocker, fake_gateway):
        manager = GatewayPermissionDimensionManager()
        target_app_code = "test"

        # 权限申请中
        record = G(
            AppPermissionApplyStatus,
            gateway=fake_gateway,
            bk_app_code=target_app_code,
            grant_dimension="api",
            status="pending",
        )
        result, _ = manager.allow_apply_permission(fake_gateway.id, target_app_code)
        assert result is False

        record.delete()

        # 无权限申请
        result, _ = manager.allow_apply_permission(fake_gateway.id, target_app_code)
        assert result is True

        # 已拥有权限，权限永久有效
        G(AppGatewayPermission, gateway=fake_gateway, bk_app_code=target_app_code, expires=None)
        result, _ = manager.allow_apply_permission(fake_gateway.id, target_app_code)
        assert result is False

        # 已拥有权限，权限将过期
        mocker.patch(
            "apigateway.apps.permission.models.AppGatewayPermission.allow_apply_permission",
            new_callable=mock.PropertyMock(return_value=True),
        )
        result, _ = manager.allow_apply_permission(fake_gateway, target_app_code)
        assert result is True

    def test_create_apply_record(self, fake_gateway, fake_resource):
        manager = GatewayPermissionDimensionManager()
        record = manager.create_apply_record(
            "test",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "",
            180,
            "admin",
        )

        assert AppPermissionRecord.objects.filter(id=record.id).exists()
        assert AppPermissionApply.objects.filter(apply_record_id=record.id).exists()
        assert AppPermissionApplyStatus.objects.filter(gateway=fake_gateway).exists()

    def test_create_apply_record_allows_gateway_without_approvers(self, settings, fake_gateway, fake_resource):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = False
        GatewayMember.objects.filter(gateway=fake_gateway).delete()

        record = GatewayPermissionDimensionManager().create_apply_record(
            "test",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "",
            180,
            "admin",
        )

        assert AppPermissionRecord.objects.filter(id=record.id, gateway=fake_gateway).exists()
        assert AppPermissionApply.objects.filter(apply_record_id=record.id, gateway=fake_gateway).exists()


class TestResourcePermissionDimensionManager:
    def _make_fake_apply(self, fake_gateway):
        r1 = G(Resource, gateway=fake_gateway)
        r2 = G(Resource, gateway=fake_gateway)

        return G(
            AppPermissionApply,
            bk_app_code="test",
            gateway=fake_gateway,
            _resource_ids=f"{r1.id};{r2.id}",
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            status=ApplyStatusEnum.PENDING.value,
        )

    def _make_fake_apply_status(self, fake_apply):
        for resource in Resource.objects.filter(id__in=fake_apply.resource_ids):
            G(
                AppPermissionApplyStatus,
                apply=fake_apply,
                bk_app_code=fake_apply.bk_app_code,
                gateway=fake_apply.gateway,
                resource=resource,
                grant_dimension=GrantDimensionEnum.RESOURCE.value,
                status=ApplyStatusEnum.PENDING.value,
            )

    def test_handle_permission_apply_approved(self, fake_gateway):
        # 审批同意，全部同意
        apply = self._make_fake_apply(fake_gateway)
        self._make_fake_apply_status(apply)

        record = ResourcePermissionDimensionManager().handle_permission_apply(
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.APPROVED.value,
            comment="",
            handled_by="admin",
            part_resource_ids=None,
        )
        assert record.id
        permissions = AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code=apply.bk_app_code)
        assert permissions.count() == 2
        assert {permission.handled_by for permission in permissions} == {"admin"}
        assert (
            AppPermissionApplyStatus.objects.filter(gateway=fake_gateway, bk_app_code=apply.bk_app_code).count() == 0
        )

    def test_handle_permission_apply_rejected(self, fake_gateway):
        # 审批拒绝，全部拒绝
        apply = self._make_fake_apply(fake_gateway)
        self._make_fake_apply_status(apply)

        record = ResourcePermissionDimensionManager().handle_permission_apply(
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.REJECTED.value,
            comment="",
            handled_by="admin",
            part_resource_ids=None,
        )
        assert record.id
        assert AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code=apply.bk_app_code).count() == 0
        assert (
            AppPermissionApplyStatus.objects.filter(
                gateway=fake_gateway,
                bk_app_code=apply.bk_app_code,
                apply=None,
            ).count()
            == 2
        )

    @pytest.mark.parametrize("app_code", ["public", "personal"])
    def test_handle_permission_apply_rejects_oauth2_builtin(self, app_code, fake_gateway):
        apply = self._make_fake_apply(fake_gateway)
        apply.bk_app_code = app_code
        apply.save(update_fields=["bk_app_code"])
        self._make_fake_apply_status(apply)

        with pytest.raises(RequestValidationError):
            ResourcePermissionDimensionManager().handle_permission_apply(
                gateway=fake_gateway,
                apply=apply,
                status=ApplyStatusEnum.APPROVED.value,
                comment="",
                handled_by="admin",
                part_resource_ids=None,
            )

        assert not AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code=app_code).exists()

        record = ResourcePermissionDimensionManager().handle_permission_apply(
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.REJECTED.value,
            comment="",
            handled_by="admin",
            part_resource_ids=None,
        )
        assert record.status == ApplyStatusEnum.REJECTED.value

    def test_handle_permission_apply_partial_approved(self, fake_gateway):
        # 部分审批
        apply = self._make_fake_apply(fake_gateway)
        self._make_fake_apply_status(apply)

        record = ResourcePermissionDimensionManager().handle_permission_apply(
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.PARTIAL_APPROVED.value,
            comment="",
            handled_by="admin",
            part_resource_ids=apply.resource_ids[:1],
        )
        assert record.id
        assert AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code=apply.bk_app_code).count() == 1
        assert (
            AppPermissionApplyStatus.objects.filter(gateway=fake_gateway, bk_app_code=apply.bk_app_code).count() == 1
        )

    def test_save_permission_apply_status(self, fake_gateway):
        apply = self._make_fake_apply(fake_gateway)

        # 新建
        manager = ResourcePermissionDimensionManager()
        manager.save_permission_apply_status(
            bk_app_code=apply.bk_app_code,
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.PENDING.value,
            resources=Resource.objects.filter(id__in=apply.resource_ids),
        )

        assert (
            AppPermissionApplyStatus.objects.filter(
                bk_app_code=apply.bk_app_code,
                apply=apply,
                status=ApplyStatusEnum.PENDING.value,
                gateway=fake_gateway,
            ).count()
            == 2
        )

        # 更新
        manager.save_permission_apply_status(
            bk_app_code=apply.bk_app_code,
            gateway=fake_gateway,
            apply=apply,
            status=ApplyStatusEnum.REJECTED.value,
            resources=Resource.objects.filter(id__in=apply.resource_ids),
        )

        assert (
            AppPermissionApplyStatus.objects.filter(
                bk_app_code=apply.bk_app_code,
                apply=apply,
                status=ApplyStatusEnum.REJECTED.value,
                gateway=fake_gateway,
            ).count()
            == 2
        )

    def test_allow_apply_permission(self, mocker, fake_gateway):
        manager = ResourcePermissionDimensionManager()
        target_app_code = "test"

        # resource_ids 为空
        result, _ = manager.allow_apply_permission(fake_gateway.id, target_app_code, [])
        assert result is True

        result, _ = manager.allow_apply_permission(fake_gateway.id, target_app_code, None)
        assert result is True

        resource = G(Resource, gateway=fake_gateway)

        # 权限申请中
        G(
            AppPermissionApplyStatus,
            gateway=fake_gateway,
            bk_app_code=target_app_code,
            resource=resource,
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            status=ApplyStatusEnum.PENDING.value,
        )
        result, reason = manager.allow_apply_permission(fake_gateway.id, target_app_code, [resource.id])
        assert result is False
        assert require_value(resource.name) in require_value(reason)

        AppPermissionApplyStatus.objects.filter(gateway=fake_gateway, bk_app_code=target_app_code).delete()

        # 无权限申请
        result, _ = manager.allow_apply_permission(fake_gateway.id, target_app_code, [resource.id])
        assert result is True

        # 已拥有权限，权限永久有效
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=target_app_code,
            resource_id=resource.id,
            expires=None,
        )
        result, reason = manager.allow_apply_permission(fake_gateway.id, target_app_code, [resource.id])
        assert result is False
        assert require_value(resource.name) in require_value(reason)

        # 已拥有权限，权限将过期
        mocker.patch(
            "apigateway.apps.permission.models.AppResourcePermission.allow_apply_permission",
            new_callable=mock.PropertyMock(return_value=True),
        )
        result, _ = manager.allow_apply_permission(fake_gateway.id, target_app_code, [resource.id])
        assert result is True

    def test_create_apply_record(self, fake_gateway, fake_resource):
        manager = ResourcePermissionDimensionManager()
        record = manager.create_apply_record(
            "test",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "",
            180,
            "admin",
        )

        assert AppPermissionRecord.objects.filter(id=record.id).exists()
        assert AppPermissionApply.objects.filter(apply_record_id=record.id).exists()
        assert AppPermissionApplyStatus.objects.filter(gateway=fake_gateway).exists()


class TestPermissionDimensionManagerItsmIntegration:
    def test_build_itsm_ticket_apply_resources_for_gateway(self, fake_gateway):
        itsm_grant_dimension, resource_names = PermissionDimensionManager._build_itsm_ticket_apply_resources(
            grant_dimension=GrantDimensionEnum.API.value,
            gateway=fake_gateway,
            resource_ids=[],
        )

        assert itsm_grant_dimension == "gateway"
        assert resource_names == [fake_gateway.name]

    def test_create_apply_record_with_itsm_ticket(self, settings, mocker, fake_gateway, fake_resource):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.return_value = "cb-token-001"
        helper.create_permission_apply_ticket.return_value = {"id": "ticket-001"}
        helper.extract_ticket_id.return_value = "ticket-001"
        mocker.patch("apigateway.biz.permission.manager.ItsmPermissionApplyHelper", return_value=helper)

        manager = GatewayPermissionDimensionManager()
        record = manager.create_apply_record(
            "test-app",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "reason",
            180,
            "admin",
        )

        record.refresh_from_db()
        apply = AppPermissionApply.objects.get(apply_record_id=record.id)

        assert record.itsm_ticket_id == "ticket-001"
        assert apply.itsm_ticket_id == "ticket-001"
        assert apply.itsm_callback_token == "cb-token-001"
        helper.create_permission_apply_ticket.assert_called_once()
        assert helper.create_permission_apply_ticket.call_args.kwargs["callback_token"] == "cb-token-001"
        assert helper.create_permission_apply_ticket.call_args.kwargs["apply_reason"] == "reason"
        assert helper.create_permission_apply_ticket.call_args.kwargs["tenant_id"] == "default"

    @pytest.mark.parametrize(
        ("tenant_mode", "gateway_tenant_id", "expected_tenant_id"),
        [
            ("single", "tenant-1", "tenant-1"),
            ("global", "", "system"),
        ],
    )
    def test_create_apply_record_with_itsm_ticket_passes_gateway_tenant_id(
        self,
        settings,
        mocker,
        fake_gateway,
        fake_resource,
        tenant_mode,
        gateway_tenant_id,
        expected_tenant_id,
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True
        settings.ENABLE_MULTI_TENANT_MODE = True
        fake_gateway.tenant_mode = tenant_mode
        fake_gateway.tenant_id = gateway_tenant_id
        fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.return_value = "cb-token-001"
        helper.create_permission_apply_ticket.return_value = {"id": "ticket-001"}
        mocker.patch("apigateway.biz.permission.manager.ItsmPermissionApplyHelper", return_value=helper)

        GatewayPermissionDimensionManager().create_apply_record(
            "test-app",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "reason",
            180,
            "admin",
        )

        assert helper.create_permission_apply_ticket.call_args.kwargs["tenant_id"] == expected_tenant_id

    def test_create_apply_record_with_itsm_ticket_includes_permission_approvers(
        self, settings, mocker, fake_gateway, fake_resource
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True
        G(
            GatewayMember,
            gateway=fake_gateway,
            username="operator",
            role=GatewayRoleEnum.OPERATOR.value,
        )

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.return_value = "cb-token-001"
        helper.create_permission_apply_ticket.return_value = {"id": "ticket-001"}
        mocker.patch("apigateway.biz.permission.manager.ItsmPermissionApplyHelper", return_value=helper)

        GatewayPermissionDimensionManager().create_apply_record(
            "test-app",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "reason",
            180,
            "admin",
        )

        assert helper.create_permission_apply_ticket.call_args.kwargs["approvers"] == ["admin", "operator"]

    def test_create_apply_record_with_itsm_ticket_fallback_applicant(
        self, settings, mocker, fake_gateway, fake_resource
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.return_value = "cb-token-001"
        helper.create_permission_apply_ticket.return_value = {"id": "ticket-001"}
        mocker.patch("apigateway.biz.permission.manager.ItsmPermissionApplyHelper", return_value=helper)

        get_app_maintainers = mocker.patch(
            "apigateway.biz.permission.manager.get_app_maintainers", return_value=["app-owner"]
        )

        manager = GatewayPermissionDimensionManager()
        manager.create_apply_record(
            "test-app",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "reason",
            180,
            "",
        )

        get_app_maintainers.assert_called_once_with("test-app")
        assert helper.create_permission_apply_ticket.call_args.kwargs["applied_by"] == "app-owner"

    def test_create_apply_record_with_itsm_not_ready(self, settings, mocker, fake_gateway, fake_resource, caplog):
        caplog.set_level("WARNING", logger="apigateway.biz.permission.manager")
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True

        helper = mocker.MagicMock()
        helper.is_ready.return_value = False
        mocker.patch("apigateway.biz.permission.manager.ItsmPermissionApplyHelper", return_value=helper)

        manager = GatewayPermissionDimensionManager()
        record = manager.create_apply_record(
            "test-app",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "reason",
            180,
            "admin",
        )

        record.refresh_from_db()
        assert record.itsm_ticket_id == ""
        helper.create_permission_apply_ticket.assert_not_called()
        assert "Skip creating ITSM ticket for permission apply" in caplog.text
        assert f"record_id={record.id}, gateway_id={fake_gateway.id}, bk_app_code=test-app" in caplog.text

    def test_create_apply_record_persists_callback_token_before_ticket_id(
        self, settings, mocker, fake_gateway, fake_resource, caplog
    ):
        settings.ENABLE_ITSM4_PERMISSION_APPLY = True

        helper = mocker.MagicMock()
        helper.is_ready.return_value = True
        helper.generate_callback_token.return_value = "cb-token-001"
        helper.create_permission_apply_ticket.return_value = {"ticket": {}}
        helper.extract_ticket_id.return_value = ""
        mocker.patch("apigateway.biz.permission.manager.ItsmPermissionApplyHelper", return_value=helper)

        manager = GatewayPermissionDimensionManager()
        record = manager.create_apply_record(
            "test-app",
            fake_gateway,
            [fake_resource.id],
            GrantDimensionEnum.API.value,
            "reason",
            180,
            "admin",
        )

        record.refresh_from_db()
        apply = AppPermissionApply.objects.get(apply_record_id=record.id)

        assert record.itsm_ticket_id == ""
        assert apply.itsm_ticket_id == ""
        assert apply.itsm_callback_token == "cb-token-001"
        assert f"record_id={record.id}, gateway_id={fake_gateway.id}, bk_app_code=test-app" in caplog.text
        assert "cb-token-001" not in caplog.text


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("rollback", [False, True])
def test_permission_mail_signature_preserves_commit_scheduling(rollback, fake_gateway, mocker):
    manager = ResourcePermissionDimensionManager()
    mocker.patch.object(manager, "allow_apply_permission", return_value=(True, ""))
    record = mock.Mock(id=1, itsm_ticket_id="")
    mocker.patch.object(manager, "create_apply_record", return_value=record)
    enqueue = mocker.patch("apigateway.apps.permission.tasks.send_mail_for_perm_apply.apply_async")

    with transaction.atomic():
        assert (
            manager.apply_permission(
                bk_app_code="test-app",
                gateway=fake_gateway,
                resource_ids=[1],
                grant_dimension=GrantDimensionEnum.RESOURCE.value,
                reason="reason",
                expire_days=180,
                username="admin",
            )
            is record
        )
        enqueue.assert_not_called()
        if rollback:
            transaction.set_rollback(True)

    if rollback:
        enqueue.assert_not_called()
    else:
        enqueue.assert_called_once_with((record.id,), {}, ignore_result=True)
