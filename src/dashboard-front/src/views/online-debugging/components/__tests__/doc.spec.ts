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
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getReleasedResourceDoc } from '@/services/source/gateway/release';
import { useGateway } from '@/stores/useGateway';
import Doc from '../Doc.vue';

vi.mock('@/services/source/gateway/release', () => ({
  getReleasedResourceDoc: vi.fn(),
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

enableAutoUnmount(afterEach);

const mountDoc = ({
  resource,
  isV2 = false,
}: {
  resource?: Record<string, unknown>
  isV2?: boolean
} = {}) => {
  const pinia = createPinia();
  const gatewayStore = useGateway(pinia);
  gatewayStore.currentGateway = {
    id: 12,
    oauth2_app_enabled: isV2,
  } as typeof gatewayStore.currentGateway;

  return mount(Doc, {
    props: {
      gatewayId: 12,
      stageId: 21,
      resourceId: 31,
      resource: resource ?? {
        id: 31,
        name: 'get_user',
        description: '查询用户',
        method: 'POST',
        verified_app_required: true,
        verified_user_required: false,
        allow_apply_permission: true,
      },
    },
    global: {
      plugins: [pinia],
      stubs: {
        AgCopyButton: true,
        BkTab: { template: '<div><slot /></div>' },
        BkTabPanel: { template: '<div><slot /></div>' },
        BkTag: {
          props: ['theme'],
          template: '<span data-test="bk-tag" :data-theme="theme"><slot /></span>',
        },
        DocAuthSection: {
          props: ['markdownHtml'],
          template: '<div data-test="doc-auth" />',
        },
      },
      directives: {
        'bk-tooltips': {},
        'bk-xss-html': (el: HTMLElement, binding: { value?: string }) => {
          el.innerHTML = binding.value ?? '';
        },
      },
    },
  });
};

describe('在线调试资源文档 Doc', () => {
  beforeEach(() => {
    vi.mocked(getReleasedResourceDoc).mockResolvedValue({
      type: 'markdown',
      content: '完整文档内容',
      method: 'PUT',
      resource_url: 'https://example.com/api/users/',
      auth_content: '### 认证说明\n\n使用应用认证',
      body_content: '### 请求参数\n\nuser_id',
      updated_time: '2026-12-17 10:00:00',
      is_deprecated: false,
      deprecated_note: '',
    });
  });

  it('通过发布资源接口获取文档，并展示基础信息与拆分文档', async () => {
    const wrapper = mountDoc();
    (wrapper.vm as unknown as { init: () => void }).init();
    await flushPromises();

    expect(getReleasedResourceDoc).toHaveBeenCalledWith(12, 21, 31);

    const text = wrapper.text();
    expect(text).toContain('get_user');
    expect(text).toContain('查询用户');
    expect(text).toContain('2026-12-17 10:00:00');
    expect(text).toContain('https://example.com/api/users/');
    expect(text).toContain('请求参数');
    expect(text).toContain('user_id');
  });

  it('蓝鲸认证 V2 网关下按新版本展示认证类型、用户认证方式与校验应用权限', async () => {
    const wrapper = mountDoc({
      isV2: true,
      resource: {
        id: 31,
        name: 'v2_user_api',
        description: '用户信息',
        method: 'GET',
        verified_user_required: true,
        verified_app_required: true,
        resource_perm_required: true,
        oauth2_personal_client_enabled: true,
        oauth2_public_client_enabled: true,
      },
    });
    (wrapper.vm as unknown as { init: () => void }).init();
    await flushPromises();

    const rows = wrapper.findAll('.kv-row').map(el => el.text().replace(/\s+/g, ' ').trim());
    expect(rows).toEqual([
      '更新时间： 2026-12-17 10:00:00',
      '认证类型： 用户认证',
      '用户认证方式： 个人令牌公开客户端OAuth2 授权',
      '校验应用权限： 是',
    ]);
    expect(wrapper.findAll('[data-test="bk-tag"]').map(el => ({
      text: el.text().trim(),
      theme: el.attributes('data-theme'),
    }))).toEqual([
      {
        text: '用户认证',
        theme: 'success',
      },
      {
        text: '个人令牌',
        theme: undefined,
      },
      {
        text: '公开客户端',
        theme: undefined,
      },
      {
        text: 'OAuth2 授权',
        theme: undefined,
      },
    ]);
  });

  it('蓝鲸认证 V2 下仅个人令牌不展示校验应用权限，不认证展示警告标签', () => {
    const personalWrapper = mountDoc({
      isV2: true,
      resource: {
        id: 32,
        name: 'personal_only',
        verified_user_required: true,
        verified_app_required: false,
        resource_perm_required: false,
        oauth2_personal_client_enabled: true,
        oauth2_public_client_enabled: false,
      },
    });
    expect(personalWrapper.text()).toContain('用户认证方式');
    expect(personalWrapper.text()).not.toContain('校验应用权限');

    const publicWrapper = mountDoc({
      isV2: true,
      resource: {
        id: 33,
        name: 'public_api',
        verified_user_required: false,
        verified_app_required: false,
        resource_perm_required: false,
      },
    });
    expect(publicWrapper.find('[data-test="bk-tag"]').text().trim()).toBe('不认证');
    expect(publicWrapper.find('[data-test="bk-tag"]').attributes('data-theme')).toBe('warning');
    expect(publicWrapper.text()).not.toContain('用户认证方式');
    expect(publicWrapper.text()).not.toContain('校验应用权限');
  });

  it('蓝鲸认证 V1 网关下保持旧版应用认证、用户认证与校验应用权限展示', () => {
    const wrapper = mountDoc({
      isV2: false,
      resource: {
        id: 34,
        name: 'v1_api',
        verified_user_required: false,
        verified_app_required: true,
        resource_perm_required: true,
      },
    });

    const rows = wrapper.findAll('.kv-row').map(el => el.text().replace(/\s+/g, ' ').trim());
    expect(rows).toEqual([
      '更新时间： --',
      '应用认证： 是',
      '用户认证： 否',
      '校验应用权限： 是',
    ]);
  });
});
