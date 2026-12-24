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
from typing import Optional

from django.conf import settings
from django.utils.translation import gettext as _
from django.utils.translation.trans_null import gettext_lazy
from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

from apigateway.apis.v2.validators import validate_comma_separated_ints, validate_comma_separated_names
from apigateway.apis.validate import validate_ai_backend_config, validate_gateway_display_name
from apigateway.apis.validators import (
    BKAppCodeListValidator,
    GatewayAPIDocMaintainerValidator,
    MaxCountPerGatewayValidator,
    MCPServerValidator,
    ResourceVersionValidator,
    SchemeHostInputValidator,
    StageVarsValidator,
    UpstreamValidator,
    UserManagedBKAppCodeListValidator,
    UserManagedBKAppCodeValidator,
)
from apigateway.apps.mcp_server.constants import (
    MCPServerProtocolTypeEnum,
    MCPServerStatusEnum,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerCategory
from apigateway.apps.permission.constants import (
    FORMATTED_TO_DB_GRANT_DIMENSION,
    FormattedGrantDimensionEnum,
    GrantDimensionEnum,
)
from apigateway.apps.support.constants import DocLanguageEnum, ProgrammingLanguageEnum
from apigateway.biz.constants import MAX_BACKEND_TIMEOUT_IN_SECOND
from apigateway.biz.gateway import GatewayHandler
from apigateway.biz.mcp_server import MCPServerHandler
from apigateway.biz.stage import StageHandler, StageSyncHandler
from apigateway.common.constants import (
    DOMAIN_PATTERN,
    GATEWAY_NAME_PATTERN,
    SEMVER_PATTERN,
    CallSourceTypeEnum,
    GatewayAPIDocMaintainerTypeEnum,
)
from apigateway.common.django.validators import FileSizeValidator, NameValidator
from apigateway.common.fields import CurrentGatewayDefault
from apigateway.common.i18n.field import SerializerTranslatedField
from apigateway.common.mixins.serializers import ExtensibleFieldMixin
from apigateway.core.constants import (
    DEFAULT_BACKEND_NAME,
    DEFAULT_LB_HOST_WEIGHT,
    STAGE_NAME_PATTERN,
    GatewayKindEnum,
    GatewayStatusEnum,
    GatewaySyncKindEnum,
    GatewayTypeEnum,
    HashOnTypeEnum,
    LoadBalanceTypeEnum,
    convert_gateway_kind_name_to_value,
    convert_gateway_kind_to_name,
)
from apigateway.core.gateway_name import GATEWAY_DISPLAY_NAME_MAX_LENGTH, normalize_display_name_en
from apigateway.core.models import Backend, Gateway, ResourceVersion, Stage
from apigateway.service.gateway_name import validate_gateway_name_kind
from apigateway.utils.time import NeverExpiresTime


class UserConfigSLZ(serializers.Serializer):
    """
    目前仅支持开源版的用户配置字段，如果需要支持其他版本，可直接添加对应字段
    """

    from_bk_token = serializers.BooleanField(required=False)
    from_username = serializers.BooleanField(required=False)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.UserConfigSLZ"


class ServiceAccountSLZ(serializers.Serializer):
    name = serializers.CharField(allow_blank=True, required=False, help_text="服务号名称")
    link = serializers.CharField(allow_blank=True, required=False, help_text="服务号链接")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ServiceAccountSLZ"


class GatewayAPIDocMaintainerSLZ(serializers.Serializer):
    type = serializers.ChoiceField(
        choices=GatewayAPIDocMaintainerTypeEnum.get_choices(), allow_blank=True, required=False, help_text="联系人类型"
    )
    contacts = serializers.ListField(
        child=serializers.CharField(), allow_empty=True, required=False, help_text="联系人"
    )
    service_account = ServiceAccountSLZ(required=False, help_text="服务号")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayAPIDocMaintainerSLZ"
        validators = [GatewayAPIDocMaintainerValidator()]


class GatewaySyncInputSLZ(serializers.ModelSerializer):
    name = serializers.RegexField(
        GATEWAY_NAME_PATTERN,
        label="网关名称",
        max_length=64,
        validators=[NameValidator()],
    )
    display_name = serializers.CharField(
        max_length=GATEWAY_DISPLAY_NAME_MAX_LENGTH, required=False, allow_blank=True, allow_null=True
    )
    display_name_en = serializers.CharField(
        max_length=GATEWAY_DISPLAY_NAME_MAX_LENGTH, required=False, allow_blank=True, allow_null=True
    )
    maintainers = serializers.ListField(child=serializers.CharField(), allow_empty=True, required=False)
    doc_maintainers = GatewayAPIDocMaintainerSLZ(required=False)
    status = serializers.ChoiceField(choices=GatewayStatusEnum.get_choices(), default=GatewayStatusEnum.ACTIVE.value)
    # 只允许指定为普通网关或官方网关，不能指定为超级官方网关，超级官方网关会传递敏感参数到后端接口
    api_type = serializers.ChoiceField(
        choices=[GatewayTypeEnum.OFFICIAL_API.value, GatewayTypeEnum.CLOUDS_API.value], required=False
    )
    is_official = serializers.BooleanField(required=False)
    user_config = UserConfigSLZ(required=False)
    allow_delete_sensitive_params = serializers.BooleanField(default=True)
    oauth2_app_enabled = serializers.BooleanField(
        required=False,
        help_text="是否开启 OAuth 应用通道；不传时新建网关为 true，已有网关保留当前值",
    )
    kind = serializers.ChoiceField(
        choices=GatewaySyncKindEnum.get_choices(),
        default=GatewaySyncKindEnum.NORMAL.value,
        write_only=True,
    )
    # Data plane names to bind to when creating a new gateway
    # If empty, will use 'default' data plane
    data_planes = serializers.ListField(
        child=serializers.CharField(max_length=32),
        required=False,
        allow_empty=True,
        help_text="Data plane names to bind the gateway to (defaults to 'default')",
    )

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewaySyncInputSLZ"
        model = Gateway
        fields = [
            "name",
            "display_name",
            "display_name_en",
            "description",
            "description_en",
            "maintainers",
            "doc_maintainers",
            "status",
            "is_public",
            "api_type",
            "is_official",
            "user_config",
            "allow_delete_sensitive_params",
            "oauth2_app_enabled",
            "data_planes",
            "kind",
        ]
        extra_kwargs = {
            "description_en": {
                "required": False,
            }
        }

    def validate_display_name_en(self, value):
        value = normalize_display_name_en(value)
        if (
            value is not None
            and Gateway.objects.exclude(pk=self.instance.pk if self.instance else None)
            .filter(display_name_en__iexact=value)
            .exists()
        ):
            raise serializers.ValidationError(_("This display name is already in use."), code="unique")
        return value

    def validate(self, attrs):
        kind = convert_gateway_kind_name_to_value(attrs["kind"])
        effective_kind = self.instance.kind if self.instance else kind
        is_official = attrs.pop("is_official", None)
        api_type = attrs.pop("api_type", None)
        if is_official is not None:
            api_type = GatewayTypeEnum.OFFICIAL_API.value if is_official else GatewayTypeEnum.CLOUDS_API.value
            if self.instance and GatewayHandler.get_gateway_auth_config(self.instance.id).get("api_type") == (
                GatewayTypeEnum.SUPER_OFFICIAL_API.value
            ):
                api_type = GatewayTypeEnum.SUPER_OFFICIAL_API.value
        self._validate_name(attrs["name"], api_type, effective_kind)

        if self.instance is None:
            validate_gateway_name_kind(attrs["name"], kind)

        validate_gateway_display_name(attrs, self.instance)

        attrs["gateway_type"] = api_type
        attrs["kind"] = kind

        return attrs

    def _validate_name(self, name: str, api_type: Optional[int], kind: int = GatewayKindEnum.NORMAL.value):
        if api_type is None or api_type == GatewayTypeEnum.CLOUDS_API.value:
            return

        if kind == GatewayKindEnum.AI.value:
            return

        # 场景：某些官方网关名不是 bk-开头，但是需要标记为官方网关
        if name in settings.IGNORE_GATEWAY_NAME_CHECK_WHITELIST:
            return

        for prefix in settings.OFFICIAL_GATEWAY_NAME_PREFIXES:
            if name.startswith(prefix):
                return

        raise serializers.ValidationError(
            {
                "name": _("官方网关名 name 需以 {prefix} 开头。").format(
                    prefix=", ".join(settings.OFFICIAL_GATEWAY_NAME_PREFIXES)
                ),
            }
        )


class GatewaySyncOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="网关ID")
    name = serializers.CharField(read_only=True, help_text="网关名称")
    display_name = SerializerTranslatedField(default_field="display_name_or_name", read_only=True)
    kind = serializers.SerializerMethodField(help_text="网关类型")
    is_official = serializers.BooleanField(read_only=True, help_text="是否为官方网关")

    def get_kind(self, obj):
        return convert_gateway_kind_to_name(obj.kind)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewaySyncOutputSLZ"


class GatewayPublicKeyRetrieveOutputSLZ(serializers.Serializer):
    issuer = serializers.CharField(read_only=True, help_text="颁发者")
    public_key = serializers.CharField(read_only=True, help_text="公钥")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayPublicKeyRetrieveOutputSLZ"


class HostSLZ(serializers.Serializer):
    host = serializers.RegexField(
        DOMAIN_PATTERN,
        error_messages={
            "invalid": _("host 格式不正确，需以 http:// 或 https:// 开头，且为合法的域名，service 地址或 ip:port"),
        },
    )
    weight = serializers.IntegerField(min_value=1, required=False)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.HostSLZ"


# Health Check Serializers
class BaseHealthySLZ(serializers.Serializer):
    """Base serializer for healthy configurations"""

    http_statuses = serializers.ListField(
        child=serializers.IntegerField(min_value=100, max_value=599),
        required=False,
        allow_null=True,
        help_text="HTTP状态码列表",
    )
    successes = serializers.IntegerField(
        min_value=1, max_value=254, required=False, allow_null=True, help_text="成功次数"
    )


class PassiveHealthySLZ(BaseHealthySLZ):
    """Passive health check healthy configuration"""

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.PassiveHealthySLZ"


class ActiveHealthySLZ(BaseHealthySLZ):
    """Active health check healthy configuration"""

    interval = serializers.IntegerField(min_value=1, required=False, allow_null=True, help_text="检查间隔(秒)")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ActiveHealthySLZ"


class BaseUnhealthySLZ(serializers.Serializer):
    """Base serializer for unhealthy configurations"""

    http_statuses = serializers.ListField(
        child=serializers.IntegerField(min_value=100, max_value=599),
        required=False,
        allow_null=True,
        help_text="HTTP状态码列表",
    )
    http_failures = serializers.IntegerField(
        min_value=1, max_value=254, required=False, allow_null=True, help_text="HTTP失败次数"
    )
    tcp_failures = serializers.IntegerField(
        min_value=1, max_value=254, required=False, allow_null=True, help_text="TCP失败次数"
    )
    timeouts = serializers.IntegerField(min_value=1, required=False, allow_null=True, help_text="超时次数")


class PassiveUnhealthySLZ(BaseUnhealthySLZ):
    """Passive health check unhealthy configuration"""

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.PassiveUnhealthySLZ"


class ActiveUnhealthySLZ(BaseUnhealthySLZ):
    """Active health check unhealthy configuration"""

    interval = serializers.IntegerField(min_value=1, required=False, allow_null=True, help_text="检查间隔(秒)")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ActiveUnhealthySLZ"


class ActiveCheckSLZ(serializers.Serializer):
    """Active health check configuration"""

    type = serializers.ChoiceField(
        choices=[("http", "HTTP"), ("https", "HTTPS"), ("tcp", "TCP")], default="http", help_text="检查类型"
    )
    timeout = serializers.IntegerField(min_value=1, required=False, allow_null=True, help_text="超时时间(秒)")
    concurrency = serializers.IntegerField(
        min_value=1, max_value=100, required=False, allow_null=True, help_text="并发数"
    )
    http_path = serializers.CharField(required=False, allow_null=True, help_text="HTTP检查路径")
    https_verify_certificate = serializers.BooleanField(required=False, allow_null=True, help_text="HTTPS证书验证")
    # NOTE: 暂时不支持，后续再支持
    # host = serializers.CharField(required=False, allow_null=True, help_text="主机名")
    # port = serializers.IntegerField(min_value=1, max_value=65535, required=False, allow_null=True, help_text="端口")
    # req_headers = serializers.ListField(
    #     child=serializers.CharField(), required=False, allow_null=True, help_text="请求头"
    # )
    healthy = ActiveHealthySLZ(required=False, allow_null=True, help_text="健康配置")
    unhealthy = ActiveUnhealthySLZ(required=False, allow_null=True, help_text="不健康配置")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ActiveCheckSLZ"


class PassiveCheckSLZ(serializers.Serializer):
    """Passive health check configuration"""

    type = serializers.ChoiceField(
        choices=[("http", "HTTP"), ("https", "HTTPS"), ("tcp", "TCP")], default="http", help_text="检查类型"
    )
    healthy = PassiveHealthySLZ(required=False, allow_null=True, help_text="健康配置")
    unhealthy = PassiveUnhealthySLZ(required=False, allow_null=True, help_text="不健康配置")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.PassiveCheckSLZ"


class CheckSLZ(serializers.Serializer):
    """Health check configuration (active required, passive optional)"""

    active = ActiveCheckSLZ(help_text="主动健康检查")
    passive = PassiveCheckSLZ(required=False, allow_null=True, help_text="被动健康检查")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.CheckSLZ"


class UpstreamsSLZ(serializers.Serializer):
    loadbalance = serializers.ChoiceField(choices=LoadBalanceTypeEnum.get_choices())
    hash_on = serializers.ChoiceField(choices=HashOnTypeEnum.get_choices(), required=False)
    key = serializers.CharField(required=False)

    hosts = serializers.ListField(child=HostSLZ(), allow_empty=False)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.UpstreamsSLZ"

    def __init__(self, *args, **kwargs):
        self.allow_empty = kwargs.pop("allow_empty", False)
        super().__init__(*args, **kwargs)

    def _update_hosts(self, data):
        """
        如果负载均衡类型为 RoundRobin 时，将权重设置为默认值
        """
        if data.get("loadbalance") == LoadBalanceTypeEnum.RR.value:
            for host in data["hosts"]:
                host["weight"] = DEFAULT_LB_HOST_WEIGHT

        return data

    def to_internal_value(self, data):
        if self.allow_empty and not data:
            return {}
        data = super().to_internal_value(data)
        return self._update_hosts(data)

    def to_representation(self, instance):
        if self.allow_empty and not instance:
            return {}
        return super().to_representation(instance)


class BackendConfigSLZ(UpstreamsSLZ):
    timeout = serializers.IntegerField(max_value=MAX_BACKEND_TIMEOUT_IN_SECOND, min_value=1)
    checks = CheckSLZ(required=False, allow_null=True, help_text="健康检查配置")

    # DRF reads a separate Meta class from each serializer.
    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.v2.sync.serializers.BackendConfigSLZ"


class BackendSLZ(serializers.Serializer):
    name = serializers.CharField(help_text="后端服务名称", required=True)
    config = BackendConfigSLZ(validators=[UpstreamValidator()], required=True, allow_empty=False)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.BackendSLZ"


class AIBackendConfigSLZ(serializers.Serializer):
    def to_internal_value(self, data):
        return validate_ai_backend_config(data)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.AIBackendConfigSLZ"


class AIBackendSLZ(serializers.Serializer):
    name = serializers.CharField(help_text="模型服务名称")
    config = AIBackendConfigSLZ()

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.AIBackendSLZ"


class PluginConfigSLZ(serializers.Serializer):
    type = serializers.CharField(help_text="插件类型名称")
    yaml = serializers.CharField(trim_whitespace=False, help_text="插件yaml配置")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.PluginConfigSLZ"


class StageSyncInputSLZ(ExtensibleFieldMixin, serializers.ModelSerializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    name = serializers.RegexField(
        STAGE_NAME_PATTERN,
        validators=[NameValidator()],
    )
    vars = serializers.DictField(
        label="环境变量",
        child=serializers.CharField(allow_blank=True, required=True),
        default=dict,
    )

    backends = serializers.ListSerializer(
        help_text="后端配置", child=BackendSLZ(), allow_null=False, allow_empty=False, required=False
    )

    ai_backends = AIBackendSLZ(
        help_text="模型服务配置", many=True, allow_null=False, allow_empty=False, required=False
    )

    plugin_configs = serializers.ListSerializer(
        help_text="插件配置", child=PluginConfigSLZ(), allow_null=True, required=False
    )

    description = SerializerTranslatedField(
        default_field="description_i18n", allow_blank=True, allow_null=True, max_length=512, required=False
    )

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.v2.sync.serializers.StageSyncInputSLZ"
        model = Stage
        fields = (
            "gateway",
            "id",
            "name",
            "description",
            "description_en",
            "vars",
            "status",
            "backends",
            "ai_backends",
            "plugin_configs",
        )
        extra_kwargs = {
            "description_en": {
                "required": False,
            }
        }
        read_only_fields = ("id", "status")
        non_model_fields = ["backends", "ai_backends", "plugin_configs", "rate_limit"]
        lookup_field = "id"

        validators = [
            UniqueTogetherValidator(
                queryset=Stage.objects.all(),
                fields=["gateway", "name"],
                message=gettext_lazy("网关下环境名称已经存在。"),
            ),
            MaxCountPerGatewayValidator(
                Stage,
                max_count_callback=lambda gateway: settings.MAX_STAGE_COUNT_PER_GATEWAY,
                message=gettext_lazy("每个网关最多创建 {max_count} 个环境。"),
            ),
            StageVarsValidator(),
        ]

    def validate(self, attrs):
        StageSyncHandler.validate_plugin_configs(attrs.get("plugin_configs"))
        self._validate_scheme_host(attrs.get("backends"))
        gateway = attrs["gateway"]

        if not gateway.is_ai_gateway:
            if attrs.get("backends") is None:
                raise serializers.ValidationError(_("backends 必须配置"))
            if attrs.get("ai_backends") is not None:
                raise serializers.ValidationError({"ai_backends": _("普通网关不支持模型服务。")})
        elif self.instance is None and attrs.get("backends") is None and attrs.get("ai_backends") is None:
            raise serializers.ValidationError(_("backends 和 ai_backends 必须至少配置一项"))

        return attrs

    def create(self, validated_data):
        # 1. save stage
        instance = super().create(validated_data)

        # 2. create default backend
        backend, _ = Backend.objects.get_or_create(
            gateway=instance.gateway,
            name=DEFAULT_BACKEND_NAME,
        )

        # 3. create backend configs
        username = self.context["request"].user.username or settings.GATEWAY_DEFAULT_CREATOR
        StageSyncHandler.sync_backend_configs(
            stage=instance,
            backends=validated_data.get("backends", []),
            ai_backends=validated_data.get("ai_backends", []),
            username=username,
        )

        # 4. sync stage plugin
        StageSyncHandler.sync_plugin_configs(
            gateway_id=instance.gateway_id,
            stage_id=instance.id,
            plugin_configs=validated_data.get("plugin_configs", None),
        )

        return instance

    def update(self, instance, validated_data):
        validated_data.pop("name", None)
        # 仅能通过发布更新 status，不允许直接更新 status
        validated_data.pop("status", None)
        validated_data.pop("created_by", None)
        request = self.context["request"]

        # 1. 更新数据
        instance = super().update(instance, validated_data)

        # 2. update backend configs
        username = request.user.username or settings.GATEWAY_DEFAULT_CREATOR
        StageSyncHandler.sync_backend_configs(
            stage=instance,
            backends=validated_data.get("backends", []),
            ai_backends=validated_data.get("ai_backends", []),
            username=username,
        )

        # 4. sync stage plugin
        StageSyncHandler.sync_plugin_configs(
            gateway_id=instance.gateway_id,
            stage_id=instance.id,
            plugin_configs=validated_data.get("plugin_configs", None),
        )

        return instance

    def _validate_scheme_host(self, backends):
        if backends is None:
            return
        for backend in backends:
            validator = SchemeHostInputValidator(hosts=backend["config"]["hosts"], backend=backend)
            validator.validate_scheme(CallSourceTypeEnum.OpenAPI.value)


class StageSyncOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="stage id")
    name = serializers.CharField(read_only=True, help_text="stage name")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.StageSyncOutputSLZ"


class ResourceSyncOutputSLZ(serializers.Serializer):
    added = serializers.ListField(child=serializers.DictField())
    updated = serializers.ListField(child=serializers.DictField())
    deleted = serializers.ListField(child=serializers.DictField())
    route_changes = serializers.ListField(child=serializers.DictField(), required=False)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ResourceSyncOutputSLZ"


class ResourceImportInputSLZ(serializers.Serializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    # 文件末尾可能是 YAML 块字符串。拒绝纯空白输入，但保留块内的空格和换行。
    content = serializers.RegexField(r"\S", trim_whitespace=False, help_text="导入内容，yaml/json 格式字符串")
    delete = serializers.BooleanField(required=False, default=False)
    allow_route_change = serializers.BooleanField(
        required=False, default=False, help_text="允许按同名 operationId 原地更新请求方法或请求路径"
    )
    doc_language = serializers.ChoiceField(
        choices=DocLanguageEnum.get_choices(),
        allow_blank=True,
        allow_null=True,
        required=False,
        help_text="文档语言，en: 英文，zh: 中文",
    )

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ResourceImportInputSLZ"


class SDKGenerateInputSLZ(serializers.Serializer):
    resource_version = serializers.CharField(max_length=128, help_text="资源版本")
    languages = serializers.ListField(
        child=serializers.ChoiceField(choices=ProgrammingLanguageEnum.get_choices()),
        help_text="需要生成SDK的语言列表",
        default=[ProgrammingLanguageEnum.PYTHON.value],
    )
    version = serializers.RegexField(SEMVER_PATTERN, default="", allow_blank=True, max_length=128, help_text="版本号")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.SDKGenerateInputSLZ"


class SDKGenerateOutputSLZ(serializers.Serializer):
    name = serializers.CharField(help_text="SDK名称")
    version = serializers.CharField(help_text="版本号")
    url = serializers.CharField(help_text="下载链接")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.SDKGenerateOutputSLZ"


class DocImportByArchiveInputSLZ(serializers.Serializer):
    file = serializers.FileField(
        required=True, validators=[FileSizeValidator(max_size_mb=10)], help_text="导入的归档文档文件，最大 10MB"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.DocImportByArchiveInputSLZ"


class GatewayRelatedAppsAddInputSLZ(serializers.Serializer):
    related_app_codes = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=False,
        required=True,
        max_length=10,
        validators=[BKAppCodeListValidator()],
    )

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayRelatedAppsAddInputSLZ"


class GatewayPermissionListInputSLZ(serializers.Serializer):
    bk_app_code = serializers.CharField(required=False)
    grant_dimension = serializers.ChoiceField(choices=FormattedGrantDimensionEnum.get_choices(), required=True)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayPermissionListInputSLZ"


class GatewayPermissionListOutputSLZ(serializers.Serializer):
    # common fields
    bk_app_code = serializers.CharField()
    expires = serializers.SerializerMethodField()
    grant_dimension = serializers.ChoiceField(choices=FormattedGrantDimensionEnum.get_choices())

    # only for resource permission
    # grant_type = serializers.ChoiceField(choices=GrantTypeEnum.get_choices())
    resource_id = serializers.IntegerField(required=False)
    resource_name = serializers.CharField(required=False)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayPermissionListOutputSLZ"

    def get_expires(self, obj):
        expires = obj.get("expires")
        if not expires or NeverExpiresTime.is_never_expired(expires):
            return None
        return serializers.DateTimeField().to_representation(expires)


class GatewayAppPermissionGrantInputSLZ(serializers.Serializer):
    """
    网关关联应用，主动为应用授权访问网关API的权限

    grant_dimension 推荐使用 gateway/resource，兼容旧值 api（等价于 gateway）
    """

    GRANT_DIMENSION_CHOICES = [
        (FormattedGrantDimensionEnum.GATEWAY.value, "网关"),
        (FormattedGrantDimensionEnum.RESOURCE.value, "资源"),
        (GrantDimensionEnum.API.value, "按网关(兼容旧值)"),
    ]

    # 主动授权时，应用可能尚未创建，因此不校验 app_code 是否存在
    target_app_code = serializers.CharField(
        label="", max_length=32, required=True, validators=[UserManagedBKAppCodeValidator()]
    )
    expire_days = serializers.IntegerField(required=False)
    grant_dimension = serializers.ChoiceField(choices=GRANT_DIMENSION_CHOICES)
    resource_names = serializers.ListField(
        child=serializers.CharField(required=True), allow_empty=True, required=False
    )

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayAppPermissionGrantInputSLZ"

    def validate_grant_dimension(self, value: str) -> str:
        """将 gateway 映射为 api（PermissionDimensionManager 使用 GrantDimensionEnum 值）"""
        return FORMATTED_TO_DB_GRANT_DIMENSION.get(value, value)


class GatewayAppPermissionRevokeInputSLZ(serializers.Serializer):
    """网关关联应用，回收应用访问网关 API 的权限"""

    target_app_codes = serializers.ListField(
        child=serializers.CharField(max_length=32),
        allow_empty=False,
        max_length=100,
        validators=[UserManagedBKAppCodeListValidator()],
    )
    grant_dimension = serializers.ChoiceField(
        choices=[FormattedGrantDimensionEnum.GATEWAY.value, FormattedGrantDimensionEnum.RESOURCE.value]
    )
    resource_names = serializers.ListField(child=serializers.CharField(), required=False, max_length=100)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayAppPermissionRevokeInputSLZ"

    def validate_grant_dimension(self, value: str) -> str:
        """将 gateway 映射为 api（PermissionDimensionManager 使用 GrantDimensionEnum 值）"""
        return FORMATTED_TO_DB_GRANT_DIMENSION.get(value, value)

    def validate(self, attrs):
        if attrs["grant_dimension"] == GrantDimensionEnum.RESOURCE.value and not attrs.get("resource_names"):
            raise serializers.ValidationError(
                {"resource_names": _("按资源回收权限时，参数 resource_names 不能为空。")}
            )
        return attrs


class ResourceVersionCreateInputSLZ(serializers.Serializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    version = serializers.RegexField(SEMVER_PATTERN, max_length=64, required=True)
    comment = serializers.CharField(allow_blank=True, allow_null=True, max_length=512, required=False)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ResourceVersionCreateInputSLZ"
        validators = [ResourceVersionValidator()]


class ResourceVersionCreateOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="资源版本ID")
    version = serializers.CharField(read_only=True, help_text="版本号")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ResourceVersionCreateOutputSLZ"


class ResourceVersionListInputSLZ(serializers.Serializer):
    version = serializers.CharField(required=False)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ResourceVersionListInputSLZ"


class ResourceVersionListOutputSLZ(serializers.Serializer):
    version = serializers.CharField(read_only=True)
    comment = serializers.CharField(read_only=True)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ResourceVersionListOutputSLZ"


class ResourceVersionLookupInputSLZ(serializers.Serializer):
    ids = serializers.CharField(allow_blank=True, required=False)
    versions = serializers.CharField(allow_blank=True, required=False)

    def validate_ids(self, value):
        return validate_comma_separated_ints(
            value,
            invalid_error=_("资源版本 ID 必须为整数，多个以逗号分隔"),
            max_count_error=_("资源版本 ID 列表最多支持 {max_count} 个"),
        )

    def validate_versions(self, value):
        return validate_comma_separated_names(
            value,
            max_count_error=_("版本号列表最多支持 {max_count} 个"),
        )

    def validate(self, attrs):
        if not attrs.get("ids") and not attrs.get("versions"):
            raise serializers.ValidationError(_("ids 和 versions 不能同时为空"))
        return attrs

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ResourceVersionLookupInputSLZ"


class ResourceVersionLookupOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    version = serializers.CharField(read_only=True)
    comment = serializers.CharField(read_only=True)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ResourceVersionLookupOutputSLZ"


class GatewayResourceVersionLatestRetrieveOutputSLZ(serializers.Serializer):
    version = serializers.CharField(help_text="资源版本号")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayResourceVersionLatestRetrieveOutputSLZ"


class ReleaseInputSLZ(serializers.Serializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    version = serializers.RegexField(SEMVER_PATTERN, max_length=64, required=False)
    stage_names = serializers.ListField(child=serializers.CharField(max_length=64), allow_empty=True, default=list)
    comment = serializers.CharField(max_length=512, allow_blank=True, default="")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ReleaseInputSLZ"

    def validate(self, attrs):
        attrs["resource_version_id"] = self._get_resource_version_id(
            attrs["gateway"],
            attrs.get("version"),
        )
        attrs["stage_ids"] = StageHandler.get_stage_ids(attrs["gateway"], attrs["stage_names"])
        return attrs

    def _get_resource_version_id(self, gateway, version: Optional[str]) -> int:
        if version:
            resource_version_id = ResourceVersion.objects.get_id_by_version(gateway.id, version)
            if not resource_version_id:
                raise serializers.ValidationError({"version": _("版本【{version}】不存在。").format(version=version)})
            return resource_version_id

        raise serializers.ValidationError({"version": "请指定待发布的版本"})


class ReleaseOutputSLZ(serializers.Serializer):
    version = serializers.CharField(help_text="资源版本号")
    stage_names = serializers.ListField(
        child=serializers.CharField(max_length=64), allow_empty=True, default=list, help_text="发布到的环境名称列表"
    )

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.ReleaseOutputSLZ"


class MCPServerSLZ(ExtensibleFieldMixin, serializers.ModelSerializer):
    stage_id = serializers.IntegerField(required=False, help_text="MCPServer 所属环境 ID")
    labels = serializers.ListField(child=serializers.CharField(), required=False, help_text="MCPServer 标签列表")
    resource_names = serializers.ListField(
        child=serializers.CharField(), required=True, help_text="MCPServer 资源名称列表"
    )
    tool_names = serializers.ListField(
        child=serializers.CharField(), required=False, help_text="MCPServer 工具名称列表, 默认等于 resource_names"
    )
    name = serializers.CharField(required=True, help_text="MCPServer 名称", max_length=64)
    description = serializers.CharField(required=True, allow_blank=False, help_text="MCPServer 描述")
    title = serializers.CharField(
        required=False, allow_blank=True, help_text="MCPServer 中文名/显示名称", max_length=128
    )
    status = serializers.ChoiceField(help_text="MCPServer 状态", choices=MCPServerStatusEnum.get_choices())
    protocol_type = serializers.ChoiceField(
        choices=MCPServerProtocolTypeEnum.get_choices(),
        required=False,
        default=MCPServerProtocolTypeEnum.SSE.value,
        help_text="MCPServer 协议类型",
    )
    target_app_codes = serializers.ListSerializer(
        help_text="主动授权的app_code", child=serializers.CharField(), allow_empty=True, default=list, required=False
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
    category_names = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        allow_empty=True,
        help_text="MCPServer 分类名称列表，不传则保持原分类不变",
    )

    class Meta:  # ty: ignore[incompatible-attribute-override]
        model = MCPServer
        fields = (
            "name",
            "title",
            "description",
            "is_public",
            "stage_id",
            "labels",
            "resource_names",
            "tool_names",
            "status",
            "protocol_type",
            "target_app_codes",
            "oauth2_public_client_enabled",
            "oauth2_personal_client_enabled",
            "raw_response_enabled",
            "category_names",
        )
        lookup_field = "id"
        non_model_fields = ["target_app_codes", "category_names"]
        validators = [MCPServerValidator()]

    def validate_resource_names(self, resource_names):
        """验证资源名称列表"""
        if not resource_names:
            raise serializers.ValidationError("资源名称列表不能为空")

        if len(resource_names) != len(set(resource_names)):
            raise serializers.ValidationError("资源名称列表中不能存在重复的资源名称")

        return resource_names

    def validate_tool_names(self, tool_names):
        """验证工具名称列表"""
        if tool_names and len(tool_names) != len(set(tool_names)):
            raise serializers.ValidationError("工具名称不能重复")

        return tool_names

    def validate_category_names(self, category_names):
        if not category_names:
            return category_names

        existing_names = set(
            MCPServerCategory.objects.filter(name__in=category_names, is_active=True).values_list("name", flat=True)
        )
        invalid_names = set(category_names) - existing_names
        if invalid_names:
            raise serializers.ValidationError(f"分类不存在或已停用: {', '.join(invalid_names)}")

        return category_names

    def validate(self, attrs):
        """验证 tool_names 和 resource_names 的长度一致性"""
        tool_names = attrs.get("tool_names")
        resource_names = attrs.get("resource_names")

        if tool_names and len(tool_names) != len(resource_names):
            raise serializers.ValidationError("工具名称列表长度与资源名称列表长度不一致")

        return attrs


class StageMcpServersSyncInputSLZ(serializers.Serializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    mcp_servers = serializers.ListField(child=MCPServerSLZ(), required=True)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.MCPServerSyncInputSLZ"


class StageMcpServersSyncOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="mcp server id")
    name = serializers.CharField(read_only=True, help_text="mcp server name")
    action = serializers.CharField(read_only=True, help_text="mcp server action: create, update")

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.StageMcpServersSyncOutputSLZ"


class GatewayMCPServerListInputSLZ(serializers.Serializer):
    stage_name = serializers.CharField(required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=MCPServerStatusEnum.get_choices(), required=False)
    keyword = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayMCPServerListInputSLZ"


class GatewayMCPServerListOutputSLZ(serializers.ModelSerializer):
    name = serializers.CharField(read_only=True, help_text="MCP Server 完整名称")
    stage = StageSyncOutputSLZ(read_only=True)

    class Meta:
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayMCPServerListOutputSLZ"
        model = MCPServer
        fields = ["id", "name", "title", "stage", "status", "updated_time"]
        read_only_fields = fields


class GatewayMCPServerRetrieveOutputSLZ(GatewayMCPServerListOutputSLZ):
    labels = serializers.ListField(child=serializers.CharField(), read_only=True)
    resource_names = serializers.ListField(child=serializers.CharField(), read_only=True)
    tool_names = serializers.ListField(child=serializers.CharField(), read_only=True)
    category_names = serializers.SerializerMethodField(help_text="已启用的分类名称列表")
    tools_count = serializers.IntegerField(read_only=True)
    url = serializers.SerializerMethodField(help_text="MCP Server 访问 URL")
    target_app_codes = serializers.SerializerMethodField(help_text="主动授权的应用，不含 OAuth2 内置客户端")
    prompts = serializers.SerializerMethodField()
    user_custom_doc = serializers.SerializerMethodField()

    class Meta(GatewayMCPServerListOutputSLZ.Meta):
        ref_name = "apigateway.apis.v2.sync.serializers.GatewayMCPServerRetrieveOutputSLZ"
        fields = GatewayMCPServerListOutputSLZ.Meta.fields + [
            "description",
            "is_public",
            "protocol_type",
            "labels",
            "resource_names",
            "tool_names",
            "oauth2_public_client_enabled",
            "oauth2_personal_client_enabled",
            "raw_response_enabled",
            "category_names",
            "tools_count",
            "url",
            "created_time",
            "target_app_codes",
            "prompts",
            "user_custom_doc",
        ]
        read_only_fields = fields

    def get_category_names(self, obj: MCPServer) -> list[str]:
        return [category.name for category in obj.categories.all() if category.is_active]

    def get_url(self, obj: MCPServer) -> str:
        return MCPServerHandler.get_mcp_server_url(obj, self.context["least_privileges"].get(obj.id, ""))

    def get_target_app_codes(self, obj: MCPServer) -> list[str]:
        return self.context["target_app_codes"]

    def get_prompts(self, obj: MCPServer) -> list[dict]:
        return MCPServerHandler.get_prompts(obj.id)

    def get_user_custom_doc(self, obj: MCPServer) -> str:
        return MCPServerHandler.get_user_custom_doc(obj.id)
