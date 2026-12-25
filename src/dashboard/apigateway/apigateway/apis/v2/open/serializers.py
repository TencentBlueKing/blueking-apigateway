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
from typing import Any, Dict, List, Optional, cast

from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from rest_framework import serializers

from apigateway.apis.v2.validators import validate_comma_separated_ints, validate_comma_separated_names
from apigateway.apis.validators import BKAppCodeValidator, UserManagedBKAppCodeValidator
from apigateway.apps.mcp_server.constants import (
    OFFICIAL_MCP_CATEGORY_NAME,
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerLeastPrivilegeEnum,
    MCPServerProtocolTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.permission.constants import (
    FORMATTED_TO_DB_GRANT_DIMENSION,
    FormattedGrantDimensionEnum,
    GrantDimensionEnum,
    GrantTypeEnum,
    PermissionApplyExpireDaysEnum,
)
from apigateway.apps.skill.constants import SkillTypeEnum
from apigateway.biz.constants import BK_USERNAME_PATTERN
from apigateway.biz.gateway import build_gateway_doc_maintainers
from apigateway.biz.mcp_server import MCPServerHandler
from apigateway.biz.permission import PermissionDimensionManager, ResourcePermissionHandler
from apigateway.biz.skill import SKILL_PACKAGE_MAX_SIZE
from apigateway.common.i18n.field import SerializerTranslatedField
from apigateway.core.constants import GatewayKindNameEnum, ResourceKindEnum, convert_gateway_kind_to_name
from apigateway.core.models import Resource
from apigateway.core.utils import get_path_display
from apigateway.service.mcp import (
    build_mcp_server_application_url,
    build_mcp_server_detail_url,
    build_mcp_server_permission_approval_url,
)
from apigateway.service.utils import get_resource_url


def _get_categories_from_context(context, obj) -> List[Dict[str, str]]:
    return context.get("categories", {}).get(obj.id, [])


class GatewayListInputSLZ(serializers.Serializer):
    name = serializers.CharField(required=False, allow_blank=True)
    fuzzy = serializers.BooleanField(required=False)
    keyword = serializers.CharField(
        required=False, allow_blank=True, help_text="搜索关键字，模糊匹配 name 或 description"
    )
    kind = serializers.ChoiceField(choices=GatewayKindNameEnum.get_choices(), required=False)

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayListInputSLZ"


class GatewayLookupInputSLZ(serializers.Serializer):
    ids = serializers.CharField(allow_blank=True, required=False)
    names = serializers.CharField(allow_blank=True, required=False)

    def validate_ids(self, value):
        return validate_comma_separated_ints(
            value,
            invalid_error=_("网关 ID 必须为整数，多个以逗号分隔"),
            max_count_error=_("网关 ID 列表最多支持 {max_count} 个"),
        )

    def validate_names(self, value):
        return validate_comma_separated_names(
            value,
            max_count_error=_("网关名称列表最多支持 {max_count} 个"),
        )

    def validate(self, attrs):
        if not attrs.get("ids") and not attrs.get("names"):
            raise serializers.ValidationError(_("ids 和 names 不能同时为空"))
        return attrs

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayLookupInputSLZ"


class GatewayListOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    display_name = SerializerTranslatedField(default_field="display_name_or_name", read_only=True)
    description = SerializerTranslatedField(default_field="description_i18n", allow_blank=True, read_only=True)
    maintainers = serializers.SerializerMethodField()
    doc_maintainers = serializers.SerializerMethodField()
    kind = serializers.SerializerMethodField()

    def get_maintainers(self, obj):
        return self.context["gateway_administrators_map"].get(obj.id, [])

    def get_doc_maintainers(self, obj):
        return build_gateway_doc_maintainers(obj, self.get_maintainers(obj))

    def get_kind(self, obj):
        return convert_gateway_kind_to_name(obj.kind)

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayListOutputSLZ"


class GatewayRetrieveOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    display_name = SerializerTranslatedField(default_field="display_name_or_name", read_only=True)
    description = SerializerTranslatedField(default_field="description_i18n", allow_blank=True, read_only=True)
    maintainers = serializers.SerializerMethodField()
    doc_maintainers = serializers.SerializerMethodField()
    kind = serializers.SerializerMethodField()

    def get_maintainers(self, obj):
        return self.context["gateway_administrators_map"].get(obj.id, [])

    def get_doc_maintainers(self, obj):
        return build_gateway_doc_maintainers(obj, self.get_maintainers(obj))

    def get_kind(self, obj):
        return convert_gateway_kind_to_name(obj.kind)

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayRetrieveOutputSLZ"


class GatewayAppPermissionApplyInputSLZ(serializers.Serializer):
    """
    普通应用直接申请访问网关API的权限
    - 提供给普通应用的接口
    - 开源版申请权限，为保障权限有效性，可申请永久有效的权限
    - 支持按网关申请和按资源申请
    """

    # target_app_code 与发送请求的应用账号一致，此 app_code 必定已存在，不需要重复校验
    target_app_code = serializers.CharField(validators=[UserManagedBKAppCodeValidator()])
    reason = serializers.CharField(allow_blank=True, required=False, default="")
    expire_days = serializers.ChoiceField(
        choices=PermissionApplyExpireDaysEnum.get_choices(),
        required=False,
    )
    GRANT_DIMENSION_CHOICES = [
        (FormattedGrantDimensionEnum.GATEWAY.value, "网关"),
        (FormattedGrantDimensionEnum.RESOURCE.value, "资源"),
        (GrantDimensionEnum.API.value, "按网关(兼容旧值)"),
    ]

    grant_dimension = serializers.ChoiceField(choices=GRANT_DIMENSION_CHOICES)
    resource_names = serializers.ListField(
        child=serializers.CharField(required=True),
        allow_empty=True,
        required=False,
    )

    applicant = serializers.RegexField(regex=BK_USERNAME_PATTERN, required=True, help_text="申请人用户名")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayAppPermissionApplyInputSLZ"

    def validate_grant_dimension(self, value: str) -> str:
        """将 gateway 映射为 api（PermissionDimensionManager 使用 GrantDimensionEnum 值）"""
        return FORMATTED_TO_DB_GRANT_DIMENSION.get(value, value)

    def validate_target_app_code(self, value):
        request = self.context["request"]
        if request.app.app_code != value:
            raise serializers.ValidationError(
                _("应用【{app_code}】不能为其它应用【{value}】申请访问网关API的权限。").format(
                    app_code=request.app.app_code, value=value
                )
            )

        return value

    def validate(self, attrs):
        attrs["resource_ids"] = []
        if attrs["grant_dimension"] == GrantDimensionEnum.RESOURCE.value:
            attrs["resource_ids"] = self._validate_resource_names(attrs.get("resource_names"))

        self._validate_allow_apply(attrs["target_app_code"], attrs["grant_dimension"], attrs["resource_ids"])
        return attrs

    def _validate_resource_names(self, resource_names) -> List[int]:
        """
        校验 resource_names 参数
        - resource_names 不能为空
        - resource_names 中的资源名必须存在
        - 返回校验通过的 resource_ids
        """
        if not resource_names:
            raise serializers.ValidationError(_("按资源申请权限时，参数 resource_names 不能为空。"))

        gateway = self.context["request"].gateway
        resource_qs = Resource.objects.filter(gateway=gateway, name__in=resource_names).values_list("id", "name")
        existing = dict(resource_qs)
        invalid_names = set(resource_names) - set(existing.values())
        if invalid_names:
            raise serializers.ValidationError(
                _("资源不存在：{names}。").format(names=", ".join(sorted(invalid_names)))
            )
        return list(existing.keys())

    def _validate_allow_apply(self, bk_app_code: str, grant_dimension: str, resource_ids: Optional[List[int]] = None):
        """
        校验是否允许申请权限
        - 已拥有权限，且未过期，不能申请
        - 已存在待审批单据，不能申请
        """
        allow, reason = PermissionDimensionManager.get_manager(grant_dimension).allow_apply_permission(
            self.context["request"].gateway.id,
            bk_app_code,
            resource_ids=resource_ids,
        )
        if not allow:
            raise serializers.ValidationError(reason)


class GatewayAppPermissionApplyOutputSLZ(serializers.Serializer):
    record_id = serializers.IntegerField(help_text="申请记录ID")
    itsm_ticket_id = serializers.CharField(help_text="关联的 ITSM 工单 ID", allow_blank=True, default="")
    itsm_ticket_url = serializers.CharField(help_text="ITSM 工单 URL", allow_blank=True, default="")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayAppPermissionApplyOutputSLZ"


class CurrentAppPermissionListInputSLZ(serializers.Serializer):
    GRANT_DIMENSION_CHOICES = [
        (FormattedGrantDimensionEnum.GATEWAY.value, "网关"),
        (FormattedGrantDimensionEnum.RESOURCE.value, "资源"),
    ]

    grant_dimension = serializers.ChoiceField(choices=GRANT_DIMENSION_CHOICES, help_text="授权维度")
    gateway_name = serializers.CharField(required=False, allow_blank=True, help_text="网关名称，精确匹配")
    resource_name = serializers.CharField(
        required=False, allow_blank=True, help_text="资源名称，精确匹配，仅按资源维度查询时生效"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.CurrentAppPermissionListInputSLZ"

    def validate_grant_dimension(self, value: str) -> str:
        """将 gateway 映射为 api（PermissionDimensionManager 使用 GrantDimensionEnum 值）"""
        return FORMATTED_TO_DB_GRANT_DIMENSION[value]


class GatewayAppPermissionListInputSLZ(CurrentAppPermissionListInputSLZ):
    target_app_code = serializers.CharField(required=True, validators=[BKAppCodeValidator()], help_text="蓝鲸应用 ID")

    # DRF reads a separate Meta class from each serializer.
    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.v2.open.serializers.GatewayAppPermissionListInputSLZ"


class AppPermissionListOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    bk_app_code = serializers.CharField(read_only=True, help_text="蓝鲸应用 ID")
    gateway_name = serializers.CharField(source="gateway.name", read_only=True, help_text="网关名称")
    resource_name = serializers.SerializerMethodField(help_text="资源名称，按网关维度查询时为空")
    expires = serializers.DateTimeField(read_only=True, help_text="过期时间")
    grant_type = serializers.ChoiceField(read_only=True, choices=GrantTypeEnum.get_choices(), help_text="授权类型")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.AppPermissionListOutputSLZ"

    def get_resource_name(self, obj) -> str:
        return self.context.get("resource_names", {}).get(getattr(obj, "resource_id", None), "")


class MCPServerListInputSLZ(serializers.Serializer):
    keyword = serializers.CharField(
        allow_blank=True,
        required=False,
        help_text="搜索关键字，不区分大小写，模糊匹配 MCPServer 名称、标题、描述、标签或工具名",
    )
    category = serializers.CharField(
        allow_blank=True, required=False, help_text="分类名称，精确过滤 MCPServer 所属分类"
    )
    is_official = serializers.BooleanField(
        required=False, allow_null=True, help_text="是否为官方 MCP Server，不传或传空则不限制"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerListInputSLZ"


class MCPServerCategoryListOutputSLZ(serializers.Serializer):
    name = serializers.CharField(read_only=True, help_text="分类名称（英文标识）")
    display_name = serializers.CharField(read_only=True, help_text="分类显示名称")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerCategoryListOutputSLZ"


class MCPServerBaseSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True, help_text="MCPServer 名称")
    title = serializers.SerializerMethodField(help_text="MCPServer 中文名/显示名称")
    description = serializers.CharField(read_only=True, help_text="MCPServer 描述")

    def get_title(self, obj) -> str:
        return obj.title if obj.title else obj.name

    categories = serializers.SerializerMethodField(help_text="MCPServer 分类列表")

    def get_categories(self, obj) -> List[Dict[str, str]]:
        return _get_categories_from_context(self.context, obj)

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerBaseSLZ"


class MCPServerPermissionBaseOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    bk_app_code = serializers.CharField(read_only=True, help_text="蓝鲸应用 ID")
    expires = serializers.DateTimeField(read_only=True, help_text="过期时间")
    grant_type = serializers.ChoiceField(
        read_only=True, choices=MCPServerAppPermissionGrantTypeEnum.get_choices(), help_text="授权类型"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerPermissionBaseOutputSLZ"


class MCPServerInstallOutputSLZ(serializers.Serializer):
    headers = serializers.DictField(child=serializers.CharField(), help_text="安装时附加的非敏感请求头")
    prompt = serializers.CharField(help_text="根据协议和认证方式生成的安装指引")


class MCPServerConnectionOutputSLZ(serializers.Serializer):
    url = serializers.SerializerMethodField(help_text="MCPServer 访问 URL")
    install = serializers.SerializerMethodField(help_text="MCP Server 安装信息")

    def get_url(self, obj) -> str:
        least_privilege = self.context.get("least_privileges", {}).get(obj.id, "")
        return MCPServerHandler.get_mcp_server_url(obj, least_privilege)

    @extend_schema_field(MCPServerInstallOutputSLZ)
    def get_install(self, obj) -> Dict[str, Any]:
        return MCPServerHandler.build_install(obj, self.get_url(obj), tenant_id=self.context["tenant_id"])


class MCPServerListOutputSLZ(MCPServerConnectionOutputSLZ):
    id = serializers.IntegerField(read_only=True, help_text="MCPServer ID")
    name = serializers.CharField(read_only=True, help_text="MCPServer 名称")
    title = serializers.SerializerMethodField(help_text="MCPServer 中文名/显示名称")
    description = serializers.CharField(read_only=True, help_text="MCPServer 描述")

    def get_title(self, obj) -> str:
        return obj.title if obj.title else obj.name

    is_public = serializers.BooleanField(read_only=True, help_text="MCPServer 是否公开")
    is_official = serializers.SerializerMethodField(help_text="是否为官方 MCP Server")

    labels = serializers.ListField(read_only=True, help_text="MCPServer 标签")
    resource_names = serializers.ListField(read_only=True, help_text="MCPServer 资源名称")
    tool_names = serializers.ListField(read_only=True, help_text="MCPServer 工具名称")

    status = serializers.ChoiceField(
        read_only=True, help_text="MCPServer 状态", choices=MCPServerStatusEnum.get_choices()
    )

    protocol_type = serializers.ChoiceField(
        read_only=True,
        help_text="MCPServer 协议类型",
        choices=MCPServerProtocolTypeEnum.get_choices(),
    )

    oauth2_public_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否开启 OAuth2 公开客户端模式，开启后将会对 bk_app_code=public 的应用进行授权"
    )
    oauth2_personal_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否开启 OAuth2 个人客户端模式，开启后将会对 bk_app_code=personal 的应用进行授权"
    )

    categories = serializers.SerializerMethodField(help_text="MCPServer 分类列表")

    stage = serializers.SerializerMethodField(help_text="MCPServer 环境")
    gateway = serializers.SerializerMethodField(help_text="MCPServer 网关")

    tools_count = serializers.IntegerField(read_only=True, help_text="MCPServer 工具数量")
    detail_url = serializers.SerializerMethodField(help_text="MCPServer 网关站点详情 URL")

    updated_by = serializers.CharField(read_only=True, help_text="更新人")
    created_by = serializers.CharField(read_only=True, help_text="创建人")
    updated_time = serializers.DateTimeField(read_only=True, help_text="更新时间")
    created_time = serializers.DateTimeField(read_only=True, help_text="创建时间")

    def get_is_official(self, obj) -> bool:
        return any(category["name"] == OFFICIAL_MCP_CATEGORY_NAME for category in self.get_categories(obj))

    def get_categories(self, obj) -> List[Dict[str, str]]:
        return _get_categories_from_context(self.context, obj)

    def get_stage(self, obj) -> Dict[str, Any]:
        return self.context["stages"][obj.stage.id]

    def get_gateway(self, obj) -> Dict[str, Any]:
        return self.context["gateways"][obj.gateway.id]

    def get_detail_url(self, obj) -> str:
        return build_mcp_server_detail_url(obj.id)

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerListOutputSLZ"


class MCPServerAppPermissionListInputSLZ(serializers.Serializer):
    bk_app_code = serializers.CharField(required=True, validators=[BKAppCodeValidator()], help_text="蓝鲸应用 ID")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerAppPermissionListInputSLZ"


class MCPServerAppPermissionListOutputSLZ(MCPServerPermissionBaseOutputSLZ):
    mcp_server = MCPServerBaseSLZ()

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerAppPermissionListOutputSLZ"


class MCPServerPermissionListOutputSLZ(MCPServerPermissionBaseOutputSLZ):
    mcp_server = MCPServerBaseSLZ()

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerPermissionListOutputSLZ"


class MCPServerAppPermissionApplyCreateInputSLZ(serializers.Serializer):
    bk_app_code = serializers.CharField(required=True, validators=[BKAppCodeValidator()], help_text="蓝鲸应用 ID")
    mcp_server_ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=False,
        required=True,
        max_length=50,
        help_text="MCPServer ID 列表，最多 50 个",
    )
    applied_by = serializers.CharField(required=True, help_text="申请人")
    reason = serializers.CharField(required=True, help_text="申请原因")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerAppPermissionApplyCreateInputSLZ"


class MCPServerAppPermissionApplyCreateOutputSLZ(serializers.Serializer):
    record_id = serializers.IntegerField(source="id", read_only=True, help_text="申请记录 ID")
    bk_app_code = serializers.CharField(read_only=True, help_text="蓝鲸应用 ID")
    mcp_server_id = serializers.IntegerField(read_only=True, help_text="MCPServer ID")
    itsm_ticket_id = serializers.CharField(read_only=True, help_text="关联的 ITSM 工单 ID")
    approval_url = serializers.SerializerMethodField(help_text="权限审批 URL")

    def get_approval_url(self, obj) -> str:
        return build_mcp_server_permission_approval_url(
            obj.mcp_server.gateway_id, obj.mcp_server_id, obj.itsm_ticket_id or ""
        )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerAppPermissionApplyCreateOutputSLZ"


class MCPServerAppPermissionRecordListInputSLZ(serializers.Serializer):
    bk_app_code = serializers.CharField(required=True, validators=[BKAppCodeValidator()], help_text="蓝鲸应用 ID")
    mcp_server_id = serializers.IntegerField(required=False, allow_null=True, help_text="MCPServer ID")
    record_id = serializers.IntegerField(required=False, allow_null=True, help_text="申请记录 ID")
    status = serializers.ChoiceField(
        choices=MCPServerAppPermissionApplyStatusEnum.get_choices(),
        allow_blank=True,
        required=False,
        help_text="审批状态",
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerAppPermissionRecordListInputSLZ"


class MCPServerAppPermissionRecordLookupInputSLZ(serializers.Serializer):
    bk_app_code = serializers.CharField(required=True, validators=[BKAppCodeValidator()], help_text="蓝鲸应用 ID")
    ids = serializers.CharField(help_text="申请记录 ID 列表，多个以逗号分隔")

    def validate_ids(self, value):
        return validate_comma_separated_ints(
            value,
            invalid_error=_("申请记录 ID 必须为整数，多个以逗号分隔"),
            max_count_error=_("申请记录 ID 列表最多支持 {max_count} 个"),
        )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerAppPermissionRecordLookupInputSLZ"


class MCPServerAppPermissionApplyRecordListOutputSLZ(serializers.Serializer):
    mcp_server = MCPServerBaseSLZ()
    id = serializers.IntegerField(read_only=True, help_text="申请记录 ID")
    bk_app_code = serializers.CharField(read_only=True, help_text="蓝鲸应用 ID")
    applied_by = serializers.SerializerMethodField(help_text="申请人")
    applied_time = serializers.DateTimeField(read_only=True, help_text="申请时间")
    handled_by = serializers.CharField(read_only=True, help_text="处理人")
    handled_time = serializers.DateTimeField(read_only=True, help_text="处理时间")
    status = serializers.CharField(read_only=True, help_text="审批状态")
    status_display = serializers.SerializerMethodField(read_only=True)
    comment = serializers.CharField(read_only=True, help_text="备注")
    reason = serializers.CharField(read_only=True, help_text="申请原因")
    expire_days = serializers.IntegerField(read_only=True, help_text="过期天数")
    approval_url = serializers.SerializerMethodField(help_text="权限审批 URL")

    def get_status_display(self, obj):
        return MCPServerAppPermissionApplyStatusEnum.get_choice_label(obj.status)

    def get_approval_url(self, obj) -> str:
        return build_mcp_server_permission_approval_url(
            obj.mcp_server.gateway_id,
            obj.mcp_server_id,
            obj.itsm_ticket_id or "",
        )

    def get_applied_by(self, obj):
        return ResourcePermissionHandler.convert_applied_by_to_display_name(
            obj.bk_app_code,
            obj.applied_by,
            obj.mcp_server.gateway.tenant_mode,
            obj.mcp_server.gateway.tenant_id,
        )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerAppPermissionApplyRecordListOutputSLZ"


class UserMCPServerListInputSLZ(serializers.Serializer):
    is_public = serializers.BooleanField(
        required=False,
        allow_null=True,
        help_text="是否公开，true：公开，false：不公开，不传或传空则查询全部",
    )
    keyword = serializers.CharField(
        allow_blank=True, required=False, help_text="MCPServer 筛选条件，支持模糊匹配 MCPServer 名称或描述"
    )
    is_official = serializers.BooleanField(
        required=False, allow_null=True, help_text="是否为官方 MCP Server，不传或传空则不限制"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.UserMCPServerListInputSLZ"


class UserMCPServerListOutputSLZ(MCPServerListOutputSLZ):
    application_url = serializers.SerializerMethodField(help_text="应用态 URL")
    least_privilege = serializers.SerializerMethodField(help_text="最低权限")

    def get_application_url(self, obj) -> str:
        least_privilege = self.context["least_privileges"].get(obj.id)
        if least_privilege == MCPServerLeastPrivilegeEnum.APPLICATION.value:
            return build_mcp_server_application_url(obj.name, obj.protocol_type)
        return ""

    def get_least_privilege(self, obj) -> str:
        return self.context["least_privileges"].get(obj.id, "")

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.v2.open.serializers.UserMCPServerListOutputSLZ"


class AuthConfigOutputSLZ(serializers.Serializer):
    """认证配置输出"""

    user_verified_required = serializers.BooleanField(read_only=True, help_text="是否需要用户认证")
    app_verified_required = serializers.BooleanField(read_only=True, help_text="是否需要应用认证")
    resource_perm_required = serializers.BooleanField(read_only=True, help_text="是否需要资源权限")
    oauth2_public_client_enabled = serializers.BooleanField(read_only=True, help_text="是否允许 OAuth2 Public Client")
    oauth2_personal_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否允许 OAuth2 Personal Client"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.AuthConfigOutputSLZ"


class GatewayResourceListOutputSLZ(serializers.Serializer):
    """网关资源列表输出"""

    id = serializers.IntegerField(read_only=True, help_text="资源 ID")
    name = serializers.CharField(read_only=True, help_text="资源名称")
    kind = serializers.ChoiceField(
        choices=ResourceKindEnum.get_choices(),
        read_only=True,
        default=ResourceKindEnum.STANDARD.value,
        help_text="资源类型",
    )
    description = SerializerTranslatedField(
        default_field="description_i18n", translated_fields={"en": "description_en"}
    )
    method = serializers.CharField(read_only=True, help_text="请求方法")
    path = serializers.SerializerMethodField(help_text="资源路径")
    match_subpath = serializers.BooleanField(read_only=True, help_text="是否匹配子路径")
    enable_websocket = serializers.BooleanField(read_only=True, help_text="是否启用 WebSocket")
    is_public = serializers.BooleanField(read_only=True, help_text="是否公开")
    labels = serializers.SerializerMethodField(help_text="标签列表")
    auth_config = serializers.SerializerMethodField(help_text="认证配置")

    is_deprecated = serializers.BooleanField(default=False, read_only=True, help_text="是否弃用")
    deprecated_note = serializers.CharField(default="", allow_blank=True, read_only=True, help_text="弃用说明")
    has_openapi_schema = serializers.SerializerMethodField(help_text="是否已声明请求参数")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayResourceListOutputSLZ"

    def get_path(self, obj):
        """返回路径显示，包含子路径匹配标识"""
        return obj.path_display

    def get_labels(self, obj):
        """获取标签列表"""
        return self.context.get("labels", {}).get(obj.id, [])

    def get_has_openapi_schema(self, obj) -> bool:
        """是否已声明请求参数，包括声明无请求参数"""
        return obj.id in self.context.get("resource_ids_with_openapi_schema", set())

    def get_auth_config(self, obj):
        """获取认证配置"""
        auth_config = self.context.get("auth_configs", {}).get(obj.id, {})
        return AuthConfigOutputSLZ(
            {
                "user_verified_required": auth_config.get("auth_verified_required", False),
                "app_verified_required": auth_config.get("app_verified_required", True),
                "resource_perm_required": auth_config.get("resource_perm_required", False),
                "oauth2_public_client_enabled": auth_config.get("oauth2_public_client_enabled", False),
                "oauth2_personal_client_enabled": auth_config.get("oauth2_personal_client_enabled", False),
            }
        ).data


class GatewayResourceDetailInputSLZ(serializers.Serializer):
    """网关资源详情查询参数"""

    stage_name = serializers.CharField(required=True, help_text="网关环境名称")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayResourceDetailInputSLZ"


class GatewayResourceDetailOutputSLZ(serializers.Serializer):
    """网关资源详情输出"""

    id = serializers.IntegerField(read_only=True, help_text="资源 ID")
    name = serializers.CharField(read_only=True, help_text="资源名称")
    kind = serializers.ChoiceField(
        choices=ResourceKindEnum.get_choices(),
        read_only=True,
        default=ResourceKindEnum.STANDARD.value,
        help_text="资源类型",
    )
    description = SerializerTranslatedField(
        default_field="description_i18n",
        translated_fields={"en": "description_en"},
        read_only=True,
        help_text="资源描述",
    )
    method = serializers.CharField(read_only=True, help_text="请求方法")
    path = serializers.CharField(read_only=True, help_text="资源路径")
    match_subpath = serializers.BooleanField(read_only=True, help_text="是否匹配子路径")
    enable_websocket = serializers.BooleanField(read_only=True, help_text="是否启用 WebSocket")
    is_public = serializers.BooleanField(read_only=True, help_text="是否公开")
    schema = serializers.DictField(read_only=True, help_text="资源的 OpenAPI Schema 定义")
    has_openapi_schema = serializers.BooleanField(read_only=True, help_text="是否已声明请求参数")
    doc = serializers.DictField(read_only=True, help_text="资源文档信息", allow_null=True)
    auth_config = AuthConfigOutputSLZ(read_only=True, help_text="认证配置")

    is_deprecated = serializers.BooleanField(default=False, read_only=True, help_text="是否弃用")
    deprecated_note = serializers.CharField(default="", allow_blank=True, read_only=True, help_text="弃用说明")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayResourceDetailOutputSLZ"


class MCPServerToolOutputSLZ(serializers.Serializer):
    """MCPServer 工具输出序列化器"""

    id = serializers.IntegerField(read_only=True, help_text="资源 ID")
    name = serializers.CharField(read_only=True, help_text="资源名称")
    tool_name = serializers.SerializerMethodField(help_text="工具名称（重命名后的名称）")
    description = serializers.CharField(read_only=True, help_text="资源描述")
    method = serializers.CharField(read_only=True, help_text="资源前端请求方法")
    path = serializers.CharField(read_only=True, help_text="资源前端请求路径")
    schema = serializers.SerializerMethodField(help_text="工具的 OpenAPI Schema 定义")

    verified_user_required = serializers.BooleanField(read_only=True, help_text="是否需要认证用户")
    verified_app_required = serializers.BooleanField(read_only=True, help_text="是否需要认证应用")
    resource_perm_required = serializers.BooleanField(read_only=True, help_text="是否验证应用访问资源的权限")
    allow_apply_permission = serializers.BooleanField(read_only=True, help_text="是否需要申请权限")
    labels = serializers.SerializerMethodField(help_text="资源标签列表")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerToolOutputSLZ"

    def get_labels(self, obj):
        return self.context["labels"].get(obj.id, [])

    def get_tool_name(self, obj) -> str:
        """获取工具名称（重命名后的名称）"""
        tool_name_map = self.context.get("tool_name_map", {})
        return tool_name_map.get(obj.name, "")

    def get_schema(self, obj) -> dict:
        resource_schema_map = self.context.get("resource_schema_map", {})
        return resource_schema_map.get(obj.id, {})


class MCPServerPromptOutputSLZ(serializers.Serializer):
    """单个 Prompt 项的输出序列化器"""

    id = serializers.IntegerField(read_only=True, help_text="Prompt ID（第三方平台的唯一标识）")
    name = serializers.CharField(read_only=True, help_text="Prompt 名称")
    code = serializers.CharField(read_only=True, help_text="Prompt 标识码")
    content = serializers.CharField(read_only=True, allow_blank=True, default="", help_text="Prompt 内容")
    updated_time = serializers.CharField(read_only=True, allow_blank=True, default="", help_text="Prompt 更新时间")
    updated_by = serializers.CharField(read_only=True, allow_blank=True, default="", help_text="Prompt 更新人")
    labels = serializers.ListField(
        child=serializers.CharField(), read_only=True, default=list, help_text="Prompt 标签列表"
    )
    is_public = serializers.BooleanField(read_only=True, default=False, help_text="Prompt 是否公开")
    space_code = serializers.CharField(read_only=True, allow_blank=True, default="", help_text="Prompt 所在空间标识")
    space_name = serializers.CharField(read_only=True, allow_blank=True, default="", help_text="Prompt 所在空间名称")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerPromptOutputSLZ"


class MCPServerRetrieveOutputSLZ(MCPServerConnectionOutputSLZ):
    """MCPServer 详情输出序列化器"""

    id = serializers.IntegerField(read_only=True, help_text="MCPServer ID")
    name = serializers.CharField(read_only=True, help_text="MCPServer 名称")
    title = serializers.SerializerMethodField(help_text="MCPServer 中文名/显示名称")
    description = serializers.CharField(read_only=True, help_text="MCPServer 描述")
    is_public = serializers.BooleanField(read_only=True, help_text="MCPServer 是否公开")
    labels = serializers.SerializerMethodField(help_text="MCPServer 标签")
    categories = serializers.SerializerMethodField(help_text="MCPServer 分类列表")
    status = serializers.ChoiceField(
        read_only=True, help_text="MCPServer 状态", choices=MCPServerStatusEnum.get_choices()
    )
    protocol_type = serializers.ChoiceField(
        read_only=True,
        help_text="MCPServer 协议类型",
        choices=MCPServerProtocolTypeEnum.get_choices(),
    )
    oauth2_public_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否开启 OAuth2 公开客户端模式，开启后将会对 bk_app_code=public 的应用进行授权"
    )
    oauth2_personal_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否开启 OAuth2 个人客户端模式，开启后将会对 bk_app_code=personal 的应用进行授权"
    )
    tools = serializers.ListField(child=MCPServerToolOutputSLZ(), help_text="MCPServer 工具列表")
    prompts = serializers.SerializerMethodField(help_text="MCPServer Prompts 列表")
    prompts_count = serializers.SerializerMethodField(help_text="MCPServer Prompts 数量")
    maintainers = serializers.ListField(child=serializers.CharField(), help_text="MCPServer 维护者")
    user_custom_doc = serializers.SerializerMethodField(help_text="用户自定义文档")
    updated_time = serializers.DateTimeField(read_only=True, help_text="更新时间")
    created_time = serializers.DateTimeField(read_only=True, help_text="创建时间")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerRetrieveOutputSLZ"

    def get_title(self, obj) -> str:
        return obj.title if obj.title else obj.name

    def get_labels(self, obj) -> list:
        return self.context.get("labels", [])

    def get_categories(self, obj) -> list:
        return self.context.get("categories", [])

    def get_user_custom_doc(self, obj) -> str:
        return self.context.get("user_custom_doc", "")

    def get_prompts_count(self, obj) -> int:
        prompts_count_map = self.context.get("prompts_count_map", {})
        return prompts_count_map.get(obj.id, 0)

    def get_prompts(self, obj):
        prompts = self.context.get("prompts", [])
        result = []
        for p in prompts:
            prompt_data = dict(p)
            if not prompt_data.get("is_public", False):
                prompt_data["content"] = ""
            result.append(prompt_data)
        return MCPServerPromptOutputSLZ(result, many=True).data


class UserMCPServerRetrieveOutputSLZ(MCPServerRetrieveOutputSLZ):
    guideline = serializers.CharField(read_only=True, help_text="MCPServer 使用指南")

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.v2.open.serializers.UserMCPServerRetrieveOutputSLZ"


class GetDatetimeInputSLZ(serializers.Serializer):
    tz_name = serializers.CharField(required=False, allow_blank=True, help_text="时区名，默认 Asia/Shanghai")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GetDatetimeInputSLZ"


class GetDatetimeOutputSLZ(serializers.Serializer):
    datetime = serializers.CharField(read_only=True, help_text="当前时间")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GetDatetimeOutputSLZ"


class GetCurrentUnixTimestampOutputSLZ(serializers.Serializer):
    unix_timestamp = serializers.IntegerField(read_only=True, help_text="当前时间戳")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GetCurrentUnixTimestampOutputSLZ"


class ParseDatetimeStrToTimestampInputSLZ(serializers.Serializer):
    datetime = serializers.CharField(required=True, help_text="时间字符串")
    datetime_format = serializers.CharField(
        required=False, allow_blank=True, help_text="时间格式，默认 %Y-%m-%d %H:%M:%S, python's datetime format"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.ParseDatetimeStrToTimestampInputSLZ"


class ParseDatetimeStrToTimestampOutputSLZ(serializers.Serializer):
    timestamp = serializers.IntegerField(read_only=True, help_text="时间戳")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.ParseDatetimeStrToTimestampOutputSLZ"


class LogSearchByRequestIdInputSLZ(serializers.Serializer):
    request_id = serializers.CharField(required=True, help_text="请求 ID")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.LogSearchByRequestIdInputSLZ"


class LogSearchByRequestIdOutputSLZ(serializers.Serializer):
    request_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="请求 ID")
    timestamp = serializers.IntegerField(required=False, allow_null=True, help_text="请求时间戳")

    stage = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="环境")
    resource_id = serializers.IntegerField(required=False, allow_null=True, help_text="资源 ID")
    resource_name = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="资源名称")

    app_code = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="应用编码")
    client_ip = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="客户端 IP")
    method = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="请求方法")
    http_host = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="请求域名")
    http_path = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="请求路径")
    params = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="请求参数")
    body = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="请求体")

    backend_scheme = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="后端请求协议")
    backend_method = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="后端请求方法")
    backend_host = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="后端请求域名")
    backend_path = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="后端请求路径")
    response_body = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="响应体")
    status = serializers.IntegerField(required=False, allow_null=True, help_text="响应状态码")

    request_duration = serializers.IntegerField(required=False, allow_null=True, help_text="请求耗时")
    backend_duration = serializers.IntegerField(required=False, allow_null=True, help_text="后端请求耗时")
    llm_summary = serializers.DictField(required=False, allow_null=True, help_text="LLM 调用摘要")

    code_name = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="状态码名称")
    error = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="错误")
    response_desc = serializers.CharField(required=False, allow_null=True, allow_blank=True, help_text="响应描述")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.LogSearchByRequestIdOutputSLZ"


class SkillDeclarationCheckInputSLZ(serializers.Serializer):
    declaration = serializers.CharField(
        max_length=SKILL_PACKAGE_MAX_SIZE,
        trim_whitespace=False,
        help_text="declaration.yaml 的原文",
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.SkillDeclarationCheckInputSLZ"


class SkillDeclarationErrorDetailOutputSLZ(serializers.Serializer):
    code = serializers.SerializerMethodField(help_text="错误码，固定为 INVALID_DECLARATION")
    message = serializers.CharField(read_only=True, help_text="说明")
    file = serializers.CharField(read_only=True, allow_null=True, help_text="文件名，固定为 declaration.yaml")
    field = serializers.CharField(
        read_only=True, allow_null=True, help_text="字段路径，如 orchestration.steps[1].uses；不对应字段时为 null"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.SkillDeclarationErrorDetailOutputSLZ"

    def get_code(self, obj) -> str:
        return "INVALID_DECLARATION"


class SkillListInputSLZ(serializers.Serializer):
    keyword = serializers.CharField(
        allow_blank=True,
        required=False,
        help_text="搜索关键字，不区分大小写，匹配名称、展示名、描述、标签名，以及线上版本调用的网关名和接口名",
    )
    tag = serializers.CharField(allow_blank=True, required=False, help_text="标签名，不区分大小写，精确匹配")
    type = serializers.ChoiceField(
        choices=SkillTypeEnum.get_choices(), required=False, help_text="类型：platform 内置，gateway 网关；不传为全部"
    )
    order_by = serializers.ChoiceField(
        choices=["-published_time", "-download_count", "name"],
        default="-published_time",
        help_text="排序：-published_time 最近发布在前（默认），-download_count 下载数多的在前，name 按名称",
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.SkillListInputSLZ"


class SkillGatewayRefOutputSLZ(serializers.Serializer):
    name = serializers.CharField(read_only=True, help_text="网关名")
    display_name = serializers.CharField(read_only=True, help_text="网关展示名，没填时为网关名")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.SkillGatewayRefOutputSLZ"


class SkillListOutputSLZ(serializers.Serializer):
    skill_id = serializers.CharField(source="code", read_only=True, help_text="Skill 对外 ID，下载时使用")
    type = serializers.CharField(read_only=True, help_text="类型：platform 内置，gateway 网关")
    name = serializers.CharField(read_only=True, help_text="规范名，也是下载包的顶层目录名")
    display_name = SerializerTranslatedField(default_field="display_name_i18n", read_only=True, help_text="展示名")
    description = serializers.CharField(read_only=True, help_text="描述")
    tags = serializers.SerializerMethodField(help_text="标签")
    gateway = serializers.SerializerMethodField(help_text="所属网关，内置 Skill 为 null")
    version = serializers.CharField(source="current_version.version", read_only=True, help_text="线上版本号")
    published_time = serializers.DateTimeField(
        source="current_version.created_time", read_only=True, help_text="线上版本的发布时间"
    )
    related_gateways = serializers.SerializerMethodField(help_text="线上版本调用到的网关")
    download_count = serializers.IntegerField(read_only=True, help_text="下载数")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.SkillListOutputSLZ"

    def get_tags(self, obj) -> List[str]:
        return [tag.name for tag in obj.tags.all()]

    def get_gateway(self, obj) -> Optional[Dict[str, str]]:
        if obj.gateway is None:
            return None
        return SkillGatewayRefOutputSLZ(
            {"name": obj.gateway.name, "display_name": obj.gateway.display_name_or_name}
        ).data

    def get_related_gateways(self, obj) -> List[Dict[str, str]]:
        slz = SkillGatewayRefOutputSLZ(self.context["related_gateways"].get(obj.id, []), many=True)
        return cast("serializers.ListSerializer", slz).data


class SkillDownloadInputSLZ(serializers.Serializer):
    version = serializers.CharField(allow_blank=True, required=False, help_text="版本号，如 1.0.0；不传时下载线上版本")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.SkillDownloadInputSLZ"


class GatewayResourceListInputSLZ(serializers.Serializer):
    keyword = serializers.CharField(
        required=False, allow_blank=True, help_text="搜索关键字，模糊匹配资源 name、description 或标签名称"
    )
    has_openapi_schema = serializers.BooleanField(
        required=False,
        allow_null=True,
        help_text="按是否已声明请求参数过滤，包括声明无请求参数；不传则不过滤",
    )
    fields = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="指定返回的字段列表，逗号分隔，例如 fields=id,name,method；不传默认返回 id 和 name",
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayResourceListInputSLZ"


class GatewayReleasedResourceOutputSLZ(serializers.Serializer):
    """已发布资源详情输出"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    kind = serializers.ChoiceField(
        choices=ResourceKindEnum.get_choices(), read_only=True, default=ResourceKindEnum.STANDARD.value
    )
    method = serializers.CharField(read_only=True)
    path = serializers.CharField(read_only=True)
    schema = serializers.DictField(read_only=True, help_text="参数协议")

    is_deprecated = serializers.BooleanField(default=False, read_only=True, help_text="是否弃用")
    deprecated_note = serializers.CharField(default="", allow_blank=True, read_only=True, help_text="弃用说明")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayReleasedResourceOutputSLZ"


class GatewayReleasedResourceListItemOutputSLZ(serializers.Serializer):
    """已发布资源列表项输出"""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    kind = serializers.ChoiceField(
        choices=ResourceKindEnum.get_choices(), read_only=True, default=ResourceKindEnum.STANDARD.value
    )
    description = SerializerTranslatedField(translated_fields={"en": "description_en"})
    method = serializers.CharField(read_only=True)
    url = serializers.SerializerMethodField()
    match_subpath = serializers.BooleanField(read_only=True)
    enable_websocket = serializers.BooleanField(read_only=True)
    app_verified_required = serializers.BooleanField(read_only=True)
    resource_perm_required = serializers.BooleanField(read_only=True)
    user_verified_required = serializers.BooleanField(read_only=True)
    oauth2_public_client_enabled = serializers.BooleanField(read_only=True)
    oauth2_personal_client_enabled = serializers.BooleanField(read_only=True)

    is_deprecated = serializers.BooleanField(default=False, read_only=True, help_text="是否弃用")
    deprecated_note = serializers.CharField(default="", allow_blank=True, read_only=True, help_text="弃用说明")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayReleasedResourceListItemOutputSLZ"

    def get_url(self, obj):
        return get_resource_url(
            resource_url_tmpl=self.context["resource_url_tmpl"],
            gateway_name=self.context["gateway_name"],
            stage_name=self.context["stage_name"],
            resource_path=get_path_display(obj["path"], obj["match_subpath"]),
        )


@extend_schema_serializer(many=False)
class GatewayReleasedResourceListOutputSLZ(serializers.Serializer):
    count = serializers.IntegerField(read_only=True, help_text="资源数量")
    results = GatewayReleasedResourceListItemOutputSLZ(many=True, read_only=True)

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.GatewayReleasedResourceListOutputSLZ"


class MCPServerBatchQueryInputSLZ(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        help_text="MCPServer ID 列表",
    )
    names = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        help_text="MCPServer 名称列表",
    )
    fields = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="指定返回的字段列表，逗号分隔，如 fields=id,name,title；不传默认返回 id 和 name",
    )

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerBatchQueryInputSLZ"

    def validate(self, attrs):
        if not attrs.get("ids") and not attrs.get("names"):
            raise serializers.ValidationError("ids 和 names 至少提供一个")
        return attrs


class MCPServerBatchQueryOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="MCPServer ID")
    name = serializers.CharField(read_only=True, help_text="MCPServer 名称")
    title = serializers.SerializerMethodField(help_text="MCPServer 中文名/显示名称")
    description = serializers.CharField(read_only=True, help_text="MCPServer 描述")
    categories = serializers.SerializerMethodField(help_text="MCPServer 分类列表")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.MCPServerBatchQueryOutputSLZ"

    def get_title(self, obj) -> str:
        return obj.title if obj.title else obj.name

    def get_categories(self, obj) -> List[Dict[str, str]]:
        return _get_categories_from_context(self.context, obj)


class OAuthProtectedResourceInputSLZ(serializers.Serializer):
    resource = serializers.URLField(required=True, allow_blank=False, help_text="The resource URL")

    class Meta:
        ref_name = "apigateway.apis.v2.open.serializers.OAuthProtectedResourceInputSLZ"
