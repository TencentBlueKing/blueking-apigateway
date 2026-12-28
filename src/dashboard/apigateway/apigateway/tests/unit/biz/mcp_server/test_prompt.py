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

from apigateway.biz.mcp_server import MCPServerPromptHandler


class TestMCPServerPromptHandler:
    """测试 MCPServerPromptHandler（供异步任务调用的方法）"""

    # ========== fetch_remote_prompts_by_ids 测试 ==========

    def test_fetch_remote_prompts_by_ids(self):
        mock_prompts = [
            {"id": 1, "name": "Prompt 1"},
            {"id": 2, "name": "Prompt 2"},
        ]

        with patch("apigateway.components.bkaidev.fetch_prompts_by_ids", return_value=mock_prompts) as mock_fetch:
            result = MCPServerPromptHandler.fetch_remote_prompts_by_ids(prompt_ids=[1, 2])

            mock_fetch.assert_called_once_with(prompt_ids=[1, 2])
            assert result == mock_prompts

    def test_fetch_remote_prompts_by_ids_empty(self):
        with patch("apigateway.components.bkaidev.fetch_prompts_by_ids", return_value=[]) as mock_fetch:
            result = MCPServerPromptHandler.fetch_remote_prompts_by_ids(prompt_ids=[1])

            mock_fetch.assert_called_once_with(prompt_ids=[1])
            assert result == []

    # ========== fetch_remote_prompts_updated_time 测试 ==========

    def test_fetch_remote_prompts_updated_time(self):
        mock_result = {
            1: "2025-12-15T10:00:00Z",
            2: "2025-12-14T15:30:00Z",
        }

        with patch("apigateway.components.bkaidev.fetch_prompts_updated_time", return_value=mock_result) as mock_fetch:
            result = MCPServerPromptHandler.fetch_remote_prompts_updated_time(prompt_ids=[1, 2])

            mock_fetch.assert_called_once_with(prompt_ids=[1, 2])
            assert result == mock_result

    # ========== get_all_mcp_servers_with_prompts 测试 ==========

    # ========== update_prompts_content 测试 ==========
