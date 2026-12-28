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

from importlib import import_module
from unittest.mock import Mock

import pytest
from celery import current_app
from django.db import OperationalError

from apigateway.controller.tasks.release import _release_gateway, update_release_data_after_success
from apigateway.core.constants import (
    PublishEventEnum,
    PublishEventNameTypeEnum,
    PublishEventStatusEnum,
    PublishSourceEnum,
    ReleaseHistoryStatusEnum,
    StageStatusEnum,
)
from apigateway.core.models import PublishEvent, ReleasedResource, ReleaseHistory


@pytest.mark.no_meta_schema
@pytest.mark.parametrize(
    "module_name, task_name",
    [
        ("release", "release_gateway_by_registry"),
        ("release", "update_release_data_after_success"),
        ("syncing", "rolling_update_release"),
        ("syncing", "revoke_release"),
    ],
)
def test_publish_lifecycle_tasks_keep_registered_names(module_name, task_name):
    module_path = f"apigateway.controller.tasks.{module_name}"
    task = getattr(import_module(module_path), task_name)
    registered_name = f"{module_path}.{task_name}"

    assert task.name == registered_name
    assert current_app.tasks[registered_name] is task._get_current_object()
    assert task.signature().task == registered_name
    assert task.ignore_result is True


@pytest.mark.no_meta_schema
@pytest.mark.django_db
def test_update_release_success_reconciles_without_reversing_publish_on_failure(mocker):
    latest_event = Mock(gateway_id=10)
    latest_event.get_release_history_status.return_value = ReleaseHistoryStatusEnum.SUCCESS.value
    mocker.patch(
        "apigateway.controller.tasks.release.PublishEvent.objects.get_release_history_id_to_latest_publish_event_map",
        return_value={1: latest_event},
    )
    gateway = Mock(id=10)
    stage = Mock(id=20)
    release = Mock(id=30, gateway=gateway, gateway_id=10, stage=stage, stage_id=stage.id)
    resource_version = Mock(id=40)
    mocker.patch("apigateway.controller.tasks.release.lock_publish_gateway", return_value=gateway)
    locked = mocker.patch("apigateway.controller.tasks.release.Release.objects.select_for_update")
    locked.return_value.filter.return_value.order_by.return_value.in_bulk.return_value = {30: release}
    mocker.patch(
        "apigateway.controller.tasks.release.PublishEvent.objects.filter"
    ).return_value.exists.return_value = False
    mocker.patch(
        "apigateway.controller.tasks.release.ResourceVersion.objects.get",
        return_value=resource_version,
    )
    mocker.patch("apigateway.controller.tasks.release.Stage.objects.select_for_update")
    mocker.patch("apigateway.controller.tasks.release.Stage.objects.filter")
    mocker.patch("apigateway.controller.tasks.release.ReleasedResource.objects")
    mocker.patch("apigateway.controller.tasks.release.clear_unreleased_resource")
    mocker.patch(
        "apigateway.controller.tasks.release.ResourceDocVersion.objects.get_by_resource_version_id",
        return_value=Mock(),
    )
    mocker.patch("apigateway.controller.tasks.release.ReleasedResourceDoc.objects")
    mocker.patch("apigateway.controller.tasks.release.clear_unreleased_resource_doc")
    update_resource_names = mocker.patch(
        "apigateway.controller.tasks.release.update_stage_mcp_server_related_resource_names"
    )
    send_task = mocker.patch("apigateway.controller.tasks.release.current_app.send_task")
    reconcile = mocker.patch(
        "apigateway.controller.tasks.release.OAuth2BuiltinPermissionReconciler"
    ).return_value.reconcile_gateway
    reconcile.side_effect = RuntimeError("redis unavailable")
    events = []
    release.save.side_effect = lambda: events.append("save_release")
    update_resource_names.side_effect = lambda *args: events.append("update_resource_names")
    send_task.side_effect = lambda *args, **kwargs: events.append("schedule_cleanup")

    update_release_data_after_success(
        publish_id=1,
        release_id=30,
        resource_version_id=40,
        author="admin",
        comment="",
    )

    reconcile.assert_called_once_with(gateway)
    assert events == ["save_release", "update_resource_names", "schedule_cleanup"]
    send_task.assert_called_once_with(
        "apigateway.apps.mcp_server.tasks.reconcile_stage_mcp_server_permissions_after_release",
        kwargs={
            "stage_id": stage.id,
            "expected_resource_version_id": resource_version.id,
            "expected_release_history_id": 1,
        },
        countdown=120,
    )


@pytest.mark.no_meta_schema
def test_release_gateway_raises_when_distribution_returns_failure(mocker):
    distributor = Mock()
    distributor.distribute.return_value = False, "etcd sync failed"
    release_history = Mock(id=1)
    procedure_logger = Mock(release_task_id="task-1")
    mocker.patch("apigateway.controller.tasks.release.PublishEventReporter.report_create_publish_task_success")
    mocker.patch("apigateway.controller.tasks.release.PublishEventReporter.report_distribute_config_doing")
    report_failure = mocker.patch(
        "apigateway.controller.tasks.release.PublishEventReporter.report_distribute_config_failure"
    )

    with pytest.raises(RuntimeError, match="etcd sync failed"):
        _release_gateway(distributor, release_history, procedure_logger)

    report_failure.assert_called_once_with(release_history, "etcd sync failed")


@pytest.mark.parametrize("newer_loaded", [True, False])
def test_late_release_callback_respects_newer_success(
    mocker, fake_release, fake_release_history, fake_publish_success_event, fake_resource_version_v2, newer_loaded
):
    """An older callback may wake up after another version was already loaded."""
    send_task = mocker.patch("apigateway.controller.tasks.release.current_app.send_task")
    mocker.patch("apigateway.controller.tasks.release.OAuth2BuiltinPermissionReconciler")
    newer = ReleaseHistory.objects.create(
        gateway=fake_release.gateway, stage=fake_release.stage, resource_version=fake_resource_version_v2
    )
    PublishEvent.objects.create(
        gateway=newer.gateway,
        stage=newer.stage,
        publish=newer,
        name=PublishEventEnum.LOAD_CONFIGURATION.value,
        status=PublishEventStatusEnum.SUCCESS.value if newer_loaded else PublishEventStatusEnum.FAILURE.value,
        step=PublishEventNameTypeEnum.get_event_step(PublishEventEnum.LOAD_CONFIGURATION.value),
    )

    if newer_loaded:
        update_release_data_after_success(newer.id, fake_release.id, newer.resource_version_id, "admin", "new")
    update_release_data_after_success(
        fake_release_history.id, fake_release.id, fake_release_history.resource_version_id, "admin", "old"
    )

    expected = newer if newer_loaded else fake_release_history
    fake_release.refresh_from_db()
    assert fake_release.resource_version_id == expected.resource_version_id
    assert fake_release.comment == ("new" if newer_loaded else "old")
    assert set(
        ReleasedResource.objects.filter(gateway=newer.gateway).values_list("resource_version_id", flat=True)
    ) == {expected.resource_version_id}
    assert send_task.call_count == 1
    assert send_task.call_args.kwargs["kwargs"]["expected_release_history_id"] == expected.id


def test_deleted_publish_stops_polling(mocker, fake_release, fake_release_history):
    publish_id, release_id = fake_release_history.pk, fake_release.pk
    fake_release_history.delete()
    fake_release.delete()
    sleep = mocker.patch(
        "apigateway.controller.tasks.release.time.sleep", side_effect=[None, AssertionError("polled again")]
    )
    send = mocker.patch("apigateway.controller.tasks.release.current_app.send_task")
    update_release_data_after_success(publish_id, release_id, 1, "admin", "")
    assert sleep.call_count == 1
    send.assert_not_called()


@pytest.mark.parametrize(("errno", "failures", "attempts"), [(1213, 1, 2), (1213, 3, 3), (1205, 1, 1)])
def test_callback_retries_only_rolled_back_deadlocks(
    mocker, fake_release, fake_release_history, fake_publish_success_event, errno, failures, attempts
):
    send = mocker.patch("apigateway.controller.tasks.release.current_app.send_task")
    mocker.patch("apigateway.controller.tasks.release.OAuth2BuiltinPermissionReconciler")
    previous = fake_release.comment
    seen = []

    def write(*args):
        fake_release.refresh_from_db()
        seen.append(fake_release.comment)
        if len(seen) <= failures:
            raise OperationalError(errno, "database error")

    mocker.patch(
        "apigateway.controller.tasks.release.update_stage_mcp_server_related_resource_names", side_effect=write
    )
    args = (fake_release_history.pk, fake_release.pk, fake_release_history.resource_version_id, "admin", "new")
    if failures >= attempts:
        with pytest.raises(OperationalError):
            update_release_data_after_success(*args)
        send.assert_not_called()
        fake_release.refresh_from_db()
        assert fake_release.comment == previous
    else:
        update_release_data_after_success(*args)
        send.assert_called_once()
    assert seen == ["new"] * attempts


def test_late_callback_does_not_reactivate_disabled_stage(
    mocker, fake_release, fake_release_history, fake_publish_success_event
):
    send = mocker.patch("apigateway.controller.tasks.release.current_app.send_task")
    stage = fake_release.stage
    stage.status = StageStatusEnum.INACTIVE.value
    stage.save()
    newer = ReleaseHistory.objects.create(
        gateway=fake_release.gateway,
        stage=stage,
        resource_version=fake_release.resource_version,
        source=PublishSourceEnum.STAGE_DISABLE.value,
    )
    PublishEvent.objects.create(
        gateway=newer.gateway,
        stage=stage,
        publish=newer,
        name=PublishEventEnum.DISTRIBUTE_CONFIGURATION.value,
        status=PublishEventStatusEnum.SUCCESS.value,
        step=PublishEventNameTypeEnum.get_event_step(PublishEventEnum.DISTRIBUTE_CONFIGURATION.value),
    )
    update_release_data_after_success(
        fake_release_history.pk, fake_release.pk, fake_release_history.resource_version_id, "admin", "late"
    )
    stage.refresh_from_db()
    assert stage.status == StageStatusEnum.INACTIVE.value
    send.assert_not_called()
