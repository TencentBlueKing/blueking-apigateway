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
    path: 'mcp-market',
    name: 'McpMarket',
    component: () => import('@/views/agent/mcp-market/Index.vue'),
    meta: {
      title: 'MCP',
      matchRoute: 'McpMarket',
      topMenu: 'Agent',
      splitScroll: true,
    },
  },
  {
    path: 'mcp-market-details/:id',
    name: 'McpMarketDetails',
    component: () => import('@/views/agent/mcp-market/detail/Index.vue'),
    meta: {
      title: t('MCP 详情'),
      matchRoute: 'McpMarket',
      topMenu: 'Agent',
      customHeader: true,
      splitScroll: true,
    },
  },
  {
    path: 'skill-market',
    name: 'SkillMarket',
    component: () => import('@/views/agent/skill/Index.vue'),
    meta: {
      title: 'Skill',
      matchRoute: 'SkillMarket',
      topMenu: 'Agent',
      featureFlags: ['ENABLE_SKILL'],
      // Skill 关闭但开了 BK-CLI 时进入 BK-CLI，两者都关闭时 BK-CLI 会继续降级到 MCP 市场
      featureFlagFallback: 'AgentCli',
      splitScroll: true,
    },
  },
  {
    path: 'skill-market-detail/:skillId',
    name: 'SkillMarketDetails',
    component: () => import('@/views/agent/skill/detail/Index.vue'),
    meta: {
      title: t('Skill 详情'),
      matchRoute: 'SkillMarket',
      topMenu: 'Agent',
      showBackIcon: true,
      splitScroll: true,
      featureFlags: ['ENABLE_SKILL'],
      featureFlagFallback: 'AgentCli',
    },
  },
  {
    path: 'bk-cli',
    name: 'AgentCli',
    component: () => import('@/views/platform-tools/cli/Index.vue'),
    meta: {
      title: 'BK-CLI',
      matchRoute: 'AgentCli',
      topMenu: 'Agent',
      featureFlags: ['ENABLE_BK_CLI'],
    },
  },
];

export default function getAgentRoutes() {
  return routes;
}
