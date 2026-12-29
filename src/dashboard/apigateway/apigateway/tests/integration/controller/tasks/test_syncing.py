#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关 (BlueKing - APIGateway) available.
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

from unittest.mock import Mock

import pytest
from django.db import IntegrityError, transaction
from django_dynamic_fixture import G

from apigateway.controller.constants import DELETE_PUBLISH_ID
from apigateway.controller.tasks.syncing import (
    distribute_global_resources,
    revoke_release,
    rolling_update_release,
    wait_another_release_done,
)
from apigateway.core.constants import PublishSourceEnum, StageStatusEnum
from apigateway.core.models import PublishEvent, ReleaseHistory, Stage
from apigateway.service.event import PublishEventReporter


class TestDistributeGlobalResources:
    def test_should_distribute_to_all_active_data_planes(self, mocker):
        data_plane_1 = mocker.Mock(id=1, name="dp-1")
        data_plane_2 = mocker.Mock(id=2, name="dp-2")
        mocker.patch(
            "apigateway.controller.tasks.syncing.DataPlane.objects.get_active_data_planes",
            return_value=[data_plane_1, data_plane_2],
        )

        distributor_1 = mocker.Mock()
        distributor_1.distribute.return_value = (True, "ok")
        distributor_2 = mocker.Mock()
        distributor_2.distribute.return_value = (True, "ok")
        distributor_cls = mocker.patch(
            "apigateway.controller.tasks.syncing.GlobalResourceDistributor",
            side_effect=[distributor_1, distributor_2],
        )

        result = distribute_global_resources()

        assert result is True
        assert distributor_cls.call_count == 2
        distributor_cls.assert_any_call(data_plane=data_plane_1)
        distributor_cls.assert_any_call(data_plane=data_plane_2)
        distributor_1.distribute.assert_called_once()
        distributor_2.distribute.assert_called_once()

    def test_should_continue_when_one_data_plane_fails(self, mocker):
        data_plane_1 = mocker.Mock(id=1, name="dp-1")
        data_plane_2 = mocker.Mock(id=2, name="dp-2")
        mocker.patch(
            "apigateway.controller.tasks.syncing.DataPlane.objects.get_active_data_planes",
            return_value=[data_plane_1, data_plane_2],
        )

        distributor_1 = mocker.Mock()
        distributor_1.distribute.return_value = (False, "boom")
        distributor_2 = mocker.Mock()
        distributor_2.distribute.return_value = (True, "ok")
        distributor_cls = mocker.patch(
            "apigateway.controller.tasks.syncing.GlobalResourceDistributor",
            side_effect=[distributor_1, distributor_2],
        )

        result = distribute_global_resources()

        assert result is False
        assert distributor_cls.call_count == 2
        distributor_1.distribute.assert_called_once()
        distributor_2.distribute.assert_called_once()

    def test_should_return_false_when_no_active_data_plane(self, mocker):
        mocker.patch(
            "apigateway.controller.tasks.syncing.DataPlane.objects.get_active_data_planes",
            return_value=[],
        )
        distributor_cls = mocker.patch("apigateway.controller.tasks.syncing.GlobalResourceDistributor")

        result = distribute_global_resources()

        assert result is False
        distributor_cls.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_rolling_update_success_reconciles_gateway(mocker, fake_release, default_data_plane):
    history = ReleaseHistory.objects.create(
        gateway=fake_release.gateway,
        stage=fake_release.stage,
        resource_version=fake_release.resource_version,
        source=PublishSourceEnum.GATEWAY_ENABLE.value,
        data_plane=default_data_plane,
        created_by="admin",
    )
    Stage.objects.filter(pk=history.stage_id).update(status=StageStatusEnum.INACTIVE.value)
    distributor = mocker.patch("apigateway.controller.tasks.syncing.GatewayResourceDistributor").return_value
    distributor.distribute.return_value = (True, "")
    reconcile = mocker.patch(
        "apigateway.controller.tasks.syncing.OAuth2BuiltinPermissionReconciler"
    ).return_value.reconcile_gateway
    observed = []
    save_stage = Stage.save

    def observe_activation(stage, *args, **kwargs):
        save_stage(stage, *args, **kwargs)
        # A delayed revoke must see the new success event as soon as activation is committed.
        transaction.on_commit(
            lambda: observed.append(
                PublishEvent.objects.filter(
                    publish=history, name="distribute_configuration", status="success"
                ).exists()
            )
        )

    mocker.patch.object(Stage, "save", observe_activation)
    assert rolling_update_release(history.gateway_id, history.pk, fake_release.pk, default_data_plane.pk)
    fake_release.stage.refresh_from_db()
    assert fake_release.stage.is_active
    assert observed == [True]
    reconcile.assert_called_once_with(fake_release.gateway)


def test_revoke_success_reconciles_after_stage_becomes_inactive(mocker, fake_release, default_data_plane):
    history = ReleaseHistory.objects.create(
        gateway=fake_release.gateway,
        stage=fake_release.stage,
        resource_version=fake_release.resource_version,
        source=PublishSourceEnum.GATEWAY_DISABLE.value,
        data_plane=default_data_plane,
    )
    distributor = mocker.patch("apigateway.controller.tasks.syncing.GatewayResourceDistributor").return_value
    distributor.revoke.return_value = (True, "")
    reconcile = mocker.patch(
        "apigateway.controller.tasks.syncing.OAuth2BuiltinPermissionReconciler"
    ).return_value.reconcile_gateway

    statuses = []

    def check_deactivated(gateway):
        fake_release.stage.refresh_from_db()
        statuses.append(fake_release.stage.is_active)

    reconcile.side_effect = check_deactivated
    assert revoke_release(fake_release.pk, history.pk, default_data_plane.pk)
    reconcile.assert_called_once_with(fake_release.gateway)
    assert statuses == [False]


def test_delete_revoke_does_not_reconcile_before_release_is_deleted(mocker):
    gateway = Mock(id=1)
    release = Mock(id=2, gateway=gateway)
    data_plane = Mock(id=3, name="plane-1")
    mocker.patch("apigateway.controller.tasks.syncing.Release.objects.get", return_value=release)
    mocker.patch(
        "apigateway.controller.tasks.syncing.DataPlane.objects.get",
        return_value=data_plane,
    )
    distributor = mocker.patch("apigateway.controller.tasks.syncing.GatewayResourceDistributor").return_value
    distributor.revoke.return_value = (True, "")
    reconciler = mocker.patch("apigateway.controller.tasks.syncing.OAuth2BuiltinPermissionReconciler")

    result = revoke_release(
        release_id=2,
        publish_id=DELETE_PUBLISH_ID,
        data_plane_id=3,
    )

    assert result is True
    reconciler.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize("missing_time", ["current", "previous"])
def test_waits_for_previous_release_when_its_interval_is_unknown(
    mocker, fake_gateway, fake_stage, default_data_plane, missing_time
):
    previous = G(ReleaseHistory, gateway=fake_gateway, stage=fake_stage, data_plane=default_data_plane)
    current = G(ReleaseHistory, gateway=fake_gateway, stage=fake_stage, data_plane=default_data_plane)
    release = current if missing_time == "current" else previous
    ReleaseHistory.objects.filter(pk=release.pk).update(created_time=None)
    release.refresh_from_db()
    wait = mocker.patch("apigateway.controller.tasks.syncing.wait_release_done")

    wait_another_release_done(current, default_data_plane.id)

    assert wait.call_args.args == (previous.id,)


def test_delayed_revoke_after_delete_never_calls_distributor(mocker, default_data_plane):
    distributor = mocker.patch("apigateway.controller.tasks.syncing.GatewayResourceDistributor")
    assert revoke_release(release_id=999999, publish_id=999999, data_plane_id=default_data_plane.pk) is False
    distributor.assert_not_called()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("outcome", ["success", "failure", "stage_save_error"])
def test_revoke_preserves_distribution_result(mocker, fake_release, default_data_plane, outcome):
    history = ReleaseHistory.objects.create(
        gateway=fake_release.gateway,
        stage=fake_release.stage,
        resource_version=fake_release.resource_version,
        source=PublishSourceEnum.GATEWAY_DISABLE.value,
        data_plane=default_data_plane,
    )
    PublishEventReporter.report_create_publish_task_doing(history)
    distributor = mocker.patch("apigateway.controller.tasks.syncing.GatewayResourceDistributor").return_value
    distributor.revoke.return_value = (outcome != "failure", "etcd rejected revoke")
    reconcile = mocker.patch("apigateway.controller.tasks.syncing.OAuth2BuiltinPermissionReconciler")
    if outcome == "stage_save_error":
        committed = []

        def distribute(*args, **kwargs):
            transaction.on_commit(lambda: committed.append(True))
            return True, ""

        distributor.revoke.side_effect = distribute

        def abort_transaction(*args, **kwargs):
            # Even a full rollback of the stage transaction must leave the distribution result intact.
            assert transaction.get_connection().in_atomic_block
            assert committed == [True]
            raise IntegrityError("stage update failed")

        mocker.patch.object(Stage, "save", side_effect=abort_transaction)
        with pytest.raises(IntegrityError, match="stage update failed"):
            revoke_release(fake_release.pk, history.pk, default_data_plane.pk)
    else:
        assert revoke_release(fake_release.pk, history.pk, default_data_plane.pk) is (outcome == "success")

    distributor.revoke.assert_called_once()
    fake_release.stage.refresh_from_db()
    assert fake_release.stage.is_active is (outcome != "success")
    assert reconcile.called is (outcome == "success")
    events = PublishEvent.objects.filter(publish=history).order_by("pk").values_list("name", "status")
    assert list(events) == [
        ("generate_release_task", "doing"),
        ("generate_release_task", "success"),
        ("distribute_configuration", "doing"),
        ("distribute_configuration", "failure" if outcome == "failure" else "success"),
    ]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("source", [PublishSourceEnum.GATEWAY_ENABLE, PublishSourceEnum.VERSION_PUBLISH])
def test_new_activation_before_revoke_stage_update_wins(mocker, fake_release, default_data_plane, source):
    history = ReleaseHistory.objects.create(
        gateway=fake_release.gateway,
        stage=fake_release.stage,
        resource_version=fake_release.resource_version,
        source=PublishSourceEnum.GATEWAY_DISABLE.value,
        data_plane=default_data_plane,
    )

    def activate():
        newer = ReleaseHistory.objects.create(
            gateway=history.gateway,
            stage=history.stage,
            resource_version=history.resource_version,
            source=source.value,
            data_plane=default_data_plane,
        )
        if source == PublishSourceEnum.GATEWAY_ENABLE:
            PublishEventReporter.report_distribute_config_success(newer)
        else:
            PublishEvent.objects.create(
                gateway=history.gateway,
                stage=history.stage,
                publish=newer,
                name="load_configuration",
                status="success",
                step=5,
            )
        Stage.objects.filter(pk=history.stage_id).update(status=StageStatusEnum.ACTIVE.value)

    def distribute(*args, **kwargs):
        transaction.on_commit(activate)
        return True, ""

    distributor = mocker.patch("apigateway.controller.tasks.syncing.GatewayResourceDistributor").return_value
    distributor.revoke.side_effect = distribute
    mocker.patch("apigateway.controller.tasks.syncing.OAuth2BuiltinPermissionReconciler")
    assert revoke_release(fake_release.pk, history.pk, default_data_plane.pk)
    fake_release.stage.refresh_from_db()
    assert fake_release.stage.is_active
