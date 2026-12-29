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
import { createMemoryHistory, createRouter } from 'vue-router';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import Cookie from 'js-cookie';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import { useEnv } from '@/stores/useEnv';
import { useUserInfo } from '@/stores/useUserInfo';

const { updateUserLanguageMock } = vi.hoisted(() => ({
  updateUserLanguageMock: vi.fn().mockResolvedValue(undefined),
}));

vi.mock('@/services/source/external/bk-user', () => ({
  updateUserLanguage: updateUserLanguageMock,
}));

import LanguageToggle from '../LanguageToggle.vue';

const BkPopoverStub = defineComponent({
  name: 'BkPopoverStub',

  setup(_, { slots }) {
    return () => h('div', [slots.default?.(), slots.content?.()]);
  },
});

const AgIconStub = defineComponent({
  name: 'AgIconStub',

  setup() {
    return () => h('span');
  },
});

const mountLanguageToggle = async () => {
  const pinia = createPinia();
  setActivePinia(pinia);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{
      path: '/',
      name: 'Home',
      component: { template: '<div />' },
    }],
  });
  await router.push('/');
  await router.isReady();
  const goSpy = vi.spyOn(router, 'go').mockImplementation(() => undefined);

  const wrapper = mount(LanguageToggle, {
    global: {
      plugins: [pinia, router, i18n],
      stubs: {
        BkPopover: BkPopoverStub,
        AgIcon: AgIconStub,
      },
    },
  });

  return {
    wrapper,
    goSpy,
  };
};

describe('layout/app-header/LanguageToggle', () => {
  beforeEach(() => {
    updateUserLanguageMock.mockReset().mockResolvedValue(undefined);
    vi.spyOn(Cookie, 'set').mockImplementation(() => '');
  });

  it('env-vars 尚未就绪（BK_API_RESOURCE_URL_TMPL 为空）时跳过远端同步接口，仅写 Cookie 并刷新页面', async () => {
    const { wrapper, goSpy } = await mountLanguageToggle();

    const items = wrapper.findAll('.language-item');
    await items[1].trigger('click');
    await flushPromises();

    expect(Cookie.set).toHaveBeenCalledWith('blueking_language', 'en', expect.any(Object));
    expect(updateUserLanguageMock).not.toHaveBeenCalled();
    expect(goSpy).toHaveBeenCalledWith(0);

    wrapper.unmount();
  });

  it('已配置 BK_API_RESOURCE_URL_TMPL 时正常调用远端语言同步接口并刷新页面', async () => {
    const { wrapper, goSpy } = await mountLanguageToggle();
    const envStore = useEnv();
    const userStore = useUserInfo();
    envStore.env.BK_API_RESOURCE_URL_TMPL = 'https://gw.example.com/{api_name}/{stage_name}/{resource_path}';
    userStore.info.tenant_id = 'tenant-a';

    const items = wrapper.findAll('.language-item');
    await items[0].trigger('click');
    await flushPromises();

    expect(updateUserLanguageMock).toHaveBeenCalledWith(
      'https://gw.example.com/bk-user-web/prod/api/v3/open-web/tenant/current-user/language/',
      { language: 'zh-cn' },
      'tenant-a',
    );
    expect(goSpy).toHaveBeenCalledWith(0);

    wrapper.unmount();
  });
});
