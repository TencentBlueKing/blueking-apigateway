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
from typing import TYPE_CHECKING, List, Optional

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from openapi_schema_validator import OAS30Validator, OAS31Validator
from openapi_spec_validator.versions import OPENAPIV30, OPENAPIV31
from pydantic import ValidationError as PydanticValidationError
from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

from apigateway.apis.validators import MaxCountPerGatewayValidator
from apigateway.apis.web.constants import ExportTypeEnum
from apigateway.apis.web.mcp_server.serializers import MCPServerBaseSLZ
from apigateway.apis.web.release.serializers import ReleaseStageSLZ
from apigateway.apis.web.resource.validators import (
    BackendPathVarsValidator,
    LowerDashCaseNameDuplicationValidator,
    PathVarsValidator,
)
from apigateway.apps.support.constants import DocLanguageEnum, OpenAPIFormatEnum
from apigateway.biz.constants import MAX_BACKEND_TIMEOUT_IN_SECOND
from apigateway.biz.gateway import GatewayLabelHandler
from apigateway.biz.openapi import ResourceImportChangeTypeEnum
from apigateway.biz.resource import ResourceAuthConfig, ResourceAuthFilterType, ResourceHandler
from apigateway.common.django.validators import NameValidator
from apigateway.common.fields import CurrentGatewayDefault
from apigateway.common.gateway_limits import get_max_resource_count
from apigateway.core.constants import (
    HTTP_METHOD_ANY,
    RESOURCE_METHOD_CHOICES,
    RESOURCE_NAME_PATTERN,
    ResourceKindEnum,
)
from apigateway.core.models import Backend, Gateway, Resource
from apigateway.core.utils import get_path_display
from apigateway.service.contexts import RESOURCE_OAUTH2_CLIENT_FIELDS, ResourceAuthContext
from apigateway.utils.openapi import extract_openapi_parameters_from_path

from .constants import MAX_LABEL_COUNT_PER_RESOURCE, PATH_PATTERN
from .legacy_serializers import LegacyTransformHeadersSLZ, LegacyUpstreamsSLZ

if TYPE_CHECKING:
    from apigateway.apps.plugin.models import PluginConfig

RESOURCE_AUTH_REQUIREMENT_FIELDS = ("auth_verified_required", "app_verified_required", "resource_perm_required")


class ResourceQueryInputSLZ(serializers.Serializer):
    name = serializers.CharField(allow_blank=True, required=False, help_text="资源名称，完整匹配")
    path = serializers.CharField(allow_blank=True, required=False, help_text="资源前端请求路径，完整匹配")
    method = serializers.CharField(allow_blank=True, required=False, help_text="资源请求方法，完整匹配")
    label_ids = serializers.CharField(allow_blank=True, required=False, help_text="标签 ID，多个以逗号 , 分割")
    backend_id = serializers.IntegerField(allow_null=True, required=False, help_text="后端服务 ID")
    backend_name = serializers.CharField(allow_blank=True, required=False, help_text="后端服务名称，完整匹配")
    kind = serializers.ChoiceField(choices=ResourceKindEnum.get_choices(), required=False, help_text="资源类型")
    keyword = serializers.CharField(
        allow_blank=True, required=False, help_text="资源筛选条件，支持模糊匹配资源名称、前端请求路径、资源描述"
    )
    order_by = serializers.ChoiceField(
        choices=["-id", "name", "-name", "path", "-path", "updated_time", "-updated_time"],
        allow_blank=True,
        default="-updated_time",
        help_text="排序字段",
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceQueryInputSLZ"

    def validate_label_ids(self, value):
        if not value:
            return []

        try:
            return [int(x) for x in value.split(",")]
        except ValueError:
            raise serializers.ValidationError(_("标签 ID 请用逗号分割"))


class ResourceListQueryInputSLZ(ResourceQueryInputSLZ):
    auth_type = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="认证方式，多个值用逗号分隔并取并集。none：不认证，app：应用认证，personal：个人令牌，"
        "public：公开客户端，oauth：OAuth 授权",
    )

    # DRF reads a separate Meta class from each serializer.
    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.resource.serializers.ResourceListQueryInputSLZ"

    def validate_auth_type(self, value: str) -> set[ResourceAuthFilterType]:
        if not value:
            return set()

        try:
            return {ResourceAuthFilterType(auth_type.strip()) for auth_type in value.split(",")}
        except ValueError as err:
            raise serializers.ValidationError(_("认证方式仅支持 none、app、personal、public、oauth")) from err


class ResourceListOutputSLZ(serializers.ModelSerializer):
    path = serializers.CharField(source="path_display", read_only=True, help_text="前端请求路径")
    labels = serializers.SerializerMethodField(help_text="标签列表")
    docs = serializers.SerializerMethodField(help_text="资源文档列表")
    backend = serializers.SerializerMethodField(help_text="后端服务")
    has_updated = serializers.SerializerMethodField(help_text="相对上次发布，是否有更新，true：有更新，false：无更新")
    plugin_count = serializers.SerializerMethodField(help_text="插件数量")
    auth_config = serializers.SerializerMethodField(help_text="认证配置")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceListOutputSLZ"
        model = Resource
        fields = [
            "id",
            "name",
            "is_deprecated",
            "deprecated_note",
            "description",
            "kind",
            "method",
            "path",
            "created_time",
            "updated_time",
            "backend",
            "labels",
            "docs",
            "has_updated",
            "plugin_count",
            "auth_config",
        ]
        read_only_fields = fields

        extra_kwargs = {
            "id": {
                "help_text": "资源 ID",
            },
            "name": {
                "help_text": "资源名称",
            },
            "description": {
                "help_text": "资源描述",
            },
            "method": {
                "help_text": "资源请求方法",
            },
            "created_time": {
                "help_text": "资源创建时间",
            },
            "updated_time": {
                "help_text": "资源更新时间",
            },
        }

    def get_backend(self, obj):
        proxy = self.context["proxies"][obj.id]
        backend = self.context["backends"][proxy.backend_id]
        return {
            "id": backend.id,
            "name": backend.name,
            "kind": backend.kind,
        }

    def get_labels(self, obj):
        return self.context["labels"].get(obj.id, [])

    def get_docs(self, obj):
        return self.context["docs"].get(obj.id, [])

    def get_has_updated(self, obj):
        latest_version_created_time = self.context["latest_version_created_time"]
        # FIXME: only true when released and updated_time > latest_version_created_time
        if not latest_version_created_time:
            return False

        return latest_version_created_time < obj.updated_time

    def get_plugin_count(self, obj):
        return self.context["plugin_counts"].get(obj.id, 0)

    def get_auth_config(self, obj):
        return self.context["auth_configs"][obj.id]


class ResourceAuthConfigSLZ(serializers.Serializer):
    auth_verified_required = serializers.BooleanField(
        required=False, help_text="是否需要认证用户，true：需要，false：不需要"
    )
    app_verified_required = serializers.BooleanField(
        required=False, help_text="是否需要认证应用，true：需要，false：不需要"
    )
    resource_perm_required = serializers.BooleanField(
        required=False, help_text="是否需要校验资源权限，true：需要，false：不需要"
    )
    oauth2_public_client_enabled = serializers.BooleanField(
        required=False, help_text="是否允许 OAuth2 public client 调用"
    )
    oauth2_personal_client_enabled = serializers.BooleanField(
        required=False, help_text="是否允许 OAuth2 personal client 调用"
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceAuthConfigSLZ"

    def validate(self, attrs):
        self._validate_auth_config(attrs)
        return attrs

    @staticmethod
    def _validate_auth_config(attrs):
        try:
            ResourceAuthConfig.model_validate(attrs)
        except PydanticValidationError as err:
            raise serializers.ValidationError(err.errors()[0]["msg"]) from err


class HttpBackendConfigSLZ(serializers.Serializer):
    method = serializers.ChoiceField(choices=RESOURCE_METHOD_CHOICES, help_text="请求方法")
    path = serializers.RegexField(PATH_PATTERN, help_text="请求路径")
    match_subpath = serializers.BooleanField(required=False, help_text="是否匹配所有子路径")
    timeout = serializers.IntegerField(
        max_value=MAX_BACKEND_TIMEOUT_IN_SECOND, min_value=0, required=False, help_text="超时时间"
    )
    # 1.13 版本：兼容旧版 (api_version=0.1) 资源 yaml 通过 openapi 导入
    legacy_upstreams = LegacyUpstreamsSLZ(
        allow_null=True, required=False, help_text="旧版 upstreams，管理端不需要处理"
    )
    legacy_transform_headers = LegacyTransformHeadersSLZ(
        allow_null=True, required=False, help_text="旧版 transform_headers，管理端不需要处理"
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.HttpBackendConfigSLZ"


class HttpBackendSLZ(serializers.Serializer):
    id = serializers.IntegerField(help_text="后端服务 ID")
    config = serializers.DictField(default=dict, required=False, help_text="后端配置")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.HttpBackendSLZ"


class OpenapiSchemaSLZ(serializers.Serializer):
    version = serializers.CharField(required=False, allow_null=True, max_length=256, help_text="OpenAPI schema 版本")
    none_schema = serializers.BooleanField(required=False, allow_null=True, help_text="是否有无schema")
    request_body = serializers.DictField(source="requestBody", required=False, allow_null=True, help_text="body参数")
    responses = serializers.DictField(required=False, allow_null=True, help_text="response参数")
    parameters = serializers.ListField(
        required=False, allow_empty=True, child=serializers.DictField(), help_text="请求参数列表"
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.OpenapiSchemaSLZ"

    def validate(self, attrs):
        # 如果 none_schema 为 True，则不需要校验其他参数
        if attrs.get("none_schema"):
            return attrs
        # 校验 request_body
        version = attrs.get("version", str(OPENAPIV30))
        validator = OAS31Validator if version == str(OPENAPIV31) else OAS30Validator
        # 暂时只校验 request_body
        if attrs.get("request_body"):
            if "content" not in attrs:
                raise serializers.ValidationError(_("request_body 必须包含 content"))
            # 校验 content
            for content_type, schema in attrs["request_body"]["content"].items():
                if content_type not in ["application/json"]:
                    raise serializers.ValidationError(_("content_type 目前只支持： application/json"))
                validator.check_schema(schema=schema)
        return attrs


class ResourceInputSLZ(serializers.ModelSerializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    name = serializers.RegexField(
        RESOURCE_NAME_PATTERN,
        max_length=256,
        required=True,
        help_text="资源名称",
        validators=[NameValidator()],
    )
    path = serializers.RegexField(PATH_PATTERN, max_length=2048, help_text="前端请求路径")
    auth_config = ResourceAuthConfigSLZ(help_text="认证配置")
    backend = HttpBackendSLZ(help_text="后端服务")
    kind = serializers.ChoiceField(choices=ResourceKindEnum.get_choices(), required=False, help_text="资源类型")
    label_ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=True,
        required=False,
        max_length=MAX_LABEL_COUNT_PER_RESOURCE,
        help_text="标签 ID 列表",
    )
    openapi_schema = OpenapiSchemaSLZ(default=dict, allow_null=True, help_text="OpenAPI Schema")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceInputSLZ"
        model = Resource
        fields = [
            "gateway",
            # 基本信息
            "kind",
            "name",
            "description",
            "description_en",
            "method",
            "path",
            "match_subpath",
            "enable_websocket",
            "is_public",
            "allow_apply_permission",
            # 认证配置
            "auth_config",
            # 资源后端
            "backend",
            # 标签
            "label_ids",
            # OpenAPI Schema
            "openapi_schema",
        ]
        lookup_field = "id"

        extra_kwargs = {
            "description": {
                "help_text": "资源描述",
            },
            "description_en": {
                "help_text": "资源英文描述，根据网关功能开关 ENABLE_I18N_SUPPORT 判断是否允许编辑此字段",
            },
            "method": {
                "help_text": "资源请求方法",
            },
            "match_subpath": {
                "help_text": "是否匹配所有子路径",
            },
            "enable_websocket": {
                "help_text": "是否启用 websocket",
            },
            "is_public": {
                "help_text": "是否公开，true：公开，false：不公开",
            },
            "allow_apply_permission": {
                "help_text": "是否允许应用在开发者中心申请访问资源的权限",
            },
        }

        validators = [
            MaxCountPerGatewayValidator(
                Resource,
                max_count_callback=lambda gateway: get_max_resource_count(gateway.name),
                message=gettext_lazy("每个网关最多创建 {max_count} 个资源。"),
            ),
            UniqueTogetherValidator(
                queryset=Resource.objects.all(),
                fields=["gateway", "name"],
                message=gettext_lazy("网关下资源名称已经存在。"),
            ),
            UniqueTogetherValidator(
                queryset=Resource.objects.all(),
                fields=["gateway", "method", "path"],
                message=gettext_lazy("网关前端配置中，请求方法+请求路径已经存在。"),
            ),
            LowerDashCaseNameDuplicationValidator(),
            PathVarsValidator(),
            BackendPathVarsValidator(),
        ]

    def validate_description_en(self, value) -> Optional[str]:
        # description_en 为 None 时，文档中描述会展示 description 内容，
        # 因此，前端未传入有效 description_en 时，将其设置为 None
        return value or None

    def validate(self, attrs):
        if self.instance:
            # 更新时，未传的认证与公开配置保留当前存储值，而不是取创建时的缺省值
            current_auth_config = ResourceAuthContext().get_config_for_resource(self.instance)
            auth_config = attrs["auth_config"]
            for field_name in RESOURCE_AUTH_REQUIREMENT_FIELDS:
                if field_name in current_auth_config:
                    auth_config.setdefault(field_name, current_auth_config[field_name])
            for field_name in RESOURCE_OAUTH2_CLIENT_FIELDS:
                auth_config.setdefault(field_name, getattr(self.instance, field_name))
            for field_name in ("is_public", "allow_apply_permission"):
                attrs.setdefault(field_name, getattr(self.instance, field_name))
            ResourceAuthConfigSLZ._validate_auth_config(auth_config)

        self._validate_method(attrs["gateway"], attrs["path"], attrs["method"])
        self._validate_openapi_schema(attrs)

        kind = attrs.get(
            "kind",
            self.instance.kind if self.instance else ResourceKindEnum.STANDARD.value,
        )
        if self.instance and kind != self.instance.kind:
            raise serializers.ValidationError({"kind": _("资源类型创建后不能修改。")})

        attrs["resource"] = self.instance
        attrs["kind"] = kind

        backend_input = attrs["backend"]
        backend = self._validate_backend_id(attrs["gateway"], backend_input["id"])
        if backend.kind != kind:
            raise serializers.ValidationError({"backend": _("资源类型与后端服务类型不匹配。")})

        if kind == ResourceKindEnum.AI.value:
            attrs.setdefault("match_subpath", False)
            attrs.setdefault("enable_websocket", False)
            self._validate_ai_resource(attrs, backend_input["config"])
            attrs["backend_config"] = None
        else:
            if self.instance:
                attrs.setdefault("enable_websocket", self.instance.enable_websocket)
            config_slz = HttpBackendConfigSLZ(data=backend_input["config"])
            config_slz.is_valid(raise_exception=True)
            backend_input["config"] = config_slz.validated_data
            self._validate_match_subpath(attrs)
            attrs["backend_config"] = config_slz.validated_data

        # NOTE: 使用 backend 对象覆盖了原有的 backend 输入数据
        attrs["backend"] = backend

        return attrs

    def _validate_ai_resource(self, data, backend_config):
        if not data["gateway"].is_ai_gateway:
            raise serializers.ValidationError({"kind": _("普通网关不支持模型代理 API。")})
        if data["method"] != "POST":
            raise serializers.ValidationError({"method": _("模型代理 API 仅支持 POST 方法。")})
        if data.get("match_subpath", False):
            raise serializers.ValidationError({"match_subpath": _("模型代理 API 不支持匹配子路径。")})
        if data.get("enable_websocket", False):
            raise serializers.ValidationError({"enable_websocket": _("模型代理 API 不支持 WebSocket。")})
        if backend_config:
            raise serializers.ValidationError({"backend": _("模型代理 API 不支持普通后端配置。")})

    def _validate_method(self, gateway: Gateway, path: str, method: str):
        """
        校验资源请求方法
        - 如果请求方法 method 为 ANY，则相同 path 下不能存在其他资源
        - 如果请求方法 method 不为 ANY，则校验 path 下不能存在 method 为 ANY 的资源
        """
        queryset = Resource.objects.filter(gateway_id=gateway.id, path=path)
        queryset = self._exclude_current_instance(queryset)

        if method == HTTP_METHOD_ANY:
            if queryset.exists():
                raise serializers.ValidationError(
                    _("当前请求方法为 {method}，但相同请求路径下，其它请求方法已存在。").format(method=method)
                )

        elif queryset.filter(method=HTTP_METHOD_ANY).exists():
            raise serializers.ValidationError(
                _("当前请求方法为 {method}，但相同请求路径下，请求方法 {method_any} 已存在。").format(
                    method=method,
                    method_any=HTTP_METHOD_ANY,
                )
            )

    def _validate_openapi_schema(self, data):
        if not data.get("openapi_schema"):
            return

        if "none_schema" in data.get("openapi_schema") and data.get("openapi_schema").get("none_schema") is True:
            return

        openapi_schema = data.get("openapi_schema")
        request_body = openapi_schema.get("requestBody")
        parameters = openapi_schema.get("parameters")
        if not request_body and not parameters:
            raise serializers.ValidationError(_("OpenAPI Schema 中必须包含 requestBody 或者 parameters。"))

    def _validate_match_subpath(self, data):
        if data.get("match_subpath", False) != data["backend"]["config"].get("match_subpath", False):
            raise serializers.ValidationError(
                _("资源前端配置中的【匹配所有子路径】与后端配置中的【追加匹配的子路径】值必须相同。")
            )

    def _exclude_current_instance(self, queryset):
        if self.instance is not None:
            return queryset.exclude(pk=self.instance.pk)
        return queryset

    def _validate_backend_id(self, gateway: Gateway, backend_id: int) -> Backend:
        try:
            return Backend.objects.get(gateway=gateway, id=backend_id)
        except Backend.DoesNotExist:
            raise serializers.ValidationError(_("后端服务 (id={id}) 不存在。").format(id=backend_id))

    def validate_label_ids(self, value):
        gateway = self.context["gateway"]
        not_exist_ids = set(value) - set(GatewayLabelHandler.get_valid_ids(gateway.id, value))
        if not_exist_ids:
            raise serializers.ValidationError(_("标签不存在，id={ids}").format(ids=", ".join(map(str, not_exist_ids))))

        return value


class ResourceOutputSLZ(serializers.ModelSerializer):
    auth_config = serializers.SerializerMethodField(help_text="认证配置")
    backend = serializers.SerializerMethodField(help_text="后端服务")
    labels = serializers.SerializerMethodField(help_text="标签列表")
    schema = serializers.SerializerMethodField(help_text="参数协议")
    released_stages = serializers.SerializerMethodField(help_text="已使用的环境列表")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceOutputSLZ"
        model = Resource
        fields = [
            "id",
            "name",
            "is_deprecated",
            "deprecated_note",
            "description",
            "description_en",
            "kind",
            "method",
            "path",
            "match_subpath",
            "enable_websocket",
            "is_public",
            "allow_apply_permission",
            "auth_config",
            "backend",
            "labels",
            "schema",
            "released_stages",
        ]
        read_only_fields = fields

        extra_kwargs = {
            "id": {
                "help_text": "资源 ID",
            },
            "name": {
                "help_text": "资源名称",
            },
            "description": {
                "help_text": "资源描述",
            },
            "description_en": {
                "help_text": "资源英文描述",
            },
            "method": {
                "help_text": "请求方法",
            },
            "path": {
                "help_text": "请求路径",
            },
            "match_subpath": {
                "help_text": "是否匹配所有子路径",
            },
            "enable_websocket": {
                "help_text": "是否启用 websocket",
            },
            "is_public": {
                "help_text": "是否公开",
            },
            "allow_apply_permission": {
                "help_text": "是否允许应用在开发者中心申请访问资源的权限",
            },
        }

    def get_auth_config(self, obj):
        return self.context["auth_config"]

    def get_backend(self, obj):
        return {
            "id": self.context["proxy"].backend_id,
            "config": self.context["proxy"].config,
        }

    def get_labels(self, obj):
        return self.context["labels"].get(obj.id, [])

    def get_schema(self, obj):
        resource_schema = self.context["resource_id_to_schema"].get(obj.id)
        if resource_schema:
            return resource_schema.schema
        # 填充路径参数
        parameters = extract_openapi_parameters_from_path(obj.path)
        return {"parameters": parameters}

    def get_released_stages(self, obj):
        return self.context.get("released_stages", [])


class ResourceBatchUpdateInputSLZ(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(min_value=1), help_text="资源 ID 列表")
    is_public = serializers.BooleanField(help_text="是否公开，true：公开，false：不公开")
    allow_apply_permission = serializers.BooleanField(help_text="是否允许应用在开发者中心申请访问资源的权限")
    is_update_labels = serializers.BooleanField(
        help_text="是否批量修改标签，true:需要批量修改标签，false：不批量修改标签", required=False, default=False
    )
    label_ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=True,
        required=False,
        max_length=MAX_LABEL_COUNT_PER_RESOURCE,
        help_text="标签 ID 列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceBatchUpdateInputSLZ"

    def validate_ids(self, value):
        gateway_id = self.context["gateway_id"]
        not_exist_ids = set(value) - set(ResourceHandler.get_valid_ids(gateway_id, value))
        if not_exist_ids:
            raise serializers.ValidationError(_("资源不存在，id={ids}").format(ids=", ".join(map(str, not_exist_ids))))

        return value

    def validate(self, attrs):
        if not attrs["is_update_labels"] or "label_ids" not in attrs:
            return attrs

        gateway_id = self.context["gateway_id"]
        value = attrs["label_ids"]
        not_exist_ids = set(value) - set(GatewayLabelHandler.get_valid_ids(gateway_id, value))
        if not_exist_ids:
            raise serializers.ValidationError(
                {"label_ids": _("标签不存在，id={ids}").format(ids=", ".join(map(str, not_exist_ids)))}
            )

        return attrs


class ResourceBatchDestroyInputSLZ(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(min_value=1), help_text="资源 ID 列表")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceBatchDestroyInputSLZ"

    def validate_ids(self, value):
        gateway_id = self.context["gateway_id"]
        not_exist_ids = set(value) - set(ResourceHandler.get_valid_ids(gateway_id, value))
        if not_exist_ids:
            raise serializers.ValidationError(_("资源不存在，id={ids}").format(ids=", ".join(map(str, not_exist_ids))))

        return value


class ResourceDeleteCheckOutputSLZ(serializers.Serializer):
    resource_id = serializers.IntegerField(read_only=True, help_text="资源 ID")
    resource_name = serializers.CharField(read_only=True, help_text="资源名称")
    tool_name = serializers.CharField(read_only=True, help_text="MCP 工具名称")
    mcp_server = MCPServerBaseSLZ(read_only=True, help_text="MCP Server")
    stage = ReleaseStageSLZ(read_only=True, help_text="环境")


class ResourceDeprecationInputSLZ(serializers.Serializer):
    is_deprecated = serializers.BooleanField(help_text="是否弃用")
    deprecated_note = serializers.CharField(default="", allow_blank=True, max_length=2048, help_text="弃用说明")

    def validate(self, attrs):
        if not attrs["is_deprecated"]:
            attrs["deprecated_note"] = ""
        return attrs


class ResourceLabelUpdateInputSLZ(serializers.Serializer):
    label_ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=True,
        max_length=MAX_LABEL_COUNT_PER_RESOURCE,
        help_text="标签 ID 列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceLabelUpdateInputSLZ"

    def validate_label_ids(self, value):
        gateway_id = self.context["gateway_id"]
        not_exist_ids = set(value) - set(GatewayLabelHandler.get_valid_ids(gateway_id, value))
        if not_exist_ids:
            raise serializers.ValidationError(_("标签不存在，id={ids}").format(ids=", ".join(map(str, not_exist_ids))))

        return value


class PluginConfigImportSLZ(serializers.Serializer):
    type = serializers.CharField(help_text="插件类型")
    yaml = serializers.CharField(allow_blank=True, help_text="插件 yaml 格式配置")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.PluginConfigImportSLZ"


class ResourceDataImportSLZ(serializers.ModelSerializer):
    name = serializers.RegexField(
        RESOURCE_NAME_PATTERN,
        max_length=256,
        required=True,
        help_text="资源名称",
        validators=[NameValidator()],
    )
    path = serializers.RegexField(PATH_PATTERN, max_length=2048, help_text="请求路径")
    auth_config = ResourceAuthConfigSLZ(help_text="认证配置")
    kind = serializers.ChoiceField(
        choices=ResourceKindEnum.get_choices(), default=ResourceKindEnum.STANDARD.value, help_text="资源类型"
    )
    backend_name = serializers.CharField(help_text="后端服务名称")
    backend_config = HttpBackendConfigSLZ(required=False, allow_null=True, help_text="后端配置")
    labels = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=True,
        required=False,
        max_length=MAX_LABEL_COUNT_PER_RESOURCE,
        help_text="标签列表",
    )
    plugin_configs = serializers.ListField(
        child=PluginConfigImportSLZ(),
        allow_empty=True,
        allow_null=True,
        required=False,
        help_text="插件配置列表",
    )
    openapi_schema = serializers.DictField(allow_empty=True, required=False)

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceDataImportSLZ"
        model = Resource
        fields = [
            # 基本信息
            "kind",
            "name",
            "is_deprecated",
            "deprecated_note",
            "description",
            "description_en",
            "method",
            "path",
            "match_subpath",
            "enable_websocket",
            "is_public",
            "allow_apply_permission",
            # 认证配置
            "auth_config",
            # 后端配置
            "backend_name",
            "backend_config",
            # 标签
            "labels",
            # 插件配置
            "plugin_configs",
            # 接口协议
            "openapi_schema",
        ]

        extra_kwargs = {
            "description": {
                "help_text": "资源描述",
            },
            "description_en": {
                "help_text": "资源英文描述",
            },
            "method": {
                "help_text": "请求方法",
            },
            "path": {
                "help_text": "请求路径",
            },
            "match_subpath": {
                "help_text": "是否匹配所有子路径",
            },
            "enable_websocket": {
                "help_text": "是否启用 websocket",
            },
            "is_public": {
                "help_text": "是否公开",
            },
            "allow_apply_permission": {
                "help_text": "是否允许应用在开发者中心申请访问资源的权限",
            },
        }

        validators = [
            PathVarsValidator(),
            BackendPathVarsValidator(),
        ]

    def validate_description_en(self, value) -> Optional[str]:
        # description_en 为 None 时，文档中描述会展示 description 内容，
        # 因此，前端未传入有效 description_en 时，将其设置为 None
        return value or None

    def validate(self, attrs):
        if attrs["kind"] == ResourceKindEnum.AI.value:
            if attrs["method"] != "POST" or attrs.get("match_subpath", False) or attrs.get("enable_websocket", False):
                raise serializers.ValidationError({"kind": _("模型代理 API 配置不合法。")})
            if attrs.get("backend_config"):
                raise serializers.ValidationError({"backend_config": _("模型代理 API 不支持普通后端配置。")})
        elif attrs.get("backend_config") is None:
            raise serializers.ValidationError({"backend_config": _("普通 API 必须配置后端请求信息。")})

        gateway = self.context.get("gateway")
        if gateway:
            if attrs["kind"] == ResourceKindEnum.AI.value and not gateway.is_ai_gateway:
                raise serializers.ValidationError({"kind": _("普通网关不支持模型代理 API。")})
            try:
                backend = Backend.objects.get(gateway=gateway, name=attrs["backend_name"])
            except Backend.DoesNotExist:
                raise serializers.ValidationError({"backend_name": _("后端服务不存在。")}) from None
            if backend.kind != attrs["kind"]:
                raise serializers.ValidationError({"backend_name": _("资源类型与后端服务类型不匹配。")})
        return attrs


class ResourceImportInputSLZ(serializers.Serializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    import_resources = serializers.ListField(
        child=ResourceDataImportSLZ(),
        allow_null=True,
        required=False,
        help_text="导入的资源列表",
    )
    doc_language = serializers.ChoiceField(
        choices=DocLanguageEnum.get_choices(),
        allow_blank=True,
        required=False,
        help_text="文档语言，en: 英文，zh: 中文",
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceImportInputSLZ"


class ResourceImportDocPreviewInputSLZ(serializers.Serializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    review_resource = ResourceDataImportSLZ(required=True, help_text="要预览的资源")
    doc_language = serializers.ChoiceField(
        choices=DocLanguageEnum.get_choices(),
        allow_blank=True,
        required=False,
        help_text="文档语言，en: 英文，zh: 中文",
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceImportDocPreviewInputSLZ"

    def validate_review_resource(self, value):
        if value.get("method") == HTTP_METHOD_ANY:
            raise serializers.ValidationError(_("ANY的资源不支持文档预览"))
        return value


class ResourceImportCheckInputSLZ(serializers.Serializer):
    content = serializers.CharField(allow_blank=False, required=True, help_text="导入内容，yaml/json 格式字符串")
    include_change_type = serializers.BooleanField(
        default=False, help_text="是否返回资源配置变化类型，不包含 Markdown 文档和 Schema 版本变化，默认不返回"
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceImportCheckInputSLZ"


class ResourceImportCheckFailOutputSLZ(serializers.Serializer):
    message = serializers.CharField(read_only=True, help_text="check失败信息")
    json_path = serializers.CharField(read_only=True, help_text="对应的path")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceImportCheckFailOutputSLZ"


class ResourceImportInfoSLZ(serializers.Serializer):
    id = serializers.SerializerMethodField(help_text="资源 ID")
    change_type = serializers.ChoiceField(
        choices=ResourceImportChangeTypeEnum.get_choices(),
        required=False,
        help_text="仅 include_change_type=true 时返回：add 新增，update 更新，unchanged 配置未变化；不比较 Markdown 文档和 Schema 版本，跳过导入时需单独处理版本变化",
    )
    name = serializers.CharField(read_only=True, help_text="资源名称")
    kind = serializers.ChoiceField(choices=ResourceKindEnum.get_choices(), help_text="资源类型")
    description = serializers.CharField(read_only=True, help_text="资源描述")
    description_en = serializers.CharField(help_text="资源英文描述")
    method = serializers.CharField(read_only=True, help_text="请求方法")
    path = serializers.CharField(help_text="请求路径")
    path_display = serializers.SerializerMethodField(required=False, help_text="请求路径(需要体现是否匹配所有子路径)")
    match_subpath = serializers.BooleanField(help_text="是否匹配所有子路径")
    enable_websocket = serializers.BooleanField(help_text="是否启用 websocket")
    is_deprecated = serializers.BooleanField(default=False, help_text="是否弃用")
    deprecated_note = serializers.CharField(default="", allow_blank=True, help_text="弃用说明")
    is_public = serializers.BooleanField(help_text="是否公开")
    allow_apply_permission = serializers.BooleanField(help_text="是否允许应用在开发者中心申请访问资源的权限")

    doc = serializers.SerializerMethodField(help_text="资源文档列表，zh和en")
    auth_config = ResourceAuthConfigSLZ(help_text="认证配置")
    backend = serializers.SerializerMethodField(help_text="后端服务")
    labels = serializers.SerializerMethodField(help_text="参数协议")
    openapi_schema = serializers.SerializerMethodField(help_text="参数协议")
    plugin_configs = serializers.ListField(
        child=PluginConfigImportSLZ(),
        allow_empty=True,
        allow_null=True,
        required=False,
        help_text="插件配置列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceImportInfoSLZ"

    def to_representation(self, instance):
        data = super().to_representation(instance)
        change_types = self.context.get("change_types")
        if change_types is not None:
            data["change_type"] = change_types[instance.name]
        return data

    def get_id(self, obj):
        return obj.resource and obj.resource.id

    def get_path_display(self, obj):
        return get_path_display(obj.path, obj.match_subpath)

    def get_doc(self, obj):
        resource_id = self.get_id(obj)
        return self.context["docs"].get(resource_id, [])

    def get_backend(self, obj):
        if obj.kind == ResourceKindEnum.AI.value:
            return {"name": obj.backend.name, "config": None}
        assert obj.backend_config
        return {
            "name": obj.backend.name,
            "config": {
                "method": obj.backend_config.method,
                "path": obj.backend_config.path,
                "match_subpath": obj.backend_config.match_subpath,
                "timeout": obj.backend_config.timeout,
            },
        }

    def get_labels(self, obj):
        return obj.metadata.get("labels", [])

    def get_openapi_schema(self, obj):
        return obj.openapi_schema


class ResourceExportInputSLZ(serializers.Serializer):
    export_type = serializers.ChoiceField(
        choices=ExportTypeEnum.get_choices(),
        help_text="值为 all，不需其它参数；值为 filtered，支持 query/path/method/label_name 参数；值为 selected，支持 resource_ids 参数",
    )
    file_type = serializers.ChoiceField(
        choices=OpenAPIFormatEnum.get_choices(),
        default=OpenAPIFormatEnum.YAML.value,
        help_text="导出的文件类型，如 yaml/json",
    )
    resource_filter_condition = ResourceQueryInputSLZ(
        required=False, help_text="资源筛选条件，export_type 为 filtered 时，应提供当前的筛选条件"
    )
    resource_ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=True,
        required=False,
        help_text="导出的资源 ID 列表，export_type 为 selected 时，应提供当前选择的资源 ID 列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceExportInputSLZ"


class ResourceExportOutputSLZ(serializers.Serializer):
    name = serializers.CharField(help_text="资源名称")
    kind = serializers.CharField(help_text="资源类型")
    description = serializers.CharField(help_text="资源描述")
    description_en = serializers.CharField(help_text="资源英文描述")
    method = serializers.CharField(help_text="请求方法")
    path = serializers.CharField(help_text="请求路径")
    match_subpath = serializers.BooleanField(help_text="是否匹配所有子路径")
    enable_websocket = serializers.BooleanField(help_text="是否启用 websocket")
    is_deprecated = serializers.BooleanField(default=False, help_text="是否弃用")
    deprecated_note = serializers.CharField(default="", allow_blank=True, help_text="弃用说明")
    is_public = serializers.BooleanField(help_text="是否公开")
    allow_apply_permission = serializers.BooleanField(help_text="是否允许应用在开发者中心申请访问资源的权限")

    labels = serializers.SerializerMethodField(help_text="标签列表")
    backend = serializers.SerializerMethodField(help_text="后端服务")
    plugin_configs = serializers.SerializerMethodField(help_text="插件配置")
    auth_config = serializers.SerializerMethodField(help_text="认证配置")
    openapi_schema = serializers.SerializerMethodField(help_text="参数协议")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceExportOutputSLZ"

    def get_labels(self, obj):
        labels = self.context["labels"].get(obj.id, [])
        return [label["name"] for label in labels]

    def get_backend(self, obj):
        proxy = self.context["proxies"][obj.id]
        return {
            "name": self.context["backends"][proxy.backend_id].name,
            "config": proxy.config,
        }

    def get_auth_config(self, obj):
        return self.context["auth_configs"][obj.id]

    def get_plugin_configs(self, obj) -> List[PluginConfig]:
        return [binding.config for binding in self.context["resource_id_to_plugin_bindings"].get(obj.id, [])]

    def get_openapi_schema(self, obj):
        schema = self.context["resource_id_to_schema"].get(obj.id)
        if schema:
            return schema.schema
        return {}


class BackendPathCheckInputSLZ(serializers.Serializer):
    path = serializers.RegexField(
        PATH_PATTERN,
        label="请求路径",
        required=False,
        allow_blank=True,
        error_messages={
            "invalid": gettext_lazy("斜线(/)开头的合法URL路径，不包含http(s)开头的域名。"),
        },
        help_text="请求路径",
    )
    backend_id = serializers.IntegerField(help_text="后端服务 ID")
    backend_path = serializers.RegexField(
        PATH_PATTERN,
        label="Path",
        error_messages={
            "invalid": gettext_lazy("斜线(/)开头的合法URL路径，不包含http(s)开头的域名。"),
        },
        help_text="后端服务的 path",
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.BackendPathCheckInputSLZ"

        validators = [
            BackendPathVarsValidator(check_stage_vars_exist=True),
        ]

    def to_internal_value(self, data):
        data = super().to_internal_value(data)
        data["backend_config"] = {"path": data["backend_path"]}
        return data


class BackendPathCheckOutputSLZ(serializers.Serializer):
    stage = serializers.DictField(read_only=True, help_text="环境信息")
    backend_urls = serializers.ListField(
        child=serializers.CharField(read_only=True), allow_empty=True, help_text="后端地址列表"
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.BackendPathCheckOutputSLZ"


class ResourceWithVerifiedUserRequiredOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="资源 ID")
    name = serializers.CharField(read_only=True, help_text="资源名称")
    kind = serializers.ChoiceField(choices=ResourceKindEnum.get_choices(), read_only=True, help_text="资源类型")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourceWithVerifiedUserRequiredOutputSLZ"


class ResourcePathConflictCheckInputSLZ(serializers.Serializer):
    method = serializers.ChoiceField(choices=RESOURCE_METHOD_CHOICES, help_text="请求方法")
    path = serializers.RegexField(PATH_PATTERN, max_length=2048, help_text="请求路径")
    resource_id = serializers.IntegerField(required=False, min_value=1, help_text="编辑时排除的当前资源 ID")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourcePathConflictCheckInputSLZ"
        validators = [PathVarsValidator()]


class ResourcePathConflictResourceOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True, read_only=True, help_text="资源 ID；待新增资源为 null")
    name = serializers.CharField(allow_blank=True, read_only=True, help_text="资源名称；待新增资源为空")
    method = serializers.CharField(read_only=True, help_text="请求方法")
    path = serializers.CharField(read_only=True, help_text="原始请求路径")
    normalized_path = serializers.CharField(read_only=True, help_text="归一化请求路径")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourcePathConflictResourceOutputSLZ"


class ResourcePathConflictGroupOutputSLZ(serializers.Serializer):
    resources_truncated = serializers.BooleanField(read_only=True, help_text="本组是否存在未返回的资源")
    method = serializers.ChoiceField(
        choices=RESOURCE_METHOD_CHOICES, read_only=True, help_text="冲突请求方法；纯 ANY 资源的重复冲突组合并为 ANY"
    )
    type = serializers.ChoiceField(
        choices=["normalized_path", "literal_parameter"], read_only=True, help_text="路径重叠类型"
    )
    resources = ResourcePathConflictResourceOutputSLZ(
        many=True, read_only=True, help_text="最多 50 条资源；整段字面量与参数重叠，非所有资源两两重叠"
    )

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourcePathConflictGroupOutputSLZ"


class ResourcePathConflictBaseSLZ(serializers.Serializer):
    has_conflicts = serializers.BooleanField(
        read_only=True, help_text="是否发现支持范围内的路径重叠；false 不保证实际路由无重叠"
    )
    conflicts = ResourcePathConflictGroupOutputSLZ(many=True, read_only=True, help_text="最多返回 200 个冲突组")
    truncated = serializers.BooleanField(read_only=True, help_text="是否存在未返回的冲突组；恰好 200 个时为 false")

    class Meta:
        ref_name = "apigateway.apis.web.resource.serializers.ResourcePathConflictBaseSLZ"


class ResourcePathConflictListOutputSLZ(ResourcePathConflictBaseSLZ):
    # DRF reads a separate Meta class from each serializer.
    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.resource.serializers.ResourcePathConflictListOutputSLZ"


class ResourcePathConflictCheckOutputSLZ(ResourcePathConflictBaseSLZ):
    # DRF reads a separate Meta class from each serializer.
    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.resource.serializers.ResourcePathConflictCheckOutputSLZ"
