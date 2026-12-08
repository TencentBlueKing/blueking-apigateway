#!/usr/bin/env node
/**
 * 校验 src/locales/cn.json 与 src/locales/en.json 的一致性：
 * 1. 合法 JSON 且同层级无重复 key（避免 JSON.parse 静默覆盖）；
 * 2. 两份词条包的 key 集合与层级结构完全一致（使用路径段数组 JSON 编码避免点号 key 碰撞）；
 * 3. 同一 key（含嵌套 key）在两份文件中的行号完全一致。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const CN_PATH = path.join(ROOT_DIR, 'src/locales/cn.json');
const EN_PATH = path.join(ROOT_DIR, 'src/locales/en.json');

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
    if (ch === '{') return parseObject(segments);
    if (ch === '[') return parseArray(segments);
    if (ch === '"') {
      parseString();
      return 'primitive';
    }
    // 布尔、数字、null
    while (pos < len && !/[\s,}\]]/.test(source[pos])) {
      pos += 1;
    }
    return 'primitive';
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
      const valueKind = parseValue(segments);
      entries.set(encodedKey, {
        line: keyToken.line,
        kind: valueKind,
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

/**
 * 对比两份已解析的语言包，返回所有差异错误描述。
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
    }
    else if (cnInfo.line !== enInfo.line) {
      lineMismatches.push({
        displayPath: cnInfo.displayPath,
        cnLine: cnInfo.line,
        enLine: enInfo.line,
      });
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

  if (errors.length > 0) {
    console.error('[check-i18n] 国际化词条包校验失败：');
    for (const err of errors) {
      console.error(`  ✗ ${err}`);
    }
    process.exit(1);
  }

  console.log(`[check-i18n] 通过：cn.json 与 en.json 共 ${cn.entries.size} 条词条完全同步且行号一致。`);
}
