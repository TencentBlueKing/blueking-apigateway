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

from apigateway.biz.skill.skill import SkillHandler


class TestParseSkillId:
    @pytest.mark.parametrize(
        "skill_id, expected",
        [
            ("p_job-plan", ("platform", None, "job-plan")),
            ("g_demo_release-check", ("gateway", "demo", "release-check")),
            ("g_demo-1_a", ("gateway", "demo-1", "a")),
            ("x_demo", None),
            ("g_demo", None),
            ("g__name", None),
            ("p_Bad_Name", None),
            ("g_demo_bad_name", None),
            ("", None),
        ],
    )
    def test_parse(self, skill_id, expected):
        assert SkillHandler.parse_skill_id(skill_id) == expected
