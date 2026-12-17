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

import { ref } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { IMCPServerPrompt, IMCPServerTool, ToolNameRowType } from '@/types/mcp-server';

vi.mock('@/locales', () => ({
  t: (key: string, params?: Record<string, string | number>) => {
    if (!params) return key;
    return key.replace(/\{(\w+)\}/g, (_match, name) => String(params[name] ?? ''));
  },
}));

import {
  type IMcpToolTableColumnsContext,
  createPrivatePromptColumns,
  createPromptTableColumns,
  createToolNameRules,
  createToolTableColumns,
} from '../mcp-server-table-columns';

const createTool = (overrides: Partial<IMCPServerTool> = {}): IMCPServerTool => ({
  id: 1,
  name: 'get_user',
  tool_name: 'get_user',
  method: 'GET',
  path: '/users',
  has_openapi_schema: true,
  isOverflow: false,
  ...overrides,
}) as IMCPServerTool;

const createRuleContext = (options: {
  resourceList?: IMCPServerTool[]
  toolNameRowData?: Partial<ToolNameRowType>
  limit?: number
} = {}) => ({
  resourceList: ref<IMCPServerTool[]>(options.resourceList ?? []),
  toolNameRowData: ref<ToolNameRowType>({
    id: 1,
    tool_name: 'current',
    isShow: true,
    ...options.toolNameRowData,
  } as ToolNameRowType),
  getToolNameLengthLimit: () => options.limit ?? 64,
  getRemainingToolNameCharacters: () => 10,
});

const createColumnsContext = (): IMcpToolTableColumnsContext => {
  const ruleContext = createRuleContext();
  return {
    getGatewayKind: () => 1,
    getIsProgrammableGateway: () => false,
    getToolTable: () => undefined,
    isToolSelectionDisabled: () => false,
    getToolSelectionTip: () => '',
    requiresShorterToolName: () => false,
    handleToolNameClick: vi.fn(),
    handleEditToolName: vi.fn(),
    handleConfirmToolName: vi.fn(),
    handleCancelToolName: vi.fn(),
    toolNameRowData: ruleContext.toolNameRowData,
    toolNameRef: ref<unknown>(),
    toolNameInputRef: ref<unknown>(),
    popoverConfirmRef: ref<unknown>(),
    toolNameRules: createToolNameRules(ruleContext),
    getToolNameLengthLimit: ruleContext.getToolNameLengthLimit,
    getRemainingToolNameCharacters: ruleContext.getRemainingToolNameCharacters,
  } as unknown as IMcpToolTableColumnsContext;
};

describe('views/mcp-server/components/mcp-server-table-columns', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe('createToolNameRules', () => {
    it('校验必填、长度上限与允许的字符格式', () => {
      const rules = createToolNameRules(createRuleContext({ limit: 5 })).tool_name;

      expect(rules[0]).toMatchObject({
        required: true,
        trigger: 'blur',
      });
      const lengthValidator = rules[1].validator as (value: string) => boolean;
      const formatValidator = rules[2].validator as (value: string) => boolean;

      expect(lengthValidator('abc')).toBe(true);
      expect(lengthValidator('abcdef')).toBe(false);
      expect(formatValidator('abc-def_1.2')).toBe(true);
      expect(formatValidator('-abc')).toBe(false);
      expect(formatValidator('abc-')).toBe(false);
    });

    it('工具名称不可重复，但忽略当前正在编辑的行', () => {
      const resourceList = [
        createTool({
          id: 1,
          name: 'get_user',
          tool_name: 'dup',
        }),
        createTool({
          id: 2,
          name: 'list_user',
          tool_name: 'dup',
        }),
      ];
      const rules = createToolNameRules(createRuleContext({ resourceList })).tool_name;
      const duplicateValidator = rules[3].validator as (value: string) => boolean;

      expect(duplicateValidator('dup')).toBe(false);
      expect(duplicateValidator(' unique ')).toBe(true);

      const currentRowRules = createToolNameRules(createRuleContext({
        resourceList: [resourceList[0]],
        toolNameRowData: {
          id: 1,
        },
      })).tool_name;
      const currentRowValidator = currentRowRules[3].validator as (value: string) => boolean;

      expect(currentRowValidator('dup')).toBe(true);
    });
  });

  it('工具表格列包含资源名称、工具名称、请求方法、请求路径与描述', () => {
    const columns = createToolTableColumns(createColumnsContext());

    expect(columns.map(column => column.colKey)).toEqual([
      'name',
      'tool_name',
      'method',
      'path',
      'description',
    ]);
    expect(columns[2].filter).toMatchObject({
      type: 'multiple',
      showConfirmAndReset: true,
      resetValue: [],
    });
    expect(columns[2].filter?.list?.[0]).toEqual({
      label: 'All',
      checkAll: true,
    });
    expect(columns[2].filter?.list?.length).toBeGreaterThan(1);
  });

  it('Prompt 表格列仅展示名称与公开/私有标签', () => {
    const columns = createPromptTableColumns({
      getPromptTable: () => undefined,
    });

    expect(columns.map(column => column.colKey)).toEqual(['name']);
  });

  it('私有 Prompt 提示表格列展示 Prompt 名称', () => {
    const [column] = createPrivatePromptColumns();
    const prompt = {
      name: 'weather_prompt',
    } as IMCPServerPrompt;

    expect(column.colKey).toBe('name');
    expect(column.ellipsis).toBe(true);
    expect((column.cell as (_h: unknown, context: { row: IMCPServerPrompt }) => string)(null, {
      row: prompt,
    })).toBe('weather_prompt');
    expect((column.cell as (_h: unknown, context: { row: IMCPServerPrompt }) => string)(null, {
      row: {} as IMCPServerPrompt,
    })).toBe('--');
  });
});
