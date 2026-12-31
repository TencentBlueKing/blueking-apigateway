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
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ESLint } from 'eslint';
import { beforeAll, describe, expect, it } from 'vitest';

const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

let eslint: ESLint;
let eslintFix: ESLint;

async function lintSnippet(code: string, relFilePath: string) {
  const [result] = await eslint.lintText(code, {
    filePath: path.join(ROOT_DIR, relFilePath),
  });
  return result.messages;
}

async function lintAndFixSnippet(code: string, relFilePath: string) {
  const [result] = await eslintFix.lintText(code, {
    filePath: path.join(ROOT_DIR, relFilePath),
  });
  return result;
}

describe('eslint.config.ts 关键边界门禁回归', () => {
  // ESLint 首次 lintText 需通过 jiti 编译加载 eslint.config.ts，全量并行测试时可能超过单用例 5s 默认超时；
  // 在 beforeAll 中同时预热普通校验与 autofix 实例，确保所有用例在数十毫秒内稳定完成。
  beforeAll(async () => {
    eslint = new ESLint({
      cwd: ROOT_DIR,
    });
    eslintFix = new ESLint({
      cwd: ROOT_DIR,
      fix: true,
    });
    const warmupPath = path.join(ROOT_DIR, 'src/views/demo/warmup.ts');
    await eslint.lintText('export const warmup = 1;\n', {
      filePath: warmupPath,
    });
    await eslintFix.lintText('export const warmup = 1;\n', {
      filePath: warmupPath,
    });
  }, 30_000);

  describe('重型编辑器静态与动态导入限制（monaco-editor）', () => {
    it('业务层拦截静态与动态导入，但放行纯类型导入', async () => {
      const staticErrors = await lintSnippet(
        'import * as monaco from \'monaco-editor\';\nexport const m = monaco;\n',
        'src/views/demo/static-monaco.ts',
      );
      expect(staticErrors.some(msg => msg.ruleId === 'no-restricted-imports' && msg.message.includes('monaco-editor'))).toBe(true);

      const dynamicMonacoErrors = await lintSnippet(
        'export const load = () => import(\'monaco-editor/esm/vs/editor/editor.api\');\n',
        'src/views/demo/dynamic-monaco.ts',
      );
      expect(dynamicMonacoErrors.some(msg => msg.ruleId === 'no-restricted-syntax' && msg.message.includes('monaco-editor'))).toBe(true);

      const typeOnlyErrors = await lintSnippet(
        'import type { editor } from \'monaco-editor\';\nexport type IEditor = editor.IStandaloneCodeEditor;\n',
        'src/views/demo/type-only-monaco.ts',
      );
      expect(typeOnlyErrors.filter(msg => msg.ruleId === 'no-restricted-imports' || msg.ruleId === 'no-restricted-syntax')).toEqual([]);
    });

    it('放行 ag-code-editor 目录内部静态/动态导入，其他基础组件仍拦截 monaco-editor', async () => {
      const codeEditorValid = await lintSnippet(
        'export const load = () => import(\'monaco-editor/esm/vs/editor/editor.api\');\n',
        'src/components/base/ag-code-editor/loader.ts',
      );
      expect(codeEditorValid.filter(msg => msg.ruleId === 'no-restricted-imports' || msg.ruleId === 'no-restricted-syntax')).toEqual([]);

      const markdownEditorCross = await lintSnippet(
        'export const load = () => import(\'monaco-editor\');\n',
        'src/components/base/ag-markdown-editor/loader.ts',
      );
      expect(markdownEditorCross.some(msg => msg.ruleId === 'no-restricted-syntax' && msg.message.includes('monaco-editor'))).toBe(true);
    });
  });

  describe('src/utils 纯工具隔离与人员选择器边界', () => {
    it('src/utils/ 拦截 Vue 运行时响应式 API，放行 import type', async () => {
      const invalid = await lintSnippet(
        'import { ref } from \'vue\';\nexport const count = ref(0);\n',
        'src/utils/bad-state.ts',
      );
      expect(invalid.some(msg => msg.ruleId === 'no-restricted-imports')).toBe(true);
      expect(invalid.some(msg => msg.ruleId === 'no-restricted-syntax')).toBe(true);

      const valid = await lintSnippet(
        'import type { Ref } from \'vue\';\nexport const read = (r: Ref<number>) => r.value;\n',
        'src/utils/good-type.ts',
      );
      expect(valid.filter(msg => msg.ruleId === 'no-restricted-imports' || msg.ruleId === 'no-restricted-syntax')).toEqual([]);
    });

    it('src/utils/ 与 src/components/base/ 拦截自动导入的 useAgRequest 调用', async () => {
      const utilsCall = await lintSnippet(
        'export const load = () => useAgRequest(() => Promise.resolve(1));\n',
        'src/utils/bad-request.ts',
      );
      expect(utilsCall.some(msg => msg.ruleId === 'no-restricted-syntax' && msg.message.includes('useAgRequest'))).toBe(true);

      const baseCall = await lintSnippet(
        'export const load = () => useAgRequest(() => Promise.resolve(1));\n',
        'src/components/base/ag-demo/loader.ts',
      );
      expect(baseCall.some(msg => msg.ruleId === 'no-restricted-syntax' && msg.message.includes('useAgRequest'))).toBe(true);
    });

    it('业务层拦截内部 staff-selector，但允许按需直引官方 @blueking/bk-user-selector', async () => {
      const staffErr = await lintSnippet(
        'import StaffSelector from \'@/components/user/staff-selector/Index.vue\';\nexport const S = StaffSelector;\n',
        'src/views/demo/use-staff.ts',
      );
      expect(staffErr.some(msg => msg.ruleId === 'no-restricted-imports' && msg.message.includes('staff-selector'))).toBe(true);

      const officialOk = await lintSnippet(
        'import BkUserSelector from \'@blueking/bk-user-selector\';\nexport const S = BkUserSelector;\n',
        'src/views/demo/use-official-selector.ts',
      );
      expect(officialOk.filter(msg => msg.ruleId === 'no-restricted-imports')).toEqual([]);
    });

    it('业务层拦截 resource-protocol 内部子路径，允许从公共入口导入及模块内部互引', async () => {
      const aliasInternalErr = await lintSnippet(
        'import RequestParams from \'@/components/resource-protocol/request-params/Index.vue\';\nexport const C = RequestParams;\n',
        'src/views/demo/bad-protocol.ts',
      );
      expect(aliasInternalErr.some(msg => msg.ruleId === 'no-restricted-imports' && msg.message.includes('resource-protocol'))).toBe(true);

      const relativeInternalErr = await lintSnippet(
        'import RequestParams from \'../../components/resource-protocol/request-params/Index.vue\';\nexport const C = RequestParams;\n',
        'src/views/demo/bad-relative-protocol.ts',
      );
      expect(relativeInternalErr.some(msg => msg.ruleId === 'no-restricted-imports' && msg.message.includes('resource-protocol'))).toBe(true);

      const publicOk = await lintSnippet(
        'import { RequestParams, type ResourceProtocolSchema } from \'@/components/resource-protocol\';\nexport type S = ResourceProtocolSchema;\nexport const C = RequestParams;\n',
        'src/views/demo/good-protocol.ts',
      );
      expect(publicOk.filter(msg => msg.ruleId === 'no-restricted-imports')).toEqual([]);

      // 使用命中 RESOURCE_PROTOCOL_INTERNAL_PATTERN 的别名路径，确保 app/resource-protocol-internal-restricted-imports 放行规则真正生效
      const selfInternalOk = await lintSnippet(
        'import FieldSettingsPopover from \'@/components/resource-protocol/request-params/components/FieldSettingsPopover.vue\';\nexport const C = FieldSettingsPopover;\n',
        'src/components/resource-protocol/response-params/components/Demo.ts',
      );
      expect(selfInternalOk.filter(msg => msg.ruleId === 'no-restricted-imports')).toEqual([]);
    });
  });

  describe('多行对象与数组换行风格（@stylistic/list-style）', () => {
    it('拦截半换行对象并在 autofix 时规范为标准多行块', async () => {
      const halfWrapped = await lintSnippet(
        'export const opts = { deep: true,\n  immediate: true };\n',
        'src/views/demo/half-wrapped.ts',
      );
      expect(halfWrapped.filter(msg => msg.ruleId === '@stylistic/list-style')).toHaveLength(1);

      const fixedHalfWrapped = await lintAndFixSnippet(
        'export const opts = { deep: true,\n  immediate: true };\n',
        'src/views/demo/autofix-half-wrapped.ts',
      );
      expect(fixedHalfWrapped.output).toBe(
        'export const opts = {\n  deep: true,\n  immediate: true,\n};\n',
      );
      expect(fixedHalfWrapped.messages).toEqual([]);

      const fixedResult = await lintAndFixSnippet(
        'export const opts = { deep: true, immediate: true };\n',
        'src/views/demo/autofix-object.ts',
      );
      expect(fixedResult.output).toBe(
        'export const opts = {\n  deep: true,\n  immediate: true,\n};\n',
      );
      expect(fixedResult.messages).toEqual([]);
    });

    it('拦截半换行数组并按首括号风格 autofix 归一化，兼容单行多元素与标准多行数组', async () => {
      const halfWrappedSingleHead = await lintSnippet(
        'export const items = [1,\n  2];\n',
        'src/views/demo/half-wrapped-array.ts',
      );
      expect(halfWrappedSingleHead.filter(msg => msg.ruleId === '@stylistic/list-style').length).toBeGreaterThanOrEqual(1);

      const fixedToSingleLine = await lintAndFixSnippet(
        'export const items = [1,\n  2];\n',
        'src/views/demo/autofix-single-head-array.ts',
      );
      expect(fixedToSingleLine.output).toBe('export const items = [1, 2];\n');
      expect(fixedToSingleLine.messages).toEqual([]);

      const halfWrappedMultiHead = await lintSnippet(
        'export const items = [\n  1, 2,\n];\n',
        'src/views/demo/half-wrapped-multiline-array.ts',
      );
      expect(halfWrappedMultiHead.filter(msg => msg.ruleId === '@stylistic/list-style').length).toBeGreaterThanOrEqual(1);

      const fixedToMultiLine = await lintAndFixSnippet(
        'export const items = [\n  1, 2,\n];\n',
        'src/views/demo/autofix-multiline-array.ts',
      );
      expect(fixedToMultiLine.output).toBe('export const items = [\n  1,\n  2,\n];\n');
      expect(fixedToMultiLine.messages).toEqual([]);

      const singleLineArray = await lintSnippet(
        'export const items = [1, 2, 3];\n',
        'src/views/demo/single-line-array.ts',
      );
      expect(singleLineArray.filter(msg => msg.ruleId === '@stylistic/list-style')).toEqual([]);
    });

    it('兼容单属性单行与单属性多行写法', async () => {
      const singlePropOneLine = await lintSnippet(
        'export const opts = { immediate: true };\n',
        'src/views/demo/single-prop-one-line.ts',
      );
      expect(singlePropOneLine.filter(msg => msg.ruleId === '@stylistic/list-style')).toEqual([]);

      const singlePropMultiline = await lintSnippet(
        'export const opts = {\n  immediate: true,\n};\n',
        'src/views/demo/single-prop-multiline.ts',
      );
      expect(singlePropMultiline.filter(msg => msg.ruleId === '@stylistic/list-style')).toEqual([]);
    });
  });

  describe('动态 RegExp 构造防注入门禁', () => {
    it('拦截未经 escapeRegExp 转义的动态 new RegExp / RegExp 与模板插值', async () => {
      const invalidSnippets = [
        'export const build = (kw: string) => new RegExp(kw, \'i\');\n',
        'export const build = (kw: string) => RegExp(kw, \'i\');\n',
        'export const build = (kw: string) => new globalThis.RegExp(kw);\n',
        'export const build = (kw: string) => new RegExp(\'(\' + kw + \')\');\n',
        'export const build = (kw: string) => new RegExp(`(${kw})`, \'ig\');\n',
        'import { escapeRegExp } from \'lodash-es\';\nexport const build = (a: string, b: string) => new RegExp(`(${escapeRegExp(a)}|${b})`, \'i\');\n',
      ];

      for (const [index, snippet] of invalidSnippets.entries()) {
        const messages = await lintSnippet(snippet, `src/views/demo/bad-regexp-${index}.ts`);
        expect(
          messages.some(msg => msg.ruleId === 'no-restricted-syntax' && msg.message.includes('RegExp')),
          `snippet #${index} should be rejected`,
        ).toBe(true);
      }
    });

    it('放行字面量、escapeRegExp 包装及仅 flags 为模板字符串的 RegExp 构造', async () => {
      const validSnippets = [
        'export const build = () => new RegExp(\'abc\', \'i\');\n',
        'export const build = () => new RegExp(/abc/, \'i\');\n',
        'export const build = () => new RegExp(`abc`, \'i\');\n',
        'import { escapeRegExp } from \'lodash-es\';\nexport const build = (kw: string) => new RegExp(escapeRegExp(kw), \'i\');\n',
        'import { escapeRegExp } from \'lodash-es\';\nexport const build = (kw: string) => new RegExp(`(${escapeRegExp(kw)})`, \'ig\');\n',
        'import { escapeRegExp } from \'lodash-es\';\nexport const build = (kw: string, flags: string) => new RegExp(`(${escapeRegExp(kw)})`, `${flags}`);\n',
        'export const build = (flags: string) => new RegExp(\'abc\', `${flags}`);\n',
      ];

      for (const [index, snippet] of validSnippets.entries()) {
        const messages = await lintSnippet(snippet, `src/views/demo/good-regexp-${index}.ts`);
        expect(
          messages.filter(msg => msg.ruleId === 'no-restricted-syntax'),
          `snippet #${index} should be allowed`,
        ).toEqual([]);
      }
    });
  });

  describe('bkui-vue 按需导入门禁', () => {
    it('拦截全量默认导入 bkui-vue 与 bkui-vue/dist/* 产物，放行具名按需导入', async () => {
      const fullDefaultErr = await lintSnippet(
        'import bkui from \'bkui-vue\';\nexport const plugin = bkui;\n',
        'src/main.ts',
      );
      expect(fullDefaultErr.some(msg => msg.ruleId === 'no-restricted-imports' && msg.message.includes('bkui-vue'))).toBe(true);

      const fullStyleErr = await lintSnippet(
        'import \'bkui-vue/dist/style.css\';\nexport const ok = true;\n',
        'src/main.ts',
      );
      expect(fullStyleErr.some(msg => msg.ruleId === 'no-restricted-imports' && msg.message.includes('style.css'))).toBe(true);

      const varStyleErr = await lintSnippet(
        'import \'bkui-vue/dist/style.variable.css\';\nexport const ok = true;\n',
        'src/main.ts',
      );
      expect(varStyleErr.some(msg => msg.ruleId === 'no-restricted-imports' && msg.message.includes('bkui-vue/dist/*'))).toBe(true);

      const distBundleErr = await lintSnippet(
        'import bkui from \'bkui-vue/dist/index.esm.js\';\nexport const plugin = bkui;\n',
        'src/views/demo/bad-bkui-dist.ts',
      );
      expect(distBundleErr.some(msg => msg.ruleId === 'no-restricted-imports' && msg.message.includes('bkui-vue/dist/*'))).toBe(true);

      const namedOk = await lintSnippet(
        'import { Button as BkButton, Message } from \'bkui-vue\';\nexport const items = [BkButton, Message];\n',
        'src/views/demo/good-bkui.ts',
      );
      expect(namedOk.filter(msg => msg.ruleId === 'no-restricted-imports')).toEqual([]);
    });
  });

  describe('Vue 模板硬编码中文国际化门禁', () => {
    it('拦截模板硬编码中文文本与静态中文属性，放行 t()、keypath、id 及纯英文标签', async () => {
      const badVue = [
        '<template>',
        '  <div title="删除确认">',
        '    <span>硬编码中文</span>',
        '  </div>',
        '</template>',
        '<script setup lang="ts">',
        '</script>',
      ].join('\n');
      const badMsgs = await lintSnippet(badVue, 'src/views/demo/BadI18n.vue');
      const syntaxHits = badMsgs.filter(msg => msg.ruleId === 'vue/no-restricted-syntax');
      expect(syntaxHits).toHaveLength(2);
      expect(syntaxHits.some(msg => msg.message.includes('禁止硬编码中文文本'))).toBe(true);
      expect(syntaxHits.some(msg => msg.message.includes('静态属性禁止硬编码中文'))).toBe(true);

      const goodVue = [
        '/* 蓝鲸智云中文版权注释 */',
        '<template>',
        '  <div',
        '    id="doc-heading-调用地址"',
        '    :title="t(\'删除确认\')"',
        '  >',
        '    <span>{{ t(\'已国际化中文\') }}</span>',
        '    <span>HTTP API</span>',
        '    <I18nT keypath="由 {user} 发布" />',
        '  </div>',
        '</template>',
        '<script setup lang="ts">',
        '// 脚本中文注释不误报',
        'import { I18nT } from \'vue-i18n\';',
        'import { t } from \'@/locales\';',
        '</script>',
        '<style lang="scss" scoped>',
        '/* 样式中文注释不误报 */',
        '</style>',
      ].join('\n');
      const goodMsgs = await lintSnippet(goodVue, 'src/views/demo/GoodI18n.vue');
      expect(goodMsgs.filter(msg => msg.ruleId === 'vue/no-restricted-syntax')).toEqual([]);
    });

    it('拦截脚本与模板中的动态 t() key 及动态 <I18nT :keypath>，放行静态字面量与具名插值', async () => {
      const badScript = [
        'import { t } from \'@/locales\';',
        'export const a = (name: string) => t(`删除【${name}】`);',
        'export const b = (ok: boolean) => t(ok ? \'成功\' : \'失败\');',
        'export const c = (key: string) => t(key);',
      ].join('\n');
      const badScriptMsgs = await lintSnippet(badScript, 'src/views/demo/bad-dynamic-i18n.ts');
      expect(
        badScriptMsgs.filter(msg => msg.ruleId === 'no-restricted-syntax' && msg.message.includes('静态字符串字面量')),
      ).toHaveLength(3);

      const goodScript = [
        'import { t } from \'@/locales\';',
        'export const a = (name: string) => t(\'确定删除【{name}】该服务？\', { name });',
        'export const b = (ok: boolean) => (ok ? t(\'成功\') : t(\'失败\'));',
        'export const c = () => t(`静态无插值`);',
      ].join('\n');
      const goodScriptMsgs = await lintSnippet(goodScript, 'src/views/demo/good-static-i18n.ts');
      expect(goodScriptMsgs.filter(msg => msg.ruleId === 'no-restricted-syntax')).toEqual([]);

      const badTemplate = [
        '<template>',
        '  <div>',
        '    <span>{{ t(ok ? \'是\' : \'否\') }}</span>',
        '    <I18nT :keypath="dynamicKey" />',
        '  </div>',
        '</template>',
        '<script setup lang="ts">',
        'import { I18nT } from \'vue-i18n\';',
        'import { t } from \'@/locales\';',
        'const ok = true;',
        'const dynamicKey = \'test\';',
        '</script>',
      ].join('\n');
      const badTplMsgs = await lintSnippet(badTemplate, 'src/views/demo/BadDynamicTemplate.vue');
      const tplHits = badTplMsgs.filter(msg => msg.ruleId === 'vue/no-restricted-syntax');
      expect(tplHits).toHaveLength(2);
      expect(tplHits.some(msg => msg.message.includes('静态字符串字面量'))).toBe(true);
      expect(tplHits.some(msg => msg.message.includes('keypath'))).toBe(true);
    });
  });
});
