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
import inspect

import pytest
from celery import current_app, signature
from ddf import G
from django.db import DatabaseError, connection
from django.test import override_settings
from django.utils import timezone

from apigateway.apps.mcp_server.models import MCPServerAppPermissionApply
from apigateway.apps.permission.constants import GrantTypeEnum
from apigateway.apps.permission.models import AppGatewayPermission, AppPermissionRecord, AppResourcePermission
from apigateway.apps.permission.tasks import (
    AppPermissionExpiringSoonAlerter,
    async_fill_gateway_or_resource_itsm_approver,
    async_fill_mcp_server_itsm_approver,
    delete_old_app_resource_permission_records,
    renew_app_resource_permission,
    sync_pending_itsm_ticket_status,
)
from apigateway.biz.bk_itsm import fill_gateway_or_resource_itsm_approver, fill_mcp_server_itsm_approver
from apigateway.common.error_codes import APIError, error_codes
from apigateway.utils.time import NeverExpiresTime, now_datetime, to_datetime_from_now


class TestRenewAppResourcePermission:
    def test(self, fake_gateway, unique_id):
        bk_app_code = unique_id

        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=bk_app_code,
            resource_id=1,
            expires=to_datetime_from_now(days=3),
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=bk_app_code,
            resource_id=2,
            expires=to_datetime_from_now(days=-3),
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=bk_app_code,
            resource_id=3,
            expires=to_datetime_from_now(days=3),
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=bk_app_code,
            resource_id=4,
            expires=to_datetime_from_now(days=720),
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code=bk_app_code,
            resource_id=5,
            expires=to_datetime_from_now(days=170),
        )

        renew_app_resource_permission()

        assert AppResourcePermission.objects.get(
            gateway_id=fake_gateway.id, bk_app_code=bk_app_code, resource_id=1
        ).expires > to_datetime_from_now(days=179)
        assert (
            AppResourcePermission.objects.get(
                gateway_id=fake_gateway.id, bk_app_code=bk_app_code, resource_id=2
            ).expires
            < now_datetime()
        )
        assert AppResourcePermission.objects.get(
            gateway_id=fake_gateway.id, bk_app_code=bk_app_code, resource_id=3
        ).expires > to_datetime_from_now(days=179)
        assert AppResourcePermission.objects.get(
            gateway_id=fake_gateway.id, bk_app_code=bk_app_code, resource_id=4
        ).expires > to_datetime_from_now(days=719)
        assert AppResourcePermission.objects.get(
            gateway_id=fake_gateway.id, bk_app_code=bk_app_code, resource_id=5
        ).expires > to_datetime_from_now(days=179)


class TestAppPermissionExpiringSoonAlerter:
    def test_get_permissions_expiring_soon(self, fake_resource_ctx, unique_id):
        now = timezone.now()
        fake_gateway = fake_resource_ctx[0].gateway

        G(AppGatewayPermission, gateway=fake_gateway, expires=now + datetime.timedelta(days=20), bk_app_code=unique_id)

        resource1 = fake_resource_ctx[0]
        resource2 = fake_resource_ctx[1]
        resource3 = fake_resource_ctx[2]
        resource4 = fake_resource_ctx[3]
        resource5 = fake_resource_ctx[4]

        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource1.id,
            expires=now + datetime.timedelta(days=10),
            bk_app_code=unique_id,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource2.id,
            expires=now + datetime.timedelta(days=70),
            bk_app_code=unique_id,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource3.id,
            expires=now + datetime.timedelta(days=15),
            bk_app_code="test2",
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource4.id,
            expires=now + datetime.timedelta(days=15),
            bk_app_code="test2",
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource5.id,
            expires=now + datetime.timedelta(days=15),
            bk_app_code="test2",
        )

        alerter = AppPermissionExpiringSoonAlerter(30, [])
        result = alerter._get_permissions_expiring_soon()
        assert len(result[unique_id]) == 2
        assert len(result["test2"]) == 1

    def test_filter_permissions(self, fake_resource_ctx, unique_id):
        now = timezone.now()
        fake_gateway = fake_resource_ctx[0].gateway

        resource1 = fake_resource_ctx[0]
        resource2 = fake_resource_ctx[1]
        resource3 = fake_resource_ctx[2]

        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource1.id,
            expires=now + datetime.timedelta(hours=24 * 1 + 1),
            bk_app_code=unique_id,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource2.id,
            expires=now + datetime.timedelta(hours=24 * 3 + 2),
            bk_app_code=unique_id,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource3.id,
            expires=now + datetime.timedelta(hours=24 * 7 + 1),
            bk_app_code=unique_id,
        )

        alerter = AppPermissionExpiringSoonAlerter(30, [1, 3])

        permissions = alerter._get_permissions_expiring_soon()
        assert len(permissions[unique_id]) == 3

        result = alerter._filter_permissions(permissions)
        assert len(result[unique_id]) == 2

        fake_gateway.status = 0
        fake_gateway.save()

        result = alerter._filter_permissions(permissions)
        assert len(result.get(unique_id, [])) == 0

    def test_complete_permissions(self, fake_resource_ctx, unique_id):
        now = timezone.now()
        fake_gateway = fake_resource_ctx[0].gateway

        resource1 = fake_resource_ctx[0]
        resource2 = fake_resource_ctx[1]
        resource3 = fake_resource_ctx[2]

        G(
            AppResourcePermission,
            gateway=fake_gateway,
            expires=now + datetime.timedelta(days=1),
            bk_app_code=unique_id,
            resource_id=resource1.id,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            expires=now + datetime.timedelta(days=2),
            bk_app_code=unique_id,
            resource_id=resource2.id,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            expires=now + datetime.timedelta(days=3),
            bk_app_code=unique_id,
            resource_id=resource3.id,
        )

        alerter = AppPermissionExpiringSoonAlerter(30, [])

        permissions = alerter._get_permissions_expiring_soon()
        alerter._complete_permissions(permissions)
        assert permissions[unique_id][0]["gateway_name"] == fake_gateway.name

    def test_get_permissions_expiring_soon_skip_when_gateway_perm_is_forever(self, fake_resource_ctx, unique_id):
        """应用拥有永久网关维度权限时，对应的资源维度权限过期告警应被忽略"""
        now = timezone.now()
        fake_gateway = fake_resource_ctx[0].gateway
        resource1 = fake_resource_ctx[0]

        G(
            AppGatewayPermission,
            gateway=fake_gateway,
            bk_app_code=unique_id,
            expires=NeverExpiresTime.time,
        )
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource1.id,
            expires=now + datetime.timedelta(days=10),
            bk_app_code=unique_id,
        )

        alerter = AppPermissionExpiringSoonAlerter(30, [])
        result = alerter._get_permissions_expiring_soon()

        assert len(result[unique_id]) == 0

    def test_get_permissions_expiring_soon_alert_when_no_forever_gateway_perm(self, fake_resource_ctx, unique_id):
        """应用没有永久网关维度权限时，资源维度权限过期告警应正常触发"""
        now = timezone.now()
        fake_gateway = fake_resource_ctx[0].gateway
        resource1 = fake_resource_ctx[0]

        G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=resource1.id,
            expires=now + datetime.timedelta(days=10),
            bk_app_code=unique_id,
        )

        alerter = AppPermissionExpiringSoonAlerter(30, [])
        result = alerter._get_permissions_expiring_soon()

        assert len(result[unique_id]) == 1

    def test_send_alert_skip_failed_app(self, mocker):
        alerter = AppPermissionExpiringSoonAlerter(30, [])
        permissions = {
            "missing-app": [{"gateway_name": "gateway", "grant_dimension": 1, "resource_name": "resource"}],
            "valid-app": [{"gateway_name": "gateway", "grant_dimension": 1, "resource_name": "resource"}],
        }

        mocker.patch(
            "apigateway.apps.permission.tasks.get_app_maintainers",
            side_effect=[Exception("not found"), ["maintainer"]],
        )
        get_tenant_id = mocker.patch(
            "apigateway.apps.permission.tasks.get_tenant_id_for_app_developers",
            return_value="tenant-1",
        )
        mocker.patch("apigateway.apps.permission.tasks.render_to_string", return_value="mail-content")
        mocker.patch("apigateway.apps.permission.tasks.read_file", return_value=b"logo")
        send_mail = mocker.patch("apigateway.apps.permission.tasks.cmsi_component.send_mail")
        log_exception = mocker.patch("apigateway.apps.permission.tasks.logger.exception")

        alerter._send_alert(permissions)

        log_exception.assert_called_once_with(
            "failed to send app permission expiring soon alert for bk_app_code=%s",
            "missing-app",
        )
        get_tenant_id.assert_called_once_with("valid-app")
        send_mail.assert_called_once()

    def test_send_alert_skips_app_without_maintainers_and_continues(self, mocker):
        alerter = AppPermissionExpiringSoonAlerter(30, [])
        permissions = {
            "missing-app": [{"gateway_name": "gateway", "grant_dimension": 1, "resource_name": "resource"}],
            "valid-app": [{"gateway_name": "gateway", "grant_dimension": 1, "resource_name": "resource"}],
        }

        mocker.patch(
            "apigateway.apps.permission.tasks.get_app_maintainers",
            side_effect=[[], ["maintainer"]],
        )
        get_tenant_id = mocker.patch(
            "apigateway.apps.permission.tasks.get_tenant_id_for_app_developers",
            return_value="tenant-1",
        )
        mocker.patch("apigateway.apps.permission.tasks.render_to_string", return_value="mail-content")
        mocker.patch("apigateway.apps.permission.tasks.read_file", return_value=b"logo")
        send_mail = mocker.patch("apigateway.apps.permission.tasks.cmsi_component.send_mail")
        log_exception = mocker.patch("apigateway.apps.permission.tasks.logger.exception")

        alerter._send_alert(permissions)

        log_exception.assert_not_called()
        get_tenant_id.assert_called_once_with("valid-app")
        send_mail.assert_called_once()


@pytest.mark.parametrize(
    ("task", "business_function", "legacy_name", "kwargs"),
    [
        (
            async_fill_gateway_or_resource_itsm_approver,
            fill_gateway_or_resource_itsm_approver,
            "apigateway.apps.permission.tasks.async_fill_gateway_or_resource_itsm_approver",
            {"grant_dimension": "api", "record_id": 1, "ticket_id": "ticket-001"},
        ),
        (
            async_fill_mcp_server_itsm_approver,
            fill_mcp_server_itsm_approver,
            "apigateway.apps.permission.tasks.async_fill_mcp_server_itsm_approver",
            {"apply_id": 1, "ticket_id": "ticket-001"},
        ),
    ],
)
def test_itsm_backfill_task_contract(task, business_function, legacy_name, kwargs):
    assert task.name == legacy_name
    assert task.ignore_result is True
    assert task.autoretry_for == (APIError, DatabaseError)
    assert task.max_retries == 5
    assert task.retry_backoff == 10
    assert task.retry_backoff_max == 300
    assert task.retry_jitter is True
    assert list(inspect.signature(task.run).parameters) == list(kwargs)
    assert inspect.unwrap(current_app.tasks[legacy_name].run) is business_function


@pytest.mark.parametrize("dimension", ["gateway", "mcp_server"])
def test_itsm_backfill_task_retries_on_transient_error_and_recovers(dimension, fake_gateway, mocker):
    ok_result = mocker.Mock(get_actual_approver=mocker.Mock(return_value="actual-approver"))
    approval_tasks = mocker.patch(
        "apigateway.biz.bk_itsm.approver.list_approval_tasks",
        side_effect=[error_codes.REMOTE_REQUEST_ERROR.format("itsm timeout"), ok_result],
    )
    if dimension == "gateway":
        record = G(
            AppPermissionRecord,
            gateway=fake_gateway,
            bk_app_code="retry-app",
            status="approved",
            handled_by="itsm",
        )
        permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="retry-app", handled_by="itsm")
        task = async_fill_gateway_or_resource_itsm_approver
        kwargs = {"grant_dimension": "api", "record_id": record.id, "ticket_id": "ticket-001"}
    else:
        record = G(MCPServerAppPermissionApply, status="approved", handled_by="itsm")
        permission = None
        task = async_fill_mcp_server_itsm_approver
        kwargs = {"apply_id": record.id, "ticket_id": "ticket-001"}

    result = task.apply(kwargs=kwargs)
    assert result.get(propagate=True) is None
    assert approval_tasks.call_count == 2

    record.refresh_from_db()
    assert record.handled_by == "actual-approver"
    if permission is not None:
        permission.refresh_from_db()
        assert permission.handled_by == "actual-approver"


@pytest.mark.parametrize("dimension", ["gateway", "mcp_server"])
def test_itsm_backfill_task_raises_after_retries_exhausted(dimension, fake_gateway, mocker):
    approval_tasks = mocker.patch(
        "apigateway.biz.bk_itsm.approver.list_approval_tasks",
        side_effect=error_codes.REMOTE_REQUEST_ERROR.format("itsm down"),
    )
    if dimension == "gateway":
        record = G(AppPermissionRecord, gateway=fake_gateway, status="approved", handled_by="itsm")
        task = async_fill_gateway_or_resource_itsm_approver
        kwargs = {"grant_dimension": "api", "record_id": record.id, "ticket_id": "ticket-001"}
    else:
        record = G(MCPServerAppPermissionApply, status="approved", handled_by="itsm")
        task = async_fill_mcp_server_itsm_approver
        kwargs = {"apply_id": record.id, "ticket_id": "ticket-001"}

    mocker.patch.object(task, "max_retries", 2)
    result = task.apply(kwargs=kwargs)
    with pytest.raises(APIError, match="itsm down"):
        result.get(propagate=True)

    assert approval_tasks.call_count == 3
    record.refresh_from_db()
    assert record.handled_by == "itsm"


def test_itsm_backfill_task_does_not_retry_non_transient_error(fake_gateway, mocker):
    approval_tasks = mocker.patch(
        "apigateway.biz.bk_itsm.approver.list_approval_tasks",
        side_effect=ValueError("unexpected schema"),
    )
    record = G(AppPermissionRecord, gateway=fake_gateway, status="approved", handled_by="itsm")

    result = async_fill_gateway_or_resource_itsm_approver.apply(
        kwargs={"grant_dimension": "api", "record_id": record.id, "ticket_id": "ticket-001"}
    )
    with pytest.raises(ValueError, match="unexpected schema"):
        result.get(propagate=True)

    assert approval_tasks.call_count == 1
    record.refresh_from_db()
    assert record.handled_by == "itsm"


@pytest.mark.parametrize("dimension", ["gateway", "resource", "mcp_server"])
@pytest.mark.parametrize("use_positional_args", [False, True])
def test_itsm_backfill_legacy_message_updates_approver(dimension, use_positional_args, fake_gateway, mocker):
    approval_tasks = mocker.patch("apigateway.biz.bk_itsm.approver.list_approval_tasks")
    approval_tasks.return_value.get_actual_approver.return_value = "actual-approver"
    if dimension != "mcp_server":
        record = G(AppPermissionRecord, gateway=fake_gateway, status="rejected", handled_by="itsm")
        legacy_name = "apigateway.apps.permission.tasks.async_fill_gateway_or_resource_itsm_approver"
        kwargs = {
            "grant_dimension": "api" if dimension == "gateway" else "resource",
            "record_id": record.id,
            "ticket_id": "ticket-001",
        }
    else:
        record = G(MCPServerAppPermissionApply, handled_by="itsm")
        legacy_name = "apigateway.apps.permission.tasks.async_fill_mcp_server_itsm_approver"
        kwargs = {"apply_id": record.id, "ticket_id": "ticket-001"}

    task = signature(legacy_name)
    result = task.apply(args=list(kwargs.values())) if use_positional_args else task.apply(kwargs=kwargs)
    assert result.get(propagate=True) is None

    record.refresh_from_db()
    assert record.handled_by == "actual-approver"
    approval_tasks.assert_called_once_with("ticket-001", tenant_id="default")


@pytest.mark.parametrize("enabled", [True, False])
def test_sync_pending_itsm_ticket_status(settings, mocker, enabled):
    settings.ENABLE_ITSM4_PERMISSION_APPLY = enabled
    mock_syncer = mocker.patch("apigateway.apps.permission.tasks.ItsmTicketStatusSyncer")

    sync_pending_itsm_ticket_status()

    assert mock_syncer.return_value.sync.called is enabled


class TestDeleteOldAppResourcePermissionRecords:
    @pytest.mark.parametrize(
        "now, test_cutoff, all_cutoff",
        [
            (
                datetime.datetime(2026, 12, 1, 12, tzinfo=datetime.timezone.utc),
                datetime.datetime(2026, 10, 31, 12, tzinfo=datetime.timezone.utc),
                datetime.datetime(2024, 11, 30, 12, tzinfo=datetime.timezone.utc),
            ),
            (
                datetime.datetime(2024, 2, 29, 12, tzinfo=datetime.timezone.utc),
                datetime.datetime(2024, 1, 29, 12, tzinfo=datetime.timezone.utc),
                datetime.datetime(2022, 2, 27, 12, tzinfo=datetime.timezone.utc),
            ),
        ],
    )
    @override_settings(DEFAULT_TEST_APP={"bk_app_code": "default-test-app"})
    def test_retention_boundaries(self, mocker, fake_gateway, now, test_cutoff, all_cutoff):
        mocker.patch("django.utils.timezone.now", return_value=now)
        tick = datetime.timedelta(microseconds=1)
        retained_ids = set()
        for bk_app_code in ["default-test-app", "other-app"]:
            cutoff = test_cutoff if bk_app_code == "default-test-app" else all_cutoff
            expirations = [
                all_cutoff - tick,
                all_cutoff,
                all_cutoff + tick,
                test_cutoff - tick,
                test_cutoff,
                test_cutoff + tick,
                now - datetime.timedelta(days=30),
                now,
                now + tick,
                NeverExpiresTime.time,
                None,
            ]
            for resource_id, expires in enumerate(expirations, start=1):
                permission = G(
                    AppResourcePermission,
                    gateway=fake_gateway,
                    bk_app_code=bk_app_code,
                    resource_id=resource_id,
                    expires=expires,
                )
                if expires is None:
                    # Model writes normalize None; preserve an actual legacy SQL NULL.
                    with connection.cursor() as cursor:
                        cursor.execute(
                            "UPDATE permission_app_resource SET expires = NULL WHERE id = %s", [permission.id]
                        )
                    assert AppResourcePermission.objects.filter(id=permission.id, expires__isnull=True).exists()
                if expires is None or expires >= cutoff:
                    retained_ids.add(permission.id)

        for _ in range(2):
            delete_old_app_resource_permission_records()
            assert set(AppResourcePermission.objects.values_list("id", flat=True)) == retained_ids

    @override_settings(DEFAULT_TEST_APP={"bk_app_code": "default-test-app"})
    def test_batches_run_in_order_and_can_be_repeated(self, mocker, fake_gateway, caplog):
        now = datetime.datetime(2026, 12, 1, 12, tzinfo=datetime.timezone.utc)
        mocker.patch("django.utils.timezone.now", return_value=now)
        retained = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="default-test-app",
            resource_id=0,
            expires=now,
        )
        groups = {}
        for bk_app_code, size in [("default-test-app", 2001), ("other-app", 2002)]:
            permissions = AppResourcePermission.objects.bulk_create(
                [
                    AppResourcePermission(
                        gateway=fake_gateway,
                        bk_app_code=bk_app_code,
                        resource_id=resource_id,
                        grant_type=GrantTypeEnum.APPLY.value,
                        # Later IDs expire earlier: deletion must follow ID, not expiry.
                        expires=now - datetime.timedelta(days=1500 + resource_id),
                    )
                    for resource_id in range(1, size + 1)
                ]
            )
            groups[bk_app_code] = [permission.id for permission in permissions]

        with caplog.at_level("INFO", logger=delete_old_app_resource_permission_records.run.__module__):
            delete_old_app_resource_permission_records()
            # The first batch removes 2,000 test-app rows. The second removes the
            # last test-app row and 1,999 other-app rows, in ascending ID order.
            assert set(AppResourcePermission.objects.values_list("id", flat=True)) == {
                retained.id,
                *groups["other-app"][1999:],
            }
            assert [record.args[0] for record in caplog.records if record.msg.startswith("deleted %s")] == [
                2000,
                2000,
            ]
            assert [record.msg for record in caplog.records if record.msg.startswith("deleted %s")] == [
                "deleted %s default test app resource permission records older than %s",
                "deleted %s app resource permission records older than %s",
            ]

            caplog.clear()
            delete_old_app_resource_permission_records()
            assert set(AppResourcePermission.objects.values_list("id", flat=True)) == {retained.id}
            assert [record.args[0] for record in caplog.records if record.msg.startswith("deleted %s")] == [0, 3]

            caplog.clear()
            delete_old_app_resource_permission_records()
            assert set(AppResourcePermission.objects.values_list("id", flat=True)) == {retained.id}
            assert [record.args[0] for record in caplog.records if record.msg.startswith("deleted %s")] == [0, 0]

    @override_settings(DEFAULT_TEST_APP={"bk_app_code": "default-test-app"})
    def test_delete_expired_records(self, fake_gateway):
        default_test_app_old_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="default-test-app",
            resource_id=1,
            expires=to_datetime_from_now(days=-31),
        )
        default_test_app_recent_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="default-test-app",
            resource_id=2,
            expires=to_datetime_from_now(days=-29),
        )
        other_app_old_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="other-app",
            resource_id=3,
            expires=to_datetime_from_now(days=-(365 * 4)),
        )
        other_app_recent_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="other-app",
            resource_id=4,
            expires=to_datetime_from_now(days=-31),
        )
        not_expired_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="default-test-app",
            resource_id=5,
            expires=to_datetime_from_now(days=1),
        )
        permanent_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="default-test-app",
            resource_id=6,
            expires=None,
        )

        delete_old_app_resource_permission_records()

        assert not AppResourcePermission.objects.filter(id=default_test_app_old_permission.id).exists()
        assert not AppResourcePermission.objects.filter(id=other_app_old_permission.id).exists()
        assert AppResourcePermission.objects.filter(id=default_test_app_recent_permission.id).exists()
        assert AppResourcePermission.objects.filter(id=other_app_recent_permission.id).exists()
        assert AppResourcePermission.objects.filter(id=not_expired_permission.id).exists()
        assert AppResourcePermission.objects.filter(id=permanent_permission.id).exists()
