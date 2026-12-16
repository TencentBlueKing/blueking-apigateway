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

from apigateway.apps.support.constants import DocLanguageEnum
from apigateway.common.fields import CurrentGatewayDefault


class ResourceSyncOutputSLZ(serializers.Serializer):
    added = serializers.ListField(child=serializers.DictField())
    updated = serializers.ListField(child=serializers.DictField())
    deleted = serializers.ListField(child=serializers.DictField())
    route_changes = serializers.ListField(child=serializers.DictField(), required=False)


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
        ref_name = "apis.open.resource.ResourceImportInputSLZ"
