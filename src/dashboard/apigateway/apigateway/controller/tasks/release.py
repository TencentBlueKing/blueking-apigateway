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
import time
from datetime import datetime
from typing import TYPE_CHECKING

from celery import current_app, shared_task
from django.db import OperationalError, transaction
from django.db.models import Q

from apigateway.apps.data_plane.models import DataPlane
from apigateway.apps.mcp_server.constants import RECONCILE_STAGE_MCP_SERVER_PERMISSIONS_AFTER_RELEASE_TASK_NAME
from apigateway.apps.support.models import ReleasedResourceDoc, ResourceDocVersion
from apigateway.common.constants import RELEASE_GATEWAY_INTERVAL_SECOND
from apigateway.controller.distributor.etcd import GatewayResourceDistributor
from apigateway.controller.oauth2_builtin import OAuth2BuiltinPermissionReconciler
from apigateway.controller.release_logger import ReleaseProcedureLogger
from apigateway.core.constants import (
    PublishEventEnum,
    PublishEventStatusEnum,
    PublishSourceEnum,
    ReleaseHistoryStatusEnum,
    StageStatusEnum,
)
from apigateway.core.models import (
    Gateway,
    PublishEvent,
    Release,
    ReleasedResource,
    ReleaseHistory,
    ResourceVersion,
    Stage,
)
from apigateway.service.event import PublishEventReporter
from apigateway.service.mcp import update_stage_mcp_server_related_resource_names
from apigateway.service.release import lock_publish_gateway
from apigateway.service.resource_doc import clear_unreleased_resource_doc
from apigateway.utils.time import now_datetime

if TYPE_CHECKING:
    from apigateway.controller.distributor.base import BaseDistributor

logger = logging.getLogger(__name__)

MCP_SERVER_PERMISSION_CLEANUP_DELAY_SECONDS = 120


def _release_gateway(
    distributor: BaseDistributor,
    release_history: ReleaseHistory,
    procedure_logger: ReleaseProcedureLogger,
):
    """发布资源到微网关"""
    procedure_logger.info(
        f"release begin, release_history_id ({release_history.id})"  # noqa: G004
    )
    # add publish event
    PublishEventReporter.report_create_publish_task_success(release_history)
    PublishEventReporter.report_distribute_config_doing(release_history)
    try:
        is_success, fail_msg = distributor.distribute(
            release_task_id=procedure_logger.release_task_id,
            publish_id=release_history.id,
        )
    except Exception as err:  # pylint: disable=broad-except
        # 记录失败原因
        procedure_logger.exception("release failed")
        # 上报失败事件
        PublishEventReporter.report_distribute_config_failure(release_history, f"error: {err}")
        # 异常抛出，让 celery 停止编排
        raise

    if not is_success:
        PublishEventReporter.report_distribute_config_failure(release_history, fail_msg)
        raise RuntimeError(fail_msg)

    PublishEventReporter.report_distribute_config_success(
        release_history,
    )
    return True


@shared_task(ignore_result=True)
def release_gateway_by_registry(publish_id: int, data_plane_id: int):
    """发布资源到共享网关，为了使得类似环境变量等引用生效，同时会将所有配置都进行同步"""
    logger.info("release_gateway_by_etcd: publish_id=%s, data_plane_id=%s", publish_id, data_plane_id)

    release_history = ReleaseHistory.objects.get(id=publish_id)
    if not release_history:
        logger.error("release_gateway_by_etcd:publish_id=%s, can't find release_history", publish_id)
        return None

    # Get data_plane - required
    try:
        data_plane = DataPlane.objects.get(id=data_plane_id)
    except DataPlane.DoesNotExist:
        logger.exception(
            "release_gateway_by_etcd: publish_id=%s, data_plane_id=%s, can't find data_plane",
            publish_id,
            data_plane_id,
        )
        return None

    # 改成了延迟更新发布关联数据，这里的 release 数据需要用 release_history 相关的数据来获取
    release = Release.objects.get_or_create_release(
        gateway=release_history.gateway,
        stage=release_history.stage,
        resource_version=release_history.resource_version,
        comment=release_history.comment,
        username=release_history.created_by,
    )

    procedure_logger = ReleaseProcedureLogger(
        f"release_gateway_by_etcd (data_plane={data_plane.name})",
        logger=logger,
        gateway=release.gateway,
        stage=release.stage,
        release_task_id=str(publish_id),
        publish_id=publish_id,
    )
    return _release_gateway(
        distributor=GatewayResourceDistributor(release, data_plane=data_plane),
        release_history=release_history,
        procedure_logger=procedure_logger,
    )


@shared_task(ignore_result=True)
def update_release_data_after_success(
    publish_id: int, release_id: int, resource_version_id: int, author: str, comment: str
):
    """
    发布后不断检查发布状态如果成功才更新相关数据
    """

    # 检测发布状态，只有最终发布成功才更新
    start_time = datetime.now().timestamp()
    wait_times = 0
    while True:
        # 如果等待时间超过 10*RELEASE_GATEWAY_INTERVAL_SECOND 就退出等待
        now = datetime.now().timestamp()
        if now - start_time > 10 * RELEASE_GATEWAY_INTERVAL_SECOND:
            logger.error(
                "release[publish_id=%d,resource_version_id=%d}] check publish status timeout",
                publish_id,
                resource_version_id,
            )
            return

        time.sleep(1 * wait_times)
        wait_times += 1
        latest_release_event_map = PublishEvent.objects.get_release_history_id_to_latest_publish_event_map(
            [publish_id]
        )
        latest_event = latest_release_event_map.get(publish_id)

        if not latest_event:
            if (
                not ReleaseHistory.objects.filter(pk=publish_id).exists()
                and not Release.objects.filter(pk=release_id).exists()
            ):
                logger.info("Publish and release deleted while waiting, publish_id=%d", publish_id)
                return
            logger.error(
                "release[publish_id=%d,resource_version_id=%d get latest event  fail", publish_id, resource_version_id
            )
            continue

        # 判断状态
        publish_status = latest_event.get_release_history_status()

        if publish_status == ReleaseHistoryStatusEnum.SUCCESS.value:
            break
        logger.debug(
            "release[publish_id=%d,resource_version_id=%d current status is %s",
            publish_id,
            resource_version_id,
            publish_status,
        )

    # A deadlock rolls back the entire projection. Repeat only that transaction,
    # including the supersession check, never the external publish or task dispatch.
    for attempt in range(1, 4):
        try:
            applied = _apply_release(
                latest_event.gateway_id, publish_id, release_id, resource_version_id, author, comment
            )
            break
        except OperationalError as exc:
            if not exc.args or exc.args[0] != 1213 or attempt == 3:
                raise
            logger.warning("MySQL deadlock applying publish_id=%d, attempt=%d", publish_id, attempt)
            time.sleep(0.05 * attempt)

    if applied is None:
        return
    gateway, release = applied
    current_app.send_task(
        RECONCILE_STAGE_MCP_SERVER_PERMISSIONS_AFTER_RELEASE_TASK_NAME,
        kwargs={
            "stage_id": release.stage_id,
            "expected_resource_version_id": resource_version_id,
            "expected_release_history_id": publish_id,
        },
        countdown=MCP_SERVER_PERMISSION_CLEANUP_DELAY_SECONDS,
    )

    try:
        OAuth2BuiltinPermissionReconciler().reconcile_gateway(gateway)
    except Exception:
        logger.exception(
            "reconcile OAuth2 built-in permissions failed after release success: gateway_id=%s, publish_id=%s",
            release.gateway_id,
            publish_id,
        )


@transaction.atomic
def _apply_release(
    gateway_id: int, publish_id: int, release_id: int, resource_version_id: int, author: str, comment: str
) -> tuple[Gateway, Release] | None:
    gateway = lock_publish_gateway(gateway_id)
    if gateway is None:
        logger.info("Gateway deleted before publication callback, publish_id=%d", publish_id)
        return None

    # Cleanup spans all stages. Lock the gateway's releases in the same order across
    # callbacks, without blocking foreign key checks for concurrent publications.
    releases = Release.objects.select_for_update().filter(gateway_id=gateway_id).order_by("pk").in_bulk()
    release = releases.get(release_id)
    if release is None:
        if ReleaseHistory.objects.filter(pk=publish_id).exists():
            raise Release.DoesNotExist(f"Missing release {release_id} for publish {publish_id}")
        logger.info("Stage deleted before publication callback, publish_id=%d", publish_id)
        return None

    # Core API inserts events with a Stage FK. Lock it before the supersession
    # check so a newer loaded event cannot commit between the check and our write.
    Stage.objects.select_for_update().only("pk").get(pk=release.stage_id)
    if PublishEvent.objects.filter(
        Q(publish__source=PublishSourceEnum.VERSION_PUBLISH.value, name=PublishEventEnum.LOAD_CONFIGURATION.value)
        | Q(
            publish__source__in=[PublishSourceEnum.GATEWAY_DISABLE.value, PublishSourceEnum.STAGE_DISABLE.value],
            name=PublishEventEnum.DISTRIBUTE_CONFIGURATION.value,
        ),
        stage_id=release.stage_id,
        publish_id__gt=publish_id,
        status=PublishEventStatusEnum.SUCCESS.value,
    ).exists():
        logger.info("Skip superseded publish_id=%d for stage_id=%d", publish_id, release.stage_id)
        return None

    resource_version = ResourceVersion.objects.get(id=resource_version_id)
    # update release
    release.resource_version = resource_version
    release.comment = comment
    release.updated_by = author
    release.updated_time = now_datetime()
    release.save()

    # activate stages
    Stage.objects.filter(id=release.stage_id).update(status=StageStatusEnum.ACTIVE.value)

    # update_and_clear_released_resources
    ReleasedResource.objects.save_released_resource(resource_version)
    clear_unreleased_resource(gateway.id)

    # update_and_clear_released_resource_docs()
    resource_doc_version = ResourceDocVersion.objects.get_by_resource_version_id(
        gateway.id,
        resource_version.id,
    )
    ReleasedResourceDoc.objects.save_released_resource_doc(resource_doc_version)
    clear_unreleased_resource_doc(gateway.id)

    # update the mcp_server related resource_names
    update_stage_mcp_server_related_resource_names(
        release.stage_id,
        resource_version.id,
    )
    return gateway, release


def clear_unreleased_resource(gateway_id: int) -> None:
    """清理未发布的资源，如已发布版本被新版本替换的情况"""
    resource_version_ids = Release.objects.get_released_resource_version_ids(gateway_id)
    ReleasedResource.objects.filter(gateway_id=gateway_id).exclude(
        resource_version_id__in=resource_version_ids
    ).delete()
