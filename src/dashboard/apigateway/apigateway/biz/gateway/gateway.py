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

import logging
from collections import defaultdict
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from pydantic import BaseModel, Field, TypeAdapter, field_validator

from apigateway.apps.data_plane.models import DataPlane, GatewayDataPlaneBinding
from apigateway.apps.metrics.models import StatisticsAppRequestByDay, StatisticsGatewayRequestByDay
from apigateway.apps.plugin.models import PluginBinding
from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.apps.skill.models import SkillMetadata
from apigateway.apps.support.models import ReleasedResourceDoc
from apigateway.biz.iam import (
    apply_gateway_member_snapshots_to_iam,
    build_gateway_member_snapshot,
)
from apigateway.biz.iam.constants import BK_IAM_V4_SYSTEM_ID
from apigateway.biz.release import ReleaseHandler
from apigateway.biz.stage import StageHandler
from apigateway.common.tenant.query import gateway_filter_by_maintainer_tenant_id
from apigateway.core.constants import (
    ContextScopeTypeEnum,
    GatewayKindEnum,
    GatewayOperationSourceEnum,
    GatewayOperationStatusEnum,
    GatewayStatusEnum,
    GatewayTypeEnum,
)
from apigateway.core.gateway_auth import GatewayAuthConfig
from apigateway.core.gateway_name import (
    normalize_display_name,
    normalize_display_name_en,
)
from apigateway.core.models import Backend, BackendConfig, Context, Gateway, Release, Resource, Stage
from apigateway.service.alarm_strategy import create_default_alarm_strategy
from apigateway.service.contexts import GatewayAuthContext
from apigateway.service.data_plane import validate_gateway_data_plane_compatibility
from apigateway.service.gateway_jwt import GatewayJWTHandler
from apigateway.service.gateway_name import validate_gateway_name_kind
from apigateway.service.resource import delete_gateway_resource_versions, delete_gateway_resources
from apigateway.utils.dict import deep_update

from .app_binding import GatewayAppBindingHandler
from .members import add_gateway_administrators, replace_gateway_administrators
from .related_app import GatewayRelatedAppHandler

if TYPE_CHECKING:
    from apigateway.common.constants import CallSourceTypeEnum

logger = logging.getLogger(__name__)


# 运营状态查询时间范围，默认 180 天
# 用于查询网关的运营状态，如果网关在最近 180 天内有请求数据，则认为网关处于活跃状态
OPERATION_STATUS_DELTA_DAYS = 180


def _is_official_gateway_type(gateway_type: Optional[GatewayTypeEnum]) -> bool:
    if gateway_type is None:
        return False

    return gateway_type.value in (GatewayTypeEnum.SUPER_OFFICIAL_API.value, GatewayTypeEnum.OFFICIAL_API.value)


class GatewayData(BaseModel):
    name: str = Field(...)
    display_name: Optional[str] = Field(default=None)
    display_name_en: Optional[str] = Field(default=None)
    description: str = Field(default="")
    description_en: Optional[str] = Field(default=None)
    maintainers: List[str] = Field(default_factory=list)
    status: int = Field(...)
    is_public: bool = Field(default=False)
    gateway_type: Optional[GatewayTypeEnum] = Field(default=None)
    user_config: Optional[Dict] = Field(default=None)
    kind: int = Field(default=GatewayKindEnum.NORMAL.value)
    # allow_auth_from_params/allow_delete_sensitive_params 默认值 None，即默认不修改此配置，
    # 上层如需修改，需明确指定配置值
    allow_auth_from_params: Optional[bool] = Field(default=None)
    allow_delete_sensitive_params: Optional[bool] = Field(default=None)
    # 默认值 None：新建网关按开启处理，更新网关时保留当前值
    oauth2_app_enabled: Optional[bool] = Field(default=None)

    tenant_mode: Optional[str] = Field(default=None)
    tenant_id: Optional[str] = Field(default=None)

    @field_validator("gateway_type")
    def validate_gateway_type(cls, v):  # noqa: N805
        return GatewayTypeEnum(v) if isinstance(v, int) else v


class GatewayHandler:
    @staticmethod
    def list_gateways_by_user(
        username: str,
        tenant_id: str = "",
        roles: Tuple[str, ...] = (GatewayRoleEnum.ADMINISTRATOR.value,),
    ) -> List[Gateway]:
        """获取用户有权限的网关列表"""
        gateway_ids = GatewayMember.objects.list_gateway_ids_by_username(username, roles)
        queryset = Gateway.objects.filter(
            id__in=gateway_ids,
        )
        if tenant_id:
            queryset = gateway_filter_by_maintainer_tenant_id(queryset, tenant_id)

        return list(queryset)

    @staticmethod
    def get_stages_with_release_status(gateway_ids: List[int]) -> Dict[int, list]:
        """
        查询网关环境，并添加环境发布状态

        :return: e.g.
        {
            1: [
                {
                    "id": 10,
                    "name": "prod",
                    "released": True,
                }
            ]
        }
        """
        stages = Stage.objects.filter(gateway_id__in=gateway_ids).values("id", "name", "gateway_id")
        released_stage_ids = ReleaseHandler.get_released_stage_ids(gateway_ids)
        stage_release_status = dict.fromkeys(released_stage_ids, True)

        gateway_id_to_stages = defaultdict(list)
        for stage in stages:
            gateway_id_to_stages[stage["gateway_id"]].append(
                {
                    "id": stage["id"],
                    "name": stage["name"],
                    "released": stage_release_status.get(stage["id"], False),
                }
            )

        return gateway_id_to_stages

    @staticmethod
    def list_public_released_gateways():
        return Gateway.objects.filter(
            status=GatewayStatusEnum.ACTIVE.value,
            is_public=True,
            id__in=Release.objects.values_list("gateway_id", flat=True),
        )

    @staticmethod
    def get_gateway_auth_config(gateway_id: int) -> dict:
        """
        获取网关当前的认证配置
        """
        try:
            return GatewayAuthContext().get_config(gateway_id)
        except Context.DoesNotExist:
            return {}

    @staticmethod
    def save_auth_config(
        gateway_id: int,
        user_auth_type: Optional[str] = None,
        user_conf: Optional[dict] = None,
        api_type: Optional[GatewayTypeEnum] = None,
        allow_update_api_auth: Optional[bool] = None,
        unfiltered_sensitive_keys: Optional[List[str]] = None,
        allow_auth_from_params: Optional[bool] = None,
        allow_delete_sensitive_params: Optional[bool] = None,
    ):
        """
        存储网关认证配置

        :param gateway_id: 网关 id
        :param user_auth_type:
        :param user_conf: 用户类型为 default 的用户的认证配置
        :param api_type: 网关类型，只有 ESB 才能被设置为 SUPER_OFFICIAL_API 网关，网关会将所有请求参数透传给其后端服务
        :param allow_update_api_auth: 是否允许编辑网关资源安全设置中的应用认证配置
        :param unfiltered_sensitive_keys: 网关请求后端时，不去除的敏感字段
        :param allow_auth_from_params: 网关从请求中获取认证信息时，是否允许从请求参数 (querystring, body 等) 获取认证信息；如果不允许，则只能从请求头获取
        :param allow_delete_sensitive_params: 网关转发请求到后端时，是否需要删除请求参数（querystring, body 等）中的敏感参数
        """
        new_config: Dict[str, Any] = {}

        if user_auth_type is not None:
            new_config["user_auth_type"] = user_auth_type

        if user_conf is not None:
            new_config["user_conf"] = user_conf

        if api_type is not None:
            new_config["api_type"] = api_type.value

        if allow_update_api_auth is not None:
            new_config["allow_update_api_auth"] = allow_update_api_auth

        if unfiltered_sensitive_keys is not None:
            new_config["unfiltered_sensitive_keys"] = unfiltered_sensitive_keys

        if allow_auth_from_params is not None:
            new_config["allow_auth_from_params"] = allow_auth_from_params

            # 多租户版本，只允许从请求头获取认证信息，如果注册方配置 allow_auth_from_params 为 True，则强制设置为 False
            if allow_auth_from_params and settings.ENABLE_MULTI_TENANT_MODE:
                logger.warning(
                    "multi-tenant mode, allow_auth_from_params=True is not supported, force set to False, "
                    "gateway_id=%s",
                    gateway_id,
                )
                new_config["allow_auth_from_params"] = False

        if allow_delete_sensitive_params is not None:
            new_config["allow_delete_sensitive_params"] = allow_delete_sensitive_params

        if not new_config:
            return None

        current_config = GatewayHandler.get_gateway_auth_config(gateway_id)

        # 因用户配置为 dict，参数 user_conf 仅传递了部分用户配置，因此需合并当前配置与传入配置
        gateway_auth_config = GatewayAuthConfig.model_validate(deep_update(current_config, new_config))

        return GatewayAuthContext().save(gateway_id, gateway_auth_config.config)

    @staticmethod
    def save_related_data(
        gateway: Gateway,
        user_auth_type: str,
        username: str,
        related_app_code: Optional[str] = None,
        user_config: Optional[dict] = None,
        unfiltered_sensitive_keys: Optional[List[str]] = None,
        api_type: Optional[GatewayTypeEnum] = None,
        allow_auth_from_params: Optional[bool] = None,
        allow_delete_sensitive_params: Optional[bool] = None,
        app_codes_to_binding: Optional[List[str]] = None,
        # 用于标识创建网关的来源
        source: Optional[CallSourceTypeEnum] = None,
    ):
        # 1. save gateway auth_config
        GatewayHandler.save_auth_config(
            gateway.id,
            user_auth_type=user_auth_type,
            user_conf=user_config,
            unfiltered_sensitive_keys=unfiltered_sensitive_keys,
            api_type=api_type,
            allow_auth_from_params=allow_auth_from_params,
            allow_delete_sensitive_params=allow_delete_sensitive_params,
        )

        # 2. save jwt
        GatewayJWTHandler.create_jwt(gateway)

        # 3. create default stage
        StageHandler().create_default(gateway, created_by=username, source=source)

        # 4. create default alarm-strategy
        create_default_alarm_strategy(gateway, created_by=username)

        # 5. create related app
        if related_app_code:
            GatewayRelatedAppHandler.add_related_app(gateway.id, related_app_code)

        # 6. update gateway app binding
        if app_codes_to_binding is not None:
            GatewayAppBindingHandler.update_gateway_app_bindings(gateway, app_codes_to_binding)

    @staticmethod
    def sync_gateway(
        gateway: Optional[Gateway],
        data: dict,
        bk_app_code: str,
        username: str,
        source: Optional[CallSourceTypeEnum],
        data_plane_ids: Optional[List[int]],
    ) -> Gateway:
        """Create or update a gateway through the shared sync entrypoint."""
        saver = GatewaySaver(
            id=gateway.id if gateway is not None else None,
            data=TypeAdapter(GatewayData).validate_python(data),
            bk_app_code=bk_app_code,
            username=username,
            source=source,
            data_plane_ids=data_plane_ids,
            skip_missing_users=True,
        )
        return saver.save()

    @staticmethod
    def bind_to_data_planes(gateway: Gateway, data_plane_ids: List[int], username: str = ""):
        """Bind a gateway to the given data planes."""
        data_planes = DataPlane.objects.filter(id__in=data_plane_ids)
        data_plane_map = {dp.id: dp for dp in data_planes}
        validate_gateway_data_plane_compatibility(gateway, data_plane_map.values())

        for dp_id in data_plane_ids:
            data_plane = data_plane_map.get(dp_id)
            if not data_plane:
                logger.warning("data plane id=%s not found when binding gateway '%s'", dp_id, gateway.name)
                continue
            GatewayDataPlaneBinding.objects.bind_gateway_to_data_plane(
                gateway=gateway,
                data_plane=data_plane,
                created_by=username or "system",
            )
            logger.info("Bound gateway '%s' to data plane '%s'", gateway.name, data_plane.name)

    @staticmethod
    @transaction.atomic
    def delete_gateway(gateway_id: int, operated_by: Optional[str] = None):
        gateway = Gateway.objects.select_for_update().get(id=gateway_id)
        member_snapshot = build_gateway_member_snapshot(GatewayMember.objects.filter(gateway_id=gateway_id))

        # 1. delete gateway context

        Context.objects.delete_by_scope_ids(
            scope_type=ContextScopeTypeEnum.GATEWAY.value,
            scope_ids=[gateway_id],
        )

        # 2. delete release

        Release.objects.delete_by_gateway_id(gateway_id)

        # 3. delete backend config
        BackendConfig.objects.filter(gateway_id=gateway_id).delete()

        # 4. delete stage

        StageHandler.delete_by_gateway_id(gateway_id)

        # 5. delete resource

        delete_gateway_resources(gateway_id)

        # 6. delete resource-version

        delete_gateway_resource_versions(gateway_id)

        # 7. plugin bindings

        PluginBinding.objects.delete_by_gateway_id(gateway_id)

        # 8. delete backend

        Backend.objects.filter(gateway_id=gateway_id).delete()

        # 9. delete stats
        StatisticsGatewayRequestByDay.objects.filter(gateway_id=gateway_id).delete()
        StatisticsAppRequestByDay.objects.filter(gateway_id=gateway_id).delete()

        # 10. gateway skills are deleted by cascade below; current_version is PROTECT, clear it first
        SkillMetadata.objects.filter(gateway_id=gateway_id).update(current_version=None)

        # 11. revoke IAM authorizations and delete gateway
        iam_operator = None
        if settings.BK_IAM_V4_ENABLED:
            iam_operator = operated_by or BK_IAM_V4_SYSTEM_ID
            apply_gateway_member_snapshots_to_iam(gateway, member_snapshot, {}, iam_operator)

        try:
            gateway.delete()
        except Exception:
            if iam_operator is not None:
                try:
                    apply_gateway_member_snapshots_to_iam(gateway, {}, member_snapshot, iam_operator)
                except Exception:
                    logger.critical(
                        "failed to restore gateway IAM authorizations after gateway deletion failed, gateway_id=%s",
                        gateway_id,
                        exc_info=True,
                    )
            raise

    @staticmethod
    def get_docs_url(gateway: Gateway) -> str:
        # 如果网关未启用则不提供文档地址
        if not gateway.is_active:
            return ""

        # 如果是非公开的不显示文档链接
        if not gateway.is_public:
            return ""

        # 对于没有发布过的也不显示文档链接
        stage_ids = ReleaseHandler.get_released_stage_ids([gateway.id])
        if len(stage_ids) == 0:
            return ""

        # 如果无可展示的资源文档，则不提供文档地址
        if ReleasedResourceDoc.objects.filter(gateway=gateway).exists():
            return settings.API_DOCS_URL_TMPL.format(api_name=gateway.name)
        return ""

    @staticmethod
    def get_bk_api_url_tmpl(gateway_id: int) -> str:
        """Get the bk_api_url_tmpl for a gateway from its bound data plane, with fallback to settings.
        If gateway bound to multiple data_planes, only use the first data_plane's bk_api_url_tmpl
        """
        binding = (
            GatewayDataPlaneBinding.objects.filter(gateway_id=gateway_id)
            .select_related("data_plane")
            .order_by("data_plane_id")
            .first()
        )
        if binding and binding.data_plane.bk_api_url_tmpl:
            return binding.data_plane.bk_api_url_tmpl

        logger.warning(
            "Gateway %s has no data plane with bk_api_url_tmpl configured, falling back to settings.BK_API_URL_TMPL",
            gateway_id,
        )

        return settings.BK_API_URL_TMPL

    @staticmethod
    def get_gateway_id_to_bk_api_url_tmpl(gateway_ids: List[int]) -> Dict[int, str]:
        gateway_id_to_bk_api_url_tmpl: Dict[int, str] = {}
        seen_gateway_ids = set()
        bindings = (
            GatewayDataPlaneBinding.objects.filter(gateway_id__in=gateway_ids)
            .select_related("data_plane")
            .order_by("gateway_id", "data_plane_id")
        )
        for binding in bindings:
            if binding.gateway_id in seen_gateway_ids:
                continue

            seen_gateway_ids.add(binding.gateway_id)
            if binding.data_plane.bk_api_url_tmpl:
                gateway_id_to_bk_api_url_tmpl[binding.gateway_id] = binding.data_plane.bk_api_url_tmpl

        result = {}
        for gateway_id in gateway_ids:
            bk_api_url_tmpl = gateway_id_to_bk_api_url_tmpl.get(gateway_id)
            if bk_api_url_tmpl:
                result[gateway_id] = bk_api_url_tmpl
                continue

            logger.warning(
                "Gateway %s has no data plane with bk_api_url_tmpl configured, falling back to settings.BK_API_URL_TMPL",
                gateway_id,
            )
            result[gateway_id] = settings.BK_API_URL_TMPL

        return result

    @staticmethod
    def get_gateway_domain(gateway: Gateway) -> str:
        return GatewayHandler.get_bk_api_url_tmpl(gateway.id).format(api_name=gateway.name)

    @staticmethod
    def get_resource_count(gateway_ids: List[int]) -> Dict[int, int]:
        """获取网关资源数量"""
        resource_count = (
            Resource.objects.filter(gateway_id__in=gateway_ids)
            .values("gateway_id")
            .annotate(count=Count("gateway_id"))
        )
        return {i["gateway_id"]: i["count"] for i in resource_count}

    @staticmethod
    def get_operation_statuses(gateways: List[Gateway]) -> Dict[int, dict]:
        """获取网关运营状态
        return:
        {
            1: {
                "status": "active",
                "link": "https://dashboard.example.com/1/basic-info",
                "source": "apigateway",
            }
        }
        """

        operation_statuses: Dict[int, dict] = {}

        # start_time is timezone aware, now - delta_days from module-level constant
        start_time = timezone.now() - timedelta(days=OPERATION_STATUS_DELTA_DAYS)

        to_stats_gateway_ids = []
        for gateway in gateways:
            source = GatewayOperationSourceEnum.APIGATEWAY.value
            link = f"{settings.DASHBOARD_FE_URL}/{gateway.id}/basic-info"
            if gateway.name.startswith("bp-"):
                source = GatewayOperationSourceEnum.PAAS3.value
                link = f"{settings.BK_PAAS3_URL}/developer-center/apps/{gateway.name}/deployments/stag"

            if not gateway.is_active:
                operation_statuses[gateway.id] = {
                    "status": GatewayOperationStatusEnum.INACTIVE.value,
                    "link": link,
                    "source": source,
                }
                continue

            # if created time is after start_time, set the status to active
            if gateway.created_time is not None and gateway.created_time > start_time:
                operation_statuses[gateway.id] = {
                    "status": GatewayOperationStatusEnum.ACTIVE.value,
                    "link": link,
                    "source": source,
                }
                continue

            operation_statuses[gateway.id] = {
                "status": "",  # assign later
                "link": link,
                "source": source,
            }

            # collect the gateway_ids
            to_stats_gateway_ids.append(gateway.id)

        if not to_stats_gateway_ids:
            return operation_statuses

        # query data and set the result to operation_statuses
        # just check existence, no need to calculate
        queryset = StatisticsGatewayRequestByDay.objects.filter(
            gateway_id__in=to_stats_gateway_ids,
            start_time__gte=start_time,
        )

        has_data_gateway_ids = set(queryset.values_list("gateway_id", flat=True).distinct())

        for gateway_id in to_stats_gateway_ids:
            if gateway_id in has_data_gateway_ids:
                operation_statuses[gateway_id]["status"] = GatewayOperationStatusEnum.ACTIVE.value
            else:
                operation_statuses[gateway_id]["status"] = GatewayOperationStatusEnum.INACTIVE.value

        return operation_statuses


class GatewaySaver:
    """
    Gateway saver that handles creating/updating gateways and binding to data planes.

    For new gateways:
    - If data_plane_ids is provided, bind to those data planes
    - Otherwise, bind to the 'default' data plane
    """

    def __init__(
        self,
        id: Optional[int],
        data: GatewayData,
        bk_app_code: str = "",
        username: str = "",
        source: Optional[CallSourceTypeEnum] = None,
        data_plane_ids: Optional[List[int]] = None,
        *,
        skip_missing_users: bool = False,
    ):
        self.bk_app_code = bk_app_code
        self.username = username

        self._gateway = self._get_gateway(id)
        self._gateway_data = data
        self._source = source
        self._data_plane_ids = data_plane_ids
        self._skip_missing_users = skip_missing_users

    def _get_gateway(self, gateway_id: Optional[int]) -> Optional[Gateway]:
        if gateway_id:
            return Gateway.objects.get(id=gateway_id)

        return None

    @transaction.atomic
    def save(self) -> Gateway:
        # 网关为 None，则新建网关；非 None，则更新网关
        gateway = self._gateway
        if gateway is None:
            self._create_gateway()
        else:
            self._update_gateway(gateway)

        assert self._gateway

        return self._gateway

    def _create_gateway(self):
        # 1. resolve and validate data planes before saving the gateway
        validate_gateway_name_kind(self._gateway_data.name, self._gateway_data.kind)
        display_name = normalize_display_name(self._gateway_data.display_name, name=self._gateway_data.name)
        display_name_en = normalize_display_name_en(self._gateway_data.display_name_en)
        self._gateway = gateway = Gateway(
            name=self._gateway_data.name,
            display_name=display_name,
            display_name_en=display_name_en,
            description=self._gateway_data.description,
            description_en=self._gateway_data.description_en,
            status=self._gateway_data.status,
            is_public=self._gateway_data.is_public,
            kind=self._gateway_data.kind,
            is_official=_is_official_gateway_type(self._gateway_data.gateway_type),
            oauth2_app_enabled=self._gateway_data.oauth2_app_enabled is not False,
            tenant_mode=self._gateway_data.tenant_mode,
            tenant_id=self._gateway_data.tenant_id,
            created_by=self.username,
            updated_by=self.username,
        )
        data_planes_to_bind = self._resolve_data_planes_to_bind(gateway)

        # 2. save gateway
        gateway.save()
        maintainers = self._gateway_data.maintainers
        if not maintainers:
            maintainers = [self.username or settings.GATEWAY_DEFAULT_CREATOR]
        replace_gateway_administrators(
            gateway,
            maintainers,
            self.username or settings.GATEWAY_DEFAULT_CREATOR,
            skip_missing_users=self._skip_missing_users,
        )

        # 3. save related data
        GatewayHandler.save_related_data(
            gateway=gateway,
            user_auth_type=settings.DEFAULT_USER_AUTH_TYPE,
            username=self.username,
            related_app_code=self.bk_app_code,
            user_config=self._gateway_data.user_config,
            unfiltered_sensitive_keys=self._get_gateway_unfiltered_sensitive_keys(gateway.name),
            api_type=self._gateway_data.gateway_type,
            allow_auth_from_params=self._gateway_data.allow_auth_from_params,
            allow_delete_sensitive_params=self._gateway_data.allow_delete_sensitive_params,
            source=self._source,
        )

        # 4. bind to data plane(s)
        self._bind_to_data_planes(gateway, data_planes_to_bind)

    def _resolve_data_planes_to_bind(self, gateway: Gateway) -> List[DataPlane]:
        data_planes_to_bind: List[DataPlane] = []

        # If data_plane_ids provided, bind to those data planes
        if self._data_plane_ids:
            data_plane_id_to_obj = {item.id: item for item in DataPlane.objects.filter(id__in=self._data_plane_ids)}
            found_ids = set(data_plane_id_to_obj.keys())
            missing_ids = set(self._data_plane_ids) - found_ids
            if missing_ids:
                missing_ids_list = sorted(missing_ids)
                logger.error("Gateway '%s': invalid data_plane_ids=%s", gateway.name, missing_ids_list)
                raise ValueError(f"invalid data_plane_ids: {missing_ids_list}")

            data_planes_to_bind.extend(data_plane_id_to_obj[data_plane_id] for data_plane_id in self._data_plane_ids)
        else:
            default_data_plane = DataPlane.objects.get_default()
            data_planes_to_bind.append(default_data_plane)

        validate_gateway_data_plane_compatibility(gateway, data_planes_to_bind)
        return data_planes_to_bind

    def _bind_to_data_planes(self, gateway: Gateway, data_planes: List[DataPlane]):
        """Bind a newly created gateway to data planes that have already been validated."""
        for data_plane in data_planes:
            GatewayDataPlaneBinding.objects.bind_gateway_to_data_plane(
                gateway=gateway,
                data_plane=data_plane,
                created_by=self.username or "system",
            )
            logger.info(
                "Bound gateway '%s' to data plane '%s'",
                gateway.name,
                data_plane.name,
            )

    def _update_gateway(self, gateway: Gateway):
        update_fields = ["display_name_en", "description", "description_en", "is_public", "updated_by", "updated_time"]

        if "display_name" in self._gateway_data.model_fields_set:
            gateway.display_name = normalize_display_name(self._gateway_data.display_name, name=gateway.name)
            update_fields.append("display_name")
        gateway.display_name_en = normalize_display_name_en(self._gateway_data.display_name_en)

        # 1. update gateway
        gateway.description = self._gateway_data.description
        gateway.description_en = self._gateway_data.description_en
        gateway.is_public = self._gateway_data.is_public
        if self._gateway_data.gateway_type is not None:
            gateway.is_official = _is_official_gateway_type(self._gateway_data.gateway_type)
            update_fields.append("is_official")
        if self._gateway_data.oauth2_app_enabled is not None:
            gateway.oauth2_app_enabled = self._gateway_data.oauth2_app_enabled
            update_fields.append("oauth2_app_enabled")
        gateway.updated_by = self.username
        # 同步未传开关时不能把先前读到的值写回，页面可能已经修改过。
        gateway.save(update_fields=update_fields)
        if self._gateway_data.oauth2_app_enabled is None:
            gateway.refresh_from_db(fields=["oauth2_app_enabled"])
        # 更新网关时，仅在显式提供维护者时新增网关管理员，不删除，以防止删除已更新的管理员数据
        if self._gateway_data.maintainers:
            add_gateway_administrators(
                gateway, self._gateway_data.maintainers, self.username, skip_missing_users=self._skip_missing_users
            )

        # 2. update auth config
        GatewayHandler.save_auth_config(
            gateway.id,
            user_conf=self._gateway_data.user_config,
            unfiltered_sensitive_keys=self._get_gateway_unfiltered_sensitive_keys(gateway.name),
            api_type=self._gateway_data.gateway_type,
            allow_auth_from_params=self._gateway_data.allow_auth_from_params,
            allow_delete_sensitive_params=self._gateway_data.allow_delete_sensitive_params,
        )

    def _get_gateway_unfiltered_sensitive_keys(self, gateway_name: str) -> Optional[List[str]]:
        gateway_auth_configs = getattr(settings, "SPECIAL_GATEWAY_AUTH_CONFIGS", None) or {}
        return gateway_auth_configs.get(gateway_name, {}).get("unfiltered_sensitive_keys")
