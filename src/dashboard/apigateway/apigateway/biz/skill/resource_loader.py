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
"""从目标环境当前发布的版本读取资源，组装 Skill 校验和渲染用的 SkillResource。

发布资源 ReleasedResourceData 转成 ResourceMeta，参数和响应取该版本的 OpenAPI schema，组装规则见 generator/resource.py。
网关或环境未启用、环境未发布、资源不存在，同样视为资源不可编排，抛 SkillResourceUnavailableError 并带上具体原因。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Tuple

from django.utils.translation import gettext as _

from apigateway.biz.released_resource import ReleasedResourceData
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, ReleasedResource, Stage
from apigateway.service.resource_version import get_resource_id_to_schema_by_resource_version

from .generator.resource import (
    ResourceMeta,
    ResourceProvider,
    SkillResource,
    SkillResourceUnavailableError,
    build_skill_resource,
)


def to_resource_meta(data: ReleasedResourceData) -> ResourceMeta:
    """发布资源 -> ResourceMeta，字段同名照搬

    例如：ReleasedResourceData(name="get_task", method="GET", is_public=True, ...) -> ResourceMeta(name="get_task", ...)
    """
    return ResourceMeta(
        name=data.name,
        method=data.method,
        path=data.path,
        description=data.description,
        is_public=data.is_public,
        kind=data.kind,
        disabled_stages=list(data.disabled_stages),
        verified_app_required=data.verified_app_required,
        verified_user_required=data.verified_user_required,
        resource_perm_required=data.resource_perm_required,
        oauth2_public_client_enabled=data.oauth2_public_client_enabled,
        oauth2_personal_client_enabled=data.oauth2_personal_client_enabled,
    )


@dataclass
class _StageResources:
    resources: Dict[str, ReleasedResourceData] = field(default_factory=dict)
    schemas: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    # 网关、环境级不可编排的原因，该环境下所有资源共用
    unavailable: str = ""


class ReleasedResourceProvider(ResourceProvider):
    """同一网关、环境只查一次数据库，结果缓存在实例内，实例的生命周期是一次注入或一次上传"""

    def __init__(self):
        self._stages: Dict[Tuple[str, str], _StageResources] = {}

    def get_resource(self, gateway: str, stage: str, resource: str) -> SkillResource:
        """从环境当前发布的版本取资源；网关、环境不可用，资源不在版本里或是 AI 资源时抛 SkillResourceUnavailableError

        例如：bk-sops 的 prod 已发布且版本里有标准资源 get_task_status -> SkillResource；
        prod 未发布 -> SkillResourceUnavailableError("环境 prod 未发布")
        """
        stage_resources = self._get_stage_resources(gateway, stage)
        if stage_resources.unavailable:
            raise SkillResourceUnavailableError(stage_resources.unavailable)
        data = stage_resources.resources.get(resource)
        if data is None:
            raise SkillResourceUnavailableError(_("当前发布版本中没有资源 {resource}").format(resource=resource))
        return build_skill_resource(gateway, stage, to_resource_meta(data), stage_resources.schemas.get(data.id) or {})

    def _get_stage_resources(self, gateway_name: str, stage_name: str) -> _StageResources:
        """按 (网关, 环境) 缓存 _load_stage_resources 的结果，同一实例内同一环境只查一次库"""
        key = (gateway_name, stage_name)
        if key not in self._stages:
            self._stages[key] = self._load_stage_resources(gateway_name, stage_name)
        return self._stages[key]

    def _load_stage_resources(self, gateway_name: str, stage_name: str) -> _StageResources:
        """查库读取环境当前发布版本的全部资源和 OpenAPI schema；网关、环境不可用时只记 unavailable 原因

        例如：网关存在且启用、环境 prod 已发布 -> resources 按资源名索引，schemas 按资源 ID 索引；
        网关未启用 -> unavailable 为「网关 bk-sops 未启用」，resources 为空
        """
        gateway = Gateway.objects.filter(name=gateway_name).first()
        if not gateway:
            return _StageResources(unavailable=_("网关 {gateway} 不存在").format(gateway=gateway_name))
        if gateway.status != GatewayStatusEnum.ACTIVE.value:
            return _StageResources(unavailable=_("网关 {gateway} 未启用").format(gateway=gateway_name))
        stage = Stage.objects.filter(gateway=gateway, name=stage_name).first()
        if not stage:
            return _StageResources(unavailable=_("环境 {stage} 不存在").format(stage=stage_name))
        if stage.status != StageStatusEnum.ACTIVE.value:
            return _StageResources(unavailable=_("环境 {stage} 未启用").format(stage=stage_name))
        resource_version_id = Release.objects.get_released_resource_version_id(gateway.id, stage_name)
        if not resource_version_id:
            return _StageResources(unavailable=_("环境 {stage} 未发布").format(stage=stage_name))

        released_resources = ReleasedResource.objects.filter(gateway=gateway, resource_version_id=resource_version_id)
        return _StageResources(
            resources={item.resource_name: ReleasedResourceData.from_data(item.data) for item in released_resources},
            schemas=get_resource_id_to_schema_by_resource_version(resource_version_id),
        )
