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

from apigateway.utils.csv import sanitize_csv_cell


@pytest.mark.no_meta_schema
@pytest.mark.parametrize(
    "value, expected",
    [
        ("=1+1", "'=1+1"),
        ("+1", "'+1"),
        ("-1", "'-1"),
        ("@sample", "'@sample"),
        ("  =1+1", "'  =1+1"),
        ("\t=1+1", "'\t=1+1"),
        ("\r\n+1", "'\r\n+1"),
        ("\n@sample", "'\n@sample"),
        ("\r-1", "'\r-1"),
        ("\t+1", "'\t+1"),
        pytest.param("\nplain", "\nplain", id="plain_control_lf"),
        pytest.param("\rplain", "\rplain", id="plain_control_cr"),
        pytest.param("\tplain", "\tplain", id="plain_control_tab"),
        pytest.param("\r\n<html>普通响应</html>", "\r\n<html>普通响应</html>", id="plain_control_html"),
        pytest.param('\n{"name": "sample"}', '\n{"name": "sample"}', id="plain_control_json"),
        pytest.param("\t", "\t", id="plain_control_tab_only"),
        pytest.param("\r\n", "\r\n", id="plain_control_newline_only"),
        pytest.param("\t \r\n", "\t \r\n", id="plain_control_whitespace"),
        ("＝1+1", "'＝1+1"),
        ('=1+1,";\r\n@sample', "'=1+1,\";\r\n@sample"),
        ('中文,"引号"\r\n下一行', '中文,"引号"\r\n下一行'),
        ("plain =1+1", "plain =1+1"),
        ("", ""),
        (None, None),
        (-42, -42),
        (-1.5, -1.5),
    ],
)
def test_sanitize_csv_cell(value, expected):
    assert sanitize_csv_cell(value) == expected
