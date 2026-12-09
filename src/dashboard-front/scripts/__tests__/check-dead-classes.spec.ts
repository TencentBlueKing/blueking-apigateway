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
import { presetWind4 } from 'unocss';
import { afterEach, describe, expect, it } from 'vitest';

import {
  checkDeadClasses,
  extractDomAndTestClassesFromSource,
  extractDynamicClassTokens,
  extractScssClasses,
  stripCssComments,
} from '../check-dead-classes.mjs';

const tempDirs: string[] = [];

function createFixtureProject(files: Record<string, string>): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'apigw-dead-classes-'));
  tempDirs.push(dir);
  for (const [relPath, content] of Object.entries(files)) {
    const fullPath = path.join(dir, relPath);
    fs.mkdirSync(path.dirname(fullPath), { recursive: true });
    fs.writeFileSync(fullPath, content, 'utf8');
  }
  return dir;
}

const TEST_UNO_CONFIG = {
  blocklist: ['collapse'],
  presets: [
    presetWind4({
      preflights: {
        reset: false,
      },
    }),
  ],
};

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

describe('scripts/check-dead-classes', () => {
  describe('CSS 注释剥离（stripCssComments）', () => {
    it('剥离块注释与单行注释，同时保留协议 URL、协议相对 URL 与引号内斜杠', () => {
      const css = [
        '/* 块注释 .ghost-block {} */',
        '.hero {',
        '  background-image: url(https://cdn.example.com/a.png);',
        '  mask-image: url(//cdn.example.com/b.png); // 行尾注释 .ghost-inline {}',
        '  content: "//not-a-comment";',
        '}',
        '.after-url { color: #313238; }',
      ].join('\n');

      const cleaned = stripCssComments(css);
      expect(cleaned).not.toContain('ghost-block');
      expect(cleaned).not.toContain('ghost-inline');
      expect(cleaned).toContain('url(https://cdn.example.com/a.png)');
      expect(cleaned).toContain('url(//cdn.example.com/b.png);');
      expect(cleaned).toContain('content: "//not-a-comment"');
      expect(cleaned).toContain('.after-url');

      // 同行内 url(//...) 之后紧跟的其他选择器也不得被截断
      const singleLine = '.a { background: url(//cdn.example.com/a.png); } .b { color: red; }';
      const { allClasses } = extractScssClasses(singleLine);
      expect(allClasses.has('a')).toBe(true);
      expect(allClasses.has('b')).toBe(true);
    });
  });

  describe('SCSS 类选择器展开与 :deep() 作用域（extractScssClasses）', () => {
    it('正确展开 &-suffix / &__elem / &--mod 且不将 :deep() 前导父容器类误加入 deepClasses', () => {
      const scss = `
        .card {
          &-header { color: #313238; }
          &__title { font-weight: 700; }
          &--active { border-color: #3a84ff; }
        }
        .parent-box :deep(.child-inner) {
          .grand-child { color: #63656e; }
        }
        .slot-host {
          :slotted(.slot-item) { padding: 4px; }
        }
      `;

      const { allClasses, deepClasses } = extractScssClasses(scss);
      expect(allClasses.has('card')).toBe(true);
      expect(allClasses.has('card-header')).toBe(true);
      expect(allClasses.has('card__title')).toBe(true);
      expect(allClasses.has('card--active')).toBe(true);
      expect(allClasses.has('parent-box')).toBe(true);

      // :deep() / :slotted() 内部目标类进入 deepClasses，前导父容器类绝不泄漏
      expect(deepClasses.has('child-inner')).toBe(true);
      expect(deepClasses.has('grand-child')).toBe(true);
      expect(deepClasses.has('slot-item')).toBe(true);
      expect(deepClasses.has('parent-box')).toBe(false);
      expect(deepClasses.has('slot-host')).toBe(false);
    });
  });

  describe('动态 class 表达式 AST 提取（extractDynamicClassTokens）', () => {
    it('提取数组/对象/三元/逻辑运算与模板字符串边界插值中的确定性类名，跳过动态拼接与函数入参', () => {
      expect(extractDynamicClassTokens('[\'base-cls\', isActive ? \'is-active\' : \'is-idle\', { \'is-open\': open }]'))
        .toEqual(['base-cls', 'is-active', 'is-idle', 'is-open']);

      // 模板字符串中位于 token 边界的插值分支必须被提取（M2）
      expect(extractDynamicClassTokens('`span-name ${expanded ? \'is-expanded\' : \'\'} ${ok && \'show-icon\'}`'))
        .toEqual(['span-name', 'is-expanded', 'show-icon']);

      // 紧贴前后缀或紧贴相邻插值的动态拼接必须保守跳过，不产生残词误报
      expect(extractDynamicClassTokens('`flex max-h-${height}px icon-${name} ${prefix}${suffix} ${ok ? \'a\' : \'b\'}-end`'))
        .toEqual(['flex']);

      // 函数调用参数不得被误识别为类名
      expect(extractDynamicClassTokens('getClass(\'not-a-class\', flag ? \'still-arg\' : \'arg2\')'))
        .toEqual([]);
    });
  });

  describe('DOM 与测试/BDD 选择器精准提取（extractDomAndTestClassesFromSource）', () => {
    it('测试文件仅提取明确选择器 API 中的类名，普通属性访问与域名不进入白名单（M1）', () => {
      const testSource = `
        import { describe, expect, it } from 'vitest';
        describe('demo', () => {
          it('asserts properties and selectors', async () => {
            const url = 'https://example.com/api/v1/demo.json';
            const result = { reviewghost: true, value: 1, title: 'ok' };
            expect(result.reviewghost).toBe(true);
            expect(result.value).toBe(1);
            expect(result.title).toBe('ok');
            expect(url).toContain('example.com');

            const closeBtn = document.querySelector('.agent-market-banner .banner-close');
            const card = page.locator('div.card-item > .card-action');
            const link = page.locator('a[href="https://domain.org/file.pdf"].doc-link');
            const dynamicRow = page.locator(\`.row-\${id} .cell-action\`);
            const wrapperEl = wrapper.find('.vtu-target');
            expect(wrapperEl.classes()).toContain('via-classes');
            expect(wrapperEl).toHaveClass('via-to-have-class');
            closeBtn?.classList.add('toggled-cls');
            return [card, link, dynamicRow];
          });
        });
      `;

      const extracted = extractDomAndTestClassesFromSource(testSource, 'src/views/__tests__/demo.spec.ts', true);

      // 真实选择器钩子必须保留
      expect(extracted.has('agent-market-banner')).toBe(true);
      expect(extracted.has('banner-close')).toBe(true);
      expect(extracted.has('card-item')).toBe(true);
      expect(extracted.has('card-action')).toBe(true);
      expect(extracted.has('doc-link')).toBe(true);
      expect(extracted.has('cell-action')).toBe(true);
      expect(extracted.has('vtu-target')).toBe(true);
      expect(extracted.has('via-classes')).toBe(true);
      expect(extracted.has('via-to-have-class')).toBe(true);
      expect(extracted.has('toggled-cls')).toBe(true);

      // 普通属性访问、方法名、域名与属性选择器内的后缀绝不得混入
      expect(extracted.has('reviewghost')).toBe(false);
      expect(extracted.has('value')).toBe(false);
      expect(extracted.has('title')).toBe(false);
      expect(extracted.has('toBe')).toBe(false);
      expect(extracted.has('locator')).toBe(false);
      expect(extracted.has('com')).toBe(false);
      expect(extracted.has('org')).toBe(false);
      expect(extracted.has('pdf')).toBe(false);
      expect(extracted.has('json')).toBe(false);
      expect(extracted.has('row-')).toBe(false);
    });
  });

  describe('端到端隔离夹具校验（checkDeadClasses）', () => {
    it('放行 UnoCSS、局部样式、<style src>、父子透传/:deep()、真实测试钩子与 check-classes-ignore', async () => {
      const rootDir = createFixtureProject({
        'src/components/ChildCard.vue': `
          <template>
            <div class="child-root child-deep-target">
              <slot />
            </div>
          </template>
          <style lang="scss" scoped>
          .child-root { color: #313238; }
          .passthrough-cls { margin: 8px; }
          :deep(.slot-styled) { padding: 4px; }
          </style>
        `,
        'src/views/table.scss': '.external-style { display: flex; }',
        'src/views/Demo.vue': `
          <template>
            <div class="flex items-center p-16px external-style test-hook-btn">
              <ChildCard class="passthrough-cls">
                <span class="slot-styled">ok</span>
              </ChildCard>
              <!-- check-classes-ignore -->
              <span class="runtime-external-hook" />
            </div>
          </template>
          <script setup lang="ts">
          import ChildCard from '@/components/ChildCard.vue';
          </script>
          <style lang="scss" scoped src="./table.scss"></style>
          <style lang="scss" scoped>
          :deep(.child-deep-target) { font-size: 12px; }
          </style>
        `,
        'src/views/__tests__/demo.browser.spec.ts': `
          export function clickHook() {
            document.querySelector('.test-hook-btn')?.click();
          }
        `,
      });

      const result = await checkDeadClasses({
        rootDir,
        unoConfig: TEST_UNO_CONFIG,
        includeThirdParty: false,
      });

      expect(result.violations).toEqual([]);
      expect(result.fileCount).toBe(2);
    });

    it('拦截测试普通属性同名死 class（M1）、TSX 模板字符串插值死 class（M2）与 UnoCSS blocklist 类名', async () => {
      const rootDir = createFixtureProject({
        'src/views/Demo.vue': `
          <template>
            <div class="reviewghost com collapse">
              <span :class="\`flex \${active ? 'dead-tpl-branch' : ''}\`" />
            </div>
          </template>
          <script setup lang="ts">
          const active = true;
          </script>
        `,
        'src/views/Render.tsx': `
          export function renderBox(active: boolean, height: number) {
            return (
              <div class={\`flex max-h-\${height}px \${active ? 'tsx-dead-branch' : ''}\`}>
                {/* check-classes-ignore */}
                <span class="ignored-tsx-hook" />
              </div>
            );
          }
        `,
        'src/views/__tests__/demo.spec.ts': `
          export function verify(result: { reviewghost: boolean }) {
            const site = 'https://example.com';
            return result.reviewghost && Boolean(site);
          }
        `,
        'bdd/cases/demo.md': '打开页面访问 example.com 并校验 .reviewghost 字段',
      });

      const result = await checkDeadClasses({
        rootDir,
        bddDir: path.join(rootDir, 'bdd'),
        unoConfig: TEST_UNO_CONFIG,
        includeThirdParty: false,
      });

      const reportedClasses = result.violations.map(v => `${v.file}:${v.cls}`);
      expect(reportedClasses).toEqual([
        'src/views/Demo.vue:reviewghost',
        'src/views/Demo.vue:com',
        'src/views/Demo.vue:collapse',
        'src/views/Demo.vue:dead-tpl-branch',
        'src/views/Render.tsx:tsx-dead-branch',
      ]);
    });
  });
});
