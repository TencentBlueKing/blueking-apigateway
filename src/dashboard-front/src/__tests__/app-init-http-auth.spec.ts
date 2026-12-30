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

/* eslint-disable vue/one-component-per-file -- Integration tests use isolated stub components with real HTTP middleware. */
import { defineComponent, h } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';

// 拦截器与 App.vue 联合用例需动态加载整条模块链路，并行调度下首次导入可能超过默认超时，统一放宽
vi.setConfig({
  testTimeout: 30_000,
  hookTimeout: 60_000,
});

const {
  bkMessageMock,
  configureDisplayNameMock,
  fetchConfigMock,
  getPendingCountMock,
  showLoginModalMock,
} = vi.hoisted(() => ({
  bkMessageMock: vi.fn(),
  configureDisplayNameMock: vi.fn(),
  fetchConfigMock: vi.fn().mockResolvedValue(undefined),
  getPendingCountMock: vi.fn().mockResolvedValue({
    gateways: 0,
    mcp_servers: 0,
    total: 0,
  }),
  showLoginModalMock: vi.fn(),
}));

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    Message: bkMessageMock,
  };
});

vi.mock('@blueking/login-modal', () => ({ showLoginModal: showLoginModalMock }));

vi.mock('@blueking/notice-component', () => ({
  default: defineComponent({
    name: 'NoticeComponentStub',

    setup() {
      return () => h('div', { 'data-testid': 'notice-component' });
    },
  }),
}));

vi.mock('@/layout/app-header/LanguageToggle.vue', () => ({
  default: defineComponent({
    name: 'LanguageToggleStub',

    setup() {
      return () => h('div', { 'data-testid': 'language-toggle' });
    },
  }),
}));

vi.mock('@/layout/app-header/HelpMenu.vue', () => ({
  default: defineComponent({
    name: 'HelpMenuStub',

    props: {
      disabled: {
        type: Boolean,
        default: false,
      },
    },

    setup(props) {
      return () => h('div', {
        'data-testid': 'help-menu',
        'data-disabled': String(props.disabled),
      });
    },
  }),
}));

vi.mock('@/layout/app-header/UserMenu.vue', () => ({
  default: defineComponent({
    name: 'UserMenuStub',

    props: {
      disabled: {
        type: Boolean,
        default: false,
      },
    },

    setup(props) {
      return () => h('div', {
        'data-testid': 'user-menu',
        'data-disabled': String(props.disabled),
      });
    },
  }),
}));

vi.mock('@/hooks/use-bk-user-display-name', () => ({
  useBkUserDisplayName: () => ({
    configure: configureDisplayNameMock,
  }),
}));

vi.mock('@/stores/usePlatformConfig', () => ({
  usePlatformConfig: () => ({
    config: null,
    fetchConfig: fetchConfigMock,
  }),
}));

vi.mock('@/services/source/me/workbench', () => ({
  getPendingCount: getPendingCountMock,
}));

interface IMockHttpResult {
  status: number
  data: unknown
  statusText?: string
}

const DEFAULT_USER_INFO = {
  avatar_url: '',
  chinese_name: '管理员',
  display_name: '管理员',
  tenant_id: 'default',
  time_zone: 'Asia/Shanghai',
  username: 'admin',
};

const DEFAULT_ENV_VARS = {
  BK_DASHBOARD_FE_URL: 'https://apigw.example.com',
  BK_USER_WEB_API_URL: 'https://bk-user.example.com',
  USE_BK_USER_WEB: true,
  EDITION: 'ee',
};

const DEFAULT_FEATURE_FLAGS = {
  ENABLE_BK_NOTICE: false,
  ENABLE_MULTI_TENANT_MODE: true,
  ENABLE_SKILL: true,
};

const UNAUTH_RESPONSE_BODY = {
  error: {
    code: 'UNAUTHENTICATED',
    message: 'please login',
    data: { login_url: 'https://login.example.com/plain' },
  },
};

const BkConfigProviderStub = defineComponent({
  name: 'BkConfigProviderStub',

  setup(_, { slots }) {
    return () => h('div', slots.default?.());
  },
});

const BkNavigationStub = defineComponent({
  name: 'BkNavigationStub',

  setup(_, { slots }) {
    return () => h('div', { class: 'bk-navigation-stub' }, [
      h('div', { class: 'header-slot' }, slots.header?.()),
      h('div', { class: 'default-slot' }, slots.default?.()),
    ]);
  },
});

const BkExceptionStub = defineComponent({
  name: 'BkExceptionStub',

  props: {
    title: {
      type: String,
      default: '',
    },
  },

  setup(props) {
    return () => h('div', { 'data-testid': 'init-error-exception' }, props.title);
  },
});

const BkButtonStub = defineComponent({
  name: 'BkButtonStub',

  props: {
    loading: {
      type: Boolean,
      default: false,
    },
  },

  emits: ['click'],

  setup(props, { slots, emit }) {
    return () => h('button', {
      'data-testid': 'init-retry-btn',
      'data-loading': String(props.loading),
      'onClick': () => emit('click'),
    }, slots.default?.());
  },
});

const BkLoadingStub = defineComponent({
  name: 'BkLoadingStub',

  props: {
    loading: {
      type: Boolean,
      default: false,
    },
  },

  setup(props) {
    return () => h('div', {
      'data-testid': 'init-loading',
      'data-loading': String(props.loading),
    });
  },
});

/**
 * 装配全新独立的 axios、真实 responseMiddleware、Pinia 与路由，
 * 通过自定义 axios adapter 精确控制每个后端接口的 HTTP 状态与响应体。
 */
const setupRealHttpEnv = async (
  handler: (url: string, config: InternalAxiosRequestConfig) => IMockHttpResult,
) => {
  // vi.resetModules() 不会重置外部 axios 实例上已挂载的拦截器；
  // 需先清空再导入 @/services/http，确保 request.ts 将本用例全新的 responseMiddleware 注册上去
  const axiosModule = await import('axios');
  const axios = axiosModule.default;
  const { AxiosError } = axiosModule;
  axios.interceptors.request.clear();
  axios.interceptors.response.clear();

  const [
    { default: http },
    { registerHttpEnvProvider },
    { hasHttpSessionLoggedIn },
    { useEnv },
    { useFeatureFlag },
    { useUserInfo },
    { default: App },
  ] = await Promise.all([
    import('@/services/http'),
    import('@/services/http/lib/env-provider'),
    import('@/services/http/middleware/response'),
    import('@/stores/useEnv'),
    import('@/stores/useFeatureFlag'),
    import('@/stores/useUserInfo'),
    import('@/App.vue'),
  ]);

  axios.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const url = config.url ?? '';
    const result = handler(url, config);
    const response: AxiosResponse = {
      data: result.data,
      status: result.status,
      statusText: result.statusText ?? (result.status >= 400 ? 'Error' : 'OK'),
      headers: { 'content-type': 'application/json' },
      config,
    };

    if (result.status >= 400) {
      throw new AxiosError(
        `Request failed with status code ${result.status}`,
        AxiosError.ERR_BAD_RESPONSE,
        config,
        undefined,
        response,
      );
    }
    return response;
  };

  const pinia = createPinia();
  setActivePinia(pinia);
  registerHttpEnvProvider(() => useEnv().env);

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/create-gateway',
        name: 'CreateGateway',
        component: defineComponent({
          name: 'CreateGatewayViewStub',

          setup() {
            return () => h('div', { 'data-testid': 'view-create-gateway' }, 'create-gateway');
          },
        }),
      },
      {
        path: '/agent/skill-market',
        name: 'SkillMarket',
        component: defineComponent({
          name: 'SkillMarketViewStub',

          setup() {
            return () => h('div', { 'data-testid': 'view-skill-market' }, 'skill-market');
          },
        }),
      },
    ],
  });

  const mountApp = async (initialPath = '/create-gateway') => {
    await router.push(initialPath);
    await router.isReady();
    return mount(App, {
      global: {
        plugins: [pinia, router, i18n],
        stubs: {
          BkConfigProvider: BkConfigProviderStub,
          BkNavigation: BkNavigationStub,
          BkException: BkExceptionStub,
          BkButton: BkButtonStub,
          BkLoading: BkLoadingStub,
        },
      },
    });
  };

  return {
    http,
    hasHttpSessionLoggedIn,
    mountApp,
    useFeatureFlag,
    useUserInfo,
  };
};

describe('App.vue 与真实 HTTP 响应拦截器的 401 登录分支联动', () => {
  const originalLocation = window.location;
  let originalAdapter: unknown;
  let hasCapturedAdapter = false;

  beforeAll(async () => {
    const axiosModule = await import('axios');
    originalAdapter = axiosModule.default.defaults.adapter;
    hasCapturedAdapter = true;
    await setupRealHttpEnv(() => ({
      status: 200,
      data: { data: {} },
    }));
  });

  beforeEach(() => {
    vi.resetModules();
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    bkMessageMock.mockReset();
    showLoginModalMock.mockReset();
    configureDisplayNameMock.mockReset();
    fetchConfigMock.mockReset().mockResolvedValue(undefined);
    getPendingCountMock.mockReset().mockResolvedValue({
      gateways: 0,
      mcp_servers: 0,
      total: 0,
    });
    window.BK_DASHBOARD_URL = 'https://apigw.example.com/backend';

    Object.defineProperty(window, 'location', {
      configurable: true,
      writable: true,
      value: {
        href: 'https://apigw.example.com/create-gateway',
        origin: 'https://apigw.example.com',
      },
    });
  });

  afterEach(async () => {
    if (hasCapturedAdapter) {
      const axiosModule = await import('axios');
      axiosModule.default.defaults.adapter = originalAdapter as typeof axiosModule.default.defaults.adapter;
      axiosModule.default.interceptors.request.clear();
      axiosModule.default.interceptors.response.clear();
    }
    vi.restoreAllMocks();
    Object.defineProperty(window, 'location', {
      configurable: true,
      writable: true,
      value: originalLocation,
    });
  });

  it('首次未登录遇 userinfo 401：拦截器执行整页登录跳转，App 保持不闪烁报错页且不挂载业务页', async () => {
    const { hasHttpSessionLoggedIn, mountApp } = await setupRealHttpEnv((url) => {
      if (url === '/accounts/userinfo/') {
        return {
          status: 401,
          data: UNAUTH_RESPONSE_BODY,
        };
      }
      return {
        status: 200,
        data: { data: {} },
      };
    });

    const wrapper = await mountApp('/create-gateway');
    await flushPromises();

    expect(hasHttpSessionLoggedIn()).toBe(false);
    expect(showLoginModalMock).not.toHaveBeenCalled();
    expect(window.location.href).toBe(
      'https://login.example.com/plain/?is_from_logout=1&c_url=https%3A%2F%2Fapigw.example.com%2Fcreate-gateway',
    );
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);

    wrapper.unmount();
  });

  it('免鉴权接口（/ping/）先成功不标记登录态，随后 userinfo 401 仍走整页跳转且不闪烁报错页', async () => {
    const { http, hasHttpSessionLoggedIn, mountApp } = await setupRealHttpEnv((url) => {
      if (url === '/ping/') {
        return {
          status: 200,
          data: { data: 'pong' },
        };
      }
      if (url === '/accounts/userinfo/') {
        return {
          status: 401,
          data: UNAUTH_RESPONSE_BODY,
        };
      }
      return {
        status: 200,
        data: { data: {} },
      };
    });

    await http.get('/ping/');
    expect(hasHttpSessionLoggedIn()).toBe(false);

    const wrapper = await mountApp('/create-gateway');
    await flushPromises();

    expect(showLoginModalMock).not.toHaveBeenCalled();
    expect(window.location.href).toBe(
      'https://login.example.com/plain/?is_from_logout=1&c_url=https%3A%2F%2Fapigw.example.com%2Fcreate-gateway',
    );
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);

    wrapper.unmount();
  });

  it('前置路由守卫拉取 feature-flags 先成功标记 HTTP 登录态后，userinfo 返 401 弹小窗且 App 切入错误页供登录后重试恢复', async () => {
    let userInfoCallCount = 0;
    const {
      hasHttpSessionLoggedIn,
      mountApp,
      useFeatureFlag,
      useUserInfo,
    } = await setupRealHttpEnv((url) => {
      if (url === '/settings/feature-flags/') {
        return {
          status: 200,
          data: { data: DEFAULT_FEATURE_FLAGS },
        };
      }
      if (url === '/accounts/userinfo/') {
        userInfoCallCount += 1;
        if (userInfoCallCount === 1) {
          return {
            status: 401,
            data: UNAUTH_RESPONSE_BODY,
          };
        }
        return {
          status: 200,
          data: { data: DEFAULT_USER_INFO },
        };
      }
      if (url === '/settings/env-vars/') {
        return {
          status: 200,
          data: { data: DEFAULT_ENV_VARS },
        };
      }
      return {
        status: 200,
        data: { data: {} },
      };
    });

    // 模拟 feature-flag-guard 在 App 挂载前先成功请求 /settings/feature-flags/
    await useFeatureFlag().ensureLoaded();
    expect(hasHttpSessionLoggedIn()).toBe(true);
    expect(useUserInfo().info.username).toBe('');

    const initialHref = window.location.href;
    const wrapper = await mountApp('/agent/skill-market');
    await flushPromises();

    // 拦截器走登录小窗而非整页跳转，且 App 必须展示错误页与重试按钮，避免停留在初始化 loading
    expect(showLoginModalMock).toHaveBeenCalledTimes(1);
    expect(window.location.href).toBe(initialHref);
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="view-skill-market"]').exists()).toBe(false);

    // 模拟小窗登录完成后点击重试，恢复挂载目标业务页
    await wrapper.find('[data-testid="init-retry-btn"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-skill-market"]').exists()).toBe(true);

    wrapper.unmount();
  });

  it('userinfo 成功后 env-vars 返 401：拦截器弹小窗且 App 切入错误页，小窗登录后点重试恢复', async () => {
    let envVarsCallCount = 0;
    const { hasHttpSessionLoggedIn, mountApp } = await setupRealHttpEnv((url) => {
      if (url === '/accounts/userinfo/') {
        return {
          status: 200,
          data: { data: DEFAULT_USER_INFO },
        };
      }
      if (url === '/settings/env-vars/') {
        envVarsCallCount += 1;
        if (envVarsCallCount === 1) {
          return {
            status: 401,
            data: UNAUTH_RESPONSE_BODY,
          };
        }
        return {
          status: 200,
          data: { data: DEFAULT_ENV_VARS },
        };
      }
      if (url === '/settings/feature-flags/') {
        return {
          status: 200,
          data: { data: DEFAULT_FEATURE_FLAGS },
        };
      }
      return {
        status: 200,
        data: { data: {} },
      };
    });

    const initialHref = window.location.href;
    const wrapper = await mountApp('/create-gateway');
    await flushPromises();

    expect(hasHttpSessionLoggedIn()).toBe(true);
    expect(showLoginModalMock).toHaveBeenCalledTimes(1);
    expect(window.location.href).toBe(initialHref);
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);

    await wrapper.find('[data-testid="init-retry-btn"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(true);

    wrapper.unmount();
  });
});
