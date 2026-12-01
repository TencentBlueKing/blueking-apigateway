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
import logging

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apigateway.service.mcp import build_mcp_server_permission_approval_url

logger = logging.getLogger(__name__)


class MCPServerAppPermissionRecordBaseSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    applied_by = serializers.SerializerMethodField(help_text="申请人")
    applied_time = serializers.DateTimeField(read_only=True, help_text="申请时间")
    handled_by = serializers.SerializerMethodField(help_text="处理人")
    handled_time = serializers.DateTimeField(read_only=True, help_text="处理时间")
    apply_status = serializers.CharField(read_only=True, help_text="审批状态")
    apply_status_display = serializers.CharField(read_only=True)
    comment = serializers.CharField(read_only=True, help_text="备注")
    reason = serializers.CharField(read_only=True, help_text="申请原因")
    expire_days = serializers.IntegerField(read_only=True, help_text="过期天数")
    itsm_ticket_id = serializers.CharField(read_only=True, help_text="关联的 ITSM 工单 ID")
    approval_url = serializers.SerializerMethodField(help_text="权限审批 URL")

    def get_approval_url(self, obj) -> str:
        """获取审批 URL"""
        try:
            mcp_server_id = obj.get("mcp_server_id")
            gateway_id = obj.get("gateway_id")
            itsm_ticket_id = obj.get("itsm_ticket_id", "")

            if gateway_id and mcp_server_id:
                return build_mcp_server_permission_approval_url(gateway_id, mcp_server_id, itsm_ticket_id)
        except Exception:
            # 记录错误但不中断响应
            logger.warning("Failed to build approval URL for object: %s", obj)

        return ""

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_handled_by(self, obj):
        """获取处理人 display_name"""
        values = self.context.get("permission_display_names", {}).get(obj["id"], {})
        return values.get("handled_by", obj.get("handled_by") or [])

    def get_applied_by(self, obj):
        """获取申请人 display_name"""
        values = self.context.get("permission_display_names", {}).get(obj["id"], {})
        return values.get("applied_by", obj.get("applied_by", ""))

    class Meta:
        ref_name = "apigateway.apis.v2.inner.serializers.MCPServerAppPermissionRecordBaseSLZ"
