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
import yaml

from apigateway.biz.skill.uploader import (
    check_declaration_yaml,
)
from apigateway.tests.utils.skill import (
    gateway_skill_data,
)


@pytest.fixture
def data(job_plan_data):
    return gateway_skill_data(job_plan_data)


def _dump(data) -> str:
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def _break_fields(data) -> dict:
    data["version"] = "1.0"
    data["orchestration"]["steps"][0]["if"] = True
    data["orchestration"]["steps"][1]["uses"] = "jobv3-cloud-get_job_instance_status"
    return data


class TestCheckDeclarationYaml:
    def test_ok(self, data):
        assert check_declaration_yaml(_dump(data)) == []

    def test_all_field_errors(self, data):
        errors = check_declaration_yaml(_dump(_break_fields(data)))

        assert [(item.file, item.field) for item in errors] == [
            ("declaration.yaml", "version"),
            ("declaration.yaml", "orchestration.steps[0].if"),
            ("declaration.yaml", "orchestration.steps[1].uses"),
        ]
        assert errors[0].message.endswith("：1.0")
        assert errors[2].message.endswith("：jobv3-cloud-get_job_instance_status")

    @pytest.mark.parametrize(
        "text, message",
        [
            ("name: a\n  b: [1\n", "line 2, column 4"),
            ("a: &x 1\nb: *x\n", "锚点和别名"),
            ("- 1\n", "声明应为键值对"),
        ],
    )
    def test_yaml_error(self, text, message):
        errors = check_declaration_yaml(text)

        assert len(errors) == 1
        assert (errors[0].file, errors[0].field) == ("declaration.yaml", None)
        assert message in errors[0].message
