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
 * 巡检前端源码中 CSS 自定义属性（--*）与 SCSS 变量（$*）的声明和引用一致性（默认非阻断提示）：
 * 1. 检出全仓声明但 0 引用的死 SCSS 变量（按 @use 命名空间/@forward/@import 与词法作用域精确判定消费关系）；
 * 2. 检出全仓声明但 0 消费的死 CSS 自定义属性（自动放行第三方组件库 CSS 消费的主题覆写变量）；
 * 3. 检出无有效回退且未在项目源码或已引入第三方库 CSS 中定义的悬浮 var(--*) 引用（防止运行时 IACVT 静默失效）；
 * 4. 样式块解析失败时显式上报 parse-error 提示，避免静默漏检；
 * 5. 不对硬编码色值字面量做硬拦截；默认以退出码 0 仅打印告警提示，传入 --strict 时以非 0 退出。
 *
 * 极少数由外部运行时读写或跨应用注入的变量，可在对应声明或引用上一行或行尾添加注释显式豁免：
 *   // report-tokens-ignore 或 /* report-tokens-ignore *\/
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { parse as parseSfc } from 'vue/compiler-sfc';

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const ROOT_DIR = path.resolve(SCRIPT_DIR, '..');
const IGNORE_DIRECTIVE_RE = /report-tokens-ignore/;
const SKIP_DIR_NAMES = new Set(['node_modules', 'bk_icon_font', '.git', 'dist', 'coverage', '__tests__']);
const TEST_FILE_RE = /\.(test|spec)\.[tj]sx?$/;
const CONTROL_FLOW_AT_RULES = new Set(['if', 'else', 'for', 'each', 'while']);
const SCSS_VAR_NAME_RE = /^\$[a-zA-Z_][\w-]*$/;

/** 兼容 pnpm 与 npm 扁平结构加载 postcss-scss */
function loadPostcssScss(rootDir = ROOT_DIR) {
  const req = createRequire(path.join(rootDir, 'package.json'));
  try {
    return req('postcss-scss');
  }
  catch {
    // pnpm 嵌套依赖兜底：沿 stylelint-config-standard-scss -> stylelint-config-recommended-scss -> postcss-scss 查找
  }

  const stdScssEntry = path.join(rootDir, 'node_modules', 'stylelint-config-standard-scss', 'index.js');
  if (fs.existsSync(stdScssEntry)) {
    try {
      const realStd = fs.realpathSync(stdScssEntry);
      const pnpmNodeModules = path.resolve(path.dirname(realStd), '..');
      const recEntry = path.join(pnpmNodeModules, 'stylelint-config-recommended-scss', 'index.js');
      if (fs.existsSync(recEntry)) {
        const realRec = fs.realpathSync(recEntry);
        const recReq = createRequire(realRec);
        return recReq('postcss-scss');
      }
    }
    catch {
      // 继续尝试扫描 .pnpm 目录
    }
  }

  const pnpmDir = path.join(rootDir, 'node_modules', '.pnpm');
  if (fs.existsSync(pnpmDir)) {
    const match = fs.readdirSync(pnpmDir).find(name => name.startsWith('postcss-scss@'));
    if (match) {
      return req(path.join(pnpmDir, match, 'node_modules', 'postcss-scss'));
    }
  }

  throw new Error('未能在 node_modules 中解析 postcss-scss，请先安装前端依赖。');
}

function toRel(fullPath, rootDir = ROOT_DIR) {
  return path.relative(rootDir, fullPath).replace(/\\/g, '/');
}

function walkFiles(dir, predicate, results = []) {
  if (!fs.existsSync(dir)) return results;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (SKIP_DIR_NAMES.has(entry.name)) continue;
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walkFiles(fullPath, predicate, results);
    }
    else if (predicate(fullPath, entry.name)) {
      results.push(fullPath);
    }
  }
  return results;
}

function hasIgnoreDirective(lines, lineNumber) {
  if (lineNumber < 1) return false;
  const prevLine = lineNumber > 1 ? (lines[lineNumber - 2] || '') : '';
  const curLine = lines[lineNumber - 1] || '';
  return IGNORE_DIRECTIVE_RE.test(prevLine) || IGNORE_DIRECTIVE_RE.test(curLine);
}

/** 按顶层分隔符切分文本，忽略引号内部及嵌套括号内部 */
function splitTopLevel(text, delimiter = ',') {
  const parts = [];
  let start = 0;
  let depthParen = 0;
  let depthBracket = 0;
  let depthBrace = 0;
  let quote = null;

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (ch === '\\') {
        i += 1;
      }
      else if (ch === quote) {
        quote = null;
      }
      continue;
    }
    if (ch === '\'' || ch === '"') {
      quote = ch;
    }
    else if (ch === '(') {
      depthParen += 1;
    }
    else if (ch === ')') {
      depthParen = Math.max(0, depthParen - 1);
    }
    else if (ch === '[') {
      depthBracket += 1;
    }
    else if (ch === ']') {
      depthBracket = Math.max(0, depthBracket - 1);
    }
    else if (ch === '{') {
      depthBrace += 1;
    }
    else if (ch === '}') {
      depthBrace = Math.max(0, depthBrace - 1);
    }
    else if (ch === delimiter && depthParen === 0 && depthBracket === 0 && depthBrace === 0) {
      parts.push(text.slice(start, i));
      start = i + 1;
    }
  }
  parts.push(text.slice(start));
  return parts;
}

/** 按第一个顶层分隔符拆分为左右两段（未命中返回 null） */
function splitTopLevelFirst(text, delimiter) {
  let depthParen = 0;
  let depthBracket = 0;
  let depthBrace = 0;
  let quote = null;

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (ch === '\\') {
        i += 1;
      }
      else if (ch === quote) {
        quote = null;
      }
      continue;
    }
    if (ch === '\'' || ch === '"') {
      quote = ch;
    }
    else if (ch === '(') {
      depthParen += 1;
    }
    else if (ch === ')') {
      depthParen = Math.max(0, depthParen - 1);
    }
    else if (ch === '[') {
      depthBracket += 1;
    }
    else if (ch === ']') {
      depthBracket = Math.max(0, depthBracket - 1);
    }
    else if (ch === '{') {
      depthBrace += 1;
    }
    else if (ch === '}') {
      depthBrace = Math.max(0, depthBrace - 1);
    }
    else if (ch === delimiter && depthParen === 0 && depthBracket === 0 && depthBrace === 0) {
      return [text.slice(0, i), text.slice(i + 1)];
    }
  }
  return null;
}

/** 提取文本中从指定位置起第一对匹配的圆括号内容 */
function extractFirstParenGroup(text, startIndex = 0) {
  let quote = null;
  let openIdx = -1;

  for (let i = startIndex; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (ch === '\\') {
        i += 1;
      }
      else if (ch === quote) {
        quote = null;
      }
      continue;
    }
    if (ch === '\'' || ch === '"') {
      quote = ch;
    }
    else if (ch === '(') {
      openIdx = i;
      break;
    }
  }

  if (openIdx < 0) return null;

  let depth = 0;
  quote = null;
  for (let i = openIdx; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (ch === '\\') {
        i += 1;
      }
      else if (ch === quote) {
        quote = null;
      }
      continue;
    }
    if (ch === '\'' || ch === '"') {
      quote = ch;
    }
    else if (ch === '(') {
      depth += 1;
    }
    else if (ch === ')') {
      depth -= 1;
      if (depth === 0) {
        return {
          start: openIdx,
          end: i,
          inner: text.slice(openIdx + 1, i),
        };
      }
    }
  }
  return null;
}

/**
 * 以树形结构提取 CSS 表达式中的 var(--xxx[, fallback]) 引用，保留父级与嵌套 fallback 的分支关系。
 */
function extractCssVarTree(text) {
  const nodes = [];
  const token = 'var(';
  let idx = 0;

  while ((idx = text.indexOf(token, idx)) !== -1) {
    let cursor = idx + token.length;
    let depth = 1;
    while (cursor < text.length && depth > 0) {
      const ch = text[cursor];
      if (ch === '(') depth += 1;
      else if (ch === ')') depth -= 1;
      cursor += 1;
    }
    if (depth !== 0) break;

    const inner = text.slice(idx + token.length, cursor - 1).trim();
    // 按顶层逗号切分变量名与 fallback
    let commaIdx = -1;
    let innerDepth = 0;
    for (let i = 0; i < inner.length; i += 1) {
      if (inner[i] === '(') innerDepth += 1;
      else if (inner[i] === ')') innerDepth -= 1;
      else if (inner[i] === ',' && innerDepth === 0) {
        commaIdx = i;
        break;
      }
    }

    const varName = (commaIdx >= 0 ? inner.slice(0, commaIdx) : inner).trim();
    const fallback = commaIdx >= 0 ? inner.slice(commaIdx + 1).trim() : null;
    const fallbackRefs = fallback && fallback.includes('var(') ? extractCssVarTree(fallback) : [];

    if (/^--[a-zA-Z0-9_-]+$/.test(varName)) {
      nodes.push({
        name: varName,
        hasFallback: fallback !== null && fallback.length > 0,
        fallback,
        fallbackRefs,
      });
    }
    else if (fallbackRefs.length > 0) {
      nodes.push(...fallbackRefs);
    }

    idx = cursor;
  }

  return nodes;
}

/**
 * 提取 CSS 表达式中的 var(--xxx[, fallback]) 引用（支持嵌套括号，如 var(--a, rgb(0 0 0 / 10%))）
 */
export function extractCssVarReferences(text) {
  const flat = [];
  function flatten(nodes) {
    for (const node of nodes) {
      flat.push({
        name: node.name,
        hasFallback: node.hasFallback,
        fallback: node.fallback,
      });
      if (node.fallbackRefs.length > 0) {
        flatten(node.fallbackRefs);
      }
    }
  }
  flatten(extractCssVarTree(text));
  return flat;
}

/** 递归收集 var() 树中全部被消费的变量名（含 fallback 分支，避免误报死 CSS 变量） */
function collectAllCssVarNames(node, targetSet) {
  targetSet.add(node.name);
  let count = 1;
  for (const child of node.fallbackRefs) {
    count += collectAllCssVarNames(child, targetSet);
  }
  return count;
}

/**
 * 递归检查 var() 树中运行时会触发 IACVT 静默失效的未定义变量：
 * 外层变量已定义时浏览器直接采用外层值，不误报未采用的 fallback 内层变量；
 * 外层变量未定义且存在 fallback 时，继续沿 fallback 分支校验嵌套 var()。
 */
function collectUndefinedCssVarNames(node, isDefined, results = []) {
  if (isDefined(node.name)) {
    return results;
  }
  if (!node.hasFallback) {
    results.push(node.name);
    return results;
  }
  for (const child of node.fallbackRefs) {
    collectUndefinedCssVarNames(child, isDefined, results);
  }
  return results;
}

/** 提取 SCSS 文本片段中引用的 $var 名称列表（含可选命名空间） */
export function extractScssVarReferences(text) {
  const refs = [];
  const re = /(?:([a-zA-Z_][\w-]*)\.)?(\$[a-zA-Z_][\w-]*)/g;
  let match;
  while ((match = re.exec(text)) !== null) {
    refs.push({
      namespace: match[1] || null,
      name: match[2],
    });
  }
  return refs;
}

/** 按 Dart Sass 规则推导 @use 未指定 as 时的默认命名空间 */
function deriveDefaultScssNamespace(specifier) {
  const cleaned = specifier.split(/[?#]/)[0].replace(/\\/g, '/').replace(/\/+$/, '');
  const segments = cleaned.split('/').filter(Boolean);
  if (segments.length === 0) return null;

  let base = segments[segments.length - 1]
    .replace(/\.(scss|sass|css)$/i, '')
    .replace(/^_+/, '');

  if (base === 'index' && segments.length > 1) {
    base = segments[segments.length - 2].replace(/^_+/, '');
  }

  return /^[a-zA-Z_][\w-]*$/.test(base) ? base : null;
}

/** 解析单个本地 SCSS 模块路径 */
function resolveScssSpecifierPath(fromFile, specifier, srcDir) {
  if (!specifier || specifier.startsWith('sass:')) return null;

  let base;
  if (specifier.startsWith('@/')) {
    base = path.join(srcDir, specifier.slice(2));
  }
  else if (specifier.startsWith('./') || specifier.startsWith('../')) {
    base = path.resolve(path.dirname(fromFile), specifier);
  }
  else {
    return null;
  }

  const dir = path.dirname(base);
  const name = path.basename(base);
  const candidates = [
    base,
    `${base}.scss`,
    `${base}.css`,
    path.join(dir, `_${name}.scss`),
    path.join(base, 'index.scss'),
    path.join(base, '_index.scss'),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) {
      return path.normalize(candidate);
    }
  }
  return null;
}

/** 解析 @use / @forward 中可选的 with ($var: <expr>, ...) 配置子句 */
function parseScssWithClause(restText) {
  const withMatch = /\bwith\s*\(/.exec(restText);
  if (!withMatch) {
    return {
      beforeWith: restText,
      configuredNames: [],
      valueRefs: [],
    };
  }

  const beforeWith = restText.slice(0, withMatch.index);
  const parenGroup = extractFirstParenGroup(restText, withMatch.index);
  if (!parenGroup) {
    return {
      beforeWith,
      configuredNames: [],
      valueRefs: [],
    };
  }

  const configuredNames = [];
  const valueRefs = [];
  for (const item of splitTopLevel(parenGroup.inner, ',')) {
    const pair = splitTopLevelFirst(item, ':');
    if (!pair) continue;
    const lhs = pair[0].trim();
    const rhs = pair[1].trim();
    if (SCSS_VAR_NAME_RE.test(lhs)) {
      configuredNames.push(lhs);
    }
    valueRefs.push(...extractScssVarReferences(rhs));
  }

  return {
    beforeWith,
    configuredNames,
    valueRefs,
  };
}

/** 解析 @mixin / @function 参数列表，区分形参绑定与默认值中的外部变量引用 */
function parseMixinOrFunctionParams(rawParams) {
  const parenGroup = extractFirstParenGroup(rawParams);
  if (!parenGroup) {
    return {
      paramNames: [],
      defaultValueRefs: [],
    };
  }

  const paramNames = [];
  const priorParams = new Set();
  const defaultValueRefs = [];

  for (const item of splitTopLevel(parenGroup.inner, ',')) {
    const trimmed = item.trim();
    if (!trimmed) continue;

    const pair = splitTopLevelFirst(trimmed, ':');
    const rawParamName = (pair ? pair[0] : trimmed).trim().replace(/\.\.\.$/, '').trim();
    const paramName = SCSS_VAR_NAME_RE.test(rawParamName) ? rawParamName : null;

    if (pair) {
      const rhs = pair[1].trim();
      for (const ref of extractScssVarReferences(rhs)) {
        // 默认值若引用前面已声明的同签名形参，属于参数内部引用，不归属外部声明
        if (!ref.namespace && priorParams.has(ref.name)) continue;
        defaultValueRefs.push(ref);
      }
    }

    if (paramName) {
      paramNames.push(paramName);
      priorParams.add(paramName);
    }
  }

  return {
    paramNames,
    defaultValueRefs,
  };
}

/** 提取 @include 调用参数中的变量引用，忽略具名参数左侧的形参名 */
function extractIncludeParamRefs(rawParams) {
  const parenGroup = extractFirstParenGroup(rawParams);
  if (!parenGroup) return [];

  const refs = [];
  for (const item of splitTopLevel(parenGroup.inner, ',')) {
    const trimmed = item.trim();
    if (!trimmed) continue;

    const pair = splitTopLevelFirst(trimmed, ':');
    if (pair && SCSS_VAR_NAME_RE.test(pair[0].trim())) {
      refs.push(...extractScssVarReferences(pair[1]));
    }
    else {
      refs.push(...extractScssVarReferences(trimmed));
    }
  }
  return refs;
}

/** 扫描项目实际引入的第三方库 CSS，收集其定义与消费的 CSS 变量 */
function collectThirdPartyCssVars(rootDir) {
  const defined = new Set();
  const consumed = new Set();

  // 严格按项目真实运行时入口（main.ts + AgTable 内部按需引入的 TDesign 组件样式）维护显式白名单：
  // 1. 故意排除未被 main.ts 引入的 bkui-vue/dist/style.variable.css，确保可检出失效的 bkui 变量引用；
  // 2. tdesign-vue-next 样式由 @blueking/tdesign-ui 在 AgTable 内部按需引入，无法仅从 main.ts 静态推导；
  // 3. 若未来新增第三方样式入口且源码无回退引用其 --* 变量，同步补充以下清单即可。
  const exactFiles = [
    'node_modules/bkui-vue/dist/style.css',
    'node_modules/@blueking/notice-component/dist/style.css',
    'node_modules/@blueking/bk-user-selector/vue3/vue3.css',
    'node_modules/highlight.js/styles/github.css',
    'node_modules/@unocss/reset/tailwind-compat.css',
    'node_modules/@blueking/date-picker/vue3/vue3.css',
    'node_modules/@blueking/release-note/vue3/vue3.css',
    'node_modules/@blueking/login-userinfo/vue3/vue3.css',
    'node_modules/tdesign-vue-next/es/style/index.css',
  ];

  const scanDirs = [
    'node_modules/@blueking/tdesign-ui',
    'node_modules/tdesign-vue-next/es/table/style',
    'node_modules/tdesign-vue-next/es/pagination/style',
    'node_modules/tdesign-vue-next/es/checkbox/style',
    'node_modules/tdesign-vue-next/es/radio/style',
    'node_modules/tdesign-vue-next/es/button/style',
    'node_modules/tdesign-vue-next/es/input/style',
    'node_modules/tdesign-vue-next/es/select/style',
    'node_modules/tdesign-vue-next/es/popup/style',
    'node_modules/tdesign-vue-next/es/loading/style',
  ];

  const filesToRead = new Set();
  for (const rel of exactFiles) {
    const abs = path.join(rootDir, rel);
    if (fs.existsSync(abs)) filesToRead.add(abs);
  }
  for (const relDir of scanDirs) {
    const absDir = path.join(rootDir, relDir);
    if (!fs.existsSync(absDir)) continue;
    for (const f of walkFiles(absDir, (_p, name) => name.endsWith('.css'))) {
      filesToRead.add(f);
    }
  }

  for (const absPath of filesToRead) {
    const content = fs.readFileSync(absPath, 'utf8');
    // 排除选择器里的 BEM 双中横线修饰符（如 .bk-input--large:hover），只提取属性声明区的 --var:
    const defRe = /(?:[{;]\s*)(--[a-zA-Z0-9_-]+)\s*:/g;
    let m;
    while ((m = defRe.exec(content)) !== null) {
      defined.add(m[1]);
    }
    const useRe = /var\(\s*(--[a-zA-Z0-9_-]+)/g;
    while ((m = useRe.exec(content)) !== null) {
      consumed.add(m[1]);
    }
  }

  return {
    defined,
    consumed,
  };
}

/** 扫描 uno.config.ts 中通过 var(--*) 引用的 CSS 变量（若未来引入自定义主题映射可自动识别） */
function collectUnoConfigVarRefs(rootDir) {
  const unoPath = path.join(rootDir, 'uno.config.ts');
  const refs = new Set();
  if (!fs.existsSync(unoPath)) return refs;
  const content = fs.readFileSync(unoPath, 'utf8');
  for (const ref of extractCssVarReferences(content)) {
    refs.add(ref.name);
  }
  return refs;
}

/** 检查变量名是否属于 UnoCSS / Tailwind 引擎运行时自动生成的内部变量 */
function isEngineRuntimeCssVar(name) {
  return (
    name.startsWith('--un-')
    || name.startsWith('--default-')
    || name === '--spacing'
  );
}

/**
 * 执行全仓 CSS/SCSS 变量静态巡检。
 * @param {object} [options]
 * @param {string} [options.rootDir] 项目根目录
 * @param {string} [options.srcDir] 源码目录
 * @param {string} [options.postcssRootDir] 加载 postcss-scss 的依赖根目录
 * @param {boolean} [options.includeThirdParty] 是否扫描第三方库 CSS 变量（默认 true，单测可关闭以提速）
 */
export function analyzeStyleTokens(options = {}) {
  const rootDir = options.rootDir || ROOT_DIR;
  const srcDir = options.srcDir || path.join(rootDir, 'src');
  const includeThirdParty = options.includeThirdParty ?? true;
  const postcssScss = loadPostcssScss(options.postcssRootDir || ROOT_DIR);

  const thirdParty = includeThirdParty
    ? collectThirdPartyCssVars(rootDir)
    : {
      defined: new Set(),
      consumed: new Set(),
    };
  const unoVarRefs = collectUnoConfigVarRefs(rootDir);

  let nextScssDeclId = 1;
  const scssDecls = [];
  const scssUses = [];
  const scssConfiguredUses = [];

  // 按模块文件路径记录对外转发（@forward）、传统导入（@import）及顶层声明，用于跨模块符号解析
  const topLevelDeclsByFile = new Map();
  const forwardEdgesByFile = new Map();
  const importEdgesByFile = new Map();

  // 按单个 <style> / .scss AST 根记录作用域信息与 @use/@import 边，避免单 Vue 文件多 style 块互串
  const useEdgesByRoot = new Map();
  const importEdgesByRoot = new Map();
  const declsByScope = new Map();
  const localBindingsByScope = new Map();

  const cssVarDecls = [];
  const cssVarUseTrees = [];
  const parseErrors = [];

  function addMapList(map, key, value) {
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(value);
  }

  function addLocalBinding(scopeNode, varName) {
    if (!scopeNode || !varName) return;
    if (!localBindingsByScope.has(scopeNode)) localBindingsByScope.set(scopeNode, new Set());
    localBindingsByScope.get(scopeNode).add(varName);
  }

  /** 判断某条控制流块内或 !global 赋值是否是在覆写已有祖先声明 */
  function isReassignmentToOuterDecl(declNode, name, isGlobal) {
    let cur = declNode.parent;
    if (isGlobal) {
      let rootNode = cur;
      while (rootNode && rootNode.parent) {
        rootNode = rootNode.parent;
      }
      const rootDecls = declsByScope.get(rootNode);
      return Boolean(rootDecls && rootDecls.some(d => d.name === name));
    }

    if (!cur || cur.type !== 'atrule' || !CONTROL_FLOW_AT_RULES.has(cur.name)) {
      return false;
    }

    while (cur && cur.parent) {
      const parentScope = cur.parent;
      const parentDecls = declsByScope.get(parentScope);
      if (parentDecls && parentDecls.some(d => d.name === name)) {
        return true;
      }
      const parentBindings = localBindingsByScope.get(parentScope);
      if (parentBindings && parentBindings.has(name)) {
        return true;
      }
      // 仅在连续控制流块链路中向上查找，不跨越选择器规则或 mixin/function 边界
      if (parentScope.type !== 'atrule' || !CONTROL_FLOW_AT_RULES.has(parentScope.name)) {
        break;
      }
      cur = parentScope;
    }
    return false;
  }

  function recordScssUses(refs, absFile, relFile, line, styleRoot, scopeNode, selfDecl = null) {
    for (const ref of refs) {
      scssUses.push({
        file: relFile,
        absFile,
        line,
        namespace: ref.namespace,
        name: ref.name,
        styleRoot,
        scopeNode,
        selfDecl,
      });
    }
  }

  function recordCssVarTrees(text, relFile, line, ignored) {
    for (const node of extractCssVarTree(text)) {
      cssVarUseTrees.push({
        file: relFile,
        line,
        ignored,
        node,
      });
    }
  }

  function parseStyleBlock(cssText, absFile, relFile, baseLine, fileLines) {
    let root;
    try {
      root = postcssScss.parse(cssText, { from: relFile });
    }
    catch (error) {
      const errLine = typeof error?.line === 'number' ? baseLine + error.line - 1 : baseLine;
      const reason = error instanceof Error ? (error.reason || error.message) : String(error);
      parseErrors.push({
        type: 'parse-error',
        file: relFile,
        line: errLine,
        name: 'postcss-scss',
        message: `${relFile}:${errLine} 样式块解析失败（${reason}），该区块内的样式变量未被巡检。`,
      });
      return;
    }

    // 第一遍先收集 @use/@forward/@import 边与 mixin/function/each/for 局部绑定，确保声明与引用扫描时作用域表完整
    root.walkAtRules((atRule) => {
      const line = baseLine + (atRule.source?.start?.line || 1) - 1;
      const parentScope = atRule.parent || root;

      if (atRule.name === 'use') {
        const specMatch = atRule.params.match(/['"]([^'"]+)['"]/);
        if (specMatch) {
          const specifier = specMatch[1];
          const targetAbs = resolveScssSpecifierPath(absFile, specifier, srcDir);
          const rest = atRule.params.slice(specMatch.index + specMatch[0].length);
          const { beforeWith, configuredNames, valueRefs } = parseScssWithClause(rest);

          const asMatch = beforeWith.match(/\bas\s+(\*|[a-zA-Z_][\w-]*)/);
          const namespace = asMatch ? asMatch[1] : deriveDefaultScssNamespace(specifier);

          if (targetAbs) {
            addMapList(useEdgesByRoot, root, {
              targetAbs,
              namespace,
            });
            for (const cfgName of configuredNames) {
              scssConfiguredUses.push({
                targetAbs,
                name: cfgName,
              });
            }
          }
          recordScssUses(valueRefs, absFile, relFile, line, root, parentScope);
        }
      }
      else if (atRule.name === 'forward') {
        const specMatch = atRule.params.match(/['"]([^'"]+)['"]/);
        if (specMatch) {
          const specifier = specMatch[1];
          const targetAbs = resolveScssSpecifierPath(absFile, specifier, srcDir);
          const rest = atRule.params.slice(specMatch.index + specMatch[0].length);
          const { beforeWith, configuredNames, valueRefs } = parseScssWithClause(rest);

          const prefixMatch = beforeWith.match(/\bas\s+([a-zA-Z_][\w-]*-)\*/);
          const prefix = prefixMatch ? prefixMatch[1] : '';

          let hasShowClause = false;
          const showVars = new Set();
          const hideVars = new Set();
          const visMatch = beforeWith.match(/\b(show|hide)\s+(.+)$/);
          if (visMatch) {
            const mode = visMatch[1];
            const items = splitTopLevel(visMatch[2], ',').map(s => s.trim()).filter(Boolean);
            if (mode === 'show') {
              hasShowClause = true;
              for (const item of items) {
                if (SCSS_VAR_NAME_RE.test(item)) showVars.add(item);
              }
            }
            else {
              for (const item of items) {
                if (SCSS_VAR_NAME_RE.test(item)) hideVars.add(item);
              }
            }
          }

          if (targetAbs) {
            addMapList(forwardEdgesByFile, absFile, {
              targetAbs,
              prefix,
              hasShowClause,
              showVars,
              hideVars,
            });
            for (const cfgName of configuredNames) {
              scssConfiguredUses.push({
                targetAbs,
                name: cfgName,
              });
            }
          }
          recordScssUses(valueRefs, absFile, relFile, line, root, parentScope);
        }
      }
      else if (atRule.name === 'import') {
        for (const segment of splitTopLevel(atRule.params, ',')) {
          const specMatch = segment.match(/['"]([^'"]+)['"]/);
          if (!specMatch) continue;
          const targetAbs = resolveScssSpecifierPath(absFile, specMatch[1], srcDir);
          if (targetAbs) {
            addMapList(importEdgesByRoot, root, { targetAbs });
            addMapList(importEdgesByFile, absFile, { targetAbs });
          }
        }
      }
      else if (atRule.name === 'mixin' || atRule.name === 'function') {
        const { paramNames, defaultValueRefs } = parseMixinOrFunctionParams(atRule.params);
        for (const paramName of paramNames) {
          addLocalBinding(atRule, paramName);
        }
        recordScssUses(defaultValueRefs, absFile, relFile, line, root, parentScope);
      }
      else if (atRule.name === 'include') {
        recordScssUses(extractIncludeParamRefs(atRule.params), absFile, relFile, line, root, parentScope);
      }
      else if (['if', 'else', 'return', 'media', 'while', 'warn', 'error', 'debug'].includes(atRule.name)) {
        recordScssUses(extractScssVarReferences(atRule.params), absFile, relFile, line, root, parentScope);
      }
      else if (atRule.name === 'each' || atRule.name === 'for') {
        const isEach = atRule.name === 'each';
        const sep = isEach ? ' in ' : ' from ';
        const idx = atRule.params.indexOf(sep);
        if (idx >= 0) {
          const lhs = atRule.params.slice(0, idx);
          const rhs = atRule.params.slice(idx + sep.length);
          for (const binding of extractScssVarReferences(lhs)) {
            if (!binding.namespace) addLocalBinding(atRule, binding.name);
          }
          recordScssUses(extractScssVarReferences(rhs), absFile, relFile, line, root, parentScope);
        }
      }

      if (atRule.params.includes('var(')) {
        recordCssVarTrees(atRule.params, relFile, line, hasIgnoreDirective(fileLines, line));
      }
    });

    root.walkRules((rule) => {
      const line = baseLine + (rule.source?.start?.line || 1) - 1;
      if (rule.selector.includes('$')) {
        recordScssUses(extractScssVarReferences(rule.selector), absFile, relFile, line, root, rule.parent || root);
      }
    });

    root.walkDecls((decl) => {
      const line = baseLine + (decl.source?.start?.line || 1) - 1;
      const prop = decl.prop.trim();
      const val = decl.value.trim();
      const ignored = hasIgnoreDirective(fileLines, line);
      const scopeNode = decl.parent || root;

      if (prop.startsWith('$')) {
        const isGlobal = /(?:^|\s)!global(?:\s|$)/.test(val);
        const isReassign = isReassignmentToOuterDecl(decl, prop, isGlobal);
        let currentDecl = null;

        if (!isReassign) {
          currentDecl = {
            id: nextScssDeclId,
            file: relFile,
            absFile,
            line,
            name: prop,
            ignored,
            styleRoot: root,
            scopeNode,
            isTopLevel: scopeNode === root,
          };
          nextScssDeclId += 1;
          scssDecls.push(currentDecl);
          addMapList(declsByScope, scopeNode, currentDecl);
          if (currentDecl.isTopLevel) {
            addMapList(topLevelDeclsByFile, absFile, currentDecl);
          }
        }

        recordScssUses(extractScssVarReferences(val), absFile, relFile, line, root, scopeNode, currentDecl);

        if (val.includes('var(')) {
          recordCssVarTrees(val, relFile, line, ignored);
        }
        return;
      }

      if (prop.startsWith('--')) {
        cssVarDecls.push({
          file: relFile,
          line,
          name: prop,
          ignored,
        });
      }

      if (val.includes('$') || prop.includes('$')) {
        recordScssUses(extractScssVarReferences(`${prop}: ${val}`), absFile, relFile, line, root, scopeNode);
      }

      if (val.includes('var(')) {
        recordCssVarTrees(val, relFile, line, ignored);
      }
    });
  }

  function scanScriptOrTemplate(code, relFile, baseLine, fileLines) {
    const lines = code.split(/\r?\n/);
    lines.forEach((lineText, idx) => {
      const line = baseLine + idx;
      const ignored = hasIgnoreDirective(fileLines, line);

      // 动态写入 CSS 变量：setProperty('--xxx', ...) / '--xxx': ... / `--xxx: ...`
      const setPropRe = /setProperty\(\s*['"`](--[a-zA-Z0-9_-]+)['"`]/g;
      let m;
      while ((m = setPropRe.exec(lineText)) !== null) {
        cssVarDecls.push({
          file: relFile,
          line,
          name: m[1],
          ignored,
        });
      }
      const styleKeyRe = /['"`](--[a-zA-Z0-9_-]+)['"`]\s*:/g;
      while ((m = styleKeyRe.exec(lineText)) !== null) {
        cssVarDecls.push({
          file: relFile,
          line,
          name: m[1],
          ignored,
        });
      }
      const templateStyleRe = /[`'"]\s*(--[a-zA-Z0-9_-]+)\s*:/g;
      while ((m = templateStyleRe.exec(lineText)) !== null) {
        cssVarDecls.push({
          file: relFile,
          line,
          name: m[1],
          ignored,
        });
      }

      // 动态读取 CSS 变量：getPropertyValue('--xxx') / var(--xxx) / UnoCSS 语法 -(--xxx)
      const getPropRe = /getPropertyValue\(\s*['"`](--[a-zA-Z0-9_-]+)['"`]/g;
      while ((m = getPropRe.exec(lineText)) !== null) {
        cssVarUseTrees.push({
          file: relFile,
          line,
          ignored,
          node: {
            name: m[1],
            hasFallback: false,
            fallback: null,
            fallbackRefs: [],
          },
        });
      }
      if (lineText.includes('var(')) {
        recordCssVarTrees(lineText, relFile, line, ignored);
      }
      const unoVarRe = /\b[a-z-]+-\((--[a-zA-Z0-9_-]+)\)/g;
      while ((m = unoVarRe.exec(lineText)) !== null) {
        cssVarUseTrees.push({
          file: relFile,
          line,
          ignored,
          node: {
            name: m[1],
            hasFallback: false,
            fallback: null,
            fallbackRefs: [],
          },
        });
      }
    });
  }

  const sourceFiles = walkFiles(
    srcDir,
    (_full, name) => /\.(vue|scss|css|[tj]sx?)$/.test(name) && !TEST_FILE_RE.test(name),
  );

  for (const absPath of sourceFiles) {
    const normalizedAbs = path.normalize(absPath);
    const rel = toRel(absPath, rootDir);
    const content = fs.readFileSync(absPath, 'utf8');
    const fileLines = content.split(/\r?\n/);

    if (absPath.endsWith('.vue')) {
      const { descriptor } = parseSfc(content, { filename: absPath });
      for (const styleBlock of descriptor.styles) {
        if (!styleBlock.content.trim()) continue;
        parseStyleBlock(styleBlock.content, normalizedAbs, rel, styleBlock.loc.start.line, fileLines);
      }
      if (descriptor.template) {
        scanScriptOrTemplate(descriptor.template.content, rel, descriptor.template.loc.start.line, fileLines);
      }
      if (descriptor.script) {
        scanScriptOrTemplate(descriptor.script.content, rel, descriptor.script.loc.start.line, fileLines);
      }
      if (descriptor.scriptSetup) {
        scanScriptOrTemplate(descriptor.scriptSetup.content, rel, descriptor.scriptSetup.loc.start.line, fileLines);
      }
    }
    else if (absPath.endsWith('.scss') || absPath.endsWith('.css')) {
      parseStyleBlock(content, normalizedAbs, rel, 1, fileLines);
    }
    else {
      scanScriptOrTemplate(content, rel, 1, fileLines);
    }
  }

  /** 按模块导出规则（顶层声明 + @forward 透传/前缀/过滤 + 传统 @import 传递）解析目标模块中对应的 SCSS 声明 */
  function resolveExportedScssDecls(moduleAbs, varName, viaImport, visited = new Set()) {
    const visitKey = `${moduleAbs}\0${varName}\0${viaImport ? '1' : '0'}`;
    if (visited.has(visitKey)) return [];
    visited.add(visitKey);

    const matched = [];
    const isPrivateMember = varName.startsWith('$-') || varName.startsWith('$_');
    if (viaImport || !isPrivateMember) {
      for (const decl of topLevelDeclsByFile.get(moduleAbs) || []) {
        if (decl.name === varName) {
          matched.push(decl);
        }
      }
    }

    for (const edge of forwardEdgesByFile.get(moduleAbs) || []) {
      let targetVarName = varName;
      if (edge.prefix) {
        if (!varName.startsWith(`$${edge.prefix}`)) continue;
        targetVarName = `$${varName.slice(1 + edge.prefix.length)}`;
      }
      if (edge.hideVars.has(varName) || edge.hideVars.has(targetVarName)) continue;
      if (edge.hasShowClause && !edge.showVars.has(varName) && !edge.showVars.has(targetVarName)) continue;

      matched.push(...resolveExportedScssDecls(edge.targetAbs, targetVarName, false, visited));
    }

    if (viaImport) {
      for (const edge of importEdgesByFile.get(moduleAbs) || []) {
        matched.push(...resolveExportedScssDecls(edge.targetAbs, varName, true, visited));
      }
    }

    return matched;
  }

  // 解析每条 SCSS 变量引用的精确绑定目标，解决命名空间隔离与局部遮蔽问题
  const usedScssDeclIds = new Set();

  for (const cfgUse of scssConfiguredUses) {
    for (const decl of resolveExportedScssDecls(cfgUse.targetAbs, cfgUse.name, false)) {
      usedScssDeclIds.add(decl.id);
    }
  }

  for (const use of scssUses) {
    if (use.namespace) {
      for (const edge of useEdgesByRoot.get(use.styleRoot) || []) {
        if (edge.namespace !== use.namespace) continue;
        for (const decl of resolveExportedScssDecls(edge.targetAbs, use.name, false)) {
          usedScssDeclIds.add(decl.id);
        }
      }
      continue;
    }

    // 无命名空间引用：先沿 AST 词法作用域链向上查找本地声明与形参/循环绑定，命中则视为局部遮蔽
    let resolvedLocally = false;
    let curScope = use.scopeNode;
    while (curScope) {
      const bindings = localBindingsByScope.get(curScope);
      if (bindings && bindings.has(use.name)) {
        resolvedLocally = true;
        break;
      }

      const scopeDecls = declsByScope.get(curScope);
      if (scopeDecls) {
        const localMatches = scopeDecls.filter(d => d.name === use.name && d !== use.selfDecl);
        if (localMatches.length > 0) {
          for (const decl of localMatches) {
            usedScssDeclIds.add(decl.id);
          }
          resolvedLocally = true;
          break;
        }
      }

      curScope = curScope.parent || null;
    }

    if (resolvedLocally) continue;

    // 仅在本地无同名声明/绑定时，通过无命名空间引入（@use ... as * 与 @import）解析外部模块
    for (const edge of useEdgesByRoot.get(use.styleRoot) || []) {
      if (edge.namespace !== '*') continue;
      for (const decl of resolveExportedScssDecls(edge.targetAbs, use.name, false)) {
        usedScssDeclIds.add(decl.id);
      }
    }
    for (const edge of importEdgesByRoot.get(use.styleRoot) || []) {
      for (const decl of resolveExportedScssDecls(edge.targetAbs, use.name, true)) {
        usedScssDeclIds.add(decl.id);
      }
    }
  }

  const violations = [...parseErrors];

  // 1. 检出死 SCSS 变量
  for (const decl of scssDecls) {
    if (decl.ignored) continue;
    if (!usedScssDeclIds.has(decl.id)) {
      violations.push({
        type: 'unused-scss-var',
        file: decl.file,
        line: decl.line,
        name: decl.name,
        message: `${decl.file}:${decl.line} 声明了未使用的 SCSS 变量 "${decl.name}"，建议清理或确认引用。`,
      });
    }
  }

  // 2. 检出死 CSS 自定义属性
  const declaredCssVarNames = new Set(cssVarDecls.map(d => d.name));
  const usedCssVarNames = new Set();
  let cssUseCount = 0;
  for (const entry of cssVarUseTrees) {
    cssUseCount += collectAllCssVarNames(entry.node, usedCssVarNames);
  }

  for (const decl of cssVarDecls) {
    if (decl.ignored) continue;
    const isConsumed = (
      usedCssVarNames.has(decl.name)
      || unoVarRefs.has(decl.name)
      || thirdParty.consumed.has(decl.name)
    );
    if (!isConsumed) {
      violations.push({
        type: 'unused-css-var',
        file: decl.file,
        line: decl.line,
        name: decl.name,
        message: `${decl.file}:${decl.line} 声明了未使用的 CSS 自定义属性 "${decl.name}"，建议清理；若供外部动态消费可在上一行加 // report-tokens-ignore。`,
      });
    }
  }

  // 3. 检出未定义的 var(--*) 引用（按嵌套 fallback 分支判定，防止误报未采用分支并检出真实 IACVT 失效）
  const isDefinedCssVar = name => (
    declaredCssVarNames.has(name)
    || thirdParty.defined.has(name)
    || isEngineRuntimeCssVar(name)
  );

  for (const entry of cssVarUseTrees) {
    if (entry.ignored) continue;
    for (const undefinedName of collectUndefinedCssVarNames(entry.node, isDefinedCssVar)) {
      violations.push({
        type: 'undefined-css-var',
        file: entry.file,
        line: entry.line,
        name: undefinedName,
        message: `${entry.file}:${entry.line} 引用了未定义且无默认回退值的 CSS 变量 "var(${undefinedName})"，运行时将静默失效。`,
      });
    }
  }

  violations.sort((a, b) => a.file.localeCompare(b.file) || a.line - b.line || a.name.localeCompare(b.name));

  return {
    fileCount: sourceFiles.length,
    scssDeclCount: scssDecls.length,
    cssDeclCount: cssVarDecls.length,
    cssUseCount,
    violations,
  };
}

/**
 * 格式化并输出巡检报告；默认返回退出码 0（仅提示不阻断），传入 strict: true 时存在问题返回 1。
 */
export function runStyleTokensReport(options = {}) {
  const {
    strict = false,
    githubActions = process.env.GITHUB_ACTIONS === 'true',
    logger = console,
    ...analyzeOptions
  } = options;

  const start = Date.now();
  const result = analyzeStyleTokens(analyzeOptions);
  const elapsed = Date.now() - start;

  if (result.violations.length > 0) {
    logger.warn(
      `[report-style-tokens] ⚠ 发现 ${result.violations.length} 处样式变量提示（共扫描 ${result.fileCount} 个文件，耗时 ${elapsed}ms）：`,
    );
    for (const v of result.violations) {
      logger.warn(`  ⚠ ${v.message}`);
      if (githubActions) {
        logger.log(`::warning file=src/dashboard-front/${v.file},line=${v.line}::${v.message}`);
      }
    }
    if (!strict) {
      logger.warn('[report-style-tokens] 以上问题默认仅提示不阻断（如需严格阻断请传入 --strict）。');
    }
    return {
      exitCode: strict ? 1 : 0,
      result,
    };
  }

  logger.log(
    `[report-style-tokens] 通过：已巡检 ${result.fileCount} 个文件（SCSS 变量声明 ${result.scssDeclCount} 处，CSS 变量声明 ${result.cssDeclCount} 处、引用 ${result.cssUseCount} 处，耗时 ${elapsed}ms）。`,
  );
  return {
    exitCode: 0,
    result,
  };
}

const isEntrypoint = Boolean(
  process.argv[1]
  && fs.existsSync(process.argv[1])
  && fs.realpathSync.native(process.argv[1]) === fs.realpathSync.native(fileURLToPath(import.meta.url)),
);

if (isEntrypoint) {
  const strict = process.argv.includes('--strict');
  const { exitCode } = runStyleTokensReport({ strict });
  if (exitCode !== 0) {
    process.exit(exitCode);
  }
}
