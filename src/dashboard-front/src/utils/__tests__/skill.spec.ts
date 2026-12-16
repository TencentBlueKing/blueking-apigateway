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
import type { ISkillCheckPackage } from '@/services/types/gateway/skill';
import {
  buildSkillInfoRows,
  compareSkillVersion,
} from '@/utils/skill';

const t = (key: string, params?: Record<string, string>) => (
  params?.field ? `${key}:${params.field}` : key
);

const createPackage = (): ISkillCheckPackage => ({
  name: 'demo',
  display_name: 'Demo Skill',
  display_name_en: null,
  description: '演示 Skill',
  tags: ['gateway'],
  version: '1.0.0',
  changelog: null,
  stage: null,
  apis: [],
});

describe('utils/skill 表格', () => {
  it('新建态按包内容生成只读表格行', () => {
    const rows = buildSkillInfoRows({
      pkg: createPackage(),
      original: null,
      idPrefix: 'g_demo_',
      isEditing: false,
      t,
    });

    expect(rows).toHaveLength(6);
    expect(rows.find(row => row.key === 'id')?.cells[0].text).toBe('g_demo_demo');
    expect(rows.find(row => row.key === 'display_name')?.cells[0].text).toBe('Demo Skill');
    expect(rows.find(row => row.key === 'tags')?.cells[0].tags).toEqual(['gateway']);
  });

  it('更新态未实质变化的字段展示无变化，标签顺序变化不算变更', () => {
    const rows = buildSkillInfoRows({
      pkg: {
        ...createPackage(),
        display_name: '发布检查',
        display_name_en: 'Release Check',
        description: '相同描述',
        version: '1.1.0',
        tags: ['只读', '资源'],
      },
      original: {
        skill_id: 'g_demo_demo',
        name: 'demo',
        display_name: '旧名称',
        display_name_en: 'Release Check',
        description: '相同描述',
        tags: ['资源', '只读'],
        version: '1.1.1',
      },
      idPrefix: 'g_demo_',
      isEditing: true,
      t,
    });
    const afterText = (key: string) => rows.find(row => row.key === key)?.cells[1].text;

    expect(afterText('id')).toBe('无变化');
    expect(afterText('display_name_en')).toBe('无变化');
    expect(afterText('description')).toBe('无变化');
    expect(afterText('tags')).toBe('无变化');
    expect(afterText('display_name')).toBe('发布检查');
    expect(afterText('version')).toBe('1.1.0');
  });

  it('三段版本号按数值大小比较而非字典序', () => {
    expect(compareSkillVersion('1.10.0', '1.2.0')).toBeGreaterThan(0);
    expect(compareSkillVersion('2.0.0', '1.99.99')).toBeGreaterThan(0);
    expect(compareSkillVersion('1.2.3', '1.2.3')).toBe(0);
    expect(compareSkillVersion('1.2.3', '1.2.4')).toBeLessThan(0);
  });
});
