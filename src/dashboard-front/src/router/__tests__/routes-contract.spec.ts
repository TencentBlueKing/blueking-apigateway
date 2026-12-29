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

import { describe, expect, it, vi } from 'vitest';
import { type RouteRecordRaw, createMemoryHistory, createRouter } from 'vue-router';

vi.mock('@/locales', () => ({ t: (key: string) => key }));
vi.mock('@/router/feature-flag-guard', () => ({ setupFeatureFlagGuard: vi.fn() }));
vi.mock('@/router/gateway-role-guard', () => ({ setupGatewayRoleGuard: vi.fn() }));

import { auditGatewayRoutePermissions } from '@/router/audit-route-permissions';
import { routes } from '@/router';

const StubView = { template: '<div />' };

/**
 * 克隆真实路由树并将页面组件替换为轻量 Stub，保留所有 path / name / redirect / meta / 顺序，
 * 避免测试纯路由匹配与重定向契约时加载实际页面组件。
 */
const stubRouteTree = (records: readonly RouteRecordRaw[]): RouteRecordRaw[] =>
  records.map((record) => {
    const cloned = { ...record } as RouteRecordRaw;
    if ('component' in cloned && cloned.component) {
      cloned.component = StubView;
    }
    if (record.children?.length) {
      cloned.children = stubRouteTree(record.children);
    }
    return cloned;
  });

const createContractRouter = () => createRouter({
  history: createMemoryHistory(),
  routes: stubRouteTree(routes),
});

describe('router/routes 契约校验', () => {
  it('旧兼容重定向路由必须注册在 /:id 动态网关路由之前', () => {
    const dynamicGatewayIdx = routes.findIndex(r => r.path === '/:id');
    expect(dynamicGatewayIdx).toBeGreaterThan(-1);

    for (const legacyPath of ['/mcp-market', '/mcp-market-details/:id', '/bk-cli']) {
      const idx = routes.findIndex(r => r.path === legacyPath);
      expect(idx, `未找到兼容路由 ${legacyPath}`).toBeGreaterThan(-1);
      expect(idx, `${legacyPath} 必须位于 /:id 之前`).toBeLessThan(dynamicGatewayIdx);
    }
  });

  it('访问历史兼容路径时正确重定向至 Agent 新路径并透传 query 与 hash，不被 /:id 吞掉', async () => {
    const router = createContractRouter();

    await router.push('/mcp-market?tab=official#list');
    expect(router.currentRoute.value.name).toBe('McpMarket');
    expect(router.currentRoute.value.query).toEqual({ tab: 'official' });
    expect(router.currentRoute.value.hash).toBe('#list');

    await router.push('/mcp-market-details/42?from=mail#detail');
    expect(router.currentRoute.value.name).toBe('McpMarketDetails');
    expect(router.currentRoute.value.params.id).toBe('42');
    expect(router.currentRoute.value.query).toEqual({ from: 'mail' });
    expect(router.currentRoute.value.hash).toBe('#detail');

    await router.push('/bk-cli?lang=zh#install');
    expect(router.currentRoute.value.name).toBe('AgentCli');
    expect(router.currentRoute.value.query).toEqual({ lang: 'zh' });
    expect(router.currentRoute.value.hash).toBe('#install');
  });

  it('访问 Agent 入口默认进入并选中 MCP 市场', async () => {
    const router = createContractRouter();

    await router.push('/agent');
    expect(router.currentRoute.value.name).toBe('McpMarket');
  });

  it('网关内未知路径收口至 GatewayNotFound 并保留网关 id，且静态平台入口路由不被 /:id 吞掉', async () => {
    const router = createContractRouter();

    await router.push('/99/non-existent-subpage');
    expect(router.currentRoute.value.name).toBe('GatewayNotFound');
    expect(router.currentRoute.value.params.id).toBe('99');

    // 平台静态域入口应正确命中各自模块而非被 /:id 吞掉
    await router.push('/platform-tools/toolbox');
    expect(router.currentRoute.value.matched[0]?.name).toBe('PlatformTools');

    await router.push('/agent/mcp-market');
    expect(router.currentRoute.value.name).toBe('McpMarket');

    // 全局兜底 NotFound 路由须位于最末位
    const lastRoute = routes[routes.length - 1];
    expect(lastRoute.name).toBe('NotFound');
    expect(lastRoute.path).toBe('/:pathMatch(.*)*');
  });

  it('真实网关子路由的所有叶子页面均已声明 meta.permission 或 skipRoleCheck', () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const resourcesRoute = routes.find(r => r.name === 'Resources');
    expect(resourcesRoute?.children?.length).toBeGreaterThan(0);

    const missing = auditGatewayRoutePermissions(resourcesRoute?.children ?? []);
    expect(missing).toEqual([]);
    expect(warnSpy).not.toHaveBeenCalled();
  });
});
