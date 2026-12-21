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

方法、路径、说明、认证直接用发布资源 ReleasedResourceData，参数和响应取该版本的 OpenAPI schema；
schema 缺的部分可由声明 orchestration.resources 补写，只补缺、网关已定义的以网关为准。
网关或环境未启用、环境未发布、资源不存在或不可用、合并补写后仍没有同时定义请求参数和响应，
都视为资源不可编排，抛 SkillResourceUnavailableError 并带上具体原因；只缺定义时标明可以在声明里补写。
"""

import copy
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from django.utils.translation import gettext as _

from apigateway.biz.released_resource import ReleasedResourceData
from apigateway.core.constants import HTTP_METHOD_ANY, GatewayStatusEnum, ResourceKindEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, ReleasedResource, Stage
from apigateway.service.resource_version import get_resource_id_to_schema_by_resource_version, has_openapi_schema

from .refs import norm_path
from .schema_converter import (
    ResourceParam,
    ResponseField,
    SchemaType,
    convert_schema_params,
    convert_schema_responses,
    get_file_response,
    get_response_schema,
    has_non_json_body,
    has_non_json_response,
)


class SkillResourceUnavailableError(Exception):
    """资源不可编排，消息是具体原因。supplementable 为 True 表示资源可用、只缺请求参数或响应定义，
    可以在声明 orchestration.resources 里补写；未发布、未启用、已禁用、不是普通资源等原因补写解决不了"""

    def __init__(self, reason: str, supplementable: bool = False):
        super().__init__(reason)
        self.supplementable = supplementable


@dataclass
class SkillResource:
    """一个可编排资源：发布数据原样保留，参数和响应由 OpenAPI schema 转换得到。"""

    gateway: str
    stage: str
    data: ReleasedResourceData
    params: List[ResourceParam] = field(default_factory=list)
    # requestBody.required：请求体必须发送，与其中属性是否必填无关
    body_required: bool = False
    # 第一个 2xx（无 2xx 时取 default）响应的 schema 原样保留，用于渲染；responses 是它展开的字段路径，只用于查找引用的字段
    response_schema: Dict[str, Any] = field(default_factory=dict)
    responses: List[ResponseField] = field(default_factory=list)
    # 第一个 2xx（无 2xx 时取 default）响应是文件时，原样保留它的 content，用于渲染；这时没有可引用的响应字段
    file_response: Dict[str, Any] = field(default_factory=dict)
    # 由声明补写补上的部分（如「参数 task_id（path）」「响应」），为空表示定义全部来自网关
    supplemented: List[str] = field(default_factory=list)
    # 响应定义来自声明补写，渲染时在说明里标出
    response_supplemented: bool = False
    # 读取资源时发现的非阻断问题（如资源未公开），由校验原样输出
    warnings: List[str] = field(default_factory=list)
    # 资源不能用来生成 Skill 的原因（如请求体不是 JSON）；
    # 由校验作为 error 输出，有值时字段级对照没有依据，跳过
    errors: List[str] = field(default_factory=list)

    @property
    def key(self) -> Tuple[str, str, str]:
        """(gateway, stage, resource)，与 SkillStep.key 对应"""
        return self.gateway, self.stage, self.data.name

    def get_param(self, name: str) -> Optional[ResourceParam]:
        """按名字取资源定义中的参数，没有时返回 None"""
        return next((param for param in self.params if param.name == name), None)

    @property
    def whole_body_param(self) -> Optional[ResourceParam]:
        """整个 JSON 请求体对应的参数（ResourceParam.whole_body）；请求体是有固定属性的对象或没有请求体时为 None"""
        return next((param for param in self.params if param.whole_body), None)

    def has_response_field(self, path: str) -> bool:
        """path 是响应中的字段，或某些字段的对象 / 数组前缀，或数组字段的元素

        例如：响应字段为 data.items[].id、data.tags（array<string>）时
            "data.items[0].id"、"data"、"data.items" -> True
            "data.tags[]" -> True（数组元素）
            "data.name" -> False
        """
        normed = norm_path(path)
        if any(
            item.field == normed or item.field.startswith(normed + ".") or item.field.startswith(normed + "[")
            for item in self.responses
        ):
            return True
        if not normed.endswith("[]"):
            return False
        parent = self.response_type(normed[:-2])
        return parent is not None and parent.is_array

    def response_type(self, path: str) -> Optional[SchemaType]:
        """path 对应响应字段的类型；数组元素取数组的元素类型；没有这一条字段或字段没写类型时为 None

        例如：响应字段 data.tags 为 array<string>、data.extra 没写类型时
            "data.tags" -> array<string>
            "data.tags[0]" -> string
            "data.extra"、"data.name" -> None
        """
        normed = norm_path(path)
        field_type = next((item.type for item in self.responses if item.field == normed), None)
        if field_type is None and normed.endswith("[]"):
            parent = self.response_type(normed[:-2])
            field_type = parent.items if parent is not None and parent.is_array else None
        return field_type


class ResourceProvider(ABC):
    @abstractmethod
    def get_resource(
        self, gateway: str, stage: str, resource: str, supplement: Optional[Dict[str, Any]] = None
    ) -> SkillResource:
        """取一个可编排资源，supplement 为声明对该资源的补写（见 merge_supplement）；
        资源不可编排时抛 SkillResourceUnavailableError，消息是具体原因

        例如：线上实现读当前发布版本；测试里用静态数据实现，见 tests/biz/skill/static_provider.py
        """
        raise NotImplementedError()


def _undefined_definitions(schema: Dict[str, Any], responses: List[ResponseField]) -> List[str]:
    """schema 缺的请求参数定义、响应定义；都有时为空列表。成功响应（第一个 2xx 或回退 default）是文件（见 get_file_response）也算定义了响应

    例如：
        只有 parameters -> ["OpenAPI schema 的响应未定义字段"]
        none_schema 加 JSON 响应字段 -> []
        有 parameters，200 响应只有 application/octet-stream -> []
        有 parameters，200 响应只有 */* -> ["OpenAPI schema 的 2xx 响应只有 */*，无法判断返回 JSON 还是文件"]
    """
    undefined = []
    # 显式声明「无请求参数」（none_schema）也算定义了请求参数
    if not has_openapi_schema(schema):
        undefined.append(_("OpenAPI schema 未定义请求参数"))
    if get_file_response(schema):
        return undefined
    # 有内容、没有 application/json 又不算文件的，只剩只有 */* 一种
    if has_non_json_response(schema):
        undefined.append(_("OpenAPI schema 的 2xx 响应只有 */*，无法判断返回 JSON 还是文件"))
    elif not responses:
        undefined.append(_("OpenAPI schema 的响应未定义字段"))
    return undefined


def _defines_request_body(schema: Dict[str, Any]) -> bool:
    """网关定义了请求体：请求体不是 JSON（如 multipart/form-data），或 JSON 请求体能转出 body 参数。
    没有 content、JSON 对象没有属性都算没定义，Swagger 2.0 导入 in: body 时 schema 为空或只有 type: object 就是这样

    例如：
        JSON 对象有属性、JSON 数组、键不固定的 JSON 映射（additionalProperties）、multipart/form-data -> True
        {"description": ""}、JSON schema 为 {"type": "object"} -> False
    """
    return has_non_json_body(schema) or any(param.location == "body" for param in convert_schema_params(schema))


def _defines_response(schema: Dict[str, Any]) -> bool:
    """网关定义了响应：第一个 2xx（无 2xx 时取 default）有 JSON 响应字段，或是写了 schema 的文件响应（见 get_file_response）。
    导入生成的空占位、只有 */*、非 JSON 又都没写 schema（多半是 content type 写得不准）都算没定义

    例如：
        JSON 响应有字段、只有 {"application/zip": {"schema": {"type": "string", "format": "binary"}}} -> True
        只有 {"text/plain": {}}、只有 */*、JSON schema 为 {"type": "object"} -> False
    """
    if convert_schema_responses(schema):
        return True
    return any((media or {}).get("schema") for media in get_file_response(schema).values())


@dataclass
class MergedSchema:
    """merge_supplement 的结果"""

    schema: Dict[str, Any]
    # 补上的部分（如「参数 task_id（path）」「响应」）和因网关已定义而忽略的部分，写进 warning
    supplemented: List[str] = field(default_factory=list)
    ignored: List[str] = field(default_factory=list)
    # 响应定义来自补写
    response_supplemented: bool = False


def merge_supplement(schema: Dict[str, Any], supplement: Optional[Dict[str, Any]]) -> MergedSchema:
    """把声明补写的 parameters、requestBody、responses 合并进已发布的 OpenAPI schema，只补网关没定义的部分；
    已发布的 schema 不被修改

    - parameters 按 (name, in) 合并，网关已有的以网关为准；网关没定义请求参数（没有 parameters、requestBody，
      也不是 none_schema）时，补写 parameters: [] 表示没有请求参数
    - requestBody 只在网关的请求体既不是非 JSON 请求体、也转不出 body 参数时整体替换（没有 content、JSON 对象没有属性都算没定义）；
      网关写了 requestBody.required 时保留网关的值，见 _merge_request_body
    - responses 只在网关第一个 2xx（无 2xx 时取 default）既没有 JSON 响应字段、也不是写了 schema 的文件时整体替换（见 _defines_response）
    - none_schema 只是一个标记，网关常用它表示「没写 schema」，不带任何参数或请求体定义，所以不挡补写

    例如：
        网关 schema 为 {}，补写 parameters: [task_id(path)] 和 responses
            -> supplemented 为 ["参数 task_id（path）", "响应"]，ignored 为 []，response_supplemented 为 True
        网关已有 query 参数 bk_biz_id，补写同名 query 参数和 requestBody
            -> supplemented 为 ["请求体"]，ignored 为 ["参数 bk_biz_id（query）"]
        网关的 JSON 请求体为 {"type": "object"}，补写 requestBody -> supplemented 为 ["请求体"]
        网关 200 只有 text/plain: {}，补写 JSON responses -> supplemented 为 ["响应"]
        网关 schema 为 {}，补写 parameters: [] -> 合并后 parameters 为 []，supplemented 为 ["请求参数（无）"]
        网关 schema 为 {"none_schema": true}，补写 requestBody -> supplemented 为 ["请求体"]
    """
    if not supplement:
        return MergedSchema(schema)

    result = MergedSchema(copy.deepcopy(schema))
    if "parameters" in supplement:
        _merge_parameters(result, supplement["parameters"])

    if "requestBody" in supplement:
        if _defines_request_body(schema):
            result.ignored.append(_("请求体"))
        else:
            _merge_request_body(result, schema.get("requestBody") or {}, supplement["requestBody"])

    if "responses" in supplement:
        if _defines_response(schema):
            result.ignored.append(_("响应"))
        else:
            result.schema["responses"] = copy.deepcopy(supplement["responses"])
            result.supplemented.append(_("响应"))
            result.response_supplemented = True

    return result


def _merge_request_body(result: MergedSchema, original: Dict[str, Any], body: Dict[str, Any]) -> None:
    """用补写的 requestBody 替换网关没定义的请求体，就地修改 result；网关写了 required 时保留网关的值，
    补写的 required 与之不同时记进 ignored。规则见 merge_supplement

    例如：
        网关为 {"required": True, "content": <JSON schema 为 {"type": "object"}>}，补写没写 required
            -> 合并后 required 为 True，supplemented 加「请求体」
        同上，补写 required: false -> required 仍为 True，ignored 加「请求体的 required」
        网关没写 required -> 取补写的 required
    """
    merged = copy.deepcopy(body)
    if "required" in original:
        if "required" in merged and merged["required"] != original["required"]:
            result.ignored.append(_("请求体的 required"))
        merged["required"] = original["required"]
    result.schema["requestBody"] = merged
    result.supplemented.append(_("请求体"))


def _merge_parameters(result: MergedSchema, parameters: List[Dict[str, Any]]) -> None:
    """按 (name, in) 把补写的参数并进 result.schema["parameters"]，就地修改 result 并记下补上、忽略的参数；
    规则见 merge_supplement

    例如：
        网关已有 query 参数 bk_biz_id，补写 bk_biz_id（query）和 task_id（path）
            -> parameters 末尾加上 task_id，supplemented 加「参数 task_id（path）」，ignored 加「参数 bk_biz_id（query）」
        网关只定义了 requestBody，补写 parameters: [] -> 不变，网关已定义了请求参数
    """
    merged = result.schema
    existing = merged.get("parameters") or []
    defined = {(item.get("name"), item.get("in")) for item in existing}
    added = []
    for param in parameters:
        label = _("参数 {name}（{location}）").format(name=param["name"], location=param["in"])
        if (param["name"], param["in"]) in defined:
            result.ignored.append(label)
        else:
            added.append(copy.deepcopy(param))
            result.supplemented.append(label)
    if added:
        merged["parameters"] = existing + added
    elif not has_openapi_schema(merged):
        result.supplemented.append(_("请求参数（无）"))
        merged["parameters"] = []


def build_skill_resource(
    gateway: str,
    stage: str,
    data: ReleasedResourceData,
    schema: Dict[str, Any],
    supplement: Optional[Dict[str, Any]] = None,
) -> SkillResource:
    """发布数据加版本化 OpenAPI schema（先合并声明补写，见 merge_supplement）-> SkillResource

    当前环境禁用该资源，或合并后的 schema 没有同时定义请求参数和响应时，抛 SkillResourceUnavailableError，
    后者 supplementable 为 True；其他问题不阻断读取，写进 errors（方法为 ANY、请求体不是 JSON、路径占位符缺参数、
    同名参数跨位置）或 warnings（资源未公开、用了声明补写、补写因网关已定义而忽略）。

    例如：
        GET /get_task_status/{task_id}/，schema 定义了 path 参数 task_id 和响应字段 -> errors、warnings 都为空
        schema 只有响应、没有请求参数 -> SkillResourceUnavailableError("OpenAPI schema 未定义请求参数")
        同上，但声明补写了 parameters -> 正常返回，supplemented 为 ["参数 ..."]，warnings 有一条「来自声明补充」
        200 响应只有 */* -> SkillResourceUnavailableError("OpenAPI schema 的 2xx 响应只有 */*，无法判断返回 JSON 还是文件")
        200 响应只有 application/octet-stream 或 text/xml -> 正常返回，file_response 为该 content
        method 为 ANY -> 正常返回，errors 里有一条「方法为 ANY」
    """
    if stage in data.disabled_stages:
        raise SkillResourceUnavailableError(_("资源在环境 {stage} 已禁用").format(stage=stage))

    merged = merge_supplement(schema, supplement)
    schema = merged.schema
    responses = convert_schema_responses(schema)
    undefined = _undefined_definitions(schema, responses)
    if undefined:
        raise SkillResourceUnavailableError("; ".join(undefined), supplementable=True)

    resource = SkillResource(
        gateway=gateway,
        stage=stage,
        data=data,
        response_schema=get_response_schema(schema),
        responses=responses,
        file_response=get_file_response(schema),
        supplemented=merged.supplemented,
        response_supplemented=merged.response_supplemented,
    )
    if merged.supplemented:
        resource.warnings.append(
            _("{gateway}.{resource}：{parts} 来自声明补充，网关资源定义中没有").format(
                gateway=gateway, resource=data.name, parts="、".join(merged.supplemented)
            )
        )
    if merged.ignored:
        resource.warnings.append(
            _("{gateway}.{resource}：网关资源定义已有 {parts}，声明补充的这部分被忽略").format(
                gateway=gateway, resource=data.name, parts="、".join(merged.ignored)
            )
        )
    if not data.is_public:
        resource.warnings.append(
            _("{gateway}.{resource}：资源未公开，调用方无法申请权限").format(gateway=gateway, resource=data.name)
        )
    if data.method == HTTP_METHOD_ANY:
        resource.errors.append(
            _("{gateway}.{resource}：方法为 ANY，SKILL.md 无法确定调用方法").format(
                gateway=gateway, resource=data.name
            )
        )
    if has_non_json_body(schema):
        resource.errors.append(
            _("{gateway}.{resource}：请求体不是 application/json，SKILL.md 只能描述 JSON 请求体").format(
                gateway=gateway, resource=data.name
            )
        )
    else:
        resource.params = convert_schema_params(schema)
        resource.body_required = bool((schema.get("requestBody") or {}).get("required"))
        path_params = {param.name for param in resource.params if param.location == "path"}
        unmatched = [name for name in re.findall(r"\{([^{}]+)\}", data.path) if name not in path_params]
        if unmatched:
            resource.errors.append(
                _("{gateway}.{resource}：路径中的 {names} 在资源定义中没有对应的 path 参数").format(
                    gateway=gateway, resource=data.name, names=", ".join(unmatched)
                )
            )

    # with 按参数名绑定，同名参数出现在多个位置时无法区分绑定的是哪一个
    locations: Dict[str, List[str]] = {}
    for param in resource.params:
        locations.setdefault(param.name, []).append(param.location)
    for name, places in locations.items():
        if len(places) > 1:
            resource.errors.append(
                _("{gateway}.{resource}：参数 {name} 同时出现在 {locations}，with 无法区分").format(
                    gateway=gateway, resource=data.name, name=name, locations=", ".join(places)
                )
            )
    return resource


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

    def get_resource(
        self, gateway: str, stage: str, resource: str, supplement: Optional[Dict[str, Any]] = None
    ) -> SkillResource:
        """从环境当前发布的版本取资源，合并声明补写；
        网关、环境不可用，资源不在版本里或不是普通资源时抛 SkillResourceUnavailableError，补写也不能代替

        例如：bk-sops 的 prod 已发布且版本里有标准资源 get_task_status -> SkillResource；
        prod 未发布 -> SkillResourceUnavailableError("环境 prod 未发布")
        """
        stage_resources = self._get_stage_resources(gateway, stage)
        if stage_resources.unavailable:
            raise SkillResourceUnavailableError(stage_resources.unavailable)
        data = stage_resources.resources.get(resource)
        if data is None:
            raise SkillResourceUnavailableError(_("当前发布版本中没有资源 {resource}").format(resource=resource))
        if data.kind != ResourceKindEnum.STANDARD.value:
            raise SkillResourceUnavailableError(_("资源类型为 {kind}，只有普通资源可以编排").format(kind=data.kind))
        return build_skill_resource(gateway, stage, data, stage_resources.schemas.get(data.id) or {}, supplement)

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
