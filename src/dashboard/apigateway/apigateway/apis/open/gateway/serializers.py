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
from rest_framework import serializers

from apigateway.apis.validate import validate_gateway_display_name
from apigateway.apis.validators import BKAppCodeListValidator, GatewayAPIDocMaintainerValidator
from apigateway.biz.gateway import GatewayHandler, build_gateway_doc_maintainers
from apigateway.common.constants import GATEWAY_NAME_PATTERN, GatewayAPIDocMaintainerTypeEnum, UserAuthTypeEnum
from apigateway.common.django.validators import NameValidator
from apigateway.common.i18n.field import SerializerTranslatedField
from apigateway.core.constants import (
    GatewayKindEnum,
    GatewayKindNameEnum,
    GatewayStatusEnum,
    GatewaySyncKindEnum,
    GatewayTypeEnum,
    convert_gateway_kind_name_to_value,
    convert_gateway_kind_to_name,
)
from apigateway.core.gateway_name import GATEWAY_DISPLAY_NAME_MAX_LENGTH, normalize_display_name_en
from apigateway.core.models import Gateway
from apigateway.service.gateway_name import validate_gateway_name_kind


class GatewayListV1InputSLZ(serializers.Serializer):
    user_auth_type = serializers.ChoiceField(choices=UserAuthTypeEnum.get_choices(), allow_blank=True, required=False)
    query = serializers.CharField(required=False, allow_blank=True)
    name = serializers.CharField(required=False, allow_blank=True)
    fuzzy = serializers.BooleanField(required=False)
    kind = serializers.ChoiceField(choices=GatewayKindNameEnum.get_choices(), required=False)


class GatewayListV1OutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    display_name = SerializerTranslatedField(default_field="display_name_or_name", read_only=True)
    description = SerializerTranslatedField(default_field="description_i18n", allow_blank=True, read_only=True)
    maintainers = serializers.SerializerMethodField()
    doc_maintainers = serializers.SerializerMethodField()
    api_type = serializers.SerializerMethodField()
    is_official = serializers.BooleanField(read_only=True)
    user_auth_type = serializers.SerializerMethodField()
    tenant_mode = serializers.CharField(read_only=True)
    tenant_id = serializers.CharField(read_only=True)
    kind = serializers.SerializerMethodField()

    def get_kind(self, obj):
        return convert_gateway_kind_to_name(obj.kind)

    def get_api_type(self, obj):
        return self.context["gateway_auth_configs"][obj.id].gateway_type

    def get_user_auth_type(self, obj):
        return self.context["gateway_auth_configs"][obj.id].user_auth_type

    def get_maintainers(self, obj):
        # TODO: 网关对外的维护者（助手号），便于用户咨询网关问题，需要单独使用一个新字段去维护？
        return self.context["gateway_administrators_map"].get(obj.id, [])

    def get_doc_maintainers(self, obj):
        return build_gateway_doc_maintainers(obj, self.get_maintainers(obj))


class GatewayRetrieveV1OutputSLZ(GatewayListV1OutputSLZ):
    api_type = None
    user_auth_type = None


class UserConfigSLZ(serializers.Serializer):
    """
    目前仅支持开源版的用户配置字段，如果需要支持其他版本，可直接添加对应字段
    """

    from_bk_token = serializers.BooleanField(required=False)
    from_username = serializers.BooleanField(required=False)


class GatewayMaintainerUpdateInputSLZ(serializers.Serializer):
    maintainers = serializers.ListField(child=serializers.CharField(), allow_empty=False, required=True)


class ServiceAccountSLZ(serializers.Serializer):
    name = serializers.CharField(allow_blank=True, required=False, help_text="服务号名称")
    link = serializers.CharField(allow_blank=True, required=False, help_text="服务号链接")

    class Meta:
        ref_name = "apigateway.apis.open.gateway.serializers.ServiceAccountSLZ"


class GatewayAPIDocMaintainerSLZ(serializers.Serializer):
    type = serializers.ChoiceField(
        choices=GatewayAPIDocMaintainerTypeEnum.get_choices(), allow_blank=True, required=False, help_text="联系人类型"
    )
    contacts = serializers.ListField(
        child=serializers.CharField(), allow_empty=True, required=False, help_text="联系人"
    )
    service_account = ServiceAccountSLZ(required=False, help_text="服务号")

    class Meta:
        validators = [GatewayAPIDocMaintainerValidator()]
        ref_name = "apigateway.apis.open.gateway.serializers.GatewayAPIDocMaintainerSLZ"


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
            "data_planes",
            "kind",
        ]
        extra_kwargs = {
            "description_en": {
                "required": False,
            }
        }
        ref_name = "apigateway.apis.open.gateway.serializers.GatewaySyncInputSLZ"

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
        if "maintainers" in attrs and not attrs["maintainers"]:
            raise serializers.ValidationError({"maintainers": _("网关至少需要保留一个管理员。")})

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


class GatewayUpdateStatusInputSLZ(serializers.ModelSerializer):
    status = serializers.ChoiceField(choices=GatewayStatusEnum.get_choices())

    class Meta:
        model = Gateway
        fields = [
            "status",
        ]
        ref_name = "apigateway.apis.open.gateway.serializers.GatewayUpdateStatusInputSLZ"


class GatewayRelatedAppsAddInputSLZ(serializers.Serializer):
    target_app_codes = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=False,
        required=True,
        max_length=10,
        validators=[BKAppCodeListValidator()],
    )
