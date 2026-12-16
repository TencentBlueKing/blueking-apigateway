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

import { ref } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { createI18n } from 'vue-i18n';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { IDocsOpenAPISchema } from '@/services/types/docs/gateway';
import type {
  IMCPServerRetrieveOutput,
  IMCPServerToolDocOutput,
  IMCPServerToolOutput,
} from '@/services/types/gateway/mcp-server/server';

const { mockGetServerTools, mockGetServerToolDoc, mockGetMcpServerToolDoc } = vi.hoisted(() => ({
  mockGetServerTools: vi.fn(),
  mockGetServerToolDoc: vi.fn(),
  mockGetMcpServerToolDoc: vi.fn(),
}));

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

vi.mock('@/stores/useGateway', () => ({
  useGateway: () => ({
    currentGateway: { name: 'demo-gw' },
  }),
}));

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getServer: vi.fn(),
  getServerTools: mockGetServerTools,
  getServerToolDoc: mockGetServerToolDoc,
}));

vi.mock('@/services/source/mcp-marketplace', () => ({
  getMcpServerToolDoc: mockGetMcpServerToolDoc,
}));

vi.mock('@/utils/highlight', () => ({
  highlightCode: (code: string) => code,
}));

vi.mock('@/components/resource-protocol/request-params/components/RequestParamsJsonSlider.vue', () => ({
  default: {
    name: 'RequestParamsJsonSlider',
    template: '<div class="request-json-slider-stub" />',
  },
}));

vi.mock('@/components/resource-protocol/response-params/components/ResponseParamsJsonSlider.vue', () => ({
  default: {
    name: 'ResponseParamsJsonSlider',
    template: '<div class="response-json-slider-stub" />',
  },
}));

import ServerTools from '../ServerTools.vue';

const createTool = (id: number, name: string): IMCPServerToolOutput => ({
  id,
  name,
  tool_name: name,
  description: `工具 ${name}`,
  method: 'POST',
  path: `/tools/${name}`,
  verified_user_required: false,
  verified_app_required: true,
  resource_perm_required: true,
  allow_apply_permission: true,
  labels: [],
});

const NESTED_TOOL_SCHEMA: IDocsOpenAPISchema = {
  version: '2.0',
  none_schema: false,
  parameters: [
    {
      in: 'header',
      name: 'X-Tenant',
      required: true,
      description: '租户头',
      schema: { type: 'string' },
    },
  ],
  requestBody: {
    required: true,
    content: {
      'application/json': {
        schema: {
          type: 'object',
          properties: {
            filter: {
              type: 'object',
              description: '查询过滤条件',
              properties: {
                criteria: {
                  type: 'array',
                  items: {
                    type: 'object',
                    properties: {
                      field_key: {
                        type: 'string',
                        description: '筛选字段键',
                      },
                    },
                  },
                },
              },
            },
          },
        },
      },
    },
  },
  responses: {
    200: {
      description: '调用成功',
      content: {
        'application/json': {
          schema: {
            type: 'object',
            properties: {
              payload: {
                type: 'object',
                properties: {
                  entries: {
                    type: 'array',
                    items: {
                      type: 'object',
                      properties: {
                        score: {
                          type: 'number',
                          description: '匹配得分',
                        },
                      },
                    },
                  },
                },
              },
            },
          },
        },
      },
    },
  },
};

const createServer = (): IMCPServerRetrieveOutput => ({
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
  resource_names: ['nested_tool', 'empty_schema_tool', 'none_schema_tool', 'null_schema_tool'],
  tool_names: ['nested_tool', 'empty_schema_tool', 'none_schema_tool', 'null_schema_tool'],
  tools_count: 4,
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
});

const mountServerTools = () => mount(ServerTools, {
  props: {
    server: createServer(),
  },
  global: {
    plugins: [createI18n({
      legacy: false,
      locale: 'zh-cn',
      missingWarn: false,
      fallbackWarn: false,
    })],
    stubs: {
      AgDropdown: true,
      AgExpandableText: {
        name: 'AgExpandableText',
        template: '<div class="ag-expandable-text-stub"><slot name="description" /></div>',
      },
      AgIcon: true,
      AgIconButton: true,
      AgTableEmpty: true,
      BkButton: {
        name: 'BkButton',
        template: '<button class="bk-button-stub"><slot /></button>',
      },
      BkCheckbox: true,
      BkCollapse: {
        name: 'BkCollapse',
        template: '<div class="bk-collapse-stub"><slot /></div>',
      },
      BkCollapsePanel: {
        name: 'BkCollapsePanel',
        template: '<div class="bk-collapse-panel-stub"><slot name="header" /><slot name="content" /></div>',
      },
      BkInput: {
        name: 'BkInput',
        template: '<input class="tool-search-input-stub" />',
      },
      BkLoading: {
        name: 'BkLoading',
        template: '<div class="bk-loading-stub"><slot /></div>',
      },
      BkOption: true,
      BkOverflowTitle: {
        name: 'BkOverflowTitle',
        template: '<span><slot /></span>',
      },
      BkResizeLayout: {
        name: 'BkResizeLayout',
        template: '<div class="bk-resize-layout-stub"><slot name="aside" /><slot name="main" /></div>',
      },
      BkSelect: true,
      BkSwitcher: true,
      BkTab: true,
      BkTabPanel: true,
    },
    directives: {
      'bkloading': {},
      'bk-tooltips': {},
      'bk-xss-html': (el: HTMLElement, binding: { value?: string }) => {
        el.textContent = binding.value ?? '';
      },
    },
  },
});

describe('views/mcp-server ServerTools 协议只读展示', () => {
  beforeEach(() => {
    mockGetServerTools.mockReset();
    mockGetServerToolDoc.mockReset();
    mockGetMcpServerToolDoc.mockReset();

    mockGetServerTools.mockResolvedValue([
      createTool(1, 'nested_tool'),
      createTool(2, 'empty_schema_tool'),
      createTool(3, 'none_schema_tool'),
      createTool(4, 'null_schema_tool'),
    ]);

    const docMap: Record<string, IMCPServerToolDocOutput> = {
      nested_tool: {
        type: 'markdown',
        content: '# nested',
        updated_time: '2026-12-14 08:00:00',
        schema: NESTED_TOOL_SCHEMA,
      },
      empty_schema_tool: {
        type: 'markdown',
        content: '# empty',
        updated_time: '2026-12-14 08:05:00',
        schema: {},
      },
      none_schema_tool: {
        type: 'markdown',
        content: '# none',
        updated_time: '2026-12-14 08:10:00',
        schema: {
          none_schema: true,
          parameters: [{
            in: 'query',
            name: 'ignored_param',
            schema: { type: 'string' },
          }],
        },
      },
      null_schema_tool: {
        type: 'markdown',
        content: '# null',
        updated_time: '2026-12-14 08:15:00',
        schema: null,
      },
    };

    mockGetServerToolDoc.mockImplementation((_gwId: number, _serverId: number, toolName: string) =>
      Promise.resolve(docMap[toolName]),
    );
  });

  it('只读展示嵌套请求和响应协议，并在切换至空协议工具时正确回显空态', async () => {
    const wrapper = mountServerTools();
    await flushPromises();

    // 1. 首个工具：嵌套请求参数/请求体 + 嵌套响应参数，且完全只读
    const schemaWrapper = wrapper.find('.schema-wrapper');
    expect(schemaWrapper.find('.request-params__toolbar').exists()).toBe(false);
    expect(schemaWrapper.find('.add-response-button').exists()).toBe(false);
    expect(schemaWrapper.find('.response-card__toolbar').exists()).toBe(false);
    expect(schemaWrapper.find('input, select').exists()).toBe(false);
    expect(schemaWrapper.find('.scalar-parameter-table.is-readonly').exists()).toBe(true);
    expect(schemaWrapper.find('.body-parameter-table.is-readonly').exists()).toBe(true);
    expect(schemaWrapper.find('.response-parameter-table.is-readonly').exists()).toBe(true);

    const nestedText = schemaWrapper.text();
    expect(nestedText).toContain('X-Tenant');
    expect(nestedText).toContain('filter');
    expect(nestedText).toContain('criteria');
    expect(nestedText).toContain('field_key');
    expect(nestedText).toContain('筛选字段键');
    expect(nestedText).toContain('payload');
    expect(nestedText).toContain('entries');
    expect(nestedText).toContain('score');
    expect(nestedText).toContain('匹配得分');

    const toolItems = wrapper.findAll('.tool-item');
    expect(toolItems).toHaveLength(4);

    // 2. 切换至 schema = {} 的工具
    await toolItems[1].trigger('click');
    await flushPromises();
    expect(schemaWrapper.text()).toContain('该资源无请求参数');
    expect(schemaWrapper.text()).toContain('该资源无响应参数');
    expect(schemaWrapper.text()).not.toContain('field_key');
    expect(schemaWrapper.text()).not.toContain('score');

    // 3. 切换至 schema = { none_schema: true, parameters: [...] } 的工具
    await toolItems[2].trigger('click');
    await flushPromises();
    expect(schemaWrapper.text()).toContain('该资源无请求参数');
    expect(schemaWrapper.text()).toContain('该资源无响应参数');
    expect(schemaWrapper.text()).not.toContain('ignored_param');

    // 4. 切换至 schema = null 的工具
    await toolItems[3].trigger('click');
    await flushPromises();
    expect(schemaWrapper.text()).toContain('该资源无请求参数');
    expect(schemaWrapper.text()).toContain('该资源无响应参数');
  });
});
