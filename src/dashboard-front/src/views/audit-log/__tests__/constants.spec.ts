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
import type { AuditOpObjectType } from '@/services/types/gateway/audit';
import { AUDIT_OPTIONS } from '../constants';

const EXPECTED_OP_OBJECT_TYPES: AuditOpObjectType[] = [
  'gateway',
  'stage',
  'backend',
  'stage_backend',
  'resource',
  'resource_version',
  'release',
  'gateway_label',
  'plugin',
  'resource_doc',
  'mcp_server',
  'mcp_server_permission',
  'permission',
  'skill',
];

describe('audit-log/constants', () => {
  it('OPObjectType 覆盖后端全部 14 类操作对象且无重复项或空文案', () => {
    const values = AUDIT_OPTIONS.OPObjectType.map(item => item.value);

    expect(new Set(values).size).toBe(values.length);
    expect([...values].sort()).toEqual([...EXPECTED_OP_OBJECT_TYPES].sort());

    for (const item of AUDIT_OPTIONS.OPObjectType) {
      expect(item.name.trim()).not.toBe('');
    }
  });

  it('包含补齐的 stage_backend、mcp_server_permission、skill 及对齐后的 gateway_label 文案', () => {
    const optionMap = new Map(AUDIT_OPTIONS.OPObjectType.map(item => [item.value, item.name]));

    expect(optionMap.get('stage_backend')).toBe('环境后端配置');
    expect(optionMap.get('mcp_server_permission')).toBe('MCP Server 应用权限');
    expect(optionMap.get('skill')).toBe('Skill');
    expect(optionMap.get('gateway_label')).toBe('网关标签');
  });
});
