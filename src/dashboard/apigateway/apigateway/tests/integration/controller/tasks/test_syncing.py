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
from django_dynamic_fixture import G

from apigateway.controller.constants import DELETE_PUBLISH_ID
from apigateway.controller.tasks.syncing import (
    distribute_global_resources,
    revoke_release,
    rolling_update_release,
    wait_another_release_done,
)
from apigateway.core.constants import PublishSourceEnum
from apigateway.core.models import ReleaseHistory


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


def test_rolling_update_success_reconciles_gateway(mocker):
    gateway = Mock(id=1)
    stage = Mock()
    release = Mock(id=2, gateway=gateway, stage=stage)
    history = Mock(created_by="admin", source=PublishSourceEnum.GATEWAY_ENABLE.value)
    data_plane = Mock(id=3, name="plane-1")
    mocker.patch("apigateway.controller.tasks.syncing.Release.objects.get", return_value=release)
    mocker.patch(
        "apigateway.controller.tasks.syncing.ReleaseHistory.objects.get",
        return_value=history,
    )
    mocker.patch(
        "apigateway.controller.tasks.syncing.DataPlane.objects.get",
        return_value=data_plane,
    )
    mocker.patch("apigateway.controller.tasks.syncing.wait_another_release_done")
    distributor = mocker.patch("apigateway.controller.tasks.syncing.GatewayResourceDistributor").return_value
    distributor.distribute.return_value = (True, "")
    mocker.patch("apigateway.controller.tasks.syncing.PublishEventReporter")
    reconcile = mocker.patch(
        "apigateway.controller.tasks.syncing.OAuth2BuiltinPermissionReconciler"
    ).return_value.reconcile_gateway

    result = rolling_update_release(
        gateway_id=1,
        publish_id=4,
        release_id=2,
        data_plane_id=3,
    )

    assert result is True
    reconcile.assert_called_once_with(gateway)


def test_revoke_success_reconciles_after_stage_becomes_inactive(mocker):
    gateway = Mock(id=1, pk=1)
    stage = Mock()
    release = Mock(id=2, gateway=gateway, stage=stage)
    history = Mock(pk=4, gateway_id=1)
    data_plane = Mock(id=3, name="plane-1")
    mocker.patch("apigateway.controller.tasks.syncing.lock_publish_gateway", return_value=gateway)
    locked = mocker.patch("apigateway.controller.tasks.syncing.Release.objects.select_for_update")
    locked.return_value.get.return_value = release
    mocker.patch(
        "apigateway.controller.tasks.syncing.ReleaseHistory.objects.get",
        return_value=history,
    )
    mocker.patch(
        "apigateway.controller.tasks.syncing.DataPlane.objects.get",
        return_value=data_plane,
    )
    mocker.patch("apigateway.controller.tasks.syncing.wait_another_release_done")
    distributor = mocker.patch("apigateway.controller.tasks.syncing.GatewayResourceDistributor").return_value
    distributor.revoke.return_value = (True, "")
    mocker.patch("apigateway.controller.tasks.syncing.PublishEventReporter")
    reconcile = mocker.patch(
        "apigateway.controller.tasks.syncing.OAuth2BuiltinPermissionReconciler"
    ).return_value.reconcile_gateway

    result = revoke_release(release_id=2, publish_id=4, data_plane_id=3)

    assert result is True
    stage.save.assert_called_once_with(update_fields=["status", "updated_time"])
    reconcile.assert_called_once_with(gateway)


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
