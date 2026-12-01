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
from datetime import timedelta

import redis_lock
from celery import shared_task
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apigateway.apps.rbac.constants import GATEWAY_MEMBER_EXPIRE_DAYS
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.iam import renew_gateway_member_authorizations
from apigateway.utils.redis_utils import get_default_redis_client, get_redis_lock_name

logger = logging.getLogger(__name__)

RENEWAL_WINDOW_DAYS = 30
RENEWAL_LOCK_NAME = "bk_apigw:renew_gateway_member_iam_authorizations"


@shared_task(
    name="apigateway.apps.rbac.tasks.renew_gateway_member_iam_authorizations",
    ignore_result=True,
)
def renew_gateway_member_iam_authorizations() -> None:
    """Renew IAM authorizations that expire within 30 days."""
    if not settings.BK_IAM_V4_ENABLED:
        return

    lock = redis_lock.Lock(
        get_default_redis_client(),
        get_redis_lock_name(RENEWAL_LOCK_NAME),
        expire=settings.REDIS_PUBLISH_LOCK_TIMEOUT,
        auto_renewal=True,
        strict=False,
    )
    if not lock.acquire(blocking=False):
        logger.info("skip gateway member IAM authorization renewal because the task lock is held")
        return

    try:
        now = timezone.now()
        due_before = now + timedelta(days=RENEWAL_WINDOW_DAYS)
        renewed_expires = now + timedelta(days=GATEWAY_MEMBER_EXPIRE_DAYS)
        gateway_ids = list(
            GatewayMember.objects.filter(Q(expires__isnull=True) | Q(expires__lte=due_before))
            .order_by("gateway_id")
            .values_list("gateway_id", flat=True)
            .distinct()
        )

        failed_batches = 0
        for gateway_id in gateway_ids:
            try:
                failed_batches += renew_gateway_member_authorizations(
                    gateway_id,
                    due_before,
                    renewed_expires,
                )
            except Exception:
                failed_batches += 1
                logger.exception(
                    "failed to process gateway member IAM authorization renewal, gateway_id=%d",
                    gateway_id,
                )

        if failed_batches:
            raise RuntimeError(f"failed to renew {failed_batches} gateway member IAM authorization batches")
    finally:
        try:
            lock.release()
        except Exception:
            logger.exception("failed to release gateway member IAM authorization renewal lock")
