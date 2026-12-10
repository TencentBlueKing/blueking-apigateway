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
 * 1. 检出全仓声明但 0 引用的死 SCSS 变量（区分文件私有变量与通过 @use/@forward/@import 导出的共享变量）；
 * 2. 检出全仓声明但 0 消费的死 CSS 自定义属性（自动放行第三方组件库 CSS 消费的主题覆写变量）；
 * 3. 检出无 fallback 且未在项目源码或已引入第三方库 CSS 中定义的悬浮 var(--*) 引用（防止运行时 IACVT 静默失效）；
 * 4. 不对硬编码色值字面量做硬拦截；默认以退出码 0 仅打印告警提示，传入 --strict 时以非 0 退出。
 *
 * 极少数由外部运行时读写或跨应用注入的变量，可在对应声明或引用上一行添加注释显式豁免：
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
  if (lineNumber <= 1) return false;
  const prevLine = lines[lineNumber - 2] || '';
  const curLine = lines[lineNumber - 1] || '';
  return IGNORE_DIRECTIVE_RE.test(prevLine) || IGNORE_DIRECTIVE_RE.test(curLine);
}

/**
 * 提取 CSS 表达式中的 var(--xxx[, fallback]) 引用（支持嵌套括号，如 var(--a, rgb(0 0 0 / 10%))）
 */
export function extractCssVarReferences(text) {
  const refs = [];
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
    if (/^--[a-zA-Z0-9_-]+$/.test(varName)) {
      refs.push({
        name: varName,
        hasFallback: fallback !== null && fallback.length > 0,
        fallback,
      });
    }

    // 递归提取 fallback 中嵌套的 var(--xxx)
    if (fallback && fallback.includes('var(')) {
      refs.push(...extractCssVarReferences(fallback));
    }

    idx = cursor;
  }

  return refs;
}

/** 提取 SCSS 文本片段中引用的 $var 名称列表 */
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

/** 解析 @use / @forward / @import 指向的本地 SCSS 文件路径 */
function resolveScssModulePath(fromFile, rawParams, srcDir) {
  const m = rawParams.match(/['"]([^'"]+)['"]/);
  if (!m) return null;
  const specifier = m[1];
  if (specifier.startsWith('sass:')) return null;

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

/** 扫描项目实际引入的第三方库 CSS，收集其定义与消费的 CSS 变量 */
function collectThirdPartyCssVars(rootDir) {
  const defined = new Set();
  const consumed = new Set();

  // 严格按项目真实运行时入口（main.ts + 按需组件样式）收集第三方 CSS，
  // 故意排除未被 main.ts 引入的 bkui-vue/dist/style.variable.css，确保可检出失效的 bkui 变量引用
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

  const scssDecls = [];
  const scssUses = [];
  const scssEdges = new Map();

  const cssVarDecls = [];
  const cssVarUses = [];

  function recordEdge(importerAbs, targetAbs) {
    if (!targetAbs) return;
    if (!scssEdges.has(importerAbs)) scssEdges.set(importerAbs, new Set());
    scssEdges.get(importerAbs).add(targetAbs);
  }

  function parseStyleBlock(cssText, absFile, relFile, baseLine, fileLines) {
    let root;
    try {
      root = postcssScss.parse(cssText, { from: relFile });
    }
    catch {
      return;
    }

    root.walkAtRules((atRule) => {
      const line = baseLine + (atRule.source?.start?.line || 1) - 1;
      if (['use', 'forward', 'import'].includes(atRule.name)) {
        const target = resolveScssModulePath(absFile, atRule.params, srcDir);
        recordEdge(absFile, target);
      }

      if (['include', 'if', 'else', 'return', 'media', 'while', 'warn', 'error', 'debug', 'use'].includes(atRule.name)) {
        for (const ref of extractScssVarReferences(atRule.params)) {
          scssUses.push({
            file: relFile,
            absFile,
            line,
            name: ref.name,
          });
        }
      }
      else if (atRule.name === 'each' || atRule.name === 'for') {
        const idx = atRule.params.indexOf(' in ');
        const idxFrom = atRule.params.indexOf(' from ');
        const rhs = idx >= 0 ? atRule.params.slice(idx + 4) : (idxFrom >= 0 ? atRule.params.slice(idxFrom + 6) : '');
        for (const ref of extractScssVarReferences(rhs)) {
          scssUses.push({
            file: relFile,
            absFile,
            line,
            name: ref.name,
          });
        }
      }

      if (atRule.params.includes('var(')) {
        for (const ref of extractCssVarReferences(atRule.params)) {
          cssVarUses.push({
            file: relFile,
            line,
            name: ref.name,
            hasFallback: ref.hasFallback,
            ignored: hasIgnoreDirective(fileLines, line),
          });
        }
      }
    });

    root.walkRules((rule) => {
      const line = baseLine + (rule.source?.start?.line || 1) - 1;
      if (rule.selector.includes('$')) {
        for (const ref of extractScssVarReferences(rule.selector)) {
          scssUses.push({
            file: relFile,
            absFile,
            line,
            name: ref.name,
          });
        }
      }
    });

    root.walkDecls((decl) => {
      const line = baseLine + (decl.source?.start?.line || 1) - 1;
      const prop = decl.prop.trim();
      const val = decl.value.trim();
      const ignored = hasIgnoreDirective(fileLines, line);

      if (prop.startsWith('$')) {
        scssDecls.push({
          file: relFile,
          absFile,
          line,
          name: prop,
          ignored,
        });
        for (const ref of extractScssVarReferences(val)) {
          if (ref.name !== prop) {
            scssUses.push({
              file: relFile,
              absFile,
              line,
              name: ref.name,
            });
          }
        }
        if (val.includes('var(')) {
          for (const ref of extractCssVarReferences(val)) {
            cssVarUses.push({
              file: relFile,
              line,
              name: ref.name,
              hasFallback: ref.hasFallback,
              ignored,
            });
          }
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
        for (const ref of extractScssVarReferences(`${prop}: ${val}`)) {
          scssUses.push({
            file: relFile,
            absFile,
            line,
            name: ref.name,
          });
        }
      }

      if (val.includes('var(')) {
        for (const ref of extractCssVarReferences(val)) {
          cssVarUses.push({
            file: relFile,
            line,
            name: ref.name,
            hasFallback: ref.hasFallback,
            ignored,
          });
        }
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
        cssVarUses.push({
          file: relFile,
          line,
          name: m[1],
          hasFallback: false,
          ignored,
        });
      }
      if (lineText.includes('var(')) {
        for (const ref of extractCssVarReferences(lineText)) {
          cssVarUses.push({
            file: relFile,
            line,
            name: ref.name,
            hasFallback: ref.hasFallback,
            ignored,
          });
        }
      }
      const unoVarRe = /\b[a-z-]+-\((--[a-zA-Z0-9_-]+)\)/g;
      while ((m = unoVarRe.exec(lineText)) !== null) {
        cssVarUses.push({
          file: relFile,
          line,
          name: m[1],
          hasFallback: false,
          ignored,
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

  // 构建 SCSS 反向依赖图（含传递 @forward/@use）以便判断共享模块中变量是否被下游消费
  const reverseScssDeps = new Map();
  for (const [importer, targets] of scssEdges.entries()) {
    for (const target of targets) {
      if (!reverseScssDeps.has(target)) reverseScssDeps.set(target, new Set());
      reverseScssDeps.get(target).add(importer);
    }
  }

  function collectTransitiveImporters(startAbs) {
    const visited = new Set([startAbs]);
    const queue = [startAbs];
    while (queue.length > 0) {
      const cur = queue.shift();
      const parents = reverseScssDeps.get(cur);
      if (!parents) continue;
      for (const parent of parents) {
        if (!visited.has(parent)) {
          visited.add(parent);
          queue.push(parent);
        }
      }
    }
    return visited;
  }

  const scssUsesByFileAndName = new Map();
  for (const use of scssUses) {
    const key = `${use.absFile}\0${use.name}`;
    scssUsesByFileAndName.set(key, (scssUsesByFileAndName.get(key) || 0) + 1);
  }

  const violations = [];

  // 1. 检出死 SCSS 变量
  for (const decl of scssDecls) {
    if (decl.ignored) continue;
    const reachableFiles = collectTransitiveImporters(decl.absFile);
    let used = false;
    for (const absFile of reachableFiles) {
      if (scssUsesByFileAndName.has(`${absFile}\0${decl.name}`)) {
        used = true;
        break;
      }
    }
    if (!used) {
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
  const usedCssVarNames = new Set(cssVarUses.map(u => u.name));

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

  // 3. 检出未定义的 var(--*) 引用（仅无 fallback 时提示，防止运行时 IACVT 静默失效）
  for (const use of cssVarUses) {
    if (use.ignored || use.hasFallback) continue;
    const isDefined = (
      declaredCssVarNames.has(use.name)
      || thirdParty.defined.has(use.name)
      || isEngineRuntimeCssVar(use.name)
    );
    if (!isDefined) {
      violations.push({
        type: 'undefined-css-var',
        file: use.file,
        line: use.line,
        name: use.name,
        message: `${use.file}:${use.line} 引用了未定义且无默认回退值的 CSS 变量 "var(${use.name})"，运行时将静默失效。`,
      });
    }
  }

  violations.sort((a, b) => a.file.localeCompare(b.file) || a.line - b.line || a.name.localeCompare(b.name));

  return {
    fileCount: sourceFiles.length,
    scssDeclCount: scssDecls.length,
    cssDeclCount: cssVarDecls.length,
    cssUseCount: cssVarUses.length,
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
