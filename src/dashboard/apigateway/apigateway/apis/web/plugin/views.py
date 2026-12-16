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
from typing import Any, Dict, Union

from django.db import transaction
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status

from apigateway.apis.request_context import GenericAPIViewBaseForTyping, get_request_gateway
from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.plugin.constants import (
    PLUGIN_TYPE_TAGS,
    PLUGIN_TYPE_TAGS_EN,
    PluginBindingScopeEnum,
    PluginBindingSourceEnum,
    PluginTypeScopeEnum,
)
from apigateway.apps.plugin.models import PluginBinding, PluginConfig, PluginType
from apigateway.biz.audit import Auditor
from apigateway.common.constants import LanguageCodeEnum
from apigateway.common.django.translation import get_current_language_code
from apigateway.common.error_codes import error_codes
from apigateway.common.pagination import StandardLimitOffsetPagination
from apigateway.common.renderers import BkStandardApiJSONRenderer
from apigateway.controller.publisher.publish import trigger_gateway_publish
from apigateway.core.constants import PublishSourceEnum, ResourceKindEnum
from apigateway.core.models import Resource, Stage
from apigateway.service.plugin import (
    AI_COMPATIBLE_PLUGIN_CODES,
    AI_ONLY_PLUGIN_CODES,
    CONTROLLER_MANAGED_PLUGIN_CODES,
    get_plugin_binding_error,
    is_plugin_compatible_with_resource_kind,
)
from apigateway.utils.django import get_model_dict
from apigateway.utils.responses import OKJsonResponse
from apigateway.utils.yaml import yaml_loads

from .serializers import (
    PluginBindingListOutputSLZ,
    PluginConfigCreateInputSLZ,
    PluginConfigRetrieveUpdateInputSLZ,
    PluginTypeOutputSLZ,
    PluginTypeQueryInputSLZ,
    PluginTypeTagsOutputSLZ,
    ScopePluginConfigListOutputSLZ,
)


class PluginPagination(StandardLimitOffsetPagination):
    default_limit = 100


@method_decorator(
    name="get",
    decorator=extend_schema(
        parameters=[PluginTypeQueryInputSLZ],
        responses={status.HTTP_200_OK: PluginTypeOutputSLZ(many=True)},
        tags=["WebAPI.Plugin"],
        description="获取某个环境或资源下，可配置的插件列表; 需要指定 scope_type 和 scope_id; 可以传递 keyword 进行搜索",
    ),
)
class PluginTypeListApi(generics.ListAPIView):
    serializer_class = PluginTypeOutputSLZ
    pagination_class = PluginPagination

    def get_serializer_context(self):
        # 需要返回每个 pluginType 是否已经被当前资源绑定
        current_scope_type = self.request.query_params.get("scope_type")
        current_scope_id = self.request.query_params.get("scope_id")
        type_is_bound_to_current_scope: Dict[int, bool] = {}

        # 需要返回每个 pluginType 对应绑定的环境数量/资源数量
        type_related_scope_count = {}
        gateway = get_request_gateway(self.request)
        for binding in PluginBinding.objects.filter(gateway=gateway).prefetch_related("config", "config__type").all():
            key = binding.config.type.id
            if key not in type_related_scope_count:
                type_related_scope_count[key] = {
                    "stage": 0,
                    "resource": 0,
                }

            # all
            scope_type = binding.scope_type
            count = type_related_scope_count[key].get(scope_type, 0)
            type_related_scope_count[key][scope_type] = count + 1

            # is_bound
            if current_scope_type == scope_type and current_scope_id == binding.scope_id:
                type_is_bound_to_current_scope[key] = True

        return {
            "type_related_scope_count": type_related_scope_count,
            "type_is_bound_to_current_scope": type_is_bound_to_current_scope,
        }

    def get_queryset(self):
        """默认展示所有公开插件；不展示非公开插件"""

        slz = PluginTypeQueryInputSLZ(data=self.request.query_params)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data

        scope_type = data.get("scope_type")
        # scope_id = data.get("scope_id")

        scope = (
            PluginTypeScopeEnum.STAGE.value
            if scope_type == PluginBindingScopeEnum.STAGE.value
            else PluginTypeScopeEnum.RESOURCE.value
        )
        queryset = PluginType.objects.filter(is_public=True).filter(
            Q(scope=PluginTypeScopeEnum.STAGE_AND_RESOURCE.value) | Q(scope=scope)
        )
        queryset = queryset.exclude(code__in=CONTROLLER_MANAGED_PLUGIN_CODES)
        if scope_type == PluginBindingScopeEnum.RESOURCE.value:
            resource_kind = (
                Resource.objects.filter(gateway=get_request_gateway(self.request), id=data["scope_id"])
                .values_list("kind", flat=True)
                .first()
            )
            if resource_kind == ResourceKindEnum.AI.value:
                queryset = queryset.filter(code__in=AI_COMPATIBLE_PLUGIN_CODES)
            else:
                queryset = queryset.exclude(code__in=AI_ONLY_PLUGIN_CODES)

        # 支持 keyword=abc 搜索
        keyword = data.get("keyword")
        if keyword:
            queryset = queryset.filter(Q(name__icontains=keyword) | Q(code__icontains=keyword))

        tag = data.get("tag")
        if tag:
            queryset = queryset.filter(_tags__contains=tag)

        return queryset.order_by("-priority")


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_200_OK: PluginTypeTagsOutputSLZ(many=True)},
        tags=["WebAPI.Plugin"],
        description="获取插件类型的标签列表",
    ),
)
class PluginTypeTagsListApi(generics.ListAPIView):
    serializer_class = PluginTypeTagsOutputSLZ

    def get(self, request, *args, **kwargs):
        tags = []
        tags = PLUGIN_TYPE_TAGS_EN if get_language() != "zh-cn" else PLUGIN_TYPE_TAGS
        serializer = PluginTypeTagsOutputSLZ({"tags": tags})
        return OKJsonResponse(data=serializer.data)


class ScopeValidationMixin(GenericAPIViewBaseForTyping):
    def validate_scope(self):
        gateway = get_request_gateway(self.request)
        scope_type = self.kwargs["scope_type"]
        scope_id = self.kwargs["scope_id"]

        if scope_type == "stage":
            if not Stage.objects.filter(gateway=gateway, id=scope_id).exists():
                raise error_codes.INVALID_ARGUMENT.format(f"scope_type {scope_type}, scope_id {scope_id} is invalid")
        elif scope_type == "resource":
            if not Resource.objects.filter(gateway=gateway, id=scope_id).exists():
                raise error_codes.INVALID_ARGUMENT.format(f"scope_type {scope_type}, scope_id {scope_id} is invalid")
        else:
            raise error_codes.INVALID_ARGUMENT.format(f"scope_type {scope_type} is invalid")


class PluginTypeCodeValidationMixin(GenericAPIViewBaseForTyping):
    def validate_code(self, type_id=0):
        code = self.kwargs["code"]

        plugin_type = PluginType.objects.filter(code=code).first()
        if not plugin_type:
            raise error_codes.INVALID_ARGUMENT.format(f"code {code} is invalid")

        if type_id and plugin_type != type_id:
            raise error_codes.INVALID_ARGUMENT.format(
                f"code {code} in query_string is not matched the type_id={type_id.id}(code={type_id.code}) in body"
            )

    def validate_plugin_binding(self, plugin_type: PluginType):
        scope_type = PluginBindingScopeEnum(self.kwargs["scope_type"])
        if scope_type == PluginBindingScopeEnum.RESOURCE:
            scope_id = self.kwargs["scope_id"]
            plugin_type_code = plugin_type.code
            resource_kind = Resource.objects.get(gateway=get_request_gateway(self.request), id=scope_id).kind

            if not is_plugin_compatible_with_resource_kind(plugin_type_code, resource_kind):
                raise error_codes.INVALID_ARGUMENT.format(
                    _("插件 {plugin_type_code} 与当前资源类型不兼容。").format(plugin_type_code=plugin_type_code)
                )

        error = get_plugin_binding_error(plugin_type, scope_type)
        if error:
            raise error_codes.INVALID_ARGUMENT.format(error)


class PluginConfigBindingPostModificationMixin:
    request: Any

    def post_modification(
        self,
        source: PublishSourceEnum,
        op_type: OpTypeEnum,
        scope_type: str,
        scope_id: int,
        instance_id: int,
        instance_name: str,
        data_before: Union[list, dict, str, None] = None,
        data_after: Union[list, dict, str, None] = None,
    ):
        # if scope_type is stage, should publish
        if scope_type == PluginBindingScopeEnum.STAGE.value:
            # 触发环境发布
            trigger_gateway_publish(source, self.request.user.username, self.request.gateway.id, scope_id)
        elif scope_type == PluginBindingScopeEnum.RESOURCE.value:
            # update the resource updated_time
            Resource.objects.get(id=scope_id).save()

        Auditor.record_plugin_op_success(
            op_type=op_type,
            username=self.request.user.username,
            gateway_id=self.request.gateway.id,
            instance_id=instance_id,
            instance_name=instance_name,
            data_before=data_before,
            data_after=data_after,
        )


@method_decorator(
    name="post",
    decorator=extend_schema(
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=PluginConfigCreateInputSLZ,
        tags=["WebAPI.Plugin"],
        description="创建一个插件，并且绑定到对应的 scope_type + scope_id",
    ),
)
class PluginConfigCreateApi(
    generics.CreateAPIView,
    ScopeValidationMixin,
    PluginTypeCodeValidationMixin,
    PluginConfigBindingPostModificationMixin,
):
    serializer_class = PluginConfigCreateInputSLZ
    renderer_classes = [BkStandardApiJSONRenderer]

    def get_queryset(self):
        return PluginConfig.objects.prefetch_related("type").filter(gateway=get_request_gateway(self.request))

    @transaction.atomic
    def perform_create(self, serializer):
        self.validate_scope()
        self.validate_code(type_id=serializer.validated_data["type_id"])
        self.validate_plugin_binding(serializer.validated_data["type_id"])
        scope_type = self.kwargs["scope_type"]
        scope_id = self.kwargs["scope_id"]

        gateway = get_request_gateway(self.request)
        duplicated = PluginBinding.objects.filter(
            gateway=gateway,
            scope_type=scope_type,
            scope_id=scope_id,
            config__type__code=self.kwargs["code"],
        ).exists()
        if duplicated:
            raise error_codes.FAILED_PRECONDITION.format(
                f"{scope_type} {scope_id} already bind to {self.kwargs['code']}"
            )

        super().perform_create(serializer)

        # binding
        PluginBinding(
            gateway=gateway,
            scope_type=scope_type,
            scope_id=scope_id,
            source=PluginBindingSourceEnum.USER_CREATE.value,
            config=serializer.instance,
        ).save()

        self.post_modification(
            source=PublishSourceEnum.PLUGIN_BIND,
            op_type=OpTypeEnum.CREATE,
            scope_type=scope_type,
            scope_id=scope_id,
            instance_id=serializer.instance.id,
            instance_name=serializer.instance.name,
            data_before={},
            data_after=get_model_dict(serializer.instance),
        )


@method_decorator(
    name="get",
    decorator=extend_schema(
        responses={status.HTTP_204_NO_CONTENT: PluginConfigRetrieveUpdateInputSLZ()},
        description="获取插件的配置",
        tags=["WebAPI.Plugin"],
    ),
)
@method_decorator(
    name="put",
    decorator=extend_schema(
        responses={status.HTTP_204_NO_CONTENT: PluginConfigRetrieveUpdateInputSLZ()},
        description="更新插件的配置",
        tags=["WebAPI.Plugin"],
    ),
)
@method_decorator(
    name="delete",
    decorator=extend_schema(
        responses={status.HTTP_204_NO_CONTENT: None},
        description="删除插件的配置",
        tags=["WebAPI.Plugin"],
    ),
)
@extend_schema(tags=["WebAPI.Plugin"])
class PluginConfigRetrieveUpdateDestroyApi(
    generics.RetrieveUpdateDestroyAPIView,
    ScopeValidationMixin,
    PluginTypeCodeValidationMixin,
    PluginConfigBindingPostModificationMixin,
):
    serializer_class = PluginConfigRetrieveUpdateInputSLZ
    renderer_classes = [BkStandardApiJSONRenderer]

    lookup_field = "id"

    def _check_if_changed(self, input_data: Dict[str, Any], instance: PluginConfig) -> bool:
        try:
            input_yaml = yaml_loads(input_data["yaml"])
            current_yaml = yaml_loads(instance.yaml)
        except Exception:  # pylint: disable=broad-except
            return True

        return input_yaml != current_yaml or input_data["type_id"].id != instance.type_id

    def get_queryset(self):
        gateway = get_request_gateway(self.request)
        return PluginConfig.objects.prefetch_related("type").filter(
            gateway=gateway,
            type__code=self.kwargs["code"],
            pluginbinding__gateway=gateway,
            pluginbinding__scope_type=self.kwargs["scope_type"],
            pluginbinding__scope_id=self.kwargs["scope_id"],
        )

    def retrieve(self, request, *args, **kwargs):
        self.validate_scope()
        self.validate_code()
        return super().retrieve(request, *args, **kwargs)

    def perform_update(self, serializer):
        self.validate_scope()
        self.validate_code(type_id=serializer.validated_data["type_id"])
        self.validate_plugin_binding(serializer.validated_data["type_id"])

        if self._check_if_changed(dict(serializer.validated_data), serializer.instance):
            data_before = get_model_dict(serializer.instance)

            super().perform_update(serializer)

            scope_type = self.kwargs["scope_type"]
            scope_id = self.kwargs["scope_id"]
            # update source
            PluginBinding.objects.filter(
                gateway=get_request_gateway(self.request),
                scope_type=scope_type,
                scope_id=scope_id,
                config=serializer.instance,
            ).update(source=PluginBindingSourceEnum.USER_UPDATE.value)

            # if scope_type is stage, should publish
            self.post_modification(
                source=PublishSourceEnum.PLUGIN_UPDATE,
                op_type=OpTypeEnum.MODIFY,
                scope_type=scope_type,
                scope_id=scope_id,
                instance_id=serializer.instance.id,
                instance_name=serializer.instance.name,
                data_before=data_before,
                data_after=get_model_dict(serializer.instance),
            )

    @transaction.atomic
    def perform_destroy(self, instance):
        self.validate_scope()
        self.validate_code()
        # unbind
        scope_type = self.kwargs["scope_type"]
        scope_id = self.kwargs["scope_id"]
        PluginBinding.objects.filter(
            gateway=get_request_gateway(self.request), scope_type=scope_type, scope_id=scope_id, config=instance
        ).delete()

        instance_id = instance.id
        instance_name = instance.name

        data_before = get_model_dict(instance)

        super().perform_destroy(instance)

        # if scope_type is stage, should publish
        scope_type = self.kwargs["scope_type"]
        scope_id = self.kwargs["scope_id"]
        self.post_modification(
            source=PublishSourceEnum.PLUGIN_UNBIND,
            op_type=OpTypeEnum.DELETE,
            scope_type=scope_type,
            scope_id=scope_id,
            instance_id=instance_id,
            instance_name=instance_name,
            data_before=data_before,
            data_after={},
        )


class PluginBindingListApi(generics.ListAPIView, PluginTypeCodeValidationMixin):
    @extend_schema(
        responses={status.HTTP_200_OK: PluginBindingListOutputSLZ()},
        description="获取某个插件绑定的环境列表和资源列表",
        tags=["WebAPI.Plugin"],
    )
    def get(self, request, *args, **kwargs):
        self.validate_code()

        gateway = request.gateway
        code = self.kwargs["code"]

        bindings = PluginBinding.objects.filter(
            gateway=gateway,
            config__type__code=code,
        )
        stage_ids = []
        resource_ids = []
        for binding in bindings:
            if binding.scope_type == "stage":
                stage_ids.append(binding.scope_id)
            elif binding.scope_type == "resource":
                resource_ids.append(binding.scope_id)

        stages = Stage.objects.filter(gateway=gateway, id__in=stage_ids).values("id", "name")
        resources = Resource.objects.filter(gateway=gateway, id__in=resource_ids).values("id", "name")
        data = {
            "stages": stages,
            "resources": resources,
        }

        serializer = PluginBindingListOutputSLZ(data)
        return OKJsonResponse(data=serializer.data)


class ScopePluginConfigListApi(generics.ListAPIView, ScopeValidationMixin):
    def get_serializer_context(self):
        # 需要返回每个 pluginType 对应绑定的环境数量/资源数量
        type_related_scope_count = {}
        gateway = get_request_gateway(self.request)
        for binding in PluginBinding.objects.filter(gateway=gateway).prefetch_related("config", "config__type").all():
            key = binding.config.type.code
            if key not in type_related_scope_count:
                type_related_scope_count[key] = {
                    "stage": 0,
                    "resource": 0,
                }

            # all
            scope_type = binding.scope_type
            count = type_related_scope_count[key].get(scope_type, 0)
            type_related_scope_count[key][scope_type] = count + 1

        return {
            "type_related_scope_count": type_related_scope_count,
        }

    @extend_schema(
        responses={status.HTTP_200_OK: ScopePluginConfigListOutputSLZ(many=True)},
        description="获取某个环境或资源绑定的插件列表 (插件类型 + 插件配置)",
        tags=["WebAPI.Plugin"],
    )
    def get(self, request, *args, **kwargs):
        self.validate_scope()

        scope_type = self.kwargs["scope_type"]
        scope_id = self.kwargs["scope_id"]

        bindings = PluginBinding.objects.filter(
            gateway=request.gateway,
            scope_type=scope_type,
            scope_id=scope_id,
        ).order_by("-config__type__priority")

        language_code = get_current_language_code()
        data = [
            {
                "code": binding.config.type.code,
                "name": binding.config.type.name_en
                if language_code == LanguageCodeEnum.EN.value
                else binding.config.type.name,
                "config": binding.get_config(),
                "config_id": binding.config.id,
            }
            for binding in bindings
        ]

        serializer = ScopePluginConfigListOutputSLZ(data, many=True, context=self.get_serializer_context())
        return OKJsonResponse(data=serializer.data)
