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

import { createPinia } from 'pinia';
import { type RouteRecordRaw, createMemoryHistory, createRouter } from 'vue-router';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  getDocsGatewayDetail,
  getDocsResourceDoc,
  getDocsResourceList,
  getDocsStageList,
} from '@/services/source/docs/gateway';
import {
  getComponentSystemDetail,
  getComponentSystemList,
  getESBSDKDetail,
  getSystemAPIList,
  getSystemComponentDoc,
} from '@/services/source/docs/esb';
import type {
  IDocsGatewaysReadResponse,
  IDocsGatewaysResourcesDocReadResponse,
  IDocsGatewaysResourcesListResponse,
  IDocsGatewaysStagesListResponse,
} from '@/services/types/docs/gateway';
import type {
  IDocsEsbBoardsSdksLatestReadResponse,
  IDocsEsbBoardsSystemsComponentsDocReadResponse,
  IDocsEsbBoardsSystemsComponentsListResponse,
  IDocsEsbBoardsSystemsListResponse,
  IDocsEsbBoardsSystemsReadResponse,
} from '@/services/types/docs/esb';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import getAPIDocsRoutes from '../../route';
import ApiDocDetail from '../Index.vue';

vi.mock('@/services/source/docs/gateway', () => ({
  applyDocsResourcePermission: vi.fn(),
  getDocsGatewayDetail: vi.fn(),
  getDocsResourceDoc: vi.fn(),
  getDocsResourceList: vi.fn(),
  getDocsStageList: vi.fn(),
}));

vi.mock('@/services/source/docs/esb', () => ({
  getComponentSystemDetail: vi.fn(),
  getComponentSystemList: vi.fn(),
  getESBSDKDetail: vi.fn(),
  getSystemAPIList: vi.fn(),
  getSystemComponentDoc: vi.fn(),
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({ t: (key: string) => key }),
}));

vi.mock('@/components/apply-permission-dialog/Index.vue', () => ({
  default: { template: '<div data-test="apply-permission-dialog" />' },
}));

vi.mock('../../components/DocDetailSideContent.vue', () => ({
  default: { template: '<div data-test="doc-detail-side-content" />' },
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

const createGatewayDetail = (
  name = 'demo-gw',
  overrides: Partial<IDocsGatewaysReadResponse> = {},
): IDocsGatewaysReadResponse => ({
  id: 1,
  name,
  display_name: `展示名-${name}`,
  description: '示例网关',
  tenant_mode: null,
  tenant_id: null,
  maintainers: ['admin'],
  doc_maintainers: {
    type: 'user',
    contacts: ['admin'],
    service_account: {
      name: '',
      link: '',
    },
  },
  is_official: false,
  is_plugin_gateway: false,
  is_deprecated: false,
  deprecated_note: '',
  oauth2_app_enabled: false,
  api_url: null,
  sdks: [],
  ...overrides,
});

const createStage = (id: number, name: string): IDocsGatewaysStagesListResponse => ({
  id,
  name,
  description: null,
});

const createGatewayResource = (
  id: number,
  name: string,
  method = 'GET',
  path = `/${name}`,
  overrides: Partial<IDocsGatewaysResourcesListResponse> = {},
): IDocsGatewaysResourcesListResponse => ({
  id,
  name,
  description: `desc-${name}`,
  method,
  path,
  verified_user_required: false,
  verified_app_required: true,
  resource_perm_required: true,
  oauth2_public_client_enabled: false,
  oauth2_personal_client_enabled: false,
  allow_apply_permission: true,
  labels: [],
  is_deprecated: false,
  deprecated_note: '',
  ...overrides,
});

const createGatewayDoc = ({
  method,
  resourceUrl,
  heading,
  body,
  auth = '认证说明',
  updatedTime = '2026-12-11 10:00:00',
}: {
  method: string
  resourceUrl: string
  heading: string
  body: string
  auth?: string
  updatedTime?: string
}): IDocsGatewaysResourcesDocReadResponse => ({
  type: 'markdown',
  content: '',
  updated_time: updatedTime,
  is_deprecated: false,
  deprecated_note: '',
  method,
  resource_url: resourceUrl,
  auth_content: auth,
  body_content: `### ${heading}\n\n${body}`,
});

const createComponentSystemDetail = (name: string): IDocsEsbBoardsSystemsReadResponse => ({
  name,
  description: `系统-${name}`,
  comment: null,
  maintainers: ['admin'],
});

const createComponentApi = (id: number, name: string): IDocsEsbBoardsSystemsComponentsListResponse => ({
  id,
  name,
  description: `组件说明-${name}`,
  verified_app_required: true,
  verified_user_required: false,
  component_permission_required: true,
});

const createComponentDoc = (heading: string, body: string): IDocsEsbBoardsSystemsComponentsDocReadResponse => ({
  type: 'markdown',
  content: `### ${heading}\n\n${body}`,
  updated_time: '2026-12-11 12:00:00',
});

const createEsbSdk = (): IDocsEsbBoardsSdksLatestReadResponse => ({
  board_label: '默认',
  sdk_name: 'esb-sdk',
  sdk_description: '',
  sdk_version_number: '1.0.0',
  sdk_download_url: '',
  sdk_install_command: '',
});

const createBoardSystems = (): IDocsEsbBoardsSystemsListResponse[] => ([{
  board: 'default',
  board_label: '默认',
  categories: [{
    id: 'cat-1',
    name: '配置平台',
    systems: [
      {
        name: 'CC',
        description: '配置平台',
      },
      {
        name: 'JOB',
        description: '作业平台',
      },
    ],
  }],
}]);

interface IMountApiDocDetailOptions {
  enableEsbApiDoc?: boolean
  isTenantMode?: boolean
}

const mountApiDocDetail = async (
  initialLocation: Parameters<ReturnType<typeof createRouter>['push']>[0],
  options: IMountApiDocDetailOptions = {},
) => {
  const pinia = createPinia();
  const envStore = useEnv(pinia);
  envStore.env.BK_API_RESOURCE_URL_TMPL = 'https://fallback.example.com/{api_name}/{stage_name}/{resource_path}';
  const featureFlagStore = useFeatureFlag(pinia);
  featureFlagStore.flags.MENU_ITEM_ESB_API_DOC = options.enableEsbApiDoc ?? false;
  featureFlagStore.flags.ENABLE_MULTI_TENANT_MODE = options.isTenantMode ?? false;

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/',
        children: getAPIDocsRoutes().map((record): RouteRecordRaw => {
          // 列表页仅作为离开详情路由的目标占位，避免测试中动态加载无关重组件树
          if (record.name === 'ApiDocs') {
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

  const wrapper = mount(ApiDocDetail, {
    global: {
      plugins: [pinia, router],
      directives: {
        'bk-xss-html': (el: HTMLElement, { value }) => {
          el.textContent = String(value ?? '');
        },
        'bk-tooltips': {},
        'bkloading': (el: HTMLElement, { value }) => {
          el.dataset.loading = String(Boolean((value as { loading?: boolean } | undefined)?.loading));
        },
      },
      stubs: {
        AgCopyButton: { template: '<button type="button" />' },
        AgIcon: { template: '<span />' },
        AgTableEmpty: { template: '<div data-test="empty-state">empty</div>' },
        BkAlert: true,
        BkButton: { template: '<button type="button"><slot /></button>' },
        BkCollapse: { template: '<div><slot /></div>' },
        BkCollapsePanel: { template: '<div><slot name="header" /><slot name="content" /></div>' },
        BkDivider: true,
        BkDropdown: { template: '<div><slot /><slot name="content" /></div>' },
        BkDropdownItem: {
          emits: ['click'],
          template: '<button type="button" class="system-dropdown-item" @click="$emit(\'click\')"><slot /></button>',
        },
        BkDropdownMenu: { template: '<div><slot /></div>' },
        BkInput: true,
        BkOption: {
          props: ['value', 'label'],
          template: '<option :value="value">{{ label }}</option>',
        },
        BkResizeLayout: {
          template: '<div><div class="aside"><slot name="aside" /></div><div class="main"><slot name="main" /></div></div>',
        },
        BkSelect: {
          props: ['modelValue', 'prefix'],
          emits: ['update:modelValue', 'change'],
          template: `
            <select
              data-test="stage-select"
              :value="modelValue"
              @change="($event) => {
                const value = $event.target.value;
                $emit('update:modelValue', value);
                $emit('change', value);
              }"
            >
              <slot />
            </select>
          `,
        },
        BkPopover: {
          template: '<span data-test="bk-popover"><slot /><span data-test="bk-popover-content"><slot name="content" /></span></span>',
        },
        BkSideslider: { template: '<div><slot /></div>' },
        BkTag: {
          props: ['theme', 'size'],
          template: '<span data-test="bk-tag" :data-theme="theme" :data-size="size"><slot /></span>',
        },
      },
    },
  });

  await flushPromises();

  return {
    wrapper,
    router,
    featureFlagStore,
    getMainContent: () => wrapper.find('.content-wrap'),
    getBasicCells: () => wrapper.findAll('.res-basics .basic-cell').map((item) => {
      const clone = item.element.cloneNode(true) as HTMLElement;
      clone.querySelectorAll('[aria-hidden="true"], [data-test="bk-popover-content"]').forEach(node => node.remove());
      return (clone.textContent || '').replace(/\s+/g, ' ').trim();
    }),
    getBasicTags: () => wrapper.findAll('.res-basics [data-test="bk-tag"]')
      .filter(item => !item.element.closest('[aria-hidden="true"]') && !item.element.closest('[data-test="bk-popover-content"]'))
      .map(item => ({
        text: item.text().trim(),
        theme: item.attributes('data-theme'),
        size: item.attributes('data-size'),
      })),
    isDocLoading: () => wrapper.find('.main-content-wrap').attributes('data-loading') === 'true',
    getMethodText: () => wrapper.find('.method-badge').text().trim(),
    getResourceUrlText: () => wrapper.find('.url-text').text().trim(),
    getMarkdownText: () => wrapper.find('#resMarkdown').exists() ? wrapper.find('#resMarkdown').text() : '',
    getNavItems: () => wrapper.findAll('.ag-component-nav .nav').map(item => item.text().trim()),
    getResourceItems: () => wrapper.findAll('.resource-item'),
    clickResource: async (name: string) => {
      const target = wrapper.findAll('.resource-item').find(item => item.find('.res-item-name').text().includes(name));
      if (!target) {
        throw new Error(`未找到资源项: ${name}`);
      }
      await target.trigger('click');
      await flushPromises();
    },
    selectStage: async (stageName: string) => {
      await wrapper.get('[data-test="stage-select"]').setValue(stageName);
      await flushPromises();
    },
  };
};

describe('ApiDocDetail 路由切换与请求竞态控制', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getDocsGatewayDetail).mockResolvedValue(createGatewayDetail('demo-gw'));
    vi.mocked(getDocsStageList).mockResolvedValue([
      createStage(1, 'prod'),
      createStage(2, 'test'),
      createStage(3, 'staging'),
    ]);
  });

  it('URL 已带 stage 时同环境切换资源应复用现有列表且仅请求一次当前资源文档', async () => {
    const prodResources = [
      createGatewayResource(1, 'get_user', 'GET', '/users'),
      createGatewayResource(2, 'create_user', 'POST', '/users'),
    ];
    vi.mocked(getDocsResourceList).mockResolvedValue(prodResources);
    vi.mocked(getDocsResourceDoc).mockImplementation(async (_gw, resourceName, query) => {
      if (resourceName === 'get_user') {
        return createGatewayDoc({
          method: 'GET',
          resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/users`,
          heading: '查询用户参数',
          body: 'get_user 正文',
        });
      }
      return createGatewayDoc({
        method: 'POST',
        resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/users/create`,
        heading: '创建用户参数',
        body: 'create_user 正文',
      });
    });

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');

    expect(getDocsStageList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceDoc).toHaveBeenCalledTimes(1);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/users');
    expect(page.getMarkdownText()).toContain('get_user 正文');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', '查询用户参数']);
    expect(page.isDocLoading()).toBe(false);

    vi.mocked(getDocsResourceList).mockClear();
    vi.mocked(getDocsResourceDoc).mockClear();

    // 在同一 prod 环境下切换到另一资源
    await page.clickResource('create_user');

    expect(page.router.currentRoute.value.query).toEqual({
      stage: 'prod',
      apiName: 'create_user',
    });
    expect(getDocsResourceList).not.toHaveBeenCalled();
    expect(getDocsResourceDoc).toHaveBeenCalledTimes(1);
    expect(getDocsResourceDoc).toHaveBeenCalledWith('demo-gw', 'create_user', { stage_name: 'prod' });
    expect(page.getMethodText()).toBe('POST');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/users/create');
    expect(page.getMarkdownText()).toContain('create_user 正文');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', '创建用户参数']);
    expect(page.isDocLoading()).toBe(false);

    // 重复点击当前已选中资源不应触发多余请求
    vi.mocked(getDocsResourceDoc).mockClear();
    await page.clickResource('create_user');
    expect(getDocsResourceList).not.toHaveBeenCalled();
    expect(getDocsResourceDoc).not.toHaveBeenCalled();
  });

  it('切换环境时应刷新资源列表并仅请求一次目标环境下的选中文档', async () => {
    const prodResources = [
      createGatewayResource(1, 'get_user', 'GET', '/users'),
      createGatewayResource(2, 'create_user', 'POST', '/users'),
    ];
    const testResources = [
      createGatewayResource(11, 'get_user', 'GET', '/v2/users'),
      createGatewayResource(12, 'create_user', 'PUT', '/v2/users'),
    ];
    vi.mocked(getDocsResourceList).mockImplementation(async (_gw, query) => {
      return query.stage_name === 'test' ? testResources : prodResources;
    });
    vi.mocked(getDocsResourceDoc).mockImplementation(async (_gw, resourceName, query) => createGatewayDoc({
      method: query.stage_name === 'test' ? 'PUT' : 'POST',
      resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/${resourceName}`,
      heading: `${query.stage_name}-${resourceName} 章节`,
      body: `${query.stage_name}-${resourceName} 正文`,
    }));

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod&apiName=create_user');
    expect(getDocsResourceList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceDoc).toHaveBeenCalledTimes(1);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/create_user');

    vi.mocked(getDocsResourceList).mockClear();
    vi.mocked(getDocsResourceDoc).mockClear();

    // 切换到 test 环境
    await page.selectStage('test');

    expect(page.router.currentRoute.value.query).toEqual({
      stage: 'test',
      apiName: 'create_user',
    });
    expect(getDocsResourceList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceList).toHaveBeenCalledWith('demo-gw', {
      limit: 10000,
      offset: 0,
      stage_name: 'test',
    });
    expect(getDocsResourceDoc).toHaveBeenCalledTimes(1);
    expect(getDocsResourceDoc).toHaveBeenCalledWith('demo-gw', 'create_user', { stage_name: 'test' });
    expect(page.getMethodText()).toBe('PUT');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/test/create_user');
    expect(page.getMarkdownText()).toContain('test-create_user 正文');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', 'test-create_user 章节']);
    expect(page.isDocLoading()).toBe(false);
  });

  it('文档响应乱序时旧资源的慢响应不得覆盖当前正文、调用地址、目录与加载状态', async () => {
    const prodResources = [
      createGatewayResource(1, 'res_init', 'GET', '/init'),
      createGatewayResource(2, 'res_slow', 'GET', '/slow'),
      createGatewayResource(3, 'res_fast', 'DELETE', '/fast'),
    ];
    const slowDocDeferred = createDeferred<IDocsGatewaysResourcesDocReadResponse>();
    const fastDocDeferred = createDeferred<IDocsGatewaysResourcesDocReadResponse>();

    vi.mocked(getDocsResourceList).mockResolvedValue(prodResources);
    vi.mocked(getDocsResourceDoc).mockImplementation((_gw, resourceName) => {
      if (resourceName === 'res_slow') {
        return slowDocDeferred.promise;
      }
      if (resourceName === 'res_fast') {
        return fastDocDeferred.promise;
      }
      return Promise.resolve(createGatewayDoc({
        method: 'GET',
        resourceUrl: 'https://api.example.com/demo-gw/prod/init',
        heading: '初始章节',
        body: 'init 正文',
      }));
    });

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/init');
    expect(page.isDocLoading()).toBe(false);

    // 先点慢资源，此时请求在途
    await page.clickResource('res_slow');
    expect(page.isDocLoading()).toBe(true);
    // 切换资源后不应继续残留旧资源的调用地址或正文
    expect(page.getResourceUrlText()).toBe('https://fallback.example.com/demo-gw/prod/slow');
    expect(page.getMarkdownText()).toBe('');
    expect(page.getNavItems()).toEqual([]);

    // 紧接着点快资源
    await page.clickResource('res_fast');
    expect(page.isDocLoading()).toBe(true);
    expect(page.getResourceUrlText()).toBe('https://fallback.example.com/demo-gw/prod/fast');

    // 快资源先返回
    fastDocDeferred.resolve(createGatewayDoc({
      method: 'DELETE',
      resourceUrl: 'https://api.example.com/demo-gw/prod/fast-real',
      heading: '快资源章节',
      body: 'fast 正文内容',
      updatedTime: '2026-12-11 11:11:11',
    }));
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.getMethodText()).toBe('DELETE');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/fast-real');
    expect(page.getMarkdownText()).toContain('fast 正文内容');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', '快资源章节']);

    // 随后慢资源晚到：应被完全丢弃
    slowDocDeferred.resolve(createGatewayDoc({
      method: 'GET',
      resourceUrl: 'https://api.example.com/demo-gw/prod/slow-stale',
      heading: '旧资源章节',
      body: 'slow 旧正文',
      updatedTime: '2026-01-01 00:00:00',
    }));
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.getMethodText()).toBe('DELETE');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/fast-real');
    expect(page.getMarkdownText()).toContain('fast 正文内容');
    expect(page.getMarkdownText()).not.toContain('slow 旧正文');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', '快资源章节']);
  });

  it('旧文档请求早于新文档结束或报错时不得提前关闭当前加载状态', async () => {
    const prodResources = [
      createGatewayResource(1, 'res_init', 'GET', '/init'),
      createGatewayResource(2, 'res_old', 'GET', '/old'),
      createGatewayResource(3, 'res_new', 'POST', '/new'),
    ];
    const oldDocDeferred = createDeferred<IDocsGatewaysResourcesDocReadResponse>();
    const newDocDeferred = createDeferred<IDocsGatewaysResourcesDocReadResponse>();

    vi.mocked(getDocsResourceList).mockResolvedValue(prodResources);
    vi.mocked(getDocsResourceDoc).mockImplementation((_gw, resourceName) => {
      if (resourceName === 'res_old') {
        return oldDocDeferred.promise;
      }
      if (resourceName === 'res_new') {
        return newDocDeferred.promise;
      }
      return Promise.resolve(createGatewayDoc({
        method: 'GET',
        resourceUrl: 'https://api.example.com/demo-gw/prod/init',
        heading: '初始',
        body: 'init',
      }));
    });

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');

    await page.clickResource('res_old');
    await page.clickResource('res_new');
    expect(page.isDocLoading()).toBe(true);

    // 旧请求先结束：不应关闭新请求的 loading，也不应写入旧内容
    oldDocDeferred.resolve(createGatewayDoc({
      method: 'GET',
      resourceUrl: 'https://api.example.com/demo-gw/prod/old-real',
      heading: '旧章节',
      body: 'old 正文',
    }));
    await flushPromises();

    expect(page.isDocLoading()).toBe(true);
    expect(page.getMarkdownText()).toBe('');
    expect(page.getNavItems()).toEqual([]);

    // 新请求返回后才结束 loading 并展示新内容
    newDocDeferred.resolve(createGatewayDoc({
      method: 'POST',
      resourceUrl: 'https://api.example.com/demo-gw/prod/new-real',
      heading: '新章节',
      body: 'new 正文',
    }));
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/new-real');
    expect(page.getMarkdownText()).toContain('new 正文');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', '新章节']);

    // 再验证旧请求早于新请求报错时同样不得提前关闭 loading
    const rejectOldDeferred = createDeferred<IDocsGatewaysResourcesDocReadResponse>();
    const resolveLatestDeferred = createDeferred<IDocsGatewaysResourcesDocReadResponse>();
    vi.mocked(getDocsResourceDoc).mockImplementation((_gw, resourceName) => {
      if (resourceName === 'res_old') {
        return rejectOldDeferred.promise;
      }
      return resolveLatestDeferred.promise;
    });

    await page.clickResource('res_old');
    await page.clickResource('res_init');
    expect(page.isDocLoading()).toBe(true);

    rejectOldDeferred.reject(new Error('stale request failed'));
    await flushPromises();
    expect(page.isDocLoading()).toBe(true);

    resolveLatestDeferred.resolve(createGatewayDoc({
      method: 'GET',
      resourceUrl: 'https://api.example.com/demo-gw/prod/init-latest',
      heading: '最新章节',
      body: 'init 最新正文',
    }));
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/init-latest');
    expect(page.getMarkdownText()).toContain('init 最新正文');
  });

  it('连续切换环境且资源列表乱序返回时旧环境列表与文档不得覆盖当前环境', async () => {
    const prodResources = [createGatewayResource(1, 'prod_api', 'GET', '/prod')];
    const testResources = [createGatewayResource(2, 'test_api', 'POST', '/test')];
    const stagingResources = [createGatewayResource(3, 'staging_api', 'PATCH', '/staging')];

    const testListDeferred = createDeferred<IDocsGatewaysResourcesListResponse[]>();
    const stagingListDeferred = createDeferred<IDocsGatewaysResourcesListResponse[]>();

    vi.mocked(getDocsResourceList).mockImplementation((_gw, query) => {
      if (query.stage_name === 'test') {
        return testListDeferred.promise;
      }
      if (query.stage_name === 'staging') {
        return stagingListDeferred.promise;
      }
      return Promise.resolve(prodResources);
    });
    vi.mocked(getDocsResourceDoc).mockImplementation(async (_gw, resourceName, query) => createGatewayDoc({
      method: query.stage_name === 'staging' ? 'PATCH' : 'GET',
      resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/${resourceName}`,
      heading: `${query.stage_name} 章节`,
      body: `${query.stage_name} 正文`,
    }));

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/prod_api');

    // 先切到 test（慢列表），列表返回前不应向详情组件暴露旧资源与新环境的混合方法/调用地址，也不闪现空态
    await page.selectStage('test');
    expect(page.isDocLoading()).toBe(true);
    expect(page.getMainContent().exists()).toBe(false);
    expect(page.wrapper.find('[data-test="empty-state"]').exists()).toBe(false);

    // 再立刻切到 staging（快列表），同样保持加载态且不渲染混合值
    await page.selectStage('staging');
    expect(page.isDocLoading()).toBe(true);
    expect(page.getMainContent().exists()).toBe(false);
    expect(page.wrapper.find('[data-test="empty-state"]').exists()).toBe(false);

    // staging 列表先返回
    stagingListDeferred.resolve(stagingResources);
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.getResourceItems().map(item => item.find('.res-item-name').text())).toEqual(['staging_api']);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/staging/staging_api');
    expect(page.getMarkdownText()).toContain('staging 正文');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', 'staging 章节']);

    // 随后 test 慢列表晚到：应被忽略，不得覆盖列表或再发 test 文档请求
    vi.mocked(getDocsResourceDoc).mockClear();
    testListDeferred.resolve(testResources);
    await flushPromises();

    expect(getDocsResourceDoc).not.toHaveBeenCalled();
    expect(page.getResourceItems().map(item => item.find('.res-item-name').text())).toEqual(['staging_api']);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/staging/staging_api');
    expect(page.getMarkdownText()).toContain('staging 正文');
    expect(page.isDocLoading()).toBe(false);
  });

  it('文档请求失败时应清空旧文档内容并结束加载状态，切换至不含当前资源的环境时应展示空状态', async () => {
    const prodResources = [
      createGatewayResource(1, 'res_ok', 'GET', '/ok'),
      createGatewayResource(2, 'res_fail', 'POST', '/fail'),
    ];
    const testResources = [
      createGatewayResource(3, 'test_only', 'GET', '/test-only'),
    ];

    vi.mocked(getDocsResourceList).mockImplementation(async (_gw, query) => {
      return query.stage_name === 'test' ? testResources : prodResources;
    });
    vi.mocked(getDocsResourceDoc).mockImplementation(async (_gw, resourceName, query) => {
      if (resourceName === 'res_fail') {
        throw new Error('network error');
      }
      return createGatewayDoc({
        method: 'GET',
        resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/${resourceName}`,
        heading: '正常章节',
        body: '正常正文',
      });
    });

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');
    expect(page.getMarkdownText()).toContain('正常正文');

    // 切换到文档报错的资源
    await page.clickResource('res_fail');
    expect(page.isDocLoading()).toBe(false);
    expect(page.getMarkdownText()).toBe('');
    expect(page.getNavItems()).toEqual([]);
    expect(page.getResourceUrlText()).toBe('https://fallback.example.com/demo-gw/prod/fail');

    // 再切到不包含 res_fail 的 test 环境，应清空旧选中并展示空态且不发文档请求
    vi.mocked(getDocsResourceDoc).mockClear();
    await page.selectStage('test');
    expect(getDocsResourceDoc).not.toHaveBeenCalled();
    expect(page.getMainContent().exists()).toBe(false);
    expect(page.wrapper.find('[data-test="empty-state"]').exists()).toBe(true);
  });

  it('切环境后旧环境的慢文档响应晚到时不得覆盖新环境正文、调用地址与加载状态', async () => {
    const prodResources = [
      createGatewayResource(1, 'get_user', 'GET', '/users'),
      createGatewayResource(2, 'create_user', 'POST', '/users'),
    ];
    const testResources = [
      createGatewayResource(11, 'create_user', 'PUT', '/v2/users'),
    ];
    const prodSlowDoc = createDeferred<IDocsGatewaysResourcesDocReadResponse>();

    vi.mocked(getDocsResourceList).mockImplementation(async (_gw, query) => {
      return query.stage_name === 'test' ? testResources : prodResources;
    });
    vi.mocked(getDocsResourceDoc).mockImplementation((_gw, resourceName, query) => {
      if (query.stage_name === 'prod' && resourceName === 'create_user') {
        return prodSlowDoc.promise;
      }
      return Promise.resolve(createGatewayDoc({
        method: query.stage_name === 'test' ? 'PUT' : 'GET',
        resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/${resourceName}`,
        heading: `${query.stage_name}-${resourceName} 章节`,
        body: `${query.stage_name}-${resourceName} 正文`,
      }));
    });

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');
    // 在 prod 点选慢资源，文档请求挂起
    await page.clickResource('create_user');
    expect(page.isDocLoading()).toBe(true);

    // 切换到 test 环境并完成加载
    await page.selectStage('test');
    expect(page.isDocLoading()).toBe(false);
    expect(page.getMethodText()).toBe('PUT');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/test/create_user');
    expect(page.getMarkdownText()).toContain('test-create_user 正文');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', 'test-create_user 章节']);

    // 旧 prod 文档响应晚到：不得覆盖 test 文档
    prodSlowDoc.resolve(createGatewayDoc({
      method: 'POST',
      resourceUrl: 'https://api.example.com/demo-gw/prod/create_user-stale',
      heading: 'prod 过期章节',
      body: 'prod 过期正文',
    }));
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.getMethodText()).toBe('PUT');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/test/create_user');
    expect(page.getMarkdownText()).toContain('test-create_user 正文');
    expect(page.getMarkdownText()).not.toContain('prod 过期正文');
    expect(page.getNavItems()).toEqual(['调用地址', '认证方式', 'test-create_user 章节']);
  });

  it('路由移除 stage 参数时应回退到默认 prod 环境并刷新列表与文档', async () => {
    vi.mocked(getDocsResourceList).mockImplementation(async (_gw, query) => {
      if (query.stage_name === 'test') {
        return [createGatewayResource(10, 'test_api', 'POST', '/test')];
      }
      return [createGatewayResource(1, 'prod_api', 'GET', '/prod')];
    });
    vi.mocked(getDocsResourceDoc).mockImplementation(async (_gw, resourceName, query) => createGatewayDoc({
      method: query.stage_name === 'test' ? 'POST' : 'GET',
      resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/${resourceName}`,
      heading: `${query.stage_name} 标题`,
      body: `${query.stage_name} 内容`,
    }));

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=test');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/test/test_api');

    vi.mocked(getDocsResourceList).mockClear();
    vi.mocked(getDocsResourceDoc).mockClear();

    // 模拟浏览器返回到不带 stage 查询参数的入口
    await page.router.replace({
      name: 'ApiDocDetail',
      params: {
        curTab: 'gateway',
        targetName: 'demo-gw',
      },
      query: {},
    });
    await flushPromises();

    expect(getDocsResourceList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceList).toHaveBeenCalledWith('demo-gw', {
      limit: 10000,
      offset: 0,
      stage_name: 'prod',
    });
    expect(getDocsResourceDoc).toHaveBeenCalledTimes(1);
    expect(getDocsResourceDoc).toHaveBeenCalledWith('demo-gw', 'prod_api', { stage_name: 'prod' });
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/prod_api');
    expect(page.getMarkdownText()).toContain('prod 内容');
  });

  it('网关文档通过 query.apiName 与 params.componentName 入口均可默认选 prod 并正常加载', async () => {
    vi.mocked(getDocsResourceList).mockResolvedValue([
      createGatewayResource(1, 'get_user', 'GET', '/users'),
      createGatewayResource(2, 'update_user', 'PUT', '/users/1'),
    ]);
    vi.mocked(getDocsResourceDoc).mockImplementation(async (_gw, resourceName, query) => createGatewayDoc({
      method: resourceName === 'update_user' ? 'PUT' : 'GET',
      resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/${resourceName}`,
      heading: `${resourceName} 章节`,
      body: `${resourceName} 正文`,
    }));

    // 通过 query.apiName 入口（如 MCP 工具详情跳转）进入，默认选 prod 并加载指定资源
    const queryEntryPage = await mountApiDocDetail('/api-docs/gateway/demo-gw?apiName=update_user');
    expect(getDocsStageList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceList).toHaveBeenCalledWith('demo-gw', {
      limit: 10000,
      offset: 0,
      stage_name: 'prod',
    });
    expect(getDocsResourceDoc).toHaveBeenCalledTimes(1);
    expect(getDocsResourceDoc).toHaveBeenCalledWith('demo-gw', 'update_user', { stage_name: 'prod' });
    expect(queryEntryPage.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/update_user');
    queryEntryPage.wrapper.unmount();

    vi.mocked(getDocsStageList).mockClear();
    vi.mocked(getDocsResourceList).mockClear();
    vi.mocked(getDocsResourceDoc).mockClear();

    const page = await mountApiDocDetail({
      name: 'ApiDocDetail',
      params: {
        curTab: 'gateway',
        targetName: 'demo-gw',
        componentName: 'update_user',
      },
    });

    expect(getDocsStageList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceList).toHaveBeenCalledTimes(1);
    expect(getDocsResourceList).toHaveBeenCalledWith('demo-gw', {
      limit: 10000,
      offset: 0,
      stage_name: 'prod',
    });
    expect(getDocsResourceDoc).toHaveBeenCalledTimes(1);
    expect(getDocsResourceDoc).toHaveBeenCalledWith('demo-gw', 'update_user', { stage_name: 'prod' });
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/update_user');

    // 在该入口下切换到另一资源，同样复用列表且仅发一次文档请求
    vi.mocked(getDocsResourceList).mockClear();
    vi.mocked(getDocsResourceDoc).mockClear();
    await page.clickResource('get_user');
    expect(getDocsResourceList).not.toHaveBeenCalled();
    expect(getDocsResourceDoc).toHaveBeenCalledTimes(1);
    expect(getDocsResourceDoc).toHaveBeenCalledWith('demo-gw', 'get_user', { stage_name: 'prod' });
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/get_user');
  });

  it('组件文档列表入口、指定组件入口、同系统切 API 乱序保护与切换组件系统均可正常工作', async () => {
    const slowComponentDoc = createDeferred<IDocsEsbBoardsSystemsComponentsDocReadResponse>();
    const fastComponentDoc = createDeferred<IDocsEsbBoardsSystemsComponentsDocReadResponse>();

    vi.mocked(getComponentSystemDetail).mockImplementation(async (_board, systemName) =>
      createComponentSystemDetail(systemName));
    vi.mocked(getESBSDKDetail).mockResolvedValue(createEsbSdk());
    vi.mocked(getComponentSystemList).mockResolvedValue(createBoardSystems());
    vi.mocked(getSystemAPIList).mockImplementation(async (_board, systemName) => {
      if (systemName === 'JOB') {
        return [createComponentApi(201, 'execute_script')];
      }
      return [
        createComponentApi(101, 'search_host'),
        createComponentApi(102, 'create_host'),
        createComponentApi(103, 'delete_host'),
      ];
    });
    vi.mocked(getSystemComponentDoc).mockImplementation((_board, systemName, apiName) => {
      if (systemName === 'CC' && apiName === 'create_host') {
        return slowComponentDoc.promise;
      }
      if (systemName === 'CC' && apiName === 'delete_host') {
        return fastComponentDoc.promise;
      }
      return Promise.resolve(createComponentDoc(`${systemName}-${apiName} 标题`, `${systemName}-${apiName} 正文`));
    });

    // 从组件文档首页卡片入口进入（不带 componentName，默认加载首个组件 API）
    const defaultEntryPage = await mountApiDocDetail('/api-docs/component/default/CC', { enableEsbApiDoc: true });
    expect(getSystemAPIList).toHaveBeenCalledTimes(1);
    expect(getSystemComponentDoc).toHaveBeenCalledTimes(1);
    expect(getSystemComponentDoc).toHaveBeenCalledWith('default', 'CC', 'search_host');
    expect(defaultEntryPage.getMarkdownText()).toContain('CC-search_host 正文');
    defaultEntryPage.wrapper.unmount();

    vi.mocked(getSystemAPIList).mockClear();
    vi.mocked(getSystemComponentDoc).mockClear();

    // 从组件搜索器入口打开 CC 下的 search_host
    const page = await mountApiDocDetail('/api-docs/component/default/CC/search_host', { enableEsbApiDoc: true });

    expect(getDocsStageList).not.toHaveBeenCalled();
    expect(getDocsResourceList).not.toHaveBeenCalled();
    expect(getSystemAPIList).toHaveBeenCalledTimes(1);
    expect(getSystemComponentDoc).toHaveBeenCalledTimes(1);
    expect(getSystemComponentDoc).toHaveBeenCalledWith('default', 'CC', 'search_host');
    expect(page.getMarkdownText()).toContain('CC-search_host 正文');
    expect(page.getNavItems()).toEqual(['CC-search_host 标题']);
    expect(page.isDocLoading()).toBe(false);

    // 同系统内快速切换 create_host（慢）-> delete_host（快），应复用组件 API 列表且拒绝旧响应覆盖
    vi.mocked(getSystemAPIList).mockClear();
    vi.mocked(getSystemComponentDoc).mockClear();

    await page.clickResource('create_host');
    await page.clickResource('delete_host');

    expect(getSystemAPIList).not.toHaveBeenCalled();
    expect(getSystemComponentDoc).toHaveBeenCalledTimes(2);
    expect(page.isDocLoading()).toBe(true);

    fastComponentDoc.resolve(createComponentDoc('删除主机标题', 'delete_host 最新正文'));
    await flushPromises();
    expect(page.isDocLoading()).toBe(false);
    expect(page.getMarkdownText()).toContain('delete_host 最新正文');
    expect(page.getNavItems()).toEqual(['删除主机标题']);

    slowComponentDoc.resolve(createComponentDoc('新增主机旧标题', 'create_host 旧正文'));
    await flushPromises();
    expect(page.getMarkdownText()).toContain('delete_host 最新正文');
    expect(page.getMarkdownText()).not.toContain('create_host 旧正文');
    expect(page.getNavItems()).toEqual(['删除主机标题']);

    // 通过顶部组件系统下拉切换到 JOB，应清除旧 componentName 并加载 JOB 默认 API 文档
    vi.mocked(getSystemAPIList).mockClear();
    vi.mocked(getSystemComponentDoc).mockClear();
    const jobItem = page.wrapper.findAll('.system-dropdown-item').find(item => item.text().includes('JOB'));
    expect(jobItem).toBeTruthy();
    await jobItem!.trigger('click');
    await flushPromises();

    expect(page.router.currentRoute.value.params.targetName).toBe('JOB');
    expect(page.router.currentRoute.value.params.componentName || '').toBe('');
    expect(getSystemAPIList).toHaveBeenCalledTimes(1);
    expect(getSystemAPIList).toHaveBeenCalledWith('default', 'JOB');
    expect(getSystemComponentDoc).toHaveBeenCalledTimes(1);
    expect(getSystemComponentDoc).toHaveBeenCalledWith('default', 'JOB', 'execute_script');
    expect(page.getMarkdownText()).toContain('JOB-execute_script 正文');
    expect(page.getNavItems()).toEqual(['JOB-execute_script 标题']);
  });

  it('资源列表请求失败时应清空列表与旧文档并结束加载态，且过期列表失败不得影响最新环境', async () => {
    const prodResources = [createGatewayResource(1, 'prod_api', 'GET', '/prod')];
    const stagingResources = [createGatewayResource(2, 'staging_api', 'POST', '/staging')];
    const failingTestList = createDeferred<IDocsGatewaysResourcesListResponse[]>();

    let shouldRejectTest = true;
    vi.mocked(getDocsResourceList).mockImplementation((_gw, query) => {
      if (query.stage_name === 'test') {
        if (shouldRejectTest) {
          return Promise.reject(new Error('list load failed'));
        }
        return failingTestList.promise;
      }
      if (query.stage_name === 'staging') {
        return Promise.resolve(stagingResources);
      }
      return Promise.resolve(prodResources);
    });
    vi.mocked(getDocsResourceDoc).mockImplementation(async (_gw, resourceName, query) => createGatewayDoc({
      method: query.stage_name === 'staging' ? 'POST' : 'GET',
      resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/${resourceName}`,
      heading: `${query.stage_name} 章节`,
      body: `${query.stage_name} 正文`,
    }));

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/prod_api');

    // 切换到列表请求报错的 test 环境：清空列表与旧详情、不发文档请求、结束 loading 并展示空态
    vi.mocked(getDocsResourceDoc).mockClear();
    await page.selectStage('test');
    expect(getDocsResourceDoc).not.toHaveBeenCalled();
    expect(page.isDocLoading()).toBe(false);
    expect(page.getResourceItems()).toHaveLength(0);
    expect(page.getMainContent().exists()).toBe(false);
    expect(page.wrapper.find('[data-test="empty-state"]').exists()).toBe(true);

    // 切回 prod 应能正常重新加载列表与文档
    await page.selectStage('prod');
    expect(page.isDocLoading()).toBe(false);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/prod/prod_api');

    // 再次切到 test（挂起后报错）并迅速切到 staging，过期 test 列表报错不得清空 staging
    shouldRejectTest = false;
    await page.selectStage('test');
    expect(page.isDocLoading()).toBe(true);
    await page.selectStage('staging');
    expect(page.isDocLoading()).toBe(false);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/staging/staging_api');

    failingTestList.reject(new Error('stale list failed'));
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.getResourceItems().map(item => item.find('.res-item-name').text())).toEqual(['staging_api']);
    expect(page.getResourceUrlText()).toBe('https://api.example.com/demo-gw/staging/staging_api');
    expect(page.getMarkdownText()).toContain('staging 正文');
  });

  it('离开详情路由或卸载组件后，在途列表与文档响应晚到时不得回写状态或触发后续请求', async () => {
    const prodResources = [
      createGatewayResource(1, 'prod_api', 'GET', '/prod'),
      createGatewayResource(2, 'slow_api', 'POST', '/slow'),
    ];
    const pendingTestList = createDeferred<IDocsGatewaysResourcesListResponse[]>();
    const pendingDoc = createDeferred<IDocsGatewaysResourcesDocReadResponse>();

    vi.mocked(getDocsResourceList).mockImplementation((_gw, query) => {
      if (query.stage_name === 'test') {
        return pendingTestList.promise;
      }
      return Promise.resolve(prodResources);
    });
    vi.mocked(getDocsResourceDoc).mockImplementation((_gw, resourceName, query) => {
      if (resourceName === 'slow_api') {
        return pendingDoc.promise;
      }
      return Promise.resolve(createGatewayDoc({
        method: 'GET',
        resourceUrl: `https://api.example.com/demo-gw/${query.stage_name}/${resourceName}`,
        heading: `${resourceName} 章节`,
        body: `${resourceName} 正文`,
      }));
    });

    // 场景 1：列表请求在途时离开详情路由，随后列表晚到不得再发文档请求或污染列表
    const leavePage = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');
    await leavePage.selectStage('test');
    expect(leavePage.isDocLoading()).toBe(true);

    vi.mocked(getDocsResourceDoc).mockClear();
    await leavePage.router.push({
      name: 'ApiDocs',
      params: { curTab: 'gateway' },
    });
    await flushPromises();
    expect(leavePage.isDocLoading()).toBe(false);

    pendingTestList.resolve([createGatewayResource(99, 'test_api', 'POST', '/test')]);
    await flushPromises();
    expect(getDocsResourceDoc).not.toHaveBeenCalled();
    expect(leavePage.getResourceItems().map(item => item.find('.res-item-name').text())).toEqual(['prod_api', 'slow_api']);
    leavePage.wrapper.unmount();

    // 场景 2：文档请求在途时卸载组件，随后响应晚到应静默忽略且不抛错
    const unmountPage = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod');
    await unmountPage.clickResource('slow_api');
    expect(unmountPage.isDocLoading()).toBe(true);

    unmountPage.wrapper.unmount();
    pendingDoc.resolve(createGatewayDoc({
      method: 'POST',
      resourceUrl: 'https://api.example.com/demo-gw/prod/slow',
      heading: '卸载后晚到章节',
      body: '卸载后晚到正文',
    }));
    await flushPromises();
  });

  it('V2 认证网关在文档中心按新版本认证展示认证类型、用户认证方式、校验应用权限与网关认证协议', async () => {
    vi.mocked(getDocsGatewayDetail).mockResolvedValue(createGatewayDetail('v2-gw', { oauth2_app_enabled: true }));
    vi.mocked(getDocsResourceList).mockResolvedValue([
      createGatewayResource(1, 'user_all', 'GET', '/user-all', {
        verified_user_required: true,
        verified_app_required: true,
        resource_perm_required: true,
        allow_apply_permission: true,
        oauth2_personal_client_enabled: true,
        oauth2_public_client_enabled: true,
      }),
      createGatewayResource(2, 'user_personal_only', 'GET', '/user-personal', {
        verified_user_required: true,
        verified_app_required: false,
        resource_perm_required: false,
        allow_apply_permission: false,
        oauth2_personal_client_enabled: true,
        oauth2_public_client_enabled: false,
      }),
      createGatewayResource(3, 'app_only_no_perm', 'POST', '/app-only', {
        verified_user_required: false,
        verified_app_required: true,
        resource_perm_required: false,
        allow_apply_permission: false,
      }),
      createGatewayResource(4, 'no_auth', 'GET', '/public', {
        verified_user_required: false,
        verified_app_required: false,
        resource_perm_required: false,
        allow_apply_permission: false,
      }),
    ]);
    vi.mocked(getDocsResourceDoc).mockImplementation(async (_gw, resourceName) => createGatewayDoc({
      method: 'GET',
      resourceUrl: `https://api.example.com/v2-gw/prod/${resourceName}`,
      heading: '描述',
      body: resourceName,
    }));

    const page = await mountApiDocDetail('/api-docs/gateway/v2-gw?stage=prod');

    expect(page.getBasicCells()).toEqual([
      '更新时间： 2026-12-11 10:00:00',
      '认证类型： 用户认证',
      '用户认证方式： 个人令牌公开客户端OAuth2 授权',
      '校验应用权限： 是（允许申请权限）',
    ]);
    expect(page.getBasicTags()).toEqual([
      {
        text: '用户认证',
        theme: 'success',
        size: undefined,
      },
      {
        text: '个人令牌',
        theme: undefined,
        size: undefined,
      },
      {
        text: '公开客户端',
        theme: undefined,
        size: undefined,
      },
      {
        text: 'OAuth2 授权',
        theme: undefined,
        size: undefined,
      },
    ]);

    await page.clickResource('user_personal_only');
    expect(page.getBasicCells()).toEqual([
      '更新时间： 2026-12-11 10:00:00',
      '认证类型： 用户认证',
      '用户认证方式： 个人令牌',
    ]);

    await page.clickResource('app_only_no_perm');
    expect(page.getBasicCells()).toEqual([
      '更新时间： 2026-12-11 10:00:00',
      '认证类型： 应用认证',
      '校验应用权限： 否',
    ]);

    await page.clickResource('no_auth');
    expect(page.getBasicCells()).toEqual([
      '更新时间： 2026-12-11 10:00:00',
      '认证类型： 不认证',
    ]);
  });

  it('用户认证方式单行放不下时应以 +N 形式折叠展示并在气泡中列出隐藏项', async () => {
    const resizeCallbacks: ResizeObserverCallback[] = [];
    const OriginalResizeObserver = globalThis.ResizeObserver;
    class MockResizeObserver {
      callback: ResizeObserverCallback;
      constructor(callback: ResizeObserverCallback) {
        this.callback = callback;
        resizeCallbacks.push(callback);
      }

      observe() {
      }

      unobserve() {
      }

      disconnect() {
      }
    }
    vi.stubGlobal('ResizeObserver', MockResizeObserver);

    try {
      vi.mocked(getDocsGatewayDetail).mockResolvedValue(createGatewayDetail('v2-gw', { oauth2_app_enabled: true }));
      vi.mocked(getDocsResourceList).mockResolvedValue([
        createGatewayResource(1, 'user_all', 'GET', '/user-all', {
          verified_user_required: true,
          verified_app_required: true,
          resource_perm_required: true,
          allow_apply_permission: true,
          oauth2_personal_client_enabled: true,
          oauth2_public_client_enabled: true,
        }),
      ]);
      vi.mocked(getDocsResourceDoc).mockResolvedValue(createGatewayDoc({
        method: 'GET',
        resourceUrl: 'https://api.example.com/v2-gw/prod/user_all',
        heading: '描述',
        body: 'user_all',
      }));

      const page = await mountApiDocDetail('/api-docs/gateway/v2-gw?stage=prod');
      const rootEl = page.wrapper.element as HTMLElement;
      const container = page.wrapper.get('.auth-method-tags').element as HTMLElement;
      const measureTags = Array.from(rootEl.querySelectorAll<HTMLElement>('[data-measure-tag]'));
      const measureMore = rootEl.querySelector<HTMLElement>('[data-measure-more]')!;

      const widths = [68, 80, 96];
      measureTags.forEach((node, index) => {
        vi.spyOn(node, 'getBoundingClientRect').mockReturnValue({ width: widths[index] } as DOMRect);
      });
      vi.spyOn(measureMore, 'getBoundingClientRect').mockReturnValue({ width: 36 } as DOMRect);
      Object.defineProperty(container, 'clientWidth', {
        configurable: true,
        value: 200,
      });

      resizeCallbacks.forEach(cb => cb([], {} as ResizeObserver));
      await flushPromises();

      expect(page.getBasicTags().map(tag => tag.text)).toEqual(['用户认证', '个人令牌', '公开客户端', '+1']);
      expect(page.wrapper.get('[data-test="bk-popover-content"]').text().trim()).toBe('OAuth2 授权');

      // 极窄容器放不下「首项 + +N」时，仅保留 +3 入口，避免裁切隐藏项气泡
      Object.defineProperty(container, 'clientWidth', {
        configurable: true,
        value: 50,
      });
      resizeCallbacks.forEach(cb => cb([], {} as ResizeObserver));
      await flushPromises();

      expect(page.getBasicTags().map(tag => tag.text)).toEqual(['用户认证', '+3']);
      expect(page.wrapper.get('[data-test="bk-popover-content"]').text().trim()).toBe('个人令牌公开客户端OAuth2 授权');
    }
    finally {
      vi.stubGlobal('ResizeObserver', OriginalResizeObserver);
    }
  });

  it('V1 认证网关在文档中心保持展示旧版应用认证与用户认证字段', async () => {
    vi.mocked(getDocsGatewayDetail).mockResolvedValue(createGatewayDetail('v1-gw', { oauth2_app_enabled: false }));
    vi.mocked(getDocsResourceList).mockResolvedValue([
      createGatewayResource(1, 'legacy_api', 'POST', '/legacy', {
        verified_user_required: false,
        verified_app_required: true,
        resource_perm_required: true,
        allow_apply_permission: false,
      }),
    ]);
    vi.mocked(getDocsResourceDoc).mockResolvedValue(createGatewayDoc({
      method: 'POST',
      resourceUrl: 'https://api.example.com/v1-gw/prod/legacy',
      heading: '描述',
      body: 'legacy',
    }));

    const page = await mountApiDocDetail('/api-docs/gateway/v1-gw?stage=prod');
    expect(page.getBasicCells()).toEqual([
      '更新时间： 2026-12-11 10:00:00',
      '应用认证： 是',
      '校验应用权限： 是（只能主动授权）',
      '用户认证： 否',
    ]);
    expect(page.getBasicTags()).toEqual([]);
  });

  it('未启用组件 API 文档或处于多租户模式时，直链访问组件详情应重定向至网关文档列表且不发起任何请求', async () => {
    const disabledPage = await mountApiDocDetail('/api-docs/component/default/CC/search_host', {
      enableEsbApiDoc: false,
      isTenantMode: false,
    });
    expect(disabledPage.router.currentRoute.value.name).toBe('ApiDocs');
    expect(disabledPage.router.currentRoute.value.params.curTab).toBe('gateway');
    expect(getComponentSystemDetail).not.toHaveBeenCalled();
    expect(getComponentSystemList).not.toHaveBeenCalled();
    expect(getESBSDKDetail).not.toHaveBeenCalled();
    expect(getSystemAPIList).not.toHaveBeenCalled();
    expect(getSystemComponentDoc).not.toHaveBeenCalled();
    expect(getDocsGatewayDetail).not.toHaveBeenCalled();
    expect(getDocsStageList).not.toHaveBeenCalled();
    expect(getDocsResourceList).not.toHaveBeenCalled();
    expect(getDocsResourceDoc).not.toHaveBeenCalled();
    disabledPage.wrapper.unmount();

    // 多租户模式下即使 MENU_ITEM_ESB_API_DOC 为 true 也应拦截
    const tenantPage = await mountApiDocDetail('/api-docs/component/default/CC', {
      enableEsbApiDoc: true,
      isTenantMode: true,
    });
    expect(tenantPage.router.currentRoute.value.name).toBe('ApiDocs');
    expect(tenantPage.router.currentRoute.value.params.curTab).toBe('gateway');
    expect(getComponentSystemDetail).not.toHaveBeenCalled();
    expect(getComponentSystemList).not.toHaveBeenCalled();
    expect(getESBSDKDetail).not.toHaveBeenCalled();
    expect(getSystemAPIList).not.toHaveBeenCalled();
    expect(getSystemComponentDoc).not.toHaveBeenCalled();
    expect(getDocsGatewayDetail).not.toHaveBeenCalled();
  });

  it('未启用组件 API 文档时，从网关详情切换至组件详情应取消在途请求、复位加载态并重定向至网关列表', async () => {
    const pendingDoc = createDeferred<IDocsGatewaysResourcesDocReadResponse>();
    vi.mocked(getDocsResourceList).mockResolvedValue([
      createGatewayResource(1, 'prod_api', 'GET', '/prod'),
      createGatewayResource(2, 'slow_api', 'POST', '/slow'),
    ]);
    vi.mocked(getDocsResourceDoc).mockImplementation((_gw, resourceName) => {
      if (resourceName === 'slow_api') {
        return pendingDoc.promise;
      }
      return Promise.resolve(createGatewayDoc({
        method: 'GET',
        resourceUrl: `https://api.example.com/demo-gw/prod/${resourceName}`,
        heading: `${resourceName} 章节`,
        body: `${resourceName} 正文`,
      }));
    });

    const page = await mountApiDocDetail('/api-docs/gateway/demo-gw?stage=prod', {
      enableEsbApiDoc: false,
      isTenantMode: false,
    });
    await page.clickResource('slow_api');
    expect(page.isDocLoading()).toBe(true);

    // 路由参数切换到组件详情：应立即取消旧请求、复位 loading 并跳回网关文档列表
    await page.router.push('/api-docs/component/default/CC');
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.router.currentRoute.value.name).toBe('ApiDocs');
    expect(page.router.currentRoute.value.params.curTab).toBe('gateway');
    expect(getComponentSystemDetail).not.toHaveBeenCalled();
    expect(getComponentSystemList).not.toHaveBeenCalled();
    expect(getESBSDKDetail).not.toHaveBeenCalled();
    expect(getSystemAPIList).not.toHaveBeenCalled();
    expect(getSystemComponentDoc).not.toHaveBeenCalled();

    // 过期网关响应晚到不得污染状态
    pendingDoc.resolve(createGatewayDoc({
      method: 'POST',
      resourceUrl: 'https://api.example.com/demo-gw/prod/slow-stale',
      heading: '过期章节',
      body: '过期正文',
    }));
    await flushPromises();
    expect(page.getMarkdownText()).not.toContain('过期正文');
  });

  it('组件详情页请求在途时开关由 true 异步刷新为 false，应失效在途请求、复位加载态并重定向至网关列表', async () => {
    const pendingApiList = createDeferred<IDocsEsbBoardsSystemsComponentsListResponse[]>();
    vi.mocked(getComponentSystemDetail).mockResolvedValue(createComponentSystemDetail('CC'));
    vi.mocked(getESBSDKDetail).mockResolvedValue(createEsbSdk());
    vi.mocked(getComponentSystemList).mockResolvedValue(createBoardSystems());
    vi.mocked(getSystemAPIList).mockReturnValueOnce(pendingApiList.promise);

    const page = await mountApiDocDetail('/api-docs/component/default/CC', {
      enableEsbApiDoc: true,
      isTenantMode: false,
    });
    expect(page.isDocLoading()).toBe(true);

    // 模拟异步刷新 flags 关闭 ESB 组件文档
    page.featureFlagStore.flags.MENU_ITEM_ESB_API_DOC = false;
    await flushPromises();

    expect(page.isDocLoading()).toBe(false);
    expect(page.router.currentRoute.value.name).toBe('ApiDocs');
    expect(page.router.currentRoute.value.params.curTab).toBe('gateway');

    // 在途组件列表晚到后应被丢弃，不再请求组件文档正文
    pendingApiList.resolve([createComponentApi(101, 'search_host')]);
    await flushPromises();
    expect(getSystemComponentDoc).not.toHaveBeenCalled();
  });
});
