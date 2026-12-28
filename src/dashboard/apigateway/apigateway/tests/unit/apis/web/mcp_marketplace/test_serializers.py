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

import pytest

from apigateway.apis.web.mcp_marketplace.serializers import (
    MCPMarketplaceStageListInputSLZ,
    MCPServerListInputSLZ,
    MCPServerStageOutputSLZ,
)


class TestMCPServerListInputSLZ:
    @pytest.mark.parametrize(
        "raw_stage_names, expected",
        [
            ("", []),
            ("prod", ["prod"]),
            ("prod,stag", ["prod", "stag"]),
            (" prod , , stag , prod , ", ["prod", "stag"]),
        ],
    )
    def test_validate_stage_names(self, raw_stage_names, expected):
        slz = MCPServerListInputSLZ(data={"stage_names": raw_stage_names})
        assert slz.is_valid(), slz.errors
        assert slz.validated_data["stage_names"] == expected

    def test_stage_names_optional(self):
        slz = MCPServerListInputSLZ(data={})
        assert slz.is_valid(), slz.errors
        assert "stage_names" not in slz.validated_data


class TestMCPMarketplaceStageSerializers:
    def test_stage_list_input_slz(self):
        slz = MCPMarketplaceStageListInputSLZ(data={"keyword": "AIDEV", "categories": " Official , DevOps , "})
        assert slz.is_valid(), slz.errors
        assert slz.validated_data == {"keyword": "AIDEV", "categories": ["Official", "DevOps"]}

    def test_stage_output_slz(self):
        slz = MCPServerStageOutputSLZ({"name": "prod", "mcp_server_count": 3})
        assert slz.data == {"name": "prod", "mcp_server_count": 3}
