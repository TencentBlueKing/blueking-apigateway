# -*- coding: utf-8 -*-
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
from datetime import datetime
from typing import TYPE_CHECKING

from django.http import Http404
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apigateway.apps.programmable_gateway.models import ProgrammableGatewayDeployHistory
from apigateway.apps.support.constants import ProgrammingLanguageEnum
from apigateway.common.fields import CurrentGatewayDefault, TimestampField
from apigateway.common.i18n.field import SerializerTranslatedField
from apigateway.core.constants import (
    PublishEventEnum,
    PublishEventNameTypeEnum,
    PublishEventStatusEnum,
    PublishSourceEnum,
    ReleaseHistoryStatusEnum,
    ResourceKindEnum,
)
from apigateway.core.models import PublishEvent, ReleaseHistory, ResourceVersion, Stage

if TYPE_CHECKING:
    from django.utils.functional import Promise


class ReleaseInputSLZ(serializers.Serializer):
    gateway = serializers.HiddenField(default=CurrentGatewayDefault())
    stage_id = serializers.IntegerField(required=True, help_text="环境 id")
    resource_version_id = serializers.IntegerField(required=True, help_text="资源版本 id")
    comment = serializers.CharField(allow_blank=True, required=False, help_text="发布日志")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseInputSLZ"

    def validate_stage_id(self, value):
        if not Stage.objects.filter(gateway=self.context["gateway"], id=value).exists():
            raise Http404

        return value

    def validate_resource_version_id(self, value):
        if not ResourceVersion.objects.filter(gateway=self.context["gateway"], id=value).exists():
            raise Http404

        return value


class ResourceOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="资源 ID")
    name = serializers.CharField(read_only=True, help_text="资源名称")
    kind = serializers.ChoiceField(
        choices=ResourceKindEnum.get_choices(),
        read_only=True,
        default=ResourceKindEnum.STANDARD.value,
        help_text="资源类型",
    )
    description = SerializerTranslatedField(
        translated_fields={"en": "description_en"}, allow_blank=True, read_only=True, help_text="资源描述"
    )
    method = serializers.CharField(read_only=True, help_text="资源前端请求方法")
    path = serializers.CharField(read_only=True, help_text="资源前端请求路径")
    verified_user_required = serializers.BooleanField(read_only=True, help_text="是否需要认证用户")
    verified_app_required = serializers.BooleanField(read_only=True, help_text="是否需要认证应用")
    resource_perm_required = serializers.BooleanField(read_only=True, help_text="是否验证应用访问资源的权限")
    oauth2_public_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否允许 OAuth2 public client 调用"
    )
    oauth2_personal_client_enabled = serializers.BooleanField(
        read_only=True, help_text="是否允许 OAuth2 personal client 调用"
    )
    is_public = serializers.BooleanField(read_only=True, help_text="是否公开")
    labels = serializers.SerializerMethodField(help_text="资源标签列表")

    class Meta:
        ref_name = "apigateway.apis.web.resource.ResourceOutputSLZ"

    def get_labels(self, obj):
        return self.context["labels"].get(obj.id, [])


class ReleaseResourceSchemaOutputSLZ(serializers.Serializer):
    resource_id = serializers.IntegerField(allow_null=False, required=True, help_text="资源 id")
    body_schema = serializers.JSONField(required=False, help_text="request_body schema")
    body_example = serializers.JSONField(required=False, help_text="request_body example")
    parameter_schema = serializers.JSONField(required=False, help_text="parameters schema")
    response_schema = serializers.JSONField(required=False, help_text="response schema")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseResourceSchemaOutputSLZ"


class ReleaseResourceDocOutputSLZ(serializers.Serializer):
    type = serializers.CharField(help_text="文档类型，如 markdown")
    content = serializers.CharField(help_text="文档内容")
    method = serializers.CharField(help_text="请求方法")
    resource_url = serializers.CharField(help_text="完整调用地址")
    auth_content = serializers.CharField(allow_blank=True, help_text="认证说明，Markdown 格式")
    body_content = serializers.CharField(allow_blank=True, help_text="文档正文，Markdown 格式")
    updated_time = serializers.DateTimeField(help_text="文档更新时间")
    is_deprecated = serializers.BooleanField(default=False, help_text="是否弃用")
    deprecated_note = serializers.CharField(default="", allow_blank=True, help_text="弃用说明")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseResourceDocOutputSLZ"


class ReleaseResourceSDKUsageExampleInputSLZ(serializers.Serializer):
    language = serializers.ChoiceField(
        choices=ProgrammingLanguageEnum.get_choices(), help_text="SDK 编程语言，如 python"
    )

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseResourceSDKUsageExampleInputSLZ"


class ReleaseResourceSDKUsageExampleOutputSLZ(serializers.Serializer):
    content = serializers.CharField(allow_blank=True, help_text="SDK 调用示例，Markdown 格式")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseResourceSDKUsageExampleOutputSLZ"


class ReleaseHistoryQueryInputSLZ(serializers.Serializer):
    keyword = serializers.CharField(allow_blank=True, required=False, help_text="查询参数关键字")
    stage_id = serializers.IntegerField(allow_null=True, required=False, help_text="环境 id")
    created_by = serializers.CharField(allow_blank=True, required=False, help_text="创建者")
    time_start = TimestampField(allow_null=True, required=False, help_text="开始时间")
    time_end = TimestampField(allow_null=True, required=False, help_text="结束时间")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseHistoryQueryInputSLZ"


class ReleaseStageSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="环境 id")
    name = serializers.CharField(allow_blank=True, required=False, help_text="环境 name")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseStageSLZ"


class ReleaseHistoryOutputSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="发布历史 id")
    stage = ReleaseStageSLZ()
    resource_version_display = serializers.SerializerMethodField(read_only=True, help_text="发布资源版本")
    created_time = serializers.DateTimeField(read_only=True, help_text="发布创建事件")
    created_by = serializers.CharField(read_only=True, help_text="发布人")
    # DRF collects this declared field before constructing the serializer class.
    source = serializers.CharField(read_only=True, help_text="发布来源")  # ty: ignore[invalid-assignment]
    duration = serializers.SerializerMethodField(read_only=True, help_text="发布耗时 (s)")
    status = serializers.SerializerMethodField(read_only=True, help_text="发布状态")
    data_plane = serializers.SerializerMethodField(read_only=True, help_text="数据面信息")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseHistoryOutputSLZ"

    def get_resource_version_display(self, obj: ReleaseHistory) -> str:
        return obj.resource_version.object_display

    def get_status(self, obj: ReleaseHistory) -> str:
        event = self.context["release_history_events_map"].get(obj.id, None)
        return obj.get_status(event)

    def get_duration(self, obj: ReleaseHistory) -> int:
        # 获取最新事件
        event = self.context["release_history_events_map"].get(obj.id, None)
        if not event:
            return 0

        # 如果失败，返回 event 的创建时间和 release_history 创建时间之差
        if event.status == PublishEventStatusEnum.FAILURE.value or (
            event.status != PublishEventStatusEnum.DOING.value
            and event.name == PublishEventNameTypeEnum.LOAD_CONFIGURATION.value
        ):
            return int((event.created_time - obj.created_time).total_seconds())

        # 0 代表还没到达终态
        return 0

    def get_data_plane(self, obj: ReleaseHistory):
        """Get data plane info for display"""
        if not obj.data_plane:
            return None
        return {
            "id": obj.data_plane.id,
            "name": obj.data_plane.name,
            "description": obj.data_plane.description,
        }


class ReleaseHistoryEventInfoSLZ(serializers.Serializer):
    id = serializers.IntegerField(read_only=True, help_text="发布事件 id")
    release_history_id = serializers.IntegerField(source="publish_id", allow_null=False, help_text="发布历史 id")
    name = serializers.SerializerMethodField(read_only=True, help_text="发布事件节点名称")
    step = serializers.IntegerField(read_only=True, help_text="发布事件节点所属步骤")
    status = serializers.ChoiceField(
        choices=ReleaseHistoryStatusEnum.get_choices(), read_only=True, help_text="发布事件状态:success/failure/doing"
    )
    created_time = serializers.DateTimeField(read_only=True, help_text="发布节点事件创建时间")
    detail = serializers.DictField(read_only=True, help_text="发布日志")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ReleaseHistoryEventInfoSLZ"

    @extend_schema_field(str)
    def get_name(self, obj: PublishEvent) -> Promise:
        return _(obj.name)


class ReleaseHistoryEventRetrieveOutputSLZ(ReleaseHistoryOutputSLZ):
    events = serializers.ListField(child=ReleaseHistoryEventInfoSLZ(), allow_empty=True, help_text="发布事件列表")
    events_template = serializers.SerializerMethodField(read_only=True, help_text="发布事件模板")

    # DRF reads a separate Meta class from each serializer.
    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.release.serializers.ReleaseHistoryEventRetrieveOutputSLZ"

    def to_representation(self, instance):
        instance.events = self.context["release_history_events"]
        return super().to_representation(instance)

    def get_events_template(self, obj):
        events_template = []
        choices = PublishEventEnum.get_choices()
        for step, (name, desc) in enumerate(choices):
            events_template.append({"name": name, "description": desc, "step": step})
        return events_template


class DeployHistoryOutputSLZ(serializers.Serializer):
    deploy_id = serializers.CharField(read_only=True, help_text="paas部署id")
    history_id = serializers.IntegerField(source="publish_id", read_only=True, help_text="网关发布历史id")
    commit_id = serializers.CharField(read_only=True, help_text="commit_id")
    branch = serializers.CharField(read_only=True, help_text="分支")
    # DRF collects this declared field before constructing the serializer class.
    source = serializers.CharField(read_only=True, help_text="发布来源")  # ty: ignore[invalid-assignment]
    stage = ReleaseStageSLZ()
    status = serializers.SerializerMethodField(read_only=True, help_text="paas部署状态")
    created_time = serializers.DateTimeField(read_only=True, help_text="paas部署创建时间")
    version = serializers.CharField(read_only=True, help_text="发布版本")
    created_by = serializers.CharField(read_only=True, help_text="发布人")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.DeployHistoryOutputSLZ"

    def get_status(self, obj: ProgrammableGatewayDeployHistory) -> str:
        event = self.context["release_history_events_map"].get(obj.publish_id, None)
        if event:
            return event.get_release_history_status()

        # 还在paas那边还没到网关发布阶段
        now = datetime.now().timestamp()
        # todo: 这里最好是返回paas状态
        if obj.created_time is not None and now - obj.created_time.timestamp() > 300:
            return ReleaseHistoryStatusEnum.FAILURE.value

        return ReleaseHistoryStatusEnum.DOING.value


class ProgrammableDeployCreateInputSLZ(serializers.Serializer):
    stage_id = serializers.IntegerField(required=True, help_text="环境id")
    branch = serializers.CharField(help_text="部署分支")
    version_type = serializers.CharField(help_text="分支类型")
    commit_id = serializers.CharField(help_text="commit_id")
    version = serializers.CharField(required=True, help_text="发布版本号")
    comment = serializers.CharField(help_text="版本日志")

    class Meta:
        ref_name = "apigateway.apis.web.release.serializers.ProgrammableDeployCreateInputSLZ"

    def validate(self, attrs):
        gateway = self.context["gateway"]
        # 判断该版本是否已经发布过
        if ProgrammableGatewayDeployHistory.objects.filter(
            gateway=gateway,
            stage_id=attrs["stage_id"],
            source=PublishSourceEnum.VERSION_PUBLISH.value,
            version=attrs["version"],
        ).exists():
            raise serializers.ValidationError(_("编程网关每个版本只允许发布一次，请修改版本号后再发布"))
        return attrs


class ProgrammableDeployEventGetOutputSLZ(ReleaseHistoryEventRetrieveOutputSLZ):
    paas_deploy_info = serializers.SerializerMethodField(read_only=True, help_text="paas部署信息")

    def get_paas_deploy_info(self, obj):
        return {
            "events": self.context["events"],
            "deploy_result": self.context["deploy_result"],
            "events_instance": self.context["events_instance"],
            "events_framework": self.context["events_framework"],
        }

    class Meta:  # ty: ignore[incompatible-attribute-override]
        ref_name = "apigateway.apis.web.deploy.ProgrammableDeployEventGetOutputSLZ"
