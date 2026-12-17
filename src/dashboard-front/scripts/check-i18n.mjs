#!/usr/bin/env node
/**
 * 校验 src/locales/cn.json 与 src/locales/en.json 的一致性及源码静态 i18n key 完整性：
 * 1. 合法 JSON 且同层级无重复 key（避免 JSON.parse 静默覆盖）；
 * 2. 两份词条包的 key 集合与层级结构完全一致（使用路径段数组 JSON 编码避免点号 key 碰撞）；
 * 3. 同一 key（含嵌套 key）在两份文件中的行号完全一致；
 * 4. 所有词条均符合 vue-i18n 消息编译语法，且中英文同词条的插值占位符变量集合完全一致；
 * 5. 源码中所有 t('...') / $t('...') 与 <I18nT keypath="..."> 均必须使用静态字面量 key 且存在于词条包中（禁止动态拼接与变量透传）。
 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { parse as parseSfc } from 'vue/compiler-sfc';

const require = createRequire(import.meta.url);
// pnpm 严格模式下不直接依赖间接子包 @intlify/message-compiler，顺着 vue-i18n -> @intlify/core-base 链式解析
const vueI18nEntryPath = require.resolve('vue-i18n');
const coreBaseEntryPath = createRequire(vueI18nEntryPath).resolve('@intlify/core-base');
const { baseCompile } = createRequire(coreBaseEntryPath)('@intlify/message-compiler');

const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC_DIR = path.join(ROOT_DIR, 'src');
const CN_PATH = path.join(ROOT_DIR, 'src/locales/cn.json');
const EN_PATH = path.join(ROOT_DIR, 'src/locales/en.json');

const IGNORED_SOURCE_DIRS = new Set(['assets', '__tests__', 'node_modules', 'locales']);
const SOURCE_FILE_RE = /\.(vue|ts|tsx|js|jsx)$/;
const TEST_OR_DTS_RE = /\.(test|spec|d)\.[tj]sx?$/;
const I18N_T_TAG_RE = /^(?:I18nT|i18n-t)$/;
// 对齐 @vue/compiler-core 的 NodeTypes 枚举值（pnpm 严格模式下不直接依赖间接包 @vue/compiler-core，由单测直接验证真实 parseSfc 输出）
const VUE_AST_NODE_TYPES = Object.freeze({
  ELEMENT: 1,
  SIMPLE_EXPRESSION: 4,
  INTERPOLATION: 5,
  ATTRIBUTE: 6,
  DIRECTIVE: 7,
});
// 对齐 @intlify/message-compiler 的 AST NodeTypes（Named = 4, List = 5）
const INTLIFY_AST_NODE_TYPES = Object.freeze({
  NAMED: 4,
  LIST: 5,
});

/**
 * 递归解析 JSON 原文，记录每个 key 路径段数组对应的行号并检测同对象内的重复 key。
 * @param {string} source JSON 原始文本
 */
export function parseJsonWithLocations(source) {
  let pos = 0;
  let line = 1;
  const len = source.length;
  const duplicates = [];
  const entries = new Map();

  function formatPath(segments) {
    return segments.length === 1 ? segments[0] : segments.join(' > ');
  }

  function skipWhitespace() {
    while (pos < len) {
      const ch = source[pos];
      if (ch === '\n') {
        line += 1;
        pos += 1;
      }
      else if (ch === ' ' || ch === '\t' || ch === '\r') {
        pos += 1;
      }
      else {
        break;
      }
    }
  }

  function parseString() {
    const startLine = line;
    const start = pos;
    pos += 1; // 跳过起始引号
    while (pos < len) {
      const ch = source[pos];
      if (ch === '\\') {
        pos += 2;
      }
      else if (ch === '"') {
        pos += 1;
        return {
          value: JSON.parse(source.slice(start, pos)),
          line: startLine,
        };
      }
      else {
        if (ch === '\n') line += 1;
        pos += 1;
      }
    }
    throw new SyntaxError(`未闭合的字符串字面量（第 ${startLine} 行）`);
  }

  function parseValue(segments) {
    skipWhitespace();
    const ch = source[pos];
    if (ch === '{') {
      return {
        kind: parseObject(segments),
        value: undefined,
      };
    }
    if (ch === '[') {
      return {
        kind: parseArray(segments),
        value: undefined,
      };
    }
    if (ch === '"') {
      const strToken = parseString();
      return {
        kind: 'primitive',
        value: strToken.value,
      };
    }
    // 布尔、数字、null
    while (pos < len && !/[\s,}\]]/.test(source[pos])) {
      pos += 1;
    }
    return {
      kind: 'primitive',
      value: undefined,
    };
  }

  function parseArray(segments) {
    pos += 1; // 跳过 '['
    skipWhitespace();
    if (source[pos] === ']') {
      pos += 1;
      return 'array';
    }
    let idx = 0;
    while (pos < len) {
      parseValue([...segments, `[${idx}]`]);
      idx += 1;
      skipWhitespace();
      if (source[pos] === ',') {
        pos += 1;
      }
      else if (source[pos] === ']') {
        pos += 1;
        return 'array';
      }
      else {
        throw new SyntaxError(`数组解析异常（第 ${line} 行）`);
      }
    }
    throw new SyntaxError(`未闭合的数组（第 ${line} 行）`);
  }

  function parseObject(prefixSegments) {
    pos += 1; // 跳过 '{'
    skipWhitespace();
    const seen = new Map();
    if (source[pos] === '}') {
      pos += 1;
      return 'object';
    }
    while (pos < len) {
      skipWhitespace();
      if (source[pos] !== '"') {
        throw new SyntaxError(`对象 key 必须为字符串（第 ${line} 行）`);
      }
      const keyToken = parseString();
      const segments = [...prefixSegments, keyToken.value];
      // 以路径段数组的 JSON 序列化作为无歧义 Map 键，避免带点号的字面 key 与嵌套路径碰撞
      const encodedKey = JSON.stringify(segments);
      const displayPath = formatPath(segments);

      if (seen.has(keyToken.value)) {
        duplicates.push({
          displayPath,
          firstLine: seen.get(keyToken.value),
          duplicateLine: keyToken.line,
        });
      }
      else {
        seen.set(keyToken.value, keyToken.line);
      }

      skipWhitespace();
      if (source[pos] !== ':') {
        throw new SyntaxError(`缺少冒号分隔符（第 ${line} 行）`);
      }
      pos += 1;
      const parsedValue = parseValue(segments);
      entries.set(encodedKey, {
        line: keyToken.line,
        kind: parsedValue.kind,
        value: parsedValue.value,
        displayPath,
      });

      skipWhitespace();
      if (source[pos] === ',') {
        pos += 1;
      }
      else if (source[pos] === '}') {
        pos += 1;
        return 'object';
      }
      else {
        throw new SyntaxError(`对象解析异常（第 ${line} 行）`);
      }
    }
    throw new SyntaxError(`未闭合的对象（第 ${line} 行）`);
  }

  // 先用标准 JSON.parse 校验语法合法性
  JSON.parse(source);
  skipWhitespace();
  if (source[pos] !== '{') {
    throw new SyntaxError('语言包根节点必须为 JSON 对象');
  }
  parseObject([]);
  return {
    entries,
    duplicates,
  };
}

function collectAstPlaceholders(node, out) {
  if (!node || typeof node !== 'object') return;
  if (node.type === INTLIFY_AST_NODE_TYPES.NAMED && typeof node.key === 'string') {
    out.add(`{${node.key}}`);
  }
  else if (node.type === INTLIFY_AST_NODE_TYPES.LIST && typeof node.index === 'number') {
    out.add(`{${node.index}}`);
  }
  for (const val of Object.values(node)) {
    if (Array.isArray(val)) {
      for (const item of val) collectAstPlaceholders(item, out);
    }
    else if (val && typeof val === 'object') {
      collectAstPlaceholders(val, out);
    }
  }
}

/**
 * 使用 vue-i18n 底层 @intlify/message-compiler 校验单条词条消息语法并提取 AST 插值占位符。
 * @param {string} message 词条原文
 */
export function analyzeLocaleMessage(message) {
  const syntaxErrors = [];
  const placeholders = new Set();
  const compiled = baseCompile(message, {
    jit: true,
    onError(err) {
      syntaxErrors.push(err.message);
    },
  });
  if (syntaxErrors.length === 0 && compiled?.ast) {
    collectAstPlaceholders(compiled.ast, placeholders);
  }
  return {
    syntaxErrors,
    placeholders: [...placeholders].sort(),
  };
}

/**
 * 对比两份已解析的语言包，返回所有差异与消息语法错误描述。
 */
export function compareLocales(cn, en) {
  const errors = [];

  for (const dup of cn.duplicates) {
    errors.push(`cn.json 存在重复 key "${dup.displayPath}"（第 ${dup.firstLine} 行与第 ${dup.duplicateLine} 行）`);
  }
  for (const dup of en.duplicates) {
    errors.push(`en.json 存在重复 key "${dup.displayPath}"（第 ${dup.firstLine} 行与第 ${dup.duplicateLine} 行）`);
  }

  for (const [encodedKey, info] of cn.entries) {
    if (!en.entries.has(encodedKey)) {
      errors.push(`en.json 缺失词条 "${info.displayPath}"（cn.json 第 ${info.line} 行）`);
    }
  }
  for (const [encodedKey, info] of en.entries) {
    if (!cn.entries.has(encodedKey)) {
      errors.push(`cn.json 缺失词条 "${info.displayPath}"（en.json 第 ${info.line} 行）`);
    }
  }

  const lineMismatches = [];
  for (const [encodedKey, cnInfo] of cn.entries) {
    const enInfo = en.entries.get(encodedKey);
    if (!enInfo) continue;
    if (cnInfo.kind !== enInfo.kind) {
      errors.push(`词条 "${cnInfo.displayPath}" 值结构不一致（cn.json 为 ${cnInfo.kind}，en.json 为 ${enInfo.kind}）`);
      continue;
    }
    if (cnInfo.line !== enInfo.line) {
      lineMismatches.push({
        displayPath: cnInfo.displayPath,
        cnLine: cnInfo.line,
        enLine: enInfo.line,
      });
    }
    if (typeof cnInfo.value === 'string' && typeof enInfo.value === 'string') {
      const cnAnalysis = analyzeLocaleMessage(cnInfo.value);
      const enAnalysis = analyzeLocaleMessage(enInfo.value);
      for (const msg of cnAnalysis.syntaxErrors) {
        errors.push(`cn.json 第 ${cnInfo.line} 行词条 "${cnInfo.displayPath}" 消息语法错误: ${msg}`);
      }
      for (const msg of enAnalysis.syntaxErrors) {
        errors.push(`en.json 第 ${enInfo.line} 行词条 "${enInfo.displayPath}" 消息语法错误: ${msg}`);
      }
      if (
        cnAnalysis.syntaxErrors.length === 0
        && enAnalysis.syntaxErrors.length === 0
        && JSON.stringify(cnAnalysis.placeholders) !== JSON.stringify(enAnalysis.placeholders)
      ) {
        errors.push(
          `词条 "${cnInfo.displayPath}"（第 ${cnInfo.line} 行）中英文插值占位符不一致：`
          + `cn.json 为 [${cnAnalysis.placeholders.join(', ')}]，`
          + `en.json 为 [${enAnalysis.placeholders.join(', ')}]`,
        );
      }
    }
  }

  if (lineMismatches.length > 0) {
    const sample = lineMismatches
      .slice(0, 10)
      .map(m => `  - "${m.displayPath}": cn.json 第 ${m.cnLine} 行 vs en.json 第 ${m.enLine} 行`)
      .join('\n');
    errors.push(
      `cn.json 与 en.json 共有 ${lineMismatches.length} 处词条行号不一致（请保持同一词条在两份文件位于相同行号）:\n${sample}`
      + (lineMismatches.length > 10 ? `\n  ... 其余 ${lineMismatches.length - 10} 处已省略` : ''),
    );
  }

  return errors;
}

/**
 * 判断某个词条 key 是否存在于已解析的词条包中（兼容扁平含点号 key 与嵌套点路径 key）。
 */
export function hasLocaleKey(entries, key) {
  const flatEntry = entries.get(JSON.stringify([key]));
  if (flatEntry && flatEntry.kind === 'primitive') return true;
  if (key.includes('.')) {
    const nestedEntry = entries.get(JSON.stringify(key.split('.')));
    if (nestedEntry && nestedEntry.kind === 'primitive') return true;
  }
  return false;
}

function isI18nCallExpression(expr, sourceFile) {
  if (ts.isIdentifier(expr)) {
    return expr.text === 't' || expr.text === '$t';
  }
  if (ts.isPropertyAccessExpression(expr)) {
    const propName = expr.name.text;
    if (propName === '$t') return true;
    if (propName === 't') {
      const target = expr.expression.getText(sourceFile);
      return target === 'i18n.global' || target === 'i18n' || target === 'this' || target.endsWith('.global');
    }
  }
  return false;
}

function extractI18nKeysFromScript(code, relPath, baseLine, isJsx, isExpression, results, dynamicResults) {
  const wrapped = isExpression ? `(${code})` : code;
  const sf = ts.createSourceFile(
    relPath,
    wrapped,
    ts.ScriptTarget.Latest,
    true,
    isJsx ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );

  function visit(node) {
    if (ts.isCallExpression(node) && isI18nCallExpression(node.expression, sf) && node.arguments.length >= 1) {
      let firstArg = node.arguments[0];
      while (ts.isParenthesizedExpression(firstArg)) {
        firstArg = firstArg.expression;
      }
      const { line } = sf.getLineAndCharacterOfPosition(firstArg.getStart(sf));
      if (ts.isStringLiteral(firstArg) || ts.isNoSubstitutionTemplateLiteral(firstArg)) {
        const key = firstArg.text;
        if (key) {
          results.push({
            file: relPath,
            line: baseLine + line,
            key,
          });
        }
      }
      else {
        dynamicResults.push({
          file: relPath,
          line: baseLine + line,
          expression: node.getText(sf).replace(/\s+/g, ' '),
        });
      }
    }
    ts.forEachChild(node, visit);
  }

  visit(sf);
}

function extractStaticStringExpression(code) {
  const sf = ts.createSourceFile('expr.ts', `(${code})`, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
  const stmt = sf.statements[0];
  if (!stmt || !ts.isExpressionStatement(stmt)) return null;
  let expr = stmt.expression;
  while (ts.isParenthesizedExpression(expr)) {
    expr = expr.expression;
  }
  if (ts.isStringLiteral(expr) || ts.isNoSubstitutionTemplateLiteral(expr)) {
    return expr.text || null;
  }
  return null;
}

function walkTemplateAst(node, relPath, results, dynamicResults) {
  if (!node || typeof node !== 'object') return;
  if (node.type === VUE_AST_NODE_TYPES.INTERPOLATION && node.content?.type === VUE_AST_NODE_TYPES.SIMPLE_EXPRESSION) {
    extractI18nKeysFromScript(
      node.content.content,
      relPath,
      node.content.loc.start.line,
      false,
      true,
      results,
      dynamicResults,
    );
  }
  const isI18nTElement = node.type === VUE_AST_NODE_TYPES.ELEMENT && I18N_T_TAG_RE.test(node.tag || '');
  if (Array.isArray(node.props)) {
    for (const prop of node.props) {
      if (isI18nTElement && prop.type === VUE_AST_NODE_TYPES.ATTRIBUTE && prop.name === 'keypath') {
        const key = prop.value?.content;
        if (key) {
          results.push({
            file: relPath,
            line: prop.loc.start.line,
            key,
          });
        }
        continue;
      }
      if (prop.type === VUE_AST_NODE_TYPES.DIRECTIVE && prop.exp?.type === VUE_AST_NODE_TYPES.SIMPLE_EXPRESSION) {
        if (isI18nTElement && prop.name === 'bind' && prop.arg?.content === 'keypath') {
          const staticKey = extractStaticStringExpression(prop.exp.content);
          if (staticKey) {
            results.push({
              file: relPath,
              line: prop.exp.loc.start.line,
              key: staticKey,
            });
          }
          else {
            dynamicResults.push({
              file: relPath,
              line: prop.exp.loc.start.line,
              expression: `<${node.tag} :keypath="${prop.exp.content.replace(/\s+/g, ' ')}" />`,
            });
          }
          continue;
        }
        const isEventHandler = prop.name === 'on';
        extractI18nKeysFromScript(
          prop.exp.content,
          relPath,
          prop.exp.loc.start.line,
          false,
          !isEventHandler,
          results,
          dynamicResults,
        );
      }
    }
  }
  if (Array.isArray(node.children)) {
    for (const child of node.children) walkTemplateAst(child, relPath, results, dynamicResults);
  }
  if (Array.isArray(node.branches)) {
    for (const branch of node.branches) walkTemplateAst(branch, relPath, results, dynamicResults);
  }
}

/**
 * 从单个源码文本提取所有静态字面量与动态 i18n 调用。
 */
export function extractI18nCallsFromSource(source, relPath) {
  const calls = [];
  const dynamicCalls = [];
  if (relPath.endsWith('.vue')) {
    const { descriptor } = parseSfc(source, { filename: relPath });
    if (descriptor.template?.ast) {
      walkTemplateAst(descriptor.template.ast, relPath, calls, dynamicCalls);
    }
    if (descriptor.script) {
      const isJsx = descriptor.script.lang === 'tsx' || descriptor.script.lang === 'jsx';
      extractI18nKeysFromScript(
        descriptor.script.content,
        relPath,
        descriptor.script.loc.start.line,
        isJsx,
        false,
        calls,
        dynamicCalls,
      );
    }
    if (descriptor.scriptSetup) {
      const isJsx = descriptor.scriptSetup.lang === 'tsx' || descriptor.scriptSetup.lang === 'jsx';
      extractI18nKeysFromScript(
        descriptor.scriptSetup.content,
        relPath,
        descriptor.scriptSetup.loc.start.line,
        isJsx,
        false,
        calls,
        dynamicCalls,
      );
    }
    return {
      calls,
      dynamicCalls,
    };
  }
  const isJsx = relPath.endsWith('.tsx') || relPath.endsWith('.jsx');
  extractI18nKeysFromScript(source, relPath, 1, isJsx, false, calls, dynamicCalls);
  return {
    calls,
    dynamicCalls,
  };
}

/**
 * 从单个源码文本提取所有静态字面量 t('...') / $t('...') / <I18nT keypath="..."> 调用。
 */
export function extractStaticI18nCallsFromSource(source, relPath) {
  return extractI18nCallsFromSource(source, relPath).calls;
}

function collectSourceFiles(dir, files = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (IGNORED_SOURCE_DIRS.has(entry.name)) continue;
      collectSourceFiles(fullPath, files);
    }
    else if (SOURCE_FILE_RE.test(entry.name) && !TEST_OR_DTS_RE.test(entry.name)) {
      files.push(fullPath);
    }
  }
  return files;
}

/**
 * 扫描 src/ 下所有非测试源码文件，校验静态 t()/$t() key 均存在于词条包。
 */
export function checkSourceI18nKeys(srcDir, localeEntries) {
  const files = collectSourceFiles(srcDir);
  const missing = [];
  const dynamicCalls = [];
  let totalCalls = 0;

  for (const fullPath of files) {
    const relPath = path.relative(ROOT_DIR, fullPath).replace(/\\/g, '/');
    const source = fs.readFileSync(fullPath, 'utf8');
    const { calls, dynamicCalls: fileDynamicCalls } = extractI18nCallsFromSource(source, relPath);
    totalCalls += calls.length;
    for (const call of calls) {
      if (!hasLocaleKey(localeEntries, call.key)) {
        missing.push(call);
      }
    }
    dynamicCalls.push(...fileDynamicCalls);
  }

  return {
    fileCount: files.length,
    totalCalls,
    missing,
    dynamicCalls,
  };
}

function loadLocale(filePath, label) {
  const raw = fs.readFileSync(filePath, 'utf8');
  try {
    return parseJsonWithLocations(raw);
  }
  catch (err) {
    console.error(`[check-i18n] ${label} 解析失败: ${err.message}`);
    process.exit(1);
  }
}

const isEntrypoint = Boolean(
  process.argv[1]
  && fs.existsSync(process.argv[1])
  && fs.realpathSync.native(process.argv[1]) === fs.realpathSync.native(fileURLToPath(import.meta.url)),
);

if (isEntrypoint) {
  const cn = loadLocale(CN_PATH, 'src/locales/cn.json');
  const en = loadLocale(EN_PATH, 'src/locales/en.json');
  const errors = compareLocales(cn, en);
  const sourceResult = checkSourceI18nKeys(SRC_DIR, cn.entries);

  for (const item of sourceResult.missing) {
    errors.push(`${item.file}:${item.line} 使用了词条包中缺失的静态 key ${JSON.stringify(item.key)}`);
  }
  for (const item of sourceResult.dynamicCalls) {
    errors.push(
      `${item.file}:${item.line} 禁止使用动态翻译 key（${item.expression}），`
      + '请改用静态字面量；含变量时用具名插值 t(\'...{name}...\', { name })，分支改写为 cond ? t(\'A\') : t(\'B\')',
    );
  }

  if (errors.length > 0) {
    console.error('[check-i18n] 国际化词条包校验失败：');
    for (const err of errors) {
      console.error(`  ✗ ${err}`);
    }
    process.exit(1);
  }

  console.log(
    `[check-i18n] 通过：cn.json 与 en.json 共 ${cn.entries.size} 条词条完全同步、行号与占位符一致且消息语法合法，`
    + `源码 ${sourceResult.fileCount} 个文件 ${sourceResult.totalCalls} 处静态 t()/$t()/<I18nT> 调用全部命中。`,
  );
}
