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

import subprocess
import sys

import pytest
from celery import Celery, current_app
from django.conf import settings
from django_celery_beat.models import PeriodicTask
from django_celery_beat.schedulers import DatabaseScheduler, ModelEntry


@pytest.mark.no_meta_schema
def test_permission_cleanup_registration_on_app_startup():
    # A fresh process must discover the task without a test importing its module.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import django
from celery.schedules import crontab

django.setup()
from apigateway.apigateway.celery import app

app.loader.import_default_modules()
app.finalize()
legacy_name = "apigateway.controller.tasks.clean_task.delete_old_app_resource_permission_records"
new_name = "apigateway.apps.permission.tasks.delete_old_app_resource_permission_records"
task = app.tasks[legacy_name]
assert task.run.__module__ == "apigateway.apps.permission.tasks"
assert task.name == legacy_name
assert task.ignore_result is True
assert new_name not in app.tasks
assert [name for name in app.tasks if name.endswith(".delete_old_app_resource_permission_records")] == [legacy_name]
assert "apigateway.apps.permission.tasks" in app.conf.imports
entries = {key: value for key, value in app.conf.beat_schedule.items() if value["task"] in (legacy_name, new_name)}
assert entries == {legacy_name: {"task": legacy_name, "schedule": crontab(day_of_week="*", hour=1, minute=30)}}
assert app.conf.timezone == "Asia/Shanghai"
assert app.conf.task_ignore_result is True
""",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.django_db
@pytest.mark.parametrize("existing_task", [False, True])
def test_permission_cleanup_keeps_one_beat_entry_on_scheduler_startup(existing_task):
    task_name = "apigateway.controller.tasks.clean_task.delete_old_app_resource_permission_records"
    task_config = settings.CELERY_BEAT_SCHEDULE[task_name]
    original_app = current_app._get_current_object()
    with Celery("test_permission_cleanup", set_as_current=False) as app:
        app.conf.update(
            beat_schedule={task_name: task_config},
            timezone=settings.CELERY_TIMEZONE,
            result_expires=None,
        )
        if existing_task:
            ModelEntry.from_entry(task_name, app=app, **task_config)
        previous_id = PeriodicTask.objects.filter(name=task_name).values_list("id", flat=True).first()

        for _ in range(2):
            scheduler = DatabaseScheduler(app=app)
            try:
                assert scheduler.schedule[task_name].task == task_name
                entry = PeriodicTask.objects.get(name=task_name)
                assert entry.task == task_name
                assert entry.enabled
                assert entry.crontab.hour == "1"
                assert entry.crontab.minute == "30"
                assert str(entry.crontab.timezone) == settings.CELERY_TIMEZONE
                assert PeriodicTask.objects.filter(task=task_name).count() == 1
                if previous_id is not None:
                    assert entry.id == previous_id
                previous_id = entry.id
            finally:
                scheduler.close()

    assert current_app._get_current_object() is original_app


@pytest.mark.django_db
@pytest.mark.parametrize("existing_task", [False, True])
def test_publish_event_cleanup_is_disabled_on_scheduler_startup(existing_task):
    task_name = "delete_old_publish_events"
    task_config = settings.CELERY_BEAT_SCHEDULE[task_name]
    original_app = current_app._get_current_object()
    with Celery("test_publish_event_cleanup", set_as_current=False) as app:
        app.conf.update(
            beat_schedule={task_name: task_config},
            timezone=settings.CELERY_TIMEZONE,
            result_expires=None,
        )
        if existing_task:
            ModelEntry.from_entry(task_name, app=app, **{**task_config, "enabled": True})

        for _ in range(2):
            scheduler = DatabaseScheduler(app=app)
            try:
                assert not PeriodicTask.objects.get(name=task_name).enabled
                assert task_name not in scheduler.schedule
            finally:
                scheduler.close()

    assert current_app._get_current_object() is original_app
