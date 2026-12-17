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

import {
  analyzeLocaleMessage,
  checkSourceI18nKeys,
  compareLocales,
  extractI18nCallsFromSource,
  extractStaticI18nCallsFromSource,
  parseJsonWithLocations,
} from '../check-i18n.mjs';

const tempDirs: string[] = [];

function createTempSrc(files: Record<string, string>): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'apigw-i18n-'));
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

describe('scripts/check-i18n', () => {
  describe('词条包解析与对齐校验（parseJsonWithLocations / compareLocales）', () => {
    it('两份词条包 key、嵌套层级、带点 key 与行号完全一致时通过', () => {
      const cnRaw = [
        '{',
        '  "确认": "确认",',
        '  "foo.bar": "点号键",',
        '  "nested": {',
        '    "title": "标题"',
        '  }',
        '}',
      ].join('\n');
      const enRaw = [
        '{',
        '  "确认": "Confirm",',
        '  "foo.bar": "Dot Key",',
        '  "nested": {',
        '    "title": "Title"',
        '  }',
        '}',
      ].join('\n');

      const cn = parseJsonWithLocations(cnRaw);
      const en = parseJsonWithLocations(enRaw);
      expect(cn.duplicates).toEqual([]);
      expect(en.duplicates).toEqual([]);
      expect(compareLocales(cn, en)).toEqual([]);
    });

    it('检测同对象重复 key、缺失/多余 key 以及行号错位', () => {
      const cnRaw = [
        '{',
        '  "A": "甲",',
        '  "A": "重复甲",',
        '  "B": "乙",',
        '  "D": "丁"',
        '}',
      ].join('\n');
      const enRaw = [
        '{',
        '  "C": "C",',
        '  "D": "D",',
        '  "A": "A"',
        '}',
      ].join('\n');

      const errors = compareLocales(parseJsonWithLocations(cnRaw), parseJsonWithLocations(enRaw));
      expect(errors).toEqual(expect.arrayContaining([
        expect.stringContaining('cn.json 存在重复 key "A"'),
        expect.stringContaining('en.json 缺失词条 "B"'),
        expect.stringContaining('cn.json 缺失词条 "C"'),
        expect.stringContaining('词条行号不一致'),
      ]));
    });

    it('检测非法 vue-i18n 消息语法与中英文插值占位符不一致，并放行合法转义与占位符调序', () => {
      expect(analyzeLocaleMessage('变量包含在{\'{\'}和{\'}\'}与{\'|\'}中')).toEqual({
        syntaxErrors: [],
        placeholders: [],
      });
      expect(analyzeLocaleMessage('包含 <code>{name}</code> 与 {0}')).toEqual({
        syntaxErrors: [],
        placeholders: ['{0}', '{name}'],
      });

      const cnRaw = [
        '{',
        '  "合法调序": "由 {user} 于 {time} 发布",',
        '  "占位符失配": "共 {count} 条（{type}）",',
        '  "坏语法": "变量在{}中，如/{env.type}"',
        '}',
      ].join('\n');
      const enRaw = [
        '{',
        '  "合法调序": "Published at {time} by {user}",',
        '  "占位符失配": "Total {total} items",',
        '  "坏语法": "In {}, e.g. /{env.type}"',
        '}',
      ].join('\n');

      const errors = compareLocales(parseJsonWithLocations(cnRaw), parseJsonWithLocations(enRaw));
      expect(errors.some(err => err.includes('合法调序'))).toBe(false);
      expect(errors).toEqual(expect.arrayContaining([
        expect.stringContaining('词条 "占位符失配"（第 3 行）中英文插值占位符不一致'),
        expect.stringContaining('cn.json 第 4 行词条 "坏语法" 消息语法错误'),
        expect.stringContaining('en.json 第 4 行词条 "坏语法" 消息语法错误'),
      ]));
    });
  });

  describe('真实 SFC / TS / TSX AST 静态 i18n 提取（extractStaticI18nCallsFromSource / checkSourceI18nKeys）', () => {
    it('准确提取模板插值、属性绑定、事件处理与脚本中的静态 key，并忽略注释与动态拼接', () => {
      const vueSource = [
        '<template>',
        '  <!-- {{ t("模板注释内不计入") }} -->',
        '  <div',
        '    :title="t(\'绑定标题\')"',
        '    @click="notify($t(\'事件提示\'))"',
        '  >',
        '    {{ t("插值正文") }}',
        '    {{ $t("全局正文") }}',
        '    {{ t(dynamicKey) }}',
        '    <I18nT keypath="组件静态词条" />',
        '    <i18n-t :keypath="\'组件绑定词条\'" />',
        '    <I18nT :keypath="dynamicKey" />',
        '  </div>',
        '</template>',
        '<script setup lang="ts">',
        '// t("脚本注释不计入")',
        'import i18n from \'@/locales\';',
        'const a = t(\'脚本静态\');',
        'const b = i18n.global.t(`无插值模板`);',
        'const c = t(`动态_${a}`);',
        '</script>',
      ].join('\n');

      const extracted = extractI18nCallsFromSource(vueSource, 'src/views/Demo.vue');
      expect(extracted.calls.map(c => c.key)).toEqual([
        '绑定标题',
        '事件提示',
        '插值正文',
        '全局正文',
        '组件静态词条',
        '组件绑定词条',
        '脚本静态',
        '无插值模板',
      ]);
      expect(extracted.dynamicCalls.map(c => c.expression)).toEqual([
        't(dynamicKey)',
        '<I18nT :keypath="dynamicKey" />',
        't(`动态_${a}`)',
      ]);
      expect(extractStaticI18nCallsFromSource(vueSource, 'src/views/Demo.vue')).toEqual(extracted.calls);
    });

    it('扫描目录并精准报告缺失词条与动态翻译调用，跳过 __tests__ 与 .spec.ts', () => {
      const srcDir = createTempSrc({
        'views/Demo.vue': '<template><div>{{ t("存在词条") }}{{ t("缺失词条") }}{{ t(cond ? "存在词条" : "缺失词条") }}</div></template>',
        'utils/helper.ts': 'export const label = (name: string) => `${i18n.global.t("存在词条")}:${t(`删除${name}`)}`;',
        'utils/__tests__/helper.spec.ts': 'export const ignored = t("测试中忽略的词条");',
      });
      const locale = parseJsonWithLocations('{\n  "存在词条": "存在词条"\n}');

      const result = checkSourceI18nKeys(srcDir, locale.entries);
      expect(result.fileCount).toBe(2);
      expect(result.totalCalls).toBe(3);
      expect(result.missing).toHaveLength(1);
      expect(result.missing[0].key).toBe('缺失词条');
      expect(result.dynamicCalls).toHaveLength(2);
      expect(result.dynamicCalls.map(item => item.expression)).toEqual(expect.arrayContaining([
        't(cond ? "存在词条" : "缺失词条")',
        't(`删除${name}`)',
      ]));
    });
  });
});
