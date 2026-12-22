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

from typing import TYPE_CHECKING, Any, Dict, List, cast

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.exceptions import NotAuthenticated

from apigateway.apis.validators import BKAppCodeValidator, MCPServerValidator
from apigateway.apis.web.constants import ExportTypeEnum
from apigateway.apps.mcp_server.constants import (
    FEATURED_MCP_CATEGORY_NAME,
    MCP_AGENT_CLIENT_CHOICES_WITHOUT_AIDEV,
    OFFICIAL_MCP_CATEGORY_NAME,
    MCPServerAppPermissionApplyProcessedStateEnum,
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerProtocolTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import (
    MCPServer,
    MCPServerAppPermissionApply,
    MCPServerCategory,
)
from apigateway.biz.mcp_server import MCPServerCategoryHandler, MCPServerHandler, MCPServerPromptHandler
from apigateway.biz.permission import ResourcePermissionHandler
from apigateway.common.constants import LanguageCodeEnum
from apigateway.common.django.translation import get_current_language_code
from apigateway.common.exceptions import RequestValidationError
from apigateway.core.constants import GatewayStatusEnum, ResourceKindEnum, StageStatusEnum
from apigateway.core.models import Release
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper

if TYPE_CHECKING:
    from apigateway.common.tenant.user_credentials import UserCredentials


def _validate_mcp_tool_resource_names(
    resource_names: List[str], valid_resource_names: set[str], gateway_id: int, stage_id: int
) -> None:
    release = (
        Release.objects.filter(
            gateway_id=gateway_id,
            stage_id=stage_id,
            stage__status=StageStatusEnum.ACTIVE.value,
        )
        .select_related("resource_version")
        .first()
    )
    ai_resource_names = (
        {
            resource["name"]
            for resource in release.resource_version.data
            if resource.get("kind") == ResourceKindEnum.AI.value
        }
        if release
        else set()
    )

    # 必须遍历所有提交的资源检查 AI 类型，不能依赖 valid_resource_names 只包含普通 API 这一上游约定。
    # 即使调用方错误地将 AI 资源放入 valid_resource_names，后端防御校验仍然需要拒绝保存。
    for resource_name in resource_names:
        if resource_name in ai_resource_names:
            raise serializers.ValidationError(_("模型代理 API 不能作为 MCP Tool") + f": resource_name={resource_name}")

    # 排除 AI 资源后，其余不在普通资源集合中的名称沿用原有“不存在或已失效”错误。
    for resource_name in resource_names:
        if resource_name not in valid_resource_names:
            raise serializers.ValidationError(
                _("资源名称列表非法，请检查当前环境发布的最新版本中对应资源名称是否存在")
                + f"resource_name={resource_name}"
            )


def _validate_permission_auto_approve_enabled(
    permission_auto_approve_enabled: bool,
    is_public: bool,
    gateway_id: int,
    stage_id: int,
    resource_names: List[str],
    tool_name_map: Dict[str, str],
) -> None:
    if not permission_auto_approve_enabled:
        return

    if not is_public:
        raise serializers.ValidationError(
            {"permission_auto_approve_enabled": _("仅公开的 MCPServer 支持开启免审批。")}
        )

    app_verified_tools = MCPServerHandler.get_app_verified_resource_names(
        gateway_id=gateway_id,
        stage_id=stage_id,
        resource_names=resource_names,
        tool_name_map=tool_name_map,
    )
    if app_verified_tools is None:
        raise serializers.ValidationError(
            {"permission_auto_approve_enabled": _("当前环境未发布有效版本，无法开启免审批。")}
        )
    if app_verified_tools:
        raise serializers.ValidationError(
            {
                "permission_auto_approve_enabled": _("包含需要应用认证的工具（{tools}），不支持开启免审批。").format(
                    tools=", ".join(app_verified_tools)
                )
            }
        )


class MCPServerCategoryOutputSLZ(serializers.Serializer):
    """MCPServer 分类输出序列化器"""

    id = serializers.IntegerField(read_only=True, help_text="分类 ID")
    name = serializers.CharField(read_only=True, help_text="分类名称（英文标识）")
    display_name = serializers.SerializerMethodField(help_text="分类显示名称（根据语言环境返回）")
    description = serializers.CharField(read_only=True, help_text="分类描述")
    sort_order = serializers.IntegerField(read_only=True, help_text="排序顺序")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerCategoryOutputSLZ"

    def get_display_name(self, obj) -> str:
        """根据当前语言环境返回分类名称：英文环境返回 name，中文环境返回 display_name"""
        language_code = get_current_language_code()
        # 英文环境返回 name，否则返回 display_name
        if language_code == LanguageCodeEnum.EN.value:
            return obj.name
        return obj.display_name


class MCPServerListInputSLZ(serializers.Serializer):
    """MCPServer 列表查询输入序列化器"""

    keyword = serializers.CharField(
        allow_blank=True, required=False, help_text="MCPServer 筛选条件，支持模糊匹配 MCPServer 名称或描述"
    )
    status = serializers.ChoiceField(
        choices=MCPServerStatusEnum.get_choices(),
        required=False,
        help_text="MCPServer 状态筛选",
    )
    stage_id = serializers.IntegerField(
        required=False,
        help_text="环境 ID 筛选",
    )
    # DRF collects this declared field before constructing the serializer class.
    label = serializers.CharField(allow_blank=True, required=False, help_text="标签筛选")  # ty: ignore[invalid-assignment]
    categories = serializers.CharField(
        allow_blank=True, required=False, help_text="分类筛选，支持单个或多个分类名称，多个分类以逗号分隔"
    )
    order_by = serializers.ChoiceField(
        choices=[
            ("updated_time", "按更新时间排序"),
            ("-updated_time", "按更新时间倒序"),
            ("created_time", "按创建时间排序"),
            ("-created_time", "按创建时间倒序"),
            ("name", "按名称字母顺序排序"),
            ("-name", "按名称字母倒序排序"),
            ("-status", "按状态排序（启用优先）"),
        ],
        default="-status,-updated_time",
        required=False,
        help_text="排序方式",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerListInputSLZ"

    def validate_categories(self, value):
        """解析分类参数，支持多个分类名称（逗号分隔）"""
        if not value:
            return []
        # 解析逗号分隔的分类名称，去除空白
        return [cat.strip() for cat in value.split(",") if cat.strip()]


def validate_category_ids_common(category_ids: List[int]) -> List[int]:
    """
    通用的分类 ID 验证逻辑，检查分类是否存在且启用。

    Args:
        category_ids: 分类 ID 列表

    Returns:
        验证通过的分类 ID 列表

    Raises:
        serializers.ValidationError: 如果存在无效的分类 ID
    """
    if not category_ids:
        return category_ids

    # 检查分类是否存在且启用
    valid_categories = MCPServerCategory.objects.filter(id__in=category_ids, is_active=True)
    valid_category_ids = set(valid_categories.values_list("id", flat=True))

    invalid_ids = set(category_ids) - valid_category_ids
    if invalid_ids:
        raise serializers.ValidationError(
            _("分类 ID 列表中包含无效的分类：{}").format(", ".join(map(str, invalid_ids)))
        )

    return category_ids


def fetch_user_prompts_by_ids(prompt_ids: List[int], user_credentials: UserCredentials | None) -> List[Dict[str, Any]]:
    if user_credentials is None:
        raise NotAuthenticated()
    return MCPServerPromptHandler.fetch_user_prompts_by_ids(prompt_ids, user_credentials=user_credentials)


def _resolve_prompts(prompts: List[Dict[str, Any]], user_credentials: UserCredentials | None) -> List[Dict[str, Any]]:
    if not prompts:
        return []

    prompt_ids = [prompt["id"] for prompt in prompts]
    remote_prompts = fetch_user_prompts_by_ids(prompt_ids, user_credentials)
    prompts_by_id = {prompt["id"]: prompt for prompt in remote_prompts}
    if not set(prompt_ids).issubset(prompts_by_id):
        raise RequestValidationError({"prompts": _("部分 Prompt 不可用，请重新选择。")})

    return [prompts_by_id[prompt_id] for prompt_id in prompt_ids]


class MCPServerPromptItemSLZ(serializers.Serializer):
    """单个 Prompt 项的序列化器"""

    id = serializers.IntegerField(required=True, help_text="Prompt ID（第三方平台的唯一标识）")
    name = serializers.CharField(required=True, help_text="Prompt 名称")
    code = serializers.CharField(required=True, help_text="Prompt 标识码")
    content = serializers.CharField(required=False, allow_blank=True, default="", help_text="Prompt 内容")
    updated_time = serializers.CharField(required=False, allow_blank=True, default="", help_text="Prompt 更新时间")
    updated_by = serializers.CharField(required=False, allow_blank=True, default="", help_text="Prompt 更新人")
    labels = serializers.ListField(
        child=serializers.CharField(), required=False, default=list, help_text="Prompt 标签列表"
    )
    is_public = serializers.BooleanField(required=False, default=False, help_text="Prompt 是否公开")
    space_code = serializers.CharField(required=False, allow_blank=True, default="", help_text="Prompt 所在空间标识")
    space_name = serializers.CharField(required=False, allow_blank=True, default="", help_text="Prompt 所在空间名称")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerPromptItemSLZ"


class MCPServerCreateInputSLZ(serializers.ModelSerializer):
    stage_id = serializers.IntegerField(help_text="Stage ID")
    labels = serializers.ListField(child=serializers.CharField(), required=False, help_text="MCPServer 标签列表")
    resource_names = serializers.ListField(
        child=serializers.CharField(), required=True, help_text="MCPServer 资源名称列表"
    )
    tool_names = serializers.ListField(
        child=serializers.CharField(),
        required=True,
        help_text="MCPServer 工具名称列表，默认等于 resource_names，如果有设置别名，替换对应值",
    )
    name = serializers.CharField(required=True, help_text="MCPServer 名称", max_length=64)
    title = serializers.CharField(
        required=False, allow_blank=True, help_text="MCPServer 中文名/显示名称", max_length=128
    )
    description = serializers.CharField(required=True, allow_blank=False, help_text="MCPServer 描述")
    prompts = serializers.ListField(
        child=MCPServerPromptItemSLZ(), required=False, default=list, help_text="Prompts 列表"
    )
    protocol_type = serializers.ChoiceField(
        choices=MCPServerProtocolTypeEnum.get_choices(),
        required=False,
        default=MCPServerProtocolTypeEnum.SSE.value,
        help_text="MCPServer 协议类型",
    )
    category_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        default=list,
        help_text="MCPServer 分类 ID 列表",
    )
    oauth2_public_client_enabled = serializers.BooleanField(
        required=False,
        default=False,
        help_text="是否开启 OAuth2 公开客户端模式，开启后将会对 bk_app_code=public 的应用进行授权",
    )
    oauth2_personal_client_enabled = serializers.BooleanField(
        required=False,
        default=False,
        help_text="是否开启 OAuth2 个人客户端模式，开启后将会对 bk_app_code=personal 的应用进行授权",
    )
    raw_response_enabled = serializers.BooleanField(
        required=False,
        default=False,
        help_text="是否返回原始响应，开启后 mcp-proxy 将直接返回 API 响应结果，不添加 request_id 等额外信息",
    )
    permission_auto_approve_enabled = serializers.BooleanField(
        required=False,
        default=False,
        help_text="是否开启免审批自动通过，开启后应用申请该 MCPServer 权限时将自动审批通过",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerCreateInputSLZ"
        model = MCPServer
        fields = (
            "name",
            "title",
            "description",
            "stage_id",
            "is_public",
            "labels",
            "resource_names",
            "tool_names",
            "prompts",
            "protocol_type",
            "category_ids",
            "oauth2_public_client_enabled",
            "oauth2_personal_client_enabled",
            "raw_response_enabled",
            "permission_auto_approve_enabled",
        )
        lookup_field = "id"
        validators = [MCPServerValidator()]

    def validate_resource_names(self, resource_names):
        """验证资源名称列表"""
        if not resource_names:
            raise serializers.ValidationError(_("资源名称列表不能为空"))
        valid_resource_names = self.context["valid_resource_names"]

        if len(resource_names) != len(set(resource_names)):
            raise serializers.ValidationError(_("资源名称列表中不能存在重复的资源名称"))

        _validate_mcp_tool_resource_names(
            resource_names,
            valid_resource_names,
            gateway_id=self.context["gateway"].id,
            stage_id=self.initial_data["stage_id"],
        )
        return resource_names

    def validate_tool_names(self, tool_names):
        """验证工具名称列表"""
        if len(tool_names) == 0:
            raise serializers.ValidationError(_("工具名称列表不能为空"))

        if len(tool_names) != len(set(tool_names)):
            raise serializers.ValidationError(_("工具名称不能重复"))

        if len(tool_names) != len(self.initial_data["resource_names"]):
            raise serializers.ValidationError(_("工具名称列表长度与资源名称列表长度不一致"))

        return tool_names

    def validate_category_ids(self, category_ids):
        """验证分类 ID 列表"""
        return validate_category_ids_common(category_ids)

    def validate(self, attrs):
        permission_auto_approve_enabled = bool(attrs.get("permission_auto_approve_enabled", False))
        if permission_auto_approve_enabled:
            resource_names = attrs.get("resource_names", [])
            tool_names = attrs.get("tool_names", [])
            tool_name_map = (
                dict(zip(resource_names, tool_names))
                if len(tool_names) == len(resource_names)
                else {name: name for name in resource_names}
            )
            _validate_permission_auto_approve_enabled(
                permission_auto_approve_enabled=True,
                is_public=bool(attrs.get("is_public", False)),
                gateway_id=self.context["gateway"].id,
                stage_id=attrs["stage_id"],
                resource_names=resource_names,
                tool_name_map=tool_name_map,
            )
        return attrs

    def create(self, validated_data):
        prompts = _resolve_prompts(validated_data.pop("prompts", []), self.context.get("user_credentials"))
        resource_names = validated_data.pop("resource_names")
        tool_names = validated_data.pop("tool_names")
        category_ids = validated_data.pop("category_ids", [])

        validated_data["gateway_id"] = self.context["gateway"].id
        validated_data["created_by"] = self.context["created_by"]
        validated_data["status"] = self.context["status"]

        # 创建实例并设置资源名称，一次性保存
        instance = MCPServer(**validated_data)
        instance.update_resource_names(resource_names, tool_names)
        instance.save()

        # 设置分类
        if category_ids:
            MCPServerCategoryHandler.set_categories_by_ids(instance, category_ids)

        # 保存 prompts
        if prompts:
            MCPServerHandler.save_prompts(
                mcp_server_id=instance.id,
                prompts=prompts,
                username=self.context["created_by"],
            )

        return instance


class MCPServerBaseOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="MCPServer ID")
    name = serializers.CharField(read_only=True, help_text="MCPServer 名称")
    title = serializers.SerializerMethodField(help_text="MCPServer 中文名/显示名称")
    description = serializers.CharField(read_only=True, help_text="MCPServer 描述")

    def get_title(self, obj) -> str:
        return obj.title if obj.title else obj.name

    is_public = serializers.BooleanField(read_only=True, help_text="MCPServer 是否公开")

    labels = serializers.ListField(read_only=True, help_text="MCPServer 标签")
    resource_names = serializers.ListField(
        child=serializers.CharField(), read_only=True, help_text="MCPServer 资源名称列表"
    )
    tool_names = serializers.ListField(
        child=serializers.CharField(), read_only=True, help_text="MCPServer 工具名称列表"
    )

    tools_count = serializers.IntegerField(read_only=True, help_text="MCPServer 工具数量")
    url = serializers.SerializerMethodField(help_text="MCPServer 访问 URL")

    status = serializers.ChoiceField(
        read_only=True, help_text="MCPServer 状态", choices=MCPServerStatusEnum.get_choices()
    )

    protocol_type = serializers.ChoiceField(
        read_only=True, help_text="MCP 协议类型", choices=MCPServerProtocolTypeEnum.get_choices()
    )

    oauth2_public_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否开启 OAuth2 公开客户端模式，开启后将会对 bk_app_code=public 的应用进行授权"
    )
    oauth2_personal_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否开启 OAuth2 个人客户端模式，开启后将会对 bk_app_code=personal 的应用进行授权"
    )

    raw_response_enabled = serializers.BooleanField(
        read_only=True,
        help_text="是否返回原始响应，开启后 mcp-proxy 将直接返回 API 响应结果，不添加 request_id 等额外信息",
    )
    permission_auto_approve_enabled = serializers.BooleanField(
        read_only=True,
        help_text="是否开启免审批自动通过，开启后应用申请该 MCPServer 权限时将自动审批通过",
    )

    stage = serializers.SerializerMethodField(help_text="MCPServer 环境")

    updated_time = serializers.DateTimeField(read_only=True, help_text="MCPServer 更新时间")
    created_time = serializers.DateTimeField(read_only=True, help_text="MCPServer 创建时间")

    # 分类信息
    categories = serializers.SerializerMethodField(help_text="MCPServer 分类列表")
    is_official = serializers.SerializerMethodField(help_text="是否为官方")
    is_featured = serializers.SerializerMethodField(help_text="是否为精选")

    app_permission_risk = serializers.SerializerMethodField(help_text="应用态权限安全风险信息")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerBaseOutputSLZ"

    def get_stage(self, obj) -> Dict[str, Any]:
        return self.context["stages"][obj.stage.id]

    def get_url(self, obj) -> str:
        least_privileges = self.context.get("least_privileges", {})
        least_privilege = least_privileges.get(obj.id, "")
        return MCPServerHandler.get_mcp_server_url(obj, least_privilege)

    def get_categories(self, obj):
        """获取分类信息，利用预加载的数据避免 N+1 查询"""
        # 使用预取的 categories 关系数据
        categories = obj.categories.all()
        # 在内存中过滤和排序
        active_categories = sorted(
            (cat for cat in categories if cat.is_active),
            key=lambda cat: cat.sort_order,
        )
        return MCPServerCategoryOutputSLZ(active_categories, many=True).data

    def get_is_official(self, obj) -> bool:
        """是否为官方，利用预加载的数据避免 N+1 查询"""
        categories = obj.categories.all()
        return any(cat.name == OFFICIAL_MCP_CATEGORY_NAME and cat.is_active for cat in categories)

    def get_is_featured(self, obj) -> bool:
        """是否为精选，利用预加载的数据避免 N+1 查询"""
        categories = obj.categories.all()
        return any(cat.name == FEATURED_MCP_CATEGORY_NAME and cat.is_active for cat in categories)

    def get_app_permission_risk(self, obj) -> Dict[str, Any]:
        app_permission_risks = self.context.get("app_permission_risks", {})
        risk_tools = app_permission_risks.get(obj.id, [])
        return {"has_risk": bool(risk_tools), "risk_tools": risk_tools}


class MCPServerListOutputSLZ(MCPServerBaseOutputSLZ):
    prompts_count = serializers.SerializerMethodField(help_text="Prompts 数量")

    # DRF reads a separate Meta class from each serializer.
    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerListOutputSLZ"

    def get_prompts_count(self, obj) -> int:
        prompts_count_map = self.context.get("prompts_count_map", {})
        return prompts_count_map.get(obj.id, 0)


class MCPServerRetrieveOutputSLZ(MCPServerBaseOutputSLZ):
    prompts = serializers.SerializerMethodField(help_text="Prompts 列表")

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerRetrieveOutputSLZ"

    def get_prompts(self, obj):
        return self.context.get("prompts", [])


class MCPServerUpdateInputSLZ(serializers.ModelSerializer):
    labels = serializers.ListField(child=serializers.CharField(), required=False, help_text="MCPServer 标签列表")
    resource_names = serializers.ListField(
        child=serializers.CharField(), required=False, help_text="MCPServer 资源名称列表"
    )
    tool_names = serializers.ListField(
        child=serializers.CharField(), required=False, help_text="MCPServer 工具名称列表"
    )
    title = serializers.CharField(
        required=False, allow_blank=True, help_text="MCPServer 中文名/显示名称", max_length=128
    )
    description = serializers.CharField(required=True, allow_blank=False, help_text="MCPServer 描述")
    prompts = serializers.ListField(child=MCPServerPromptItemSLZ(), required=False, help_text="Prompts 列表")
    protocol_type = serializers.ChoiceField(
        choices=MCPServerProtocolTypeEnum.get_choices(),
        required=False,
        help_text="MCP 协议类型",
    )
    category_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        help_text="MCPServer 分类 ID 列表",
    )
    oauth2_public_client_enabled = serializers.BooleanField(
        required=False,
        help_text="是否开启 OAuth2 公开客户端模式，开启后将会对 bk_app_code=public 的应用进行授权",
    )
    oauth2_personal_client_enabled = serializers.BooleanField(
        required=False,
        help_text="是否开启 OAuth2 个人客户端模式，开启后将会对 bk_app_code=personal 的应用进行授权",
    )
    raw_response_enabled = serializers.BooleanField(
        required=False,
        help_text="是否返回原始响应，开启后 mcp-proxy 将直接返回 API 响应结果，不添加 request_id 等额外信息",
    )
    permission_auto_approve_enabled = serializers.BooleanField(
        required=False,
        help_text="是否开启免审批自动通过，开启后应用申请该 MCPServer 权限时将自动审批通过",
    )

    def validate_resource_names(self, resource_names):
        """验证资源名称列表"""
        if not resource_names:
            raise serializers.ValidationError(_("资源名称列表不能为空"))
        valid_resource_names = self.context["valid_resource_names"]

        if len(resource_names) != len(set(resource_names)):
            raise serializers.ValidationError(_("资源名称列表中不能存在重复的资源名称"))

        instance = cast("MCPServer", self.instance)
        _validate_mcp_tool_resource_names(
            resource_names,
            valid_resource_names,
            gateway_id=instance.gateway_id,
            stage_id=instance.stage_id,
        )
        return resource_names

    def validate_tool_names(self, tool_names):
        """验证工具名称列表"""
        if len(tool_names) == 0:
            raise serializers.ValidationError(_("工具名称列表不能为空"))

        if len(tool_names) != len(set(tool_names)):
            raise serializers.ValidationError(_("工具名称不能重复"))

        if len(tool_names) != len(self.initial_data["resource_names"]):
            raise serializers.ValidationError(_("工具名称列表长度与资源名称列表长度不一致"))

        return tool_names

    def validate_category_ids(self, category_ids):
        """验证分类 ID 列表"""
        return validate_category_ids_common(category_ids)

    def validate(self, attrs):
        instance = cast("MCPServer", self.instance)
        effective_auto_approve = bool(
            attrs.get("permission_auto_approve_enabled", instance.permission_auto_approve_enabled)
        )
        if effective_auto_approve:
            effective_is_public = bool(attrs.get("is_public", instance.is_public))
            effective_resource_names = attrs.get("resource_names", instance.resource_names)
            effective_tool_names = attrs.get("tool_names", instance.tool_names)
            tool_name_map = (
                dict(zip(effective_resource_names, effective_tool_names))
                if len(effective_tool_names) == len(effective_resource_names)
                else {name: name for name in effective_resource_names}
            )
            _validate_permission_auto_approve_enabled(
                permission_auto_approve_enabled=True,
                is_public=effective_is_public,
                gateway_id=instance.gateway_id,
                stage_id=instance.stage_id,
                resource_names=effective_resource_names,
                tool_name_map=tool_name_map,
            )
        return attrs

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerUpdateInputSLZ"
        model = MCPServer
        fields = (
            "title",
            "description",
            "is_public",
            "labels",
            "resource_names",
            "tool_names",
            "prompts",
            "protocol_type",
            "category_ids",
            "oauth2_public_client_enabled",
            "oauth2_personal_client_enabled",
            "raw_response_enabled",
            "permission_auto_approve_enabled",
        )
        lookup_field = "id"

    def update(self, instance, validated_data):
        prompts = validated_data.pop("prompts", None)
        if prompts is not None:
            prompts = _resolve_prompts(prompts, self.context.get("user_credentials"))
        category_ids = validated_data.pop("category_ids", None)

        resource_names = validated_data.pop("resource_names", None)
        tool_names = validated_data.pop("tool_names", None)

        # 更新普通字段
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        # 如果传入了 resource_names，使用 model 层方法更新
        if resource_names is not None:
            if tool_names is None:
                raise serializers.ValidationError(_("工具名称列表不能为空"))

            if len(tool_names) != len(resource_names):
                raise serializers.ValidationError(_("工具名称列表长度与资源名称列表长度不一致"))

            instance.update_resource_names(resource_names, tool_names)

        # 一次性保存所有更改
        instance.save()

        # 更新分类
        MCPServerCategoryHandler.set_categories_by_ids(instance, category_ids)

        # 如果传入了 prompts，则更新
        if prompts is not None:
            MCPServerHandler.save_prompts(
                mcp_server_id=instance.id,
                prompts=prompts,
                username=self.context.get("username", ""),
            )

        return instance


class MCPServerUpdateStatusInputSLZ(serializers.ModelSerializer):
    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerUpdateStatusInputSLZ"
        model = MCPServer
        fields = ("status",)
        lookup_field = "id"

    def validate_status(self, status):
        if status == MCPServerStatusEnum.ACTIVE.value:
            instance = cast("MCPServer", self.instance)
            if instance.gateway.status == GatewayStatusEnum.INACTIVE.value:
                raise serializers.ValidationError(_("请先启用网关，然后再启用 MCPServer。"))
            if instance.stage.status == StageStatusEnum.INACTIVE.value:
                raise serializers.ValidationError(_("请先发布资源版本到对应环境，然后再启用 MCPServer。"))

        return status


class MCPServerToolOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="资源 ID")
    name = serializers.CharField(read_only=True, help_text="资源名称")
    tool_name = serializers.SerializerMethodField(help_text="工具名称（重命名后的名称）")
    description = serializers.CharField(read_only=True, help_text="资源描述")
    method = serializers.CharField(read_only=True, help_text="资源前端请求方法")
    path = serializers.CharField(read_only=True, help_text="资源前端请求路径")

    verified_user_required = serializers.BooleanField(read_only=True, help_text="是否需要认证用户")
    verified_app_required = serializers.BooleanField(read_only=True, help_text="是否需要认证应用")
    resource_perm_required = serializers.BooleanField(read_only=True, help_text="是否验证应用访问资源的权限")
    allow_apply_permission = serializers.BooleanField(read_only=True, help_text="是否需要申请权限")
    labels = serializers.SerializerMethodField(help_text="资源标签列表")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerToolOutputSLZ"

    def get_labels(self, obj):
        return self.context["labels"].get(obj.id, [])

    def get_tool_name(self, obj) -> str:
        """获取工具名称（重命名后的名称）"""
        tool_name_map = self.context.get("tool_name_map", {})
        return tool_name_map.get(obj.name, "")


class MCPServerGuidelineOutputSLZ(serializers.Serializer):
    content = serializers.CharField(read_only=True, help_text="MCPServer 使用指南")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerGuidelineOutputSLZ"


class MCPServerUserCustomDocInputSLZ(serializers.Serializer):
    content = serializers.CharField(required=True, allow_blank=False, help_text="用户自定义文档内容")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerUserCustomDocInputSLZ"


class MCPServerUserCustomDocOutputSLZ(serializers.Serializer):
    content = serializers.CharField(read_only=True, allow_blank=True, help_text="用户自定义文档内容")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerUserCustomDocOutputSLZ"


class MCPServerToolDocOutputSLZ(serializers.Serializer):
    type = serializers.CharField(read_only=True, help_text="文档类型")
    content = serializers.CharField(read_only=True, help_text="文档内容")
    updated_time = serializers.DateTimeField(read_only=True, help_text="文档更新时间")
    schema = serializers.DictField(read_only=True, help_text="资源 schema")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerToolDocOutputSLZ"


class MCPServerStageReleaseCheckInputSLZ(serializers.Serializer):
    stage_id = serializers.IntegerField(required=True, help_text="Stage ID")
    resource_version_id = serializers.IntegerField(required=True, help_text="资源版本 ID")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerStageReleaseCheckInputSLZ"


class MCPServerBaseSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="MCPServer ID")
    name = serializers.CharField(read_only=True, help_text="MCPServer 名称")
    title = serializers.SerializerMethodField(help_text="MCPServer 中文名/显示名称")

    def get_title(self, obj) -> str:
        if isinstance(obj, dict):
            return obj.get("title") or obj.get("name", "")
        return obj.title if obj.title else obj.name

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerBaseSLZ"


class MCPServerStageReleaseCheckDetailOutputSLZ(serializers.Serializer):
    resource_name = serializers.CharField(read_only=True, help_text="资源名称")
    mcp_server = MCPServerBaseSLZ()

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerStageReleaseCheckDetailOutputSLZ"


class MCPServerStageReleaseCheckOutputSLZ(serializers.Serializer):
    has_related_changes = serializers.BooleanField(read_only=True, help_text="是否存在相关变更")
    deleted_resource_count = serializers.IntegerField(read_only=True, help_text="删除的资源数量")
    details = serializers.ListField(
        child=MCPServerStageReleaseCheckDetailOutputSLZ(), read_only=True, help_text="变更详情"
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerStageReleaseCheckOutputSLZ"


class MCPServerAppPermissionListInputSLZ(serializers.Serializer):
    bk_app_code = serializers.CharField(required=False, help_text="蓝鲸应用 ID")
    grant_type = serializers.ChoiceField(
        choices=MCPServerAppPermissionGrantTypeEnum.get_choices(), required=False, help_text="授权类型"
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionListInputSLZ"


class MCPServerAppPermissionListOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    bk_app_code = serializers.CharField(required=True, help_text="蓝鲸应用 ID")
    expires = serializers.DateTimeField(help_text="过期时间")
    grant_type = serializers.ChoiceField(
        choices=MCPServerAppPermissionGrantTypeEnum.get_choices(), help_text="授权类型"
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionListOutputSLZ"


class MCPServerAppPermissionCreateInputSLZ(serializers.Serializer):
    bk_app_code = serializers.CharField(required=True, validators=[BKAppCodeValidator()], help_text="蓝鲸应用 ID")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionCreateInputSLZ"


class MCPServerAppPermissionApplyListInputSLZ(serializers.Serializer):
    mcp_server_id = serializers.IntegerField(required=False, help_text="MCPServer ID，不传则查询所有")
    bk_app_code = serializers.CharField(required=False, help_text="蓝鲸应用 ID")
    applied_by = serializers.CharField(required=False, help_text="申请人")
    state = serializers.ChoiceField(
        choices=MCPServerAppPermissionApplyProcessedStateEnum.get_choices(),
        required=True,
        help_text="审批处理状态",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionApplyListInputSLZ"


class MCPServerAppPermissionApplyApplicantListInputSLZ(serializers.Serializer):
    state = serializers.ChoiceField(
        choices=MCPServerAppPermissionApplyProcessedStateEnum.get_choices(),
        required=False,
        help_text="审批处理状态，不传默认返回待处理的单据",
    )


class MCPServerAppPermissionApplyListOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    bk_app_code = serializers.CharField(read_only=True, help_text="蓝鲸应用 ID")
    applied_by = serializers.SerializerMethodField(help_text="申请人")
    applied_time = serializers.DateTimeField(read_only=True, help_text="申请时间")
    status = serializers.ChoiceField(
        read_only=True, choices=MCPServerAppPermissionApplyStatusEnum.get_choices(), help_text="审批状态"
    )
    itsm_ticket_id = serializers.CharField(read_only=True, help_text="关联的 ITSM 工单 ID")
    itsm_ticket_url = serializers.SerializerMethodField(help_text="ITSM 单据中心链接")
    mcp_server = MCPServerBaseSLZ()

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionApplyListOutputSLZ"

    def get_applied_by(self, obj):
        return ResourcePermissionHandler.convert_applied_by_to_display_name(
            obj.bk_app_code,
            obj.applied_by,
            self.context.get("gateway_tenant_mode"),
            self.context.get("gateway_tenant_id"),
        )

    def get_itsm_ticket_url(self, obj):
        return ItsmPermissionApplyHelper.build_ticket_url(obj.itsm_ticket_id)


class MCPServerAppPermissionApplyPendingCountOutputSLZ(serializers.Serializer):
    count = serializers.IntegerField(read_only=True, help_text="待审批数量")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionApplyPendingCountOutputSLZ"


class MCPServerAppPermissionApplyCreateOutputSLZ(serializers.Serializer):
    record_id = serializers.IntegerField(source="id", read_only=True, help_text="申请记录 ID")
    bk_app_code = serializers.CharField(read_only=True, help_text="蓝鲸应用 ID")
    mcp_server_id = serializers.IntegerField(read_only=True, help_text="MCPServer ID")
    itsm_ticket_id = serializers.CharField(read_only=True, help_text="关联的 ITSM 工单 ID")
    itsm_ticket_url = serializers.SerializerMethodField(help_text="ITSM 单据中心链接")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionApplyCreateOutputSLZ"

    def get_itsm_ticket_url(self, obj):
        return ItsmPermissionApplyHelper.build_ticket_url(obj.itsm_ticket_id)


class MCPServerAppPermissionApplyUpdateInputSLZ(serializers.ModelSerializer):
    status = serializers.ChoiceField(
        required=True,
        choices=[
            MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            MCPServerAppPermissionApplyStatusEnum.REJECTED.value,
        ],
        help_text="审批状态",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionApplyUpdateInputSLZ"
        model = MCPServerAppPermissionApply
        fields = ("status", "comment")
        lookup_field = "id"


class MCPServerRemotePromptsQueryInputSLZ(serializers.Serializer):
    """查询第三方平台 Prompts 列表的输入序列化器"""

    keyword = serializers.CharField(required=False, allow_blank=True, default="", help_text="搜索关键字")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerRemotePromptsQueryInputSLZ"


class MCPServerRemotePromptsOutputSLZ(serializers.Serializer):
    """获取远程 Prompts 列表的输出序列化器"""

    prompts = serializers.ListField(
        child=MCPServerPromptItemSLZ(),
        read_only=True,
        help_text="Prompts 列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerRemotePromptsOutputSLZ"


class MCPServerRemotePromptsBatchInputSLZ(serializers.Serializer):
    """批量获取第三方平台 Prompts 内容的输入序列化器"""

    ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=True,
        min_length=1,
        help_text="Prompt ID 列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerRemotePromptsBatchInputSLZ"


class MCPServerRemotePromptsBatchOutputSLZ(serializers.Serializer):
    """批量获取远程 Prompts 内容的输出序列化器"""

    prompts = serializers.ListField(
        child=MCPServerPromptItemSLZ(),
        read_only=True,
        help_text="Prompts 列表（包含内容）",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerRemotePromptsBatchOutputSLZ"


class MCPServerFilterOptionsOutputSLZ(serializers.Serializer):
    """MCPServer 搜索过滤选项输出序列化器，用于前端下拉列表"""

    stages = serializers.ListField(
        child=serializers.DictField(),
        read_only=True,
        help_text="可用的环境列表",
    )
    labels = serializers.ListField(
        child=serializers.CharField(),
        read_only=True,
        help_text="所有可用的标签列表",
    )
    categories = serializers.ListField(
        child=serializers.DictField(),
        read_only=True,
        help_text="可用的分类列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerFilterOptionsOutputSLZ"


class MCPServerConfigItemOutputSLZ(serializers.Serializer):
    """MCPServer 单个配置项输出序列化器"""

    name = serializers.CharField(read_only=True, help_text="配置名称（如 cursor, codebuddy, claude, vscode 等）")
    display_name = serializers.CharField(read_only=True, help_text="配置显示名称")
    content = serializers.CharField(read_only=True, help_text="配置内容（markdown 格式）")
    install_url = serializers.CharField(
        read_only=True, allow_blank=True, required=False, help_text="一键配置 URL（如果支持）"
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerConfigItemOutputSLZ"


class MCPServerConfigListOutputSLZ(serializers.Serializer):
    """MCPServer 配置列表输出序列化器"""

    configs = serializers.ListField(
        child=MCPServerConfigItemOutputSLZ(),
        read_only=True,
        help_text="配置列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerConfigListOutputSLZ"


class MCPServerAppPermissionAppCodeListInputSLZ(serializers.Serializer):
    """MCPServer 已授权应用 bk_app_code 列表输入序列化器"""

    mcp_server_id = serializers.IntegerField(
        required=False,
        help_text="MCPServer ID，传入则只查询该 MCPServer 的授权应用",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionAppCodeListInputSLZ"


class MCPServerAppPermissionAppCodeListOutputSLZ(serializers.Serializer):
    """MCPServer 已授权应用 bk_app_code 列表输出序列化器"""

    bk_app_codes = serializers.ListField(
        child=serializers.CharField(),
        help_text="有权限的应用 bk_app_code 列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerAppPermissionAppCodeListOutputSLZ"


class MCPServerBatchConfigInputSLZ(serializers.Serializer):
    """批量获取 MCPServer 配置输入序列化器"""

    mcp_server_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=True,
        min_length=1,
        max_length=100,
        help_text="MCPServer ID 列表",
    )
    client_type = serializers.ChoiceField(
        required=True,
        choices=MCP_AGENT_CLIENT_CHOICES_WITHOUT_AIDEV,
        help_text="客户端类型",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerBatchConfigInputSLZ"


class MCPServerBatchConfigOutputSLZ(serializers.Serializer):
    """批量获取 MCPServer 配置输出序列化器"""

    client_type = serializers.CharField(read_only=True, help_text="客户端类型")
    display_name = serializers.CharField(read_only=True, help_text="客户端显示名称")
    config = serializers.DictField(read_only=True, help_text="客户端配置（JSON 格式）")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.MCPServerBatchConfigOutputSLZ"


class GatewayMCPServerAppPermissionListInputSLZ(serializers.Serializer):
    """网关下 MCPServer 应用权限列表输入序列化器"""

    mcp_server_id = serializers.IntegerField(required=False, help_text="MCPServer ID")
    bk_app_code = serializers.CharField(required=False, allow_blank=True, default="", help_text="蓝鲸应用 ID")
    grant_type = serializers.ChoiceField(
        choices=MCPServerAppPermissionGrantTypeEnum.get_choices(),
        required=False,
        allow_blank=True,
        default="",
        help_text="授权类型",
    )
    order_by = serializers.ChoiceField(
        choices=[
            ("effective_time", "按生效时间排序"),
            ("-effective_time", "按生效时间倒序"),
        ],
        required=False,
        allow_blank=True,
        default="",
        help_text="排序方式",
    )

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.GatewayMCPServerAppPermissionListInputSLZ"


class GatewayMCPServerAppPermissionListOutputSLZ(serializers.Serializer):
    """网关下 MCPServer 应用权限列表输出序列化器"""

    id = serializers.IntegerField(read_only=True)
    mcp_server = MCPServerBaseSLZ()
    bk_app_code = serializers.CharField(read_only=True, help_text="蓝鲸应用 ID")
    applied_by = serializers.SerializerMethodField(help_text="申请人")
    effective_time = serializers.SerializerMethodField(help_text="生效时间")
    handled_by = serializers.SerializerMethodField(help_text="审批人/授权人")
    grant_type = serializers.ChoiceField(
        read_only=True, choices=MCPServerAppPermissionGrantTypeEnum.get_choices(), help_text="授权类型"
    )
    grant_type_display = serializers.SerializerMethodField(help_text="授权类型展示")

    class Meta:
        ref_name = "apigateway.apis.web.mcp_server.serializers.GatewayMCPServerAppPermissionListOutputSLZ"

    def _get_apply_record(self, obj):
        if obj.grant_type != MCPServerAppPermissionGrantTypeEnum.APPLY.value:
            return None
        return self.context.get("apply_record_map", {}).get((obj.mcp_server_id, obj.bk_app_code))

    def get_applied_by(self, obj):
        apply_record = self._get_apply_record(obj)
        if apply_record:
            return ResourcePermissionHandler.convert_applied_by_to_display_name(
                obj.bk_app_code,
                apply_record.applied_by,
                self.context.get("gateway_tenant_mode"),
                self.context.get("gateway_tenant_id"),
            )
        return obj.updated_by or obj.created_by or ""

    def get_effective_time(self, obj):
        apply_record = self._get_apply_record(obj)
        effective_time = apply_record.handled_time if apply_record and apply_record.handled_time else obj.created_time
        return serializers.DateTimeField().to_representation(effective_time)

    def get_handled_by(self, obj):
        apply_record = self._get_apply_record(obj)
        if apply_record:
            return apply_record.handled_by
        return obj.created_by or obj.updated_by or ""

    def get_grant_type_display(self, obj):
        return _(MCPServerAppPermissionGrantTypeEnum.get_choice_label(obj.grant_type))


class GatewayMCPServerAppPermissionExportInputSLZ(GatewayMCPServerAppPermissionListInputSLZ):
    """网关下 MCPServer 应用权限导出输入序列化器"""

    export_type = serializers.ChoiceField(
        choices=ExportTypeEnum.get_choices(),
        required=True,
        help_text="导出类型：all(全部), filtered(按筛选条件), selected(选中)",
    )
    selected_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        default=list,
        help_text="选中的权限 ID 列表，当 export_type 为 selected 时必填",
    )

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.mcp_server.serializers.GatewayMCPServerAppPermissionExportInputSLZ"

    def validate(self, attrs):
        if attrs["export_type"] == ExportTypeEnum.SELECTED.value and not attrs.get("selected_ids"):
            raise serializers.ValidationError(_("导出已选中权限时，已选中权限不能为空。"))
        return attrs


class GatewayMCPServerAppPermissionExportOutputSLZ(GatewayMCPServerAppPermissionListOutputSLZ):
    """网关下 MCPServer 应用权限导出输出序列化器"""

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.mcp_server.serializers.GatewayMCPServerAppPermissionExportOutputSLZ"

    def get_applied_by(self, obj):
        values = self.context.get("permission_display_names", {}).get(obj.id)
        if values is not None:
            return values["applied_by"]
        apply_record = self._get_apply_record(obj)
        if apply_record:
            return apply_record.applied_by
        return obj.updated_by or obj.created_by or ""

    def get_handled_by(self, obj):
        values = self.context.get("permission_display_names", {}).get(obj.id)
        if values is not None:
            return values["handled_by"][0] if values["handled_by"] else ""
        return super().get_handled_by(obj)
