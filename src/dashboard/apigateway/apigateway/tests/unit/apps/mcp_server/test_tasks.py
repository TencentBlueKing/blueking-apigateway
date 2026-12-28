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
from unittest.mock import patch

from celery.schedules import crontab

from apigateway.apps.mcp_server.tasks import (
    _fetch_updated_prompts,
)
from apigateway.conf.celery_conf import CELERY_BEAT_SCHEDULE


class TestFetchUpdatedPrompts:
    def test_skip_invalid_payload_items(self, caplog):
        with (
            patch(
                "apigateway.apps.mcp_server.tasks.MCPServerPromptHandler.fetch_remote_prompts_by_ids",
                return_value=[{"id": 1, "name": "ok"}, {"name": "no-id"}, "invalid-item"],
            ),
            caplog.at_level("WARNING"),
        ):
            result = _fetch_updated_prompts({1, 2, 3})

        assert result == {1: {"id": 1, "name": "ok"}}
        assert "without id" in caplog.text
        assert "expected dict" in caplog.text


class TestRefreshOfficialMcpServerCategory:
    def test_hourly_schedule_is_registered(self):
        entry = CELERY_BEAT_SCHEDULE["apigateway.apps.mcp_server.tasks.refresh_official_mcp_server_category"]
        assert entry["task"] == "apigateway.apps.mcp_server.tasks.refresh_official_mcp_server_category"
        assert entry["schedule"] == crontab(minute=0)
