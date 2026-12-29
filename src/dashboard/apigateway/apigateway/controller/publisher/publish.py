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
import logging
from functools import partial
from typing import TYPE_CHECKING, Optional

from blue_krill.async_utils.django_utils import delay_on_commit
from django.db import transaction

from apigateway.apps.data_plane.constants import (
    get_oauth2_resource_data_planes_compatibility_error,
    resource_version_uses_oauth2,
)
from apigateway.apps.data_plane.models import GatewayDataPlaneBinding
from apigateway.controller.constants import DELETE_PUBLISH_ID, NO_NEED_REPORT_EVENT_PUBLISH_ID
from apigateway.controller.oauth2_builtin import OAuth2BuiltinPermissionReconciler
from apigateway.controller.tasks import revoke_release, rolling_update_release
from apigateway.core.constants import (
    PublishSourceEnum,
    PublishSourceTriggerPublishTypeMapping,
    TriggerPublishTypeEnum,
)
from apigateway.core.models import Release, ReleaseHistory
from apigateway.service.event import PublishEventReporter

from .hooks import (
    _pre_publish_check_is_gateway_ready_for_releasing,
    _pre_publish_programmable_gateway_offline,
    _pre_publish_save_release_history,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from apigateway.apps.data_plane.models import DataPlane
    from apigateway.common.tenant.user_credentials import UserCredentials

logger = logging.getLogger(__name__)


def _trigger_rolling_update(
    source: PublishSourceEnum,
    author: str,
    release_list: Iterable[Release],
    is_sync: Optional[bool] = False,
):
    """触发网关滚动更新，支持多数据面"""
    has_failure = False
    for release in release_list:
        # Get active data planes for this gateway - must have at least one
        data_planes = GatewayDataPlaneBinding.objects.get_gateway_active_data_planes(release.gateway_id)

        # a gateway should have at least one active data plane. The creation ensure this.
        # skip the gateway_id without active data planes
        # log error instead of raise exception
        if not data_planes:
            logger.error(
                "Gateway (id=%s) has no active data planes, cannot trigger rolling update",
                release.gateway_id,
            )
            has_failure = True
            continue

        compatibility_error = None
        if resource_version_uses_oauth2(release.resource_version):
            compatibility_error = get_oauth2_resource_data_planes_compatibility_error(
                [(data_plane.name, data_plane.apisix_version) for data_plane in data_planes]
            )

        permission_prepared = False
        for data_plane in data_planes:
            if source is PublishSourceEnum.CLI_SYNC:
                # NOTE: this release history is not been saved to db
                release_history = ReleaseHistory()
                release_history.source = PublishSourceEnum.CLI_SYNC.value
                release_history.data_plane = data_plane
                publish_id = NO_NEED_REPORT_EVENT_PUBLISH_ID
            else:
                # Create release history for each data plane
                release_history = _pre_publish_save_release_history(release, source, author, data_plane=data_plane)
                publish_id = release_history.pk

            if compatibility_error:
                logger.warning(compatibility_error)
                PublishEventReporter.report_config_validate_failure(release_history, compatibility_error)
                has_failure = True
                continue

            # 发布 check
            ok, msg = _pre_publish_check_is_gateway_ready_for_releasing(release, source)
            if not ok:
                logger.warning(msg)
                PublishEventReporter.report_config_validate_failure(release_history, msg)
                has_failure = True
                continue

            if not permission_prepared:
                try:
                    OAuth2BuiltinPermissionReconciler().prepare_publish(
                        release.gateway,
                        release.stage,
                        release.resource_version,
                    )
                except Exception as err:
                    message = f"prepare OAuth2 built-in permissions failed: {err}"
                    logger.exception(message)
                    PublishEventReporter.report_config_validate_failure(release_history, message)
                    has_failure = True
                    break
                permission_prepared = True

            PublishEventReporter.report_config_validate_success(release_history)
            PublishEventReporter.report_create_publish_task_doing(release_history)

            # 开始发布
            if is_sync:
                is_success = rolling_update_release(
                    gateway_id=release.gateway.pk,
                    publish_id=publish_id,
                    release_id=release.pk,
                    data_plane_id=data_plane.id,
                )
                if not is_success:
                    has_failure = True
                continue

            delay_on_commit(
                rolling_update_release,
                gateway_id=release.gateway_id,
                publish_id=publish_id,
                release_id=release.pk,
                data_plane_id=data_plane.id,
            )
    return not has_failure


def _abort_pending_revokes(release_histories) -> None:
    # 多数据面必须预建全部发布记录以保护 OAuth2 权限。中止时不能让未下发的记录一直处于待发布状态。
    for _, history in release_histories:
        PublishEventReporter.report_config_validate_failure(history, "批量下架已中止，未下发该数据面")


def _trigger_revoke_disable(
    source: PublishSourceEnum,
    author: str,
    release_list: Iterable[Release],
    is_sync: Optional[bool] = False,
    user_credentials: Optional[UserCredentials] = None,
    *,
    before_revoke: Callable[[ReleaseHistory], None] | None = None,
):
    """触发停用/下架发布，支持多数据面"""
    programmable = []
    has_failure = False
    for release in release_list:
        # Get active data planes for this gateway - must have at least one
        data_planes = GatewayDataPlaneBinding.objects.get_gateway_active_data_planes(release.gateway_id)

        if not data_planes:
            logger.error(
                "Gateway (id=%s) has no active data planes, cannot trigger revoke disable",
                release.gateway_id,
            )
            if before_revoke is not None:
                return False
            has_failure = True
            continue

        release_histories = [
            (
                data_plane,
                _pre_publish_save_release_history(release, source, author, data_plane=data_plane),
            )
            for data_plane in data_planes
        ]
        if not is_sync and before_revoke is None and user_credentials and release.gateway.is_programmable:
            programmable.append((release, release_histories))
            continue

        _pre_publish_programmable_gateway_offline(source, author, release, release_histories[0][1], user_credentials)
        if not _dispatch_stage_revoke(release, source, release_histories, is_sync, before_revoke):
            if before_revoke is not None:
                return False
            has_failure = True

    if programmable and user_credentials:
        # An accepted PaaS request cannot be rolled back with the gateway status.
        transaction.on_commit(partial(_offline_and_revoke, programmable, source, author, user_credentials))
    return not has_failure


def _offline_and_revoke(
    stages: list[tuple[Release, list[tuple[DataPlane, ReleaseHistory]]]],
    source: PublishSourceEnum,
    author: str,
    user_credentials: UserCredentials,
) -> None:
    """Offline each programmable stage once, then enqueue its data planes before moving on."""
    for index, (release, histories) in enumerate(stages):
        try:
            _pre_publish_programmable_gateway_offline(source, author, release, histories[0][1], user_credentials)
        except Exception:
            for _, history in histories:
                PublishEventReporter.report_config_validate_failure(history, "编程网关下线失败")
            for _, pending in stages[index + 1 :]:
                _abort_pending_revokes(pending)
            raise
        _dispatch_stage_revoke(release, source, histories, is_sync=False)


def _dispatch_stage_revoke(
    release: Release,
    source: PublishSourceEnum,
    release_histories: list[tuple[DataPlane, ReleaseHistory]],
    is_sync: Optional[bool],
    before_revoke: Callable[[ReleaseHistory], None] | None = None,
) -> bool:
    has_failure = False
    for index, (data_plane, release_history) in enumerate(release_histories):
        if before_revoke is not None:
            try:
                before_revoke(release_history)
            except Exception:
                _abort_pending_revokes(release_histories[index:])
                raise

        # 发布 check
        ok, msg = _pre_publish_check_is_gateway_ready_for_releasing(release, source)
        # 上报发布配置校验事件
        if not ok:
            logger.warning(msg)
            PublishEventReporter.report_config_validate_failure(release_history, msg)
            if before_revoke is not None:
                _abort_pending_revokes(release_histories[index + 1 :])
                return False
            has_failure = True
            continue

        PublishEventReporter.report_config_validate_success(release_history)
        PublishEventReporter.report_create_publish_task_doing(release_history)

        # 开始发布
        if is_sync:
            is_success = revoke_release(
                release_id=release.id, publish_id=release_history.id, data_plane_id=data_plane.id
            )
            if not is_success:
                if before_revoke is not None:
                    _abort_pending_revokes(release_histories[index + 1 :])
                    return False
                has_failure = True
            continue
        delay_on_commit(
            revoke_release,
            release_id=release.id,
            publish_id=release_history.id,
            data_plane_id=data_plane.id,
        )
    return not has_failure


def _trigger_revoke_deleting(
    release_list: Iterable[Release],
    is_sync: Optional[bool] = False,
):
    """触发删除发布，支持多数据面"""
    has_failure = False
    for release in release_list:
        # Get all data planes for this gateway (including inactive ones for cleanup)
        data_planes = GatewayDataPlaneBinding.objects.get_gateway_data_planes(release.gateway_id)

        if not data_planes:
            logger.error(
                "Gateway (id=%s) has no data planes, cannot trigger revoke delete",
                release.gateway_id,
            )
            has_failure = True
            continue

        for data_plane in data_planes:
            # FIXME: no release_history to report event?
            # 开始发布
            if is_sync:
                is_success = revoke_release(
                    release_id=release.id, publish_id=DELETE_PUBLISH_ID, data_plane_id=data_plane.id
                )
                if not is_success:
                    has_failure = True
                continue
            delay_on_commit(
                revoke_release,
                release_id=release.id,
                publish_id=DELETE_PUBLISH_ID,
                data_plane_id=data_plane.id,
            )
    return not has_failure


def trigger_gateway_publish(
    source: PublishSourceEnum,
    author: str,
    gateway_id: int,
    stage_id: Optional[int] = None,
    is_sync: Optional[bool] = False,
    user_credentials: Optional[UserCredentials] = None,
    *,
    before_revoke: Callable[[ReleaseHistory], None] | None = None,
):
    """触发网关发布
    source: 发布来源
    author: 发布者
    gateway_id: 网关 id
    stage_id: 环境 id
    is_sync: 同步异步
    user_credentials: 用户凭证
    before_revoke: 批量同步下架时，在每个数据面下发前接收发布记录，用于限速。
        传入回调后，无活跃数据面、校验失败或同步下发失败时立即返回 False。
        回调抛出异常时中止并重新抛出。中止时将当前环境已预建但尚未下发的记录标记为失败。
        未传回调时，单次失败后继续处理其余数据面和环境，最后汇总结果。

    effect for all data_planes bound to the gateway
    """
    trigger_publish_type = PublishSourceTriggerPublishTypeMapping[source]

    qs = Release.objects.filter(gateway_id=gateway_id)

    if stage_id:
        qs = qs.filter(stage_id=stage_id)

    release_list = qs.prefetch_related("gateway", "stage").all()
    # if not released before, skip
    if not release_list:
        return True

    # rolling update release
    if trigger_publish_type == TriggerPublishTypeEnum.TRIGGER_ROLLING_UPDATE_RELEASE:
        return _trigger_rolling_update(
            source,
            author,
            release_list,
            is_sync=is_sync,
        )

    # revoke disable release
    if trigger_publish_type == TriggerPublishTypeEnum.TRIGGER_REVOKE_DISABLE_RELEASE:
        return _trigger_revoke_disable(
            source,
            author,
            release_list,
            is_sync=is_sync,
            user_credentials=user_credentials,
            before_revoke=before_revoke,
        )

    # revoke delete release
    if trigger_publish_type == TriggerPublishTypeEnum.TRIGGER_REVOKE_DELETE_RELEASE:
        return _trigger_revoke_deleting(release_list, is_sync=is_sync)

    # do nothing
    return None
