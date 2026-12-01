/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 *
 *     http://opensource.org/licenses/MIT
 *
 * Unless required by applicable law or agreed to in writing, software distributed under
 * the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
 * either express or implied. See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * We undertake not to change the open source license (MIT license) applicable
 * to the current version of the project delivered to anyone in the future.
 */

import { type RouteLocationNormalized, type RouteRecordRaw, createRouter, createWebHistory } from 'vue-router';
import { t } from '@/locales';
import { setupFeatureFlagGuard } from './feature-flag-guard';
import { setupGatewayRoleGuard } from './gateway-role-guard';
import { auditGatewayRoutePermissions } from './audit-route-permissions';
// 环境概览
import getStageManagementRoutes from '@/views/stage-management/route';
// 资源管理
import getResourceManagementRoutes from '@/views/resource-management/route';
// 基本信息
import getBasicInfoRoutes from '@/views/basic-info/routes';
// 成员管理
import getMemberManagementRoutes from '@/views/member-management/routes';
// 后端服务
import getBackendServicesRoutes from '@/views/backend-services/routes';
// 模型服务
import getModelServicesRoutes from '@/views/model-services/routes';
// 权限管理
import getPermissionManagementRoutes from '@/views/permission/routes';
// 平台工具
import getPlatformToolsRoutes from '@/views/platform-tools/routes.ts';
// 运行数据
import getOperateDataRoutes from '@/views/operate-data/route';
// 在线调试
import getOnlineDebuggingRoutes from '@/views/online-debugging/routes';
// 操作记录
import getAuditLogRoutes from '@/views/audit-log/routes';
// 告警策略
import getMonitorAlarmRoutes from '@/views/monitor-alarm/routes';
// MCP Server
import getMCPServerRoutes from '@/views/mcp-server/route';
// API 文档
import getAPIDocsRoutes from '@/views/api-docs/route';
// 个人工作台
import getPersonalWorkbench from '@/views/personal-workbench/routes';
// Agent 集成（MCP 市场、Skill 市场、BK-CLI）
import getAgentRoutes from '@/views/agent/routes';

function props(route: RouteLocationNormalized) {
  const { id } = route.params;
  return { id };
}

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'Home',
    component: () => import('@/views/home/Index.vue'),
  },
  {
    path: '/create-gateway',
    name: 'CreateGateway',
    component: () => import('@/views/home/CreateGateway.vue'),
  },
  {
    path: '/gateway-guide/:id/:name',
    name: 'GatewayGuide',
    component: () => import('@/views/home/GatewayGuide.vue'),
  },
  // 历史链接兼容：后端 build_mcp_server_detail_url 与旧书签仍会拼出以下路径，
  // 必须注册在 /:id 之前，否则会被网关内 404 兜底匹配（表现为「网关不存在」）
  {
    path: '/mcp-market',
    redirect: to => ({
      name: 'McpMarket',
      query: to.query,
      hash: to.hash,
    }),
  },
  {
    path: '/mcp-market-details/:id',
    redirect: to => ({
      name: 'McpMarketDetails',
      params: {
        id: to.params.id,
      },
      query: to.query,
      hash: to.hash,
    }),
  },
  {
    path: '/bk-cli',
    redirect: to => ({
      name: 'AgentCli',
      query: to.query,
      hash: to.hash,
    }),
  },
  {
    path: '/:id',
    name: 'Resources',
    component: () => import('@/layout/my-gateway/Index.vue'),
    props,
    children: [
      ...getStageManagementRoutes(),
      ...getResourceManagementRoutes(),
      ...getBasicInfoRoutes(),
      ...getMemberManagementRoutes(),
      ...getBackendServicesRoutes(),
      ...getModelServicesRoutes(),
      ...getPermissionManagementRoutes(),
      ...getOperateDataRoutes(),
      ...getOnlineDebuggingRoutes(),
      ...getAuditLogRoutes(),
      ...getMonitorAlarmRoutes(),
      ...getMCPServerRoutes(),
      // 裸访问 /:id 时默认进入基本信息页
      {
        path: '',
        name: 'ResourcesIndex',
        redirect: to => ({
          name: 'BasicInfo',
          params: { id: to.params.id },
        }),
      },
      // 网关内 404：无权限访问或页面不存在时展示，保留左侧菜单便于切换到有权限的页面
      {
        path: 'not-found',
        name: 'GatewayNotFound',
        component: () => import('@/views/404.vue'),
        meta: {
          title: t('页面不存在'),
          skipRoleCheck: true,
        },
      },
      // 查询失败只展示错误壳，不加载受保护的业务页面；重试由用户显式触发。
      {
        path: 'load-error',
        name: 'GatewayLoadError',
        component: () => import('@/views/GatewayLoadError.vue'),
        meta: {
          title: t('网关加载失败'),
          skipRoleCheck: true,
        },
      },
      // 网关下未匹配到的路径，统一收口到 404
      {
        path: ':pathMatch(.*)*',
        redirect: to => ({
          name: 'GatewayNotFound',
          params: { id: to.params.id },
        }),
      },
    ],
  },
  // 流水日志分享页：顶级路由，不套网关 layout
  {
    path: '/:id/access-log/:requestId',
    name: 'AccessLogDetail',
    component: () => import('@/views/operate-data/access-log/Detail.vue'),
    meta: {
      title: t('流水日志'),
      matchRoute: 'AccessLogDetail',
      topMenu: 'home',
      skipRoleCheck: true,
    },
  },
  {
    path: '/platform-tools',
    name: 'PlatformTools',
    component: () => import('@/layout/platform-tools/Index.vue'),
    props,
    redirect: '/platform-tools/toolbox',
    children: [...getPlatformToolsRoutes()],
  },
  {
    path: '/agent',
    name: 'Agent',
    component: () => import('@/layout/agent/Index.vue'),
    props,
    redirect: { name: 'SkillMarket' },
    children: [...getAgentRoutes()],
  },
  {
    path: '/docs',
    name: 'Docs',
    component: () => import('@/layout/docs/Index.vue'),
    redirect: { name: 'ApiDocs' },
    props,
    children: [...getAPIDocsRoutes()],
  },
  {
    path: '/personal-workbench',
    name: 'PersonalWorkbench',
    component: () => import('@/layout/personal-workbench/Index.vue'),
    props,
    redirect: '/personal-workbench/my-apply',
    children: [...getPersonalWorkbench()],
  },
  // 全局兜底：所有未匹配到的路径
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: () => import('@/views/404.vue'),
    meta: {
      title: t('页面不存在'),
      skipRoleCheck: true,
    },
  },
];

const router = createRouter({
  history: createWebHistory(window.BK_SITE_PATH),
  routes,
});

setupFeatureFlagGuard(router);
setupGatewayRoleGuard(router);

if (import.meta.env.DEV) {
  auditGatewayRoutePermissions(routes.find(route => route.name === 'Resources')?.children ?? []);
}

export default router;
