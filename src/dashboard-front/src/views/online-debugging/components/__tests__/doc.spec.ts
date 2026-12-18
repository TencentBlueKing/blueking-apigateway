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
import {
  getReleasedResourceDoc,
  getReleasedResourceSDKUsageExample,
} from '@/services/source/gateway/release';
import Doc from '../Doc.vue';

vi.mock('@/services/source/gateway/release', () => ({
  getReleasedResourceDoc: vi.fn(),
  getReleasedResourceSDKUsageExample: vi.fn(),
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

enableAutoUnmount(afterEach);

const mountDoc = () => mount(Doc, {
  props: {
    gatewayId: 12,
    stageId: 21,
    resourceId: 31,
    resource: {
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
    plugins: [createPinia()],
    stubs: {
      AgCopyButton: true,
      BkTab: { template: '<div><slot /></div>' },
      BkTabPanel: { template: '<div><slot /></div>' },
      BkTag: { template: '<span><slot /></span>' },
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
    vi.mocked(getReleasedResourceSDKUsageExample).mockResolvedValue({
      content: '```python\nprint("ok")\n```',
    });
  });

  it('通过发布资源接口获取文档与 SDK 示例，并展示基础信息与拆分文档', async () => {
    const wrapper = mountDoc();
    (wrapper.vm as unknown as { init: () => void }).init();
    await flushPromises();

    expect(getReleasedResourceDoc).toHaveBeenCalledWith(12, 21, 31);
    expect(getReleasedResourceSDKUsageExample).toHaveBeenCalledWith(12, 21, 31, { language: 'python' });

    const text = wrapper.text();
    expect(text).toContain('get_user');
    expect(text).toContain('查询用户');
    expect(text).toContain('2026-12-17 10:00:00');
    expect(text).toContain('https://example.com/api/users/');
    expect(text).toContain('请求参数');
    expect(text).toContain('user_id');
  });
});
