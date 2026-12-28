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

from contextlib import contextmanager
from typing import TYPE_CHECKING

from django.db import connection, transaction
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _

from apigateway.common.error_codes import error_codes
from apigateway.core.models import Gateway

from .wait import wait_gateway_disable

if TYPE_CHECKING:
    from collections.abc import Generator

# Allow multiple stages to complete their version probes within the API's 60s timeout.
GATEWAY_DISABLE_WAIT_SECONDS = 45


def lock_publish_gateway(gateway_id: int) -> Gateway | None:
    """Within atomic(), exclude gateway deletion while allowing FK checks for a new publish."""
    if connection.vendor == "mysql":
        # InnoDB can check the Stage FK before the Gateway FK on ReleaseHistory INSERT.
        # FOR UPDATE here would deadlock when the callback then activates that Stage.
        # Django has no shared row lock API. LOCK IN SHARE MODE allows concurrent inserts.
        return next(
            iter(Gateway.objects.raw("SELECT * FROM core_api WHERE id = %s LOCK IN SHARE MODE", [gateway_id])), None
        )

    return Gateway.objects.select_for_update().filter(pk=gateway_id).first()


def check_gateway_can_enable(gateway: Gateway) -> None:
    """Called under the gateway lock. PaaS offline may still be running after the disable commit."""
    if gateway.is_programmable and not wait_gateway_disable(gateway.pk, timeout=0):
        raise error_codes.FAILED_PRECONDITION.format(_("网关下架中，请稍后重试。"), replace=True)


@contextmanager
def lock_gateway_for_delete(instance: Gateway) -> Generator[Gateway]:
    """Wait for Core API reports before taking the FK parent lock for deletion."""
    if instance.is_active:
        raise error_codes.FAILED_PRECONDITION.format(_("请先停用网关，然后再删除。"), replace=True)

    # Poll outside atomic() so even REPEATABLE READ sees newly committed reports.
    if not wait_gateway_disable(instance.pk, timeout=GATEWAY_DISABLE_WAIT_SECONDS):
        raise error_codes.FAILED_PRECONDITION.format(_("网关下架中，请稍后重试。"), replace=True)

    with transaction.atomic():
        gateway = get_object_or_404(Gateway.objects.select_for_update(), pk=instance.pk)
        if gateway.is_active:
            raise error_codes.FAILED_PRECONDITION.format(_("请先停用网关，然后再删除。"), replace=True)
        # A new disable could have committed while waiting. Never poll under the lock.
        if not wait_gateway_disable(gateway.pk, timeout=0):
            raise error_codes.FAILED_PRECONDITION.format(_("网关下架中，请稍后重试。"), replace=True)
        yield gateway
