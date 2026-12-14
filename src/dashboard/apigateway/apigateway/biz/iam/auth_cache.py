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
"""网关 Action 的 IAM 鉴权缓存，存储在共享 redis 中，删除后对所有进程生效"""

import logging
from typing import TYPE_CHECKING

from apigateway.apps.rbac.constants import GatewayActionEnum
from apigateway.common.cache import new_region

from .constants import ALLOW_CACHE_TTL

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

logger = logging.getLogger(__name__)

# 只缓存允许的结果，避免授权后仍被拒绝；
# redis 中不多保留过期的结果，避免权限回收后，回源期间仍返回过期的允许结果
_allow_cache = new_region(ALLOW_CACHE_TTL, redis_expiration_grace=0)


def _make_key(gateway_id: int, username: str, action: str) -> str:
    return f"iam_gateway_action_allowed:{gateway_id}:{username}:{action}"


def get_or_create_gateway_action_allowed(
    gateway_id: int,
    username: str,
    action: str,
    creator: Callable[[], bool],
) -> bool:
    return _allow_cache.get_or_create(_make_key(gateway_id, username, action), creator, should_cache_fn=bool)


def delete_gateway_action_allowed(gateway_id: int, usernames: Iterable[str]) -> None:
    """删除这些用户在该网关下所有 Action 的允许缓存

    撤权前的查询可能在删除后写回，删除失败时只记日志，最多残留 ALLOW_CACHE_TTL 秒
    """
    sorted_usernames = sorted(set(usernames))
    keys = [
        _make_key(gateway_id, username, action)
        for username in sorted_usernames
        for action in GatewayActionEnum.get_values()
    ]
    if not keys:
        return

    try:
        _allow_cache.delete_multi(keys)
    except Exception:  # pylint: disable=broad-except
        logger.exception(
            "delete gateway IAM auth cache fail, gateway_id=%s usernames=%s",
            gateway_id,
            sorted_usernames,
        )
