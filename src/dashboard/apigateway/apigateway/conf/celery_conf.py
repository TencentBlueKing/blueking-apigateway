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
from celery.schedules import crontab

from apigateway.common.env import Env
from apigateway.conf.esb import is_esb_enabled

# celery configuration
CELERY_TIMEZONE = "Asia/Shanghai"
CELERY_ENABLE_UTC = True
CELERY_TASK_IGNORE_RESULT = True
# celery 复用 django 日志配置
# - https://docs.celeryq.dev/en/v4.3.0/userguide/configuration.html#std:setting-worker_hijack_root_logger
CELERY_WORKER_HIJACK_ROOT_LOGGER = False

CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"

CELERY_IMPORTS = [
    "apigateway.apps.monitor.tasks",
    "apigateway.apps.metrics.tasks",
    "apigateway.apps.permission.tasks",
    "apigateway.apps.gateway.tasks",
    "apigateway.apps.rbac.tasks",
    "apigateway.apps.mcp_server.tasks",
    "apigateway.controller.tasks",
]

if is_esb_enabled(Env()):
    CELERY_IMPORTS.append("apigateway.apps.esb.component.tasks")

CELERY_BEAT_SCHEDULE = {
    # "add-every-minute": {
    #     "task": "apigateway.apps.monitor.tasks.add",
    #     "schedule": crontab(),
    # },
    "delete_old_publish_events": {
        "task": "apigateway.controller.tasks.clean_task.delete_old_publish_events",
        "schedule": crontab(day_of_week="*", hour=1, minute=0),
        # Publish events still determine historical status and duration.
        # Revisit cleanup after release results are stored independently of events.
        "enabled": False,
    },
    "apigateway.apps.permission.tasks.alert_app_permission_expiring_soon": {
        "task": "apigateway.apps.permission.tasks.alert_app_permission_expiring_soon",
        "schedule": crontab(minute=30, hour=14),
    },
    "delete_old_resource_version_records": {
        "task": "apigateway.controller.tasks.clean_task.delete_old_resource_doc_version_records",
        "schedule": crontab(day_of_week="*", hour=1, minute=5),
    },
    "apigateway.controller.tasks.clean_task.delete_old_debug_history": {
        "task": "apigateway.controller.tasks.clean_task.delete_old_debug_history",
        "schedule": crontab(day_of_week="*", hour=1, minute=10),
    },
    "apigateway.controller.tasks.clean_task.delete_old_alarm_records": {
        "task": "apigateway.controller.tasks.clean_task.delete_old_alarm_records",
        "schedule": crontab(day_of_week="*", hour=1, minute=15),
    },
    "apigateway.controller.tasks.clean_task.delete_legacy_resource_version": {
        "task": "apigateway.controller.tasks.clean_task.delete_legacy_resource_version",
        "schedule": crontab(day_of_week="*", hour=1, minute=20),
    },
    "apigateway.controller.tasks.clean_task.delete_old_stats_records": {
        "task": "apigateway.controller.tasks.clean_task.delete_old_stats_records",
        "schedule": crontab(day_of_week="*", hour=1, minute=25),
    },
    "apigateway.controller.tasks.clean_task.delete_old_app_resource_permission_records": {
        "task": "apigateway.controller.tasks.clean_task.delete_old_app_resource_permission_records",
        "schedule": crontab(day_of_week="*", hour=1, minute=30),
    },
    "apigateway.apps.mcp_server.tasks.sync_mcp_server_prompts": {
        "task": "apigateway.apps.mcp_server.tasks.sync_mcp_server_prompts",
        "schedule": crontab(minute="*/10"),
    },
    "apigateway.apps.mcp_server.tasks.refresh_official_mcp_server_category": {
        "task": "apigateway.apps.mcp_server.tasks.refresh_official_mcp_server_category",
        "schedule": crontab(minute=0),
    },
    "apigateway.apps.rbac.tasks.renew_gateway_member_iam_authorizations": {
        "task": "apigateway.apps.rbac.tasks.renew_gateway_member_iam_authorizations",
        "schedule": crontab(day_of_week="*", hour=2, minute=10),
    },
    "apigateway.apps.permission.tasks.sync_pending_itsm_ticket_status": {
        "task": "apigateway.apps.permission.tasks.sync_pending_itsm_ticket_status",
        "schedule": crontab(day_of_week="*", hour=3, minute=17),
    },
}

CELERY_CHORD_UNLOCK_MAX_RETRIES = 60
CELERY_BROKER_HEARTBEAT = 0
