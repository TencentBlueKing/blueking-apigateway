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
from rest_framework import serializers

from apigateway.biz.gateway import build_gateway_doc_maintainers
from apigateway.common.i18n.field import SerializerTranslatedField
from apigateway.core.constants import PLUGIN_GATEWAY_PREFIX, GatewayKindEnum


class GatewayQueryInputSLZ(serializers.Serializer):
    keyword = serializers.CharField(
        allow_blank=True, required=False, help_text="网关筛选条件，支持模糊匹配网关名称、描述"
    )
    show_plugin_gateway = serializers.BooleanField(
        required=False,
        default=False,
        help_text="是否展示插件网关，true：展示插件网关，false：过滤掉 `bp-` 开头的所有网关，默认为 false",
    )

    class Meta:
        ref_name = "apigateway.apis.web.docs.gateway.gateway.serializers.GatewayQueryInputSLZ"


class GatewayOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(help_text="网关 ID")
    name = serializers.CharField(help_text="网关名称")
    display_name = SerializerTranslatedField(default_field="display_name_or_name", read_only=True)
    kind = serializers.ChoiceField(choices=GatewayKindEnum.get_choices(), read_only=True, help_text="网关类型")
    description = SerializerTranslatedField(default_field="description_i18n", allow_blank=True, help_text="网关描述")
    tenant_mode = serializers.CharField(read_only=True, help_text="租户模式")
    tenant_id = serializers.CharField(read_only=True, help_text="租户 ID")
    maintainers = serializers.SerializerMethodField(help_text="网关负责人")
    doc_maintainers = serializers.SerializerMethodField(help_text="网关文档维护人员")
    is_official = serializers.BooleanField(read_only=True, help_text="是否为官方网关, true: 是, false: 否")
    is_plugin_gateway = serializers.SerializerMethodField(help_text="是否为插件网关, true: 是, false: 否")
    is_deprecated = serializers.BooleanField(help_text="是否已废弃")
    deprecated_note = serializers.CharField(help_text="废弃原因")
    api_url = serializers.SerializerMethodField(help_text="网关访问地址")
    sdks = serializers.SerializerMethodField(help_text="SDK")

    class Meta:
        ref_name = "apigateway.apis.web.docs.gateway.gateway.serializers.GatewayOutputSLZ"

    def get_api_url(self, obj):
        url_templates: dict[int, str] = self.context["gateway_id_to_bk_api_url_tmpl"]
        return url_templates[obj.id].format(api_name=obj.name)

    def get_maintainers(self, obj):
        return self.context["gateway_administrators"].get(obj.id, [])

    def get_doc_maintainers(self, obj):
        return build_gateway_doc_maintainers(obj, self.get_maintainers(obj))

    def get_is_plugin_gateway(self, obj):
        return obj.name.startswith(PLUGIN_GATEWAY_PREFIX)

    def get_sdks(self, obj):
        return self.context["gateway_sdks"].get(obj.id, [])


class GatewayRetrieveOutputSLZ(GatewayOutputSLZ):
    oauth2_app_enabled = serializers.BooleanField(
        read_only=True, help_text="是否开启 OAuth 应用通道，true 表示蓝鲸认证 V2，false 表示蓝鲸认证 V1"
    )

    class Meta(GatewayOutputSLZ.Meta):
        ref_name = "apigateway.apis.web.docs.gateway.gateway.serializers.GatewayRetrieveOutputSLZ"
