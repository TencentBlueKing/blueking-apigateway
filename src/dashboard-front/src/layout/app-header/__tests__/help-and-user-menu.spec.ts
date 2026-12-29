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

/* eslint-disable vue/one-component-per-file -- Unit tests use isolated stub components. */
import { defineComponent, h } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useUserInfo } from '@/stores/useUserInfo';

const { getVersionLogMock } = vi.hoisted(() => ({
  getVersionLogMock: vi.fn(),
}));

vi.mock('@/services/source/platform/version-log', () => ({
  getVersionLog: getVersionLogMock,
}));

vi.mock('@blueking/login-userinfo', () => ({
  default: defineComponent({
    name: 'BkLoginUserinfoStub',

    props: {
      userinfo: {
        type: Object,
        default: () => ({}),
      },
    },

    setup(props, { slots }) {
      return () => h('div', {
        'data-testid': 'login-userinfo',
        'data-name': String((props.userinfo as { name?: string })?.name ?? ''),
      }, [slots.default?.(), slots.action?.()]);
    },
  }),
  ActionItem: defineComponent({
    name: 'ActionItemStub',
    emits: ['click'],

    setup(_, { slots, emit }) {
      return () => h('button', { onClick: () => emit('click') }, slots.default?.());
    },
  }),
}));

import HelpMenu from '../HelpMenu.vue';
import UserMenu from '../UserMenu.vue';

const BkPopoverStub = defineComponent({
  name: 'BkPopoverStub',

  props: {
    disabled: {
      type: Boolean,
      default: false,
    },
  },

  setup(props, { slots }) {
    return () => h('div', {
      'data-testid': 'help-popover',
      'data-disabled': String(props.disabled),
    }, [slots.default?.(), slots.content?.()]);
  },
});

const AgIconStub = defineComponent({
  name: 'AgIconStub',

  setup() {
    return () => h('span');
  },
});

const BkLinkStub = defineComponent({
  name: 'BkLinkStub',

  setup(_, { slots }) {
    return () => h('a', slots.default?.());
  },
});

describe('layout/app-header/HelpMenu 与 UserMenu 禁用态', () => {
  beforeEach(() => {
    localStorage.setItem('latest-version', 'V1.25.0');
    getVersionLogMock.mockReset().mockResolvedValue([
      {
        version: 'V1.25.0',
        date: '2026-01-01',
        content: 'release note',
      },
    ]);
  });

  afterEach(() => {
    localStorage.removeItem('latest-version');
  });

  it('HelpMenu 禁用时不拉取版本日志并禁用 Popover，解除禁用后补拉一次版本日志', async () => {
    const pinia = createPinia();
    setActivePinia(pinia);

    const wrapper = mount(HelpMenu, {
      props: { disabled: true },
      global: {
        plugins: [pinia, i18n],
        stubs: {
          BkPopover: BkPopoverStub,
          AgIcon: AgIconStub,
          BkLink: BkLinkStub,
        },
      },
    });
    await flushPromises();

    expect(wrapper.find('[data-testid="help-popover"]').attributes('data-disabled')).toBe('true');
    expect(wrapper.find('.info-icon').classes('is-disabled')).toBe(true);
    expect(getVersionLogMock).not.toHaveBeenCalled();

    // 解除禁用后自动拉取一次版本日志，且反复切换不重复请求
    await wrapper.setProps({ disabled: false });
    await flushPromises();
    expect(wrapper.find('[data-testid="help-popover"]').attributes('data-disabled')).toBe('false');
    expect(wrapper.find('.info-icon').classes('is-disabled')).toBe(false);
    expect(getVersionLogMock).toHaveBeenCalledTimes(1);

    await wrapper.setProps({ disabled: true });
    await wrapper.setProps({ disabled: false });
    await flushPromises();
    expect(getVersionLogMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('UserMenu 禁用时无用户名展示占位 --、有用户名置灰展示原名且禁止展开，就绪后恢复展示名组件', async () => {
    const pinia = createPinia();
    setActivePinia(pinia);
    const userStore = useUserInfo();
    const envStore = useEnv();
    const flagStore = useFeatureFlag();
    flagStore.flags.ENABLE_DISPLAY_NAME_RENDER = true;
    envStore.env.BK_USER_WEB_API_URL = 'https://bk-user.example.com';

    const wrapper = mount(UserMenu, {
      props: { disabled: true },
      global: {
        plugins: [pinia, i18n],
        stubs: {
          AgIcon: AgIconStub,
        },
      },
    });
    await flushPromises();

    // 1. userinfo 也未返回时，以 -- 占位并处于禁用 + inert 态，不挂载 bk-user-display-name
    expect(wrapper.find('.user-menu-wrapper').classes('is-disabled')).toBe(true);
    expect(wrapper.find('.user-menu-inner').attributes('inert')).toBeDefined();
    expect(wrapper.find('[data-testid="login-userinfo"]').text()).toContain('--');
    expect(wrapper.find('bk-user-display-name').exists()).toBe(false);

    // 2. userinfo 已拿到但 env-vars 失败仍处于禁用态时，置灰展示当前用户名且不挂载 bk-user-display-name
    userStore.info.username = 'admin';
    userStore.info.display_name = '管理员';
    await flushPromises();
    expect(wrapper.find('[data-testid="login-userinfo"]').text()).toContain('管理员');
    expect(wrapper.find('bk-user-display-name').exists()).toBe(false);

    // 3. 解除禁用后移除置灰与 inert，正常渲染 bk-user-display-name
    await wrapper.setProps({ disabled: false });
    await flushPromises();
    expect(wrapper.find('.user-menu-wrapper').classes('is-disabled')).toBe(false);
    expect(wrapper.find('.user-menu-inner').attributes('inert')).toBeUndefined();
    expect(wrapper.find('bk-user-display-name').exists()).toBe(true);

    wrapper.unmount();
  });
});
