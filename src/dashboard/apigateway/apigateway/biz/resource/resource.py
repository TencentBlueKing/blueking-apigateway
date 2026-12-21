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
import itertools
import operator
from typing import Any, Dict, List, Set, Tuple

from django.db.models import Q, QuerySet

from apigateway.apps.label.models import APILabel, ResourceLabel
from apigateway.apps.openapi.models import OpenAPIResourceSchema
from apigateway.core.models import Context, Gateway, Proxy, Resource
from apigateway.service.contexts import (
    RESOURCE_OAUTH2_CLIENT_FIELDS,
    ResourceAuthContext,
    strip_resource_oauth2_client_config,
)

from .models import ResourceAuthFilterType


class ResourceHandler:
    # NOTE: only unittest use this func
    @classmethod
    def save_auth_config(cls, resource_id: int, config: Dict[str, Any]):
        """存储资源认证配置"""
        resource = Resource.objects.get(id=resource_id)
        resource_update_fields = []
        for field_name in RESOURCE_OAUTH2_CLIENT_FIELDS:
            if field_name not in config:
                continue
            setattr(resource, field_name, config[field_name])
            resource_update_fields.append(field_name)
        if resource_update_fields:
            resource.save(update_fields=resource_update_fields)

        # 获取当前的配置
        try:
            auth_config = ResourceAuthContext().get_config(resource_id)
        except Context.DoesNotExist:
            auth_config = cls.get_default_auth_config()

        # 用传入的配置，覆盖当前的配置
        auth_config.update(config)
        auth_config = strip_resource_oauth2_client_config(auth_config)

        ResourceAuthContext().save(resource_id, auth_config)

    @staticmethod
    def filter_by_resource_filter_condition(
        gateway_id: int, condition: Dict[str, Any], *, for_pagination: bool = False
    ) -> QuerySet[Resource]:
        """根据前端资源列表筛选条件，筛选出符合条件的资源"""
        queryset = Resource.objects.filter(gateway_id=gateway_id)

        if condition.get("name"):
            queryset = queryset.filter(name__icontains=condition["name"])

        if condition.get("path"):
            queryset = queryset.filter(path__icontains=condition["path"])

        if condition.get("method"):
            queryset = queryset.filter(method__in=condition["method"].split(","))

        if condition.get("kind"):
            queryset = queryset.filter(kind=condition["kind"])

        if condition.get("backend_id"):
            resource_ids = Proxy.objects.filter(
                resource__gateway_id=gateway_id, backend_id=condition["backend_id"]
            ).values_list("resource_id", flat=True)
            queryset = queryset.filter(id__in=resource_ids)

        if condition.get("backend_name"):
            resource_ids = Proxy.objects.filter(
                resource__gateway_id=gateway_id, backend__name=condition["backend_name"]
            ).values_list("resource_id", flat=True)
            queryset = queryset.filter(id__in=resource_ids)

        if condition.get("label_ids"):
            labels = APILabel.objects.filter(gateway_id=gateway_id, id__in=condition["label_ids"])
            resource_ids = (
                ResourceLabel.objects.filter(api_label__in=labels).values_list("resource_id", flat=True).distinct()
            )
            queryset = queryset.filter(id__in=resource_ids)

        if condition.get("keyword"):
            keyword = condition.get("keyword")
            queryset = queryset.filter(
                Q(path__icontains=keyword) | Q(name__icontains=keyword) | Q(description__icontains=keyword)
            )

        if auth_types := condition.get("auth_type"):
            queryset = ResourceHandler._filter_by_auth_type(queryset, auth_types)

        order_by = condition.get("order_by")
        if not for_pagination:
            return queryset.order_by(order_by or "-updated_time")

        if not order_by or order_by == "-id":
            return queryset.order_by("-id")

        # 分页时用资源 ID 固定同值记录的顺序，避免跨页重复或遗漏。
        return queryset.order_by(order_by, "-id")

    @staticmethod
    def _filter_by_auth_type(
        queryset: QuerySet[Resource], auth_types: set[ResourceAuthFilterType]
    ) -> QuerySet[Resource]:
        # 应用认证、用户认证保存在 Context 的 JSON 文本中，批量读取候选资源后再判定。
        resource_ids = list(queryset.values_list("id", flat=True))
        auth_configs = ResourceAuthContext().get_resource_id_to_auth_config(resource_ids)
        matched_ids = []
        for resource_id, config in auth_configs.items():
            user_required = config.get("auth_verified_required")
            app_required = config.get("app_verified_required")
            matches = {
                ResourceAuthFilterType.NONE: user_required is False and app_required is False,
                ResourceAuthFilterType.APP: user_required is False and app_required is True,
                ResourceAuthFilterType.PERSONAL: user_required is True and config["oauth2_personal_client_enabled"],
                ResourceAuthFilterType.PUBLIC: user_required is True and config["oauth2_public_client_enabled"],
                ResourceAuthFilterType.OAUTH: user_required is True and app_required is True,
            }
            if any(matches[auth_type] for auth_type in auth_types):
                matched_ids.append(resource_id)

        return queryset.filter(id__in=matched_ids)

    @staticmethod
    def get_default_auth_config():
        return {
            # 跳过用户认证逻辑，值为 False 时，不根据请求参数中的用户信息校验用户
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": True,
            "resource_perm_required": True,
        }

    @staticmethod
    def save_resource_labels(gateway: Gateway, resource: Resource, label_ids: List[int]):
        """
        存储资源标签
        - 删除未指定的标签

        :param label_ids: 网关标签 ID，忽略不存在的标签
        """
        # 资源当前已有的标签
        remaining_resource_labels = {
            label.api_label_id: label.id for label in ResourceLabel.objects.filter(resource=resource)
        }

        add_resource_labels = []
        for gateway_label in APILabel.objects.filter(gateway=gateway, id__in=label_ids):
            if gateway_label.id in remaining_resource_labels:
                remaining_resource_labels.pop(gateway_label.id)
                continue

            add_resource_labels.append(ResourceLabel(resource=resource, api_label=gateway_label))

        if add_resource_labels:
            # resource label 最多 10 个，不需要指定 batch_size
            ResourceLabel.objects.bulk_create(add_resource_labels)

        if remaining_resource_labels:
            ResourceLabel.objects.filter(id__in=remaining_resource_labels.values()).delete()

    @staticmethod
    def batch_update_resource_labels(gateway: Gateway, resource_ids: List[int], label_ids: List[int]):
        """
        批量存储资源标签
        - 删除未指定的标签

        :param gateway: 网关实例
        :param resource_ids: 资源ID列表，忽略不存在或不属于当前网关的资源
        :param label_ids: 要关联的网关标签ID列表，忽略不存在或不属于当前网关的标签
        """
        resource_ids = ResourceHandler.get_valid_ids(gateway.id, resource_ids)
        label_ids = list(APILabel.objects.filter(gateway=gateway, id__in=label_ids).values_list("id", flat=True))

        # while the unique key of resource_label is (resource_id, api_label_id)
        input_resource_labels = {(r_id, l_id): -1 for r_id in resource_ids for l_id in label_ids}

        current_resource_labels: Dict[Tuple[int, int], int] = {}
        for resource_label in ResourceLabel.objects.filter(resource_id__in=resource_ids):
            key = (resource_label.resource_id, resource_label.api_label_id)
            value = resource_label.id
            current_resource_labels[key] = value

        # to add
        to_add_set = set(input_resource_labels.keys()) - set(current_resource_labels.keys())
        new_resource_labels = [ResourceLabel(resource_id=r_id, api_label_id=l_id) for r_id, l_id in to_add_set]
        if new_resource_labels:
            ResourceLabel.objects.bulk_create(new_resource_labels)

        # to delete
        to_delete_set: Set[Tuple[int, int]] = set(current_resource_labels.keys()) - set(input_resource_labels.keys())
        delete_ids: List[int] = [current_resource_labels[key] for key in to_delete_set]
        if delete_ids:
            ResourceLabel.objects.filter(id__in=delete_ids).delete()

    @staticmethod
    def group_by_gateway_id(resource_ids: List[int]) -> Dict[int, List[int]]:
        """将资源 ID 按网关进行分组"""
        data = Resource.objects.filter(id__in=resource_ids).values("gateway_id", "id").order_by("gateway_id")
        return {
            gateway_id: [item["id"] for item in group]
            for gateway_id, group in itertools.groupby(data, key=operator.itemgetter("gateway_id"))
        }

    @staticmethod
    def get_id_to_resource(gateway_id: int) -> Dict[int, Resource]:
        return {r.id: r for r in Resource.objects.filter(gateway_id=gateway_id)}

    @staticmethod
    def filter_resource_perm_required_ids(resource_ids: List[int]) -> Set[int]:
        """筛选应用认证与校验应用权限都开启的资源，即可以开启“允许申请权限”的资源"""
        auth_configs = ResourceAuthContext().get_resource_id_to_auth_config(resource_ids)
        return {
            resource_id
            for resource_id, config in auth_configs.items()
            if config.get("app_verified_required") and config.get("resource_perm_required")
        }

    @staticmethod
    def get_valid_ids(gateway_id: int, ids: List[int]) -> List[int]:
        return list(Resource.objects.filter(gateway_id=gateway_id, id__in=ids).values_list("id", flat=True))

    @staticmethod
    def get_id_to_schema(ids: List[int]) -> Dict[int, OpenAPIResourceSchema]:
        return {s.resource.id: s for s in OpenAPIResourceSchema.objects.filter(resource_id__in=ids)}
