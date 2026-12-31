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
import { createMemoryHistory, createRouter } from 'vue-router';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getServerToolDoc, getServerTools } from '@/services/source/gateway/mcp-server/server';
import type {
  IMCPServerRetrieveOutput,
  IMCPServerToolOutput,
} from '@/services/types/gateway/mcp-server/server.ts';
import ServerTools from '../ServerTools.vue';

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getServer: vi.fn(),
  getServerToolDoc: vi.fn(),
  getServerTools: vi.fn(),
}));

vi.mock('@/services/source/mcp-marketplace', () => ({
  getMcpServerToolDoc: vi.fn(),
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

enableAutoUnmount(afterEach);

type IToolDoc = Awaited<ReturnType<typeof getServerToolDoc>>;

const createTool = (overrides: Partial<IMCPServerToolOutput> = {}): IMCPServerToolOutput => ({
  id: 1,
  name: 'get_user',
  tool_name: 'get_user',
  description: '',
  method: 'GET',
  path: '/users',
  verified_user_required: false,
  verified_app_required: false,
  resource_perm_required: false,
  allow_apply_permission: false,
  labels: [],
  ...overrides,
});

const createToolDoc = (): IToolDoc => ({
  type: 'http',
  content: '',
  updated_time: '',
  schema: {},
});

const mountServerTools = async (
  tools: IMCPServerToolOutput[],
  toolDoc: Promise<IToolDoc> = Promise.resolve(createToolDoc()),
) => {
  vi.mocked(getServerTools).mockResolvedValue(tools);
  vi.mocked(getServerToolDoc).mockReturnValue(toolDoc);

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{
      path: '/:id',
      name: 'McpServerDetail',
      component: { template: '<div />' },
    }],
  });
  await router.push('/12');
  await router.isReady();

  const wrapper = mount(ServerTools, {
    props: {
      server: {
        id: 12,
        name: 'demo-mcp',
        description: '',
      } as unknown as IMCPServerRetrieveOutput,
    },
    global: {
      plugins: [createPinia(), router],
      directives: {
        'bk-tooltips': {
          mounted(el: HTMLElement, binding) {
            el.dataset.tooltip = String((binding.value as { content?: string } | undefined)?.content ?? '');
          },
          updated(el: HTMLElement, binding) {
            el.dataset.tooltip = String((binding.value as { content?: string } | undefined)?.content ?? '');
          },
        },
        'bk-xss-html': (el: HTMLElement, binding: { value?: string }) => {
          el.innerHTML = binding.value ?? '';
        },
        'bkloading': {},
      },
      components: {
        BkCollapse: {
          props: ['modelValue'],
          template: '<div><slot /></div>',
        },
        BkCollapsePanel: {
          props: ['name'],
          template: '<div><slot name="header" /><slot name="content" /></div>',
        },
        BkException: { template: '<div />' },
        BkInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<input data-test="keyword-input" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        BkLoading: {
          props: ['loading'],
          template: '<div data-test="tool-list-loading" :data-loading="String(Boolean(loading))"><slot /></div>',
        },
        BkResizeLayout: {
          template: '<div><div class="aside"><slot name="aside" /></div><div class="main"><slot name="main" /></div></div>',
        },
      },
    },
  });

  await flushPromises();

  return wrapper;
};

type IServerToolsWrapper = Awaited<ReturnType<typeof mountServerTools>>;

const searchKeyword = async (wrapper: IServerToolsWrapper, keyword: string) => {
  await wrapper.get('[data-test="keyword-input"]').setValue(keyword);
  await flushPromises();
};

const getLoadingState = (wrapper: IServerToolsWrapper) =>
  wrapper.get('[data-test="tool-list-loading"]').attributes('data-loading');

const getToolItemNames = (wrapper: IServerToolsWrapper) =>
  wrapper.findAll('.tool-item-name').map(item => item.text());

const getHighlightTexts = (wrapper: IServerToolsWrapper) =>
  wrapper.findAll('.ag-keyword').map(item => item.text());

describe('ServerTools 工具搜索与高亮', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('资源描述为 null 时列表不再卡在加载态，且仍可正常渲染', async () => {
    const wrapper = await mountServerTools([
      createTool({ description: null }),
    ]);

    expect(getLoadingState(wrapper)).toBe('false');
    expect(getToolItemNames(wrapper)).toEqual(['get_user']);
  });

  it('资源描述为 null 时 tooltip 不展示字面量 null', async () => {
    const wrapper = await mountServerTools([createTool({ description: null })]);

    const tooltipText = wrapper.get('.tool-item-name').attributes('data-tooltip') ?? '';
    expect(tooltipText).toContain('名称: get_user');
    expect(tooltipText).not.toContain('null');
  });

  it('工具文档请求未返回时，工具列表也应先结束加载态', async () => {
    const wrapper = await mountServerTools([createTool()], new Promise<IToolDoc>(() => {
    }));

    expect(getLoadingState(wrapper)).toBe('false');
    expect(getToolItemNames(wrapper)).toEqual(['get_user']);
  });

  it('切换到没有工具的 Server 时取消在途的文档请求，迟到的正文不再展示', async () => {
    let resolveDoc!: (doc: IToolDoc) => void;
    const wrapper = await mountServerTools([createTool()], new Promise<IToolDoc>((resolve) => {
      resolveDoc = resolve;
    }));

    vi.mocked(getServerTools).mockResolvedValue([]);
    await wrapper.setProps({
      server: {
        id: 13,
        name: 'empty-mcp',
        description: '',
      } as unknown as IMCPServerRetrieveOutput,
    });
    await flushPromises();

    resolveDoc({
      ...createToolDoc(),
      content: '上一个 Server 的工具正文',
    });
    await flushPromises();
    expect(getToolItemNames(wrapper)).toEqual([]);
    expect(wrapper.find('.ag-markdown-view').exists()).toBe(false);
  });

  it('上一个 Server 的文档已加载完成后，切换到没有工具的 Server 时清空旧正文', async () => {
    const wrapper = await mountServerTools([createTool()], Promise.resolve({
      ...createToolDoc(),
      content: '上一个 Server 已加载的工具正文',
    }));
    expect(wrapper.get('.ag-markdown-view').text()).toContain('上一个 Server 已加载的工具正文');

    vi.mocked(getServerTools).mockResolvedValue([]);
    await wrapper.setProps({
      server: {
        id: 14,
        name: 'empty-mcp-after-loaded',
        description: '',
      } as unknown as IMCPServerRetrieveOutput,
    });
    await flushPromises();

    expect(getToolItemNames(wrapper)).toEqual([]);
    expect(wrapper.find('.ag-markdown-view').exists()).toBe(false);
  });

  it('关键字含方括号时按字面量匹配，并高亮全部命中位置', async () => {
    const wrapper = await mountServerTools([
      createTool({ description: '返回 [user] 列表，[user] 支持分页' }),
      createTool({
        id: 2,
        name: 'list_order',
        tool_name: 'list_order',
        description: '返回订单列表',
      }),
    ]);

    await searchKeyword(wrapper, '[user]');

    expect(getToolItemNames(wrapper)).toEqual(['get_user']);
    expect(getHighlightTexts(wrapper)).toEqual(['[user]', '[user]']);
  });

  it('关键字中的点号不作为正则通配符，与过滤规则保持字面量一致', async () => {
    const wrapper = await mountServerTools([
      createTool({ description: '查询 a.b 数据' }),
      createTool({
        id: 2,
        name: 'query_b',
        tool_name: 'query_b',
        description: '查询 axb 数据',
      }),
    ]);

    await searchKeyword(wrapper, 'a.b');

    expect(getToolItemNames(wrapper)).toEqual(['get_user']);
    expect(getHighlightTexts(wrapper)).toEqual(['a.b']);
  });

  it('关键字含反斜杠时按字面量匹配，不抛 SyntaxError', async () => {
    const wrapper = await mountServerTools([
      createTool({ description: '路径 C:\\tmp\\logs' }),
      createTool({
        id: 2,
        name: 'query_b',
        tool_name: 'query_b',
        description: '无路径描述',
      }),
    ]);

    await searchKeyword(wrapper, '\\');

    expect(getToolItemNames(wrapper)).toEqual(['get_user']);
    expect(getHighlightTexts(wrapper)).toEqual(['\\', '\\']);
  });

  it('关键字含 .* 时不作为通配符，只命中字面文本', async () => {
    const wrapper = await mountServerTools([
      createTool({ description: '返回 a.*b 结构' }),
      createTool({
        id: 2,
        name: 'query_b',
        tool_name: 'query_b',
        description: '返回 axxb 结构',
      }),
    ]);

    await searchKeyword(wrapper, '.*');

    expect(getToolItemNames(wrapper)).toEqual(['get_user']);
    expect(getHighlightTexts(wrapper)).toEqual(['.*']);
  });

  it('忽略大小写匹配，清空关键字后恢复全量列表且不再高亮', async () => {
    const wrapper = await mountServerTools([
      createTool({
        name: 'Get_User',
        tool_name: 'Get_User',
        description: '查询用户',
      }),
      createTool({
        id: 2,
        name: 'list_order',
        tool_name: 'list_order',
        description: '查询订单',
      }),
    ]);

    await searchKeyword(wrapper, 'get_user');
    expect(getToolItemNames(wrapper)).toEqual(['Get_User']);
    expect(getHighlightTexts(wrapper)).toEqual(['Get_User']);

    await searchKeyword(wrapper, '');
    expect(getToolItemNames(wrapper)).toEqual(['Get_User', 'list_order']);
    expect(getHighlightTexts(wrapper)).toEqual([]);
  });
});
