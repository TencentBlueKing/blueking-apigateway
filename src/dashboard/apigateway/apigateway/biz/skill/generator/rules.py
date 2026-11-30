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
"""网关 Skill 上传特有的规则，以及上传时声明和资源交叉校验的 error 文案；网关上传和 Skill Creator 脚本共用。"""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Tuple

from .i18n import gettext as _

if TYPE_CHECKING:
    from .declaration import SkillDeclaration
    from .validator import ValidationResult


def check_gateway_rules(declaration: SkillDeclaration, gateway_name: str) -> List[Tuple[str, str]]:
    """网关 Skill 只能调用当前网关的接口，所有步骤用同一个环境；返回 (字段, error) 列表

    例如：当前网关 demo，步骤用 demo/a@prod、demo/b@prod -> []；
    有一步用 bk-sops/x@prod -> [("orchestration.steps[1].uses", "只能调用当前网关 demo 的接口：bk-sops/x@prod")]；
    一步 prod、一步 test -> [("orchestration.steps", "所有步骤应使用同一个环境：prod, test")]
    """
    errors = []
    for index, step in enumerate(declaration.orchestration.steps):
        if step.gateway != gateway_name:
            errors.append(
                (
                    f"orchestration.steps[{index}].uses",
                    _("只能调用当前网关 {gateway} 的接口：{uses}").format(gateway=gateway_name, uses=step.uses),
                )
            )
    stages = sorted({step.stage for step in declaration.orchestration.steps})
    if len(stages) > 1:
        errors.append(
            ("orchestration.steps", _("所有步骤应使用同一个环境：{stages}").format(stages=", ".join(stages)))
        )
    return errors


def validation_errors(validation: ValidationResult) -> List[str]:
    """声明和资源交叉校验的 error：有资源不可编排时只报这些资源，否则报校验返回的其余 error

    例如：引用的资源未发布 -> ["demo.get_task（环境 prod）不可编排：当前发布版本中没有资源 get_task；
    请先发布该资源或补充请求参数和响应定义"]；全部通过 -> []
    """
    if validation.missing_resources:
        return [
            _("{gateway}.{resource}（环境 {stage}）不可编排：{reason}；请先发布该资源或补充请求参数和响应定义").format(
                gateway=item.gateway, resource=item.resource, stage=item.stage, reason=item.reason
            )
            for item in validation.missing_resources
        ]
    return list(validation.errors)
