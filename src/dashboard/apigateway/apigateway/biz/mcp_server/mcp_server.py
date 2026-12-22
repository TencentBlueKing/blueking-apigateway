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
import base64
import copy
import json
import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.db.models import Q, QuerySet
from django.template.loader import render_to_string
from django.utils.translation import gettext as _

from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.mcp_server.constants import (
    FEATURED_MCP_CATEGORY_NAME,
    OFFICIAL_MCP_CATEGORY_NAME,
    UNCATEGORIZED_MCP_CATEGORY_NAME,
    MCPAgentClientTypeEnum,
    MCPServerAppPermissionApplyStatusEnum,
    MCPServerAppPermissionGrantTypeEnum,
    MCPServerExtendTypeEnum,
    MCPServerLeastPrivilegeEnum,
    MCPServerProtocolTypeEnum,
    MCPServerStatusEnum,
    MCPTransportTypeEnum,
    get_mcp_config_agent_clients,
)
from apigateway.apps.mcp_server.models import (
    MCPServer,
    MCPServerAppPermission,
    MCPServerAppPermissionApply,
    MCPServerCategory,
    MCPServerExtend,
)
from apigateway.apps.mcp_server.validators import validate_mcp_prompts_payload
from apigateway.apps.permission.constants import (
    OAUTH2_PERSONAL_CLIENT_APP_CODE,
    OAUTH2_PUBLIC_CLIENT_APP_CODE,
    GrantTypeEnum,
)
from apigateway.apps.permission.models import AppResourcePermission
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.audit import Auditor
from apigateway.biz.released_resource import ReleasedResourceData, ReleasedResourceHandler
from apigateway.biz.released_resource_doc import DocGenerator, ReleasedResourceDocHandler
from apigateway.biz.resource_doc import ResourceDocHandler
from apigateway.common.django.translation import get_current_language_code
from apigateway.common.doc_link import get_doc_link
from apigateway.common.error_codes import error_codes
from apigateway.common.exceptions import RequestValidationError
from apigateway.components import bkaidev
from apigateway.core.constants import GatewayStatusEnum, ResourceKindEnum, StageStatusEnum
from apigateway.core.models import Gateway, Release, ResourceVersion, Stage
from apigateway.service.mcp import build_mcp_server_application_url, build_mcp_server_url
from apigateway.service.resource import get_resource_id_to_labels_by_label_ids
from apigateway.service.resource_version import (
    get_resource_id_to_schema_by_resource_version,
    get_resource_schema,
    get_standard_resource_names_set,
)
from apigateway.utils.django import get_model_dict
from apigateway.utils.time import NeverExpiresTime

from .audit import (
    get_mcp_server_permission_sync_data_before_map,
    get_mcp_server_sync_data_before_map,
    record_mcp_server_permission_sync_audits,
    record_mcp_server_sync_audits,
)
from .category import MCPServerCategoryHandler
from .prompt import parse_prompts_content

if TYPE_CHECKING:
    from apigateway.common.tenant.user_credentials import UserCredentials

logger = logging.getLogger(__name__)


class MCPServerHandler:
    @staticmethod
    def get_tools_resources_and_labels(
        gateway_id: int, stage_name: str, resource_names: List[str]
    ) -> Tuple[List[ReleasedResourceData], Dict[int, List]]:
        """获取工具资源列表、标签

        Args:
            gateway_id: 网关 ID
            stage_name: 环境名称
            resource_names: 资源名称列表，支持 resource_name@tool_name 格式

        Returns:
            (tool_resources, labels) 元组
            - tool_resources: 资源数据列表
            - labels: 资源标签映射
        """
        tool_resource_names = set(resource_names)

        stage_released_resources = ReleasedResourceHandler.get_public_standard_released_resource_data_list(
            gateway_id,
            stage_name,
            False,
        )

        # only need the resources in the resource_names
        tool_resources: List[ReleasedResourceData] = [
            r for r in stage_released_resources if r.name in tool_resource_names
        ]

        label_ids = list({label_id for resource in tool_resources for label_id in resource.gateway_labels})
        labels = get_resource_id_to_labels_by_label_ids(label_ids)

        return tool_resources, labels

    @staticmethod
    def get_valid_resource_names(gateway_id: int, stage_id: int) -> Set[str]:
        release = Release.objects.filter(
            gateway_id=gateway_id,
            stage_id=stage_id,
            stage__status=StageStatusEnum.ACTIVE.value,
        ).first()
        if not release:
            raise error_codes.FAILED_PRECONDITION.format(
                _("环境已下架或者未发布，请先发布资源到该环境，再更新 MCPServer。"), replace=True
            )
        return get_standard_resource_names_set(release.resource_version.id)

    @staticmethod
    def validate_resource_names(resource_names: list[str], valid_names: set[str]) -> None:
        """检查资源是否全部有效"""
        for name in resource_names:
            if name not in valid_names:
                raise RequestValidationError(
                    _("资源名称列表非法，请检查当前环境发布的最新版本中对应资源名称是否存在") + f"resource_name={name}"
                )

    @staticmethod
    def get_tool_doc(gateway_id: int, stage_name: str, tool_name: str) -> Dict:
        resource = ReleasedResourceHandler.get_released_resource(gateway_id, stage_name, tool_name)
        if not resource:
            raise error_codes.NOT_FOUND

        language = ResourceDocHandler.get_doc_language(get_current_language_code())
        resource_data, doc_data = ReleasedResourceDocHandler.get_doc_for_resource(resource, language)

        gateway = Gateway.objects.get(id=gateway_id)

        generator = DocGenerator(
            gateway=gateway,
            stage_name=stage_name,
            resource_data=resource_data,
            doc_data=doc_data,
            language=language,
            with_common_request_params_part=False,
        )

        data = generator.get_doc()
        data["schema"] = get_resource_schema(resource.resource_version_id, resource.resource_id)
        return data

    @staticmethod
    def _virtual_app_code_prefix(mcp_server_id: int) -> str:
        return f"v_mcp_{mcp_server_id}_"

    @staticmethod
    def get_mcp_server_name(gateway_name: str, stage_name: str, name: str) -> str:
        return f"{gateway_name}-{stage_name}-{name}"

    @staticmethod
    def save_mcp_servers(
        gateway_id: int,
        gateway_name: str,
        stage_id: int,
        stage_name: str,
        mcp_servers_data: List[Dict[str, Any]],
        username: str = "",
        comment: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """批量创建或更新 MCP Server

        Args:
            gateway_id: 网关 ID
            gateway_name: 网关名称
            stage_id: 环境 ID
            stage_name: 环境名称
            mcp_servers_data: MCP Server 配置列表，每项包含 name, description, resource_names 等字段

        Returns:
            操作结果列表，每项包含 name, action, id
        """
        valid_resource_names = MCPServerHandler.get_valid_resource_names(gateway_id, stage_id)
        for mcp_data in mcp_servers_data:
            invalid_resource_names = set(mcp_data.get("resource_names", [])) - valid_resource_names
            if invalid_resource_names:
                invalid_resource_name = sorted(invalid_resource_names)[0]
                raise error_codes.INVALID_ARGUMENT.format(
                    _("资源名称列表非法，请检查当前环境发布的最新版本中对应资源名称是否存在")
                    + f"resource_name={invalid_resource_name}",
                    replace=True,
                )

        mcp_servers_data_for_audit = copy.deepcopy(mcp_servers_data)
        full_names = [
            MCPServerHandler.get_mcp_server_name(
                gateway_name=gateway_name, stage_name=stage_name, name=mcp_data["name"]
            )
            for mcp_data in mcp_servers_data
        ]
        data_before_map = get_mcp_server_sync_data_before_map(
            gateway_id=gateway_id,
            full_names=full_names,
        )
        permission_data_before_map = get_mcp_server_permission_sync_data_before_map(
            gateway_id=gateway_id,
            full_names=[
                full_name
                for full_name, mcp_data in zip(full_names, mcp_servers_data_for_audit)
                if mcp_data.get("target_app_codes")
            ],
        )

        results = []
        for full_name, mcp_data in zip(full_names, mcp_servers_data):
            mcp_data["gateway_id"] = gateway_id
            mcp_data["stage_id"] = stage_id

            mcp_data["name"] = full_name

            resource_names = mcp_data.pop("resource_names", [])
            tool_names = mcp_data.pop("tool_names", None) or resource_names
            target_app_codes = mcp_data.pop("target_app_codes", [])
            category_names = mcp_data.pop("category_names", None)

            instance = MCPServer.objects.filter(name=full_name, stage__name=stage_name, gateway_id=gateway_id).first()

            if instance:
                action = "updated"
                for field, value in mcp_data.items():
                    if hasattr(instance, field):
                        setattr(instance, field, value)
                instance.update_resource_names(resource_names, tool_names)
                instance.save()
            else:
                action = "created"
                instance = MCPServer(**mcp_data)
                instance.update_resource_names(resource_names, tool_names)
                instance.save()

            MCPServerHandler._sync_mcp_server_permissions(instance.id, target_app_codes)
            MCPServerHandler._sync_mcp_server_categories(instance, category_names)

            results.append({"name": instance.name, "action": action, "id": instance.id})

        record_mcp_server_sync_audits(
            username=username,
            gateway_id=gateway_id,
            results=results,
            data_before_map=data_before_map or {},
            comment=comment,
        )
        record_mcp_server_permission_sync_audits(
            username=username,
            gateway_id=gateway_id,
            results=results,
            mcp_servers_data=mcp_servers_data_for_audit,
            data_before_map=permission_data_before_map,
            comment=comment,
        )

        return results

    @staticmethod
    def _sync_mcp_server_permissions(mcp_server_id: int, app_codes: List[str]):
        """同步 MCP Server 权限"""
        for app_code in app_codes:
            MCPServerAppPermission.objects.save_permission(
                mcp_server_id=mcp_server_id,
                bk_app_code=app_code,
                grant_type=MCPServerAppPermissionGrantTypeEnum.GRANT.value,
                expire_days=None,
            )
        MCPServerHandler.sync_permissions(mcp_server_id)

    @staticmethod
    def _sync_mcp_server_categories(instance: MCPServer, category_names: Optional[List[str]]):
        """保留现有同步入口，委派分类选择和关系写入。"""
        MCPServerCategoryHandler.set_categories_by_names(instance, category_names)

    @staticmethod
    def _virtual_app_code(mcp_server_id: int, app_code: str) -> str:
        return f"v_mcp_{mcp_server_id}_{app_code}"

    @staticmethod
    def cleanup_all_resource_permissions(gateway_id: int, mcp_server_id: int):
        """清理 mcp_server 的所有权限
        特征：bk_app_code 以 v_mcp_{mcp_server_id}_ 开头
        只有虚拟 app_code 能带下划线

        Args:
            mcp_server_id (int): mcp_server 的 id
        """
        AppResourcePermission.objects.filter(
            gateway_id=gateway_id, bk_app_code__startswith=MCPServerHandler._virtual_app_code_prefix(mcp_server_id)
        ).delete()

    @staticmethod
    def _sync_oauth2_client_permission(mcp_server_id: int, app_code: str, enabled: bool) -> None:
        if enabled:
            MCPServerAppPermission.objects.save_permission(
                mcp_server_id=mcp_server_id,
                bk_app_code=app_code,
                grant_type=MCPServerAppPermissionGrantTypeEnum.GRANT.value,
                expire_days=None,
            )
            logger.info(
                "sync oauth2 permissions for mcp_server %d, granted bk_app_code=%s",
                mcp_server_id,
                app_code,
            )
            return

        deleted_count, _ = MCPServerAppPermission.objects.filter(
            mcp_server_id=mcp_server_id,
            bk_app_code=app_code,
        ).delete()
        if deleted_count:
            logger.info(
                "sync oauth2 permissions for mcp_server %d, revoked bk_app_code=%s, deleted %d",
                mcp_server_id,
                app_code,
                deleted_count,
            )

    @staticmethod
    def _get_permission_resource_version(
        mcp_server: MCPServer,
        resource_version: Optional[ResourceVersion],
    ) -> Optional[ResourceVersion]:
        if resource_version is not None:
            return resource_version

        release = (
            Release.objects.filter(gateway_id=mcp_server.gateway_id, stage_id=mcp_server.stage_id)
            .select_related("resource_version")
            .first()
        )
        if not release:
            return None

        return release.resource_version

    @staticmethod
    @transaction.atomic
    def sync_permissions(
        mcp_server_id: int,
        resource_version: Optional[ResourceVersion] = None,
        delete_stale: bool = True,
    ) -> None:
        """同步 MCPServer 的权限，包括 OAuth2 内置客户端权限
        Args:
            mcp_server_id (int): mcp_server 的 id
            resource_version (Optional[ResourceVersion]): 用于解析资源 ID 的资源版本，默认使用当前发布版本
            delete_stale (bool): 是否删除不在目标资源版本中的旧权限
        """
        mcp_server = MCPServer.objects.get(id=mcp_server_id)

        MCPServerHandler._sync_oauth2_client_permission(
            mcp_server_id,
            OAUTH2_PUBLIC_CLIENT_APP_CODE,
            mcp_server.oauth2_public_client_enabled,
        )
        MCPServerHandler._sync_oauth2_client_permission(
            mcp_server_id,
            OAUTH2_PERSONAL_CLIENT_APP_CODE,
            mcp_server.oauth2_personal_client_enabled,
        )

        # 1. fetch the app codes in mcp_server_app_permission
        app_codes = MCPServerAppPermission.objects.filter(mcp_server=mcp_server).values_list("bk_app_code", flat=True)
        resource_names = mcp_server.resource_names
        if not app_codes or not resource_names:
            logger.debug("no app_codes or resource_names, sync the permissions of the mcp_server %d", mcp_server_id)
            # Empty app or resource selections have no desired resource permissions.
            if delete_stale:
                MCPServerHandler.cleanup_all_resource_permissions(
                    gateway_id=mcp_server.gateway_id,
                    mcp_server_id=mcp_server_id,
                )
            return

        # 2. resolve resource_ids from the stage's published resource_version snapshot
        # core-api permission checks also use resource_id from the released version, not live Resource
        resource_version = MCPServerHandler._get_permission_resource_version(mcp_server, resource_version)
        if resource_version is None:
            logger.debug("no release, skip sync the permissions of the mcp_server %d", mcp_server_id)
            return

        resource_name_set = set(resource_names)
        resource_ids = [
            resource["id"]
            for resource in resource_version.data
            if resource["name"] in resource_name_set
            and (resource.get("kind") or ResourceKindEnum.STANDARD.value) == ResourceKindEnum.STANDARD.value
        ]

        # 3. sync the permission
        newest_virtual_app_code_resource_id_set = {
            (
                MCPServerHandler._virtual_app_code(mcp_server_id, app_code),
                resource_id,
            )
            for app_code in app_codes
            for resource_id in resource_ids
        }

        # sync the permission
        current_permissions = AppResourcePermission.objects.filter(
            bk_app_code__startswith=MCPServerHandler._virtual_app_code_prefix(mcp_server_id)
        )
        current_virtual_app_code_resource_id_set = {
            (permission.bk_app_code, permission.resource_id) for permission in current_permissions
        }

        # 3.1 if no change, return
        if newest_virtual_app_code_resource_id_set == current_virtual_app_code_resource_id_set:
            logger.debug("no change, skip sync the permissions of the mcp_server %d", mcp_server_id)
            return

        # 3.2 check to add
        to_add_virtual_app_code_resource_id_set = (
            newest_virtual_app_code_resource_id_set - current_virtual_app_code_resource_id_set
        )
        to_add: List[AppResourcePermission] = []
        for virtual_app_code, resource_id in to_add_virtual_app_code_resource_id_set:
            to_add.append(
                AppResourcePermission(
                    bk_app_code=virtual_app_code,
                    gateway=mcp_server.gateway,
                    resource_id=resource_id,
                    expires=NeverExpiresTime.time,
                    grant_type=GrantTypeEnum.SYNC.value,
                )
            )

        # 3.3 check to delete
        to_delete_virtual_app_code_resource_id_set = set()
        if delete_stale:
            to_delete_virtual_app_code_resource_id_set = (
                current_virtual_app_code_resource_id_set - newest_virtual_app_code_resource_id_set
            )
        to_delete: List[int] = []
        for permission in current_permissions:
            if (permission.bk_app_code, permission.resource_id) in to_delete_virtual_app_code_resource_id_set:
                to_delete.append(permission.id)
                continue

        # 3.4 add and delete
        logger.debug("add %d permissions, delete %d permissions", len(to_add), len(to_delete))
        if to_add:
            AppResourcePermission.objects.bulk_create(to_add, ignore_conflicts=True)
        if to_delete:
            AppResourcePermission.objects.filter(id__in=to_delete).delete()

    @staticmethod
    def _get_releases_for_mcp_servers(mcp_servers) -> Dict[Tuple[int, int], Release]:
        """批量获取 MCP Server 列表对应的 Release 记录

        Args:
            mcp_servers: MCPServer 实例列表

        Returns:
            {(gateway_id, stage_id): Release} 映射
        """
        stage_ids = {mcp_server.stage_id for mcp_server in mcp_servers}
        if not stage_ids:
            return {}

        releases = Release.objects.filter(stage_id__in=stage_ids).select_related("resource_version")
        return {(r.gateway_id, r.stage_id): r for r in releases}

    @staticmethod
    def _parse_release_app_verified_map(release: Release) -> Dict[str, bool]:
        """解析发布版本快照中各资源的 app_verified_required 配置。"""
        app_verified_map: Dict[str, bool] = {}
        for resource in release.resource_version.data:
            auth_config = json.loads(resource.get("contexts", {}).get("resource_auth", {}).get("config", "{}"))
            app_verified_map[resource["name"]] = bool(auth_config.get("app_verified_required", True))
        return app_verified_map

    @staticmethod
    def get_app_verified_resource_names(
        gateway_id: int,
        stage_id: int,
        resource_names: Sequence[str],
        tool_name_map: Optional[Dict[str, str]] = None,
    ) -> Optional[List[str]]:
        """获取所选资源中需要应用认证（app_verified_required=True）的工具/资源名称列表。

        若目标环境尚未发布版本，返回 None（无法确认非应用态，不允许开启免审批）。
        若某资源在发布快照中缺失，按保守原则视为需要应用认证。
        """
        release = (
            Release.objects.filter(gateway_id=gateway_id, stage_id=stage_id).select_related("resource_version").first()
        )
        if not release:
            return None

        app_verified_map = MCPServerHandler._parse_release_app_verified_map(release)
        name_map = tool_name_map or {}
        return [
            name_map.get(resource_name, resource_name)
            for resource_name in resource_names
            if app_verified_map.get(resource_name, True)
        ]

    @staticmethod
    def _is_auto_approve_candidate(mcp_server: MCPServer) -> bool:
        return mcp_server.permission_auto_approve_enabled and mcp_server.is_public and bool(mcp_server.resource_names)

    @staticmethod
    def _has_app_verified_tool(mcp_server: MCPServer, app_verified_map: Dict[str, bool]) -> bool:
        return any(app_verified_map.get(name, True) for name in mcp_server.resource_names)

    @staticmethod
    def get_permission_auto_approve_map(
        mcp_servers: Sequence[MCPServer],
        releases: Optional[Dict[Tuple[int, int], Release]] = None,
    ) -> Dict[int, bool]:
        """批量判断 MCPServer 当前是否满足免审批自动过单资格。

        必须同时满足：
        1. 已开启 permission_auto_approve_enabled 且为公开 MCP（is_public=True）；
        2. 存在已配置工具且目标环境有对应已发布版本；
        3. 当前已发布版本中所有工具均不需要应用认证（app_verified_required=False）。
        """
        result: Dict[int, bool] = {mcp_server.id: False for mcp_server in mcp_servers}
        candidates = [
            mcp_server for mcp_server in mcp_servers if MCPServerHandler._is_auto_approve_candidate(mcp_server)
        ]
        if not candidates:
            return result

        if releases is None:
            releases = MCPServerHandler._get_releases_for_mcp_servers(candidates)

        release_app_verified_map = {
            key: MCPServerHandler._parse_release_app_verified_map(release) for key, release in releases.items()
        }

        for mcp_server in candidates:
            app_verified_map = release_app_verified_map.get((mcp_server.gateway_id, mcp_server.stage_id))
            if app_verified_map is None:
                continue
            result[mcp_server.id] = not MCPServerHandler._has_app_verified_tool(mcp_server, app_verified_map)

        return result

    @staticmethod
    def get_auto_approve_resource_version(mcp_server_id: int) -> Optional[ResourceVersion]:
        """在事务内仅锁定 MCPServer 行并复核当前免审批资格，通过时返回对应的已发布资源版本。

        必须同时满足：
        1. MCPServer、所属网关与所属环境均处于启用状态；
        2. 已开启 permission_auto_approve_enabled、为公开 MCP（is_public=True）且存在已配置工具；
        3. 当前环境已发布版本中所有工具均不需要应用认证（app_verified_required=False）。
        """
        mcp_server = MCPServer.objects.select_for_update().filter(id=mcp_server_id).first()
        if (
            not mcp_server
            or mcp_server.status != MCPServerStatusEnum.ACTIVE.value
            or not MCPServerHandler._is_auto_approve_candidate(mcp_server)
        ):
            return None

        release = (
            Release.objects.filter(
                gateway_id=mcp_server.gateway_id,
                stage_id=mcp_server.stage_id,
                gateway__status=GatewayStatusEnum.ACTIVE.value,
                stage__status=StageStatusEnum.ACTIVE.value,
            )
            .select_related("resource_version")
            .first()
        )
        if not release:
            return None

        app_verified_map = MCPServerHandler._parse_release_app_verified_map(release)
        if MCPServerHandler._has_app_verified_tool(mcp_server, app_verified_map):
            return None

        return release.resource_version

    @staticmethod
    def get_app_permission_risks(
        mcp_servers: Sequence,
        releases: Optional[Dict[Tuple[int, int], Release]] = None,
    ) -> Dict[int, List[str]]:
        """检测开启了 OAuth2 公开客户端或个人令牌的 MCPServer 是否存在应用态权限安全风险。

        开启公开客户端或个人令牌时，public 或 personal 应用被自动授权；
        如果工具对应的 API 要求应用认证(verified_app_required)，则存在权限失效的安全风险。

        Args:
            mcp_servers: MCPServer 实例列表（需已 select_related gateway/stage）
            releases: 可选，预查询的 Release 映射，避免重复查询

        Returns:
            {mcp_server_id: [risk_tool_name, ...]} 映射，仅包含存在风险的 MCPServer
        """
        risk_mcp_servers = [
            m for m in mcp_servers if m.oauth2_public_client_enabled or m.oauth2_personal_client_enabled
        ]
        if not risk_mcp_servers:
            return {}

        if releases is None:
            releases = MCPServerHandler._get_releases_for_mcp_servers(risk_mcp_servers)

        release_resource_auth = {
            key: MCPServerHandler._parse_release_app_verified_map(release) for key, release in releases.items()
        }

        risks: Dict[int, List[str]] = {}
        for mcp_server in risk_mcp_servers:
            gateway_stage_key = (mcp_server.gateway_id, mcp_server.stage_id)
            resource_auth = release_resource_auth.get(gateway_stage_key, {})
            tool_name_map = mcp_server.gen_tool_name_map()
            risk_tools = [
                tool_name_map.get(resource_name, resource_name)
                for resource_name in mcp_server.resource_names
                if resource_auth.get(resource_name, False)
            ]
            if risk_tools:
                risks[mcp_server.id] = risk_tools

        return risks

    @staticmethod
    def get_app_permission_apply_record_map(permissions: Sequence[MCPServerAppPermission]) -> Dict[tuple, Any]:
        """根据已授权记录列表，批量查询对应的审批记录并构建映射。

        Args:
            permissions: MCPServerAppPermission 实例列表

        Returns:
            {(mcp_server_id, bk_app_code): MCPServerAppPermissionApply} 映射
        """
        if not permissions:
            return {}

        mcp_server_ids = [p.mcp_server_id for p in permissions]
        bk_app_codes = [p.bk_app_code for p in permissions]
        apply_records = MCPServerAppPermissionApply.objects.filter(
            mcp_server_id__in=mcp_server_ids,
            bk_app_code__in=bk_app_codes,
            status=MCPServerAppPermissionApplyStatusEnum.APPROVED.value,
            is_deleted=False,
        ).order_by("-handled_time", "-id")

        apply_record_map = {}
        for apply_record in apply_records:
            key = (apply_record.mcp_server_id, apply_record.bk_app_code)
            if key not in apply_record_map:
                apply_record_map[key] = apply_record
        return apply_record_map

    @staticmethod
    def get_mcp_server_url(instance: MCPServer, least_privilege: str = "") -> str:
        """根据 MCP Server 的应用态条件返回合适的访问 URL

        当未开启公共客户端模式和个人令牌模式且所有工具都是应用态时，返回应用态 URL。

        Args:
            instance: MCPServer 实例
            least_privilege: 最低权限级别

        Returns:
            MCP Server 访问 URL
        """
        if (
            not instance.oauth2_public_client_enabled
            and not instance.oauth2_personal_client_enabled
            and least_privilege == MCPServerLeastPrivilegeEnum.APPLICATION.value
        ):
            return build_mcp_server_application_url(instance.name, instance.protocol_type)
        return build_mcp_server_url(instance.name, instance.protocol_type)

    # ========== 通用访问校验/查询构建方法 ==========

    @staticmethod
    def validate_access(
        instance: MCPServer,
        check_public: bool = False,
        username: Optional[str] = None,
    ) -> None:
        """校验 MCPServer 的访问权限

        检查 MCPServer 的状态、网关状态、环境状态，以及可选的公开性检查。

        Args:
            instance: MCPServer 实例
            check_public: 是否检查公开性
            username: 当前用户名，用于公开性检查时判断是否为维护者

        Raises:
            error_codes.NOT_FOUND: 当校验不通过时
        """
        if instance.status != MCPServerStatusEnum.ACTIVE.value:
            raise error_codes.NOT_FOUND.format(_("当前 MCPServer 未启用，无法访问。"))
        if instance.gateway.status != GatewayStatusEnum.ACTIVE.value:
            raise error_codes.NOT_FOUND.format(_("当前 MCPServer 所属网关未启用，无法访问。"))
        if instance.stage.status != StageStatusEnum.ACTIVE.value:
            raise error_codes.NOT_FOUND.format(_("当前 MCPServer 所属网关对应的环境未启用，无法访问。"))

        if (
            check_public
            and not instance.is_public
            and (not username or not GatewayMember.objects.is_gateway_administrator(instance.gateway_id, username))
        ):
            raise error_codes.NOT_FOUND.format(_("当前 MCPServer 未公开，无法访问。"))

    @staticmethod
    def build_guideline(
        instance: MCPServer,
        user_tenant_id: str = "",
        least_privilege: str = "",
    ) -> str:
        """构建 MCPServer 使用指南（Guideline）

        根据 MCPServer 实例和当前语言环境渲染 guideline 模板。

        Args:
            instance: MCPServer 实例
            user_tenant_id: 用户租户 ID
            least_privilege: 最低权限级别，用于确定 URL

        Returns:
            渲染后的 guideline 内容（Markdown 格式）
        """
        mcp_url = MCPServerHandler.get_mcp_server_url(instance, least_privilege)
        language_code = get_current_language_code()
        template_name = f"mcp_server/{language_code}/guideline.md"
        return render_to_string(
            template_name,
            context={
                "name": instance.name,
                "url": mcp_url,
                "description": instance.description,
                "bk_login_ticket_key": settings.BK_LOGIN_TICKET_KEY,
                "bk_access_token_doc_url": settings.BK_ACCESS_TOKEN_DOC_URL,
                "bk_personal_token_doc_url": get_doc_link("PERSONAL_TOKEN"),
                "enable_multi_tenant_mode": settings.ENABLE_MULTI_TENANT_MODE,
                "user_tenant_id": user_tenant_id,
                "protocol_type": instance.protocol_type,
                "oauth2_public_client_enabled": instance.oauth2_public_client_enabled,
                "oauth2_personal_client_enabled": instance.oauth2_personal_client_enabled,
            },
        )

    @staticmethod
    def apply_category_filter(queryset: QuerySet, categories: List[str]) -> QuerySet:
        """对 MCPServer queryset 应用分类筛选

        当选择的分类中包含 Official 或 Featured 时，使用 AND 逻辑（结果必须同时满足所有分类）；
        否则使用 OR 逻辑（属于任意一个分类即可）。
        Uncategorized 表示没有任何启用的常规分类，见 _get_uncategorized_filter。

        Args:
            queryset: MCPServer 查询集
            categories: 分类名称列表

        Returns:
            应用分类筛选后的查询集
        """
        if not categories:
            return queryset

        special_categories = {OFFICIAL_MCP_CATEGORY_NAME, FEATURED_MCP_CATEGORY_NAME}
        if special_categories & set(categories):
            # AND：逐个分类叠加筛选
            for category in categories:
                if category == UNCATEGORIZED_MCP_CATEGORY_NAME:
                    queryset = queryset.filter(MCPServerHandler._get_uncategorized_filter())
                else:
                    queryset = queryset.filter(categories__name=category, categories__is_active=True)
            queryset = queryset.distinct()
        else:
            # OR：属于任一所选常规分类，或满足未分类条件
            # Uncategorized 不参与名称匹配，避免同时有常规分类的 MCPServer 被算作未分类
            regular_categories = [category for category in categories if category != UNCATEGORIZED_MCP_CATEGORY_NAME]
            category_filter = Q(categories__name__in=regular_categories, categories__is_active=True)
            if UNCATEGORIZED_MCP_CATEGORY_NAME in categories:
                category_filter |= MCPServerHandler._get_uncategorized_filter()
            queryset = queryset.filter(category_filter).distinct()

        return queryset

    @staticmethod
    def _get_uncategorized_filter() -> Q:
        """未分类筛选条件：不属于任何启用的常规分类

        常规分类不含 Official、Featured（标记类）和 Uncategorized 本身，
        因此没有分类、只有官方/精选、或分类均已停用的 MCPServer 都算未分类。
        """
        regular_categories = MCPServerCategory.objects.filter(is_active=True).exclude(
            name__in=[OFFICIAL_MCP_CATEGORY_NAME, FEATURED_MCP_CATEGORY_NAME, UNCATEGORIZED_MCP_CATEGORY_NAME]
        )
        categorized_mcp_server_ids = MCPServer.objects.filter(categories__in=regular_categories).values("id")
        return ~Q(id__in=categorized_mcp_server_ids)

    @staticmethod
    def build_list_queryset(
        keyword: Optional[str] = None,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
        is_public: Optional[bool] = None,
        order_by: str = "-updated_time",
        ids: Optional[List[int]] = None,
        names: Optional[List[str]] = None,
    ) -> QuerySet:
        """构建 MCPServer 列表的通用 queryset

        只返回 status=ACTIVE 且 gateway/stage 也是 ACTIVE 的记录。

        Args:
            keyword: 搜索关键词（名称/标题/描述模糊匹配）
            category: 单个分类名称筛选（兼容旧接口）
            categories: 多个分类名称列表筛选（支持 AND/OR 逻辑）
            is_public: 是否公开
            order_by: 排序字段
            ids: MCPServer ID 列表，用于批量筛选
            names: MCPServer 名称列表，用于批量精确筛选

        Returns:
            构建好的 queryset
        """
        queryset = MCPServer.objects.filter(status=MCPServerStatusEnum.ACTIVE.value)
        queryset = queryset.filter(gateway__status=GatewayStatusEnum.ACTIVE.value)
        queryset = queryset.filter(stage__status=StageStatusEnum.ACTIVE.value)

        if ids:
            queryset = queryset.filter(id__in=ids)

        if names:
            queryset = queryset.filter(name__in=names)

        if is_public is not None:
            queryset = queryset.filter(is_public=is_public)

        if keyword:
            queryset = queryset.filter(
                Q(name__icontains=keyword) | Q(title__icontains=keyword) | Q(description__icontains=keyword)
            )

        # 兼容单分类筛选
        if category:
            queryset = MCPServerHandler.apply_category_filter(queryset, [category])

        # 多分类筛选（AND/OR 逻辑）
        if categories:
            queryset = MCPServerHandler.apply_category_filter(queryset, categories)

        return queryset.select_related("gateway", "stage").order_by(order_by)

    @staticmethod
    def build_categories_map(mcp_server_ids: List[int]) -> Dict[int, List[Dict[str, str]]]:
        """批量查询 MCPServer 的分类信息，返回 {mcp_server_id: [{"name": ..., "display_name": ...}]} 映射

        使用单次查询替代 N+1 的 categories.filter() 调用。

        Args:
            mcp_server_ids: MCPServer ID 列表

        Returns:
            以 mcp_server_id 为 key 的分类字典映射
        """
        if not mcp_server_ids:
            return {}

        categories_qs = MCPServerCategory.objects.filter(
            mcp_servers__id__in=mcp_server_ids,
            is_active=True,
        ).values("mcp_servers__id", "name", "display_name")

        categories_map: Dict[int, List[Dict[str, str]]] = {}
        for cat in categories_qs:
            categories_map.setdefault(cat["mcp_servers__id"], []).append(
                {"name": cat["name"], "display_name": cat["display_name"]}
            )
        return categories_map

    @staticmethod
    def build_list_context(
        mcp_servers: Sequence,
        include_prompts_count: bool = False,
        include_least_privileges: bool = False,
        include_app_permission_risks: bool = False,
    ) -> Dict[str, Any]:
        """构建 MCPServer 列表序列化所需的上下文

        包括 gateways/stages 字典，以及可选的 prompts_count、least_privileges 等。

        Args:
            mcp_servers: MCPServer 实例列表
            include_prompts_count: 是否包含 prompts 数量
            include_least_privileges: 是否包含最低权限级别
            include_app_permission_risks: 是否包含应用态权限风险

        Returns:
            序列化所需的 context 字典
        """
        gateway_ids = list({ms.gateway.id for ms in mcp_servers})
        gateway_administrators = GatewayMember.objects.build_gateway_administrators_map(gateway_ids)
        gateways = {
            gw.id: {
                "id": gw.id,
                "name": gw.name,
                "display_name": gw.display_name_or_name,
                "maintainers": gateway_administrators.get(gw.id, []),
                "is_official": gw.is_official,
            }
            for gw in Gateway.objects.filter(id__in=gateway_ids)
        }

        stage_ids = [ms.stage.id for ms in mcp_servers]
        stages = {
            s.id: {
                "id": s.id,
                "name": s.name,
            }
            for s in Stage.objects.filter(id__in=stage_ids)
        }

        context: Dict[str, Any] = {"gateways": gateways, "stages": stages}

        mcp_server_ids = [ms.id for ms in mcp_servers]

        if include_prompts_count:
            context["prompts_count_map"] = MCPServerHandler.get_prompts_count_map(mcp_server_ids)

        releases = None
        if include_least_privileges or include_app_permission_risks:
            releases = MCPServerHandler._get_releases_for_mcp_servers(mcp_servers)

        if include_least_privileges:
            context["least_privileges"] = MCPServerHandler.get_least_privileges_by_server(
                mcp_servers, releases=releases
            )

        if include_app_permission_risks:
            context["app_permission_risks"] = MCPServerHandler.get_app_permission_risks(mcp_servers, releases=releases)

        return context

    @staticmethod
    def build_retrieve_context(
        instance: MCPServer,
        check_public: bool = False,
        username: Optional[str] = None,
        user_tenant_id: str = "",
    ) -> Dict[str, Any]:
        """校验 MCPServer 状态并构建 retrieve 所需的上下文数据

        整合访问校验、guideline 生成、工具资源获取、prompts 获取等逻辑。

        Args:
            instance: MCPServer 实例
            check_public: 是否检查公开性（open/marketplace 接口需要，inner 接口不需要）
            username: 当前用户名，用于公开性检查
            user_tenant_id: 用户租户 ID，用于 guideline 渲染

        Returns:
            序列化所需的 context 字典
        """
        MCPServerHandler.validate_access(instance, check_public=check_public, username=username)

        least_privileges = MCPServerHandler.get_least_privileges_by_server([instance])
        least_privilege = least_privileges.get(instance.id, "")

        guideline = MCPServerHandler.build_guideline(
            instance, user_tenant_id=user_tenant_id, least_privilege=least_privilege
        )
        instance.guideline = guideline

        tool_resources, labels = MCPServerHandler.get_tools_resources_and_labels(
            gateway_id=instance.gateway.id,
            stage_name=instance.stage.name,
            resource_names=instance.resource_names,
        )
        instance.tools = tool_resources
        gateway_administrators = GatewayMember.objects.list_gateway_administrators(instance.gateway_id)
        instance.maintainers = gateway_administrators

        prompts_count_map = MCPServerHandler.get_prompts_count_map([instance.id])
        prompts = MCPServerHandler.get_prompts(instance.id)
        user_custom_doc = MCPServerHandler.get_user_custom_doc(instance.id)

        resource_schema_map: Dict[int, dict] = {}
        release = Release.objects.filter(
            gateway_id=instance.gateway.id,
            stage=instance.stage,
        ).first()
        if release:
            resource_schema_map = get_resource_id_to_schema_by_resource_version(release.resource_version_id)

        categories = [
            {"name": cat.name, "display_name": cat.display_name} for cat in instance.categories.filter(is_active=True)
        ]

        # 构建 gateway/stage 上下文
        gateways = {
            instance.gateway.id: {
                "id": instance.gateway.id,
                "name": instance.gateway.name,
                "display_name": instance.gateway.display_name_or_name,
                "maintainers": gateway_administrators,
                "is_official": instance.gateway.is_official,
            }
        }
        stages = {
            instance.stage.id: {
                "id": instance.stage.id,
                "name": instance.stage.name,
            }
        }

        return {
            "gateways": gateways,
            "stages": stages,
            "labels": labels,
            "tool_name_map": instance.gen_tool_name_map(),
            "resource_schema_map": resource_schema_map,
            "categories": categories,
            "prompts_count_map": prompts_count_map,
            "prompts": prompts,
            "user_custom_doc": user_custom_doc,
            "least_privileges": least_privileges,
        }

    @staticmethod
    def disable_servers(
        gateway_id: int,
        stage_id: int = 0,
        username: str = "",
        comment: str = "",
    ) -> None:
        """set the status of the servers to inactive
        e.g. gateway inactivated, stage offline, etc.

        Args:
            gateway_id (int): the id of the gateway
            stage_id (int, optional): the id of the stage. Defaults to 0.
        """
        queryset = MCPServer.objects.filter(gateway_id=gateway_id)
        if stage_id:
            queryset = queryset.filter(stage_id=stage_id)

        data_before_map = {
            instance.id: get_model_dict(instance)
            for instance in queryset.filter(status=MCPServerStatusEnum.ACTIVE.value)
        }

        queryset.update(status=MCPServerStatusEnum.INACTIVE.value)

        if not data_before_map:
            return

        for instance in MCPServer.objects.filter(id__in=data_before_map.keys()):
            Auditor.record_mcp_server_op_success(
                op_type=OpTypeEnum.MODIFY,
                username=username,
                gateway_id=gateway_id,
                instance_id=instance.id,
                instance_name=instance.name,
                data_before=data_before_map.get(instance.id, {}),
                data_after=get_model_dict(instance),
                comment=comment or _("停用 MCPServer"),
            )

    # ========== Prompts 相关方法 ==========

    @staticmethod
    def fetch_remote_prompts(user_credentials: UserCredentials | None) -> List[Dict[str, Any]]:
        """从 BKAIDev 平台获取 prompts 列表

        Args:
            user_credentials: 用于平台鉴权

        Returns:
            prompts 列表
        """
        return bkaidev.fetch_prompts_list(user_credentials=user_credentials)

    @staticmethod
    def get_prompts(mcp_server_id: int) -> List[Dict[str, Any]]:
        """获取 MCPServer 已关联的 prompts 配置

        Args:
            mcp_server_id: MCPServer ID

        Returns:
            prompts 列表
        """
        extend = MCPServerExtend.objects.filter(
            mcp_server_id=mcp_server_id,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
        ).first()

        if not extend or not extend.content:
            return []

        return parse_prompts_content(extend.content, mcp_server_id)

    @staticmethod
    def save_prompts(mcp_server_id: int, prompts: List[Dict[str, Any]], username: str) -> None:
        """保存 MCPServer 的 prompts 配置

        Args:
            mcp_server_id: MCPServer ID
            prompts: prompts 列表
            username: 操作用户名
        """
        validate_mcp_prompts_payload(prompts)
        content = json.dumps(prompts, ensure_ascii=False)

        extend, created = MCPServerExtend.objects.get_or_create(
            mcp_server_id=mcp_server_id,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
            defaults={
                "content": content,
                "created_by": username,
                "updated_by": username,
            },
        )

        if not created:
            extend.content = content
            extend.updated_by = username
            extend.save(update_fields=["content", "updated_by"])

    @staticmethod
    def delete_prompts(mcp_server_id: int) -> None:
        """删除 MCPServer 的 prompts 配置

        Args:
            mcp_server_id: MCPServer ID
        """
        MCPServerExtend.objects.filter(
            mcp_server_id=mcp_server_id,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
        ).delete()

    @staticmethod
    def get_prompts_count_map(mcp_server_ids: List[int]) -> Dict[int, int]:
        """批量获取 MCPServer 的 prompts 数量

        Args:
            mcp_server_ids: MCPServer ID 列表

        Returns:
            {mcp_server_id: prompts_count} 映射
        """
        extends = MCPServerExtend.objects.filter(
            mcp_server_id__in=mcp_server_ids,
            type=MCPServerExtendTypeEnum.PROMPTS.value,
        )

        prompts_count_map: Dict[int, int] = dict.fromkeys(mcp_server_ids, 0)
        for extend in extends:
            if extend.content:
                prompts = parse_prompts_content(extend.content, extend.mcp_server_id)
                prompts_count_map[extend.mcp_server_id] = len(prompts)

        return prompts_count_map

    @staticmethod
    def get_user_custom_doc(mcp_server_id: int) -> str:
        """获取 MCPServer 的用户自定义文档

        Args:
            mcp_server_id: MCPServer ID

        Returns:
            用户自定义文档内容，如果不存在则返回空字符串
        """
        extend = MCPServerExtend.objects.filter(
            mcp_server_id=mcp_server_id,
            type=MCPServerExtendTypeEnum.USER_CUSTOM_DOC.value,
        ).first()

        if not extend or not extend.content:
            return ""

        return extend.content

    @staticmethod
    def _build_cursor_install_url(
        name: str, mcp_url: str, oauth2_public_client_enabled: bool = False, user_tenant_id: str = ""
    ) -> str:
        """
        生成 Cursor 一键配置 URL

        格式: cursor://anysphere.cursor-deeplink/mcp/install?name=<NAME>&config=<BASE64_CONFIG>
        """
        config: Dict[str, Any] = {
            "url": mcp_url,
        }
        headers: Dict[str, str] = {}
        if not oauth2_public_client_enabled:
            headers["X-Bkapi-Authorization"] = json.dumps(
                {
                    "bk_app_code": "your_app_code",
                    "bk_app_secret": "your_app_secret",
                    settings.BK_LOGIN_TICKET_KEY: "your_ticket",
                }
            )
        if settings.ENABLE_MULTI_TENANT_MODE and user_tenant_id:
            headers["X-Bk-Tenant-Id"] = user_tenant_id
            headers["X-Bkapi-Allowed-Headers"] = "X-Bk-Tenant-Id"
        if headers:
            config["headers"] = headers
        config_json = json.dumps(config)
        config_base64 = base64.b64encode(config_json.encode()).decode()
        return f"cursor://anysphere.cursor-deeplink/mcp/install?name={quote(name)}&config={quote(config_base64)}"

    @staticmethod
    def build_agent_client_configs(
        instance: MCPServer, least_privilege: str = "", user_tenant_id: str = ""
    ) -> List[Dict[str, Any]]:
        """
        构建 MCPServer 的 Agent 客户端配置列表

        Args:
            instance: MCPServer 实例
            least_privilege: 最低权限级别，用于判断是否使用应用态 URL
            user_tenant_id: 用户租户 ID（多租户模式下使用）

        Returns:
            配置列表，每个配置包含 name, display_name, content, install_url
        """
        language_code = get_current_language_code()
        mcp_url = MCPServerHandler.get_mcp_server_url(instance, least_privilege)
        enable_multi_tenant_mode = settings.ENABLE_MULTI_TENANT_MODE
        configs = []

        for client in get_mcp_config_agent_clients():
            template_name = f"mcp_server/{language_code}/config/{client['name']}.md"

            # 根据 protocol_type 和客户端类型确定 transport_type
            if instance.protocol_type == MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value:
                transport_type = (
                    MCPTransportTypeEnum.STREAMABLE_HTTP.value
                    if client["name"] == MCPAgentClientTypeEnum.CODEBUDDY.value
                    else MCPTransportTypeEnum.HTTP.value
                )
            else:
                transport_type = MCPTransportTypeEnum.SSE.value

            # 构建模板上下文
            context = {
                "name": instance.name,
                "url": mcp_url,
                "description": instance.description,
                "bk_login_ticket_key": settings.BK_LOGIN_TICKET_KEY,
                "transport_type": transport_type,
                "oauth2_public_client_enabled": instance.oauth2_public_client_enabled,
                "enable_multi_tenant_mode": enable_multi_tenant_mode,
                "user_tenant_id": user_tenant_id,
            }

            # AIDev 需要额外的创建链接
            if client["name"] == MCPAgentClientTypeEnum.AIDEV.value:
                context["aidev_agent_create_url"] = settings.AIDEV_AGENT_CREATE_URL

            content = render_to_string(template_name, context=context)

            # 生成一键配置 URL（目前只有 Cursor 支持）
            install_url = ""
            if client["name"] == MCPAgentClientTypeEnum.CURSOR.value:
                install_url = MCPServerHandler._build_cursor_install_url(
                    instance.name, mcp_url, instance.oauth2_public_client_enabled, user_tenant_id
                )

            configs.append(
                {
                    "name": client["name"],
                    "display_name": client["display_name"],
                    "content": content,
                    "install_url": install_url,
                }
            )

        return configs

    @staticmethod
    def get_client_display_name(client_type: str) -> str:
        """获取客户端类型的显示名称"""
        for client in get_mcp_config_agent_clients():
            if client["name"] == client_type:
                return client["display_name"]
        return client_type

    @staticmethod
    def get_least_privileges_by_server(
        mcp_servers,
        releases: Optional[Dict[Tuple[int, int], Release]] = None,
    ) -> Dict[int, str]:
        """按 MCPServer ID 计算最低权限级别

        以 mcp_server.id 为 key，
        避免同 gateway+stage 下多个 server 的 least_privilege 互相覆盖。

        Args:
            mcp_servers: MCPServer 实例列表（需已 select_related gateway/stage）
            releases: 可选，预查询的 Release 映射，避免重复查询

        Returns:
            {mcp_server_id: least_privilege} 映射
        """
        if not mcp_servers:
            return {}

        if releases is None:
            releases = MCPServerHandler._get_releases_for_mcp_servers(mcp_servers)

        # 每个 Release 只解析一次，供共享环境的 Server 复用资源认证信息
        release_resource_auth: Dict[Tuple[int, int], Dict[str, bool]] = {}
        for key, release in releases.items():
            resource_auth: Dict[str, bool] = {}
            for resource in release.resource_version.data:
                auth_config = json.loads(resource.get("contexts", {}).get("resource_auth", {}).get("config", "{}"))
                resource_auth[resource["name"]] = not auth_config.get("skip_auth_verification", False) and bool(
                    auth_config.get("auth_verified_required", False)
                )
            release_resource_auth[key] = resource_auth

        least_privileges: Dict[int, str] = {}
        # 共享 Release，但按 Server 独立计算最低权限
        for mcp_server in mcp_servers:
            gateway_stage_key = (mcp_server.gateway_id, mcp_server.stage_id)
            server_resource_auth = release_resource_auth.get(gateway_stage_key)
            if server_resource_auth is None:
                least_privileges[mcp_server.id] = ""
                continue

            verified_user_required = any(server_resource_auth.get(name, False) for name in mcp_server.resource_names)
            least_privileges[mcp_server.id] = (
                MCPServerLeastPrivilegeEnum.APPLICATION_AND_USER.value
                if verified_user_required
                else MCPServerLeastPrivilegeEnum.APPLICATION.value
            )

        return least_privileges

    @staticmethod
    def build_batch_agent_client_config(
        instances: List[MCPServer],
        client_type: str,
        least_privileges: Dict[int, str],
        user_tenant_id: str = "",
    ) -> Dict[str, Any]:
        """
        批量构建指定客户端类型的 MCP Server 配置

        不同客户端类型有不同的 JSON schema：
        - cursor: {"mcpServers": {name: {url, headers}}}
        - codebuddy: {"mcpServers": {name: {url, transportType, headers}}}
        - claude: {"mcpServers": {name: {type, url, headers}}}
        - vscode: {"servers": {name: {type, url, headers}}}

        Args:
            instances: MCPServer 实例列表
            client_type: 客户端类型（cursor, codebuddy, claude, vscode 等）
            least_privileges: 最低权限字典，key 为 mcp_server_id
            user_tenant_id: 用户租户 ID（多租户模式下使用）

        Returns:
            对应客户端类型的 JSON 配置
        """
        if not instances:
            return {"mcpServers": {}}

        enable_multi_tenant_mode = settings.ENABLE_MULTI_TENANT_MODE
        servers_config = {}

        for instance in instances:
            mcp_url = MCPServerHandler.get_mcp_server_url(instance, least_privileges.get(instance.id, ""))

            # 根据 protocol_type 和客户端类型确定 transport_type
            if instance.protocol_type == MCPServerProtocolTypeEnum.STREAMABLE_HTTP.value:
                transport_type = (
                    MCPTransportTypeEnum.STREAMABLE_HTTP.value
                    if client_type == MCPAgentClientTypeEnum.CODEBUDDY.value
                    else MCPTransportTypeEnum.HTTP.value
                )
            else:
                transport_type = MCPTransportTypeEnum.SSE.value

            # 构建单个 server 配置
            server_config: Dict[str, Any] = {}

            # claude 和 vscode 需要 type 字段
            if client_type in (MCPAgentClientTypeEnum.CLAUDE.value, MCPAgentClientTypeEnum.VSCODE.value):
                server_config["type"] = transport_type

            server_config["url"] = mcp_url

            # CodeBuddy 需要 transportType
            if client_type == MCPAgentClientTypeEnum.CODEBUDDY.value:
                server_config["transportType"] = transport_type

            # 处理 headers
            headers = {}
            if not instance.oauth2_public_client_enabled:
                headers["X-Bkapi-Authorization"] = json.dumps(
                    {
                        "bk_app_code": "<your_app_code>",
                        "bk_app_secret": "<your_app_secret>",
                        settings.BK_LOGIN_TICKET_KEY: "<your_ticket>",
                    }
                )
            if enable_multi_tenant_mode and user_tenant_id:
                headers["X-Bk-Tenant-Id"] = user_tenant_id
                headers["X-Bkapi-Allowed-Headers"] = "X-Bk-Tenant-Id"

            if headers:
                server_config["headers"] = headers

            servers_config[instance.name] = server_config

        # vscode 顶层 key 是 servers，其他客户端用 mcpServers
        top_level_key = "servers" if client_type == MCPAgentClientTypeEnum.VSCODE.value else "mcpServers"
        return {top_level_key: servers_config}
