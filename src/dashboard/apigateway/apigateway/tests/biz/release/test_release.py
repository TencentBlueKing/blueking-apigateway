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
import json
from typing import TypedDict
from unittest.mock import call

import pytest
from ddf import G
from django.utils import timezone

import apigateway.biz.release as release_biz
from apigateway.apps.data_plane.models import DataPlane
from apigateway.apps.programmable_gateway.models import ProgrammableGatewayDeployHistory
from apigateway.biz.release import ReleaseHandler
from apigateway.biz.release.gateway_releaser import GatewayReleaser, ReleaseError, release_gateway
from apigateway.core.constants import (
    GatewayKindEnum,
    GatewayStatusEnum,
    PublishEventNameTypeEnum,
    PublishEventStatusTypeEnum,
    StageStatusEnum,
)
from apigateway.core.models import Gateway, PublishEvent, Release, ReleaseHistory, ResourceVersion, Stage
from apigateway.tests.utils.testing import dummy_time
from apigateway.utils.time import now_datetime

pytestmark = pytest.mark.django_db


class TestGatewayReleaser:
    @pytest.fixture(autouse=True)
    def mock_oauth2_reconciler(self, mocker):
        return mocker.patch("apigateway.biz.release.gateway_releaser.OAuth2BuiltinPermissionReconciler").return_value

    def test_pre_release_prepares_oauth2_permissions_after_connection_checks(
        self, fake_gateway, fake_stage, fake_resource_version, mocker, mock_oauth2_reconciler
    ):
        data_plane = G(DataPlane, name="plane-1")
        releaser = GatewayReleaser(fake_gateway, fake_stage, fake_resource_version)
        mocker.patch.object(releaser, "_get_active_data_planes", return_value=[data_plane])
        mocker.patch.object(releaser, "_validate")
        calls = mocker.Mock()
        calls.attach_mock(
            mocker.patch("apigateway.biz.release.gateway_releaser.check_gateway_distributor_connection"),
            "check_connection",
        )
        calls.attach_mock(mock_oauth2_reconciler.prepare_publish, "prepare_publish")

        releaser._pre_release()

        assert calls.mock_calls == [
            call.check_connection(mocker.ANY, data_plane),
            call.prepare_publish(fake_gateway, fake_stage, fake_resource_version),
        ]

    def test_pre_release_records_failure_when_oauth2_permission_preparation_fails(
        self, fake_gateway, fake_stage, fake_resource_version, mocker, mock_oauth2_reconciler
    ):
        data_plane = G(DataPlane, name="plane-1")
        releaser = GatewayReleaser(fake_gateway, fake_stage, fake_resource_version)
        mocker.patch.object(releaser, "_get_active_data_planes", return_value=[data_plane])
        mocker.patch.object(releaser, "_validate")
        mocker.patch("apigateway.biz.release.gateway_releaser.check_gateway_distributor_connection")
        mock_oauth2_reconciler.prepare_publish.side_effect = RuntimeError("redis unavailable")
        report_failure = mocker.patch(
            "apigateway.biz.release.gateway_releaser.PublishEventReporter.report_config_validate_failure"
        )
        do_release = mocker.patch.object(releaser, "_do_release")

        with pytest.raises(ReleaseError, match="prepare OAuth2 built-in permissions failed"):
            releaser.release()

        history = ReleaseHistory.objects.get(gateway=fake_gateway)
        report_failure.assert_called_once_with(
            history,
            "prepare OAuth2 built-in permissions failed: redis unavailable",
        )
        do_release.assert_not_called()

    @pytest.mark.parametrize("deployer, expected", [(None, "publisher"), ("deployer", "deployer")])
    def test_release_keeps_publisher_when_deploy_history_has_no_creator(
        self, fake_gateway, fake_stage, fake_resource_version, default_data_plane, mocker, deployer, expected
    ):
        fake_gateway.kind = GatewayKindEnum.PROGRAMMABLE.value
        fake_gateway.save(update_fields=["kind"])
        deploy = G(
            ProgrammableGatewayDeployHistory,
            gateway=fake_gateway,
            stage=fake_stage,
            version=fake_resource_version.version,
            created_by=deployer,
        )
        releaser = GatewayReleaser(fake_gateway, fake_stage, fake_resource_version, username="publisher")
        mocker.patch.object(releaser, "_get_active_data_planes", return_value=[default_data_plane])
        mocker.patch.object(releaser, "_pre_release")
        mocker.patch.object(releaser, "_do_release")
        audit = mocker.patch("apigateway.biz.release.gateway_releaser.Auditor.record_release_op_success")

        history = releaser.release()

        deploy.refresh_from_db()
        assert deploy.publish_id == history.id
        assert history.created_by == expected
        assert audit.call_args.kwargs["username"] == expected

    def test_release_preserves_permission_preparation_error_when_data_plane_binding_disappears(
        self, fake_gateway, fake_stage, fake_resource_version, mocker, mock_oauth2_reconciler
    ):
        data_plane = G(DataPlane, name="plane-1")
        releaser = GatewayReleaser(fake_gateway, fake_stage, fake_resource_version)
        mocker.patch.object(releaser, "_get_active_data_planes", side_effect=[[data_plane], []])
        mocker.patch.object(releaser, "_validate")
        mock_oauth2_reconciler.prepare_publish.side_effect = RuntimeError("redis unavailable")

        with pytest.raises(ReleaseError, match="prepare OAuth2 built-in permissions failed") as exc_info:
            releaser.release()

        assert isinstance(exc_info.value.__cause__, RuntimeError)
        assert not ReleaseHistory.objects.filter(gateway=fake_gateway).exists()

    @pytest.mark.parametrize(
        "oauth2_config",
        [
            {"oauth2_public_client_enabled": True},
            {"oauth2_personal_client_enabled": True},
        ],
    )
    def test_pre_release_rejects_incompatible_oauth2_data_plane(
        self,
        fake_gateway,
        fake_stage,
        mocker,
        oauth2_config,
    ):
        resource_version = G(
            ResourceVersion,
            gateway=fake_gateway,
            _data=json.dumps(
                [
                    {
                        "contexts": {
                            "resource_auth": {
                                "config": json.dumps(oauth2_config),
                            }
                        }
                    }
                ]
            ),
        )
        data_planes = [
            G(DataPlane, name="apisix-3-13", apisix_version="3.13"),
            G(DataPlane, name="apisix-3-16", apisix_version="3.16"),
        ]
        releaser = GatewayReleaser(fake_gateway, fake_stage, resource_version)
        mocker.patch.object(releaser, "_get_active_data_planes", return_value=data_planes)
        mocker.patch.object(releaser, "_validate")
        check_connection = mocker.patch("apigateway.biz.release.gateway_releaser.check_gateway_distributor_connection")

        with pytest.raises(ReleaseError, match=r"apisix-3-13 \(3\.13\)"):
            releaser._pre_release()

        check_connection.assert_not_called()

    def test_pre_release_keeps_resources_without_oauth2_unchanged(
        self,
        fake_gateway,
        fake_stage,
        mocker,
    ):
        resource_version = G(
            ResourceVersion,
            gateway=fake_gateway,
            _data=json.dumps(
                [
                    {
                        "contexts": {
                            "resource_auth": {
                                "config": json.dumps(
                                    {
                                        "oauth2_public_client_enabled": False,
                                        "oauth2_personal_client_enabled": False,
                                    }
                                ),
                            }
                        }
                    }
                ]
            ),
        )
        data_planes = [
            G(DataPlane, name="apisix-3-13", apisix_version="3.13"),
            G(DataPlane, name="apisix-3-16", apisix_version="3.16"),
        ]
        releaser = GatewayReleaser(fake_gateway, fake_stage, resource_version)
        mocker.patch.object(releaser, "_get_active_data_planes", return_value=data_planes)
        mocker.patch.object(releaser, "_validate")
        check_connection = mocker.patch("apigateway.biz.release.gateway_releaser.check_gateway_distributor_connection")

        releaser._pre_release()

        assert check_connection.call_count == 2

    def test_release_adds_mcp_permissions_before_updating_release(
        self, fake_gateway, fake_stage, fake_resource_version, mocker
    ):
        data_plane = G(DataPlane, name="plane-1")
        release = G(Release, gateway=fake_gateway, stage=fake_stage, resource_version=fake_resource_version)
        release_history = G(
            ReleaseHistory,
            gateway=fake_gateway,
            stage=fake_stage,
            resource_version=fake_resource_version,
        )
        releaser = GatewayReleaser(fake_gateway, fake_stage, fake_resource_version)
        mocker.patch("apigateway.biz.release.gateway_releaser.PublishEventReporter.report_create_publish_task_doing")
        delay_on_commit = mocker.patch("apigateway.biz.release.gateway_releaser.delay_on_commit")

        releaser._do_release(release, release_history, data_plane)

        publish_chain = delay_on_commit.call_args.args[0]
        assert len(publish_chain.tasks) == 3
        permission_sync = publish_chain.tasks[1]
        assert (
            permission_sync.task
            == "apigateway.apps.mcp_server.tasks.add_stage_mcp_server_permissions_before_release_update"
        )
        assert permission_sync.kwargs == {
            "stage_id": fake_stage.id,
            "resource_version_id": fake_resource_version.id,
        }
        assert permission_sync.immutable is True


class _ReleaseHistoryQuery(TypedDict, total=False):
    query: str
    stage_id: int
    created_by: str
    time_start: datetime.datetime
    time_end: datetime.datetime


class _ReleaseHistoryCase(TypedDict):
    params: _ReleaseHistoryQuery
    expected: dict[str, int]


class TestReleaseHandler:
    def test_package_release_gateway_export_is_callable(self):
        assert release_biz.release_gateway is release_gateway
        assert callable(release_biz.release_gateway)

    def test_filter_release_history(self):
        gateway = G(Gateway)
        stage_prod = G(Stage, gateway=gateway, name="prod")
        stage_test = G(Stage, gateway=gateway, name="test")
        resource_version_1 = G(ResourceVersion, gateway=gateway)
        resource_version_2 = G(ResourceVersion, gateway=gateway)

        G(ReleaseHistory, gateway=gateway, stage=stage_prod, resource_version=resource_version_1)
        G(ReleaseHistory, gateway=gateway, stage=stage_prod, resource_version=resource_version_1, created_by="admin")
        G(
            ReleaseHistory,
            gateway=gateway,
            stage=stage_prod,
            resource_version=resource_version_1,
            created_time=dummy_time.time,
        )
        G(ReleaseHistory, gateway=gateway, stage=stage_test, resource_version=resource_version_2)

        data: list[_ReleaseHistoryCase] = [
            {
                "params": {
                    "query": "prod",
                },
                "expected": {
                    "count": 3,
                },
            },
            {
                "params": {
                    "stage_id": stage_prod.id,
                },
                "expected": {
                    "count": 3,
                },
            },
            {
                "params": {
                    "created_by": "adm",
                },
                "expected": {
                    "count": 1,
                },
            },
            {
                "params": {
                    "time_start": dummy_time.time - datetime.timedelta(hours=1),
                    "time_end": dummy_time.time + datetime.timedelta(hours=1),
                },
                "expected": {
                    "count": 1,
                },
            },
        ]
        for test in data:
            result = ReleaseHandler.filter_release_history(gateway, fuzzy=True, **test["params"])
            assert result.count() == test["expected"]["count"]

    def test_filter_release_history_selects_data_plane(
        self, django_assert_num_queries, fake_gateway, default_data_plane
    ):
        stage = G(Stage, gateway=fake_gateway)
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        for _ in range(3):
            G(
                ReleaseHistory,
                gateway=fake_gateway,
                stage=stage,
                resource_version=resource_version,
                data_plane=default_data_plane,
            )

        queryset = ReleaseHandler.filter_release_history(fake_gateway, order_by="id")

        with django_assert_num_queries(1):
            data_plane_names = [history.data_plane.name for history in queryset]

        assert data_plane_names == [default_data_plane.name] * 3

    def test_get_released_stage_ids(self, fake_gateway):
        fake_gateway.status = GatewayStatusEnum.ACTIVE.value
        fake_gateway.save()

        stage_1 = G(Stage, gateway=fake_gateway, status=StageStatusEnum.ACTIVE.value)
        G(Stage, gateway=fake_gateway, status=StageStatusEnum.INACTIVE.value)
        G(Release, gateway=fake_gateway, stage=stage_1)

        assert ReleaseHandler.get_released_stage_ids([fake_gateway.id]) == [stage_1.id]

        fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()
        assert ReleaseHandler.get_released_stage_ids([fake_gateway.id]) == []

    def test_release_to_stages_calls_release_once_per_stage(self, fake_gateway, mocker):
        stage_ids = [101, 102]
        resource_version_id = 201
        mocker.patch("apigateway.biz.release.release_handler.stage_publish_lock")
        mocked_release_gateway = mocker.patch("apigateway.biz.release.release_handler.release_gateway")

        ok, message = ReleaseHandler.release_to_stages(
            gateway=fake_gateway,
            resource_version_id=resource_version_id,
            stage_ids=stage_ids,
            username="admin",
            comment="release",
        )

        assert ok is True
        assert message == ""
        mocked_release_gateway.assert_has_calls(
            [
                call(
                    gateway=fake_gateway,
                    stage_id=stage_ids[0],
                    resource_version_id=resource_version_id,
                    username="admin",
                    comment="release",
                ),
                call(
                    gateway=fake_gateway,
                    stage_id=stage_ids[1],
                    resource_version_id=resource_version_id,
                    username="admin",
                    comment="release",
                ),
            ]
        )

    def test_release_to_stages_returns_error_message(self, fake_gateway, mocker):
        mocker.patch("apigateway.biz.release.release_handler.stage_publish_lock")
        mocker.patch(
            "apigateway.biz.release.release_handler.release_gateway",
            side_effect=ReleaseError("release failed"),
        )

        ok, message = ReleaseHandler.release_to_stages(
            gateway=fake_gateway,
            resource_version_id=201,
            stage_ids=[101],
            username="admin",
            comment="release",
        )

        assert ok is False
        assert message == "release failed"

    def test_release_to_stages_returns_error_after_partial_success(self, fake_gateway, mocker):
        mocker.patch("apigateway.biz.release.release_handler.stage_publish_lock")
        mocked_release_gateway = mocker.patch(
            "apigateway.biz.release.release_handler.release_gateway",
            side_effect=[None, ReleaseError("release failed")],
        )

        ok, message = ReleaseHandler.release_to_stages(
            gateway=fake_gateway,
            resource_version_id=201,
            stage_ids=[101, 102],
            username="admin",
            comment="release",
        )

        assert ok is False
        assert message == "release failed"
        assert mocked_release_gateway.call_count == 2

    def test_get_latest_publish_event_by_release_history_ids(self, fake_release_history, fake_publish_event):
        assert (
            PublishEvent.objects.get_release_history_id_to_latest_publish_event_map([fake_release_history.id])[
                fake_release_history.id
            ]
            == fake_publish_event
        )

        event_2 = G(
            PublishEvent,
            publish=fake_release_history,
            name=PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value,
            status=PublishEventStatusTypeEnum.SUCCESS.value,
        )
        assert (
            PublishEvent.objects.get_release_history_id_to_latest_publish_event_map([fake_release_history.id])[
                fake_release_history.id
            ]
            == event_2
        )

    def test_batch_get_stage_release_status(self, fake_stage, fake_release_history, fake_publish_event):
        assert (
            ReleaseHandler.batch_get_stage_release_status([fake_stage.id])[fake_stage.id]["status"]
            == PublishEventStatusTypeEnum.FAILURE.value
        )

        fake_publish_event.status = PublishEventStatusTypeEnum.FAILURE.value
        fake_publish_event.created_time = now_datetime()
        fake_publish_event.save()

        assert (
            ReleaseHandler.batch_get_stage_release_status([fake_stage.id])[fake_stage.id]["status"]
            == PublishEventStatusTypeEnum.FAILURE.value
        )

        fake_publish_event.status = PublishEventStatusTypeEnum.SUCCESS.value
        fake_publish_event.created_time = now_datetime()
        fake_publish_event.save()

        assert (
            ReleaseHandler.batch_get_stage_release_status([fake_stage.id])[fake_stage.id]["status"]
            == PublishEventStatusTypeEnum.DOING.value
        )

        fake_publish_event.name = PublishEventNameTypeEnum.LOAD_CONFIGURATION.value
        fake_publish_event.status = PublishEventStatusTypeEnum.SUCCESS.value
        fake_publish_event.save()

        assert (
            ReleaseHandler.batch_get_stage_release_status([fake_stage.id])[fake_stage.id]["status"]
            == PublishEventStatusTypeEnum.SUCCESS.value
        )

    def test_batch_get_stage_release_status_uses_constant_queries(self, django_assert_num_queries, fake_gateway):
        stage_ids = []
        for index in range(3):
            stage = G(Stage, gateway=fake_gateway, name=f"stage-{index}")
            resource_version = G(ResourceVersion, gateway=fake_gateway, version=f"1.0.{index}")
            G(ReleaseHistory, gateway=fake_gateway, stage=stage, resource_version=resource_version)
            stage_ids.append(stage.id)

        with django_assert_num_queries(2):
            result = ReleaseHandler.batch_get_stage_release_status(stage_ids)

        assert set(result) == set(stage_ids)

    def test_batch_get_stage_release_status_uses_latest_release_history(self, fake_gateway):
        stage = G(Stage, gateway=fake_gateway)
        old_resource_version = G(ResourceVersion, gateway=fake_gateway, version="1.0.0")
        latest_resource_version = G(ResourceVersion, gateway=fake_gateway, version="2.0.0")
        G(ReleaseHistory, gateway=fake_gateway, stage=stage, resource_version=old_resource_version)
        latest_release_history = G(
            ReleaseHistory,
            gateway=fake_gateway,
            stage=stage,
            resource_version=latest_resource_version,
        )

        result = ReleaseHandler.batch_get_stage_release_status([stage.id])[stage.id]

        assert result["publish_id"] == latest_release_history.id
        assert result["resource_version_id"] == latest_resource_version.id
        assert result["resource_version_display"] == latest_resource_version.object_display


@pytest.mark.parametrize(
    "age_seconds, expected", [(0, "pending"), (600, "pending"), (601, "failure"), (400 * 86400, "failure")]
)
def test_missing_events_expire_consistently(fake_release_history, mocker, age_seconds, expected):
    now = timezone.now()
    mocker.patch("django.utils.timezone.now", return_value=now)
    fake_release_history.created_time = now - datetime.timedelta(seconds=age_seconds)
    fake_release_history.save(update_fields=["created_time"])

    state = ReleaseHandler.batch_get_stage_release_status([fake_release_history.stage_id])
    assert state[fake_release_history.stage_id]["status"] == expected
