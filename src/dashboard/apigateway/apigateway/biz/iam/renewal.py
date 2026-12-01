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
import logging
from typing import TYPE_CHECKING

from django.db import transaction
from django.db.models import Q

from apigateway.apps.rbac.models import GatewayMember
from apigateway.components.bkiam import chunked
from apigateway.core.models import Gateway

from .authorization import build_gateway_authorization, grant_gateway_authorizations
from .constants import BK_IAM_V4_SYSTEM_ID

if TYPE_CHECKING:
    from datetime import datetime

logger = logging.getLogger(__name__)


def _due_members(gateway_id: int, due_before: datetime) -> list[GatewayMember]:
    return list(
        GatewayMember.objects.filter(gateway_id=gateway_id)
        .filter(Q(expires__isnull=True) | Q(expires__lte=due_before))
        .order_by("username", "id")
    )


@transaction.atomic
def renew_gateway_member_authorizations(
    gateway_id: int,
    due_before: datetime,
    renewed_expires: datetime,
) -> int:
    """按网关执行续期；单批失败只记录并继续后续批次。"""
    # Member writes use this same gateway row lock, so role changes and deletes
    # cannot race the snapshot sent to IAM.
    gateway = Gateway.objects.select_for_update().filter(id=gateway_id).first()
    if gateway is None:
        return 0

    operator = BK_IAM_V4_SYSTEM_ID
    members = _due_members(gateway.id, due_before)
    failed_batches = 0
    for batch_members in chunked(members):
        member_ids = [member.id for member in batch_members]
        authorizations = [
            build_gateway_authorization(
                member.username,
                member.role,
                gateway.id,
                renewed_expires,
            )
            for member in batch_members
        ]
        try:
            grant_gateway_authorizations(gateway, authorizations, operator, skip_missing_users=True)
        except Exception:
            failed_batches += 1
            logger.exception(
                "failed to renew gateway member IAM authorizations, gateway_id=%d, member_ids=%s",
                gateway.id,
                member_ids,
            )
            continue

        GatewayMember.objects.filter(id__in=member_ids).update(expires=renewed_expires)

    return failed_batches
