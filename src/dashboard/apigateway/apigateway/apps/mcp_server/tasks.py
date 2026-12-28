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
import logging
from collections import defaultdict
from contextlib import contextmanager
from typing import Any, Dict, Generator, List, Optional, Set, Tuple

import redis_lock
from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.db.models import Q

from apigateway.apps.mcp_server.constants import (
    ADD_STAGE_MCP_SERVER_PERMISSIONS_BEFORE_RELEASE_UPDATE_TASK_NAME,
    RECONCILE_STAGE_MCP_SERVER_PERMISSIONS_AFTER_RELEASE_TASK_NAME,
)
from apigateway.apps.mcp_server.models import MCPServer
from apigateway.biz.mcp_server import (
    MCPServerCategoryHandler,
    MCPServerHandler,
    MCPServerPromptHandler,
)
from apigateway.core.constants import (
    PublishEventEnum,
    PublishEventStatusEnum,
    PublishSourceEnum,
    ReleaseHistoryStatusEnum,
    StageStatusEnum,
)
from apigateway.core.models import PublishEvent, Release, ReleaseHistory, ResourceVersion, Stage
from apigateway.service.release import lock_publish_gateway, wait_release_ready
from apigateway.utils.exception import LockTimeout
from apigateway.utils.redis_utils import get_default_redis_client, get_redis_lock_name

logger = logging.getLogger(__name__)


@contextmanager
def _stage_mcp_server_permission_sync_lock(stage_id: int) -> Generator[None]:
    lock = redis_lock.Lock(
        get_default_redis_client(),
        get_redis_lock_name(f"bk_apigw:mcp_server_permission_sync:{stage_id}"),
        expire=settings.REDIS_PUBLISH_LOCK_TIMEOUT,
        auto_renewal=True,
        strict=False,
    )
    lock_acquired = lock.acquire(
        blocking=True,
        timeout=settings.REDIS_PUBLISH_LOCK_TIMEOUT,
    )
    if not lock_acquired:
        raise LockTimeout("Timeout while waiting for MCP Server permission sync lock")

    try:
        yield
    finally:
        try:
            lock.release()
        except Exception:
            logger.exception("release mcp server permission sync lock failed, stage_id=%d", stage_id)


def _sync_stage_mcp_server_permissions(
    stage_id: int,
    resource_version: ResourceVersion,
    *,
    delete_stale: bool,
) -> None:
    mcp_server_ids = MCPServer.objects.filter(stage_id=stage_id).values_list("id", flat=True)
    for mcp_server_id in mcp_server_ids:
        try:
            MCPServerHandler.sync_permissions(
                mcp_server_id,
                resource_version=resource_version,
                delete_stale=delete_stale,
            )
        except Exception:
            logger.exception(
                "sync mcp server permissions failed, stage_id=%d, mcp_server_id=%d",
                stage_id,
                mcp_server_id,
            )


@shared_task(name=ADD_STAGE_MCP_SERVER_PERMISSIONS_BEFORE_RELEASE_UPDATE_TASK_NAME, ignore_result=True)
def add_stage_mcp_server_permissions_before_release_update(
    stage_id: int,
    resource_version_id: int,
) -> None:
    """发布数据面成功后、更新 Release 前，补充候选资源版本对应的权限。"""
    try:
        if not MCPServer.objects.filter(stage_id=stage_id).exists():
            return

        with _stage_mcp_server_permission_sync_lock(stage_id):
            resource_version = ResourceVersion.objects.filter(id=resource_version_id).first()
            if resource_version is None:
                logger.warning(
                    "skip adding mcp server permissions because resource version does not exist, "
                    "stage_id=%d, resource_version_id=%d",
                    stage_id,
                    resource_version_id,
                )
                return

            _sync_stage_mcp_server_permissions(stage_id, resource_version, delete_stale=False)
    except Exception:
        logger.exception("add stage mcp server permissions failed, stage_id=%d", stage_id)


@shared_task(name=RECONCILE_STAGE_MCP_SERVER_PERMISSIONS_AFTER_RELEASE_TASK_NAME, ignore_result=True)
def reconcile_stage_mcp_server_permissions_after_release(
    stage_id: int,
    expected_resource_version_id: int,
    expected_release_history_id: int,
) -> None:
    """发布成功后，将环境下所有 MCP Server 权限收敛到当前发布版本。"""
    try:
        if not MCPServer.objects.filter(stage_id=stage_id).exists():
            return

        with _stage_mcp_server_permission_sync_lock(stage_id):
            release = Release.objects.filter(stage_id=stage_id).select_related("resource_version").first()
            current_resource_version_id = release.resource_version_id if release else None
            if release is None or current_resource_version_id != expected_resource_version_id:
                logger.info(
                    "skip stale mcp server permission reconciliation, stage_id=%d, "
                    "expected_resource_version_id=%d, current_resource_version_id=%s",
                    stage_id,
                    expected_resource_version_id,
                    current_resource_version_id,
                )
                return

            newer_release_history_ids = list(
                ReleaseHistory.objects.filter(stage_id=stage_id, id__gt=expected_release_history_id)
                .exclude(resource_version_id=expected_resource_version_id)
                .values_list("id", flat=True)
            )
            latest_publish_event_map = PublishEvent.objects.get_release_history_id_to_latest_publish_event_map(
                newer_release_history_ids
            )
            newer_non_failed_release_exists = any(
                publish_event is None
                or publish_event.get_release_history_status() != ReleaseHistoryStatusEnum.FAILURE.value
                for publish_event in (
                    latest_publish_event_map.get(release_history_id)
                    for release_history_id in newer_release_history_ids
                )
            )
            if newer_non_failed_release_exists:
                logger.info(
                    "skip stale mcp server permission reconciliation because a newer publish has started, "
                    "stage_id=%d, expected_release_history_id=%d",
                    stage_id,
                    expected_release_history_id,
                )
                return

            _sync_stage_mcp_server_permissions(stage_id, release.resource_version, delete_stale=True)
    except Exception:
        logger.exception("reconcile stage mcp server permissions failed, stage_id=%d", stage_id)


def _collect_prompt_ids(
    mcp_servers_with_prompts: List[Tuple[int, List[Dict[str, Any]]]],
) -> Dict[int, List[Tuple[int, Dict[str, Any], int]]]:
    """
    收集所有 prompt_ids 及其对应的 mcp_server 信息

    Returns:
        Dict: prompt_id -> [(mcp_server_id, prompt_data, index), ...]
    """
    prompt_id_to_mcp_servers: Dict[int, List[Tuple[int, Dict[str, Any], int]]] = defaultdict(list)

    for mcp_server_id, prompts in mcp_servers_with_prompts:
        for idx, prompt in enumerate(prompts):
            prompt_id = prompt.get("id")
            if prompt_id:
                prompt_id_to_mcp_servers[prompt_id].append((mcp_server_id, prompt, idx))

    return prompt_id_to_mcp_servers


def _find_prompts_need_update(
    prompt_id_to_mcp_servers: Dict[int, List[Tuple[int, Dict[str, Any], int]]],
    remote_updated_times: Dict[int, str],
) -> Set[int]:
    """
    比对更新时间，找出需要更新的 prompt_ids
    """
    need_update_prompt_ids: Set[int] = set()

    for prompt_id, mcp_server_infos in prompt_id_to_mcp_servers.items():
        remote_updated_time = remote_updated_times.get(prompt_id)
        if not remote_updated_time:
            # 远程不存在该 prompt，跳过
            continue

        # 检查本地存储的更新时间是否与远程一致
        for _mcp_server_id, prompt_data, _idx in mcp_server_infos:
            local_updated_time = prompt_data.get("updated_time", "")
            if local_updated_time != remote_updated_time:
                need_update_prompt_ids.add(prompt_id)
                break

    return need_update_prompt_ids


def _build_mcp_server_prompts_to_update(
    mcp_servers_with_prompts: List[Tuple[int, List[Dict[str, Any]]]],
    updated_prompts_map: Dict[int, Dict[str, Any]],
) -> Dict[int, List[Dict[str, Any]]]:
    """
    构建需要更新的 mcp_server prompts 数据
    """
    mcp_server_prompts_to_update: Dict[int, List[Dict[str, Any]]] = {}

    for mcp_server_id, prompts in mcp_servers_with_prompts:
        updated = False
        new_prompts = []

        for prompt in prompts:
            prompt_id = prompt.get("id")
            if prompt_id and prompt_id in updated_prompts_map:
                # 使用远程的最新数据
                new_prompts.append(updated_prompts_map[prompt_id])
                updated = True
            else:
                # 保持原有数据
                new_prompts.append(prompt)

        if updated:
            mcp_server_prompts_to_update[mcp_server_id] = new_prompts

    return mcp_server_prompts_to_update


def _batch_update_mcp_server_prompts(mcp_server_prompts_to_update: Dict[int, List[Dict[str, Any]]]) -> int:
    """
    批量更新 MCPServer 的 prompts 数据

    Returns:
        int: 成功更新的 MCPServer 数量
    """
    update_count = 0
    for mcp_server_id, new_prompts in mcp_server_prompts_to_update.items():
        try:
            MCPServerPromptHandler.update_prompts_content(mcp_server_id, new_prompts)
            update_count += 1
            logger.info("Updated prompts for mcp_server_id=%d", mcp_server_id)
        except Exception:
            logger.exception("Failed to update prompts for mcp_server_id=%d", mcp_server_id)

    return update_count


def _fetch_remote_updated_times(all_prompt_ids: List[int]) -> Optional[Dict[int, str]]:
    """
    从第三方平台获取 prompts 的更新时间
    """
    try:
        return MCPServerPromptHandler.fetch_remote_prompts_updated_time(all_prompt_ids)
    except Exception:
        logger.exception("Failed to fetch remote prompts updated time")
        return None


def _fetch_updated_prompts(need_update_prompt_ids: Set[int]) -> Optional[Dict[int, Dict[str, Any]]]:
    """
    从第三方平台获取需要更新的 prompts 完整数据

    Returns:
        Dict: prompt_id -> prompt_data 的映射，失败返回 None
    """
    try:
        updated_prompts = MCPServerPromptHandler.fetch_remote_prompts_by_ids(list(need_update_prompt_ids))
    except Exception:
        logger.exception("Failed to fetch remote prompts by ids")
        return None

    if not updated_prompts:
        return {}

    result: Dict[int, Dict[str, Any]] = {}
    for prompt in updated_prompts:
        if not isinstance(prompt, dict):
            logger.warning("Skip invalid prompt payload item, expected dict, got type=%s", type(prompt).__name__)
            continue

        prompt_id = prompt.get("id")
        if not prompt_id:
            logger.warning("Skip invalid prompt payload item without id")
            continue

        result[prompt_id] = prompt

    return result


@shared_task(name="apigateway.apps.mcp_server.tasks.sync_mcp_server_prompts", ignore_result=True)
def sync_mcp_server_prompts():
    """
    同步所有 MCPServer 绑定的 prompts 数据

    工作流程：
    1. 查出所有配置了 prompts 的 MCPServer
    2. 按 MCPServer 维度遍历，收集所有 prompt_ids
    3. 批量从第三方平台获取 prompts 的更新时间
    4. 比对更新时间，找出需要更新的 prompt_ids
    5. 批量从第三方平台获取需要更新的 prompts 完整数据
    6. 更新本地存储的 prompts 数据
    """
    logger.info("Starting sync_mcp_server_prompts task")

    # 1. 获取所有配置了 prompts 的 MCPServer
    mcp_servers_with_prompts = MCPServerPromptHandler.get_all_mcp_servers_with_prompts()
    if not mcp_servers_with_prompts:
        logger.info("No MCPServer with prompts found, skip sync")
        return

    logger.info("Found %d MCPServers with prompts", len(mcp_servers_with_prompts))

    # 2. 收集所有 prompt_ids
    prompt_id_to_mcp_servers = _collect_prompt_ids(mcp_servers_with_prompts)
    all_prompt_ids = list(prompt_id_to_mcp_servers.keys())
    if not all_prompt_ids:
        logger.info("No prompt_ids found, skip sync")
        return

    logger.info("Found %d unique prompt_ids to check", len(all_prompt_ids))

    # 3. 批量从第三方平台获取 prompts 的更新时间
    remote_updated_times = _fetch_remote_updated_times(all_prompt_ids)
    if not remote_updated_times:
        logger.info("No remote updated times returned, skip sync")
        return

    # 4. 比对更新时间，找出需要更新的 prompt_ids
    need_update_prompt_ids = _find_prompts_need_update(prompt_id_to_mcp_servers, remote_updated_times)
    if not need_update_prompt_ids:
        logger.info("All prompts are up to date, skip sync")
        return

    logger.info("Found %d prompts need to update", len(need_update_prompt_ids))

    # 5. 批量从第三方平台获取需要更新的 prompts 完整数据
    updated_prompts_map = _fetch_updated_prompts(need_update_prompt_ids)
    if not updated_prompts_map:
        logger.info("No updated prompts data returned, skip sync")
        return

    # 6. 更新本地存储的 prompts 数据
    mcp_server_prompts_to_update = _build_mcp_server_prompts_to_update(mcp_servers_with_prompts, updated_prompts_map)
    update_count = _batch_update_mcp_server_prompts(mcp_server_prompts_to_update)

    logger.info("sync_mcp_server_prompts task completed, updated %d MCPServers", update_count)


@shared_task(
    name="apigateway.apps.mcp_server.tasks.sync_mcp_server_after_release",
    ignore_result=True,
    store_errors_even_if_ignored=True,
)
def sync_mcp_server_after_release(
    gateway_id: int,
    gateway_name: str,
    stage_id: int,
    stage_name: str,
    release_history_id: int,
    mcp_servers_data: List[Dict[str, Any]],
    username: str = "",
    comment: Optional[str] = None,
) -> None:
    """Wait for the requested release and save only if it is still current."""
    disable_sources = (PublishSourceEnum.STAGE_DISABLE.value, PublishSourceEnum.GATEWAY_DISABLE.value)
    if ReleaseHistory.objects.filter(
        id=release_history_id, gateway_id=gateway_id, stage_id=stage_id, source__in=disable_sources
    ).exists():
        logger.info("skip MCP sync for disable publish, release_history_id=%d", release_history_id)
        return

    logger.info(
        "sync_mcp_server_after_release: waiting for release, gateway_id=%d, stage_id=%d, release_history_id=%d",
        gateway_id,
        stage_id,
        release_history_id,
    )

    final_status = wait_release_ready(release_history_id)

    with transaction.atomic():
        # Take the same locks as the release callback before inspecting the version and events.
        gateway = lock_publish_gateway(gateway_id)
        if gateway is None or not gateway.is_active or gateway.name != gateway_name:
            logger.info("skip MCP sync for unavailable gateway, release_history_id=%d", release_history_id)
            return
        release = Release.objects.select_for_update().filter(gateway_id=gateway_id, stage_id=stage_id).first()
        # Lock the event FK target before checking for a superseding publish.
        stage_active = (
            Stage.objects.select_for_update()
            .filter(id=stage_id, gateway_id=gateway_id, name=stage_name, status=StageStatusEnum.ACTIVE.value)
            .exists()
        )
        publish = ReleaseHistory.objects.filter(
            id=release_history_id, gateway_id=gateway_id, stage_id=stage_id
        ).first()
        if publish is None:
            logger.info("skip MCP sync for unavailable publish, release_history_id=%d", release_history_id)
            return
        if release is None:
            raise Release.DoesNotExist(f"Missing Release for MCP sync, release_history_id={release_history_id}")

        if (
            PublishEvent.objects.filter(
                gateway_id=gateway_id,
                stage_id=stage_id,
                publish_id__gt=publish.id,
                status=PublishEventStatusEnum.SUCCESS.value,
            )
            .filter(
                (
                    Q(
                        name=PublishEventEnum.LOAD_CONFIGURATION.value,
                        publish__source=PublishSourceEnum.VERSION_PUBLISH.value,
                    )
                    & ~Q(publish__resource_version_id=publish.resource_version_id)
                )
                | Q(
                    name=PublishEventEnum.DISTRIBUTE_CONFIGURATION.value,
                    publish__source__in=disable_sources,
                )
            )
            .exists()
        ):
            logger.info("skip MCP sync for superseded release, release_history_id=%d", release_history_id)
            return

        if final_status != ReleaseHistoryStatusEnum.SUCCESS.value:
            event = PublishEvent.objects.get_release_history_id_to_latest_publish_event_map([publish.id]).get(
                publish.id
            )
            if event is not None and event.status == PublishEventStatusEnum.FAILURE.value:
                logger.info("skip MCP sync for failed publish, release_history_id=%d", release_history_id)
                return

            raise RuntimeError(f"MCP sync release did not become ready, release_history_id={release_history_id}")

        # Recheck the projection after waiting. The locks keep it stable during the write.
        if release.resource_version_id != publish.resource_version_id or not stage_active:
            logger.info("skip MCP sync for changed release or stage, release_history_id=%d", release_history_id)
            return

        results = MCPServerHandler.save_mcp_servers(
            gateway_id=gateway_id,
            gateway_name=gateway_name,
            stage_id=stage_id,
            stage_name=stage_name,
            mcp_servers_data=mcp_servers_data,
            username=username or settings.GATEWAY_DEFAULT_CREATOR,
            comment=comment,
        )

    logger.info("Synced %d MCP servers, release_history_id=%d", len(results), release_history_id)


@shared_task(name="apigateway.apps.mcp_server.tasks.refresh_official_mcp_server_category", ignore_result=True)
def refresh_official_mcp_server_category() -> None:
    """定时给官方网关下的 MCP Server 补齐「官方」分类，只补不删。"""
    added = MCPServerCategoryHandler.refresh_official_category()
    if added:
        logger.info("refresh_official_mcp_server_category completed, added=%d", added)
