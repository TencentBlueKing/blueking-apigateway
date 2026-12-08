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
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Iterator, Mapping, TypeVar

from django.utils import timezone

from apigateway.apps.rbac.constants import GatewayResourceTypeEnum
from apigateway.biz.rbac import is_configured_excluded_username
from apigateway.common.tenant.request import get_tenant_id_for_gateway_maintainers
from apigateway.components.bkiam import (
    AuthorizationPayload,
    AuthorizationSubjectItem,
    AuthorizationSubjectQueryPayload,
    DirectAuthPayload,
    RevokeAuthorizationPayload,
    add_authorization,
    chunked,
    direct_auth,
    iter_authorization_subjects,
    revoke_authorization,
)

from .auth_cache import delete_gateway_action_allowed
from .constants import GATEWAY_MEMBER_EXPIRE_DAYS

if TYPE_CHECKING:
    from collections.abc import Iterable

    from apigateway.apps.rbac.models import GatewayMember
    from apigateway.core.models import Gateway

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GatewayMemberAuthorization:
    role: str
    expires: datetime | None


GatewayMemberSnapshot = Mapping[str, GatewayMemberAuthorization]
AuthorizationPayloadT = TypeVar("AuthorizationPayloadT", AuthorizationPayload, RevokeAuthorizationPayload)


def _get_gateway_iam_tenant_id(gateway: Gateway) -> str:
    return get_tenant_id_for_gateway_maintainers(gateway.tenant_mode, gateway.tenant_id)


def check_gateway_authorization(gateway: Gateway, payload: DirectAuthPayload) -> bool:
    return direct_auth(payload, tenant_id=_get_gateway_iam_tenant_id(gateway))


def is_gateway_iam_authorization_excluded(username: str) -> bool:
    return is_configured_excluded_username(username)


def _filter_excluded_gateway_authorizations(
    gateway: Gateway,
    authorizations: list[AuthorizationPayloadT],
    operation: str,
) -> list[AuthorizationPayloadT]:
    excluded_usernames = sorted(
        {
            authorization["subject"]["id"]
            for authorization in authorizations
            if is_gateway_iam_authorization_excluded(authorization["subject"]["id"])
        }
    )
    if excluded_usernames:
        logger.warning(
            "skip excluded gateway IAM authorizations, operation=%s gateway_id=%s usernames=%s",
            operation,
            gateway.id,
            excluded_usernames,
        )
    return [
        authorization for authorization in authorizations if authorization["subject"]["id"] not in excluded_usernames
    ]


def grant_gateway_authorizations(
    gateway: Gateway,
    authorizations: list[AuthorizationPayload],
    operated_by: str,
    *,
    skip_missing_users: bool = False,
) -> int:
    authorizations = _filter_excluded_gateway_authorizations(gateway, authorizations, "grant")
    if not authorizations:
        return 0
    return add_authorization(
        authorizations,
        operated_by,
        tenant_id=_get_gateway_iam_tenant_id(gateway),
        skip_missing_users=skip_missing_users,
        gateway_id=gateway.id,
        gateway_name=gateway.name,
    )


def revoke_gateway_authorizations(
    gateway: Gateway,
    authorizations: list[RevokeAuthorizationPayload],
    operated_by: str,
) -> None:
    authorizations = _filter_excluded_gateway_authorizations(gateway, authorizations, "revoke")
    if not authorizations:
        return

    usernames = [authorization["subject"]["id"] for authorization in authorizations]
    try:
        revoke_authorization(authorizations, operated_by, tenant_id=_get_gateway_iam_tenant_id(gateway))
    finally:
        # revoke 失败时 IAM 侧可能已部分生效，仍需清除缓存
        delete_gateway_action_allowed(gateway.id, usernames)


def iter_gateway_authorization_subjects(
    gateway: Gateway,
    payload: AuthorizationSubjectQueryPayload,
) -> Iterator[AuthorizationSubjectItem]:
    return iter_authorization_subjects(payload, tenant_id=_get_gateway_iam_tenant_id(gateway))


def build_gateway_authorization(
    username: str,
    role: str,
    gateway_id: int,
    expires: datetime | None,
    *,
    now: datetime | None = None,
) -> AuthorizationPayload:
    effective_expires = expires or (now or timezone.now()) + timedelta(days=GATEWAY_MEMBER_EXPIRE_DAYS)
    return {
        "subject": {"type": "user", "id": username},
        "role_id": role,
        "expired_at": int(effective_expires.timestamp()),
        "related_resource_type_id": GatewayResourceTypeEnum.GATEWAY.value,
        "resources": [{"type": GatewayResourceTypeEnum.GATEWAY.value, "id": str(gateway_id)}],
    }


def build_gateway_revoke_authorization(
    username: str,
    role: str,
    gateway_id: int,
) -> RevokeAuthorizationPayload:
    return {
        "subject": {"type": "user", "id": username},
        "role_id": role,
        "related_resource_type_id": GatewayResourceTypeEnum.GATEWAY.value,
        "resources": [{"type": GatewayResourceTypeEnum.GATEWAY.value, "id": str(gateway_id)}],
    }


def build_gateway_member_snapshot(members: Iterable[GatewayMember]) -> dict[str, GatewayMemberAuthorization]:
    return {
        member.username: GatewayMemberAuthorization(role=member.role, expires=member.expires) for member in members
    }


def _revoke(
    gateway: Gateway,
    authorizations: Iterable[tuple[str, str]],
    operated_by: str,
) -> None:
    payloads = [
        build_gateway_revoke_authorization(username, role, gateway.id) for username, role in sorted(authorizations)
    ]
    for payload_chunk in chunked(payloads):
        revoke_gateway_authorizations(gateway, payload_chunk, operated_by)


def _grant(
    gateway: Gateway,
    snapshot: GatewayMemberSnapshot,
    usernames: Iterable[str],
    operated_by: str,
    *,
    skip_missing_users: bool = False,
) -> None:
    now = timezone.now()
    payloads = [
        build_gateway_authorization(
            username,
            snapshot[username].role,
            gateway.id,
            snapshot[username].expires,
            now=now,
        )
        for username in sorted(usernames)
    ]
    for payload_chunk in chunked(payloads):
        grant_gateway_authorizations(gateway, payload_chunk, operated_by, skip_missing_users=skip_missing_users)


def _restore_gateway_member_snapshot(
    gateway: Gateway,
    before: GatewayMemberSnapshot,
    after: GatewayMemberSnapshot,
    operated_by: str,
) -> None:
    changed_usernames = {
        username for username in before.keys() | after.keys() if before.get(username) != after.get(username)
    }
    authorizations_to_clear = {
        (username, snapshot[username].role)
        for snapshot in (before, after)
        for username in changed_usernames
        if username in snapshot
    }
    _revoke(gateway, authorizations_to_clear, operated_by)
    _grant(gateway, before, changed_usernames & before.keys(), operated_by)


def apply_gateway_member_snapshots_to_iam(
    gateway: Gateway,
    before: GatewayMemberSnapshot,
    after: GatewayMemberSnapshot,
    operated_by: str,
    *,
    skip_missing_users: bool = False,
) -> None:
    """Apply a local member delta and compensate IAM back to ``before`` on failure."""
    usernames = before.keys() | after.keys()
    authorizations_to_revoke = {
        (username, before[username].role)
        for username in usernames
        if username in before and (username not in after or before[username].role != after[username].role)
    }
    usernames_to_grant = {
        username
        for username in usernames
        if username in after and (username not in before or before[username] != after[username])
    }

    if not authorizations_to_revoke and not usernames_to_grant:
        return

    try:
        _revoke(gateway, authorizations_to_revoke, operated_by)
        _grant(gateway, after, usernames_to_grant, operated_by, skip_missing_users=skip_missing_users)
    except Exception:
        try:
            _restore_gateway_member_snapshot(gateway, before, after, operated_by)
        except Exception:
            logger.critical(
                "failed to compensate gateway IAM authorizations, gateway_id=%s",
                gateway.id,
                exc_info=True,
            )
        raise
