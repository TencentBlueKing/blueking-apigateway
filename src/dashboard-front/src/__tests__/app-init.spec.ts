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

/* eslint-disable vue/one-component-per-file -- Unit tests use isolated stub components for App shell verification. */
import { defineComponent, h } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import { useGateway } from '@/stores/useGateway';

const {
  configureDisplayNameMock,
  fetchConfigMock,
  getEnvVarsMock,
  getFeatureFlagsMock,
  getPendingCountMock,
  getUserInfoMock,
  hasHttpSessionLoggedInMock,
} = vi.hoisted(() => ({
  configureDisplayNameMock: vi.fn(),
  fetchConfigMock: vi.fn().mockResolvedValue(undefined),
  getEnvVarsMock: vi.fn(),
  getFeatureFlagsMock: vi.fn(),
  getPendingCountMock: vi.fn(),
  getUserInfoMock: vi.fn(),
  hasHttpSessionLoggedInMock: vi.fn(() => false),
}));

vi.mock('@/services/http/middleware/response', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/services/http/middleware/response')>();
  return {
    ...actual,
    hasHttpSessionLoggedIn: hasHttpSessionLoggedInMock,
  };
});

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

vi.mock('@/services/source/platform/account', () => ({
  getUserInfo: getUserInfoMock,
}));

vi.mock('@/services/source/platform/setting', () => ({
  getEnvVars: getEnvVarsMock,
  getFeatureFlags: getFeatureFlagsMock,
}));

vi.mock('@/services/source/me/workbench', () => ({
  getPendingCount: getPendingCountMock,
}));

import App from '@/App.vue';

const createDeferred = <T>() => {
  let resolve!: (value: T | PromiseLike<T>) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return {
    promise,
    resolve,
    reject,
  };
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
      h('div', { class: 'side-header-slot' }, slots['side-header']?.()),
      h('div', { class: 'header-slot' }, slots.header?.()),
      h('div', { class: 'default-slot' }, slots.default?.()),
    ]);
  },
});

const BkExceptionStub = defineComponent({
  name: 'BkExceptionStub',

  props: {
    type: {
      type: String,
      default: '',
    },

    title: {
      type: String,
      default: '',
    },

    description: {
      type: String,
      default: '',
    },
  },

  setup(props) {
    return () => h('div', { 'data-testid': 'init-error-exception' }, [
      h('span', { 'data-testid': 'init-error-title' }, props.title),
      h('span', { 'data-testid': 'init-error-desc' }, props.description),
    ]);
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

const makeViewStub = (testId: string) => defineComponent({
  name: `View_${testId}`,

  setup() {
    return () => h('div', { 'data-testid': testId }, testId);
  },
});

const createTestRouter = () => createRouter({
  history: createMemoryHistory(),
  routes: [
    {
      path: '/',
      name: 'Home',
      component: makeViewStub('view-home'),
      meta: { topMenu: 'Home' },
    },
    {
      path: '/create-gateway',
      name: 'CreateGateway',
      component: makeViewStub('view-create-gateway'),
      meta: { topMenu: 'Home' },
    },
    {
      path: '/docs',
      name: 'Docs',
      component: makeViewStub('view-docs'),
      meta: { topMenu: 'Docs' },
    },
    {
      path: '/agent',
      name: 'Agent',
      component: makeViewStub('view-agent'),
      meta: { topMenu: 'Agent' },
    },
    {
      path: '/:id',
      name: 'Resources',
      component: defineComponent({
        name: 'ResourcesShellStub',

        setup() {
          return () => h('div', { 'data-testid': 'view-resources' }, [h('router-view')]);
        },
      }),
      children: [
        {
          path: 'basic-info',
          name: 'BasicInfo',
          component: makeViewStub('view-basic-info'),
          meta: { topMenu: 'Home' },
        },
        {
          path: 'load-error',
          name: 'GatewayLoadError',
          component: makeViewStub('view-gateway-load-error'),
          meta: { skipRoleCheck: true },
        },
      ],
    },
  ],
});

const DEFAULT_USER_INFO = {
  avatar_url: '',
  chinese_name: '管理员',
  display_name: '管理员',
  tenant_id: 'default',
  time_zone: 'Asia/Shanghai',
  username: 'admin',
};

const DEFAULT_ENV_VARS = {
  BK_USER_WEB_API_URL: 'https://bk-user.example.com',
  USE_BK_USER_WEB: true,
  EDITION: 'ee',
};

const DEFAULT_FEATURE_FLAGS = {
  ENABLE_BK_NOTICE: false,
  ENABLE_MULTI_TENANT_MODE: true,
};

const mountAppAt = async (initialPath = '/create-gateway') => {
  const pinia = createPinia();
  setActivePinia(pinia);
  const router = createTestRouter();
  await router.push(initialPath);
  await router.isReady();

  const wrapper = mount(App, {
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

  return {
    wrapper,
    router,
    pinia,
  };
};

describe('App.vue 核心初始化门禁与重试', () => {
  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    getUserInfoMock.mockReset().mockResolvedValue(DEFAULT_USER_INFO);
    getEnvVarsMock.mockReset().mockResolvedValue(DEFAULT_ENV_VARS);
    getFeatureFlagsMock.mockReset().mockResolvedValue(DEFAULT_FEATURE_FLAGS);
    getPendingCountMock.mockReset().mockResolvedValue({
      gateways: 0,
      mcp_servers: 0,
      total: 0,
    });
    configureDisplayNameMock.mockReset();
    fetchConfigMock.mockReset().mockResolvedValue(undefined);
    hasHttpSessionLoggedInMock.mockReset().mockReturnValue(false);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('核心配置初始化在途期间在内容区直接展示 BkLoading，全部就绪后卸载并挂载业务页', async () => {
    const userDeferred = createDeferred<typeof DEFAULT_USER_INFO>();
    const envDeferred = createDeferred<typeof DEFAULT_ENV_VARS>();
    const flagsDeferred = createDeferred<typeof DEFAULT_FEATURE_FLAGS>();
    getUserInfoMock.mockReturnValueOnce(userDeferred.promise);
    getEnvVarsMock.mockReturnValueOnce(envDeferred.promise);
    getFeatureFlagsMock.mockReturnValueOnce(flagsDeferred.promise);

    const { wrapper } = await mountAppAt('/create-gateway');

    // 1. userinfo 在途：内容区直接显示 BkLoading，顶栏处于禁用态
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="init-loading"]').attributes('data-loading')).toBe('true');
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="help-menu"]').attributes('data-disabled')).toBe('true');
    expect(wrapper.find('[data-testid="user-menu"]').attributes('data-disabled')).toBe('true');

    // 2. userinfo 已返回但 env-vars 仍在途：仍保持内容区 loading
    userDeferred.resolve(DEFAULT_USER_INFO);
    await flushPromises();
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);

    // 3. env-vars 已返回但 feature-flags 仍在途：仍保持内容区 loading
    envDeferred.resolve(DEFAULT_ENV_VARS);
    await flushPromises();
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);

    // 4. feature-flags 返回后就绪：卸载 loading 并挂载业务页
    flagsDeferred.resolve(DEFAULT_FEATURE_FLAGS);
    await flushPromises();
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(true);

    wrapper.unmount();
  });

  it('启动时串行初始化一次核心配置，就绪后挂载业务页与顶栏组件；后续切路由不再重复请求三个接口', async () => {
    const callOrder: string[] = [];
    getUserInfoMock.mockImplementationOnce(async () => {
      callOrder.push('userinfo');
      return DEFAULT_USER_INFO;
    });
    getEnvVarsMock.mockImplementationOnce(async () => {
      callOrder.push('env-vars');
      return DEFAULT_ENV_VARS;
    });
    getFeatureFlagsMock.mockImplementationOnce(async () => {
      callOrder.push('feature-flags');
      return DEFAULT_FEATURE_FLAGS;
    });

    const { wrapper, router } = await mountAppAt('/create-gateway');
    await flushPromises();

    expect(callOrder).toEqual(['userinfo', 'env-vars', 'feature-flags']);
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="help-menu"]').attributes('data-disabled')).toBe('false');
    expect(wrapper.find('[data-testid="user-menu"]').attributes('data-disabled')).toBe('false');
    const navItems = wrapper.findAll('.header-nav-item');
    expect(navItems.length).toBeGreaterThan(0);
    expect(navItems.every(item => !item.classes('is-disabled'))).toBe(true);
    expect(fetchConfigMock).toHaveBeenCalledTimes(1);
    expect(configureDisplayNameMock).toHaveBeenCalledWith({
      tenantId: 'default',
      apiBaseUrl: 'https://bk-user.example.com',
    });
    expect(getPendingCountMock).toHaveBeenCalledTimes(1);

    // 切换路由到文档页与网关页，仅同步导航与网关 ID，不重复请求启动初始化接口
    const gatewayStore = useGateway();
    await router.push('/docs');
    await flushPromises();
    await router.push('/42/basic-info');
    await flushPromises();

    expect(gatewayStore.apigwId).toBe(42);
    expect(getUserInfoMock).toHaveBeenCalledTimes(1);
    expect(getEnvVarsMock).toHaveBeenCalledTimes(1);
    expect(getFeatureFlagsMock).toHaveBeenCalledTimes(1);

    // 从带 :id 的网关页点击顶栏一级菜单跳转时，不再传递无效 id 参数触发 Vue Router 警告
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const agentNavItem = wrapper.findAll('.header-nav-item').find(item => item.text().includes('Agent'));
    expect(agentNavItem).toBeDefined();
    await agentNavItem!.trigger('click');
    await flushPromises();
    expect(router.currentRoute.value.name).toBe('Agent');
    expect(warnSpy).not.toHaveBeenCalled();

    wrapper.unmount();
  });

  it('env-vars 请求失败时阻断后续初始化与页面渲染，保留并禁用顶栏菜单/HelpMenu/UserMenu，点击菜单或 Logo 不丢失当前路径', async () => {
    getEnvVarsMock.mockRejectedValueOnce(new Error('env-vars failed'));

    const { wrapper, router } = await mountAppAt('/create-gateway');
    await flushPromises();

    expect(getUserInfoMock).toHaveBeenCalledTimes(1);
    expect(getEnvVarsMock).toHaveBeenCalledTimes(1);
    // env-vars 失败后立即中断，不再继续发 feature-flags 与待办数量请求
    expect(getFeatureFlagsMock).not.toHaveBeenCalled();
    expect(getPendingCountMock).not.toHaveBeenCalled();
    expect(fetchConfigMock).not.toHaveBeenCalled();

    // 阻断 RouterView；保留顶栏业务菜单、HelpMenu、UserMenu 但全部处于禁用态
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="help-menu"]').attributes('data-disabled')).toBe('true');
    expect(wrapper.find('[data-testid="user-menu"]').attributes('data-disabled')).toBe('true');
    expect(wrapper.find('[data-testid="language-toggle"]').exists()).toBe(true);
    const navItems = wrapper.findAll('.header-nav-item');
    expect(navItems.length).toBeGreaterThan(0);
    expect(navItems.every(item => item.classes('is-disabled'))).toBe(true);
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="init-error-title"]').text()).toBe('配置加载失败');

    // 未就绪时点击顶栏业务菜单与左上角 Logo 均不跳转，保留原本要重试的目标路径
    await navItems[1].trigger('click');
    await wrapper.find('.side-header-slot > div').trigger('click');
    await flushPromises();
    expect(router.currentRoute.value.fullPath).toBe('/create-gateway');

    wrapper.unmount();
  });

  it('userinfo 或 feature-flags 失败时同样阻断页面挂载并保持顶栏组件处于禁用态', async () => {
    getUserInfoMock.mockRejectedValueOnce(new Error('userinfo failed'));
    const first = await mountAppAt('/create-gateway');
    await flushPromises();
    expect(getEnvVarsMock).not.toHaveBeenCalled();
    expect(first.wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    expect(first.wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);
    expect(first.wrapper.find('[data-testid="help-menu"]').attributes('data-disabled')).toBe('true');
    expect(first.wrapper.find('[data-testid="user-menu"]').attributes('data-disabled')).toBe('true');
    first.wrapper.unmount();

    getUserInfoMock.mockResolvedValue(DEFAULT_USER_INFO);
    getFeatureFlagsMock.mockRejectedValueOnce(new Error('flags failed'));
    const second = await mountAppAt('/create-gateway');
    await flushPromises();
    expect(second.wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    expect(second.wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);
    expect(second.wrapper.find('[data-testid="help-menu"]').attributes('data-disabled')).toBe('true');
    expect(second.wrapper.find('[data-testid="user-menu"]').attributes('data-disabled')).toBe('true');
    second.wrapper.unmount();
  });

  it('点击重试进入 loading 防重复点击，恢复后正常挂载业务页与顶栏组件', async () => {
    const retryEnvDeferred = createDeferred<typeof DEFAULT_ENV_VARS>();
    getEnvVarsMock
      .mockRejectedValueOnce(new Error('network error'))
      .mockReturnValueOnce(retryEnvDeferred.promise);

    const { wrapper } = await mountAppAt('/create-gateway');
    await flushPromises();
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);

    // 连续点击两次重试按钮，仅发起一次重试请求；重试期间维持错误页与按钮 loading，不切回内容区 BkLoading
    await wrapper.find('[data-testid="init-retry-btn"]').trigger('click');
    await wrapper.find('[data-testid="init-retry-btn"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="init-retry-btn"]').attributes('data-loading')).toBe('true');
    expect(getUserInfoMock).toHaveBeenCalledTimes(2);
    expect(getEnvVarsMock).toHaveBeenCalledTimes(2);

    retryEnvDeferred.resolve(DEFAULT_ENV_VARS);
    await flushPromises();

    expect(wrapper.find('[data-testid="init-loading"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="help-menu"]').attributes('data-disabled')).toBe('false');
    expect(wrapper.find('[data-testid="user-menu"]').attributes('data-disabled')).toBe('false');
    expect(wrapper.findAll('.header-nav-item').every(item => !item.classes('is-disabled'))).toBe(true);
    expect(getPendingCountMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('首屏落在 GatewayLoadError 且全局初始化失败时，全局重试成功后一步自动回到原网关页面', async () => {
    getUserInfoMock
      .mockRejectedValueOnce(new Error('backend down'))
      .mockResolvedValueOnce(DEFAULT_USER_INFO);

    const { wrapper, router } = await mountAppAt('/12/load-error?retry=%2F12%2Fbasic-info');
    await flushPromises();
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);

    await wrapper.find('[data-testid="init-retry-btn"]').trigger('click');
    await flushPromises();

    expect(router.currentRoute.value.fullPath).toBe('/12/basic-info');
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-resources"]').exists()).toBe(true);

    wrapper.unmount();
  });

  it('GatewayLoadError 回跳本身发生异常时单独兜底，不把已成功的全局配置打回初始化错误页', async () => {
    getUserInfoMock
      .mockRejectedValueOnce(new Error('backend down'))
      .mockResolvedValueOnce(DEFAULT_USER_INFO);

    const { wrapper, router } = await mountAppAt('/12/load-error?retry=%2F12%2Fbasic-info');
    await flushPromises();
    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);

    vi.spyOn(router, 'replace').mockRejectedValueOnce(new Error('chunk load failed'));
    await wrapper.find('[data-testid="init-retry-btn"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="view-resources"]').exists()).toBe(true);

    wrapper.unmount();
  });

  it('仅首次未登录态 401 且带合法 login_url 时不切入报错页；CANCEL、非 HTTP(S) login_url 或已有 HTTP 登录态后再遇 401 均展示重试页', async () => {
    // 1. 首次未登录 401 且带合法 login_url（拦截器已触发整页跳转）→ 不闪烁报错页
    hasHttpSessionLoggedInMock.mockReturnValue(false);
    getUserInfoMock.mockRejectedValueOnce({
      error: {
        code: 'UNAUTHENTICATED',
        data: { login_url: 'https://login.example.com/plain/' },
      },
    });
    const loginRedirectCase = await mountAppAt('/create-gateway');
    await flushPromises();
    expect(loginRedirectCase.wrapper.find('[data-testid="init-loading"]').exists()).toBe(true);
    expect(loginRedirectCase.wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(false);
    expect(loginRedirectCase.wrapper.find('[data-testid="view-create-gateway"]').exists()).toBe(false);
    loginRedirectCase.wrapper.unmount();

    // 2. 非过期初始化请求被取消（CANCEL）→ 同样切入报错页提供重试入口，避免永久停留在初始化 loading
    getUserInfoMock.mockRejectedValueOnce({ code: 'CANCEL' });
    const cancelCase = await mountAppAt('/create-gateway');
    await flushPromises();
    expect(cancelCase.wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    cancelCase.wrapper.unmount();

    // 3. 401 但 login_url 为非 HTTP(S) 地址（不会触发跳转）→ 进入报错页允许重试
    getUserInfoMock.mockRejectedValueOnce({
      error: {
        code: 'UNAUTHENTICATED',
        data: { login_url: 'ftp://login.example.com/plain/' },
      },
    });
    const invalidLoginUrlCase = await mountAppAt('/create-gateway');
    await flushPromises();
    expect(invalidLoginUrlCase.wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    invalidLoginUrlCase.wrapper.unmount();

    // 4. 其他鉴权接口已先将 HTTP 会话标记为已登录（即使 userinfo.username 仍为空），userinfo 返回 401 走登录小窗 → 切入报错页供登录后重试
    hasHttpSessionLoggedInMock.mockReturnValue(true);
    getUserInfoMock.mockRejectedValueOnce({
      error: {
        code: 'UNAUTHENTICATED',
        data: { login_url: 'https://login.example.com/plain/' },
      },
    });
    const modalLoginCase = await mountAppAt('/create-gateway');
    await flushPromises();
    expect(modalLoginCase.wrapper.find('[data-testid="init-error-exception"]').exists()).toBe(true);
    modalLoginCase.wrapper.unmount();
  });

  it('组件卸载后在途初始化请求晚到不会继续推进后续请求', async () => {
    const userDeferred = createDeferred<typeof DEFAULT_USER_INFO>();
    getUserInfoMock.mockReturnValueOnce(userDeferred.promise);

    const { wrapper } = await mountAppAt('/create-gateway');
    wrapper.unmount();

    userDeferred.resolve(DEFAULT_USER_INFO);
    await flushPromises();

    expect(getEnvVarsMock).not.toHaveBeenCalled();
    expect(getFeatureFlagsMock).not.toHaveBeenCalled();
  });
});
