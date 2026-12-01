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

from .serializers import GatewayMCPServerAppPermissionListOutputSLZ


class GatewayMCPServerAppPermissionExportOutputSLZ(GatewayMCPServerAppPermissionListOutputSLZ):
    """网关下 MCPServer 应用权限导出输出序列化器"""

    class Meta:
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
