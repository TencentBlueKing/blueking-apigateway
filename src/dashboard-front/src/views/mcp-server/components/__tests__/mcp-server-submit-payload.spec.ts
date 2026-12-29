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
import {
  type IMCPServerSubmitSource,
  buildMcpServerCreatePayload,
  buildMcpServerUpdatePayload,
} from '../mcp-server-submit-payload';

const createSubmitSource = (overrides: Partial<IMCPServerSubmitSource> = {}): IMCPServerSubmitSource => ({
  formData: {
    name: 'weather',
    title: '天气服务',
    description: '查询天气信息的 MCP 服务',
    stage_id: 2,
    is_public: true,
    oauth2_public_client_enabled: true,
    oauth2_personal_client_enabled: false,
    raw_response_enabled: true,
    permission_auto_approve_enabled: true,
    labels: ['weather'],
    categories: ['official', 'hidden-category'],
    protocol_type: 'streamable_http',
    url: 'https://example.com/api/mcp/',
  },
  toolSelections: [
    {
      name: 'get_weather',
      tool_name: 'getWeather',
    },
    {
      name: 'list_city',
    },
  ],
  promptSelections: [
    {
      id: 1,
      name: 'weather-prompt',
      code: 'weather_prompt',
      is_public: false,
    },
  ],
  categoriesList: [
    {
      id: 101,
      name: 'official',
      display_name: '官方',
    },
    {
      id: 102,
      name: 'other',
      display_name: '其他',
    },
  ],
  hiddenCategoriesList: [
    {
      id: 201,
      name: 'hidden-category',
      display_name: '隐藏分类',
    },
  ],
  isPromptEnabled: true,
  ...overrides,
});

describe('views/mcp-server/components/mcp-server-submit-payload', () => {
  it('创建提交体按工具顺序生成资源名与工具名，并透传分类、OAuth、协议与展示字段', () => {
    const payload = buildMcpServerCreatePayload(createSubmitSource(), 'demo-prod-weather');

    expect(payload).toEqual({
      name: 'demo-prod-weather',
      title: '天气服务',
      description: '查询天气信息的 MCP 服务',
      stage_id: 2,
      is_public: true,
      oauth2_public_client_enabled: true,
      oauth2_personal_client_enabled: false,
      raw_response_enabled: true,
      permission_auto_approve_enabled: true,
      labels: ['weather'],
      protocol_type: 'streamable_http',
      resource_names: ['get_weather', 'list_city'],
      tool_names: ['getWeather', 'list_city'],
      prompts: [
        {
          id: 1,
          name: 'weather-prompt',
          code: 'weather_prompt',
          is_public: false,
        },
      ],
      category_ids: [101, 201],
    });
    expect('url' in payload).toBe(false);
    expect('categories' in payload).toBe(false);
  });

  it('编辑提交体仅包含允许变更的字段，不透传 name、stage_id、url 等不可变字段', () => {
    const payload = buildMcpServerUpdatePayload(createSubmitSource({
      formData: {
        ...createSubmitSource().formData,
        name: 'ignored-name',
        stage_id: 9,
        url: 'https://example.com/ignored/',
      },
    }));

    expect(payload).toEqual({
      resource_names: ['get_weather', 'list_city'],
      tool_names: ['getWeather', 'list_city'],
      prompts: [
        {
          id: 1,
          name: 'weather-prompt',
          code: 'weather_prompt',
          is_public: false,
        },
      ],
      category_ids: [101, 201],
      title: '天气服务',
      description: '查询天气信息的 MCP 服务',
      is_public: true,
      oauth2_public_client_enabled: true,
      oauth2_personal_client_enabled: false,
      raw_response_enabled: true,
      permission_auto_approve_enabled: true,
      protocol_type: 'streamable_http',
      labels: ['weather'],
    });
    expect('name' in payload).toBe(false);
    expect('stage_id' in payload).toBe(false);
    expect('url' in payload).toBe(false);
    expect('categories' in payload).toBe(false);
  });

  it('提示模板功能关闭时创建与编辑提交体都不携带 prompts', () => {
    const source = createSubmitSource({ isPromptEnabled: false });
    const createPayload = buildMcpServerCreatePayload(source, 'demo-prod-weather');
    const updatePayload = buildMcpServerUpdatePayload(source);

    expect('prompts' in createPayload).toBe(false);
    expect('prompts' in updatePayload).toBe(false);
  });

  it('隐藏分类保留且不与已选可视分类重复', () => {
    const source = createSubmitSource({
      categoriesList: [
        {
          id: 101,
          name: 'official',
          display_name: '官方',
        },
        {
          id: 201,
          name: 'hidden-category',
          display_name: '隐藏分类',
        },
      ],
      hiddenCategoriesList: [
        {
          id: 201,
          name: 'hidden-category',
          display_name: '隐藏分类',
        },
        {
          id: 202,
          name: 'hidden-only',
          display_name: '仅隐藏分类',
        },
      ],
    });

    const createPayload = buildMcpServerCreatePayload(source, 'demo-prod-weather');
    const updatePayload = buildMcpServerUpdatePayload(source);

    expect(createPayload.category_ids).toEqual([101, 201, 202]);
    expect(updatePayload.category_ids).toEqual([101, 201, 202]);
  });
});
