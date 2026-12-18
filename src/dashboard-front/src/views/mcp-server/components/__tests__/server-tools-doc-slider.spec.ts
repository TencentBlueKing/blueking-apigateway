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

import { defineComponent, h, ref } from 'vue';
import { createPinia } from 'pinia';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  getReleasedResourceDoc,
  getReleasedResourceSDKUsageExample,
} from '@/services/source/gateway/release';
import { getServerToolDoc, getServerTools } from '@/services/source/gateway/mcp-server/server';
import type {
  IMCPServerRetrieveOutput,
  IMCPServerToolOutput,
} from '@/services/types/gateway/mcp-server/server.ts';
import ServerTools from '../ServerTools.vue';

vi.mock('vue-router', () => ({
  useRoute: () => ({
    params: { id: '99' },
    query: {},
  }),
  useRouter: () => ({
    resolve: vi.fn(() => ({ href: '/docs' })),
  }),
}));

vi.mock('@vueuse/router', () => ({
  useRouteParams: () => ref(99),
}));

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getServer: vi.fn(),
  getServerToolDoc: vi.fn(),
  getServerTools: vi.fn(),
}));

vi.mock('@/services/source/mcp-marketplace', () => ({
  getMcpServerToolDoc: vi.fn(),
}));

vi.mock('@/services/source/gateway/release', () => ({
  getReleasedResourceDoc: vi.fn(),
  getReleasedResourceSDKUsageExample: vi.fn(),
}));

vi.mock('@/services/source/docs/gateway', () => ({
  getDocsGatewayDetail: vi.fn(),
  getDocsResourceDoc: vi.fn(),
  getDocsSDKUsageExample: vi.fn(),
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

const BkSidesliderStub = defineComponent({
  name: 'BkSideslider',

  props: {
    isShow: {
      type: Boolean,
      default: false,
    },
  },

  setup(props, { slots }) {
    return () => props.isShow
      ? h('div', { 'data-test': 'doc-slider' }, [
        h('div', { 'data-test': 'doc-slider-header' }, slots.header?.()),
        h('div', { 'data-test': 'doc-slider-body' }, slots.default?.()),
      ])
      : null;
  },
});

const createTool = (): IMCPServerToolOutput => ({
  id: 501,
  name: 'get_user',
  tool_name: 'get_user',
  description: '查询用户',
  method: 'GET',
  path: '/users',
  verified_user_required: false,
  verified_app_required: true,
  resource_perm_required: false,
  allow_apply_permission: false,
  labels: [],
});

const createServer = (overrides: Partial<IMCPServerRetrieveOutput> = {}): IMCPServerRetrieveOutput => ({
  id: 7,
  name: 'demo-mcp',
  title: 'Demo MCP',
  description: '演示 MCP',
  is_public: true,
  is_official: false,
  is_featured: false,
  oauth2_public_client_enabled: false,
  raw_response_enabled: false,
  labels: [],
  resource_names: ['get_user'],
  tool_names: ['get_user'],
  tools_count: 1,
  url: 'https://example.com/mcp',
  status: 1,
  protocol_type: 'streamable_http',
  stage: {
    id: 1,
    name: 'prod',
  },
  updated_time: '2026-12-14 00:00:00',
  created_time: '2026-12-14 00:00:00',
  categories: [],
  prompts: [],
  ...overrides,
});

const mountServerTools = async (props: {
  server?: IMCPServerRetrieveOutput
  page?: string
} = {}) => {
  vi.mocked(getServerTools).mockResolvedValue([createTool()]);
  vi.mocked(getServerToolDoc).mockResolvedValue({
    type: 'markdown',
    content: '工具文档',
    updated_time: '2026-12-14 08:00:00',
    schema: undefined,
  });

  const wrapper = mount(ServerTools, {
    props: {
      server: props.server ?? createServer(),
      page: props.page,
    },
    global: {
      plugins: [createPinia()],
      stubs: {
        AgExpandableText: {
          template: '<div><slot name="description" /></div>',
        },
        AgIcon: true,
        AgTableEmpty: true,
        BkButton: {
          template: '<button type="button"><slot /></button>',
        },
        BkCollapse: { template: '<div><slot /></div>' },
        BkCollapsePanel: { template: '<div><slot name="header" /><slot name="content" /></div>' },
        BkInput: true,
        BkLoading: { template: '<div><slot /></div>' },
        BkResizeLayout: { template: '<div><slot name="aside" /><slot name="main" /></div>' },
        BkSideslider: BkSidesliderStub,
        DocAuthSection: {
          props: ['markdownHtml'],
          template: '<div data-test="doc-auth" />',
        },
        RequestParams: true,
        ResponseParams: true,
      },
      directives: {
        'bk-tooltips': {},
        'bk-xss-html': (el: HTMLElement, binding: { value?: string }) => {
          el.innerHTML = binding.value ?? '';
        },
      },
    },
  });
  await flushPromises();
  return wrapper;
};

const openDocSlider = async (wrapper: Awaited<ReturnType<typeof mountServerTools>>) => {
  await wrapper.get('.tool-name button').trigger('click');
  await flushPromises();
};

enableAutoUnmount(afterEach);

describe('MCP 工具查看文档详情侧滑抽屉', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getReleasedResourceDoc).mockResolvedValue({
      type: 'markdown',
      content: '',
      method: 'GET',
      resource_url: 'https://example.com/api/users/',
      auth_content: '### 认证说明',
      body_content: '### 工具文档主体',
      updated_time: '2026-12-17 10:00:00',
      is_deprecated: false,
      deprecated_note: '',
    });
    vi.mocked(getReleasedResourceSDKUsageExample).mockResolvedValue({
      content: '```python\nprint("ok")\n```',
    });
  });

  it('打开抽屉后按网关、server.stage.id 和工具 id 获取发布资源文档与 SDK 示例', async () => {
    const wrapper = await mountServerTools();
    await openDocSlider(wrapper);

    expect(getReleasedResourceDoc).toHaveBeenCalledWith(99, 1, 501);
    expect(getReleasedResourceSDKUsageExample).toHaveBeenCalledWith(99, 1, 501, { language: 'python' });

    const sliderText = wrapper.get('[data-test="doc-slider"]').text();
    expect(sliderText).toContain('get_user');
    expect(sliderText).toContain('https://example.com/api/users/');
    expect(sliderText).toContain('工具文档主体');
  });

  it('市场详情页优先使用 Server 的 gateway.id 作为网关 id', async () => {
    const wrapper = await mountServerTools({
      page: 'market',
      server: createServer({
        tools: [createTool()],
        gateway: {
          id: 7,
          name: 'demo-gw',
        },
      }),
    });
    await openDocSlider(wrapper);

    expect(getReleasedResourceDoc).toHaveBeenCalledWith(7, 1, 501);
    expect(getReleasedResourceSDKUsageExample).toHaveBeenCalledWith(7, 1, 501, { language: 'python' });
  });
});
