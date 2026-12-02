# -*- coding: utf-8 -*-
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
import runpy

import pytest

from apigateway.conf import default

pytestmark = pytest.mark.no_meta_schema


@pytest.mark.parametrize("env_value, expected", [(None, False), ("false", False), ("true", True)])
def test_bk_aidev_mcp_apply_records_compat_settings(monkeypatch, env_value, expected):
    if env_value is None:
        monkeypatch.delenv("ENABLE_BK_AIDEV_MCP_APPLY_RECORDS_COMPAT", raising=False)
    else:
        monkeypatch.setenv("ENABLE_BK_AIDEV_MCP_APPLY_RECORDS_COMPAT", env_value)

    config = runpy.run_path(default.__file__)

    assert config["ENABLE_BK_AIDEV_MCP_APPLY_RECORDS_COMPAT"] is expected
