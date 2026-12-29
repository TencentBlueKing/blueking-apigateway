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
  type IResourceDetailForm,
  buildResourceDetailSavePayload,
  normalizeResourceOpenApiSchema,
} from '../resource-save-payload';

const createDetailForm = (overrides: Partial<IResourceDetailForm> = {}): IResourceDetailForm => ({
  id: 101,
  name: 'get_users',
  is_deprecated: false,
  deprecated_note: '',
  description: '查询用户列表',
  description_en: 'List users',
  kind: 'standard',
  method: 'GET',
  path: '/api/v1/users/',
  match_subpath: true,
  enable_websocket: true,
  is_public: true,
  allow_apply_permission: true,
  auth_config: {
    auth_verified_required: true,
    app_verified_required: true,
    resource_perm_required: true,
  },
  backend: {
    id: 12,
    config: {
      path: '/backend/users/',
      path_copy: '/backend/users/',
      method: 'GET',
      match_subpath: true,
      timeout: 30,
    },
  },
  labels: [],
  label_ids: [1, 2],
  path_copy: '/api/v1/users/',
  match_subpath_copy: true,
  released_stages: [],
  openapi_schema: {
    version: 'OpenAPIV3.0',
    none_schema: false,
    parameters: [
      {
        name: 'page',
        in: 'query',
        schema: { type: 'integer' },
      },
    ],
  },
  ...overrides,
});

describe('views/resource-management/settings/components/resource-save-payload', () => {
  it('AI 模型代理资源清空提交体 backend.config 并剔除普通代理字段，同时不污染原表单对象', () => {
    const form = createDetailForm({
      kind: 'ai',
      method: 'POST',
    });

    const payload = buildResourceDetailSavePayload(form, true);

    expect(payload.kind).toBe('ai');
    expect(payload.backend).toEqual({
      id: 12,
      config: {},
    });
    expect('enable_websocket' in payload).toBe(false);
    expect('match_subpath' in payload).toBe(false);
    expect('openapi_schema' in payload).toBe(false);
    // 关键保障：原始表单对象的 backend.config 保持原样，不被清空污染
    expect(form.backend.config).toEqual({
      path: '/backend/users/',
      path_copy: '/backend/users/',
      method: 'GET',
      match_subpath: true,
      timeout: 30,
    });
  });

  it('非 AI 网关保存普通资源时保留完整后端配置（含数值型 timeout）并剥离 kind 字段', () => {
    const form = createDetailForm({ kind: 'standard' });

    const payload = buildResourceDetailSavePayload(form, false);

    expect('kind' in payload).toBe(false);
    expect(payload.match_subpath).toBe(true);
    expect(payload.enable_websocket).toBe(true);
    expect(payload.backend.config.timeout).toBe(30);
    expect(typeof payload.backend.config.timeout).toBe('number');
    expect(payload.backend.config).not.toBe(form.backend.config);
    expect(payload.openapi_schema).toEqual({
      version: 'OpenAPIV3.0',
      parameters: [
        {
          name: 'page',
          in: 'query',
          schema: { type: 'integer' },
        },
      ],
    });
  });

  it.each([
    ['仅含孤立 version（导入无参资源）', { version: 'OpenAPIV3.0' }],
    ['仅含空 parameters 数组（手建无参资源）', { parameters: [] }],
    ['含 version、none_schema=false 与空 parameters', {
      version: '3.0.0',
      none_schema: false,
      parameters: [],
    }],
    ['含空 responses 对象', {
      version: 'OpenAPIV3.0',
      responses: {},
    }],
  ])('空 Schema 归一化：%s 返回空对象，避免触发后端校验报错', (_label, schema) => {
    const form = createDetailForm({ openapi_schema: schema });

    const payload = buildResourceDetailSavePayload(form, false);

    expect(payload.openapi_schema).toEqual({});
  });

  it('将详情返回的 requestBody 映射为更新接口约定的 request_body，并保留协议版本且不污染原表单', () => {
    const requestBody = {
      required: true,
      content: {
        'application/json': {
          schema: {
            type: 'object',
            properties: {
              name: { type: 'string' },
            },
          },
        },
      },
    };
    const form = createDetailForm({
      openapi_schema: {
        version: 'OpenAPIV3.1',
        requestBody,
      },
    });

    const payload = buildResourceDetailSavePayload(form, false);

    expect(payload.openapi_schema).toEqual({
      version: 'OpenAPIV3.1',
      request_body: requestBody,
    });
    expect(payload.openapi_schema).not.toHaveProperty('requestBody');
    // 原表单状态保持 requestBody，不影响详情抽屉展示
    expect(form.openapi_schema?.requestBody).toEqual(requestBody);
  });

  it('仅配置响应参数时保留 responses 与 version，并剔除空 parameters', () => {
    const responses = {
      200: {
        description: 'OK',
      },
    };

    expect(normalizeResourceOpenApiSchema({
      version: 'OpenAPIV3.0',
      parameters: [],
      responses,
    })).toEqual({
      version: 'OpenAPIV3.0',
      responses,
    });
  });

  it('勾选无请求参数（none_schema=true）时保留 none_schema、responses 与 version', () => {
    const responses = {
      200: {
        description: 'OK',
      },
    };

    expect(normalizeResourceOpenApiSchema({
      version: 'OpenAPIV3.0',
      none_schema: true,
      responses,
    })).toEqual({
      version: 'OpenAPIV3.0',
      none_schema: true,
      responses,
    });
  });
});
