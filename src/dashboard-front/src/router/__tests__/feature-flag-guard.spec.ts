/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createMemoryHistory, createRouter } from 'vue-router';

const { flagState, ensureLoadedMock } = vi.hoisted(() => ({
  flagState: { value: {} as Record<string, boolean | undefined> },
  ensureLoadedMock: vi.fn(),
}));

vi.mock('@/stores/useFeatureFlag', () => ({
  useFeatureFlag: () => ({
    flags: flagState.value,
    ensureLoaded: ensureLoadedMock,
  }),
}));

import { setupFeatureFlagGuard } from '@/router/feature-flag-guard';

const ViewStub = {
  template: '<div />',
};

// 与真实路由保持同样的 meta 声明：开关 + 降级目标
const createTestRouter = () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/',
        name: 'Home',
        component: ViewStub,
      },
      {
        path: '/:id',
        name: 'Resources',
        component: ViewStub,
        children: [
          {
            path: 'monitor/alarm-strategy',
            name: 'MonitorAlarmStrategy',
            component: ViewStub,
            meta: {
              featureFlags: ['ENABLE_MONITOR'],
            },
          },
          {
            path: 'not-found',
            name: 'GatewayNotFound',
            component: ViewStub,
            meta: {
              skipRoleCheck: true,
            },
          },
          {
            path: ':pathMatch(.*)*',
            redirect: to => ({
              name: 'GatewayNotFound',
              params: {
                id: to.params.id,
              },
            }),
          },
        ],
      },
      {
        path: '/agent/mcp-market',
        name: 'McpMarket',
        component: ViewStub,
      },
      {
        path: '/agent/skill-market',
        name: 'SkillMarket',
        component: ViewStub,
        meta: {
          featureFlags: ['ENABLE_SKILL'],
          featureFlagFallback: 'AgentCli',
        },
      },
      {
        path: '/agent/bk-cli',
        name: 'AgentCli',
        component: ViewStub,
        meta: {
          featureFlags: ['ENABLE_BK_CLI'],
        },
      },
      {
        path: '/platform-tools/bk-cli',
        name: 'PlatformToolsCLI',
        component: ViewStub,
        meta: {
          featureFlags: ['ENABLE_BK_CLI'],
          featureFlagFallback: 'NotFound',
        },
      },
      {
        path: '/not-found',
        name: 'NotFound',
        component: ViewStub,
      },
    ],
  });
  setupFeatureFlagGuard(router);
  return router;
};

describe('router/feature-flag-guard', () => {
  beforeEach(() => {
    flagState.value = {};
    ensureLoadedMock.mockReset();
  });

  it('未声明功能开关的路由直接放行，且不触发开关加载', async () => {
    const router = createTestRouter();
    await router.push('/');
    expect(router.currentRoute.value.name).toBe('Home');
    expect(ensureLoadedMock).not.toHaveBeenCalled();
  });

  it('开关开启时正常进入受限路由', async () => {
    flagState.value = {
      ENABLE_SKILL: true,
      ENABLE_BK_CLI: false,
    };
    const router = createTestRouter();
    await router.push('/agent/skill-market');
    expect(router.currentRoute.value.name).toBe('SkillMarket');
    expect(ensureLoadedMock).toHaveBeenCalledTimes(1);
  });

  it('Skill 关闭但 BK-CLI 开启时降级到 BK-CLI', async () => {
    flagState.value = {
      ENABLE_SKILL: false,
      ENABLE_BK_CLI: true,
    };
    const router = createTestRouter();
    await router.push('/agent/skill-market');
    expect(router.currentRoute.value.name).toBe('AgentCli');
  });

  it('Skill 与 BK-CLI 都关闭时继续降级到 MCP 市场', async () => {
    flagState.value = {
      ENABLE_SKILL: false,
      ENABLE_BK_CLI: false,
    };
    const router = createTestRouter();
    await router.push('/agent/skill-market');
    expect(router.currentRoute.value.name).toBe('McpMarket');
  });

  it('网关内路由开关关闭时回到网关内 404 并保留网关 id，不再跳 MCP 市场', async () => {
    flagState.value = {
      ENABLE_MONITOR: false,
    };
    const router = createTestRouter();
    await router.push('/12/monitor/alarm-strategy');
    expect(router.currentRoute.value.name).toBe('GatewayNotFound');
    expect(router.currentRoute.value.params.id).toBe('12');
  });

  it('平台工具 CLI 关闭时按不存在处理，不跳到 MCP 市场', async () => {
    flagState.value = {
      ENABLE_BK_CLI: false,
    };
    const router = createTestRouter();
    await router.push('/platform-tools/bk-cli');
    expect(router.currentRoute.value.name).toBe('NotFound');
  });

  it('未下发的开关按关闭处理', async () => {
    const router = createTestRouter();
    await router.push('/agent/skill-market');
    expect(router.currentRoute.value.name).toBe('McpMarket');
  });
});
