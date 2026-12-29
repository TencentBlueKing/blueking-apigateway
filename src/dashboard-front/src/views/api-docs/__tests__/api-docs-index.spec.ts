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

import { createPinia } from 'pinia';
import { type RouteRecordRaw, createMemoryHistory, createRouter } from 'vue-router';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getComponentSystemList, getESBSDKList } from '@/services/source/docs/esb';
import { getDocsGatewayList } from '@/services/source/docs/gateway';
import type {
  IDocsEsbBoardsSdksListResponse,
  IDocsEsbBoardsSystemsListResponse,
} from '@/services/types/docs/esb';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import getAPIDocsRoutes from '../route';
import ApiDocs from '../Index.vue';

vi.mock('@/services/source/docs/esb', () => ({
  getComponentSystemList: vi.fn(),
  getESBSDKList: vi.fn(),
}));

vi.mock('@/services/source/docs/gateway', () => ({
  getDocsGatewayList: vi.fn(),
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({ t: (key: string) => key }),
}));

vi.mock('../components/SDKInstructionSlider.vue', () => ({
  default: { template: '<div data-test="sdk-instruction-slider" />' },
}));

vi.mock('../components/SDKDetailDialog.vue', () => ({
  default: { template: '<div data-test="sdk-detail-dialog" />' },
}));

vi.mock('../components/ComponentSearcher.vue', () => ({
  default: { template: '<div data-test="component-searcher" />' },
}));

vi.mock('@/components/base/ag-table', () => ({
  default: {
    name: 'AgTable',
    props: {
      columns: {
        type: Array,
        default: () => [],
      },
    },
    template: '<div data-test="ag-table" :data-columns="columns.map(col => col.colKey).join(\',\')" />',
  },
}));

enableAutoUnmount(afterEach);

interface IDeferred<T> {
  promise: Promise<T>
  resolve: (value: T) => void
  reject: (reason?: unknown) => void
}

const createDeferred = <T>(): IDeferred<T> => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return {
    promise,
    resolve,
    reject,
  };
};

interface IMountApiDocsOptions {
  enableEsbApiDoc?: boolean
  isTenantMode?: boolean
  enableGatewaySdk?: boolean
}

const createBoardSystems = (): IDocsEsbBoardsSystemsListResponse[] => ([{
  board: 'default',
  board_label: '默认',
  categories: [{
    id: 'cat-1',
    name: '配置平台',
    systems: [{
      name: 'CC',
      description: '配置平台',
    }],
  }],
}]);

const createEsbSdks = (): IDocsEsbBoardsSdksListResponse[] => ([{
  board_label: '默认',
  sdk_name: 'esb-sdk',
  sdk_description: '',
  sdk_version_number: '1.0.0',
  sdk_download_url: 'https://example.com/esb-sdk.whl',
  sdk_install_command: 'pip install esb-sdk',
}]);

const mountApiDocs = async (
  initialLocation: Parameters<ReturnType<typeof createRouter>['push']>[0],
  options: IMountApiDocsOptions = {},
) => {
  const pinia = createPinia();
  const featureFlagStore = useFeatureFlag(pinia);
  featureFlagStore.flags.MENU_ITEM_ESB_API_DOC = options.enableEsbApiDoc ?? false;
  featureFlagStore.flags.ENABLE_MULTI_TENANT_MODE = options.isTenantMode ?? false;
  featureFlagStore.flags.ENABLE_GATEWAY_SDK = options.enableGatewaySdk ?? false;

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/',
        children: getAPIDocsRoutes().map((record): RouteRecordRaw => {
          if (record.name === 'ApiDocDetail') {
            return {
              path: record.path,
              name: record.name,
              component: { template: '<div />' },
            };
          }
          return record;
        }),
      },
    ],
  });
  await router.push(initialLocation);
  await router.isReady();

  const wrapper = mount(ApiDocs, {
    global: {
      plugins: [pinia, router],
      directives: {
        'bk-tooltips': {},
      },
      stubs: {
        AgIcon: { template: '<span />' },
        BkAffix: { template: '<div><slot /></div>' },
        BkCheckbox: { template: '<input type="checkbox" />' },
        BkCollapse: { template: '<div><slot /></div>' },
        BkCollapsePanel: { template: '<div><slot name="header" /><slot name="content" /></div>' },
        BkInput: { template: '<input />' },
        BkLink: { template: '<a><slot /></a>' },
      },
    },
  });

  await flushPromises();

  return {
    wrapper,
    router,
    featureFlagStore,
    getTableColumnKeys: () => (wrapper.find('[data-test="ag-table"]').attributes('data-columns') || '').split(',').filter(Boolean),
  };
};

describe('views/api-docs/Index 组件 API 文档开关控制', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getDocsGatewayList).mockResolvedValue({
      count: 0,
      results: [],
    });
    vi.mocked(getComponentSystemList).mockResolvedValue(createBoardSystems());
    vi.mocked(getESBSDKList).mockResolvedValue(createEsbSdks());
  });

  it('单租户关闭组件 API 文档时隐藏 Tab、不请求 ESB 接口，并保持非多租户表格列', async () => {
    const page = await mountApiDocs('/api-docs', {
      enableEsbApiDoc: false,
      isTenantMode: false,
    });

    expect(page.wrapper.find('.docs-main').classes()).not.toContain('has-page-tabs');
    expect(page.wrapper.find('.page-tabs').exists()).toBe(false);
    expect(page.wrapper.find('.content-of-apigw').exists()).toBe(true);
    expect(page.wrapper.find('.content-of-component').exists()).toBe(false);
    expect(getComponentSystemList).not.toHaveBeenCalled();
    expect(getESBSDKList).not.toHaveBeenCalled();

    const columnKeys = page.getTableColumnKeys();
    expect(columnKeys).toContain('maintainers');
    expect(columnKeys).not.toContain('tenant_mode');
    expect(columnKeys).not.toContain('tenant_id');
  });

  it('关闭组件 API 文档时直接访问组件列表旧链接应展示网关文档、修正 URL 且不请求 ESB 接口', async () => {
    const page = await mountApiDocs('/api-docs/component?from=legacy', {
      enableEsbApiDoc: false,
      isTenantMode: false,
    });

    expect(page.wrapper.find('.page-tabs').exists()).toBe(false);
    expect(page.wrapper.find('.content-of-apigw').exists()).toBe(true);
    expect(page.wrapper.find('.content-of-component').exists()).toBe(false);
    expect(page.router.currentRoute.value.name).toBe('ApiDocs');
    expect(page.router.currentRoute.value.params.curTab).toBe('gateway');
    expect(page.router.currentRoute.value.query).toEqual({ from: 'legacy' });
    expect(getComponentSystemList).not.toHaveBeenCalled();
    expect(getESBSDKList).not.toHaveBeenCalled();
  });

  it('多租户模式下即使 MENU_ITEM_ESB_API_DOC 为 true 也隐藏组件文档并保留租户列', async () => {
    const page = await mountApiDocs('/api-docs', {
      enableEsbApiDoc: true,
      isTenantMode: true,
    });

    expect(page.wrapper.find('.docs-main').classes()).not.toContain('has-page-tabs');
    expect(page.wrapper.find('.page-tabs').exists()).toBe(false);
    expect(getComponentSystemList).not.toHaveBeenCalled();
    expect(getESBSDKList).not.toHaveBeenCalled();

    const columnKeys = page.getTableColumnKeys();
    expect(columnKeys).toContain('tenant_mode');
    expect(columnKeys).toContain('tenant_id');
    expect(columnKeys).not.toContain('maintainers');
  });

  it('开启组件 API 文档且非多租户时正常展示 Tab、支持恢复 component 并请求 ESB 列表与 SDK', async () => {
    const page = await mountApiDocs('/api-docs/component', {
      enableEsbApiDoc: true,
      isTenantMode: false,
    });

    expect(page.wrapper.find('.docs-main').classes()).toContain('has-page-tabs');
    expect(page.wrapper.find('.page-tabs').exists()).toBe(true);
    expect(page.wrapper.find('.content-of-component').exists()).toBe(true);
    expect(page.wrapper.find('.content-of-apigw').exists()).toBe(false);
    expect(getComponentSystemList).toHaveBeenCalledTimes(1);
    expect(getComponentSystemList).toHaveBeenCalledWith('default');
    expect(getESBSDKList).toHaveBeenCalledTimes(1);
    expect(getESBSDKList).toHaveBeenCalledWith('default', { language: 'python' });
  });

  it('挂载后开关由 true 异步刷新为 false 时应切回网关文档、修正旧链接并失效在途 ESB 请求', async () => {
    const pendingSystems = createDeferred<IDocsEsbBoardsSystemsListResponse[]>();
    vi.mocked(getComponentSystemList).mockReturnValueOnce(pendingSystems.promise);

    const page = await mountApiDocs('/api-docs/component?from=refresh', {
      enableEsbApiDoc: true,
      isTenantMode: false,
    });

    expect(page.wrapper.find('.content-of-component').exists()).toBe(true);
    expect(getComponentSystemList).toHaveBeenCalledTimes(1);
    expect(getESBSDKList).not.toHaveBeenCalled();

    // 模拟站内换页后异步刷新 flags 关闭 ESB 组件文档
    page.featureFlagStore.flags.MENU_ITEM_ESB_API_DOC = false;
    await flushPromises();

    expect(page.wrapper.find('.page-tabs').exists()).toBe(false);
    expect(page.wrapper.find('.content-of-apigw').exists()).toBe(true);
    expect(page.wrapper.find('.content-of-component').exists()).toBe(false);
    expect(page.router.currentRoute.value.params.curTab).toBe('gateway');
    expect(page.router.currentRoute.value.query).toEqual({ from: 'refresh' });

    // 在途系统列表晚到后应被丢弃，不再触发 SDK 请求或回写组件列表
    pendingSystems.resolve(createBoardSystems());
    await flushPromises();
    expect(getESBSDKList).not.toHaveBeenCalled();
    expect(page.wrapper.find('.content-of-component').exists()).toBe(false);
  });

  it('挂载后开关由 false 异步刷新为 true 时应展示 Tab、按需加载组件列表，且路由切换 curTab 不重复请求', async () => {
    const page = await mountApiDocs('/api-docs', {
      enableEsbApiDoc: false,
      isTenantMode: false,
    });

    expect(page.wrapper.find('.page-tabs').exists()).toBe(false);
    expect(getComponentSystemList).not.toHaveBeenCalled();
    expect(getESBSDKList).not.toHaveBeenCalled();

    // 模拟异步刷新 flags 开启 ESB 组件文档
    page.featureFlagStore.flags.MENU_ITEM_ESB_API_DOC = true;
    await flushPromises();

    expect(page.wrapper.find('.page-tabs').exists()).toBe(true);
    expect(getComponentSystemList).toHaveBeenCalledTimes(1);
    expect(getESBSDKList).toHaveBeenCalledTimes(1);

    // 同路由参数切至 component 应同步展示组件区域，且复用已加载列表不重复发请求
    await page.router.push('/api-docs/component');
    await flushPromises();
    expect(page.wrapper.find('.content-of-component').exists()).toBe(true);
    expect(page.wrapper.findAll('.group-items .item')).toHaveLength(1);
    expect(getComponentSystemList).toHaveBeenCalledTimes(1);
    expect(getESBSDKList).toHaveBeenCalledTimes(1);

    // 路由参数切回 gateway 应同步展示网关区域
    await page.router.push('/api-docs/gateway');
    await flushPromises();
    expect(page.wrapper.find('.content-of-apigw').exists()).toBe(true);
    expect(page.wrapper.find('.content-of-component').exists()).toBe(false);
  });
});
