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

import { describe, expect, it } from 'vitest';
import type { ISearchSelectFilter } from '@/types/common';
import type { IMCPServerPrompt } from '@/types/mcp-server';
import { filterMcpPrompts } from '../mcp-server-prompt-filter';

const createPrompt = (overrides: Partial<IMCPServerPrompt> = {}): IMCPServerPrompt => ({
  id: 1,
  name: 'weather_prompt',
  code: 'weather',
  content: '查询天气',
  updated_by: 'alice',
  is_public: true,
  labels: ['weather'],
  ...overrides,
});

const createFilter = (
  id: string,
  values: Array<string | number>,
): ISearchSelectFilter => ({
  id,
  name: id,
  values: values.map(value => ({
    id: value,
    name: String(value),
  })),
});

describe('views/mcp-server/components/mcp-server-prompt-filter', () => {
  const prompts = [
    createPrompt(),
    createPrompt({
      id: 2,
      name: 'order_prompt',
      code: 'order-query',
      content: '查询订单信息',
      updated_by: 'bob',
      is_public: false,
      labels: ['order'],
    }),
    createPrompt({
      id: 3,
      name: 'Weather_Alert',
      code: 'alert',
      content: '报警通知',
      labels: [],
    }),
  ];

  it('无筛选条件时返回全部 Prompt', () => {
    expect(filterMcpPrompts(prompts, [])).toEqual(prompts);
  });

  it('中英文名筛选同时匹配 name 与 code，且忽略大小写', () => {
    expect(filterMcpPrompts(prompts, [createFilter('name', ['weather'])])).toEqual([
      prompts[0],
      prompts[2],
    ]);
    expect(filterMcpPrompts(prompts, [createFilter('name', ['ORDER-QUERY'])])).toEqual([
      prompts[1],
    ]);
  });

  it('内容与修改人筛选忽略大小写', () => {
    expect(filterMcpPrompts(prompts, [createFilter('content', ['订单'])])).toEqual([prompts[1]]);
    expect(filterMcpPrompts(prompts, [createFilter('updated_by', ['ALICE'])])).toEqual([
      prompts[0],
      prompts[2],
    ]);
  });

  it('标签筛选命中任意一个已选标签即可', () => {
    expect(filterMcpPrompts(prompts, [createFilter('labels', ['order', 'weather'])])).toEqual([
      prompts[0],
      prompts[1],
    ]);
    expect(filterMcpPrompts(prompts, [createFilter('labels', ['weather'])])).toEqual([prompts[0]]);
  });

  it('多个筛选条件之间按且关系组合', () => {
    expect(filterMcpPrompts(prompts, [
      createFilter('name', ['prompt']),
      createFilter('updated_by', ['bob']),
    ])).toEqual([prompts[1]]);
  });

  it('Prompt 数据为空时返回空数组', () => {
    expect(filterMcpPrompts([], [createFilter('name', ['weather'])])).toEqual([]);
  });
});
