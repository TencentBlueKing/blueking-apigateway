#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关 (BlueKing - APIGateway) available.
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
from django.conf import settings
from django.core.validators import RegexValidator, URLValidator
from django.db import transaction
from django.utils.translation import gettext_lazy
from rest_framework import serializers
from rest_framework.fields import empty
from rest_framework.validators import UniqueTogetherValidator

from apigateway.apis.validate import validate_gateway_display_name
from apigateway.apis.validators import GatewayAPIDocMaintainerValidator
from apigateway.biz.constants import APP_CODE_PATTERN
from apigateway.biz.gateway import GatewayHandler, build_gateway_doc_maintainers, replace_gateway_administrators
from apigateway.common.constants import GATEWAY_NAME_PATTERN, GatewayAPIDocMaintainerTypeEnum
from apigateway.common.django.validators import NameValidator
from apigateway.common.fields import DecryptableCharField
from apigateway.common.git import parse_git_repository
from apigateway.common.i18n.field import SerializerTranslatedField
from apigateway.core.constants import (
    GatewayKindEnum,
    GatewayStatusEnum,
    ProgrammableGatewayLanguageEnum,
)
from apigateway.core.gateway_name import GATEWAY_DISPLAY_NAME_MAX_LENGTH
from apigateway.core.models import Gateway
from apigateway.service.gateway_name import validate_gateway_name_kind
from apigateway.service.paas import gen_programmable_gateway_links
from apigateway.utils.crypto import calculate_fingerprint

from .validators import (
    ProgrammableGatewayNameValidator,
    ReservedGatewayNameValidator,
)


class GatewayListInputSLZ(serializers.Serializer):
    keyword = serializers.CharField(allow_blank=True, required=False, help_text="网关筛选条件，支持模糊匹配网关名称")
    kind = serializers.ChoiceField(
        choices=GatewayKindEnum.get_choices(),
        required=False,
        allow_null=True,
        help_text="网关类型，不传或传空表示全部",
    )

    order_by = serializers.ChoiceField(
        choices=["-updated_time", "updated_time", "-created_time", "created_time", "name", "-name"],
        default="-updated_time",
        help_text="排序方式",
    )

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayListInputSLZ"


class GatewayListOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="网关 ID")
    name = serializers.CharField(read_only=True, help_text="网关名称")
    display_name = SerializerTranslatedField(default_field="display_name_or_name", read_only=True)
    description = SerializerTranslatedField(
        allow_blank=True, default_field="description_i18n", read_only=True, help_text="网关描述"
    )
    tenant_mode = serializers.CharField(read_only=True, help_text="租户模式")
    tenant_id = serializers.CharField(read_only=True, help_text="租户 ID")
    status = serializers.ChoiceField(
        choices=GatewayStatusEnum.get_choices(), read_only=True, help_text="网关状态，0: 已停用，1：启用中"
    )
    kind = serializers.ChoiceField(
        choices=GatewayKindEnum.get_choices(),
        read_only=True,
        help_text="网关类型，0: 普通网关，1：可编程网关，2：AI 网关",
    )
    is_public = serializers.BooleanField(read_only=True, help_text="是否公开，true：公开，false：不公开")
    is_official = serializers.BooleanField(
        read_only=True, help_text="是否为官方网关，true：官方网关，false：非官方网关"
    )
    is_deprecated = serializers.BooleanField(read_only=True, help_text="是否已废弃")
    deprecated_note = serializers.CharField(allow_blank=True, allow_null=True, read_only=True, help_text="废弃原因")
    resource_count = serializers.SerializerMethodField(help_text="网关下资源的数量")
    stages = serializers.SerializerMethodField(help_text="网关环境列表，其中的 released 表示环境是否已发布")

    extra_info = serializers.SerializerMethodField(help_text="网关额外信息")

    created_by = serializers.CharField(allow_blank=True, allow_null=True, read_only=True, help_text="创建人")
    created_time = serializers.DateTimeField(allow_null=True, read_only=True, help_text="创建时间")
    updated_time = serializers.DateTimeField(allow_null=True, read_only=True, help_text="更新时间")

    operation_status = serializers.SerializerMethodField(help_text="网关运营状态")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayListOutputSLZ"

    def get_resource_count(self, obj):
        return self.context["resource_count"].get(obj.id, 0)

    def get_stages(self, obj):
        return self.context["stages"].get(obj.id, [])

    def get_extra_info(self, obj):
        return obj.extra_info

    def get_operation_status(self, obj):
        return self.context["operation_statuses"].get(obj.id, {})


class GatewayExtraInfoSLZ(serializers.Serializer):
    # 公共额外信息字段
    # 可编程网关额外信息字段
    language = serializers.ChoiceField(
        choices=ProgrammableGatewayLanguageEnum.get_choices(),
        allow_blank=True,
        required=False,
        help_text="语言",
    )
    repository = serializers.CharField(allow_blank=True, required=False, help_text="仓库")
    # 普通网关额外信息字段

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayExtraInfoSLZ"


class ProgrammableGatewayGitInfoSLZ(serializers.Serializer):
    repository = serializers.CharField(
        required=True,
        help_text="仓库地址 (仅支持 HTTP/HTTPS 协议并以 .git 结尾)",
        validators=[
            # 协议校验 (只允许 http/https)
            URLValidator(schemes=["http", "https"]),
            # 路径校验 (强制以 .git 结尾)
            RegexValidator(regex=r"^https?://.*\.git$", message="仓库地址必须以 .git 结尾"),
        ],
    )
    account = serializers.CharField(allow_blank=True, required=True, help_text="账号")
    password = DecryptableCharField(allow_blank=True, required=True, help_text="密码")

    def get_value(self, dictionary):
        # 旧版创建页切换类型后可能仍提交 Git 信息，在 DRF 解析 JSON 或嵌套表单前忽略无关字段。
        programmable = GatewayKindEnum.PROGRAMMABLE.value
        if settings.EDITION != "ee" or dictionary.get("kind") not in (programmable, str(programmable)):
            return empty
        return super().get_value(dictionary)

    def validate_repository(self, value: str) -> str:
        try:
            parse_git_repository(value)
        except ValueError:
            raise serializers.ValidationError(gettext_lazy("Git 仓库地址不合法，请检查后重试。")) from None
        return value

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.ProgrammableGatewayGitInfoSLZ"


class GatewayCreateInputSLZ(serializers.ModelSerializer):
    name = serializers.RegexField(
        GATEWAY_NAME_PATTERN,
        label="网关名称",
        max_length=64,
        validators=[ReservedGatewayNameValidator(), NameValidator()],
        help_text="网关名称",
    )
    display_name = serializers.CharField(
        max_length=GATEWAY_DISPLAY_NAME_MAX_LENGTH, required=False, allow_blank=True, allow_null=True
    )
    maintainers = serializers.ListField(
        child=serializers.CharField(), allow_empty=True, required=False, default=list, help_text="网关维护人员"
    )
    developers = serializers.ListField(
        child=serializers.CharField(), allow_empty=True, default=list, help_text="网关开发者"
    )
    bk_app_codes = serializers.ListField(
        child=serializers.RegexField(APP_CODE_PATTERN), allow_empty=True, required=False, help_text="网关关联的应用"
    )
    extra_info = GatewayExtraInfoSLZ(required=False, help_text="网关额外信息")
    programmable_gateway_git_info = ProgrammableGatewayGitInfoSLZ(
        required=False, help_text="可编程网关 Git 信息", validators=[]
    )

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayCreateInputSLZ"
        model = Gateway
        fields = (
            "name",
            "display_name",
            "description",
            "maintainers",
            "developers",
            "is_public",
            "kind",
            "extra_info",
            "bk_app_codes",
            "tenant_mode",
            "tenant_id",
            "programmable_gateway_git_info",
        )
        lookup_field = "id"

        extra_kwargs = {
            "description": {
                "help_text": "网关描述",
            },
            "is_public": {
                "help_text": "是否公开，true：公开，false:不公开",
            },
        }

        # 使用 UniqueTogetherValidator，方便错误提示信息统一处理
        # 使用 UniqueValidator，错误提示中包含了字段名："参数校验失败：Name: 网关名称已经存在"
        # 使用 UniqueValidator，错误提示中包含了字段名："参数校验失败：Name: 网关名称已经存在"
        validators = [
            UniqueTogetherValidator(
                queryset=Gateway.objects.all(),
                fields=["name"],
                message=gettext_lazy("网关名称已经存在。"),
            ),
            ProgrammableGatewayNameValidator(),
        ]

    def _add_creator_to_maintainers(self, data):
        # 创建者无网关权限，仅作为标记，维护人员有权限
        # 因此，如果创建者不在维护人中，默认添加到维护人中
        if self.context["created_by"] not in data["maintainers"]:
            data["maintainers"].append(self.context["created_by"])
        return data

    def to_internal_value(self, data):
        data = super().to_internal_value(data)
        return self._add_creator_to_maintainers(data)

    def validate(self, attrs):
        validate_gateway_name_kind(attrs["name"], attrs.get("kind", GatewayKindEnum.NORMAL.value))
        attrs.setdefault("display_name", attrs["name"])
        validate_gateway_display_name(attrs)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        validated_data.pop("programmable_gateway_git_info", None)
        maintainers = validated_data.pop("maintainers")
        instance = super().create(validated_data)
        replace_gateway_administrators(instance, maintainers, validated_data.get("created_by") or "")
        return instance


class GatewayRetrieveOutputSLZ(serializers.ModelSerializer):
    display_name = SerializerTranslatedField(default_field="display_name_or_name", read_only=True)
    maintainers = serializers.SerializerMethodField(help_text="网关维护人员")
    doc_maintainers = serializers.SerializerMethodField(help_text="网关文档维护人员")
    developers = serializers.ListField(
        child=serializers.CharField(), allow_empty=True, default=list, help_text="网关开发者"
    )
    public_key = serializers.CharField(label="网关公钥", source="jwt.public_key", help_text="网关公钥")
    description = SerializerTranslatedField(
        default_field="description_i18n", allow_blank=True, allow_null=True, help_text="网关描述"
    )
    is_official = serializers.BooleanField(
        read_only=True, help_text="是否为官方网关，true：官方网关，false：非官方网关"
    )
    api_domain = serializers.SerializerMethodField(help_text="网关访问域名")
    docs_url = serializers.SerializerMethodField(help_text="文档地址")
    public_key_fingerprint = serializers.SerializerMethodField(help_text="公钥 (指纹)")
    allow_update_gateway_auth = serializers.SerializerMethodField(help_text="是否允许更新网关认证配置")
    bk_app_codes = serializers.SerializerMethodField(help_text="网关关联的应用")
    related_app_codes = serializers.SerializerMethodField(help_text="关联的  APP")
    tenant_mode = serializers.CharField(help_text="租户模式")
    tenant_id = serializers.CharField(help_text="租户 ID")

    links = serializers.SerializerMethodField(help_text="相关链接")

    is_deprecated = serializers.BooleanField(help_text="是否已废弃")
    deprecated_note = serializers.CharField(help_text="废弃原因")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayRetrieveOutputSLZ"
        model = Gateway
        fields = (
            "id",
            "name",
            "display_name",
            "description",
            "maintainers",
            "doc_maintainers",
            "developers",
            "status",
            "kind",
            "is_public",
            "oauth2_app_enabled",
            "created_by",
            "created_time",
            "updated_time",
            "public_key",
            "is_official",
            "allow_update_gateway_auth",
            "api_domain",
            "docs_url",
            "public_key_fingerprint",
            "bk_app_codes",
            "related_app_codes",
            "tenant_mode",
            "tenant_id",
            "extra_info",
            "links",
            "is_deprecated",
            "deprecated_note",
        )
        read_only_fields = fields
        lookup_field = "id"

        extra_kwargs = {
            "id": {
                "help_text": "网关 ID",
            },
            "name": {
                "help_text": "网关名称",
            },
            "status": {
                "help_text": "网关状态，0：已停用，1：启用中",
            },
            "kind": {
                "help_text": "网关类型，0: 普通网关，1：可编程网关，2：AI 网关",
            },
            "is_public": {
                "help_text": "是否公开，true: 公开，false: 不公开",
            },
            "oauth2_app_enabled": {
                "help_text": "是否开启 OAuth 应用通道（用户委托 token 与应用 token）",
            },
            "created_by": {
                "help_text": "创建人",
            },
            "created_time": {
                "help_text": "创建时间",
            },
            "extra_info": {
                "help_text": "网关额外信息",
            },
        }

    def get_api_domain(self, obj):
        return GatewayHandler.get_gateway_domain(obj)

    def get_maintainers(self, obj):
        return self.context["gateway_administrators"]

    def get_doc_maintainers(self, obj):
        return build_gateway_doc_maintainers(obj, self.context["gateway_administrators"])

    def get_docs_url(self, obj):
        return GatewayHandler.get_docs_url(obj)

    def get_public_key_fingerprint(self, obj):
        return calculate_fingerprint(obj.jwt.public_key)

    def get_allow_update_gateway_auth(self, obj):
        return self.context["auth_config"].allow_update_gateway_auth

    def get_bk_app_codes(self, obj):
        return self.context["bk_app_codes"]

    def get_related_app_codes(self, obj):
        return self.context["related_app_codes"]

    def get_links(self, obj):
        if obj.kind == GatewayKindEnum.PROGRAMMABLE.value:
            return gen_programmable_gateway_links(obj.name)
        return {}


class ServiceAccountSLZ(serializers.Serializer):
    name = serializers.CharField(allow_blank=True, required=False, help_text="服务号名称")
    link = serializers.CharField(allow_blank=True, required=False, help_text="服务号链接")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.ServiceAccountSLZ"


class GatewayAPIDocMaintainerSLZ(serializers.Serializer):
    type = serializers.ChoiceField(
        choices=GatewayAPIDocMaintainerTypeEnum.get_choices(), allow_blank=True, required=False, help_text="联系人类型"
    )
    contacts = serializers.ListField(
        child=serializers.CharField(), allow_empty=True, required=False, help_text="联系人"
    )
    service_account = ServiceAccountSLZ(required=False, help_text="服务号")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayAPIDocMaintainerSLZ"
        validators = [GatewayAPIDocMaintainerValidator()]


class GatewayUpdateInputSLZ(serializers.ModelSerializer):
    _model_fields_by_property = {
        "doc_maintainers": "_doc_maintainers",
        "extra_info": "_extra_info",
        "developers": "_developers",
    }

    display_name = serializers.CharField(
        max_length=GATEWAY_DISPLAY_NAME_MAX_LENGTH, required=False, allow_blank=True, allow_null=True
    )
    maintainers = serializers.ListField(
        child=serializers.CharField(), allow_empty=True, required=False, help_text="网关维护人员"
    )
    doc_maintainers = GatewayAPIDocMaintainerSLZ(required=False, help_text="网关文档维护人员")
    extra_info = GatewayExtraInfoSLZ(required=False, help_text="网关额外信息")

    developers = serializers.ListField(
        child=serializers.CharField(), allow_empty=True, default=list, help_text="网关开发者"
    )
    bk_app_codes = serializers.ListField(
        child=serializers.RegexField(APP_CODE_PATTERN),
        allow_empty=True,
        required=False,
        help_text="网关相关的应用列表",
    )
    related_app_codes = serializers.ListField(
        child=serializers.RegexField(APP_CODE_PATTERN),
        allow_empty=True,
        required=False,
        help_text="管理网关的应用列表",
    )

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayUpdateInputSLZ"
        model = Gateway
        fields = (
            "display_name",
            "description",
            "maintainers",
            "doc_maintainers",
            "extra_info",
            "developers",
            "is_public",
            "oauth2_app_enabled",
            "bk_app_codes",
            "related_app_codes",
            "is_deprecated",
            "deprecated_note",
        )
        lookup_field = "id"

        extra_kwargs = {
            "description": {
                "help_text": "网关描述",
            },
            "is_public": {
                "help_text": "是否公开，true：公开，false：不公开",
            },
            "oauth2_app_enabled": {
                "required": False,
                "help_text": "是否开启 OAuth 应用通道（用户委托 token 与应用 token），重新发布后在数据面生效",
            },
        }

    def validate(self, attrs):
        validate_gateway_display_name(attrs, self.instance)
        # Backward compatibility: treat an empty maintainers payload as omitted.
        if "maintainers" in attrs and not attrs["maintainers"]:
            attrs.pop("maintainers")
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        maintainers = validated_data.pop("maintainers", None)
        update_fields = ["updated_time"]
        for name, value in validated_data.items():
            setattr(instance, name, value)
            update_fields.append(self._model_fields_by_property.get(name, name))
        instance.save(update_fields=update_fields)
        if "oauth2_app_enabled" not in validated_data:
            instance.refresh_from_db(fields=["oauth2_app_enabled"])
        if maintainers is not None:
            replace_gateway_administrators(instance, maintainers, validated_data.get("updated_by") or "")
        return instance


class GatewayUpdateStatusInputSLZ(serializers.ModelSerializer):
    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayUpdateStatusInputSLZ"
        model = Gateway
        fields = ("status",)
        lookup_field = "id"

        extra_kwargs = {
            "status": {
                "help_text": "网关状态，0：停用，1：启用",
            },
        }

    def update(self, instance, validated_data):
        instance.status = validated_data["status"]
        instance.updated_by = validated_data.get("updated_by", instance.updated_by)
        instance.save(update_fields=["status", "updated_by", "updated_time"])
        instance.refresh_from_db(fields=["oauth2_app_enabled"])
        return instance


class GatewayTenantAppInfoTenant(serializers.Serializer):
    mode = serializers.CharField(help_text="租户模式")
    id = serializers.CharField(help_text="租户 ID")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayTenantAppInfoTenant"


class GatewayTenantAppListOutputSLZ(serializers.Serializer):
    # {
    #   "bk_app_code": "bk_ssm",
    #   "name": "bk_ssm",
    #   "description": "bk_ssm",
    #   "bk_tenant": {
    #     "mode": "global",
    #     "id": ""
    #   }
    # }
    bk_app_code = serializers.CharField(help_text="应用编码")
    name = serializers.CharField(help_text="应用名称")
    description = serializers.CharField(help_text="应用描述")
    bk_tenant = GatewayTenantAppInfoTenant(help_text="租户信息")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayTenantAppListOutputSLZ"


class GatewayDevGuidelineOutputSLZ(serializers.Serializer):
    content = serializers.CharField(help_text="文档内容")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayDevGuidelineOutputSLZ"


class GatewayReleasingStatusOutputSLZ(serializers.Serializer):
    is_releasing = serializers.BooleanField(read_only=True, help_text="是否有环境发布")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayReleasingStatusOutputSLZ"


class GatewayCheckNameAvailableInputSLZ(serializers.Serializer):
    name = serializers.CharField(required=True, help_text="网关名称")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayCheckNameAvailableInputSLZ"


class GatewayCheckDisplayNameAvailableInputSLZ(serializers.Serializer):
    display_name = serializers.CharField(max_length=GATEWAY_DISPLAY_NAME_MAX_LENGTH)

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayCheckDisplayNameAvailableInputSLZ"


class GatewayCheckDisplayNameAvailableOutputSLZ(serializers.Serializer):
    is_available = serializers.BooleanField(read_only=True)

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayCheckDisplayNameAvailableOutputSLZ"


class GatewayCheckNameAvailableOutputSLZ(serializers.Serializer):
    is_available = serializers.BooleanField(read_only=True, help_text="网关名称是否可用")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayCheckNameAvailableOutputSLZ"


class GatewayRepoAuthorizationOutputSLZ(serializers.Serializer):
    authorized = serializers.BooleanField(read_only=True, help_text="用户是否已授权代码仓库")
    message = serializers.CharField(allow_blank=True, read_only=True, help_text="未授权提示信息")
    address = serializers.CharField(allow_blank=True, read_only=True, help_text="仓库授权链接")
    auth_docs = serializers.CharField(allow_blank=True, read_only=True, help_text="仓库授权文档链接")

    class Meta:
        ref_name = "apigateway.apis.web.gateway.serializers.GatewayRepoAuthorizationOutputSLZ"
