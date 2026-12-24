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

from io import StringIO
from unittest.mock import ANY

import pytest
from ddf import G
from django.core.management import CommandError, call_command

from apigateway.apps.audit.constants import OpObjectTypeEnum
from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.data_plane.models import DataPlane, GatewayDataPlaneBinding
from apigateway.apps.gateway.management.commands.revoke_gateways import BATCH_INTERVAL, POLL_INTERVAL
from apigateway.apps.mcp_server.constants import MCPServerStatusEnum
from apigateway.apps.mcp_server.models import MCPServer
from apigateway.core.constants import (
    GatewayStatusEnum,
    PublishEventNameTypeEnum,
    PublishEventStatusEnum,
    PublishSourceEnum,
)
from apigateway.core.models import Gateway, PublishEvent, Release, ReleaseHistory, ResourceVersion, Stage

pytestmark = pytest.mark.django_db
COMMAND = "revoke_gateways"
MODULE = "apigateway.apps.gateway.management.commands.revoke_gateways"


@pytest.fixture
def server(fake_gateway, fake_stage):
    return G(MCPServer, gateway=fake_gateway, stage=fake_stage, status=MCPServerStatusEnum.ACTIVE.value)


@pytest.mark.parametrize("active", [True, False])
def test_deactivate_disables_all_servers_without_republishing_inactive_gateway(mocker, fake_gateway, server, active):
    mocker.patch("builtins.input", return_value="yes")
    publish = mocker.patch(f"{MODULE}.trigger_gateway_publish", return_value=True)
    if not active:
        fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()
    other_stage = G(Stage, gateway=fake_gateway)
    other_server = G(MCPServer, gateway=fake_gateway, stage=other_stage, status=MCPServerStatusEnum.ACTIVE.value)

    call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)

    if active:
        publish.assert_called_once_with(
            PublishSourceEnum.GATEWAY_DISABLE,
            "system_deactivate",
            fake_gateway.id,
            is_sync=True,
            before_revoke=ANY,
        )
    else:
        publish.assert_not_called()
    fake_gateway.refresh_from_db()
    assert not fake_gateway.is_active
    for instance in (server, other_server):
        instance.refresh_from_db()
        assert instance.status == MCPServerStatusEnum.INACTIVE.value
        assert AuditEventLog.objects.filter(
            op_object_type=OpObjectTypeEnum.MCP_SERVER.value,
            op_object_id=instance.id,
            username="system_deactivate",
            comment="网关停用，同步停用其 MCP Server",
        ).exists()


@pytest.mark.parametrize("remove", [False, True])
def test_failed_revoke_keeps_gateway_and_servers_and_reports_failure(
    mocker, fake_gateway, fake_release, server, remove
):
    # A released gateway with no active data plane cannot be revoked.
    mocker.patch("builtins.input", return_value="yes")
    delete = mocker.patch(f"{MODULE}.GatewayHandler.delete_gateway")
    output = StringIO()
    with pytest.raises(CommandError, match=fake_gateway.name):
        call_command(COMMAND, gateways=fake_gateway.name, deactivate=not remove, remove=remove, stdout=output)

    delete.assert_not_called()
    assert "Deactivated gateway" not in output.getvalue()
    fake_gateway.refresh_from_db()
    server.refresh_from_db()
    assert fake_gateway.is_active
    assert server.status == MCPServerStatusEnum.ACTIVE.value


def test_batch_stops_after_dispatch_failure(mocker, fake_gateway):
    mocker.patch("builtins.input", return_value="yes")
    publish = mocker.patch(f"{MODULE}.trigger_gateway_publish", side_effect=[False, True])
    other = G(Gateway, status=GatewayStatusEnum.ACTIVE.value)
    with pytest.raises(CommandError) as exc:
        call_command(COMMAND, gateways=f"{fake_gateway.name},{other.name}", deactivate=True)

    publish.assert_called_once()
    first = Gateway.objects.get(pk=publish.call_args.args[2])
    assert first.name in str(exc.value)
    assert first.is_active
    assert (
        Gateway.objects.filter(pk__in=[fake_gateway.pk, other.pk], status=GatewayStatusEnum.ACTIVE.value).count() == 2
    )


def test_mcp_audit_error_rolls_back_status_changes(mocker, fake_gateway, server):
    mocker.patch("builtins.input", return_value="yes")
    mocker.patch("apigateway.biz.audit.Auditor.record_mcp_server_op_success", side_effect=RuntimeError("audit failed"))
    with pytest.raises(RuntimeError, match="audit failed"):
        call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)

    fake_gateway.refresh_from_db()
    server.refresh_from_db()
    assert fake_gateway.is_active
    assert server.status == MCPServerStatusEnum.ACTIVE.value


@pytest.mark.parametrize("dry_run", [True, False])
def test_preview_or_cancel_preserves_state(mocker, fake_gateway, server, dry_run):
    mocker.patch("builtins.input", return_value="no")
    publish = mocker.patch(f"{MODULE}.trigger_gateway_publish")
    call_command(COMMAND, gateways=fake_gateway.name, deactivate=True, dry_run=dry_run)

    publish.assert_not_called()
    fake_gateway.refresh_from_db()
    server.refresh_from_db()
    assert fake_gateway.is_active
    assert server.status == MCPServerStatusEnum.ACTIVE.value


def _load_event(
    publish_id, status=PublishEventStatusEnum.SUCCESS.value, *, name=PublishEventNameTypeEnum.LOAD_CONFIGURATION.value
):
    history = ReleaseHistory.objects.get(pk=publish_id)
    G(
        PublishEvent,
        publish=history,
        gateway=history.gateway,
        stage=history.stage,
        name=name,
        step=PublishEventNameTypeEnum.get_event_step(name),
        status=status,
    )


@pytest.fixture
def revoke(mocker, fake_gateway, fake_release):
    mocker.patch("builtins.input", return_value="yes")
    G(GatewayDataPlaneBinding, gateway=fake_gateway, data_plane=G(DataPlane))
    return mocker.patch("apigateway.controller.publisher.publish.revoke_release", return_value=True)


def test_waits_for_every_publish_before_next_batch_and_final_deactivation(mocker, fake_gateway, fake_release, revoke):
    G(GatewayDataPlaneBinding, gateway=fake_gateway, data_plane=G(DataPlane))
    for name in ("stage2", "stage3"):
        G(
            Release,
            gateway=fake_gateway,
            stage=G(Stage, gateway=fake_gateway, name=name),
            resource_version=fake_release.resource_version,
        )
    batches = []

    def complete_batch(seconds):
        fake_gateway.refresh_from_db()
        assert fake_gateway.is_active
        assert seconds == (BATCH_INTERVAL if not batches else POLL_INTERVAL)
        completed = batches[-1] if batches else 0
        batches.append(revoke.call_count)
        for call in revoke.call_args_list[completed:]:
            _load_event(call.kwargs["publish_id"])

    mocker.patch(f"{MODULE}.sleep", side_effect=complete_batch)
    call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)
    assert batches == [5, 6]
    fake_gateway.refresh_from_db()
    assert not fake_gateway.is_active


@pytest.mark.parametrize("failure", [True, False])
def test_unconfirmed_batch_stops_before_next_dispatch_or_remove(
    mocker, fake_gateway, fake_release, server, revoke, failure
):
    for i in range(5):
        G(
            Release,
            gateway=fake_gateway,
            stage=G(Stage, gateway=fake_gateway, name=f"stage{i}"),
            resource_version=fake_release.resource_version,
        )
    delete = mocker.patch(f"{MODULE}.GatewayHandler.delete_gateway")

    def dispatch(*, release_id, publish_id, data_plane_id):
        if revoke.call_count == 1:
            if failure:
                _load_event(publish_id, PublishEventStatusEnum.FAILURE.value)
        else:
            _load_event(publish_id)
        return True

    revoke.side_effect = dispatch
    mocker.patch(f"{MODULE}.monotonic", side_effect=[0, 1 if failure else 200])
    mocker.patch(f"{MODULE}.sleep")
    with pytest.raises(CommandError, match=fake_gateway.name) as exc:
        call_command(COMMAND, gateways=fake_gateway.name, remove=True)

    assert ("(failed)" if failure else "(timeout)") in str(exc.value)
    assert str(revoke.call_args_list[0].kwargs["publish_id"]) in str(exc.value)
    assert revoke.call_count == 5
    delete.assert_not_called()
    fake_gateway.refresh_from_db()
    server.refresh_from_db()
    assert fake_gateway.is_active
    assert server.status == MCPServerStatusEnum.ACTIVE.value


def test_confirms_successful_gateway_when_another_load_fails(mocker, fake_gateway, fake_release, revoke):
    other = G(Gateway, status=GatewayStatusEnum.ACTIVE.value)
    G(GatewayDataPlaneBinding, gateway=other, data_plane=G(DataPlane))
    G(Release, gateway=other, stage=G(Stage, gateway=other), resource_version=G(ResourceVersion, gateway=other))

    def dispatch(*, release_id, publish_id, data_plane_id):
        status = PublishEventStatusEnum.SUCCESS if release_id == fake_release.id else PublishEventStatusEnum.FAILURE
        _load_event(publish_id, status.value)
        return True

    revoke.side_effect = dispatch
    with pytest.raises(CommandError, match=other.name):
        call_command(COMMAND, gateways=f"{fake_gateway.name},{other.name}", deactivate=True)
    fake_gateway.refresh_from_db()
    other.refresh_from_db()
    assert not fake_gateway.is_active
    assert other.is_active


def test_partial_dispatch_failure_stops_remaining_stages(fake_gateway, fake_release, revoke):
    G(
        Release,
        gateway=fake_gateway,
        stage=G(Stage, gateway=fake_gateway),
        resource_version=fake_release.resource_version,
    )
    revoke.return_value = False
    with pytest.raises(CommandError, match=fake_gateway.name):
        call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)
    revoke.assert_called_once()


def test_aborted_data_plane_is_not_left_pending(fake_gateway, revoke):
    G(GatewayDataPlaneBinding, gateway=fake_gateway, data_plane=G(DataPlane))
    revoke.return_value = False
    with pytest.raises(CommandError, match=fake_gateway.name):
        call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)
    revoke.assert_called_once()
    skipped = ReleaseHistory.objects.exclude(pk=revoke.call_args.kwargs["publish_id"]).get(gateway=fake_gateway)
    assert PublishEvent.objects.filter(publish=skipped, status=PublishEventStatusEnum.FAILURE.value).exists()


def test_full_batch_finalizes_last_success_even_if_first_load_fails(mocker, revoke, fake_gateway):
    names = [fake_gateway.name]
    for i in range(4):
        gateway = G(Gateway, name=f"other-{i}", status=GatewayStatusEnum.ACTIVE.value)
        G(GatewayDataPlaneBinding, gateway=gateway, data_plane=G(DataPlane))
        G(
            Release,
            gateway=gateway,
            stage=G(Stage, gateway=gateway),
            resource_version=G(ResourceVersion, gateway=gateway),
        )
        names.append(gateway.name)

    def dispatch(*, release_id, publish_id, data_plane_id):
        status = PublishEventStatusEnum.FAILURE if revoke.call_count == 1 else PublishEventStatusEnum.SUCCESS
        _load_event(publish_id, status.value)
        return True

    revoke.side_effect = dispatch
    mocker.patch(f"{MODULE}.sleep")
    with pytest.raises(CommandError, match="failed"):
        call_command(COMMAND, gateways=",".join(names), deactivate=True)
    assert Gateway.objects.filter(name__in=names, status=GatewayStatusEnum.INACTIVE.value).count() == 4


def test_newer_publish_does_not_confirm_revoke(fake_gateway, revoke):
    def dispatch(*, release_id, publish_id, data_plane_id):
        _load_event(publish_id)
        event = PublishEvent.objects.get(publish_id=publish_id, name=PublishEventNameTypeEnum.LOAD_CONFIGURATION.value)
        event.detail = {"publish_id": publish_id + 1}
        event.save()
        return True

    revoke.side_effect = dispatch
    with pytest.raises(CommandError, match=fake_gateway.name):
        call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)
    fake_gateway.refresh_from_db()
    assert fake_gateway.is_active


def test_reports_dispatch_and_confirmation_failures_together(fake_gateway, revoke):
    other = G(Gateway, name="second-gateway", status=GatewayStatusEnum.ACTIVE.value)
    G(GatewayDataPlaneBinding, gateway=other, data_plane=G(DataPlane))
    G(Release, gateway=other, stage=G(Stage, gateway=other), resource_version=G(ResourceVersion, gateway=other))

    def dispatch(*, release_id, publish_id, data_plane_id):
        if revoke.call_count == 1:
            _load_event(publish_id, PublishEventStatusEnum.FAILURE.value)
            return True
        return False

    revoke.side_effect = dispatch
    with pytest.raises(CommandError) as exc:
        call_command(COMMAND, gateways=f"{fake_gateway.name},{other.name}", deactivate=True)

    message = str(exc.value)
    first, second = [ReleaseHistory.objects.get(pk=call.kwargs["publish_id"]) for call in revoke.call_args_list]
    assert f"{first.gateway.name} publish_id={first.id} (failed)" in message
    assert f"Failed to deactivate gateway: {second.gateway.name} publish_ids=[{second.id}]" in message
    assert "Check publish results" in message
    assert "rerun" in message


def test_dispatch_failure_includes_ids_from_previous_batch(mocker, fake_gateway, fake_release, revoke):
    for i in range(5):
        G(
            Release,
            gateway=fake_gateway,
            stage=G(Stage, gateway=fake_gateway, name=f"s{i}"),
            resource_version=fake_release.resource_version,
        )

    def dispatch(*, release_id, publish_id, data_plane_id):
        if revoke.call_count == 6:
            return False
        _load_event(publish_id)
        return True

    mocker.patch(f"{MODULE}.sleep")
    revoke.side_effect = dispatch
    with pytest.raises(CommandError) as exc:
        call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)

    ids = [call.kwargs["publish_id"] for call in revoke.call_args_list]
    assert len(ids) == 6
    assert f"publish_ids={ids}" in str(exc.value)


@pytest.mark.parametrize(
    "step", [PublishEventNameTypeEnum.PARSE_CONFIGURATION, PublishEventNameTypeEnum.APPLY_CONFIGURATION]
)
@pytest.mark.parametrize("recovered", [True, False])
def test_waits_for_operator_retry_until_load_or_timeout(mocker, fake_gateway, revoke, step, recovered):
    def dispatch(*, release_id, publish_id, data_plane_id):
        _load_event(publish_id, PublishEventStatusEnum.FAILURE.value, name=step.value)
        return True

    def poll(seconds):
        if recovered:
            _load_event(revoke.call_args.kwargs["publish_id"])

    revoke.side_effect = dispatch
    mocker.patch(f"{MODULE}.monotonic", side_effect=[0, 149, 150])
    sleep = mocker.patch(f"{MODULE}.sleep", side_effect=poll)
    if recovered:
        call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)
    else:
        with pytest.raises(CommandError, match="timeout") as exc:
            call_command(COMMAND, gateways=fake_gateway.name, deactivate=True)
        assert "Check publish results" in str(exc.value)
    sleep.assert_called_once_with(1)
    revoke.assert_called_once()
    fake_gateway.refresh_from_db()
    assert fake_gateway.is_active is not recovered
