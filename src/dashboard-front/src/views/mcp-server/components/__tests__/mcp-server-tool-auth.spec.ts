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
import type { IMCPSelections } from '@/types/mcp-server';
import { getMcpToolAuthConfig } from '../mcp-server-tool-auth';

const createPayload = (config?: unknown): IMCPSelections => ({
  name: 'get_user',
  contexts: {
    resource_auth: {
      config,
    },
  },
}) as unknown as IMCPSelections;

describe('views/mcp-server/components/mcp-server-tool-auth', () => {
  it('解析对象形式的鉴权配置', () => {
    expect(getMcpToolAuthConfig(createPayload({
      auth_verified_required: true,
      app_verified_required: true,
      resource_perm_required: false,
    }))).toEqual({
      auth_verified_required: true,
      app_verified_required: true,
      resource_perm_required: false,
    });
  });

  it('解析 JSON 字符串形式的鉴权配置', () => {
    expect(getMcpToolAuthConfig(createPayload(JSON.stringify({
      auth_verified_required: false,
      app_verified_required: true,
      resource_perm_required: true,
    })))).toEqual({
      auth_verified_required: false,
      app_verified_required: true,
      resource_perm_required: true,
    });
  });

  it('配置缺失字段时按未开启处理', () => {
    expect(getMcpToolAuthConfig(createPayload({
      app_verified_required: true,
    }))).toEqual({
      auth_verified_required: false,
      app_verified_required: true,
      resource_perm_required: false,
    });
  });

  it('配置非法 JSON 或为空时全部按未开启处理', () => {
    expect(getMcpToolAuthConfig(createPayload('{invalid'))).toEqual({
      auth_verified_required: false,
      app_verified_required: false,
      resource_perm_required: false,
    });
    expect(getMcpToolAuthConfig({
      name: 'get_user',
    })).toEqual({
      auth_verified_required: false,
      app_verified_required: false,
      resource_perm_required: false,
    });
  });
});
