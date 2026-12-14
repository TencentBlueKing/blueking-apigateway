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
import json
import operator
import re
from html import escape as html_escape
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, cast
from urllib.parse import urljoin

from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status

from apigateway.apis.request_context import GenericAPIViewBaseForTyping, get_request_gateway
from apigateway.apis.web.constants import ExportTypeEnum
from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.label.models import ResourceLabel
from apigateway.apps.mcp_server.models import MCPServer
from apigateway.apps.plugin.constants import PluginBindingScopeEnum
from apigateway.apps.plugin.models import PluginBinding
from apigateway.apps.rbac.constants import GatewayActionEnum
from apigateway.apps.support.constants import DocLanguageEnum
from apigateway.biz.audit import Auditor
from apigateway.biz.openapi import (
    OpenAPIImportManager,
    ResourceDataConvertor,
    ResourceImportValidator,
    classify_resource_import_changes,
)
from apigateway.biz.plugin import PluginBindingHandler
from apigateway.biz.resource import ResourceHandler, ResourcesSaver, find_resource_path_conflicts
from apigateway.biz.resource.importer import ResourcesImporter
from apigateway.biz.resource_doc import ResourceDocHandler
from apigateway.biz.resource_doc.importer import DocImporter, OpenAPIParser
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.core.constants import STAGE_VAR_PATTERN
from apigateway.core.models import BackendConfig, Proxy, Resource, Stage
from apigateway.service.backend import get_backend_id_to_instance
from apigateway.service.contexts import ResourceAuthContext
from apigateway.service.resource import delete_resources, get_gateway_resource_id_to_labels, get_resource_id_to_labels
from apigateway.service.resource_version import OpenAPIExportManager
from apigateway.utils.django import get_model_dict
from apigateway.utils.responses import DownloadableResponse, FailJsonResponse, OKJsonResponse
from apigateway.utils.time import now_datetime

from .serializers import (
    BackendPathCheckInputSLZ,
    BackendPathCheckOutputSLZ,
    ResourceBatchDestroyInputSLZ,
    ResourceBatchUpdateInputSLZ,
    ResourceDeleteCheckOutputSLZ,
    ResourceDeprecationInputSLZ,
    ResourceExportInputSLZ,
    ResourceExportOutputSLZ,
    ResourceImportCheckFailOutputSLZ,
    ResourceImportCheckInputSLZ,
    ResourceImportDocPreviewInputSLZ,
    ResourceImportInfoSLZ,
    ResourceImportInputSLZ,
    ResourceInputSLZ,
    ResourceLabelUpdateInputSLZ,
    ResourceListOutputSLZ,
    ResourceListQueryInputSLZ,
    ResourceOutputSLZ,
    ResourcePathConflictCheckInputSLZ,
    ResourcePathConflictCheckOutputSLZ,
    ResourcePathConflictListOutputSLZ,
    ResourceWithVerifiedUserRequiredOutputSLZ,
)

if TYPE_CHECKING:
    from rest_framework.serializers import ListSerializer


class ResourceQuerySetMixin(GenericAPIViewBaseForTyping):
    def get_queryset(self):
        return Resource.objects.filter(gateway=get_request_gateway(self.request))


class BackendHostIsEmpty(Exception):
    """后端服务地址为空，如新创建的 prod 环境默认后端的地址"""


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取资源列表，分页",
        parameters=[ResourceListQueryInputSLZ],
        responses={status.HTTP_200_OK: ResourceListOutputSLZ(many=True)},
        tags=["WebAPI.Resource"],
    ),
)
@method_decorator(
    name="post",
    decorator=extend_schema(
        description="新建资源",
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=ResourceInputSLZ,
        tags=["WebAPI.Resource"],
    ),
)
class ResourceListCreateApi(ResourceQuerySetMixin, generics.ListCreateAPIView):
    gateway_action_map = {"GET": GatewayActionEnum.OPERATE_GATEWAY.value}

    def list(self, request, *args, **kwargs):
        slz = ResourceListQueryInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = ResourceHandler.filter_by_resource_filter_condition(
            gateway_id=request.gateway.id,
            condition=slz.validated_data,
        )

        page = self.paginate_queryset(queryset)
        if page is None:
            raise ImproperlyConfigured("This view requires pagination.")
        resource_ids = [resource.id for resource in page]

        slz = ResourceListOutputSLZ(
            page,
            many=True,
            context={
                "labels": get_resource_id_to_labels(resource_ids),
                "docs": ResourceDocHandler.get_docs_by_resource_ids(resource_ids),
                "backends": get_backend_id_to_instance(request.gateway.id),
                "proxies": {proxy.resource_id: proxy for proxy in Proxy.objects.filter(resource_id__in=resource_ids)},
                "plugin_counts": PluginBindingHandler.get_resource_ids_plugin_binding_count(
                    gateway_id=request.gateway.id, resource_ids=resource_ids
                ),
                "latest_version_created_time": ResourceVersionHandler.get_latest_created_time(request.gateway.id),
                "auth_configs": ResourceAuthContext().get_resource_id_to_auth_config(resource_ids),
            },
        )
        return self.get_paginated_response(slz.data)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        slz = ResourceInputSLZ(
            data=request.data,
            context={
                "gateway": request.gateway,
                "stages": Stage.objects.filter(gateway=request.gateway),
            },
        )
        slz.is_valid(raise_exception=True)

        saver = ResourcesSaver.from_resources(
            gateway=request.gateway,
            resources=[slz.validated_data],
            username=request.user.username,
        )
        resources = saver.save()
        instance = resources[0]

        Auditor.record_resource_op_success(
            op_type=OpTypeEnum.CREATE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=instance.id,
            instance_name=instance.identity,
            data_before={},
            data_after=get_model_dict(instance),
        )

        return OKJsonResponse(status=status.HTTP_201_CREATED)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取指定资源信息",
        responses={status.HTTP_200_OK: ResourceOutputSLZ()},
        tags=["WebAPI.Resource"],
    ),
)
@method_decorator(
    name="put",
    decorator=extend_schema(
        description="更新资源",
        responses={status.HTTP_204_NO_CONTENT: None},
        request=ResourceInputSLZ,
        tags=["WebAPI.Resource"],
    ),
)
@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="删除资源", responses={status.HTTP_204_NO_CONTENT: None}, tags=["WebAPI.Resource"]
    ),
)
@extend_schema(tags=["WebAPI.Resource"])
class ResourceRetrieveUpdateDestroyApi(ResourceQuerySetMixin, generics.RetrieveUpdateDestroyAPIView):
    schema_request_partial = False
    serializer_class = ResourceInputSLZ
    lookup_field = "id"

    def _check_if_changed(self, input_data: Dict[str, Any], instance: Resource) -> bool:
        resource_fields = [
            "kind",
            "name",
            "description",
            "method",
            "path",
            "match_subpath",
            "enable_websocket",
            "is_public",
            "allow_apply_permission",
        ]

        current_resource_data = get_model_dict(instance)
        for field in resource_fields:
            if input_data[field] != current_resource_data[field]:
                return True

        current_auth_config = ResourceAuthContext().get_config_for_resource(instance)
        input_data["auth_config"]["skip_auth_verification"] = False
        if input_data["auth_config"] != current_auth_config:
            return True

        proxy = Proxy.objects.get(resource_id=instance.id)
        current_backend = {"id": proxy.backend_id, "config": proxy.config}
        input_backend = {
            "id": input_data["backend"].id,
            "config": dict(input_data["backend_config"]) if input_data["backend_config"] else {},
        }
        if input_backend != current_backend:
            return True

        current_label_ids = ResourceLabel.objects.filter(resource_id=instance.id).values_list(
            "api_label_id", flat=True
        )
        if sorted(input_data["label_ids"]) != sorted(current_label_ids):
            return True

        return False

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()

        # 查询资源已发布到的环境
        released_stages = ResourceVersionHandler.get_released_stage_names(instance.gateway_id, instance.id)

        slz = ResourceOutputSLZ(
            instance,
            context={
                "auth_config": ResourceAuthContext().get_config_for_resource(instance),
                "labels": get_resource_id_to_labels([instance.id]),
                "proxy": Proxy.objects.get(resource_id=instance.id),
                "resource_id_to_schema": ResourceHandler.get_id_to_schema([instance.id]),
                "released_stages": released_stages,
            },
        )
        return OKJsonResponse(data=slz.data)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        data_before = get_model_dict(instance)

        slz = self.get_serializer(
            instance,
            data=request.data,
            context={
                "gateway": request.gateway,
                "stages": Stage.objects.filter(gateway=request.gateway),
            },
        )
        slz.is_valid(raise_exception=True)

        # check schema 是否有变化
        schema_changed = False
        old_schema = ResourceHandler.get_id_to_schema([instance.id]).get(instance.id)
        if (old_schema and old_schema.schema != slz.validated_data["openapi_schema"]) or (
            old_schema is None
            and slz.validated_data["openapi_schema"] is not None
            and len(slz.validated_data["openapi_schema"]) > 0
        ):
            schema_changed = True

        saver = ResourcesSaver.from_resources(
            gateway=request.gateway,
            resources=[slz.validated_data],
            username=request.user.username,
        )
        resource_data = saver.resource_data_list[0]
        # 原样提交存量配置也会按层级关闭无效的权限校验或允许申请。
        # 如果关闭了权限校验，重新发布后数据面会跳过该校验。
        input_data = {
            **slz.validated_data,
            "auth_config": resource_data.auth_config.model_dump(),
            "allow_apply_permission": resource_data.allow_apply_permission,
        }
        if self._check_if_changed(input_data, instance) or schema_changed:
            resources = saver.save()
            instance = resources[0]

            Auditor.record_resource_op_success(
                op_type=OpTypeEnum.MODIFY,
                username=request.user.username,
                gateway_id=request.gateway.id,
                instance_id=instance.id,
                instance_name=instance.identity,
                data_before=data_before,
                data_after=get_model_dict(instance),
            )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        data_before = get_model_dict(instance)
        instance_id = instance.id

        delete_resources([instance_id])

        Auditor.record_resource_op_success(
            op_type=OpTypeEnum.DELETE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=instance_id,
            instance_name=instance.identity,
            data_before=data_before,
            data_after={},
        )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="put",
    decorator=extend_schema(
        description="批量更新资源，如是否公开、是否允许申请资源权限",
        responses={status.HTTP_204_NO_CONTENT: None},
        request=ResourceBatchUpdateInputSLZ,
        tags=["WebAPI.Resource"],
    ),
)
@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="批量删除资源",
        responses={status.HTTP_204_NO_CONTENT: None},
        request=ResourceBatchDestroyInputSLZ,
        tags=["WebAPI.Resource"],
    ),
)
@extend_schema(tags=["WebAPI.Resource"])
class ResourceBatchUpdateDestroyApi(ResourceQuerySetMixin, generics.UpdateAPIView, generics.DestroyAPIView):
    schema_request_partial = False
    schema_delete_request_body = True
    serializer_class = ResourceBatchUpdateInputSLZ

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.data, context={"gateway_id": request.gateway.id})
        slz.is_valid(raise_exception=True)

        queryset = self.get_queryset().filter(id__in=slz.validated_data["ids"])
        # 允许申请权限要求资源公开、开启应用认证且校验应用权限，不满足的资源静默写为 false
        allow_apply_ids: Set[int] = set()
        if slz.validated_data["is_public"] and slz.validated_data["allow_apply_permission"]:
            allow_apply_ids = ResourceHandler.filter_resource_perm_required_ids(slz.validated_data["ids"])
        update_fields = {
            "is_public": slz.validated_data["is_public"],
            "updated_by": request.user.username,
            "updated_time": now_datetime(),
        }
        queryset.filter(id__in=allow_apply_ids).update(allow_apply_permission=True, **update_fields)
        queryset.exclude(id__in=allow_apply_ids).update(allow_apply_permission=False, **update_fields)
        label_ids = slz.validated_data.get("label_ids")
        if slz.validated_data["is_update_labels"]:
            ResourceHandler.batch_update_resource_labels(
                gateway=request.gateway,
                resource_ids=slz.validated_data["ids"],
                label_ids=label_ids,
            )

        resources = list(queryset)
        Auditor.record_resource_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=";".join([str(resource.id) for resource in resources]),
            instance_name=";".join([resource.identity for resource in resources]),
            comment="批量更新资源",
            data_before={},
            data_after={
                "is_public": slz.validated_data["is_public"],
                "allow_apply_permission": slz.validated_data["allow_apply_permission"],
                "allow_apply_permission_result": {
                    "true": sorted(resource.id for resource in resources if resource.id in allow_apply_ids),
                    "false": sorted(resource.id for resource in resources if resource.id not in allow_apply_ids),
                },
                "label_ids": label_ids,
            },
        )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        slz = ResourceBatchDestroyInputSLZ(data=request.data, context={"gateway_id": request.gateway.id})
        slz.is_valid(raise_exception=True)

        queryset = self.get_queryset().filter(id__in=slz.validated_data["ids"])

        resource_ids = [resource.id for resource in queryset]
        resource_identities = [resource.identity for resource in queryset]

        delete_resources(resource_ids)

        Auditor.record_resource_op_success(
            op_type=OpTypeEnum.DELETE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=";".join(map(str, resource_ids)),
            instance_name=";".join(resource_identities),
            comment="批量删除资源",
            data_before=resource_ids,
            data_after=[],
        )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


class ResourceDeleteCheckApi(ResourceQuerySetMixin, generics.GenericAPIView):
    gateway_action = GatewayActionEnum.MANAGE_GATEWAY.value
    serializer_class = ResourceBatchDestroyInputSLZ

    @extend_schema(
        description="查询待删除资源的 MCP 工具引用。单删传一个资源 ID，批量删除传多个 ID。无引用时返回空列表。",
        request=ResourceBatchDestroyInputSLZ,
        responses={status.HTTP_200_OK: ResourceDeleteCheckOutputSLZ(many=True)},
        tags=["WebAPI.Resource"],
    )
    def post(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.data, context={"gateway_id": request.gateway.id})
        slz.is_valid(raise_exception=True)

        resource_ids_by_name = dict(
            self.get_queryset().filter(id__in=slz.validated_data["ids"]).values_list("name", "id")
        )
        if not resource_ids_by_name:
            return OKJsonResponse(data=[])

        servers = (
            MCPServer.objects.filter(gateway=request.gateway, stage__gateway=request.gateway)
            .select_related("stage")
            .only("name", "title", "_resource_names", "stage__name")
            .order_by("id")
        )
        references = [
            {
                "resource_id": resource_ids_by_name[resource_name],
                "resource_name": resource_name,
                "tool_name": tool_name,
                "mcp_server": server,
                "stage": server.stage,
            }
            for server in servers
            for resource_name, tool_name in server.gen_tool_name_map().items()
            if resource_name in resource_ids_by_name
        ]
        return OKJsonResponse(data=ResourceDeleteCheckOutputSLZ(references, many=True).data)


class ResourceDeprecationUpdateApi(ResourceQuerySetMixin, generics.GenericAPIView):
    serializer_class = ResourceDeprecationInputSLZ
    gateway_action = GatewayActionEnum.MANAGE_GATEWAY.value

    @extend_schema(request=ResourceDeprecationInputSLZ, responses={204: None}, tags=["WebAPI.Resource"])
    @transaction.atomic
    def patch(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.data)
        slz.is_valid(raise_exception=True)
        instance = get_object_or_404(self.get_queryset().select_for_update(), id=kwargs["resource_id"])
        self.check_object_permissions(request, instance)
        if all(getattr(instance, key) == value for key, value in slz.validated_data.items()):
            return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)

        data_before = get_model_dict(instance)
        instance.is_deprecated = slz.validated_data["is_deprecated"]
        instance.deprecated_note = slz.validated_data["deprecated_note"]
        instance.updated_by = request.user.username
        instance.save(update_fields=["is_deprecated", "deprecated_note", "updated_by", "updated_time"])
        Auditor.record_resource_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=instance.id,
            instance_name=instance.identity,
            data_before=data_before,
            data_after=get_model_dict(instance),
        )
        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="put",
    decorator=extend_schema(
        description="更新资源标签",
        responses={status.HTTP_204_NO_CONTENT: None},
        request=ResourceLabelUpdateInputSLZ,
        tags=["WebAPI.Resource"],
    ),
)
@extend_schema(tags=["WebAPI.Resource"])
class ResourceLabelUpdateApi(ResourceQuerySetMixin, generics.UpdateAPIView):
    schema_request_partial = False
    serializer_class = ResourceLabelUpdateInputSLZ
    lookup_url_kwarg = "resource_id"
    lookup_field = "id"

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        slz = self.get_serializer(data=request.data, context={"gateway_id": request.gateway.id})
        slz.is_valid(raise_exception=True)

        instance = self.get_object()
        ResourceHandler.save_resource_labels(
            gateway=request.gateway,
            resource=instance,
            label_ids=slz.validated_data["label_ids"],
        )

        # Only touch the timestamp; a stale instance must not overwrite deprecation metadata.
        instance.save(update_fields=["updated_time"])

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


class ResourceImportCheckApi(generics.CreateAPIView):
    @extend_schema(
        description="导入资源检查，导入资源前，检查资源配置是否正确",
        request=ResourceImportCheckInputSLZ,
        responses={
            status.HTTP_200_OK: ResourceImportInfoSLZ(many=True),
            status.HTTP_400_BAD_REQUEST: ResourceImportCheckFailOutputSLZ(many=True),
        },
        tags=["WebAPI.Resource"],
    )
    def post(self, request, *args, **kwargs):
        """导入资源检查"""
        slz = ResourceImportCheckInputSLZ(
            data=request.data,
            context={
                "gateway": request.gateway,
            },
        )
        slz.is_valid(raise_exception=True)

        try:
            openapi_manager = OpenAPIImportManager.load_from_content(request.gateway, slz.validated_data["content"])
        except Exception as err:  # pylint: disable=broad-except
            raise serializers.ValidationError(
                {"content": _("导入内容为无效的 json/yaml 数据，{err}。").format(err=html_escape(str(err)))}
            )

        validate_err_list = openapi_manager.validate()

        if len(validate_err_list) != 0:
            slz = ResourceImportCheckFailOutputSLZ(
                instance=validate_err_list,
                many=True,
            )
            return FailJsonResponse(
                status=status.HTTP_400_BAD_REQUEST, code="INVALID", data=slz.data, message="validate fail"
            )

        resource_data_list = openapi_manager.get_resource_list()
        change_types = (
            classify_resource_import_changes(request.gateway, resource_data_list)
            if slz.validated_data["include_change_type"]
            else None
        )
        resource_ids = [resource_data.resource.id for resource_data in resource_data_list if resource_data.resource]
        slz = ResourceImportInfoSLZ(
            data=resource_data_list,
            many=True,
            context={
                "docs": ResourceDocHandler.get_docs_by_resource_ids(resource_ids),
                "change_types": change_types,
            },
        )
        slz.is_valid()
        return OKJsonResponse(data=slz.data)


class ResourceImportApi(generics.CreateAPIView):
    @extend_schema(
        description="yaml/json check之后的标准化资源数据导入",
        request=ResourceImportInputSLZ,
        responses={status.HTTP_204_NO_CONTENT: None},
        tags=["WebAPI.Resource"],
    )
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        slz = ResourceImportInputSLZ(
            data=request.data,
            context={
                "gateway": request.gateway,
                "stages": Stage.objects.filter(gateway=request.gateway),
            },
        )
        slz.is_valid(raise_exception=True)

        resource_list = ResourceDataConvertor(request.gateway, slz.data.get("import_resources", [])).convert()

        validator = ResourceImportValidator(
            gateway=request.gateway,
            resource_data_list=resource_list,
            need_delete_unspecified_resources=False,
        )

        # 再次进行逻辑校验
        validate_err_list = validator.validate()
        if len(validate_err_list) > 0:
            error_dicts = [error.to_dict() for error in validate_err_list]
            raise serializers.ValidationError(
                {
                    "content": _("validate err {err}。").format(
                        err=json.dumps(error_dicts, indent=4, ensure_ascii=False)
                    )
                }
            )
        importer = ResourcesImporter.from_resources(
            gateway=request.gateway,
            resources=resource_list,
            need_delete_unspecified_resources=False,
            username=request.user.username,
        )
        importer.import_resources()
        # 如果生成文档还要再生成文档
        if slz.validated_data.get("doc_language"):
            parser = OpenAPIParser(gateway_id=request.gateway.id)
            docs = parser.parse_resource_data(
                resources=slz.data.get("import_resources", []),
                language=DocLanguageEnum(slz.validated_data["doc_language"]),
            )
            importer = DocImporter(
                gateway_id=request.gateway.id,
            )
            importer.import_docs(docs=docs)

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


class ResourceImportDocPreviewApi(generics.CreateAPIView):
    @extend_schema(
        responses={200: {"type": "object", "properties": {"doc": {"type": "string"}}}},
        description="导入文档预览",
        request=ResourceImportDocPreviewInputSLZ,
        tags=["WebAPI.Resource"],
    )
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        slz = ResourceImportDocPreviewInputSLZ(
            data=request.data,
            context={
                "gateway": request.gateway,
                "stages": Stage.objects.filter(gateway=request.gateway),
            },
        )
        slz.is_valid(raise_exception=True)

        parser = OpenAPIParser(gateway_id=request.gateway.id)
        docs = parser.parse_resource_data(
            resources=[slz.data["review_resource"]],
            language=DocLanguageEnum(slz.validated_data["doc_language"]),
        )
        return OKJsonResponse(data={"doc": "" if len(docs) == 0 else docs[0].content})


class ResourceExportApi(generics.CreateAPIView):
    @extend_schema(
        description="导出资源",
        request=ResourceExportInputSLZ,
        responses={(200, "application/octet-stream"): bytes},
        tags=["WebAPI.Resource"],
    )
    def post(self, request, *args, **kwargs):
        slz = ResourceExportInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        gateway = get_request_gateway(self.request)
        selected_resource_queryset = self._filter_selected_resources(
            export_type=slz.validated_data["export_type"],
            gateway_id=gateway.id,
            resource_filter_condition=slz.validated_data.get("resource_filter_condition", {}),
            resource_ids=slz.validated_data.get("resource_ids", []),
        )
        selected_resource_ids = list(selected_resource_queryset.values_list("id", flat=True))

        output_slz = ResourceExportOutputSLZ(
            selected_resource_queryset,
            many=True,
            context={
                "labels": get_gateway_resource_id_to_labels(gateway.id),
                "backends": get_backend_id_to_instance(gateway_id=gateway.id),
                "proxies": {
                    proxy.resource_id: proxy for proxy in Proxy.objects.filter(resource_id__in=selected_resource_ids)
                },
                "resource_id_to_plugin_bindings": PluginBinding.objects.query_scope_id_to_bindings(
                    gateway_id=gateway.id,
                    scope_type=PluginBindingScopeEnum.RESOURCE,
                    scope_ids=selected_resource_ids,
                ),
                "resource_id_to_schema": ResourceHandler.get_id_to_schema(selected_resource_ids),
                "auth_configs": ResourceAuthContext().get_resource_id_to_auth_config(selected_resource_ids),
            },
        )

        file_type = slz.validated_data["file_type"]
        exporter = OpenAPIExportManager()
        content = exporter.export_openapi(cast("ListSerializer", output_slz).data, file_type=file_type)

        # 导出的文件名，需满足规范：bk_产品名_功能名_文件名.后缀
        export_filename = f"bk_apigw_resources_{gateway.name}.{file_type}"

        return DownloadableResponse(content, filename=export_filename)

    def _filter_selected_resources(
        self,
        export_type: str,
        gateway_id: int,
        resource_filter_condition: Dict[str, Any],
        resource_ids: List[int],
    ):
        """获取待导出的资源"""
        if export_type == ExportTypeEnum.ALL.value:
            return Resource.objects.filter(gateway_id=gateway_id)

        if export_type == ExportTypeEnum.FILTERED.value:
            return ResourceHandler.filter_by_resource_filter_condition(gateway_id, resource_filter_condition or {})

        if export_type == ExportTypeEnum.SELECTED.value:
            return Resource.objects.filter(gateway_id=gateway_id, id__in=resource_ids)

        return Resource.objects.none()


class BackendPathCheckApi(ResourceQuerySetMixin, generics.RetrieveAPIView):
    serializer_class = BackendPathCheckInputSLZ

    @extend_schema(
        description="资源后端地址检查，校验后端配置中的请求路径",
        parameters=[BackendPathCheckInputSLZ],
        responses={status.HTTP_200_OK: BackendPathCheckOutputSLZ(many=True)},
        tags=["WebAPI.Resource"],
    )
    def get(self, request, *args, **kwargs):
        """校验后端配置中的请求路径"""
        slz = self.get_serializer(
            data=request.query_params,
            context={
                "stages": Stage.objects.filter(gateway=request.gateway),
            },
        )
        slz.is_valid(raise_exception=True)

        backend_id = slz.validated_data["backend_id"]
        backend_path = slz.validated_data.get("backend_config", {}).get("path", "")
        backend_hosts = self._get_backend_hosts(backend_id)

        result = []
        for stage in Stage.objects.filter(gateway=request.gateway).order_by("id"):
            stage_vars = stage.vars
            result.append(
                {
                    "stage": {"id": stage.id, "name": stage.name},
                    "backend_urls": [
                        self._get_backend_url(host, backend_path, stage_vars)
                        # 如果没有指定后端服务，提供一个默认的后端地址字符串
                        for host in backend_hosts.get(stage.id, ["http://{backend-host}"])
                    ],
                }
            )

        slz = BackendPathCheckOutputSLZ(result, many=True)
        return OKJsonResponse(data=slz.data)

    def _get_backend_hosts(self, backend_id: Optional[int]) -> Dict[int, List[str]]:
        if not backend_id:
            return {}

        backend_configs = BackendConfig.objects.filter(
            gateway=get_request_gateway(self.request), backend_id=backend_id
        )
        backend_hosts = {}
        for backend_config in backend_configs:
            hosts = []
            for host in backend_config.config["hosts"]:
                if not host["host"]:
                    raise BackendHostIsEmpty(
                        _(
                            "网关环境 {stage_name} 下，后端服务 {backend_name} 的服务地址为空，请在 后端服务 -> 编辑 {backend_name} ，更新该环境的后端服务地址。"
                        ).format(
                            stage_name=backend_config.stage.name,
                            backend_name=backend_config.backend.name,
                        )
                    )

                hosts.append(f"{host['scheme']}://{host['host']}")

            backend_hosts[backend_config.stage_id] = hosts

        return backend_hosts

    def _get_backend_url(self, host: str, path: str, vars: Dict[str, Any]) -> str:
        url = urljoin(host, path)

        def replace(matched):
            return vars.get(matched.group(1), matched.group(0))

        return re.sub(STAGE_VAR_PATTERN, replace, url)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="过滤出需要认证用户的资源列表，免用户认证应用白名单插件，需要使用此数据过滤资源",
        responses={status.HTTP_200_OK: ResourceWithVerifiedUserRequiredOutputSLZ(many=True)},
        tags=["WebAPI.Resource"],
    ),
)
class ResourcesWithVerifiedUserRequiredApi(ResourceQuerySetMixin, generics.ListAPIView):
    def list(self, request, *args, **kwargs):
        """过滤出需要认证用户的资源列表"""
        resources = list(self.get_queryset().values("id", "name", "kind"))
        resource_ids = list(map(operator.itemgetter("id"), resources))
        auth_configs = ResourceAuthContext().get_resource_id_to_auth_config(resource_ids)

        matched_resources = [
            resource for resource in resources if auth_configs.get(resource["id"], {}).get("auth_verified_required")
        ]
        slz = ResourceWithVerifiedUserRequiredOutputSLZ(matched_resources, many=True)

        return OKJsonResponse(data=slz.data)


_RESOURCE_PATH_CONFLICT_DESCRIPTION = (
    "检查同一请求方法下的常见路径冲突：\n"
    "1. 路径相同，仅参数名不同，例如 /users/{id} 和 /users/{name}。"
    "请合并重复资源，或修改路径；只改参数名不能消除冲突。\n"
    "2. 参数可能匹配另一条路径中的固定文字，例如 /biz/{id}/batch 和 /biz/{id}/{name}。"
    "请增加区分用途的路径段，例如将后者改为 /biz/{id}/items/{name}。"
)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="检测资源编辑区全部资源的请求路径冲突，仅返回提示。\n" + _RESOURCE_PATH_CONFLICT_DESCRIPTION,
        responses={status.HTTP_200_OK: ResourcePathConflictListOutputSLZ},
        tags=["WebAPI.Resource"],
    ),
)
class ResourcePathConflictListApi(ResourceQuerySetMixin, generics.ListAPIView):
    gateway_action = GatewayActionEnum.MANAGE_GATEWAY.value
    serializer_class = ResourcePathConflictListOutputSLZ

    def list(self, request, *args, **kwargs):
        resources = list(self.get_queryset().order_by("id").values("id", "name", "method", "path"))
        conflicts, truncated = find_resource_path_conflicts(resources)
        slz = ResourcePathConflictListOutputSLZ(
            {"has_conflicts": bool(conflicts), "conflicts": conflicts, "truncated": truncated}
        )
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description=(
            "检测待新增或编辑资源与编辑区其他资源的请求路径冲突，仅返回提示。" + _RESOURCE_PATH_CONFLICT_DESCRIPTION
        ),
        request=ResourcePathConflictCheckInputSLZ,
        responses={status.HTTP_200_OK: ResourcePathConflictCheckOutputSLZ},
        tags=["WebAPI.Resource"],
    ),
)
class ResourcePathConflictCheckApi(ResourceQuerySetMixin, generics.CreateAPIView):
    gateway_action = GatewayActionEnum.MANAGE_GATEWAY.value
    serializer_class = ResourcePathConflictCheckInputSLZ

    def create(self, request, *args, **kwargs):
        slz = ResourcePathConflictCheckInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)
        data = slz.validated_data
        queryset = self.get_queryset()
        candidate = {"id": None, "name": "", "method": data["method"], "path": data["path"]}
        if "resource_id" in data:
            resource = get_object_or_404(queryset, id=data["resource_id"])
            candidate.update(id=resource.id, name=resource.name)
            queryset = queryset.exclude(id=resource.id)
        resources = list(queryset.order_by("id").values("id", "name", "method", "path"))
        conflicts, truncated = find_resource_path_conflicts(resources, candidate)
        slz = ResourcePathConflictCheckOutputSLZ(
            {"has_conflicts": bool(conflicts), "conflicts": conflicts, "truncated": truncated}
        )
        return OKJsonResponse(data=slz.data)
