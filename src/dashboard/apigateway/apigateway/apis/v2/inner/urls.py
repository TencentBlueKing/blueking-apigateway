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
from django.conf import settings
from django.urls import include, path

from . import itsm_views, monitor_views, views

urlpatterns = [
    path(
        "itsm/callback/",
        itsm_views.ItsmCallbackApi.as_view(),
        name="openapi.v2.inner.itsm.callback",
    ),
    # POST /api/v2/inner/monitor/alarm-types/{alarm_type}/callback/
    path(
        "monitor/alarm-types/<slug:alarm_type>/callback/",
        monitor_views.AlarmCallbackApi.as_view(),
        name="openapi.v2.inner.monitor.alarm_callback",
    ),
    # GET /api/v2/inner/apps/{app_code}/monitor/alarm-records/
    path(
        "apps/<slug:app_code>/monitor/alarm-records/",
        monitor_views.AppAlarmRecordListApi.as_view(),
        name="openapi.v2.inner.monitor.app_alarm_records",
    ),
    # GET /api/v2/inner/apps/{app_code}/monitor/request-logs/
    path(
        "apps/<slug:app_code>/monitor/request-logs/",
        monitor_views.AppRequestLogListApi.as_view(),
        name="openapi.v2.inner.monitor.app_request_logs",
    ),
    # /api/v2/inner/ 用于 paasv3 内部调用; 鉴权：来自于网关（主动授权）
    # 所有的接口必须隐藏 + 不允许申请权限（需主动授权）
    # 作为 resource 注册到网关时
    # 1. isPublic: false              不公开
    # 2. allowApplyPermission: false  不允许申请权限 (走的是 主动授权)
    # 3. authConfig:
    #      userVerifiedRequired: false   不需要用户认证
    #      appVerifiedRequired: true     需要应用认证
    #      resourcePermissionRequired: true 需要资源权限
    path(
        "gateways/",
        include(
            [
                # GET /api/v2/inner/gateways/
                path("", views.GatewayListApi.as_view(), name="openapi.v2.inner.gateway.list"),
                # GET /api/v2/inner/gateways/-/lookup/
                path(
                    "-/lookup/",
                    views.GatewayLookupApi.as_view(),
                    name="openapi.v2.inner.gateway.lookup",
                ),
                path(
                    "<slug:gateway_name>/",
                    include(
                        [
                            # GET /api/v2/inner/gateways/{gateway_name}/
                            # DELETE /api/v2/inner/gateways/{gateway_name}/
                            path(
                                "", views.GatewayRetrieveDestroyApi.as_view(), name="openapi.v2.inner.gateway.retrieve"
                            ),
                            # DELETE /api/v2/inner/gateways/{gateway_name}/maintainers/
                            path(
                                "maintainers/",
                                views.GatewayMaintainerDeleteApi.as_view(),
                                name="openapi.v2.inner.gateway.maintainer.delete",
                            ),
                            # PUT /api/v2/inner/gateways/{gateway_name}/status/
                            path(
                                "status/",
                                views.GatewayUpdateStatusApi.as_view(),
                                name="openapi.v2.inner.gateway.update_status",
                            ),
                            # GET /api/v2/inner/gateways/{gateway_name}/released-resources/
                            path(
                                "released-resources/",
                                views.GatewayReleasedResourceListApi.as_view(),
                                name="openapi.v2.inner.gateway.released_resource.list",
                            ),
                            # GET /api/v2/inner/gateways/{gateway_name}/released-resources/-/lookup/
                            path(
                                "released-resources/-/lookup/",
                                views.GatewayReleasedResourceLookupApi.as_view(),
                                name="openapi.v2.inner.gateway.released_resource.lookup",
                            ),
                            path(
                                "permissions/",
                                include(
                                    [
                                        # GET /api/v2/inner/gateways/{gateway_name}/permissions/resources/
                                        path(
                                            "resources/",
                                            views.GatewayPermissionResourceListApi.as_view(),
                                            name="openapi.v2.inner.gateway.permission.resource.list",
                                        ),
                                        # GET /api/v2/inner/gateways/{gateway_name}/permissions/app-permissions/allow-apply-by-gateway/
                                        path(
                                            "app-permissions/allow-apply-by-gateway/",
                                            views.GatewayAppPermissionIsAllowedApplyCheckApi.as_view(),
                                            name="openapi.v2.inner.gateway.permission.allow_apply_by_gateway",
                                        ),
                                        # POST /api/v2/inner/gateways/{gateway_name}/permissions/app-permissions/apply/
                                        path(
                                            "app-permissions/apply/",
                                            views.GatewayAppPermissionApplyCreateApi.as_view(),
                                            name="openapi.v2.inner.gateway.permission.apply",
                                        ),
                                    ]
                                ),
                            ),
                        ]
                    ),
                ),
                path(
                    "permissions/",
                    include(
                        [
                            # POST /api/v2/inner/gateways/permissions/renew/
                            path(
                                "renew/",
                                views.AppPermissionRenewApi.as_view(),
                                name="openapi.v2.inner.permission.renew",
                            ),
                            # GET /api/v2/inner/gateways/permissions/app-permissions/
                            path(
                                "app-permissions/",
                                views.AppPermissionListApi.as_view(),
                                name="openapi.v2.inner.permission.app-permissions",
                            ),
                            # GET /api/v2/inner/gateways/permissions/apply-records/
                            path(
                                "apply-records/",
                                views.AppPermissionRecordListApi.as_view(),
                                name="openapi.v2.inner.permission.apply-records",
                            ),
                            # GET /api/v2/inner/gateways/permissions/apply-records/{record_id}/
                            # DELETE /api/v2/inner/gateways/permissions/apply-records/{record_id}/
                            path(
                                "apply-records/<int:record_id>/",
                                views.AppPermissionRecordRetrieveDestroyApi.as_view(),
                                name="openapi.v2.inner.permission.apply-record-detail",
                            ),
                            # POST /api/v2/inner/gateways/permissions/apply-records/{record_id}/cancel/
                            path(
                                "apply-records/<int:record_id>/cancel/",
                                views.AppPermissionRecordCancelApi.as_view(),
                                name="openapi.v2.inner.permission.apply-record-cancel",
                            ),
                        ]
                    ),
                ),
            ]
        ),
    ),
    path(
        "oauth2/client-scopes/",
        include(
            [
                path(
                    "mcp-servers/",
                    views.OAuth2MCPServerScopeListApi.as_view(),
                    name="openapi.v2.inner.oauth2.mcp_server_scopes.list",
                ),
                path(
                    "resources/",
                    views.OAuth2ResourceScopeListApi.as_view(),
                    name="openapi.v2.inner.oauth2.resource_scopes.list",
                ),
            ]
        ),
    ),
    path(
        "mcp-server/permissions/",
        include(
            [
                # GET /api/v2/inner/mcp-server/permissions/
                path(
                    "",
                    views.MCPServerPermissionListApi.as_view(),
                    name="openapi.v2.inner.mcp_server.permission.list",
                ),
                # POST /api/v2/inner/mcp-server/permissions/apply/
                path(
                    "apply/",
                    views.MCPServerAppPermissionApplyCreateApi.as_view(),
                    name="openapi.v2.inner.mcp_server.permission.apply",
                ),
                # GET /api/v2/inner/mcp-server/permissions/app-permissions/
                path(
                    "app-permissions/",
                    views.MCPServerAppPermissionListApi.as_view(),
                    name="openapi.v2.inner.mcp_server.permission.app-permissions",
                ),
                # GET /api/v2/inner/mcp-server/permissions/apply-records/
                path(
                    "apply-records/",
                    views.MCPServerAppPermissionRecordListApi.as_view(),
                    name="openapi.v2.inner.mcp_server.permission.apply-records",
                ),
                # GET /api/v2/inner/mcp-server/permissions/apply-records/{record_id}/
                # DELETE /api/v2/inner/mcp-server/permissions/apply-records/{record_id}/
                path(
                    "apply-records/<int:record_id>/",
                    views.MCPServerAppPermissionRecordRetrieveDestroyApi.as_view(),
                    name="openapi.v2.inner.mcp_server.permission.apply-record-detail",
                ),
                # POST /api/v2/inner/mcp-server/permissions/apply-records/{record_id}/cancel/
                path(
                    "apply-records/<int:record_id>/cancel/",
                    views.MCPServerAppPermissionRecordCancelApi.as_view(),
                    name="openapi.v2.inner.mcp_server.permission.apply-record-cancel",
                ),
            ]
        ),
    ),
    path(
        "mcp-servers/",
        include(
            [
                # GET /api/v2/inner/mcp-servers/
                path(
                    "",
                    views.MCPServerListApi.as_view(),
                    name="openapi.v2.inner.mcp_server.list",
                ),
                # GET /api/v2/inner/mcp-servers/-/lookup/
                path(
                    "-/lookup/",
                    views.MCPServerLookupApi.as_view(),
                    name="openapi.v2.inner.mcp_server.lookup",
                ),
            ]
        ),
    ),
]

# 仅启用 ESB 时注册相关接口
if settings.ESB_ENABLED:
    from . import views_esb

    urlpatterns += [
        path(
            "esb/systems/",
            include(
                [
                    # GET /api/v2/inner/esb/systems/
                    path(
                        "",
                        views_esb.EsbSystemListApi.as_view(),
                        name="openapi.v2.inner.esb.systems.list",
                    ),
                    path(
                        "<int:system_id>/",
                        include(
                            [
                                # GET /api/v2/inner/esb/systems/{system_id}/permissions/components/
                                path(
                                    "permissions/components/",
                                    views_esb.EsbPermissionComponentListApi.as_view(),
                                    name="openapi.v2.inner.esb.permission.apply",
                                ),
                                # POST /api/v2/inner/esb/systems/{system_id}/permissions/apply/
                                path(
                                    "permissions/apply/",
                                    views_esb.EsbAppPermissionApplyCreateApi.as_view(),
                                    name="openapi.v2.inner.esb.permission.apply",
                                ),
                            ]
                        ),
                    ),
                    path(
                        "permissions/",
                        include(
                            [
                                # POST /api/v2/inner/esb/systems/permissions/renew/
                                path(
                                    "renew/",
                                    views_esb.EsbAppPermissionRenewPutApi.as_view(),
                                    name="openapi.v2.inner.esb.permission.renew",
                                ),
                                # GET /api/v2/inner/esb/systems/permissions/app-permissions/
                                path(
                                    "app-permissions/",
                                    views_esb.EsbAppPermissionListApi.as_view(),
                                    name="openapi.v2.inner.esb.permission.app-permissions",
                                ),
                                # GET /api/v2/inner/esb/systems/permissions/apply-records/
                                path(
                                    "apply-records/",
                                    views_esb.EsbAppPermissionApplyRecordListApi.as_view(),
                                    name="openapi.v2.inner.esb.permission.apply-records",
                                ),
                                # GET /api/v2/inner/esb/systems/permissions/apply-records/{record_id}/
                                path(
                                    "apply-records/<int:record_id>/",
                                    views_esb.EsbAppPermissionApplyRecordRetrieveApi.as_view(),
                                    name="openapi.v2.inner.esb.permission.apply-record-detail",
                                ),
                            ]
                        ),
                    ),
                ]
            ),
        ),
    ]
