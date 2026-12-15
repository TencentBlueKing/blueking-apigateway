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
"""Skill 声明的结构与字段规则。

声明由人工编写（内置 Skill）或随上传包提供（网关 Skill），结构不对时报带路径的 error。
编排的骨架同 GitHub Actions 复合 Action：inputs / outputs / steps，每步 id、name、uses、with；
步骤 description 是自然语言，执行条件、轮询、逐个调用都写在里面，不解析。
网关资源定义缺请求参数或响应时，可在 orchestration.resources 里按 OpenAPI 写法补写，只补缺、不覆盖网关的定义。
需要对照资源定义或编排前后关系的规则在 validator.py。
"""

import datetime
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any, Dict, List, Optional, Set, Tuple, Type, TypeVar, Union

import yaml
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    ValidationError,
    field_validator,
    model_validator,
)

from apigateway.apps.skill.constants import (
    SKILL_DESCRIPTION_MAX_LENGTH,
    SKILL_DISPLAY_NAME_MAX_LENGTH,
    SKILL_NAME_MAX_LENGTH,
    SKILL_TAG_NAME_MAX_LENGTH,
    SKILL_TAGS_MAX_COUNT,
    SKILL_VERSION_MAX_LENGTH,
    SKILL_VERSION_PATTERN,
)
from apigateway.common.constants import GATEWAY_NAME_PATTERN
from apigateway.core.constants import RESOURCE_NAME_PATTERN, STAGE_NAME_PATTERN

from .constants import SKILL_NAME_PATTERN, SKILL_STEPS_MAX_COUNT
from .refs import INPUT_NAME, parse_ref
from .schema_converter import TYPE_NAMES, SchemaType

if TYPE_CHECKING:
    from pydantic_core import ErrorDetails

_ERROR_MESSAGES = {
    "extra_forbidden": gettext_lazy("未知字段"),
    "missing": gettext_lazy("缺少必填字段"),
    "string_type": gettext_lazy("应为字符串"),
    "bool_type": gettext_lazy("应为布尔值"),
    "list_type": gettext_lazy("应为数组"),
    "dict_type": gettext_lazy("应为对象"),
    "model_type": gettext_lazy("应为对象"),
    "model_attributes_type": gettext_lazy("应为对象"),
}


@dataclass(frozen=True)
class DeclarationFieldError:
    """声明的一条错误；loc 为 pydantic 的错误位置，YAML 解析失败等不对应字段的错误为空"""

    loc: Tuple[Union[str, int], ...]
    message: str

    @property
    def field(self) -> Optional[str]:
        """字段路径，数组下标写成 [n]；不对应字段时为 None"""
        return _format_loc(self.loc) or None

    def __str__(self) -> str:
        """「字段路径: 说明」，不对应字段时只有说明；用于日志和内置注入的结果

        例如：
            loc ("orchestration", "steps", 0, "if")、说明「未知字段」 -> "orchestration.steps[0].if: 未知字段"
            loc ()、说明「声明应为键值对」 -> "声明应为键值对"
        """
        return f"{self.field}: {self.message}" if self.field else self.message


class SkillDeclarationError(Exception):
    def __init__(self, items: List[DeclarationFieldError]):
        self.items = items
        super().__init__("\n".join(self.errors))

    @property
    def errors(self) -> List[str]:
        """每条错误的文本，见 DeclarationFieldError.__str__"""
        return [str(item) for item in self.items]


class _NoAliasSafeLoader(yaml.SafeLoader):
    """不允许锚点和别名的 SafeLoader：别名转成 JSON 入库时会展开成多份，几 KB 的声明可以展开成很大的 JSON"""

    def compose_node(self, parent, index):
        """遇到锚点或别名时报错，其他同 SafeLoader

        例如：合规 "a: 1"；不合规 "a: &x 1\\nb: *x"
        """
        event = self.peek_event()
        if event.anchor:
            raise yaml.YAMLError(_("声明不允许使用 YAML 锚点和别名"))
        return super().compose_node(parent, index)


_USES_PATTERN = re.compile(r"^([^/@]+)/([^/@]+)@([^/@]+)$")
_INPUT_NAME_PATTERN = re.compile(rf"^{INPUT_NAME}$")
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}:\d{2})?$")


def parse_version(version: str) -> Tuple[int, ...]:
    """major.minor.patch 转成整数元组，用于比较大小；version 须已通过 _check_version

    例如：
        "1.10.0" -> (1, 10, 0)，大于 "1.9.0" -> (1, 9, 0)
    """
    return tuple(int(part) for part in version.split("."))


def _check_ref(value: Any) -> Any:
    """按 refs.parse_ref 校验 with 的引用或固定值；不合规时抛 ValueError，通过后原样返回"""
    parse_ref(value)
    return value


def _check_type(value: str) -> str:
    """输入、输出的 type 须是合规的类型写法，见 SchemaType.parse

    例如：合规 "array<string>"、"array<object>|null"；不合规 "list"、"string|string"
    """
    try:
        SchemaType.parse(value)
    except ValueError:
        raise ValueError(
            _("类型写法不合规：{value}，应为 {types} 之一，或 array<类型>、string|integer 这样的组合").format(
                value=repr(value), types=", ".join(sorted(TYPE_NAMES))
            )
        ) from None
    return value


def _check_version(value: str) -> str:
    """版本号须为 major.minor.patch，不带预发布、构建后缀和前导零

    例如：合规 "1.10.0"；不合规 "1.0"、"v1.0.0"、"01.0.0"、"1.0.0-rc1"
    """
    if len(value) > SKILL_VERSION_MAX_LENGTH or not SKILL_VERSION_PATTERN.fullmatch(value):
        raise ValueError(_("版本号应为 major.minor.patch（如 1.0.0），当前为：{value}").format(value=value))
    return value


def _date_to_text(value: Any) -> Any:
    """YAML 把不加引号的日期解析成 date、datetime，这里转回文本交给 _check_date；其他值原样返回

    例如：
        date(2026, 11, 11) -> "2026-11-11"
        datetime(2026, 11, 11, 10, 30) -> "2026-11-11 10:30:00"
        带时区的 datetime -> "2026-11-11T10:30:00+08:00"，随后被 _check_date 拒绝
    """
    if isinstance(value, datetime.datetime):
        # 带时区或毫秒的转成 isoformat 文本，交给格式检查报错
        if value.tzinfo is None and not value.microsecond:
            return value.strftime("%Y-%m-%d %H:%M:%S")
        return value.isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


def _check_date(value: str) -> str:
    """YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS，不带时区；日期和时间之间的 T 统一成空格

    例如：
        "2026-11-11T10:30:00" -> "2026-11-11 10:30:00"
        不合规 "2026/11/11"、"2026-11-11 10:30"、"2026-02-30"
    """
    try:
        if not _DATE_PATTERN.fullmatch(value):
            raise ValueError
        datetime.datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(
            _("应为 YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS（不带时区），当前为：{value}").format(value=value)
        ) from None
    return value.replace("T", " ")


def _check_text_not_empty(value: str) -> str:
    """拒绝空串和纯空白文本，抛 ValueError；通过后原样返回，不去掉首尾空白"""
    if not value.strip():
        raise ValueError(_("为空"))
    return value


def check_skill_display_name(value: str) -> str:
    """展示名、英文名去掉首尾空白后长度为 1 到 SKILL_DISPLAY_NAME_MAX_LENGTH，不能含换行；返回去掉空白后的值

    声明和网关 Skill 页面的基本信息表单共用，页面上能保存的值导出到 declaration.yaml 后能原样上传。

    例如：" 执行作业方案 " -> "执行作业方案"；不合规 "   "、中间有换行的文本
    """
    value = value.strip()
    if not 1 <= len(value) <= SKILL_DISPLAY_NAME_MAX_LENGTH:
        raise ValueError(_("长度应为 1–{max_length}").format(max_length=SKILL_DISPLAY_NAME_MAX_LENGTH))
    # 展示名会写成 SKILL.md 的一级标题，中间换行会拆开这一行
    if "\n" in value or "\r" in value:
        raise ValueError(_("不能包含换行"))
    return value


def check_skill_description(value: str) -> str:
    """校验描述长度为 1 到 SKILL_DESCRIPTION_MAX_LENGTH，否则抛 ValueError；通过后原样返回，声明和表单共用"""
    if not 1 <= len(value) <= SKILL_DESCRIPTION_MAX_LENGTH:
        raise ValueError(_("长度应为 1–{max_length}").format(max_length=SKILL_DESCRIPTION_MAX_LENGTH))
    return value


def check_skill_tags(value: List[str]) -> List[str]:
    """1 到 SKILL_TAGS_MAX_COUNT 个标签；规范化（去首尾空白、转小写）后长度不超限、不重复；声明和基本信息表单共用

    不合规时抛 ValueError；通过后返回原列表，规范化只用于检查，入库时再规范化。

    例如：合规 ["job", "写操作"]；不合规 []、11 个标签、["JOB", " job "]（规范化后重复）
    """
    if not value:
        raise ValueError(_("至少需要一个标签"))
    if len(value) > SKILL_TAGS_MAX_COUNT:
        raise ValueError(_("标签不能超过 {max_count} 个").format(max_count=SKILL_TAGS_MAX_COUNT))
    normalized = [normalize_tag_name(tag) for tag in value]
    for tag, name in zip(value, normalized):
        if not 1 <= len(name) <= SKILL_TAG_NAME_MAX_LENGTH:
            raise ValueError(
                _("标签名长度应为 1–{max_length}，当前为：{tag}").format(
                    max_length=SKILL_TAG_NAME_MAX_LENGTH, tag=repr(tag)
                )
            )
    for index, name in enumerate(normalized):
        if name in normalized[:index]:
            raise ValueError(_("标签规范化后重复：{name}").format(name=name))
    return value


ParamValue = Annotated[Any, AfterValidator(_check_ref)]
TypeText = Annotated[StrictStr, AfterValidator(_check_type)]
VersionText = Annotated[StrictStr, AfterValidator(_check_version)]
DateText = Annotated[StrictStr, BeforeValidator(_date_to_text), AfterValidator(_check_date)]
DisplayNameText = Annotated[StrictStr, AfterValidator(check_skill_display_name)]
DescriptionText = Annotated[StrictStr, AfterValidator(check_skill_description)]
TagList = Annotated[List[StrictStr], AfterValidator(check_skill_tags)]


class _DeclarationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class SkillInput(_DeclarationModel):
    """Skill 向用户收集的值；type 须与 with 绑定参数在资源定义中的类型一致，接口说明取自资源定义，
    这里只写 OpenAPI 里没有的编排信息
    """

    type: TypeText
    required: StrictBool
    # 编排提示：拟定规则、取值策略等；没有就不写
    description: StrictStr = ""
    example: Any
    default: Any = None

    @model_validator(mode="after")
    def _check_values_type(self) -> "SkillInput":
        """example 和显式写了的 default 须符合 type

        例如：type 为 integer 时 example: 2 合规，example: "2" 不合规
        """
        if not self.schema_type.matches(self.example):
            raise ValueError(_("example 与类型 {type} 不符").format(type=self.type))
        if self.has_default and not self.schema_type.matches(self.default):
            raise ValueError(_("default 与类型 {type} 不符").format(type=self.type))
        return self

    @property
    def schema_type(self) -> SchemaType:
        """type 解析成的类型，用于比较和取值检查"""
        return SchemaType.parse(self.type)

    @property
    def has_default(self) -> bool:
        """是否显式写了 default；写成 default: null 也算"""
        return "default" in self.model_fields_set

    @property
    def omit_if_unset(self) -> bool:
        """选填且没有默认值：用户没给时整个参数不传"""
        return not self.required and not self.has_default


class SkillOutput(_DeclarationModel):
    """汇报给用户的字段；type 须与来源推出的类型一致，见 validator._RefChecker._check_output_types"""

    type: TypeText
    description: StrictStr
    value: StrictStr

    @property
    def schema_type(self) -> SchemaType:
        """type 解析成的类型，用于和来源类型比较"""
        return SchemaType.parse(self.type)

    @field_validator("value")
    @classmethod
    def _check_value(cls, value: str) -> str:
        """输出须引用输入或步骤响应字段，不能是固定值

        例如：合规 "${{ steps.run.outputs.data.job_instance_id }}"；不合规 "固定文本"
        """
        if parse_ref(value).kind == "value":
            raise ValueError(_("应为 ${{ inputs.<输入名> }} 或 ${{ steps.<步骤 id>.outputs.<字段路径> }}"))
        return value


def split_uses(uses: str) -> Tuple[str, str, str]:
    """`<网关>/<资源>@<环境>` -> (gateway, stage, resource)；不合规时抛 ValueError

    例如：
        "bk-sops/get_task_status@prod" -> ("bk-sops", "prod", "get_task_status")
        "bk-sops/get_task_status" -> ValueError（缺少环境）
    """
    match = _USES_PATTERN.match(uses)
    if not match:
        raise ValueError(_("应为 <网关>/<资源>@<环境>，当前为：{uses}").format(uses=uses))
    gateway, resource, stage = match.groups()
    if not GATEWAY_NAME_PATTERN.fullmatch(gateway):
        raise ValueError(_("网关名不合规：{gateway}").format(gateway=gateway))
    if not RESOURCE_NAME_PATTERN.fullmatch(resource):
        raise ValueError(_("资源名不合规：{resource}").format(resource=resource))
    if not STAGE_NAME_PATTERN.fullmatch(stage):
        raise ValueError(_("环境名不合规：{stage}").format(stage=stage))
    return gateway, stage, resource


class SkillStep(_DeclarationModel):
    """一步调用一个接口；执行条件、轮询、逐个调用等写在 description 里"""

    id: StrictStr
    name: Optional[StrictStr] = None
    uses: StrictStr
    description: StrictStr
    with_: Dict[StrictStr, ParamValue] = Field(default_factory=dict, alias="with")

    @field_validator("id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        """步骤 id 规则同 Skill 名：小写字母、数字、单个连字符，不以连字符开头或结尾

        例如：合规 "list-tasks"；不合规 "List_Tasks"、"list--tasks"
        """
        if not SKILL_NAME_PATTERN.fullmatch(value):
            raise ValueError(_("步骤 id 不合规：{value}").format(value=value))
        return value

    @field_validator("uses")
    @classmethod
    def _check_uses(cls, value: str) -> str:
        """按 split_uses 校验 <网关>/<资源>@<环境>，不合规时抛 ValueError，通过后返回原字符串"""
        split_uses(value)
        return value

    @field_validator("name", "description")
    @classmethod
    def _check_not_empty(cls, value: Optional[str]) -> Optional[str]:
        """拒绝空串和纯空白文本，抛 ValueError；None 原样返回，name 可为空，description 的必填约束由字段类型保证"""
        if value is not None and not value.strip():
            raise ValueError(_("为空"))
        return value

    @property
    def key(self) -> Tuple[str, str, str]:
        """uses 拆出的 (gateway, stage, resource)，用作资源索引的键"""
        return split_uses(self.uses)

    @property
    def gateway(self) -> str:
        """uses 里的网关名"""
        return self.key[0]

    @property
    def stage(self) -> str:
        """uses 里的环境名"""
        return self.key[1]

    @property
    def resource(self) -> str:
        """uses 里的资源名"""
        return self.key[2]


_SUPPLEMENT_PARAM_LOCATIONS = ("path", "query", "header")


def _is_text_list(value: Any) -> bool:
    """是否为字符串数组，空数组也算"""
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _check_description(item: Dict[str, Any], path: str) -> None:
    """写了 description 时须为字符串，否则抛 ValueError，消息带 path"""
    if not isinstance(item.get("description", ""), str):
        raise ValueError(_("{path} 应为字符串").format(path=f"{path}.description"))  # noqa: TRY004


def _check_schema(schema: Any, path: str) -> None:
    """补写里的 schema 须为对象，转换参数和响应字段时读取的 type、required、description、properties、items
    须是对应的结构，properties 的每个值和 items 递归检查；不合规时抛 ValueError，消息带 schema 在补写里的位置。
    不支持 JSON Schema 的布尔 schema（true、false）：转换时按对象读取 schema，不限制取值写成 {}

    例如：合规 {"type": ["array", "null"], "items": {"properties": {"id": {"type": "integer"}}}}；
    不合规 "invalid"、True、{"type": 1}、{"required": "id"}、{"properties": {"id": "integer"}}、{"items": [{}]}
    """
    if not isinstance(schema, dict):
        raise ValueError(_("{path} 应为对象").format(path=path))  # noqa: TRY004
    schema_type = schema.get("type", "")
    if not isinstance(schema_type, str) and not _is_text_list(schema_type):
        raise ValueError(_("{path} 应为字符串或字符串数组").format(path=f"{path}.type"))
    if not _is_text_list(schema.get("required", [])):
        raise ValueError(_("{path} 应为字符串数组").format(path=f"{path}.required"))
    _check_description(schema, path)
    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        raise ValueError(_("{path} 应为对象").format(path=f"{path}.properties"))  # noqa: TRY004
    for name, prop in properties.items():
        _check_schema(prop, f"{path}.properties.{name}")
    if "items" in schema:
        _check_schema(schema["items"], f"{path}.items")


def _check_content(content: Any, path: str) -> None:
    """补写里的 content 须为对象，每个 media type 的值也须为对象，写了的 schema 按 _check_schema 检查；
    不合规时抛 ValueError，消息带 path

    例如：合规 {"application/json": {"schema": {"type": "object"}}}、{"application/octet-stream": {}}；
    不合规 "application/json"、{"application/json": "object"}、{"application/json": {"schema": "invalid"}}
    """
    if not isinstance(content, dict):
        raise ValueError(_("{path} 应为对象").format(path=path))  # noqa: TRY004
    for media_type, media in content.items():
        media_path = f"{path}.{media_type}"
        if not isinstance(media, dict):
            raise ValueError(_("{path} 应为对象").format(path=media_path))  # noqa: TRY004
        if "schema" in media:
            _check_schema(media["schema"], f"{media_path}.schema")


def _check_supplement_parameters(value: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """补写的参数按 OpenAPI Parameter 写：name 为非空字符串，in 为 path、query、header 之一，schema 为对象
    （内部结构见 _check_schema），description 为字符串，同一 (name, in) 只写一次；请求体字段写在 requestBody 里。
    不合规时抛 ValueError，通过后原样返回

    例如：合规 [{"name": "task_id", "in": "path", "required": True, "schema": {"type": "integer"}}]；
    不合规 [{"name": "x", "in": "body", "schema": {}}]、缺 schema 的参数、写了两次的 query 参数 x、
    schema 为 {"type": "array", "items": "string"}
    """
    seen: Set[Tuple[str, str]] = set()
    for index, item in enumerate(value):
        if not isinstance(item.get("name"), str) or not item["name"]:
            raise ValueError(_("parameters[{index}] 缺少 name").format(index=index))
        if item.get("in") not in _SUPPLEMENT_PARAM_LOCATIONS:
            raise ValueError(
                _("parameters[{index}] 的 in 应为 {locations} 之一，请求体写在 requestBody").format(
                    index=index, locations=", ".join(_SUPPLEMENT_PARAM_LOCATIONS)
                )
            )
        if not isinstance(item.get("schema"), dict):
            raise ValueError(_("parameters[{index}] 缺少 schema 或 schema 不是对象").format(index=index))  # noqa: TRY004
        _check_schema(item["schema"], f"parameters[{index}].schema")
        _check_description(item, f"parameters[{index}]")
        key = (item["name"], item["in"])
        if key in seen:
            raise ValueError(
                _("parameters[{index}] 重复：{name}（{location}）前面已经写过").format(
                    index=index, name=item["name"], location=item["in"]
                )
            )
        seen.add(key)
    return value


def _status_codes_to_text(value: Any) -> Any:
    """YAML 把不加引号的状态码（200:）解析成整数键，这里转成文本；不是字典时原样返回，交给类型检查报错

    例如：{200: {...}} -> {"200": {...}}
    """
    if isinstance(value, dict):
        return {str(key) if isinstance(key, int) else key: item for key, item in value.items()}
    return value


class SkillResourceSupplement(_DeclarationModel):
    """网关资源定义里缺的部分，按 OpenAPI Operation 的 parameters、requestBody、responses 写，
    以后可以原样补进网关的资源定义。只补网关没定义的部分，合并规则见 resource_loader.merge_supplement
    """

    parameters: Annotated[List[Dict[StrictStr, Any]], AfterValidator(_check_supplement_parameters)] = Field(
        default_factory=list
    )
    request_body: Dict[StrictStr, Any] = Field(default_factory=dict, alias="requestBody")
    responses: Annotated[Dict[StrictStr, Dict[StrictStr, Any]], BeforeValidator(_status_codes_to_text)] = Field(
        default_factory=dict
    )

    @field_validator("request_body")
    @classmethod
    def _check_request_body(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        """写了 requestBody 时须有非空的 content 对象（内部结构见 _check_content），description 为字符串；
        不合规时抛 ValueError，通过后原样返回。没写 requestBody 时不校验

        例如：合规 {"required": True, "content": {"application/json": {"schema": {"type": "array"}}}}；
        不合规 {}、{"required": True}、{"content": {}}、{"content": {"application/json": {"schema": "invalid"}}}
        """
        content = value.get("content")
        if not isinstance(content, dict) or not content:
            raise ValueError(_("requestBody 缺少 content"))
        _check_content(content, "requestBody.content")
        _check_description(value, "requestBody")
        return value

    @field_validator("responses")
    @classmethod
    def _check_responses(cls, value: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """写了 content 的响应按 _check_content 检查，不合规时抛 ValueError；通过后原样返回

        例如：合规 {"200": {"content": {"application/json": {"schema": {...}}}}}、{"204": {"description": "无内容"}}；
        不合规 {"200": {"content": {"application/json": {"schema": {"properties": []}}}}}
        """
        for code, response in value.items():
            if "content" in response:
                _check_content(response["content"], f"responses.{code}.content")
        return value

    @model_validator(mode="after")
    def _check_not_empty(self) -> "SkillResourceSupplement":
        """parameters、requestBody、responses 至少写一个；parameters: [] 表示没有请求参数，也算写了"""
        if not self.model_fields_set:
            raise ValueError(_("至少写 parameters、requestBody、responses 中的一项"))
        return self

    def supplement_data(self) -> Dict[str, Any]:
        """写了的部分，键为 OpenAPI 字段名；合并到资源定义时用

        例如：只写了 parameters: [] 和 responses -> {"parameters": [], "responses": {...}}
        """
        return self.model_dump(mode="json", by_alias=True, exclude_unset=True)


class SkillGuide(_DeclarationModel):
    not_for: StrictStr
    constraints: StrictStr
    errors: StrictStr
    example: StrictStr

    @field_validator("not_for", "constraints", "errors", "example")
    @classmethod
    def _check_not_empty(cls, value: str) -> str:
        """guide 的四项不能是空串，否则抛 ValueError；通过后原样返回，没有可写的写「无」"""
        if not value:
            raise ValueError(_("为空（没有内容写「无」）"))
        return value


class SkillOrchestration(_DeclarationModel):
    description: StrictStr
    inputs: Dict[StrictStr, SkillInput]
    outputs: Dict[StrictStr, SkillOutput]
    steps: List[SkillStep]
    # 键为步骤的 uses：该资源在网关定义里缺的部分
    resources: Dict[StrictStr, SkillResourceSupplement] = Field(default_factory=dict)
    guide: SkillGuide

    @field_validator("inputs")
    @classmethod
    def _check_input_names(cls, value: Dict[str, SkillInput]) -> Dict[str, SkillInput]:
        """输入名以字母或下划线开头，后跟字母、数字、下划线、连字符，见 refs.INPUT_NAME

        例如：合规 "bk_biz_id"、"task-id"；不合规 "1st"、"业务"
        """
        invalid = [name for name in value if not _INPUT_NAME_PATTERN.fullmatch(name)]
        if invalid:
            raise ValueError(_("输入名不合规：{names}").format(names=", ".join(invalid)))
        return value

    @field_validator("outputs")
    @classmethod
    def _check_outputs_not_empty(cls, value: Dict[str, SkillOutput]) -> Dict[str, SkillOutput]:
        """outputs 至少有一项，否则抛 ValueError；通过后返回原字典。Skill 总要向用户汇报结果：
        取自输入或某一步的响应字段（返回文件的步骤没有字段，取自其他步骤或输入）"""
        if not value:
            raise ValueError(_("至少需要一个，写用户最终需要的结果"))
        return value

    @field_validator("steps", mode="before")
    @classmethod
    def _check_step_count(cls, value: Any) -> Any:
        """步骤不超过 SKILL_STEPS_MAX_COUNT 个；在逐步校验之前检查，超过时不再校验每一步

        例如：合规 3 个步骤；不合规 51 个步骤
        """
        if isinstance(value, list) and len(value) > SKILL_STEPS_MAX_COUNT:
            raise ValueError(_("步骤不能超过 {max_count} 个").format(max_count=SKILL_STEPS_MAX_COUNT))
        return value

    @field_validator("steps")
    @classmethod
    def _check_step_ids(cls, value: List[SkillStep]) -> List[SkillStep]:
        """步骤 id 重复时抛 ValueError 并列出重复项，否则返回原步骤列表"""
        ids = [step.id for step in value]
        duplicated = sorted({step_id for step_id in ids if ids.count(step_id) > 1})
        if duplicated:
            raise ValueError(_("步骤 id 重复：{ids}").format(ids=", ".join(duplicated)))
        return value

    @field_validator("resources")
    @classmethod
    def _check_resource_keys(cls, value: Dict[str, SkillResourceSupplement]) -> Dict[str, SkillResourceSupplement]:
        """resources 的键按 split_uses 校验，写法同步骤的 uses；不合规时抛 ValueError，通过后返回原字典

        例如：合规 "devops/v4_user_log_download@prod"；不合规 "devops/v4_user_log_download"（缺少环境）
        """
        for key in value:
            split_uses(key)
        return value

    @model_validator(mode="after")
    def _check_resources_used(self) -> "SkillOrchestration":
        """resources 的每个键都要等于某一步的 uses，否则补写不会被任何步骤用到，抛 ValueError

        例如：步骤只用了 bk-sops/get_task_status@prod，resources 里却写了 bk-sops/get_task_detail@prod -> 报错
        """
        uses = {step.uses for step in self.steps}
        unused = [key for key in self.resources if key not in uses]
        if unused:
            raise ValueError(_("resources 里的资源没有被任何步骤使用：{keys}").format(keys=", ".join(unused)))
        return self

    def get_supplement(self, uses: str) -> Optional[Dict[str, Any]]:
        """按步骤的 uses 取补写的部分（OpenAPI 字段名），没有补写时为 None"""
        item = self.resources.get(uses)
        return item.supplement_data() if item else None

    @model_validator(mode="after")
    def _check_inputs_bound(self) -> "SkillOrchestration":
        """每个输入至少被一个步骤的 with 引用，类型和说明都要从绑定的参数取

        例如：声明了输入 bk_biz_id，但没有任何 with 写 ${{ inputs.bk_biz_id }} 时报错
        """
        bound = {
            parse_ref(value).name
            for step in self.steps
            for value in step.with_.values()
            if parse_ref(value).kind == "input"
        }
        unbound = [name for name in self.inputs if name not in bound]
        if unbound:
            raise ValueError(
                _("输入没有绑定到任何步骤的 with，类型无从校验、说明无从取得：{names}").format(
                    names=", ".join(unbound)
                )
            )
        return self

    def get_input(self, name: str) -> Optional[SkillInput]:
        """按名字取输入，没有时返回 None"""
        return self.inputs.get(name)

    def is_omittable_input_ref(self, value: Any) -> bool:
        """取值是否引用了选填且没有默认值的输入；这类参数在用户没给时整个不传

        例如：
            "${{ inputs.keyword }}"，keyword 选填、没有 default -> True
            "${{ inputs.bk_biz_id }}"，bk_biz_id 必填 -> False
            "${{ steps.list-tasks.outputs.data }}" 或固定值 -> False
        """
        parsed = parse_ref(value)
        if parsed.kind != "input":
            return False
        item = self.get_input(parsed.name)
        return bool(item and item.omit_if_unset)


class SkillChangelog(_DeclarationModel):
    """当前版本的版本说明；历史版本的说明在各自的 SkillVersion 和仓库历史里"""

    date: DateText
    content: Annotated[StrictStr, AfterValidator(_check_text_not_empty)]


class SkillBasicInfo(_DeclarationModel):
    """基本信息、版本号和版本说明；声明和目录型内置 Skill 的 skill.yaml 共用"""

    name: StrictStr
    display_name: DisplayNameText
    display_name_en: Optional[DisplayNameText] = None
    description: DescriptionText
    tags: TagList
    version: VersionText
    changelog: SkillChangelog

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        """Agent Skills 规范名：小写字母、数字、单个连字符，1–64 个字符，不以连字符开头或结尾

        例如：合规 "job-plan-run-and-log"；不合规 "Bad_Name"、"-job"
        """
        if len(value) > SKILL_NAME_MAX_LENGTH or not SKILL_NAME_PATTERN.fullmatch(value):
            raise ValueError(_("不合规：{value}").format(value=value))
        return value

    @property
    def normalized_tags(self) -> List[str]:
        """规范化后的标签，见 normalize_tag_name"""
        return [normalize_tag_name(tag) for tag in self.tags]

    def changelog_data(self) -> Dict[str, Any]:
        """返回写入 SkillVersion.changelog 的字典：当前 version 加上声明中的 date、content"""
        return {"version": self.version, **self.changelog.model_dump(mode="json")}


class SkillDeclaration(SkillBasicInfo):
    orchestration: SkillOrchestration

    def orchestration_data(self) -> Dict[str, Any]:
        """写入 skill_config / skill_version 的编排内容，与声明里的 orchestration 一致"""
        return self.orchestration.model_dump(mode="json", by_alias=True, exclude_unset=True)


def normalize_tag_name(name: str) -> str:
    """返回去首尾空白并转小写的标签名，用于去重和入库"""
    return name.strip().lower()


def load_declaration_yaml(text: str) -> Dict[str, Any]:
    """声明 YAML 文本 -> dict；不是合法 YAML、用了锚点或别名、顶层不是对象时抛 SkillDeclarationError，错误不对应字段

    例如："name: demo" -> {"name": "demo"}；"a: &x 1\\nb: *x"、"- 1"、"d: 2026-99-99"、嵌套过深 -> SkillDeclarationError
    """
    try:
        data = yaml.load(text, Loader=_NoAliasSafeLoader)  # noqa: S506
    # 非法日期、超长整数在构造值时抛 ValueError，嵌套过深抛 RecursionError，都不是 YAMLError
    except (yaml.YAMLError, ValueError, RecursionError) as err:
        message = _("YAML 解析失败：{error}").format(error=" ".join(str(err).split()))
        raise SkillDeclarationError([DeclarationFieldError((), message)]) from None
    if not isinstance(data, dict):
        raise SkillDeclarationError([DeclarationFieldError((), _("声明应为键值对"))])
    return data


def parse_declaration(data: Union[str, Dict[str, Any]]) -> SkillDeclaration:
    """YAML 文本或 dict -> 声明；不合规时抛 SkillDeclarationError，items 里每条带 pydantic 的错误位置

    例如：
        data/skill/declarations/ 下的声明文本 -> SkillDeclaration
        version 写成 "1.0" -> errors 为 ["version: 版本号应为 major.minor.patch（如 1.0.0），当前为：1.0"]
    """
    if isinstance(data, str):
        data = load_declaration_yaml(data)

    return parse_model(SkillDeclaration, data)


ModelT = TypeVar("ModelT", bound=BaseModel)


def parse_model(model: Type[ModelT], data: Dict[str, Any]) -> ModelT:
    """dict -> model；不合规时抛 SkillDeclarationError，错误文案同声明

    例如：parse_model(SkillDeclaration, {...}) 同 parse_declaration；
    目录型内置 Skill 用它解析 skill.yaml，缺 version -> errors 为 ["version: 缺少必填字段"]
    """
    try:
        return model.model_validate(data)
    except ValidationError as err:
        raise SkillDeclarationError([_to_field_error(item) for item in err.errors()]) from None


def _to_field_error(error: ErrorDetails) -> DeclarationFieldError:
    """pydantic 的一条错误 -> DeclarationFieldError；自定义校验取 ValueError 原文，内置错误按 _ERROR_MESSAGES 翻译

    例如：
        loc 为 ("orchestration", "steps", 0, "if")、type 为 extra_forbidden
            -> DeclarationFieldError(("orchestration", "steps", 0, "if"), "未知字段")
        version 的 ValueError -> DeclarationFieldError(("version",), "版本号应为 major.minor.patch（如 1.0.0），当前为：1.0")
    """
    if error["type"] == "value_error":
        message = str(error["ctx"]["error"])
    else:
        message = str(_ERROR_MESSAGES.get(error["type"], error["msg"]))
    return DeclarationFieldError(tuple(error["loc"]), message)


def _format_loc(loc: Tuple[Union[str, int], ...]) -> str:
    """pydantic 的错误位置 -> 字段路径，数组下标写成 [n]

    例如：("orchestration", "steps", 0, "with", "id") -> "orchestration.steps[0].with.id"
    """
    text = ""
    for part in loc:
        if isinstance(part, int):
            text += f"[{part}]"
        else:
            text += f".{part}" if text else str(part)
    return text
