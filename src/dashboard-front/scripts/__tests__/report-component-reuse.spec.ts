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

// @vitest-environment node
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';

import { analyzeComponentReuse } from '../report-component-reuse.mjs';

const tempDirs: string[] = [];

function createFixtureProject(files: Record<string, string>): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'apigw-reuse-'));
  tempDirs.push(dir);
  for (const [relPath, content] of Object.entries(files)) {
    const fullPath = path.join(dir, relPath);
    fs.mkdirSync(path.dirname(fullPath), { recursive: true });
    fs.writeFileSync(fullPath, content, 'utf8');
  }
  return dir;
}

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop();
    if (dir && fs.existsSync(dir)) {
      fs.rmSync(dir, {
        recursive: true,
        force: true,
      });
    }
  }
});

describe('scripts/report-component-reuse', () => {
  it('按消费功能模块去重统计静态 import、动态 import() 与全局注册组件，且排除组件自引用与 main.ts 注册语句', () => {
    const rootDir = createFixtureProject({
      'src/main.ts': `
        import AgIcon from '@/components/base/ag-icon/Index.vue';
        app.component('AgIcon', AgIcon);
      `,
      'src/components/base/ag-icon/Index.vue': '<template><i /></template>',
      'src/components/base/ag-table/Index.vue': `
        <template><AgIcon /></template>
        <script setup lang="ts">
        import helper from './helper';
        void helper;
        </script>
      `,
      'src/components/base/ag-table/helper.ts': 'export default 1;',
      'src/components/lonely-widget/Index.vue': '<template><div /></template>',
      'src/views/page-a/Index.vue': `
        <template><ag-icon /></template>
        <script setup lang="ts">
        import AgTable from '@/components/base/ag-table/Index.vue';
        import Lonely from '@/components/lonely-widget/Index.vue';
        void [AgTable, Lonely];
        </script>
      `,
      'src/views/page-a/SubPanel.vue': `
        <script setup lang="ts">
        import AgTable from '@/components/base/ag-table/Index.vue';
        void AgTable;
        </script>
      `,
      'src/views/page-b/Index.vue': `
        <template><AgIcon /></template>
        <script setup lang="ts">
        const loadTable = () => import('@/components/base/ag-table/Index.vue');
        void loadTable;
        </script>
      `,
    });

    const results = analyzeComponentReuse(rootDir);
    const byUnit = new Map(results.map(item => [item.unit, item]));

    expect(byUnit.get('src/components/lonely-widget')).toEqual({
      unit: 'src/components/lonely-widget',
      isGlobal: false,
      moduleCount: 1,
      modules: ['views/page-a'],
    });
    expect(byUnit.get('src/components/base/ag-table')).toEqual({
      unit: 'src/components/base/ag-table',
      isGlobal: false,
      moduleCount: 2,
      modules: ['views/page-a', 'views/page-b'],
    });
    expect(byUnit.get('src/components/base/ag-icon')).toEqual({
      unit: 'src/components/base/ag-icon',
      isGlobal: true,
      moduleCount: 3,
      modules: ['components/base/ag-table', 'views/page-a', 'views/page-b'],
    });
  });
});
