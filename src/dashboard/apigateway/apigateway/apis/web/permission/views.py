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
import csv
import logging
from io import StringIO
from typing import Any, List

from blue_krill.async_utils.django_utils import apply_async_on_commit
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status

from apigateway.apis.validation import as_drf_validation_error
from apigateway.apis.web.constants import ExportTypeEnum
from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.permission.constants import (
    VIRTUAL_APP_CODE_PREFIX,
    ApplyStatusEnum,
    GrantDimensionEnum,
    GrantTypeEnum,
)
from apigateway.apps.permission.models import (
    AppGatewayPermission,
    AppPermissionApply,
    AppPermissionRecord,
    AppResourcePermission,
)
from apigateway.apps.permission.tasks import send_mail_for_perm_handle
from apigateway.apps.rbac.constants import GatewayActionEnum
from apigateway.biz.audit import Auditor
from apigateway.biz.permission import (
    PermissionDimensionManager,
    ResourcePermissionHandler,
    SystemManagedAppPermissionError,
)
from apigateway.biz.resource import ResourceHandler
from apigateway.core.models import Resource
from apigateway.utils.csv import sanitize_csv_cell
from apigateway.utils.django import get_model_dict
from apigateway.utils.responses import DownloadableResponse, OKJsonResponse

from .filters import (
    AppGatewayPermissionFilter,
    AppPermissionApplyFilter,
    AppPermissionRecordFilter,
    AppResourcePermissionFilter,
)
from .serializers import (
    AppPermissionApplyApprovalInputSLZ,
    AppPermissionApplyOutputSLZ,
    AppPermissionDeleteInputSLZ,
    AppPermissionExportInputSLZ,
    AppPermissionExportOutputSLZ,
    AppPermissionIDsSLZ,
    AppPermissionInputSLZ,
    AppPermissionOutputSLZ,
    AppPermissionQueryInputSLZ,
    AppPermissionRecordOutputSLZ,
    AppPermissionRenewInputSLZ,
)

logger = logging.getLogger(__name__)


class AppGatewayPermissionQuerySetMixin:
    def get_queryset(self):
        return (
            AppGatewayPermission.objects.filter(gateway=self.request.gateway)
            .exclude(bk_app_code__startswith=VIRTUAL_APP_CODE_PREFIX)
            .order_by("-id")
        )


class AppResourcePermissionQuerySetMixin:
    def get_queryset(self):
        # 仅展示资源存在的权限
        resource_ids = Resource.objects.filter(gateway=self.request.gateway).values_list("id", flat=True)
        return (
            AppResourcePermission.objects.filter(gateway=self.request.gateway, resource_id__in=resource_ids)
            .exclude(
                Q(bk_app_code=settings.DEFAULT_TEST_APP["bk_app_code"])
                | Q(bk_app_code__startswith=VIRTUAL_APP_CODE_PREFIX)
            )
            .order_by("-id")
        )


class AppPermissionQuerySetMixin(AppGatewayPermissionQuerySetMixin, AppResourcePermissionQuerySetMixin):
    def get_gateway_queryset(self):
        return AppGatewayPermissionQuerySetMixin.get_queryset(self)

    def get_resource_queryset(self):
        return AppResourcePermissionQuerySetMixin.get_queryset(self)

    def get_app_permissions(self, gateway_queryset, resource_queryset):
        gateway_permissions = [
            {
                "bk_app_code": perm.bk_app_code,
                "grant_type": perm.grant_type,
                "expires": perm.expires,
                "grant_dimension": GrantDimensionEnum.API.value,
                "id": perm.id,
                "handled_by": perm.handled_by,
            }
            for perm in gateway_queryset
        ]
        resource_permission = [
            {
                "bk_app_code": perm.bk_app_code,
                "grant_type": perm.grant_type,
                "resource_id": perm.resource_id,
                "expires": perm.expires,
                "grant_dimension": GrantDimensionEnum.RESOURCE.value,
                "id": perm.id,
                "handled_by": perm.handled_by,
            }
            for perm in resource_queryset
        ]
        return gateway_permissions + resource_permission


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取应用权限列表",
        parameters=[AppPermissionQueryInputSLZ()],
        responses={status.HTTP_200_OK: AppPermissionOutputSLZ(many=True)},
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionListApi(AppPermissionQuerySetMixin, generics.ListAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    def get_queryset(self):
        query_params = self.request.query_params
        app_gateway_permissions = AppGatewayPermissionFilter(self.request.GET, queryset=self.get_gateway_queryset()).qs
        # 查询维度为资源或查询某个资源时，忽略网关维度权限
        if query_params.get("grant_dimension") == GrantDimensionEnum.RESOURCE.value or query_params.get("resource_id"):
            app_gateway_permissions = []

        app_resource_permissions = AppResourcePermissionFilter(
            self.request.GET, queryset=self.get_resource_queryset()
        ).qs
        if query_params.get("grant_dimension") == GrantDimensionEnum.API.value:
            app_resource_permissions = []

        if query_params.get("resource_path"):
            if app_resource_permissions:
                # 如果匹配到资源数据，则忽略掉网关维度的（只有资源维度可过滤请求路径）
                app_gateway_permissions = []
            else:
                # 如果没有匹配到资源权限数据，全部为空
                return []

        return self.get_app_permissions(app_gateway_permissions, app_resource_permissions)

    def get(self, request, *args, **kwargs):
        """
        权限列表(gateway+resource)
        """
        slz = AppPermissionQueryInputSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)
        resource_ids = [perm["resource_id"] for perm in page if perm.get("resource_id")]
        resources = Resource.objects.filter(id__in=resource_ids)
        serializer = AppPermissionOutputSLZ(
            page, many=True, context={"resource_map": {resource.id: resource for resource in resources}}
        )
        return self.get_paginated_response(serializer.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="批量续期",
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=AppPermissionRenewInputSLZ,
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionRenewApi(generics.CreateAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        """
        批量续期
        """
        slz = AppPermissionRenewInputSLZ(data=request.data, context={"gateway": request.gateway})
        slz.is_valid(raise_exception=True)

        data = slz.validated_data
        gateway_dimension_ids = data["gateway_dimension_ids"]
        resource_dimension_ids = data["resource_dimension_ids"]
        expire_days = data["expire_days"]

        if resource_dimension_ids:
            with as_drf_validation_error(SystemManagedAppPermissionError):
                resource_data_before, resource_data_after, resource_bk_app_codes = (
                    ResourcePermissionHandler.renew_resource_permissions_by_ids(
                        gateway=request.gateway,
                        ids=resource_dimension_ids,
                        expire_days=expire_days,
                        handled_by=request.user.username,
                    )
                )
            Auditor.record_permission_op_success(
                op_type=OpTypeEnum.MODIFY,
                username=request.user.username,
                gateway_id=request.gateway.id,
                instance_id=";".join([str(i) for i in resource_dimension_ids]),
                instance_name=";".join(resource_bk_app_codes),
                data_before=[get_model_dict(perm) for perm in resource_data_before],
                data_after=[get_model_dict(perm) for perm in resource_data_after],
                comment="批量续期资源",
            )

        if gateway_dimension_ids:
            with as_drf_validation_error(SystemManagedAppPermissionError):
                gateway_data_before, gateway_data_after, gateway_bk_app_codes = (
                    ResourcePermissionHandler.renew_gateway_permissions_by_ids(
                        gateway=request.gateway,
                        ids=gateway_dimension_ids,
                        expire_days=expire_days,
                        handled_by=request.user.username,
                    )
                )
            Auditor.record_permission_op_success(
                op_type=OpTypeEnum.MODIFY,
                username=request.user.username,
                gateway_id=request.gateway.id,
                instance_id=";".join([str(i) for i in gateway_dimension_ids]),
                instance_name=";".join(gateway_bk_app_codes),
                data_before=[get_model_dict(perm) for perm in gateway_data_before],
                data_after=[get_model_dict(perm) for perm in gateway_data_after],
                comment="批量续期网关",
            )

        return OKJsonResponse(status=status.HTTP_201_CREATED)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取有权限的应用列表",
        responses={status.HTTP_200_OK: {"type": "object", "additionalProperties": True}},
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionAppCodeListApi(generics.ListAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    def list(self, request, *args, **kwargs):
        """获取有权限的应用列表"""

        gateway_app_codes = (
            AppGatewayPermission.objects.filter(gateway=request.gateway)
            .order_by("bk_app_code")
            .values_list("bk_app_code", flat=True)
        )

        resource_app_codes = (
            AppResourcePermission.objects.filter(gateway=request.gateway)
            .order_by("bk_app_code")
            .values_list("bk_app_code", flat=True)
        )

        # 去重
        app_codes = sorted(set(gateway_app_codes) | set(resource_app_codes))
        return OKJsonResponse(data=list(app_codes))


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="网关权限导出",
        request=AppPermissionExportInputSLZ,
        responses={(200, "application/octet-stream"): bytes},
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionExportApi(AppPermissionQuerySetMixin, generics.CreateAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    def create(self, request, *args, **kwargs):
        """
        权限导出
        """
        slz = AppPermissionExportInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        gateway_queryset = []
        resource_queryset = []
        if data["export_type"] == ExportTypeEnum.ALL.value:
            gateway_queryset = self.get_gateway_queryset()
            resource_queryset = self.get_resource_queryset()
        elif data["export_type"] == ExportTypeEnum.FILTERED.value:
            gateway_queryset = AppGatewayPermissionFilter(self.request.data, queryset=self.get_gateway_queryset()).qs
            # 查询维度为资源或查询某个资源时，忽略网关维度权限
            if data.get("grant_dimension") == GrantDimensionEnum.RESOURCE.value or data.get("resource_id"):
                gateway_queryset = []

            resource_queryset = AppResourcePermissionFilter(
                self.request.data, queryset=self.get_resource_queryset()
            ).qs
            if data.get("grant_dimension") == GrantDimensionEnum.API.value:
                resource_queryset = []

            if data.get("resource_path"):
                # 如果匹配到资源数据，则忽略掉网关维度的（只有资源维度可过滤请求路径）
                gateway_queryset = []
                if not resource_queryset:
                    # 如果没有匹配到资源权限数据，全部为空
                    resource_queryset = []

        elif data["export_type"] == ExportTypeEnum.SELECTED.value:
            if data.get("resource_permission_ids"):
                resource_queryset = self.get_resource_queryset().filter(id__in=data["resource_permission_ids"])
            if data.get("gateway_permission_ids"):
                gateway_queryset = self.get_gateway_queryset().filter(id__in=data["gateway_permission_ids"])

        app_permissions = self.get_app_permissions(gateway_queryset, resource_queryset)

        resource_ids = [perm["resource_id"] for perm in app_permissions if perm.get("resource_id")]
        resources = Resource.objects.filter(id__in=resource_ids)
        slz = AppPermissionExportOutputSLZ(
            app_permissions, many=True, context={"resource_map": {resource.id: resource for resource in resources}}
        )
        content = self._get_csv_content(slz.data)

        response = DownloadableResponse(content, filename=f"{self.request.gateway.name}-permissions.csv")
        # FIXME: change to export excel directly, while the exported csv file copy from mac to windows is not ok now!
        # use utf-8-sig for windows
        response.charset = "utf-8-sig" if "windows" in request.headers.get("User-Agent", "").lower() else "utf-8"

        return response

    def _get_csv_content(self, data: List[Any]) -> str:
        """
        将筛选出的权限数据，整理为 csv 格式内容
        """
        data = sorted(data, key=lambda x: (x["bk_app_code"], x["resource_name"]))
        headers = [
            "bk_app_code",
            "resource_name",
            "resource_path",
            "resource_method",
            "expires",
            "grant_type",
            "grant_dimension",
        ]
        header_row = {
            "bk_app_code": _("蓝鲸应用ID"),
            "resource_name": _("资源名称"),
            "resource_path": _("请求路径"),
            "resource_method": _("请求方法"),
            "expires": _("过期时间"),
            "grant_type": _("授权类型"),
            "grant_dimension": _("授权维度"),
        }

        content = StringIO()
        io_csv = csv.DictWriter(content, fieldnames=headers, extrasaction="ignore", quoting=csv.QUOTE_NONNUMERIC)
        io_csv.writerow(header_row)
        io_csv.writerows({key: sanitize_csv_cell(value) for key, value in row.items()} for row in data)

        return content.getvalue()


@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="批量删除应用权限",
        responses={status.HTTP_204_NO_CONTENT: None},
        request=AppPermissionDeleteInputSLZ,
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionDeleteApi(AppPermissionQuerySetMixin, generics.DestroyAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value
    schema_delete_request_body = True

    def delete(self, request, *args, **kwargs):
        slz = AppPermissionDeleteInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data
        resource_dimension_ids = data.get("resource_dimension_ids", [])
        gateway_dimension_ids = data.get("gateway_dimension_ids", [])

        resource_query_set = (
            self.get_resource_queryset().filter(id__in=resource_dimension_ids) if resource_dimension_ids else None
        )
        gateway_query_set = (
            self.get_gateway_queryset().filter(id__in=gateway_dimension_ids) if gateway_dimension_ids else None
        )

        resource_permissions = list(resource_query_set) if resource_query_set is not None else []
        gateway_permissions = list(gateway_query_set) if gateway_query_set is not None else []

        if not resource_permissions and not gateway_permissions:
            raise serializers.ValidationError(_("权限不存在。"))

        if resource_query_set is not None:
            with as_drf_validation_error(SystemManagedAppPermissionError):
                ResourcePermissionHandler.validate_user_managed_permissions(resource_query_set)
        if gateway_query_set is not None:
            with as_drf_validation_error(SystemManagedAppPermissionError):
                ResourcePermissionHandler.validate_user_managed_permissions(gateway_query_set)

        if resource_permissions:
            audit_data = [(instance.id, str(instance), get_model_dict(instance)) for instance in resource_permissions]
            resource_query_set.delete()

            for instance_id, instance_name, data_before in audit_data:
                Auditor.record_permission_op_success(
                    op_type=OpTypeEnum.DELETE,
                    username=request.user.username,
                    gateway_id=request.gateway.id,
                    instance_id=instance_id,
                    instance_name=instance_name,
                    data_before=data_before,
                    data_after={},
                    comment="授权维度：资源",
                )

        if gateway_permissions:
            audit_data = [(instance.id, str(instance), get_model_dict(instance)) for instance in gateway_permissions]
            gateway_query_set.delete()

            for instance_id, instance_name, data_before in audit_data:
                Auditor.record_permission_op_success(
                    op_type=OpTypeEnum.DELETE,
                    username=request.user.username,
                    gateway_id=request.gateway.id,
                    instance_id=instance_id,
                    instance_name=instance_name,
                    data_before=data_before,
                    data_after={},
                    comment="授权维度：网关",
                )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="资源权限主动授权",
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=AppPermissionInputSLZ,
        tags=["WebAPI.Permission"],
    ),
)
class AppResourcePermissionCreateApi(generics.CreateAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        """
        主动授权
        """
        slz = AppPermissionInputSLZ(data=request.data, context={"gateway": request.gateway})
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        AppResourcePermission.objects.save_permissions(
            gateway=request.gateway,
            resource_ids=data["resource_ids"],
            bk_app_code=data["bk_app_code"],
            expire_days=data["expire_days"],
            grant_type=GrantTypeEnum.INITIALIZE.value,
            handled_by=request.user.username,
        )

        # 查询授权后的资源权限
        queryset = AppResourcePermission.objects.filter(
            gateway=request.gateway,
            bk_app_code=data["bk_app_code"],
            resource_id__in=data["resource_ids"],
        )

        Auditor.record_permission_op_success(
            op_type=OpTypeEnum.CREATE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=";".join([str(perm.id) for perm in queryset]),
            instance_name=data["bk_app_code"],
            data_before={},
            data_after=[get_model_dict(perm) for perm in queryset],
            comment="资源权限主动授权",
        )

        return OKJsonResponse(status=status.HTTP_201_CREATED)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="资源权限续期",
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=AppPermissionIDsSLZ,
        tags=["WebAPI.Permission"],
    ),
)
class AppResourcePermissionRenewApi(generics.CreateAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        """
        权限续期
        """
        slz = AppPermissionIDsSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        with as_drf_validation_error(SystemManagedAppPermissionError):
            data_before, data_after, bk_app_codes = ResourcePermissionHandler.renew_resource_permissions_by_ids(
                gateway=request.gateway,
                ids=data["ids"],
                expire_days=data["expire_days"],
                handled_by=request.user.username,
            )
        Auditor.record_permission_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=";".join([str(i) for i in data["ids"]]),
            instance_name=";".join(bk_app_codes),
            data_before=[get_model_dict(perm) for perm in data_before],
            data_after=[get_model_dict(perm) for perm in data_after],
            comment="资源权限续期",
        )

        return OKJsonResponse(status=status.HTTP_201_CREATED)


@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="删除资源权限",
        responses={status.HTTP_204_NO_CONTENT: None},
        parameters=[AppPermissionIDsSLZ],
        tags=["WebAPI.Permission"],
    ),
)
class AppResourcePermissionDeleteApi(AppResourcePermissionQuerySetMixin, generics.DestroyAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        slz = AppPermissionIDsSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = self.get_queryset().filter(id__in=data["ids"])
        if not queryset.exists():
            raise Http404

        with as_drf_validation_error(SystemManagedAppPermissionError):
            ResourcePermissionHandler.validate_user_managed_permissions(queryset)
        instance = queryset[0]
        instance_id = instance.id
        bk_app_code = instance.bk_app_code
        data_before = get_model_dict(instance)
        queryset.delete()

        Auditor.record_permission_op_success(
            op_type=OpTypeEnum.DELETE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=instance_id,
            instance_name=bk_app_code,
            data_before=data_before,
            data_after={},
            comment="授权维度：资源",
        )
        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="网关权限主动授权",
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=AppPermissionInputSLZ,
        tags=["WebAPI.Permission"],
    ),
)
class AppGatewayPermissionCreateApi(generics.CreateAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    def create(self, request, *args, **kwargs):
        """
        主动授权
        """
        slz = AppPermissionInputSLZ(data=request.data, context={"gateway": request.gateway})
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        instance = AppGatewayPermission.objects.save_permissions(
            gateway=request.gateway,
            resource_ids=data["resource_ids"],
            bk_app_code=data["bk_app_code"],
            expire_days=data["expire_days"],
            grant_type=GrantTypeEnum.INITIALIZE.value,
            handled_by=request.user.username,
        )

        Auditor.record_permission_op_success(
            op_type=OpTypeEnum.CREATE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=instance.id,
            instance_name=instance.bk_app_code,
            data_before={},
            data_after=get_model_dict(instance),
            comment="网关权限主动授权",
        )

        return OKJsonResponse(status=status.HTTP_201_CREATED)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="网关权限续期",
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=AppPermissionIDsSLZ,
        tags=["WebAPI.Permission"],
    ),
)
class AppGatewayPermissionRenewApi(generics.CreateAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        """
        权限续期
        """
        slz = AppPermissionIDsSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        with as_drf_validation_error(SystemManagedAppPermissionError):
            data_before, data_after, bk_app_codes = ResourcePermissionHandler.renew_gateway_permissions_by_ids(
                gateway=request.gateway,
                ids=data["ids"],
                expire_days=data["expire_days"],
                handled_by=request.user.username,
            )
        Auditor.record_permission_op_success(
            op_type=OpTypeEnum.MODIFY,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=";".join([str(i) for i in data["ids"]]),
            instance_name=";".join(bk_app_codes),
            data_before=[get_model_dict(perm) for perm in data_before],
            data_after=[get_model_dict(perm) for perm in data_after],
            comment="网关权限续期",
        )

        return OKJsonResponse(status=status.HTTP_201_CREATED)


@method_decorator(
    name="delete",
    decorator=extend_schema(
        description="网关权限删除",
        responses={status.HTTP_204_NO_CONTENT: None},
        parameters=[AppPermissionIDsSLZ],
        tags=["WebAPI.Permission"],
    ),
)
class AppGatewayPermissionDeleteApi(AppGatewayPermissionQuerySetMixin, generics.DestroyAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        slz = AppPermissionIDsSLZ(data=request.query_params)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data

        queryset = self.get_queryset().filter(id__in=data["ids"])
        if not queryset.exists():
            raise Http404

        with as_drf_validation_error(SystemManagedAppPermissionError):
            ResourcePermissionHandler.validate_user_managed_permissions(queryset)
        instance = queryset[0]
        instance_id = instance.id
        bk_app_code = instance.bk_app_code
        data_before = get_model_dict(instance)
        queryset.delete()

        Auditor.record_permission_op_success(
            op_type=OpTypeEnum.DELETE,
            username=request.user.username,
            gateway_id=request.gateway.id,
            instance_id=instance_id,
            instance_name=bk_app_code,
            data_before=data_before,
            data_after={},
            comment="授权维度：网关",
        )

        return OKJsonResponse(status=status.HTTP_204_NO_CONTENT)


class AppPermissionApplyQuerySetMixin:
    def get_queryset(self):
        return (
            AppPermissionApply.objects.filter(gateway=self.request.gateway)
            .exclude(status=ApplyStatusEnum.CANCELED.value)
            .order_by("-id")
        )


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取权限申请单列表",
        responses={status.HTTP_200_OK: AppPermissionApplyOutputSLZ(many=True)},
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionApplyListApi(AppPermissionApplyQuerySetMixin, generics.ListAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value
    queryset = AppPermissionApply.objects.none()  # Model metadata for schema generation.
    filterset_class = AppPermissionApplyFilter

    def list(self, request, *args, **kwargs):
        """
        获取权限申请单列表
        """
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)

        context = {
            "gateway_tenant_id": request.gateway.tenant_id,
            "gateway_tenant_mode": request.gateway.tenant_mode,
        }
        serializer = AppPermissionApplyOutputSLZ(page, many=True, context=context)
        return self.get_paginated_response(serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取权限申请单详情",
        responses={status.HTTP_200_OK: AppPermissionApplyOutputSLZ()},
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionApplyRetrieveApi(AppPermissionApplyQuerySetMixin, generics.RetrieveAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    lookup_field = "id"

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        context = {
            "gateway_tenant_id": request.gateway.tenant_id,
            "gateway_tenant_mode": request.gateway.tenant_mode,
        }
        slz = AppPermissionApplyOutputSLZ(instance, context=context)
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取权限申请记录列表",
        responses={status.HTTP_200_OK: AppPermissionRecordOutputSLZ(many=True)},
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionRecordListApi(generics.ListAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value
    queryset = AppPermissionRecord.objects.none()  # Model metadata for schema generation.
    filterset_class = AppPermissionRecordFilter

    def get_queryset(self):
        return (
            AppPermissionRecord.objects.filter(gateway=self.request.gateway)
            .exclude(status__in=[ApplyStatusEnum.PENDING.value, ApplyStatusEnum.CANCELED.value])
            .order_by("-handled_time")
        )

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)

        serializer = AppPermissionRecordOutputSLZ(
            page,
            many=True,
            context={
                "resource_id_map": ResourceHandler.get_id_to_resource(gateway_id=request.gateway.id),
            },
        )
        return self.get_paginated_response(serializer.data)


@method_decorator(
    name="get",
    decorator=extend_schema(
        description="获取权限申请记录详情",
        responses={status.HTTP_200_OK: AppPermissionRecordOutputSLZ()},
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionRecordRetrieveApi(generics.RetrieveAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    lookup_field = "id"

    def get_queryset(self):
        return AppPermissionRecord.objects.filter(gateway=self.request.gateway).order_by("-handled_time")

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        slz = AppPermissionRecordOutputSLZ(
            instance,
            context={
                "resource_id_map": ResourceHandler.get_id_to_resource(gateway_id=request.gateway.id),
            },
        )
        return OKJsonResponse(data=slz.data)


@method_decorator(
    name="post",
    decorator=extend_schema(
        description="审批操作",
        responses={status.HTTP_201_CREATED: {"type": "object", "additionalProperties": True}},
        request=AppPermissionApplyApprovalInputSLZ,
        tags=["WebAPI.Permission"],
    ),
)
class AppPermissionApplyApprovalApi(AppPermissionApplyQuerySetMixin, generics.CreateAPIView):
    gateway_action = GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        """
        审批操作
        """
        slz = AppPermissionApplyApprovalInputSLZ(data=request.data)
        slz.is_valid(raise_exception=True)

        data = slz.validated_data
        part_resource_ids = data.get("part_resource_ids", {})

        queryset = (
            self.get_queryset().select_for_update().filter(id__in=data["ids"], status=ApplyStatusEnum.PENDING.value)
        )

        for apply in queryset:
            manager = PermissionDimensionManager.get_manager(apply.grant_dimension)
            with as_drf_validation_error(SystemManagedAppPermissionError):
                record = manager.handle_permission_apply(
                    gateway=request.gateway,
                    apply=apply,
                    status=data["status"],
                    comment=data["comment"],
                    handled_by=request.user.username,
                    part_resource_ids=part_resource_ids.get(f"{apply.id}"),
                )
            Auditor.record_permission_op_success(
                op_type=OpTypeEnum.MODIFY,
                username=request.user.username,
                gateway_id=request.gateway.id,
                instance_id=record.id,
                instance_name=record.bk_app_code,
                data_before={},
                data_after=get_model_dict(record),
                comment="权限申请审批",
            )

            try:
                apply_async_on_commit(send_mail_for_perm_handle, args=[record.id])
            except Exception:  # pylint: disable=broad-except
                logger.exception("send mail to applicant fail. record_id=%s", record.id)

        # 删除申请单
        queryset.delete()

        return OKJsonResponse(status=status.HTTP_201_CREATED)
