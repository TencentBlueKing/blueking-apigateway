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
from django.urls import include, path

from . import views

urlpatterns = [
    # /api/v2/open/ 用于第三方系统调用查询一些网关信息，正常情况禁止提供`写`接口，避免非网关的 related_app 对网关进行了修改
    # 作为 resource 注册到网关时
    # 1. isPublic: true              公开
    # 2. allowApplyPermission: true  允许申请权限
    # 3. authConfig:
    #      userVerifiedRequired: false   不需要用户认证
    #      appVerifiedRequired: true     需要应用认证
    #      resourcePermissionRequired: true  需要资源权限
    path(
        "gateways/",
        include(
            [
                # GET /api/v2/open/gateways/
                path("", views.GatewayListApi.as_view(), name="openapi.v2.open.gateway.list"),
                # GET /api/v2/open/gateways/-/lookup/
                path("-/lookup/", views.GatewayLookupApi.as_view(), name="openapi.v2.open.gateway.lookup"),
                # GET /api/v2/open/gateways/-/permissions/
                path(
                    "-/permissions/",
                    views.GatewayAppPermissionListApi.as_view(),
                    name="openapi.v2.open.gateway.app.permissions.list",
                ),
                path(
                    "<slug:gateway_name>/",
                    include(
                        [
                            # GET /api/v2/open/gateways/{gateway_name}/
                            path("", views.GatewayRetrieveApi.as_view(), name="openapi.v2.open.gateway.retrieve"),
                            # NOTE: this url been redirected to core-api, so no need to implement this
                            # GET /api/v2/open/gateways/{gateway_name}/public_key/
                            # GET /api/v2/open/gateways/{gateway_name}/resources/
                            path(
                                "resources/",
                                views.GatewayResourceListApi.as_view(),
                                name="openapi.v2.open.gateway.resources.list",
                            ),
                            # GET .../resources/{resource_name}/ — env-specific: requires stage_name query param,
                            # returns full detail (doc/schema) from a specific released stage
                            path(
                                "resources/<str:resource_name>/",
                                views.GatewayResourceDetailApi.as_view(),
                                name="openapi.v2.open.gateway.resources.detail",
                            ),
                            # GET /api/v2/open/gateways/{gateway_name}/released/stages/{stage_name}/resources/
                            # release-specific: returns released resources from target stage
                            path(
                                "released/stages/<slug:stage_name>/resources/",
                                views.GatewayReleasedResourceListApi.as_view(),
                                name="openapi.v2.open.gateway.released_resources.list",
                            ),
                            # GET /api/v2/open/gateways/{gateway_name}/released/stages/{stage_name}/resources/{resource_name}/
                            # release-specific: returns released resource detail from target stage
                            path(
                                "released/stages/<slug:stage_name>/resources/<str:resource_name>/",
                                views.GatewayReleasedResourceRetrieveApi.as_view(),
                                name="openapi.v2.open.gateway.released_resources.retrieve",
                            ),
                            # POST /api/v2/open/gateways/{gateway_name}/permissions/apply/
                            path(
                                "permissions/apply/",
                                views.GatewayAppPermissionApplyAPI.as_view(),
                                name="openapi.v2.open.gateway.permissions.apply",
                            ),
                        ]
                    ),
                ),
            ]
        ),
    ),
    path(
        "mcp-servers/",
        include(
            [
                # GET /api/v2/open/mcp-servers/
                path(
                    "",
                    views.MCPServerListApi.as_view(),
                    name="openapi.v2.open.mcp_server.list",
                ),
                # GET /api/v2/open/mcp-servers/categories/
                path(
                    "categories/",
                    views.MCPServerCategoryListApi.as_view(),
                    name="openapi.v2.open.mcp_server.categories.list",
                ),
                # POST /api/v2/open/mcp-servers/batch-query/
                path(
                    "batch-query/",
                    views.MCPServerBatchQueryApi.as_view(),
                    name="openapi.v2.open.mcp_server.batch_query",
                ),
                # GET /api/v2/open/mcp-servers/{mcp_server_id}/
                path(
                    "<int:mcp_server_id>/",
                    views.MCPServerRetrieveApi.as_view(),
                    name="openapi.v2.open.mcp_server.retrieve",
                ),
                # GET /api/v2/open/mcp-servers/{mcp_server_id}/permissions/
                path(
                    "<int:mcp_server_id>/permissions/",
                    views.MCPServerPermissionListApi.as_view(),
                    name="openapi.v2.open.mcp_server.permissions.list",
                ),
                path(
                    "permissions/",
                    include(
                        [
                            # GET /api/v2/open/mcp-servers/permissions/
                            path(
                                "",
                                views.MCPServerAppPermissionListApi.as_view(),
                                name="openapi.v2.open.mcp_server.app.permissions.list",
                            ),
                            # POST /api/v2/open/mcp-servers/permissions/apply/
                            path(
                                "apply/",
                                views.MCPServerAppPermissionApplyCreateApi.as_view(),
                                name="openapi.v2.open.mcp_server.app.permissions.apply",
                            ),
                            # GET /api/v2/open/mcp-servers/permissions/apply-records/
                            path(
                                "apply-records/",
                                views.MCPServerAppPermissionRecordListApi.as_view(),
                                name="openapi.v2.open.mcp_server.app.permissions.apply-records.list",
                            ),
                            # GET /api/v2/open/mcp-servers/permissions/apply-records/-/lookup/
                            path(
                                "apply-records/-/lookup/",
                                views.MCPServerAppPermissionRecordLookupApi.as_view(),
                                name="openapi.v2.open.mcp_server.app.permissions.apply-records.lookup",
                            ),
                        ]
                    ),
                ),
            ]
        ),
    ),
    # GET /api/v2/open/app/permissions/
    path(
        "app/permissions/",
        views.CurrentAppPermissionListApi.as_view(),
        name="openapi.v2.open.app.permissions.list",
    ),
    # GET /api/v2/open/user/mcp-servers/
    path(
        "user/mcp-servers/",
        views.UserMCPServerListApi.as_view(),
        name="openapi.v2.open.user.mcp_server.list",
    ),
    # GET /api/v2/open/user/mcp-servers/{mcp_server_id}/
    path(
        "user/mcp-servers/<int:mcp_server_id>/",
        views.MCPServerRetrieveApi.as_view(user_scoped=True),
        name="openapi.v2.open.user.mcp_server.retrieve",
    ),
    # GET /api/v2/open/skills/
    path("skills/", views.SkillListApi.as_view(), name="openapi.v2.open.skill.list"),
    # POST /api/v2/open/skills/declaration/check/
    path(
        "skills/declaration/check/",
        views.SkillDeclarationCheckApi.as_view(),
        name="openapi.v2.open.skill.declaration.check",
    ),
    # GET /api/v2/open/skills/{skill_id}/download/
    path(
        "skills/<str:skill_id>/download/",
        views.SkillDownloadApi.as_view(),
        name="openapi.v2.open.skill.download",
    ),
    # Some tools for official apigateway mcp-server
    path(
        "tools/",
        include(
            [
                path(
                    "time/",
                    include(
                        [
                            path(
                                "get_datetime/",
                                views.GetDatetimeApi.as_view(),
                                name="openapi.v2.open.tools.time.get_datetime",
                            ),
                            path(
                                "get_current_unix_timestamp/",
                                views.GetCurrentUnixTimestampApi.as_view(),
                                name="openapi.v2.open.tools.time.get_current_unix_timestamp",
                            ),
                            path(
                                "parse_datetime_str_to_timestamp/",
                                views.ParseDatetimeStrToTimestampApi.as_view(),
                                name="openapi.v2.open.tools.time.parse_datetime_str_to_timestamp",
                            ),
                        ]
                    ),
                ),
                path(
                    "log/",
                    include(
                        [
                            path(
                                "query_by_request_id/",
                                views.LogSearchByRequestIdApi.as_view(),
                                name="openapi.v2.open.tools.log.query_by_request_id",
                            ),
                        ]
                    ),
                ),
            ]
        ),
    ),
    # .well-known endpoints
    path(
        ".well-known/",
        include(
            [
                # GET /api/v2/open/.well-known/oauth-protected-resource
                path(
                    "oauth-protected-resource",
                    views.OAuthProtectedResourceApi.as_view(),
                    name="openapi.v2.open.well_known.oauth_protected_resource",
                ),
            ]
        ),
    ),
]
