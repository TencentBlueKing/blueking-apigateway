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
from django.conf import settings

from apigateway.utils.redis_utils import Lock


def stage_publish_lock(gateway_id: int, stage_id: int) -> Lock:
    """Use the same gateway/stage lock for publishing and manual recovery."""
    return Lock(
        f"{gateway_id}_{stage_id}",
        timeout=settings.REDIS_PUBLISH_LOCK_TIMEOUT,
        # Only the shared factory may read the publish-lock retry setting directly.
        try_get_times=settings.REDIS_PUBLISH_LOCK_RETRY_GET_TIMES,  # noqa: TID251
    )
