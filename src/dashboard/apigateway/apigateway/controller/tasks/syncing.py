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
import uuid

from celery import shared_task
from django.db import transaction
from django.db.models import Q

from apigateway.apps.data_plane.models import DataPlane
from apigateway.common.constants import RELEASE_GATEWAY_INTERVAL_SECOND
from apigateway.controller.constants import DELETE_PUBLISH_ID, GLOBAL_PUBLISH_ID, NO_NEED_REPORT_EVENT_PUBLISH_ID
from apigateway.controller.distributor.etcd import GatewayResourceDistributor, GlobalResourceDistributor
from apigateway.controller.oauth2_builtin import OAuth2BuiltinPermissionReconciler
from apigateway.controller.release_logger import ReleaseProcedureLogger
from apigateway.core.constants import (
    PublishEventEnum,
    PublishEventStatusEnum,
    PublishSourceEnum,
    StageStatusEnum,
)
from apigateway.core.models import PublishEvent, Release, ReleaseHistory, Stage
from apigateway.service.event import PublishEventReporter
from apigateway.service.release import lock_publish_gateway, wait_release_done
from apigateway.utils.time import now_datetime

logger = logging.getLogger(__name__)


@shared_task(ignore_result=True)
def distribute_global_resources():
    """发布全局资源
    Exact Name: distribute_global_resources_to_data_planes
    """
    data_planes = DataPlane.objects.get_active_data_planes()
    if not data_planes:
        logger.warning("no active data planes found, skip distribute_global_resources")
        return False

    failed_data_plane_ids = []
    for data_plane in data_planes:
        distributor = GlobalResourceDistributor(data_plane=data_plane)
        is_success, err_msg = distributor.distribute(release_task_id=str(uuid.uuid4()), publish_id=GLOBAL_PUBLISH_ID)
        if not is_success:
            failed_data_plane_ids.append(data_plane.id)
            logger.error(
                "distribute global resources failed for data_plane[id=%s,name=%s]: %s",
                data_plane.id,
                data_plane.name,
                err_msg,
            )

    if failed_data_plane_ids:
        logger.error("distribute_global_resources has failures, data_plane_ids=%s", failed_data_plane_ids)
        return False

    return True


@shared_task(ignore_result=True)
def rolling_update_release(gateway_id: int, publish_id: int, release_id: int, data_plane_id: int):
    """滚动同步微网关配置，不会生成新的版本
    Exact Name: rolling_update_release_from_data_plane
    # Refactor:
    # 1. the source is not passed in
    # 2. create another release history here? why?
    # 3. is_cli_sync and if release_history is None, two vars for same logic
    """
    release = Release.objects.get(id=release_id)

    is_cli_sync = publish_id == NO_NEED_REPORT_EVENT_PUBLISH_ID
    release_history = None if is_cli_sync else ReleaseHistory.objects.get(id=publish_id)
    # 事件上报要以 release 维度的 stage 来上报
    if release_history:
        release_history.stage = release.stage
        # 如果有正在发布则等待其发布完成，避免事件收敛导致发布事件丢失导致失败
        wait_another_release_done(release_history, data_plane_id)

    PublishEventReporter.report_create_publish_task_success(release_history)
    logger.info("rolling_update_release[gateway_id=%d, data_plane_id=%s] begin", gateway_id, data_plane_id)

    # Get data_plane - required
    try:
        data_plane = DataPlane.objects.get(id=data_plane_id)
    except DataPlane.DoesNotExist:
        err_msg = f"data plane not found: id={data_plane_id}"
        logger.exception(
            "rolling_update_release failed: %s [gateway_id=%d, data_plane_id=%s]",
            err_msg,
            gateway_id,
            data_plane_id,
        )
        if not is_cli_sync:
            PublishEventReporter.report_distribute_config_failure(release_history, err_msg)
        return False

    distributor = GatewayResourceDistributor(release, data_plane=data_plane)

    release_task_id = str(uuid.uuid4())
    procedure_logger = ReleaseProcedureLogger(
        f"rolling_update_release (data_plane={data_plane.name})",
        logger=logger,
        gateway=release.gateway,
        stage=release.stage,
        release_task_id=release_task_id,
        publish_id=publish_id,
    )

    PublishEventReporter.report_distribute_config_doing(release_history)
    procedure_logger.info("distribute begin")

    is_success, err_msg = distributor.distribute(
        release_task_id=release_task_id,
        publish_id=publish_id,
    )
    if not is_success:
        msg = f"distribute failed: {err_msg}"
        if not is_cli_sync:
            PublishEventReporter.report_distribute_config_failure(release_history, err_msg)
        procedure_logger.info(msg)
    else:
        # 更新 release 的发布时间和发布人
        release.updated_time = now_datetime()
        release.updated_by = release_history.created_by if release_history else "admin"
        release.save()

        # An enable on any data plane activates the stage. A delayed revoke
        # must observe the activation and its success event together.
        if release_history and release_history.source == PublishSourceEnum.GATEWAY_ENABLE.value:
            with transaction.atomic():
                if lock_publish_gateway(gateway_id) is None:
                    logger.info("Gateway deleted before activation, publish_id=%d", publish_id)
                    return False
                stage = release.stage
                stage.status = StageStatusEnum.ACTIVE.value
                stage.save(update_fields=["status", "updated_time"])
                PublishEventReporter.report_distribute_config_success(release_history)
        else:
            PublishEventReporter.report_distribute_config_success(release_history)
        procedure_logger.info("distribute succeeded")
        try:
            OAuth2BuiltinPermissionReconciler().reconcile_gateway(release.gateway)
        except Exception:
            logger.exception(
                "reconcile OAuth2 built-in permissions failed after rolling update: gateway_id=%s, publish_id=%s",
                release.gateway_id,
                publish_id,
            )

    return is_success


@shared_task(ignore_result=True)
def revoke_release(release_id: int, publish_id: int, data_plane_id: int):
    """删除环境的已发布的资源
    Exact Name: revoke_release_from_data_plane

    while we are doing the revoke, we know we will update the stage status at that time!
    refactor:
    1. why the publish_id is DELETE_PUBLISH_ID, make two separate route
    """
    # Get data_plane - required
    try:
        data_plane = DataPlane.objects.get(id=data_plane_id)
    except DataPlane.DoesNotExist:
        logger.exception("DataPlane(id=%s) not found, revoke_release aborted", data_plane_id)
        return False

    if publish_id == DELETE_PUBLISH_ID:
        release = Release.objects.get(id=release_id)
        distributor = GatewayResourceDistributor(release, data_plane=data_plane)
        is_success, err_msg = distributor.revoke(str(uuid.uuid4()), publish_id=publish_id)
        if not is_success:
            logger.error(err_msg)
        return is_success

    try:
        release_history = ReleaseHistory.objects.get(id=publish_id)
    except ReleaseHistory.DoesNotExist:
        if Release.objects.filter(pk=release_id).exists():
            raise
        logger.info("Release deleted before revoke, publish_id=%d", publish_id)
        return False

    # Never hold database locks while polling a previous publication.
    wait_another_release_done(release_history, data_plane_id)
    with transaction.atomic():
        # Deletion takes the exclusive gateway lock before its final etcd cleanup.
        # Keep the revoke ordered with that cleanup, including both event writes.
        gateway = lock_publish_gateway(release_history.gateway_id)
        if gateway is None:
            logger.info("Gateway deleted while waiting to revoke, publish_id=%d", publish_id)
            return False
        release = Release.objects.select_for_update().get(
            id=release_id, gateway_id=gateway.pk, stage_id=release_history.stage_id
        )
        distributor = GatewayResourceDistributor(release, data_plane=data_plane)
        PublishEventReporter.report_create_publish_task_success(release_history)

        procedure_logger = ReleaseProcedureLogger(
            f"revoke_release from data_plane({data_plane.name})",
            logger=logger,
            gateway=release.gateway,
            stage=release.stage,
            publish_id=release_history.pk,
        )
        PublishEventReporter.report_distribute_config_doing(release_history)

        procedure_logger.info("revoke begin")

        is_success, err_msg = distributor.revoke(
            procedure_logger.release_task_id,
            publish_id=release_history.pk,
        )
        if not is_success:
            msg = f"revoke failed: {err_msg}"
            PublishEventReporter.report_distribute_config_failure(release_history, err_msg)
            procedure_logger.info(msg)
        else:
            PublishEventReporter.report_distribute_config_success(release_history)
            procedure_logger.info("revoke succeeded")

    if is_success:
        # Commit the distribution result first. An error or deadlock saving
        # the stage must fail this task without erasing or repeating the etcd write.
        _deactivate_stage_after_revoke(release_history)
        try:
            OAuth2BuiltinPermissionReconciler().reconcile_gateway(release.gateway)
        except Exception:
            logger.exception(
                "reconcile OAuth2 built-in permissions failed after revoke: gateway_id=%s, publish_id=%s",
                release.gateway_id,
                publish_id,
            )

    return is_success


@transaction.atomic
def _deactivate_stage_after_revoke(history: ReleaseHistory) -> None:
    """One successful data plane suffices, unless a newer activation won the commit gap."""
    if lock_publish_gateway(history.gateway_id) is None:
        return
    stage = Stage.objects.select_for_update().filter(gateway_id=history.gateway_id, pk=history.stage_id).first()
    if stage is None:
        return
    if PublishEvent.objects.filter(
        Q(publish__source=PublishSourceEnum.VERSION_PUBLISH.value, name=PublishEventEnum.LOAD_CONFIGURATION.value)
        | Q(
            publish__source=PublishSourceEnum.GATEWAY_ENABLE.value,
            name=PublishEventEnum.DISTRIBUTE_CONFIGURATION.value,
        ),
        stage_id=history.stage_id,
        publish_id__gt=history.pk,
        status=PublishEventStatusEnum.SUCCESS.value,
    ).exists():
        logger.info("Skip superseded revoke, publish_id=%d", history.pk)
        return
    stage.status = StageStatusEnum.INACTIVE.value
    stage.save(update_fields=["status", "updated_time"])


def wait_another_release_done(release_history: ReleaseHistory, data_plane_id: int):
    """等待上一个最近的发布任务执行完成，避免并发发布导致 operator 事件收敛丢失"""

    other_latest_release = (
        ReleaseHistory.objects.filter(
            gateway_id=release_history.gateway_id,
            stage_id=release_history.stage_id,
            id__lt=release_history.id,
            data_plane_id=data_plane_id,
        )
        .order_by("-created_time")
        .first()
    )

    if other_latest_release is None:
        return

    current_created = release_history.created_time
    previous_created = other_latest_release.created_time
    if current_created is not None and previous_created is not None:
        release_interval = (current_created - previous_created).total_seconds()
        if release_interval >= RELEASE_GATEWAY_INTERVAL_SECOND:
            return

    # Legacy rows can lack a timestamp. Wait when the interval cannot be established.

    wait_release_done(
        other_latest_release.id,
        timeout=10 * RELEASE_GATEWAY_INTERVAL_SECOND,
    )
