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

import { createPinia, setActivePinia } from 'pinia';
import { enableAutoUnmount, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { openExternalLink } from '@/utils/safe-open';
import { useEnv } from '@/stores/useEnv';
import PermissionApplyAlert from '../PermissionApplyAlert.vue';

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock('@/utils/safe-open', () => ({
  openExternalLink: vi.fn(),
}));

enableAutoUnmount(afterEach);

const TITLE_TEXT = '仅脚本、后台服务等需要使用应用凭证调用时，才需申请应用权限。';
const OAUTH_ONLY_TEXT = '将配置导入 IDE 后，在自动打开的浏览器中完成授权即可使用，无需申请应用权限。';
const PERSONAL_ONLY_TEXT = '在请求头中配置个人令牌即可直接调用，无需申请应用权限。';
const BOTH_INTRO_TEXT = '通过以下方式接入 MCP Server，无需申请应用权限：';
const OAUTH_INFO_TEXT = 'OAuth2 公开客户端：将配置导入 IDE 或一键安装后，在自动打开的浏览器中完成授权。';
const PERSONAL_INFO_TEXT = '个人令牌：在请求头中配置个人令牌即可直接调用。';
const OAUTH_WARNING_TEXT = 'OAuth2 公开客户端：导入 IDE 配置后自动拉起浏览器授权。';
const PERSONAL_WARNING_TEXT = '个人令牌：配置个人令牌即可直接调用。';
const DOC_LINK_TEXT = '查看文档';

const BkAlertStub = {
  template: `
    <div data-test="alert">
      <div data-test="alert-title"><slot name="title" /></div>
      <div data-test="alert-body"><slot /></div>
    </div>
  `,
};

interface IMountOptions {
  theme?: 'info' | 'warning'
  oauthEnabled?: boolean
  personalTokenEnabled?: boolean
  authPersonalTokenDoc?: string
  personalTokenDoc?: string
}

const mountAlert = (options: IMountOptions = {}) => {
  const {
    theme = 'info',
    oauthEnabled = false,
    personalTokenEnabled = false,
    authPersonalTokenDoc = 'https://docs.example.com/personal-token',
    personalTokenDoc = '',
  } = options;
  const pinia = createPinia();
  setActivePinia(pinia);
  const envStore = useEnv();
  envStore.env.DOC_LINKS.AUTH_PERSONAL_TOKEN = authPersonalTokenDoc;
  envStore.env.DOC_LINKS.PERSONAL_TOKEN = personalTokenDoc;
  return mount(PermissionApplyAlert, {
    props: {
      theme,
      oauthEnabled,
      personalTokenEnabled,
    },
    global: {
      plugins: [pinia],
      stubs: {
        BkAlert: BkAlertStub,
        AgIcon: true,
      },
    },
  });
};

const DOC_LINK_SELECTOR = '[data-test="personal-token-doc-link"]';

describe('PermissionApplyAlert', () => {
  it('仅开启公开客户端时展示统一文案，不展示列表引导语', () => {
    const wrapper = mountAlert({ oauthEnabled: true });

    expect(wrapper.get('[data-test="alert-title"]').text()).toBe(TITLE_TEXT);
    expect(wrapper.get('[data-test="alert-body"]').text()).toBe(OAUTH_ONLY_TEXT);
    expect(wrapper.text()).not.toContain(BOTH_INTRO_TEXT);
    expect(wrapper.find('ul').exists()).toBe(false);
    expect(wrapper.text()).not.toContain(DOC_LINK_TEXT);
  });

  it('仅开启个人令牌时展示统一文案并附查看文档外链', async () => {
    const wrapper = mountAlert({ personalTokenEnabled: true });

    expect(wrapper.get('[data-test="alert-title"]').text()).toBe(TITLE_TEXT);
    expect(wrapper.get('[data-test="alert-body"]').text()).toContain(PERSONAL_ONLY_TEXT);
    expect(wrapper.text()).not.toContain(BOTH_INTRO_TEXT);
    expect(wrapper.find('ul').exists()).toBe(false);

    const docLink = wrapper.find(DOC_LINK_SELECTOR);
    expect(docLink.exists()).toBe(true);
    await docLink.trigger('click');
    expect(vi.mocked(openExternalLink)).toHaveBeenCalledWith('https://docs.example.com/personal-token', '_blank');
  });

  it('仅开启个人令牌且未配置文档链接时不展示查看文档，也不渲染外链元素', () => {
    const wrapper = mountAlert({
      personalTokenEnabled: true,
      authPersonalTokenDoc: '',
      personalTokenDoc: '',
    });

    expect(wrapper.text()).not.toContain(DOC_LINK_TEXT);
    expect(wrapper.find(DOC_LINK_SELECTOR).exists()).toBe(false);
  });

  it('AUTH_PERSONAL_TOKEN 缺失时回退使用 PERSONAL_TOKEN 文档链接', async () => {
    const wrapper = mountAlert({
      personalTokenEnabled: true,
      authPersonalTokenDoc: '',
      personalTokenDoc: 'https://docs.example.com/fallback-token',
    });

    const docLink = wrapper.find(DOC_LINK_SELECTOR);
    expect(docLink.exists()).toBe(true);
    await docLink.trigger('click');
    expect(vi.mocked(openExternalLink)).toHaveBeenCalledWith('https://docs.example.com/fallback-token', '_blank');
  });

  it('两种模式同时开启（页面 info）展示列表引导语与长文案，并可点击查看文档', async () => {
    const wrapper = mountAlert({
      oauthEnabled: true,
      personalTokenEnabled: true,
    });

    const bodyText = wrapper.get('[data-test="alert-body"]').text();
    expect(bodyText).toContain(BOTH_INTRO_TEXT);
    expect(bodyText).toContain(OAUTH_INFO_TEXT);
    expect(bodyText).toContain(PERSONAL_INFO_TEXT);
    expect(bodyText).not.toContain(OAUTH_WARNING_TEXT);
    expect(bodyText).not.toContain(PERSONAL_WARNING_TEXT);

    const items = wrapper.findAll('li');
    expect(items).toHaveLength(2);
    expect(items[0].text()).toContain(OAUTH_INFO_TEXT);
    expect(items[1].text()).toContain(PERSONAL_INFO_TEXT);
    expect(items[1].text()).toContain(DOC_LINK_TEXT);

    const docLink = wrapper.find(DOC_LINK_SELECTOR);
    expect(docLink.exists()).toBe(true);
    await docLink.trigger('click');
    expect(vi.mocked(openExternalLink)).toHaveBeenCalledWith('https://docs.example.com/personal-token', '_blank');
  });

  it('两种模式同时开启（弹框 warning）展示列表引导语与短文案', () => {
    const wrapper = mountAlert({
      theme: 'warning',
      oauthEnabled: true,
      personalTokenEnabled: true,
    });

    const bodyText = wrapper.get('[data-test="alert-body"]').text();
    expect(bodyText).toContain(BOTH_INTRO_TEXT);
    expect(bodyText).toContain(OAUTH_WARNING_TEXT);
    expect(bodyText).toContain(PERSONAL_WARNING_TEXT);
    expect(bodyText).not.toContain(OAUTH_INFO_TEXT);
    expect(bodyText).not.toContain(PERSONAL_INFO_TEXT);
    expect(wrapper.findAll('li')).toHaveLength(2);
    expect(wrapper.find(DOC_LINK_SELECTOR).exists()).toBe(true);
  });

  it('两种模式都未开启时不展示说明内容', () => {
    const wrapper = mountAlert();

    expect(wrapper.get('[data-test="alert-title"]').text()).toBe(TITLE_TEXT);
    expect(wrapper.get('[data-test="alert-body"]').text()).toBe('');
  });
});
