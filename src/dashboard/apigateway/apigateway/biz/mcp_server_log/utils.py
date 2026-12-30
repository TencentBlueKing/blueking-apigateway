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
import re
from typing import Dict, List, Optional

# latency 字符串(如 "37.36ms", "1.2s", "500µs") 转换为毫秒
_LATENCY_PATTERN = re.compile(r"^([\d.]+)(µs|us|ms|s|m|h)$")

_UNIT_TO_MS = {
    "µs": 0.001,
    "us": 0.001,
    "ms": 1.0,
    "s": 1000.0,
    "m": 60_000.0,
    "h": 3_600_000.0,
}


def parse_http_status(value: object) -> Optional[int]:
    """解析整数或数字字符串形式的 HTTP 状态码"""
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        value = int(value)
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def normalize_log_status(status_value: object) -> str:
    """将日志 status 统一为 success / failed"""
    code = parse_http_status(status_value)
    if code is not None:
        return "success" if 200 <= code < 400 else "failed"
    return status_value if isinstance(status_value, str) else ""


def parse_latency_ms(latency_str: str) -> Optional[float]:
    """将 Go 的 duration 字符串转换为毫秒数值

    支持格式: "37.36ms", "1.2s", "500µs", "100us", "2m", "1h"
    """
    if not latency_str:
        return None
    m = _LATENCY_PATTERN.match(latency_str.strip())
    if not m:
        return None
    value = float(m.group(1))
    unit = m.group(2)
    return round(value * _UNIT_TO_MS.get(unit, 1.0), 3)


def calc_max_end_time(span_list: List[Dict], max_end: float = 0) -> float:
    """递归计算所有 span 的最大结束时间

    结束时间 = start_offset_ms + latency_ms
    """
    for span in span_list:
        start = span.get("start_offset_ms", 0) or 0
        latency = span.get("latency_ms", 0) or 0
        end_time = start + latency
        max_end = max(max_end, end_time)
        # 递归计算子 span
        max_end = calc_max_end_time(span.get("children", []), max_end)
    return max_end
