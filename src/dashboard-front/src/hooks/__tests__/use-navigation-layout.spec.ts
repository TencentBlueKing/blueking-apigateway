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

const { routeMock, routerMock } = vi.hoisted(() => ({
  routeMock: {
    name: 'ResourceEdit' as string | undefined,
    meta: { matchRoute: 'ResourceSetting' } as Record<string, unknown>,
    params: {
      id: '42',
      resourceId: '7',
    } as Record<string, string>,
    query: {
      keyword: 'api',
      kind: 'ai',
      tab: 'versions',
    } as Record<string, string>,
  },
  routerMock: {
    hasRoute: vi.fn(() => true),
    getRoutes: vi.fn(() => [{
      name: 'ResourceSetting',
      path: '/g/:id/resource/setting',
    }]),
    replace: vi.fn(),
    back: vi.fn(),
  },
}));

vi.mock('vue-router', () => ({
  useRoute: () => routeMock,
  useRouter: () => routerMock,
  isNavigationFailure: (value: unknown) => value === 'failure',
}));

import { getRouteParamNames, useNavigationLayout } from '@/hooks/use-navigation-layout';

describe('hooks/use-navigation-layout', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    routeMock.name = 'ResourceEdit';
    routeMock.meta = { matchRoute: 'ResourceSetting' };
    routeMock.params = {
      id: '42',
      resourceId: '7',
    };
    routeMock.query = {
      keyword: 'api',
      kind: 'ai',
      tab: 'versions',
    };
    routerMock.hasRoute.mockReturnValue(true);
    routerMock.getRoutes.mockReturnValue([{
      name: 'ResourceSetting',
      path: '/g/:id/resource/setting',
    }]);
    routerMock.replace.mockResolvedValue(undefined);
  });

  it('从路由路径提取参数时去重', () => {
    expect(getRouteParamNames('/g/:id/resource/:id/edit/:resourceId')).toEqual(['id', 'resourceId']);
  });

  it('返回列表时只透传目标参数与白名单 query', async () => {
    const { handleBack } = useNavigationLayout({
      backRouteQueryKeys: { ResourceSetting: ['keyword'] },
    });

    await handleBack();

    expect(routerMock.replace).toHaveBeenCalledWith({
      name: 'ResourceSetting',
      params: { id: '42' },
      query: { keyword: 'api' },
    });
    expect(routerMock.back).not.toHaveBeenCalled();
  });

  it('replace 抛错时回退浏览器历史', async () => {
    routerMock.replace.mockRejectedValue(new Error('navigation blocked'));
    const { handleBack } = useNavigationLayout();

    await handleBack();

    expect(routerMock.back).toHaveBeenCalledOnce();
  });

  it('replace 被守卫取消时回退浏览器历史', async () => {
    routerMock.replace.mockResolvedValue('failure');
    const { handleBack } = useNavigationLayout();

    await handleBack();

    expect(routerMock.back).toHaveBeenCalledOnce();
  });

  it('没有匹配列表路由时直接回退浏览器历史', async () => {
    routeMock.meta = {};
    const { handleBack } = useNavigationLayout();

    await handleBack();

    expect(routerMock.replace).not.toHaveBeenCalled();
    expect(routerMock.back).toHaveBeenCalledOnce();
  });
});
