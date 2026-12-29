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

from time import monotonic, sleep

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.translation import gettext as _

from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.gateway import GatewayHandler
from apigateway.biz.mcp_server import MCPServerHandler
from apigateway.controller.publisher.publish import trigger_gateway_publish
from apigateway.core.constants import (
    GatewayStatusEnum,
    PublishEventNameTypeEnum,
    PublishSourceEnum,
    ReleaseHistoryStatusEnum,
)
from apigateway.core.models import Gateway, PublishEvent, ReleaseHistory

BATCH_SIZE = 5
BATCH_INTERVAL = 30
POLL_INTERVAL = 2
WAIT_TIMEOUT = 150
OPERATOR = "system_deactivate"


class Command(BaseCommand):
    help = (
        "Deactivate or remove gateways by name. Wait for APISIX load confirmation after at most "
        f"{BATCH_SIZE} stage/data-plane publishes. Pause {BATCH_INTERVAL}s for full batches. "
        "Allow Operator retries for parse and apply failures. Stop on dispatch or load failure, "
        f"or after {WAIT_TIMEOUT}s without confirmation."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--gateways",
            type=str,
            required=True,
            help="Gateway names, separated by comma.",
        )
        parser.add_argument(
            "--deactivate",
            action="store_true",
            help="Deactivate all stages and set gateway status to inactive.",
        )
        parser.add_argument(
            "--remove",
            action="store_true",
            help="Remove the gateway after deactivation.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be done, but do not make changes.",
        )

    def handle(self, *args, **options):  # noqa: C901, PLR0912
        gateway_names = [name.strip() for name in options["gateways"].split(",") if name.strip()]
        do_deactivate = options["deactivate"]
        do_remove = options["remove"]
        dry_run = options["dry_run"]

        if not gateway_names:
            raise CommandError("No gateway names provided.")
        if do_deactivate and do_remove:
            raise CommandError("Only one of --deactivate or --remove can be specified.")
        if not (do_deactivate or do_remove):
            raise CommandError("You must specify either --deactivate or --remove.")

        gateways = list(Gateway.objects.filter(name__in=gateway_names))
        found_names = {gateway.name for gateway in gateways}
        not_found = [name for name in gateway_names if name not in found_names]

        for name in not_found:
            self.stdout.write(self.style.WARNING(f"Gateway not found: {name}"))

        if not gateways:
            self.stdout.write(self.style.ERROR("No valid gateways found. Exiting."))
            return

        gateway_administrators = GatewayMember.objects.build_gateway_administrators_map(
            gateway.id for gateway in gateways
        )

        # Show info
        for gw in gateways:
            maintainers = ", ".join(gateway_administrators.get(gw.id, []))
            status = "ACTIVE" if gw.is_active else "INACTIVE"
            self.stdout.write(f"Gateway id={gw.id}, name={gw.name}, maintainers=[{maintainers}], status={status}")
            if do_remove:
                self.stdout.write(self.style.WARNING("  Would be REMOVED." if dry_run else "  Will be REMOVED."))
            else:
                self.stdout.write(
                    self.style.WARNING("  Would be DEACTIVATED." if dry_run else "  Will be DEACTIVATED.")
                )

        if dry_run:
            self.stdout.write(self.style.SUCCESS("Dry run: no changes made."))
            return

        # Confirm
        confirm = input(_("Are you sure you want to continue? Type 'yes' to proceed: "))
        if confirm.strip().lower() != "yes":
            self.stdout.write(self.style.ERROR("Aborted by user."))
            return

        self._revoke_gateways(gateways, do_remove)

    def _revoke_gateways(self, gateways: list[Gateway], remove: bool) -> None:
        pending: list[ReleaseHistory] = []
        submitted: list[Gateway] = []
        gateway_publish_ids: list[int] = []

        def flush(dispatch_error: str = "") -> None:
            unconfirmed = self._wait_for_load(pending)
            blocked = {history.gateway_id for history in pending if history.id in unconfirmed}
            for gateway in submitted:
                if gateway.id not in blocked:
                    self._finish_deactivation(gateway, remove)
            errors = [dispatch_error] if dispatch_error else []
            if unconfirmed:
                errors.append("Revoke not confirmed: " + ", ".join(unconfirmed.values()))
            if errors:
                errors.append(
                    "Some stages may already be offline. Check publish results and gateway status, "
                    "then rerun only for gateways that still need deactivation."
                )
                raise CommandError("\n".join(errors))
            pending.clear()
            submitted.clear()

        def before_revoke(history: ReleaseHistory) -> None:
            # 一个网关可能产生多个环境、多个数据面的下架任务。
            if len(pending) == BATCH_SIZE:
                flush()
            pending.append(history)
            gateway_publish_ids.append(history.id)

        for gateway in gateways:
            gateway_publish_ids.clear()
            if gateway.is_active and not trigger_gateway_publish(
                PublishSourceEnum.GATEWAY_DISABLE, OPERATOR, gateway.id, is_sync=True, before_revoke=before_revoke
            ):
                pending[:] = [history for history in pending if history.gateway_id != gateway.id]
                flush(f"Failed to deactivate gateway: {gateway.name} publish_ids={gateway_publish_ids}")

            # 只有该网关的所有任务都已下发，才能在确认加载后停用或删除。
            if pending and pending[-1].gateway_id == gateway.id:
                submitted.append(gateway)
                if len(pending) == BATCH_SIZE:
                    flush()
            else:
                self._finish_deactivation(gateway, remove)
        flush()

    def _wait_for_load(self, histories: list[ReleaseHistory]) -> dict[int, str]:
        if not histories:
            return {}

        pending = {history.id: history for history in histories}
        self.stdout.write(f"Waiting for load_configuration: publish_ids={list(pending)}")
        deadline = monotonic() + WAIT_TIMEOUT
        if len(pending) == BATCH_SIZE:
            sleep(BATCH_INTERVAL)

        while pending:
            events = PublishEvent.objects.get_release_history_id_to_latest_publish_event_map(list(pending))
            failed = set()
            for publish_id, event in events.items():
                # Operator 会重试解析和应用配置，等待同一发布的加载结果，不重复下发。
                if event.name in (
                    PublishEventNameTypeEnum.PARSE_CONFIGURATION.value,
                    PublishEventNameTypeEnum.APPLY_CONFIGURATION.value,
                ):
                    continue
                status = event.get_release_history_status()
                if status == ReleaseHistoryStatusEnum.FAILURE.value:
                    failed.add(publish_id)
                elif status == ReleaseHistoryStatusEnum.SUCCESS.value:
                    # Operator 探测到更新的发布也会上报成功，此时不能把它当作本次下架。
                    if event.detail.get("publish_id", publish_id) != publish_id:
                        failed.add(publish_id)
                    else:
                        del pending[publish_id]
            if not pending:
                break

            remaining = deadline - monotonic()
            if failed or remaining <= 0:
                reason = "pending" if failed else "timeout"
                return {
                    pk: f"{history.gateway.name} publish_id={pk} ({'failed' if pk in failed else reason})"
                    for pk, history in pending.items()
                }
            sleep(min(POLL_INTERVAL, remaining))
        return {}

    def _finish_deactivation(self, gateway: Gateway, remove: bool) -> None:
        was_active = gateway.is_active
        # 已停用的网关也可能遗留启用中的 MCP Server。
        with transaction.atomic():
            if was_active:
                gateway.status = GatewayStatusEnum.INACTIVE.value
                gateway.updated_by = OPERATOR
                gateway.save(update_fields=["status", "updated_by", "updated_time"])
            MCPServerHandler.disable_servers(
                gateway_id=gateway.id,
                username=OPERATOR,
                comment=_("网关停用，同步停用其 MCP Server"),
            )

        if was_active:
            self.stdout.write(self.style.SUCCESS(f"Deactivated gateway id={gateway.id}, name={gateway.name}"))
        if remove:
            GatewayHandler.delete_gateway(gateway.id)
            self.stdout.write(self.style.SUCCESS(f"Removed gateway id={gateway.id}, name={gateway.name}"))
