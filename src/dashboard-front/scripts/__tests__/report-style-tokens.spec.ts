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
import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  analyzeStyleTokens,
  extractCssVarReferences,
  runStyleTokensReport,
} from '../report-style-tokens.mjs';

const tempDirs: string[] = [];

function createFixtureProject(files: Record<string, string>): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'apigw-style-tokens-'));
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

describe('scripts/report-style-tokens', () => {
  it('提取 var() 引用时正确识别 fallback 与嵌套 var()', () => {
    const refs = extractCssVarReferences(
      'border: 1px solid var(--a); background: var(--b, var(--c, rgb(0 0 0 / 10%)));',
    );
    expect(refs).toEqual([
      {
        name: '--a',
        hasFallback: false,
        fallback: null,
      },
      {
        name: '--b',
        hasFallback: true,
        fallback: 'var(--c, rgb(0 0 0 / 10%))',
      },
      {
        name: '--c',
        hasFallback: true,
        fallback: 'rgb(0 0 0 / 10%)',
      },
    ]);
  });

  it('检出未使用的 CSS 自定义属性与未使用的局部 SCSS 变量', () => {
    const rootDir = createFixtureProject({
      'src/styles/tokens.scss': ':root { --ag-color-primary: #3a84ff; --ag-dead-token: #000; }\n',
      'src/Demo.vue': [
        '<template><div class="demo" /></template>',
        '<style lang="scss" scoped>',
        '$unused-local: #3a84ff;',
        '$used-local: 8px;',
        '.demo {',
        '  --single-line-height: 21px;',
        '  padding: $used-local;',
        '  color: var(--ag-color-primary);',
        '}',
        '</style>',
      ].join('\n'),
    });

    const result = analyzeStyleTokens({
      rootDir,
      includeThirdParty: false,
    });
    expect(result.violations.map(v => `${v.type}:${v.name}`)).toEqual([
      'unused-scss-var:$unused-local',
      'unused-css-var:--single-line-height',
      'unused-css-var:--ag-dead-token',
    ]);
  });

  it('按 @use 命名空间、@forward 与词法作用域判定 SCSS 变量消费，避免局部遮蔽与跨命名空间误放行', () => {
    const rootDir = createFixtureProject({
      'src/styles/shared.scss': '$shared-color: #3a84ff;\n',
      'src/styles/alpha.scss': '$color: #2dcb56;\n',
      'src/styles/beta.scss': '$color: #ea3636;\n',
      'src/styles/star.scss': '$accent: #ff9c01;\n',
      'src/styles/base.scss': '$gap: 8px;\n',
      'src/styles/bundle.scss': '@forward \'./base\' as base-*;\n',
      'src/Consumer.vue': [
        '<template><div class="a" /></template>',
        '<style lang="scss" scoped>',
        '@use \'@/styles/shared\' as shared;',
        '@use \'@/styles/alpha\' as alpha;',
        '@use \'@/styles/beta\' as beta;',
        '@use \'@/styles/star\' as *;',
        '@use \'@/styles/bundle\';',
        '$shared-color: #313238;',
        '.a {',
        '  color: $shared-color;',
        '  border-color: alpha.$color;',
        '  gap: bundle.$base-gap;',
        '}',
        '.local {',
        '  $accent: #63656e;',
        '  background: $accent;',
        '}',
        '</style>',
      ].join('\n'),
      'src/Other.vue': [
        '<template><div class="b" /></template>',
        '<style lang="scss" scoped>',
        '$shared-color: #ea3636;',
        '.b { color: #313238; }',
        '</style>',
      ].join('\n'),
    });

    const result = analyzeStyleTokens({
      rootDir,
      includeThirdParty: false,
    });
    expect(result.violations.map(v => `${v.file}:${v.type}:${v.name}`)).toEqual([
      'src/Other.vue:unused-scss-var:$shared-color',
      'src/styles/beta.scss:unused-scss-var:$color',
      'src/styles/shared.scss:unused-scss-var:$shared-color',
      'src/styles/star.scss:unused-scss-var:$accent',
    ]);
  });

  it('识别 @mixin / @function 参数默认值中的 SCSS 引用，同时避免同名形参与具名实参误放行', () => {
    const rootDir = createFixtureProject({
      'src/Demo.vue': [
        '<template><div class="demo" /></template>',
        '<style lang="scss" scoped>',
        '$base: 4px;',
        '$factor: 2;',
        '$unused-param-name: 10px;',
        '$unused-shadowed: 12px;',
        '$unused-named-arg: 16px;',
        '@mixin pad($size: $base) {',
        '  padding: $size;',
        '}',
        '@function scale-size($n: $factor) {',
        '  @return $n * 2px;',
        '}',
        '@mixin shadow-case($unused-param-name, $unused-shadowed: 8px, $unused-named-arg: 6px) {',
        '  margin: $unused-shadowed $unused-named-arg;',
        '}',
        '.demo {',
        '  @include pad;',
        '  @include shadow-case(2px, $unused-named-arg: 20px);',
        '  border-radius: scale-size();',
        '}',
        '</style>',
      ].join('\n'),
    });

    const result = analyzeStyleTokens({
      rootDir,
      includeThirdParty: false,
    });
    expect(result.violations.map(v => `${v.type}:${v.name}`)).toEqual([
      'unused-scss-var:$unused-param-name',
      'unused-scss-var:$unused-shadowed',
      'unused-scss-var:$unused-named-arg',
    ]);
  });

  it('按嵌套 fallback 分支校验 var(--*)：外层已定义时不误报内层，外层未定义时追踪未定义内层', () => {
    const rootDir = createFixtureProject({
      'src/styles/tokens.scss': ':root { --present: #3a84ff; --backup: #1768ef; }\n',
      'src/Demo.vue': [
        '<template><div class="demo" /></template>',
        '<style lang="scss" scoped>',
        '.demo {',
        '  color: var(--present, var(--missing-unused-branch));',
        '  background: var(--present, var(--backup));',
        '  border-color: var(--missing-outer, var(--present, var(--missing-deep)));',
        '  outline-color: var(--missing-a, var(--missing-b, #dcdee5));',
        '  fill: var(--missing-outer, var(--missing-inner));',
        '}',
        '</style>',
      ].join('\n'),
    });

    const result = analyzeStyleTokens({
      rootDir,
      includeThirdParty: false,
    });
    expect(result.violations).toHaveLength(1);
    expect(result.violations[0]).toMatchObject({
      type: 'undefined-css-var',
      file: 'src/Demo.vue',
      name: '--missing-inner',
    });
  });

  it('样式块解析失败时显式上报 parse-error 提示，且支持第 1 行行尾 report-tokens-ignore 豁免', () => {
    const rootDir = createFixtureProject({
      'src/first-line-ignore.scss': '$ignored-first-line: 1px; /* report-tokens-ignore */\n',
      'src/broken.scss': '.broken {\n  color: red;\n',
      'src/valid.scss': '$dead-in-valid: 2px;\n',
    });

    const result = analyzeStyleTokens({
      rootDir,
      includeThirdParty: false,
    });
    expect(result.violations.map(v => `${v.file}:${v.type}`)).toEqual([
      'src/broken.scss:parse-error',
      'src/valid.scss:unused-scss-var',
    ]);

    const strictRun = runStyleTokensReport({
      rootDir,
      includeThirdParty: false,
      strict: true,
      githubActions: false,
      logger: {
        warn: vi.fn(),
        log: vi.fn(),
      },
    });
    expect(strictRun.exitCode).toBe(1);
  });

  it('检出无 fallback 的未定义 var(--*) 引用，同时放行带 fallback 或动态写入的变量', () => {
    const rootDir = createFixtureProject({
      'src/Demo.vue': [
        '<template><div :style="{ \'--dynamic-bg\': bg }" class="demo" /></template>',
        '<script setup lang="ts">',
        'const bg = \'#fff\';',
        '</script>',
        '<style lang="scss" scoped>',
        '.demo {',
        '  background: var(--dynamic-bg);',
        '  padding-top: var(--custom-hook, 4px);',
        '  border-color: var(--table-border-color);',
        '}',
        '</style>',
      ].join('\n'),
    });

    const result = analyzeStyleTokens({
      rootDir,
      includeThirdParty: false,
    });
    expect(result.violations).toHaveLength(1);
    expect(result.violations[0]).toMatchObject({
      type: 'undefined-css-var',
      file: 'src/Demo.vue',
      name: '--table-border-color',
    });
  });

  it('支持通过 uno.config.ts 的 var() 映射消费令牌及 report-tokens-ignore 注释豁免', () => {
    const rootDir = createFixtureProject({
      'uno.config.ts': 'export default { theme: { colors: { brand: \'var(--ag-color-primary)\' } } };\n',
      'src/styles/tokens.scss': [
        ':root {',
        '  --ag-color-primary: #3a84ff;',
        '  // report-tokens-ignore',
        '  --ag-external-only: #fff;',
        '}',
      ].join('\n'),
      'src/Demo.vue': '<template><div class="color-brand" /></template>\n',
    });

    const result = analyzeStyleTokens({
      rootDir,
      includeThirdParty: false,
    });
    expect(result.violations).toEqual([]);
  });

  it('默认仅输出告警且退出码为 0，传入 strict 时返回 1，并在 GitHub Actions 下输出 warning 注解', () => {
    const rootDir = createFixtureProject({
      'src/Demo.vue': [
        '<template><div class="demo" /></template>',
        '<style lang="scss" scoped>',
        '.demo { color: var(--missing-var); }',
        '</style>',
      ].join('\n'),
    });

    const warn = vi.fn();
    const log = vi.fn();
    const nonBlocking = runStyleTokensReport({
      rootDir,
      includeThirdParty: false,
      strict: false,
      githubActions: true,
      logger: {
        warn,
        log,
      },
    });
    expect(nonBlocking.exitCode).toBe(0);
    expect(warn).toHaveBeenCalled();
    expect(log).toHaveBeenCalledWith(expect.stringContaining('::warning file=src/dashboard-front/src/Demo.vue,line=3::'));

    const strictRun = runStyleTokensReport({
      rootDir,
      includeThirdParty: false,
      strict: true,
      githubActions: false,
      logger: {
        warn: vi.fn(),
        log: vi.fn(),
      },
    });
    expect(strictRun.exitCode).toBe(1);
  });
});
