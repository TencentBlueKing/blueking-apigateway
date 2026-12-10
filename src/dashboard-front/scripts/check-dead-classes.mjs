#!/usr/bin/env node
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

/**
 * 校验前端源码中是否存在“死 class 声明”（无任何 CSS/SCSS、UnoCSS、第三方库样式或 DOM/测试引用）：
 * 1. 基于 vue/compiler-sfc 与 TypeScript AST 提取 .vue 模板（静态 class + 确定性 :class 表达式）
 *    及 .tsx/.jsx（含 <script lang="tsx">）中的 class/className 声明；
 * 2. 通过 jiti 动态加载项目根 uno.config.ts，实时使用真实 UnoCSS 生成器校验原子类；
 * 3. 解析当前文件 <style>、显式引入的局部 .scss/.css、全局样式、图标字体、第三方库 CSS、
 *    父子组件透传/穿透（:deep()）以及全仓 DOM 查询与单元测试/BDD 测试选择器；
 * 4. 发现任何无法解析来源的死 class 时输出文件路径、行号与类名并以非零状态退出。
 *
 * 如遇极少数由第三方库运行时动态注入或外部挂载的钩子类，可在对应位置前一行添加注释：
 *   <!-- check-classes-ignore --> 或 // check-classes-ignore
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { parse as parseSfc } from 'vue/compiler-sfc';
import ts from 'typescript';
import { createJiti } from 'jiti';
import { createGenerator } from 'unocss';

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const ROOT_DIR = path.resolve(SCRIPT_DIR, '..');
const SRC_DIR = path.join(ROOT_DIR, 'src');
const BDD_DIR = path.resolve(ROOT_DIR, '../../test-bdd');
const require = createRequire(path.join(ROOT_DIR, 'package.json'));

/** UnoCSS 自身的状态标记类（单独出现时不产出 CSS，需配合 group-hover: 等变体使用） */
const UNOCSS_MARKER_CLASSES = new Set(['group', 'peer', 'prose', 'not-prose']);

/** 允许通过行内上一行注释跳过极少数运行时钩子 */
const IGNORE_DIRECTIVE_RE = /check-classes-ignore/;

/** 转换为相对根目录的正斜杠路径 */
function toRel(fullPath, rootDir = ROOT_DIR) {
  return path.relative(rootDir, fullPath).replace(/\\/g, '/');
}

/** 递归枚举匹配文件，默认跳过 bk_icon_font */
function walkFiles(dir, predicate) {
  const results = [];
  if (!fs.existsSync(dir)) return results;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const fullPath = path.join(dir, entry.name);
    if (fullPath.includes('bk_icon_font') || entry.name === 'node_modules' || entry.name === 'dist') {
      continue;
    }
    if (entry.isDirectory()) {
      results.push(...walkFiles(fullPath, predicate));
    }
    else if (predicate(fullPath, entry.name)) {
      results.push(fullPath);
    }
  }
  return results;
}

/** 去除 CSS/SCSS 注释（保留字符串字面量与 url(...) 内容） */
export function stripCssComments(source) {
  let out = '';
  let i = 0;
  const len = source.length;
  let quote = '';

  while (i < len) {
    const ch = source[i];
    const next = source[i + 1];

    if (quote) {
      out += ch;
      if (ch === '\\' && i + 1 < len) {
        out += next;
        i += 2;
        continue;
      }
      if (ch === quote) quote = '';
      i += 1;
      continue;
    }

    if (ch === '\'' || ch === '"') {
      quote = ch;
      out += ch;
      i += 1;
      continue;
    }

    if (ch === '/' && next === '*') {
      i += 2;
      while (i < len && !(source[i] === '*' && source[i + 1] === '/')) {
        if (source[i] === '\n') out += '\n';
        i += 1;
      }
      i += 2;
      continue;
    }

    if (ch === '/' && next === '/') {
      // 避免误伤 url(http://...) 及未加引号的协议相对 URL url(//cdn.example.com/a.png)
      let prevIdx = i - 1;
      while (prevIdx >= 0 && /\s/.test(source[prevIdx])) prevIdx -= 1;
      const prevNonSpace = prevIdx >= 0 ? source[prevIdx] : '';
      if ((i > 0 && source[i - 1] === ':') || prevNonSpace === '(') {
        out += '//';
        i += 2;
        continue;
      }
      while (i < len && source[i] !== '\n') i += 1;
      continue;
    }

    out += ch;
    i += 1;
  }

  return out;
}

/**
 * 展开解析 CSS/SCSS 中的类选择器（支持嵌套与 &-suffix / &--mod / &__elem 拼接），
 * 并分别返回普通类名集合与 :deep(...) 内部类名集合。
 */
export function extractScssClasses(cssText) {
  const cleaned = stripCssComments(cssText);
  const allClasses = new Set();
  const deepClasses = new Set();

  // 先直接提取所有 :deep(...) 内部类名，用于父组件穿透子组件的合法性校验
  for (const m of cleaned.matchAll(/:deep\(([^)]+)\)/g)) {
    for (const cm of m[1].matchAll(/\.([a-zA-Z_-][a-zA-Z0-9_-]*)/g)) {
      deepClasses.add(cm[1]);
      allClasses.add(cm[1]);
    }
  }

  // 直接提取所有显式 .class-name（保底覆盖属性选择器、伪类等复杂组合）
  for (const m of cleaned.matchAll(/\.([a-zA-Z_-][a-zA-Z0-9_-]*)/g)) {
    allClasses.add(m[1]);
  }

  // 使用括号栈展开 SCSS 嵌套中的 &-xxx / &__xxx / &--xxx 拼接类名
  const stack = [['']];
  let buf = '';
  let quote = '';

  for (let i = 0; i < cleaned.length; i += 1) {
    const ch = cleaned[i];
    if (quote) {
      buf += ch;
      if (ch === '\\' && i + 1 < cleaned.length) {
        buf += cleaned[i + 1];
        i += 1;
        continue;
      }
      if (ch === quote) quote = '';
      continue;
    }
    if (ch === '\'' || ch === '"') {
      quote = ch;
      buf += ch;
      continue;
    }

    if (ch === '{') {
      const header = buf.trim();
      buf = '';
      const parentSelectors = stack.at(-1) ?? [''];

      if (header.startsWith('@')) {
        // @media / @supports 等容器块保持父选择器上下文
        stack.push(parentSelectors);
        continue;
      }

      const parts = header
        .split(',')
        .map(s => s.trim())
        .filter(Boolean);
      const resolved = [];

      for (const part of parts) {
        for (const parentSel of parentSelectors) {
          let combined;
          if (part.includes('&')) {
            combined = part.replace(/&/g, parentSel);
          }
          else if (parentSel) {
            combined = `${parentSel} ${part}`;
          }
          else {
            combined = part;
          }
          resolved.push(combined);

          for (const cm of combined.matchAll(/\.([a-zA-Z_-][a-zA-Z0-9_-]*)/g)) {
            allClasses.add(cm[1]);
          }
          // 仅将 :deep(...) / :slotted(...) 起始位置之后的类名视为可穿透目标，避免将前导父容器类误加入 deepClasses
          const deepMatch = combined.match(/:(?:deep|slotted)\(/);
          if (deepMatch && deepMatch.index !== undefined) {
            const deepTail = combined.slice(deepMatch.index);
            for (const cm of deepTail.matchAll(/\.([a-zA-Z_-][a-zA-Z0-9_-]*)/g)) {
              deepClasses.add(cm[1]);
            }
          }
        }
      }

      stack.push(resolved.length > 0 ? resolved : parentSelectors);
    }
    else if (ch === '}') {
      buf = '';
      if (stack.length > 1) stack.pop();
    }
    else if (ch === ';') {
      buf = '';
    }
    else {
      buf += ch;
    }
  }

  return {
    allClasses,
    deepClasses,
  };
}

/** 解析 SCSS/TS 中的相对或 @/ 别名路径 */
function resolveLocalImport(fromFile, spec, extensions, srcDir = SRC_DIR) {
  let basePath;
  if (spec.startsWith('@/')) {
    basePath = path.join(srcDir, spec.slice(2));
  }
  else if (spec.startsWith('.')) {
    basePath = path.resolve(path.dirname(fromFile), spec);
  }
  else {
    return null;
  }

  const candidates = [basePath];
  for (const ext of extensions) {
    candidates.push(`${basePath}${ext}`);
    candidates.push(path.join(basePath, `Index${ext}`));
    candidates.push(path.join(basePath, `index${ext}`));
  }
  // Sass 局部文件约定 _name.scss
  if (extensions.includes('.scss')) {
    const dir = path.dirname(basePath);
    const name = path.basename(basePath);
    candidates.push(path.join(dir, `_${name}.scss`));
    candidates.push(path.join(dir, `_${name}`));
  }

  for (const candidate of candidates) {
    if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) {
      return candidate;
    }
  }
  return null;
}

/** 递归收集一个 SCSS/CSS 文件及其 @use / @import 引入的局部样式类名 */
function collectScssFileClasses(scssFile, visited = new Set(), srcDir = SRC_DIR) {
  const result = new Set();
  if (visited.has(scssFile) || !fs.existsSync(scssFile)) return result;
  visited.add(scssFile);

  const text = fs.readFileSync(scssFile, 'utf8');
  const { allClasses } = extractScssClasses(text);
  for (const cls of allClasses) result.add(cls);

  for (const m of text.matchAll(/@(?:use|import|forward)\s+['"]([^'"]+)['"]/g)) {
    const resolved = resolveLocalImport(scssFile, m[1], ['.scss', '.css'], srcDir);
    if (resolved) {
      for (const cls of collectScssFileClasses(resolved, visited, srcDir)) {
        result.add(cls);
      }
    }
  }
  return result;
}

/** 通过包入口动态定位 node_modules 中的第三方 CSS 文件并提取全部类名 */
function collectThirdPartyClasses() {
  const classes = new Set();
  const cssFiles = [];

  const directCssSpecs = [
    'bkui-vue/dist/style.css',
    '@blueking/notice-component/dist/style.css',
    '@blueking/bk-user-selector/vue3/vue3.css',
    'highlight.js/styles/github.css',
    'mavon-editor/dist/css/index.css',
    'diff2html/bundles/css/diff2html.min.css',
  ];

  for (const spec of directCssSpecs) {
    try {
      cssFiles.push(require.resolve(spec));
    }
    catch {
      // 可选依赖未安装时静默跳过
    }
  }

  // 动态扫描 tdesign-vue-next 与 @blueking/tdesign-ui 的样式目录（不硬编码 pnpm 版本路径）
  for (const pkg of ['tdesign-vue-next', '@blueking/tdesign-ui']) {
    try {
      const pkgDir = path.dirname(require.resolve(`${pkg}/package.json`));
      cssFiles.push(...walkFiles(pkgDir, (_f, n) => n.endsWith('.css')));
    }
    catch {
      // 忽略
    }
  }

  // 项目图标字体库
  const iconFontCss = path.join(SRC_DIR, 'assets/bk_icon_font/style.css');
  if (fs.existsSync(iconFontCss)) {
    cssFiles.push(iconFontCss);
  }

  for (const file of cssFiles) {
    const css = fs.readFileSync(file, 'utf8');
    for (const m of css.matchAll(/\.([a-zA-Z_-][a-zA-Z0-9_-]*)/g)) {
      classes.add(m[1]);
    }
  }

  return classes;
}

/** 常见 HTML 标签名集合，用于辅助判定 `div.foo` 属于 CSS 选择器而非 `example.com` 等普通点号字符串 */
const HTML_TAG_NAMES = new Set(
  [
    'a article aside b body button canvas code dd details dialog div dl dt em fieldset figcaption figure footer form',
    'h1 h2 h3 h4 h5 h6 header hr html i iframe img input label legend li main nav ol option p pre section select small',
    'span strong summary svg table tbody td textarea tfoot th thead tr ul',
  ].join(' ').split(' '),
);

/** 生产代码与测试代码通用的 DOM CSS 选择器方法 */
const DOM_CSS_SELECTOR_METHODS = new Set([
  'querySelector',
  'querySelectorAll',
  'closest',
  'matches',
]);

/** 测试与 Playwright/VTU 中接受 CSS 选择器作为首参的方法 */
const TEST_CSS_SELECTOR_METHODS = new Set(
  [
    'locator $ $$ waitForSelector frameLocator evalOnSelector evalOnSelectorAll',
    'find findAll findComponent findAllComponents',
    'get getAll click fill hover focus isVisible innerText textContent getAttribute',
  ].join(' ').split(' '),
);

/** classList 操作方法 */
const CLASS_LIST_METHODS = new Set([
  'add',
  'remove',
  'toggle',
  'contains',
]);

/** 测试中直接接收裸类名（无前导点号）的方法 */
const TEST_DIRECT_CLASS_METHODS = new Set([
  'hasClass',
  'toHaveClass',
]);

/**
 * 从确定性的 CSS 选择器字符串中提取 `.class-name`：
 * 1. 先剔除 `[...]` 属性选择器内部文本，避免 `a[href="https://example.com"]` 提取出 `com`；
 * 2. 跳过明显属于 URL（含 `://`）的字符串；
 * 3. 仅当 `.` 前位于边界/组合符/另一类名/ID 或标准 HTML 标签名之后时才认定为 CSS 类选择器，
 *    防止 `example.com`、`file.ts` 等非选择器文本被误收进全局白名单。
 */
function extractClassesFromCssSelector(raw, out) {
  if (!raw || !raw.includes('.')) return;
  const sanitized = raw.replace(/\[[^\]]*\]/g, '');
  if (sanitized.includes('://')) return;

  for (const m of sanitized.matchAll(/\.([a-zA-Z_-][a-zA-Z0-9_-]*)/g)) {
    const dotIdx = m.index ?? 0;
    if (dotIdx === 0) {
      out.add(m[1]);
      continue;
    }

    const prevCh = sanitized[dotIdx - 1];
    if (/[\s>+~,(\]:]/.test(prevCh)) {
      out.add(m[1]);
      continue;
    }

    // 紧邻前面的连续选择器片段：放行链式类/ID（`.a.b`、`#app.ready`）及标准 HTML 标签（`div.foo`）
    const prefix = sanitized.slice(0, dotIdx);
    const chainedToken = prefix.match(/([.#]?[a-zA-Z0-9_-]+)$/);
    if (chainedToken) {
      const token = chainedToken[1];
      if (token.startsWith('.') || token.startsWith('#') || HTML_TAG_NAMES.has(token.toLowerCase())) {
        out.add(m[1]);
      }
    }
  }
}

/** 从 AST 节点提取静态或模板字符串中不紧贴 ${...} 的选择器片段 */
function extractStaticSelectorSegments(node) {
  if (!node) return [];
  if (ts.isParenthesizedExpression(node) || ts.isAsExpression(node) || ts.isNonNullExpression(node)) {
    return extractStaticSelectorSegments(node.expression);
  }
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
    return [node.text];
  }
  if (ts.isTemplateExpression(node)) {
    const segments = [];
    const headText = node.head.text;
    if (/\s$/.test(headText)) {
      segments.push(headText);
    }
    else {
      // 丢弃末尾紧贴 ${...} 的半截选择器（如 `.row-${id}`）
      const trimmedHead = headText.replace(/[^\s>+~,(]+$/, '');
      if (trimmedHead) segments.push(trimmedHead);
    }

    for (let idx = 0; idx < node.templateSpans.length; idx += 1) {
      const spanText = node.templateSpans[idx].literal.text;
      const isLast = idx === node.templateSpans.length - 1;
      let seg = spanText;
      if (!/^\s/.test(seg)) {
        seg = seg.replace(/^[^\s>+~,)[\]]+/, '');
      }
      if (!isLast && !/\s$/.test(seg)) {
        seg = seg.replace(/[^\s>+~,(]+$/, '');
      }
      if (seg) segments.push(seg);
    }
    return segments;
  }
  return [];
}

/** 从字符串字面量或字符串数组字面量中提取裸类名（用于 classList / hasClass / toHaveClass） */
function extractDirectClassLiterals(node, out) {
  if (!node) return;
  if (ts.isParenthesizedExpression(node) || ts.isAsExpression(node) || ts.isNonNullExpression(node)) {
    extractDirectClassLiterals(node.expression, out);
    return;
  }
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
    for (const tok of splitClassTokens(node.text)) out.add(tok);
    return;
  }
  if (ts.isArrayLiteralExpression(node)) {
    for (const el of node.elements) {
      if (!ts.isSpreadElement(el)) extractDirectClassLiterals(el, out);
    }
  }
}

/** 判断表达式中是否包含 `.classes()` 调用（如 `expect(wrapper.classes()).toContain('foo')`） */
function containsClassesCall(node) {
  if (!node) return false;
  if (
    ts.isCallExpression(node)
    && ts.isPropertyAccessExpression(node.expression)
    && node.expression.name.text === 'classes'
  ) {
    return true;
  }
  let found = false;
  ts.forEachChild(node, (child) => {
    if (!found && containsClassesCall(child)) found = true;
  });
  return found;
}

/**
 * 基于 TypeScript AST 从单份源码中提取 DOM 查询及测试/BDD 选择器 API 引用的类名。
 * 严格限定于明确的 DOM/测试选择器调用，不扫描普通属性访问（如 `result.value`、`expect(x.foo).toBe(...)`）。
 */
export function extractDomAndTestClassesFromSource(source, filePath, isTest = false) {
  const classes = new Set();

  // .vue 文件仅解析 <script> / <script setup> 块
  if (filePath.endsWith('.vue')) {
    const { descriptor } = parseSfc(source, { filename: filePath });
    for (const scriptBlock of [descriptor.script, descriptor.scriptSetup].filter(Boolean)) {
      const virtualPath = scriptBlock.lang === 'tsx' || scriptBlock.lang === 'jsx' ? '__script.tsx' : '__script.ts';
      for (const cls of extractDomAndTestClassesFromSource(scriptBlock.content, virtualPath, isTest)) {
        classes.add(cls);
      }
    }
    return classes;
  }

  const scriptKind = filePath.endsWith('.tsx')
    ? ts.ScriptKind.TSX
    : filePath.endsWith('.jsx')
      ? ts.ScriptKind.JSX
      : filePath.endsWith('.js') || filePath.endsWith('.mjs') || filePath.endsWith('.cjs')
        ? ts.ScriptKind.JS
        : ts.ScriptKind.TS;
  const sf = ts.createSourceFile(filePath, source, ts.ScriptTarget.Latest, false, scriptKind);

  function visit(node) {
    // 1. VueUse onClickOutside 等配置的 ignore: ['.xxx']
    if (ts.isPropertyAssignment(node) && ts.isArrayLiteralExpression(node.initializer)) {
      const propName = ts.isIdentifier(node.name)
        ? node.name.text
        : ts.isStringLiteral(node.name)
          ? node.name.text
          : '';
      if (propName === 'ignore') {
        for (const el of node.initializer.elements) {
          for (const seg of extractStaticSelectorSegments(el)) {
            extractClassesFromCssSelector(seg, classes);
          }
        }
      }
    }

    // 2. 函数/方法调用表达式
    if (ts.isCallExpression(node)) {
      const callee = node.expression;
      const methodName = ts.isPropertyAccessExpression(callee)
        ? callee.name.text
        : ts.isIdentifier(callee)
          ? callee.text
          : '';

      if (DOM_CSS_SELECTOR_METHODS.has(methodName) && node.arguments.length > 0) {
        for (const seg of extractStaticSelectorSegments(node.arguments[0])) {
          extractClassesFromCssSelector(seg, classes);
        }
      }
      else if (methodName === 'getElementsByClassName' && node.arguments.length > 0) {
        extractDirectClassLiterals(node.arguments[0], classes);
      }
      else if (
        ts.isPropertyAccessExpression(callee)
        && CLASS_LIST_METHODS.has(methodName)
        && ts.isPropertyAccessExpression(callee.expression)
        && callee.expression.name.text === 'classList'
      ) {
        for (const arg of node.arguments) {
          extractDirectClassLiterals(arg, classes);
        }
      }
      else if (isTest && TEST_CSS_SELECTOR_METHODS.has(methodName) && node.arguments.length > 0) {
        for (const seg of extractStaticSelectorSegments(node.arguments[0])) {
          extractClassesFromCssSelector(seg, classes);
        }
      }
      else if (isTest && TEST_DIRECT_CLASS_METHODS.has(methodName)) {
        for (const arg of node.arguments) {
          extractDirectClassLiterals(arg, classes);
        }
      }
      else if (
        isTest
        && (methodName === 'toContain' || methodName === 'includes')
        && ts.isPropertyAccessExpression(callee)
        && containsClassesCall(callee.expression)
        && node.arguments.length > 0
      ) {
        extractDirectClassLiterals(node.arguments[0], classes);
      }
    }

    ts.forEachChild(node, visit);
  }

  visit(sf);
  return classes;
}

/** 提取全仓 JS/TS/Vue DOM API 查询及单测/BDD 选择器中引用的类名 */
function collectDomAndTestClasses(srcDir = SRC_DIR, bddDir = BDD_DIR) {
  const classes = new Set();
  const files = [
    ...walkFiles(srcDir, (_f, n) => /\.(vue|ts|tsx|js|jsx)$/.test(n)),
    // 仅扫描 BDD 可执行脚本（.ts/.js），不扫描 Markdown 文档避免将域名/文件名等普通点号文本收入白名单
    ...(bddDir ? walkFiles(bddDir, (_f, n) => /\.(ts|js)$/.test(n)) : []),
  ];

  for (const file of files) {
    const content = fs.readFileSync(file, 'utf8');
    const isTest = file.includes('__tests__')
      || /\.(?:spec|test)\.[tj]sx?$/.test(file)
      || Boolean(bddDir && file.startsWith(bddDir));

    for (const cls of extractDomAndTestClassesFromSource(content, file, isTest)) {
      classes.add(cls);
    }
  }

  return classes;
}

/** 按空白拆分字符串中的合法 class token */
function splitClassTokens(raw) {
  return raw
    .trim()
    .split(/\s+/)
    .filter(tok => tok && !tok.includes('{{') && !tok.includes('${'));
}

/**
 * 递归分析 TypeScript AST 表达式，提取确定性的动态 class 字面量。
 * 严格跳过 CallExpression 参数与条件判断表达式，避免将函数入参误识别为类名。
 */
function collectFromTsExpression(node, out) {
  if (!node) return;

  if (ts.isParenthesizedExpression(node) || ts.isAsExpression(node) || ts.isNonNullExpression(node)) {
    collectFromTsExpression(node.expression, out);
    return;
  }

  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
    for (const tok of splitClassTokens(node.text)) out.push(tok);
    return;
  }

  if (ts.isTemplateExpression(node)) {
    // 1. 提取 head 中末尾不紧贴 ${...} 的完整静态词
    const headText = node.head.text;
    const headWords = headText.split(/\s+/);
    const headLimit = /\s$/.test(headText) ? headWords.length : headWords.length - 1;
    for (let i = 0; i < headLimit; i += 1) {
      if (headWords[i]) out.push(headWords[i]);
    }

    // 2. 遍历每个插值及其后续静态片段
    let prevEndsWithBoundary = headText.length === 0 || /\s$/.test(headText);
    for (let idx = 0; idx < node.templateSpans.length; idx += 1) {
      const span = node.templateSpans[idx];
      const spanText = span.literal.text;
      const isLast = idx === node.templateSpans.length - 1;
      // 仅当 ${...} 两侧均处于完整 class token 边界时才递归提取确定性分支；
      // 紧贴前后缀或紧贴相邻插值（如 `max-h-${h}px`、`${prefix}${suffix}`）保守跳过
      const nextStartsWithBoundary = spanText.length === 0 ? isLast : /^\s/.test(spanText);
      if (prevEndsWithBoundary && nextStartsWithBoundary) {
        collectFromTsExpression(span.expression, out);
      }

      const words = spanText.split(/\s+/);
      const start = /^\s/.test(spanText) ? 0 : 1;
      const end = isLast || /\s$/.test(spanText) ? words.length : words.length - 1;
      for (let i = start; i < end; i += 1) {
        if (words[i]) out.push(words[i]);
      }

      prevEndsWithBoundary = spanText.length > 0 && /\s$/.test(spanText);
    }
    return;
  }

  if (ts.isArrayLiteralExpression(node)) {
    for (const el of node.elements) {
      if (!ts.isSpreadElement(el)) {
        collectFromTsExpression(el, out);
      }
    }
    return;
  }

  if (ts.isObjectLiteralExpression(node)) {
    for (const prop of node.properties) {
      if (ts.isPropertyAssignment(prop)) {
        if (ts.isStringLiteral(prop.name) || ts.isNoSubstitutionTemplateLiteral(prop.name)) {
          for (const tok of splitClassTokens(prop.name.text)) out.push(tok);
        }
        else if (ts.isIdentifier(prop.name)) {
          out.push(prop.name.text);
        }
      }
      else if (ts.isShorthandPropertyAssignment(prop)) {
        out.push(prop.name.text);
      }
    }
    return;
  }

  if (ts.isConditionalExpression(node)) {
    // 不进入 condition，仅提取两个分支的产出值
    collectFromTsExpression(node.whenTrue, out);
    collectFromTsExpression(node.whenFalse, out);
    return;
  }

  if (ts.isBinaryExpression(node)) {
    const op = node.operatorToken.kind;
    if (op === ts.SyntaxKind.AmpersandAmpersandToken) {
      collectFromTsExpression(node.right, out);
    }
    else if (op === ts.SyntaxKind.BarBarToken || op === ts.SyntaxKind.QuestionQuestionToken) {
      collectFromTsExpression(node.left, out);
      collectFromTsExpression(node.right, out);
    }
  }
}

/** 解析 Vue :class="..." 表达式字符串，返回高确定性类名列表 */
export function extractDynamicClassTokens(exprCode) {
  const out = [];
  if (!exprCode || !exprCode.trim()) return out;
  const sf = ts.createSourceFile('__expr.ts', `const __c = (${exprCode});`, ts.ScriptTarget.Latest, false, ts.ScriptKind.TS);
  const stmt = sf.statements[0];
  if (stmt && ts.isVariableStatement(stmt)) {
    const init = stmt.declarationList.declarations[0]?.initializer;
    collectFromTsExpression(init, out);
  }
  return out;
}

/** 遍历 Vue 模板 AST 提取所有静态 class 与确定性动态 :class 声明 */
function extractVueTemplateDeclarations(ast, lines) {
  const declarations = [];

  function isLineIgnored(lineNo) {
    const cur = lines[lineNo - 1] ?? '';
    const prev = lines[lineNo - 2] ?? '';
    return IGNORE_DIRECTIVE_RE.test(cur) || IGNORE_DIRECTIVE_RE.test(prev);
  }

  function visit(node, ancestorComponents) {
    if (!node) return;
    let nextAncestors = ancestorComponents;

    if (node.type === 1) {
      const tagName = node.tag;
      for (const prop of node.props ?? []) {
        const line = prop.loc?.start?.line ?? node.loc?.start?.line ?? 1;
        if (isLineIgnored(line)) continue;

        // 静态 class="..."
        if (prop.type === 6 && prop.name === 'class' && prop.value?.content) {
          for (const cls of splitClassTokens(prop.value.content)) {
            declarations.push({
              cls,
              line,
              tagName,
              ancestorComponents,
              dynamic: false,
            });
          }
        }
        // 动态 :class="..." / v-bind:class="..."
        else if (
          prop.type === 7
          && prop.name === 'bind'
          && prop.arg?.type === 4
          && prop.arg.content === 'class'
          && prop.exp?.type === 4
          && prop.exp.content
        ) {
          for (const cls of extractDynamicClassTokens(prop.exp.content)) {
            declarations.push({
              cls,
              line,
              tagName,
              ancestorComponents,
              dynamic: true,
            });
          }
        }
      }

      if (isCustomComponentTag(tagName)) {
        nextAncestors = [...ancestorComponents, tagName];
      }
    }

    for (const child of node.children ?? []) visit(child, nextAncestors);
    for (const branch of node.branches ?? []) visit(branch, nextAncestors);
  }

  visit(ast, []);
  return declarations;
}

/** 使用 TypeScript JSX AST 提取 .tsx/.jsx 或 <script lang="tsx"> 中的 class/className 声明 */
function extractTsxDeclarations(code, baseLine, allLines) {
  const declarations = [];
  const sf = ts.createSourceFile('__comp.tsx', code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);

  function isLineIgnored(lineNo) {
    const cur = allLines[lineNo - 1] ?? '';
    const prev = allLines[lineNo - 2] ?? '';
    return IGNORE_DIRECTIVE_RE.test(cur) || IGNORE_DIRECTIVE_RE.test(prev);
  }

  function inspectAttributes(attributes, tagName, ancestorComponents) {
    for (const prop of attributes.properties) {
      if (!ts.isJsxAttribute(prop)) continue;
      const attrName = prop.name.getText(sf);
      if (attrName !== 'class' && attrName !== 'className') continue;
      if (!prop.initializer) continue;

      const { line: relLine } = sf.getLineAndCharacterOfPosition(prop.getStart(sf));
      const line = baseLine + relLine;
      if (isLineIgnored(line)) continue;

      if (ts.isStringLiteral(prop.initializer)) {
        for (const cls of splitClassTokens(prop.initializer.text)) {
          declarations.push({
            cls,
            line,
            tagName,
            ancestorComponents,
            dynamic: false,
          });
        }
      }
      else if (ts.isJsxExpression(prop.initializer) && prop.initializer.expression) {
        const tokens = [];
        collectFromTsExpression(prop.initializer.expression, tokens);
        for (const cls of tokens) {
          declarations.push({
            cls,
            line,
            tagName,
            ancestorComponents,
            dynamic: true,
          });
        }
      }
    }
  }

  function visit(node, ancestorComponents) {
    if (ts.isJsxElement(node)) {
      const tagName = node.openingElement.tagName.getText(sf);
      inspectAttributes(node.openingElement.attributes, tagName, ancestorComponents);
      const nextAncestors = isCustomComponentTag(tagName)
        ? [...ancestorComponents, tagName]
        : ancestorComponents;
      // 同时遍历属性表达式内部嵌套的 JSX（如 content={<div>...</div>}）
      ts.forEachChild(node.openingElement.attributes, child => visit(child, nextAncestors));
      for (const child of node.children) visit(child, nextAncestors);
      return;
    }
    if (ts.isJsxSelfClosingElement(node)) {
      const tagName = node.tagName.getText(sf);
      inspectAttributes(node.attributes, tagName, ancestorComponents);
      const nextAncestors = isCustomComponentTag(tagName)
        ? [...ancestorComponents, tagName]
        : ancestorComponents;
      ts.forEachChild(node.attributes, child => visit(child, nextAncestors));
      return;
    }
    ts.forEachChild(node, child => visit(child, ancestorComponents));
  }

  visit(sf, []);
  return declarations;
}

/** 提取脚本中的 import 语句（用于组件透传与局部 SCSS 导入解析） */
function extractScriptImports(code, filePath, srcDir = SRC_DIR) {
  const componentImports = new Map(); // CompName -> resolved .vue/.tsx path
  const styleImports = []; // resolved .scss/.css paths

  const sf = ts.createSourceFile(filePath, code, ts.ScriptTarget.Latest, false, ts.ScriptKind.TSX);
  for (const stmt of sf.statements) {
    if (!ts.isImportDeclaration(stmt) || !ts.isStringLiteral(stmt.moduleSpecifier)) continue;
    const spec = stmt.moduleSpecifier.text;

    if (/\.(?:scss|css)$/.test(spec)) {
      const resolvedStyle = resolveLocalImport(filePath, spec, ['.scss', '.css'], srcDir);
      if (resolvedStyle) styleImports.push(resolvedStyle);
      continue;
    }

    const defaultName = stmt.importClause?.name?.text;
    if (defaultName) {
      const resolvedComp = resolveLocalImport(filePath, spec, ['.vue', '.tsx', '.jsx'], srcDir);
      if (resolvedComp) {
        componentImports.set(defaultName, resolvedComp);
      }
    }
  }

  return {
    componentImports,
    styleImports,
  };
}

/** 判断标签名是否为自定义 Vue 组件（PascalCase 或带连字符的自定义组件名） */
function isCustomComponentTag(tagName) {
  if (!tagName) return false;
  return /^[A-Z]/.test(tagName) || tagName.includes('-');
}

/** 将 PascalCase 转换为 kebab-case，用于匹配 <my-comp> 与 import MyComp */
function toKebabCase(name) {
  return name.replace(/([a-z0-9])([A-Z])/g, '$1-$2').toLowerCase();
}

/**
 * 执行全仓死 class 检查，返回违规明细列表与统计信息。
 * 支持传入自定义目录与配置，便于单元测试构造隔离项目夹具。
 */
export async function checkDeadClasses(options = {}) {
  const rootDir = options.rootDir ?? ROOT_DIR;
  const srcDir = options.srcDir ?? path.join(rootDir, 'src');
  const bddDir = options.bddDir !== undefined ? options.bddDir : (options.rootDir ? null : BDD_DIR);
  const includeThirdParty = options.includeThirdParty ?? true;

  // 1. 加载 UnoCSS 配置（默认通过 jiti 动态加载项目真实 uno.config.ts）
  let unoConfig = options.unoConfig;
  if (!unoConfig) {
    const configPath = path.join(rootDir, 'uno.config.ts');
    if (fs.existsSync(configPath)) {
      const jiti = createJiti(import.meta.url);
      unoConfig = await jiti.import(configPath, { default: true });
    }
    else {
      unoConfig = {};
    }
  }
  const uno = await createGenerator(unoConfig);

  const unoCache = new Map();
  async function isUnoValid(token) {
    if (UNOCSS_MARKER_CLASSES.has(token) || /^(?:group|peer)\/[a-zA-Z0-9_-]+$/.test(token)) {
      return true;
    }
    if (unoCache.has(token)) return unoCache.get(token);
    const result = await uno.generate(token, { preflights: false });
    const matched = result.matched.has(token);
    unoCache.set(token, matched);
    return matched;
  }

  // 2. 收集全局合法类名：第三方 CSS + src/styles 全局 SCSS + DOM/测试引用
  const globalClasses = new Set();
  if (includeThirdParty) {
    for (const cls of collectThirdPartyClasses()) globalClasses.add(cls);
  }
  for (const cls of collectDomAndTestClasses(srcDir, bddDir)) globalClasses.add(cls);

  const globalStylesDir = path.join(srcDir, 'styles');
  for (const scssFile of walkFiles(globalStylesDir, (_f, n) => /\.(?:scss|css)$/.test(n))) {
    for (const cls of collectScssFileClasses(scssFile, new Set(), srcDir)) {
      globalClasses.add(cls);
    }
  }

  // 3. 第一遍扫描所有 .vue / .tsx / .jsx：构建每文件的局部样式表、非 scoped 全局样式、组件依赖图与待检 class 列表
  const sourceFiles = walkFiles(srcDir, (full, n) => !full.includes('__tests__') && /\.(?:vue|tsx|jsx)$/.test(n));
  const fileInfoMap = new Map(); // fullPath -> { rel, localClasses, deepClasses, componentImports, declarations }
  const childToParents = new Map(); // childFullPath -> Set<parentFullPath>

  for (const fullPath of sourceFiles) {
    const rel = toRel(fullPath, rootDir);
    const content = fs.readFileSync(fullPath, 'utf8');
    const lines = content.split(/\r?\n/);
    const localClasses = new Set();
    const deepClasses = new Set();
    const componentImports = new Map();
    const declarations = [];

    if (fullPath.endsWith('.vue')) {
      const { descriptor } = parseSfc(content, { filename: fullPath });

      // 解析所有 <style> 块（含外部 <style src="./xxx.scss">）
      for (const styleBlock of descriptor.styles) {
        const styleContent = styleBlock.src
          ? (() => {
            const resolvedSrc = resolveLocalImport(fullPath, styleBlock.src, ['.scss', '.css'], srcDir);
            return resolvedSrc ? fs.readFileSync(resolvedSrc, 'utf8') : '';
          })()
          : styleBlock.content;

        const { allClasses, deepClasses: blockDeep } = extractScssClasses(styleContent);
        for (const cls of allClasses) {
          localClasses.add(cls);
          // 非 scoped <style> 块对全局生效
          if (!styleBlock.scoped) {
            globalClasses.add(cls);
          }
        }
        for (const cls of blockDeep) deepClasses.add(cls);

        // 显式 @use / @import 的局部样式文件
        for (const m of styleContent.matchAll(/@(?:use|import)\s+['"]([^'"]+)['"]/g)) {
          const resolved = resolveLocalImport(fullPath, m[1], ['.scss', '.css'], srcDir);
          if (resolved) {
            for (const cls of collectScssFileClasses(resolved, new Set(), srcDir)) {
              localClasses.add(cls);
              if (!styleBlock.scoped) globalClasses.add(cls);
            }
          }
        }
      }

      // 解析 <script> / <script setup> 中的导入与 TSX 渲染代码
      for (const scriptBlock of [descriptor.script, descriptor.scriptSetup].filter(Boolean)) {
        const { componentImports: ci, styleImports: si } = extractScriptImports(scriptBlock.content, fullPath, srcDir);
        for (const [k, v] of ci) componentImports.set(k, v);
        for (const styleFile of si) {
          for (const cls of collectScssFileClasses(styleFile, new Set(), srcDir)) {
            localClasses.add(cls);
            // 通过 JS import './xxx.scss' 引入的样式在运行期无 scoped 隔离，全局生效
            globalClasses.add(cls);
          }
        }
        if (scriptBlock.lang === 'tsx' || scriptBlock.lang === 'jsx') {
          declarations.push(...extractTsxDeclarations(scriptBlock.content, scriptBlock.loc.start.line, lines));
        }
      }

      // 解析 <template> AST
      if (descriptor.template?.ast) {
        declarations.push(...extractVueTemplateDeclarations(descriptor.template.ast, lines));
      }
    }
    else {
      // .tsx / .jsx 文件
      const { componentImports: ci, styleImports: si } = extractScriptImports(content, fullPath, srcDir);
      for (const [k, v] of ci) componentImports.set(k, v);
      for (const styleFile of si) {
        for (const cls of collectScssFileClasses(styleFile, new Set(), srcDir)) {
          localClasses.add(cls);
          globalClasses.add(cls);
        }
      }
      declarations.push(...extractTsxDeclarations(content, 1, lines));
    }

    // 注册父子组件依赖关系（用于父组件 :deep() 穿透子组件与父传子透传校验）
    for (const childPath of componentImports.values()) {
      if (!childToParents.has(childPath)) childToParents.set(childPath, new Set());
      childToParents.get(childPath).add(fullPath);
    }

    fileInfoMap.set(fullPath, {
      rel,
      localClasses,
      deepClasses,
      componentImports,
      declarations,
    });
  }

  // 4. 第二遍校验每个声明的 class 是否有合法来源
  const violations = [];
  let totalChecked = 0;

  for (const [fullPath, info] of fileInfoMap) {
    // 收集所有引入了当前组件的父组件中定义的 :deep(.xxx) 类名
    const parentDeepClasses = new Set();
    const parents = childToParents.get(fullPath);
    if (parents) {
      for (const parentPath of parents) {
        const parentInfo = fileInfoMap.get(parentPath);
        if (parentInfo) {
          for (const cls of parentInfo.deepClasses) parentDeepClasses.add(cls);
        }
      }
    }

    // 建立 kebab-case 组件名索引，兼容模板中写 <my-comp>
    const kebabComponentImports = new Map();
    for (const [compName, targetPath] of info.componentImports) {
      kebabComponentImports.set(toKebabCase(compName), targetPath);
    }

    for (const decl of info.declarations) {
      totalChecked += 1;
      const { cls, line, tagName, ancestorComponents = [], dynamic } = decl;

      if (info.localClasses.has(cls)) continue;
      if (globalClasses.has(cls)) continue;
      if (parentDeepClasses.has(cls)) continue;
      if (await isUnoValid(cls)) continue;

      // 父组件给直接引入的子组件根节点透传的 class（如 <ResourceDiffDetail class="source-version" />）
      if (isCustomComponentTag(tagName)) {
        const targetCompPath = info.componentImports.get(tagName) ?? kebabComponentImports.get(tagName);
        if (targetCompPath && fileInfoMap.get(targetCompPath)?.localClasses.has(cls)) {
          continue;
        }
      }

      // 位于自定义组件插槽内的节点，允许命中该宿主子组件中定义的 :deep() / :slotted() 样式
      const matchedBySlotHost = ancestorComponents.some((hostTag) => {
        const hostPath = info.componentImports.get(hostTag) ?? kebabComponentImports.get(hostTag);
        return Boolean(hostPath && fileInfoMap.get(hostPath)?.deepClasses.has(cls));
      });
      if (matchedBySlotHost) continue;

      violations.push({
        file: info.rel,
        line,
        cls,
        tagName,
        dynamic,
      });
    }
  }

  return {
    fileCount: sourceFiles.length,
    totalChecked,
    violations,
  };
}

// 作为 CLI 入口直接运行时执行校验
const isDirectRun = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isDirectRun) {
  const start = Date.now();
  const { fileCount, totalChecked, violations } = await checkDeadClasses();
  const elapsed = Date.now() - start;

  if (violations.length > 0) {
    console.error(`[check-dead-classes] 发现 ${violations.length} 处无样式/DOM/测试引用的死 class 声明：\n`);
    for (const v of violations) {
      const kind = v.dynamic ? ':class' : 'class';
      console.error(`  - ${v.file}:${v.line} <${v.tagName}> ${kind} 中存在无效类名 "${v.cls}"`);
    }
    console.error(
      '\n请修复拼写错误、补充对应样式或移除无用类名；若确为运行时外部钩子，可在上一行添加 <!-- check-classes-ignore -->。',
    );
    process.exit(1);
  }

  console.log(`[check-dead-classes] 通过：已校验 ${fileCount} 个文件共 ${totalChecked} 处 class 声明（${elapsed}ms）。`);
}
