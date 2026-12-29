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
import { DEFAULT_MCP_FORM_DATA } from '../mcp-server-form-defaults';

describe('views/mcp-server/components/mcp-server-form-defaults', () => {
  it('提供创建/编辑 MCP Server 表单的完整默认值', () => {
    expect(DEFAULT_MCP_FORM_DATA).toEqual({
      name: '',
      title: '',
      url: '',
      description: '',
      protocol_type: 'streamable_http',
      stage_id: 0,
      is_public: true,
      oauth2_public_client_enabled: false,
      oauth2_personal_client_enabled: false,
      raw_response_enabled: true,
      permission_auto_approve_enabled: false,
      labels: [],
      categories: [],
    });
  });

  it('协议默认使用 streamable_http 且 OAuth 开关默认关闭', () => {
    expect(DEFAULT_MCP_FORM_DATA.protocol_type).toBe('streamable_http');
    expect(DEFAULT_MCP_FORM_DATA.oauth2_public_client_enabled).toBe(false);
    expect(DEFAULT_MCP_FORM_DATA.oauth2_personal_client_enabled).toBe(false);
    expect(DEFAULT_MCP_FORM_DATA.raw_response_enabled).toBe(true);
    expect(DEFAULT_MCP_FORM_DATA.permission_auto_approve_enabled).toBe(false);
  });
});
