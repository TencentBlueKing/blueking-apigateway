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
import type { RouteRecordRaw } from 'vue-router';
import { t } from '@/locales';

const routes: RouteRecordRaw[] = [
  {
    path: 'mcp',
    name: 'MCP',
    redirect: { name: 'MCPServer' },
    meta: { matchRoute: 'MCP' },
    children: [
      {
        path: 'server',
        name: 'MCPServer',
        component: () => import('@/views/mcp-server/Index.vue'),
        props: true,
        meta: {
          title: 'MCP Server',
          matchRoute: 'MCPServer',
          topMenu: 'MCP',
          permission: 'mcp-server',
        },
      },
      {
        path: 'detail/:serverId',
        name: 'MCPServerDetail',
        component: () => import('@/views/mcp-server/detail/Index.vue'),
        meta: {
          title: t('详情'),
          matchRoute: 'MCPServer',
          topMenu: 'MCP',
          permission: 'mcp-server',
        },
      },
      {
        path: 'permission',
        name: 'MCPServerPermission',
        component: () => import('@/views/mcp-server/permission/Index.vue'),
        meta: {
          title: t('MCP 权限管理'),
          matchRoute: 'MCPServerPermission',
          topMenu: 'MCP',
          permission: 'mcp-perm',
        },
      },
      {
        path: 'observability',
        name: 'MCPServerObservability',
        component: () => import('@/views/mcp-server/observability/Index.vue'),
        meta: {
          title: t('可观测'),
          matchRoute: 'MCPServerObservability',
          topMenu: 'Mcp',
          hideHeaderBorder: true,
          permission: 'mcp-obs',
          featureFlags: ['ENABLE_MCP_SERVER_OBSERVABILITY'],
        },
      },
      {
        path: 'skill',
        name: 'McpSkill',
        component: () => import('@/views/mcp-server/skill/Index.vue'),
        meta: {
          title: 'Skill',
          matchRoute: 'McpSkill',
          topMenu: 'Mcp',
          permission: 'mcp-skill',
          featureFlags: ['ENABLE_SKILL'],
        },
      },
      {
        path: 'skill-detail/:skillId',
        name: 'McpSkillDetail',
        component: () => import('@/views/mcp-server/skill/detail/Index.vue'),
        meta: {
          title: t('Skill 详情'),
          matchRoute: 'McpSkill',
          topMenu: 'Mcp',
          permission: 'mcp-skill',
          showBackIcon: true,
          featureFlags: ['ENABLE_SKILL'],
        },
      },
    ],
  },
];

export default function getMCPServerRoutes() {
  return routes;
}
