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

from io import StringIO

import pytest
from ddf import G
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection
from django.db.models.signals import post_delete

from apigateway.apps.permission.models import (
    AppGatewayPermission,
    AppPermissionApply,
    AppPermissionApplyStatus,
    AppPermissionRecord,
    AppResourcePermission,
)
from apigateway.core.models import Gateway
from apigateway.utils.time import NeverExpiresTime, to_datetime_from_now

pytestmark = pytest.mark.django_db

COMMAND = "cleanup_deleted_app_permissions"


def test_preview_then_delete_only_listed_permissions(fake_gateway):
    other_gateway = G(Gateway)
    G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="removed", expires=NeverExpiresTime.time)
    G(AppGatewayPermission, gateway=other_gateway, bk_app_code="removed")
    G(AppResourcePermission, gateway=fake_gateway, bk_app_code="removed", resource_id=1)
    G(
        AppResourcePermission,
        gateway=other_gateway,
        bk_app_code="gone",
        resource_id=2,
        expires=to_datetime_from_now(days=-1),
    )
    keep = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="removed-more")
    virtual = G(AppResourcePermission, gateway=fake_gateway, bk_app_code="v_mcp_1_removed", resource_id=1)
    record = G(AppPermissionRecord, gateway=fake_gateway, bk_app_code="removed")
    apply = G(AppPermissionApply, gateway=fake_gateway, bk_app_code="removed", apply_record_id=record.id)
    status = G(AppPermissionApplyStatus, gateway=fake_gateway, bk_app_code="removed", apply=apply)

    args = ["--app-codes", "removed", "gone", "removed", "unknown"]
    output = StringIO()
    call_command(COMMAND, *args, stdout=output)
    assert "mode=dry-run requested_apps=3 gateway_permissions=2 resource_permissions=2" in output.getvalue()
    assert AppGatewayPermission.objects.count() == 3
    assert AppResourcePermission.objects.count() == 3

    for count in (2, 0):
        output = StringIO()
        call_command(COMMAND, *args, "--apply", stdout=output)
        assert (
            f"mode=apply requested_apps=3 gateway_permissions={count} resource_permissions={count}"
            in output.getvalue()
        )
        assert list(AppGatewayPermission.objects.all()) == [keep]
        assert list(AppResourcePermission.objects.all()) == [virtual]
        for obj in (record, apply, status):
            obj.refresh_from_db()


def test_file_with_multiple_batches(tmp_path, fake_gateway):
    path = tmp_path / "apps.txt"
    path.write_text("\n".join([" app0 ", "", *(f"app{i}" for i in range(1, 1001))]), encoding="utf-8")
    G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="app0")
    G(AppResourcePermission, gateway=fake_gateway, bk_app_code="app1000", resource_id=1)

    call_command(COMMAND, "--file", str(path), "--apply")

    assert not AppGatewayPermission.objects.exists()
    assert not AppResourcePermission.objects.exists()


@pytest.mark.parametrize("invalid", ["", "*", "public", "personal", "v_mcp_1_app", "app1,app2"])
def test_reject_entire_list_before_deletion(invalid, fake_gateway):
    perm = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="removed")
    with pytest.raises(CommandError, match="Invalid or reserved app code"):
        call_command(COMMAND, "--app-codes", "removed", invalid, "--apply")
    perm.refresh_from_db()


def test_empty_or_missing_file(tmp_path):
    path = tmp_path / "apps.txt"
    with pytest.raises(CommandError):
        call_command(COMMAND, "--file", str(path), "--apply")
    path.write_text("  \n", encoding="utf-8")
    with pytest.raises(CommandError):
        call_command(COMMAND, "--file", str(path), "--apply")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("failed_resource_id", "remaining_gateways", "remaining_resources"), [(0, 1, 501), (500, 0, 1)]
)
def test_failure_rolls_back_only_current_batch(
    fake_gateway, mocker, failed_resource_id, remaining_gateways, remaining_resources
):
    def check_delay(seconds):
        assert seconds == 0.1
        assert not connection.in_atomic_block

    sleep = mocker.patch(
        "apigateway.apps.permission.management.commands.cleanup_deleted_app_permissions.time.sleep",
        side_effect=check_delay,
    )
    G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="removed")
    AppResourcePermission.objects.bulk_create(
        [AppResourcePermission(gateway=fake_gateway, bk_app_code="removed", resource_id=i) for i in range(501)]
    )

    def fail_delete(sender, instance, **kwargs):
        if instance.resource_id == failed_resource_id:
            raise DatabaseError("interrupted")

    args = ["--app-codes", "removed", "--apply"]
    post_delete.connect(fail_delete, sender=AppResourcePermission)
    try:
        with pytest.raises(DatabaseError, match="interrupted"):
            call_command(COMMAND, *args)
    finally:
        post_delete.disconnect(fail_delete, sender=AppResourcePermission)

    assert sleep.call_count == (1 if failed_resource_id == 500 else 0)
    assert AppGatewayPermission.objects.count() == remaining_gateways
    assert list(AppResourcePermission.objects.order_by("pk").values_list("resource_id", flat=True)) == list(
        range(501 - remaining_resources, 501)
    )

    output = StringIO()
    call_command(COMMAND, *args, stdout=output)
    assert f"gateway_permissions={remaining_gateways} resource_permissions={remaining_resources}" in output.getvalue()
    assert not AppGatewayPermission.objects.exists()
    assert not AppResourcePermission.objects.exists()
