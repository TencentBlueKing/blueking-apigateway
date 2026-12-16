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
from collections import defaultdict
from functools import cached_property
from typing import TYPE_CHECKING, Any, Dict, List, Set

from blue_krill.cubing_case import shortcuts
from django.conf import settings
from django.utils.translation import gettext as _

from apigateway.apps.label.models import APILabel
from apigateway.apps.plugin.constants import PluginBindingScopeEnum
from apigateway.apps.plugin.models import PluginType
from apigateway.common.gateway_limits import get_max_resource_count
from apigateway.core.constants import HTTP_METHOD_ANY, ResourceKindEnum
from apigateway.core.models import Backend, Gateway, Resource
from apigateway.service.plugin import (
    PluginConfigYamlValidator,
    get_plugin_binding_error,
    is_plugin_compatible_with_resource_kind,
)
from apigateway.utils.list import get_duplicate_items
from apigateway.utils.url import PATH_PARAMETER_PATTERN

from .schema import SchemaValidateErr

if TYPE_CHECKING:
    from apigateway.biz.resource import ResourceData


class ResourceImportValidator:
    """校验导入的资源是否合法(逻辑上进行校验)"""

    def __init__(
        self,
        gateway: Gateway,
        resource_data_list: List[ResourceData],
        need_delete_unspecified_resources: bool = False,
    ):
        """
        :param resource_data_list: 资源数据列表
        :param need_delete_unspecified_resources: 是否删除未指定资源；已创建，但未在 resource_data_list 中指定的资源，即为未指定资源
        """
        self.gateway = gateway
        self.resource_data_list = resource_data_list
        self.need_delete_unspecified_resources = need_delete_unspecified_resources
        self._unchanged_resources = self._get_unchanged_resources()
        self.schema_validate_result: List[SchemaValidateErr] = []

    def validate(self):
        self._validate_method_path()
        self._validate_route_changes()
        self._validate_method()
        self._validate_kind()
        self._validate_name()
        self._validate_match_subpath()
        self._validate_resource_count()
        self._validate_resource_field_length()
        self._validate_label_count()
        self._validate_label_name()
        self._validate_plugin_type()
        self._validate_plugin_bindings()
        self._validate_plugin_config()
        self._validate_backend()
        return self.schema_validate_result

    def _get_unchanged_resources(self) -> List[Dict[str, Any]]:
        """
        获取不会发生变化的资源，便于校验数据；不会发生变化的资源 + resource_data_list 中资源，即为最终的全量资源
        - 如果需要删除未指定的资源，则所有资源均会变化，返回空列表
        - 如果不删除未指定的资源，则未指定的资源，即为不会变化的资源
        """
        if self.need_delete_unspecified_resources:
            return []

        return self.get_unspecified_resources()

    def get_unspecified_resources(self) -> List[Dict[str, Any]]:
        """获取未指定的资源。未指定的资源，指已创建的资源中，未被选中的资源"""
        specified_resource_ids = [
            resource_data.resource.id for resource_data in self.resource_data_list if resource_data.resource
        ]
        return list(
            Resource.objects.filter(gateway=self.gateway)
            .exclude(id__in=specified_resource_ids)
            .values("id", "name", "method", "path")
        )

    def _get_label_names(self) -> Set[str]:
        label_names = set()
        for resource_data in self.resource_data_list:
            label_names.update(resource_data.metadata.get("labels", []))

        return label_names

    def _validate_method_path(self):
        """校验 method + path 不能重复"""
        unchanged_resource_keys = {
            f"{resource['method']}:{resource['path']}" for resource in self._unchanged_resources
        }
        resource_keys = set()
        for resource_data in self.resource_data_list:
            key = f"{resource_data.method}:{resource_data.path}"
            if key in unchanged_resource_keys:
                validate_err = SchemaValidateErr(
                    _("资源请求方法+请求路径重复，method={method}, path={path} 已被现有资源占用，请检查。").format(
                        method=resource_data.method, path=resource_data.path
                    ),
                    f"$.paths.{resource_data.path}",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)
            if key in resource_keys:
                validate_err = SchemaValidateErr(
                    _(
                        "资源请求方法+请求路径重复，method={method}, path={path} 在当前配置数据中被多次使用，请检查。"
                    ).format(method=resource_data.method, path=resource_data.path),
                    f"$.paths.{resource_data.path}",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

            resource_keys.add(key)

    def _validate_route_changes(self):
        route_changes = [item for item in self.resource_data_list if item.metadata.get("route_change")]
        if not route_changes:
            return

        # APISIX route matching ignores parameter names and accepts paths with or without a trailing slash.
        def route_key(path: str) -> str:
            return PATH_PARAMETER_PATTERN.sub("{}", path.strip("/"))

        # Check current routes as well as the requested routes. A resource's current
        # route still counts as occupied if this batch moves it or prunes it with delete=true.
        # For example, a moving to GET /b/{id} conflicts with b's current GET /b/{bid},
        # even if the same batch moves b to GET /c.
        routes_by_path: dict[str, list[tuple[int | None, str, str, str]]] = defaultdict(list)
        for pk, name, method, path in Resource.objects.filter(gateway=self.gateway).values_list(
            "id", "name", "method", "path"
        ):
            routes_by_path[route_key(path)].append((pk, name, method, path))

        for item in self.resource_data_list:
            pk = item.resource.id if item.resource else None
            routes_by_path[route_key(item.path)].append((pk, item.name, item.method, item.path))

        for item in route_changes:
            resource = item.resource
            assert resource is not None  # Only a matched resource can have a route change.
            for pk, name, method, path in routes_by_path[route_key(item.path)]:
                if pk == resource.id:
                    continue
                if method == item.method or HTTP_METHOD_ANY in (method, item.method):
                    self.schema_validate_result.append(
                        SchemaValidateErr(
                            _(
                                "资源 {name} 无法迁移到 {method} {path}。目标路由与资源 {other_name} 的 "
                                "{other_method} {other_path} 冲突。"
                            ).format(
                                name=item.name,
                                method=item.method,
                                path=item.path,
                                other_name=name,
                                other_method=method,
                                other_path=path,
                            ),
                            f"$.paths.{item.path}.{item.method.lower()}",
                            absolute_path=[],
                        )
                    )
                    break

    def _validate_method(self):
        """
        校验请求方法
        - 同一路径下，如果存在 ANY 请求方法，则不能存在其它请求方法
        """
        path_to_methods = defaultdict(list)
        for resource in self._unchanged_resources:
            path_to_methods[resource["path"]].append(resource["method"])
        for resource_data in self.resource_data_list:
            path_to_methods[resource_data.path].append(resource_data.method)

        for path, methods in path_to_methods.items():
            if HTTP_METHOD_ANY in methods and len(methods) > 1:
                validate_err = SchemaValidateErr(
                    _(
                        "当前配置数据及已有资源数据中，请求路径 {path} 下，同时存在 {method_any} 及其它请求方法。"
                    ).format(path=path, method_any=HTTP_METHOD_ANY),
                    f"$.paths.{path}",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

    def _validate_name(self):
        """校验资源名称不能重复"""
        unchanged_resource_names = {item["name"] for item in self._unchanged_resources}
        lower_resource_names = defaultdict(list)
        resource_names = set()

        for obj in Resource.objects.filter(gateway=self.gateway):
            if obj.name is None:
                continue
            lower_obj_name = shortcuts.to_lower_dash_case(obj.name)
            lower_resource_names[lower_obj_name].append(obj.id)

        for resource_data in self.resource_data_list:
            match_conflict = resource_data.metadata.get("resource_match_conflict")
            if match_conflict:
                if match_conflict["allow_route_change"]:
                    message = _(
                        "资源路由迁移冲突。本次导入的 operationId={operation_id}（{method} {path}）"
                        "已匹配到同一个已有资源。请只保留一个条目更新该资源。"
                    )
                else:
                    message = _(
                        "路径参数改名冲突。本次导入的 operationId={operation_id}（{method} {path}）"
                        "已匹配到同一个已有资源。请只保留一个条目更新该资源。"
                    )
                self.schema_validate_result.append(
                    SchemaValidateErr(
                        message.format(**match_conflict),
                        f"$.paths.{resource_data.path}.{resource_data.method.lower()}.operationId",
                        absolute_path=[],
                    )
                )
                continue

            if resource_data.name in unchanged_resource_names:
                validate_err = SchemaValidateErr(
                    _("资源名称重复，operationId={name} 已被现有资源占用，请检查。").format(name=resource_data.name),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.operationId",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

            lower_name = shortcuts.to_lower_dash_case(resource_data.name)
            # 同时检查导入资源中是否有存在冲突的情况
            if resource_data.name in resource_names or lower_name in resource_names:
                validate_err = SchemaValidateErr(
                    _("资源名称重复，operationId={name} 在当前配置数据中被多次使用，请检查。").format(
                        name=resource_data.name
                    ),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.operationId",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

            resource_ids = lower_resource_names.get(lower_name)
            # 如果有 resource_ids，说明数据库中可能存在多条 lower_name 同名的记录。
            # not resource_data.resource: 为空则是创建数据，但此时库中已有同名记录，创建会产生冲突。
            # resource.id not in resource_ids：同名记录中不包含当前资源id，名称已被其他资源占用，更新会产生冲突。
            # len(resource_ids) > 1: 同名记录包含当前资源id，但记录数量大于1，说明还有其他同名资源，更新会覆盖其他资源。
            if resource_ids and (
                not resource_data.resource or resource_data.resource.id not in resource_ids or len(resource_ids) > 1
            ):
                validate_err = SchemaValidateErr(
                    _(
                        "网关下资源名称 {name} 已被占用，可能原因："
                        "1. 名称与已有资源完全相同；"
                        "2. 名称归一化后与已有资源相同（如 get_foo 与 getFoo）；"
                        "3. 名称未变，但请求方法（method）或请求路径（path）已修改，导入时被识别为新增资源。"
                        "请检查 operationId、method 和 path，确保资源名称及其归一化名称唯一。"
                    ).format(name=resource_data.name),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.operationId",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

            resource_names.add(resource_data.name)
            # 避免导入数据存在 lower_name 冲突
            resource_names.add(lower_name)

    def _validate_match_subpath(self):
        for resource_data in self.resource_data_list:
            if resource_data.backend_config is None:
                continue
            if resource_data.match_subpath != resource_data.backend_config.match_subpath:
                validate_err = SchemaValidateErr(
                    _(
                        "当前配置数据中，资源 method={method}, path={path}，前端配置中的 match_subpath 与后端配置中的 match_subpath 值必须相同。"
                    ).format(method=resource_data.method, path=resource_data.path),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource.matchSubpath",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

    def _validate_kind(self):
        for resource_data in self.resource_data_list:
            path = f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource"
            if resource_data.kind == ResourceKindEnum.AI.value and not self.gateway.is_ai_gateway:
                self.schema_validate_result.append(
                    SchemaValidateErr(_("普通网关不支持模型代理资源"), f"{path}.kind", absolute_path=[])
                )
            if resource_data.kind == ResourceKindEnum.AI.value and resource_data.method != "POST":
                self.schema_validate_result.append(
                    SchemaValidateErr(_("模型代理资源只支持 POST"), f"{path}.kind", absolute_path=[])
                )
            if resource_data.resource and resource_data.resource.kind != resource_data.kind:
                self.schema_validate_result.append(
                    SchemaValidateErr(_("资源 kind 创建后不能修改"), f"{path}.kind", absolute_path=[])
                )
            if resource_data.backend and resource_data.backend.kind != resource_data.kind:
                self.schema_validate_result.append(
                    SchemaValidateErr(_("资源 kind 与后端服务 kind 不一致"), f"{path}.backend", absolute_path=[])
                )

    def _validate_resource_count(self):
        count = len(self.resource_data_list) + len(self._unchanged_resources)
        max_resource_count = get_max_resource_count(self.gateway.name)
        if count > max_resource_count:
            validate_err = SchemaValidateErr(
                _("每个网关最多创建 {count} 个资源。").format(count=max_resource_count), "$.paths", absolute_path=[]
            )
            self.schema_validate_result.append(validate_err)

    def _validate_resource_field_length(self):
        """校验资源字段长度是否超出数据库限制"""
        # 定义字段长度限制，与 Resource 模型保持一致
        field_limits = {
            "name": 256,
            "description": 2048,
            "description_en": 2048,
            "path": 2048,
        }

        for resource_data in self.resource_data_list:
            # 校验 name 长度
            if resource_data.name and len(resource_data.name) > field_limits["name"]:
                validate_err = SchemaValidateErr(
                    _(
                        "资源名称长度超出限制，operationId={name} 长度为 {length}，最大允许长度为 {max_length}。"
                    ).format(
                        name=resource_data.name,
                        length=len(resource_data.name),
                        max_length=field_limits["name"],
                    ),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.operationId",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

            # 校验 description 长度
            if resource_data.description and len(resource_data.description) > field_limits["description"]:
                validate_err = SchemaValidateErr(
                    _(
                        "资源描述长度超出限制，资源 {name} 的 description 长度为 {length}，最大允许长度为 {max_length}。"
                    ).format(
                        name=resource_data.name,
                        length=len(resource_data.description),
                        max_length=field_limits["description"],
                    ),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.description",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

            # 校验 description_en 长度
            if resource_data.description_en and len(resource_data.description_en) > field_limits["description_en"]:
                validate_err = SchemaValidateErr(
                    _(
                        "资源英文描述长度超出限制，资源 {name} 的 description_en 长度为 {length}，最大允许长度为 {max_length}。"
                    ).format(
                        name=resource_data.name,
                        length=len(resource_data.description_en),
                        max_length=field_limits["description_en"],
                    ),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource.descriptionEn",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

            # 校验 path 长度
            if resource_data.path and len(resource_data.path) > field_limits["path"]:
                validate_err = SchemaValidateErr(
                    _(
                        "资源路径长度超出限制，资源 {name} 的 path 长度为 {length}，最大允许长度为 {max_length}。"
                    ).format(
                        name=resource_data.name,
                        length=len(resource_data.path),
                        max_length=field_limits["path"],
                    ),
                    f"$.paths.{resource_data.path}",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

    def _validate_label_count(self):
        label_names = self._get_label_names()

        if not label_names:
            return

        exist_label_names = set(APILabel.objects.filter(gateway=self.gateway).values_list("name", flat=True))
        if len(label_names | exist_label_names) > settings.MAX_LABEL_COUNT_PER_GATEWAY:
            validate_err = SchemaValidateErr(
                _("每个网关最多创建 {max_count} 个标签。").format(max_count=settings.MAX_LABEL_COUNT_PER_GATEWAY),
                "$.paths.*.tags",
                absolute_path=[],
            )
            self.schema_validate_result.append(validate_err)

    def _validate_label_name(self):
        label_names = self._get_label_names()

        if not label_names:
            return

        # 仅忽略大小写判重，保留分隔符差异。资源删除后网关标签仍会保留，
        # 若使用 to_lower_dash_case，旧标签 a-bc 会阻止新版本导入 a_bc。
        conflict_names = set()
        label_name_map = defaultdict(list)
        for name in label_names:
            lower_name = name.lower()
            label_name_map[lower_name].append(name)

            if len(label_name_map[lower_name]) > 1:
                conflict_names.update([lower_name])

        # 检查是否与当前配置数据的标签存在大小写冲突
        for name in conflict_names:
            validate_err = SchemaValidateErr(
                _("当前配置数据的标签存在大小写冲突：【{import_label_names}】，请使用统一的命名格式。").format(
                    import_label_names="，".join(label_name_map[name])
                ),
                "$.paths.*.tags",
                absolute_path=[],
            )
            self.schema_validate_result.append(validate_err)

        exist_label_name_map = {}
        for name in APILabel.objects.filter(gateway=self.gateway).values_list("name", flat=True):
            exist_label_name_map[name.lower()] = name

        if not exist_label_name_map:
            return

        for name in label_names:
            lower_name = name.lower()

            # 检查是否与数据库中的标签存在大小写冲突
            exist_label_name = exist_label_name_map.get(lower_name)
            if exist_label_name and name != exist_label_name:
                validate_err = SchemaValidateErr(
                    _(
                        "标签 {name} 与已存在的标签 {exist_label_name} 存在大小写冲突，请与已存在的标签保持统一命名格式。"
                    ).format(name=name, exist_label_name=exist_label_name),
                    "$.paths.*.tags",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

    @cached_property
    def _plugin_types(self) -> Dict[str, PluginType]:
        return {plugin.code: plugin for plugin in PluginType.objects.all()}

    def _validate_plugin_type(self):
        """
        校验插件类型
        - 1. 资源绑定的插件，插件类型不能重复
        - 2. 插件类型必须已存在
        """
        for resource_data in self.resource_data_list:
            if resource_data.plugin_configs is None:
                continue

            resource_plugin_types = [config.type for config in resource_data.plugin_configs]
            duplicate_types = get_duplicate_items(resource_plugin_types)
            if duplicate_types:
                validate_err = SchemaValidateErr(
                    _("资源绑定的插件类型重复，资源名称：{resource_name}，重复的插件类型：{duplicate_types}").format(
                        resource_name=resource_data.name,
                        duplicate_types=", ".join(duplicate_types),
                    ),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)
            # 校验插件类型
            types = set(resource_plugin_types)
            not_exist_types = types - self._plugin_types.keys()
            if not_exist_types:
                validate_err = SchemaValidateErr(
                    _("插件类型 {not_exist_types} 不存在。").format(not_exist_types=", ".join(not_exist_types)),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)

    def _validate_plugin_config(self):
        """
        校验插件配置
        - 1. 插件配置，必须符合插件类型的 schema 约束
        """
        yaml_validator = PluginConfigYamlValidator()

        for resource_data in self.resource_data_list:
            if resource_data.plugin_configs is None:
                continue

            for plugin_config_data in resource_data.plugin_configs:
                plugin_type = self._plugin_types.get(plugin_config_data.type)
                if plugin_type is None:
                    # 不存在的插件已由 _validate_plugin_type 报错。
                    continue
                try:
                    yaml_validator.validate(
                        plugin_type.code,
                        plugin_config_data.yaml,
                        plugin_type.schema.schema if plugin_type.schema is not None else None,
                    )
                except Exception as err:  # pylint: disable=broad-except
                    validate_err = SchemaValidateErr(
                        _(
                            "资源的插件配置校验失败，资源名称：{resource_name}，插件类型：{plugin_type_code}，错误信息：{err}。"
                        ).format(
                            resource_name=resource_data.name,
                            plugin_type_code=plugin_type.code,
                            err=err,
                        ),
                        f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource",
                        absolute_path=[],
                    )
                    self.schema_validate_result.append(validate_err)

    def _validate_plugin_bindings(self):
        for resource_data in self.resource_data_list:
            if resource_data.plugin_configs is None:
                continue

            incompatible_plugin_codes = []
            for config in resource_data.plugin_configs:
                plugin_type = self._plugin_types.get(config.type)
                if plugin_type is None:
                    continue
                if not is_plugin_compatible_with_resource_kind(config.type, resource_data.kind):
                    incompatible_plugin_codes.append(config.type)
                    continue

                error = get_plugin_binding_error(plugin_type, PluginBindingScopeEnum.RESOURCE)
                if error:
                    self.schema_validate_result.append(
                        SchemaValidateErr(
                            _("资源 {name} 的插件绑定失败：{error}").format(name=resource_data.name, error=error),
                            f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource",
                            absolute_path=[],
                        )
                    )

            if not incompatible_plugin_codes:
                continue

            self.schema_validate_result.append(
                SchemaValidateErr(
                    _("资源绑定了与资源类型不兼容的插件，资源名称：{resource_name}，插件类型：{plugin_types}").format(
                        resource_name=resource_data.name,
                        plugin_types=", ".join(incompatible_plugin_codes),
                    ),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource",
                    absolute_path=[],
                )
            )

    def _validate_backend(self):
        """
        校验resource 绑定的backend
        - backend_name必须存在
        """
        backends = {backend.name: backend for backend in Backend.objects.filter(gateway=self.gateway)}

        for resource_data in self.resource_data_list:
            if resource_data.backend is None:
                continue
            backend = backends.get(resource_data.backend.name)
            if not backend:
                validate_err = SchemaValidateErr(
                    _("资源的后端服务校验失败，资源名称：{resource_name}，后端服务：{backend_name} 不存在").format(
                        resource_name=resource_data.name,
                        backend_name=resource_data.backend.name,
                    ),
                    f"$.paths.{resource_data.path}.{resource_data.method.lower()}.x-bk-apigateway-resource.backend",
                    absolute_path=[],
                )
                self.schema_validate_result.append(validate_err)
