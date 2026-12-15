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
from typing import Any, Dict

from django.conf import settings
from rest_framework import serializers

from apigateway.core.constants import HTTP_METHOD_CHOICES

from .prepared_request import PreparedRequestHeaders
from .sensitive import sanitize_history


class AuthorizationSLZ(serializers.Serializer):
    bk_app_code = serializers.CharField(allow_blank=True, required=False, help_text="蓝鲸应用编码")
    bk_app_secret = serializers.CharField(allow_blank=True, required=False, help_text="蓝鲸应用密钥")
    bk_ticket = serializers.CharField(allow_blank=True, required=False, help_text="蓝鲸用户票据")
    bk_token = serializers.CharField(allow_blank=True, required=False, help_text="蓝鲸用户票据")

    class Meta:
        ref_name = "apigateway.apis.web.api_test.serializers.AuthorizationSLZ"

    def validate(self, attrs: Dict[str, str]) -> Dict[str, str]:
        return {k: v for k, v in attrs.items() if v}


class APITestInputSLZ(serializers.Serializer):
    stage_id = serializers.IntegerField(help_text="环境 ID")
    resource_id = serializers.IntegerField(help_text="资源 ID")
    method = serializers.ChoiceField(choices=HTTP_METHOD_CHOICES, help_text="HTTP 方法")
    subpath = serializers.CharField(allow_blank=True, required=False, trim_whitespace=False, help_text="子路径")
    headers = serializers.DictField(child=serializers.CharField(), allow_empty=True, help_text="请求头")
    path_params = serializers.DictField(
        child=serializers.CharField(trim_whitespace=False), allow_empty=True, help_text="路径参数"
    )
    query_params = serializers.DictField(child=serializers.CharField(), allow_empty=True, help_text="查询参数")
    body = serializers.CharField(allow_blank=True, required=False, help_text="请求体")
    use_test_app = serializers.BooleanField(help_text="是否使用测试应用")
    use_user_from_cookies = serializers.BooleanField(
        required=False, default=False, help_text="是否使用 cookies 中的用户信息"
    )
    authorization = AuthorizationSLZ(required=False, allow_null=True, help_text="认证信息")

    class Meta:
        ref_name = "apigateway.apis.web.api_test.serializers.APITestInputSLZ"

    def validate_headers(self, headers):
        try:
            PreparedRequestHeaders(headers).get_bkapi_authorization()
        except ValueError as err:
            raise serializers.ValidationError(str(err))
        return headers

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        attrs["authorization"] = attrs.get("authorization") or {}
        if attrs.get("use_test_app"):
            attrs["authorization"].update(settings.DEFAULT_TEST_APP)

        return attrs


class APITestOutputSLZ(serializers.Serializer):
    status_code = serializers.IntegerField(help_text="HTTP 状态码")
    proxy_time = serializers.IntegerField(help_text="网关代理耗时")
    size = serializers.FloatField(help_text="响应体大小")
    body = serializers.CharField(help_text="响应体内容")
    headers = serializers.DictField(help_text="响应头")

    class Meta:
        ref_name = "apigateway.apis.web.api_test.serializers.APITestOutputSLZ"


class APIDebugHistoriesListOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="测试历史ID")
    created_time = serializers.DateTimeField(allow_null=True, read_only=True, help_text="创建时间")
    gateway_id = serializers.IntegerField(read_only=True, help_text="网关ID")
    resource_name = serializers.CharField(read_only=True, help_text="资源名称")
    request = serializers.JSONField(help_text="请求参数")
    response = serializers.JSONField(help_text="返回结果")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["request"], data["response"] = sanitize_history(data["request"] or {}, data["response"] or {})
        return data

    class Meta:
        ref_name = "apigateway.apis.web.api_test.serializers.APIDebugHistoriesListOutputSLZ"
