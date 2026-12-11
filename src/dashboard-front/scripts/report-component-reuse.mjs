#!/usr/bin/env node
/**
 * 统计 src/components/ 下各组件单元的跨模块复用度（非阻断架构巡检报告）：
 * - 默认按消费功能模块去重统计（自动覆盖 ESM import、动态 import() 以及 main.ts 全局注册组件的模板使用）；
 * - 标出消费模块数 < 2 的组件供架构整理参考；
 * - 默认以退出码 0 退出（非阻断），传入 --strict 时若有 < 2 模块复用的组件则以非 0 退出。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const COMPONENT_GROUPS = new Set(['ai', 'base', 'mcp', 'plugin', 'release', 'user']);
const SKIP_DIRS = new Set(['__tests__', 'assets', 'node_modules']);
const SOURCE_FILE_RE = /\.(vue|[tj]sx?)$/;
const TEST_OR_DTS_RE = /\.(test|spec|d)\.[tj]sx?$/;

function toPosix(p) {
  return p.replace(/\\/g, '/');
}

function toRel(rootDir, fullPath) {
  return toPosix(path.relative(rootDir, fullPath));
}

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function collectSourceFiles(dirPath, files = []) {
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isDirectory()) {
      if (SKIP_DIRS.has(entry.name)) continue;
      collectSourceFiles(fullPath, files);
    }
    else if (SOURCE_FILE_RE.test(entry.name) && !TEST_OR_DTS_RE.test(entry.name)) {
      files.push(fullPath);
    }
  }
  return files;
}

function hasAnyFiles(dirPath) {
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isFile()) return true;
    if (entry.isDirectory() && hasAnyFiles(fullPath)) return true;
  }
  return false;
}

/**
 * 枚举 src/components/ 下的所有非空组件单元目录。
 */
function discoverComponentUnits(componentsDir) {
  if (!fs.existsSync(componentsDir)) return [];
  const units = [];
  for (const entry of fs.readdirSync(componentsDir, { withFileTypes: true })) {
    if (!entry.isDirectory() || SKIP_DIRS.has(entry.name)) continue;
    const fullPath = path.join(componentsDir, entry.name);
    if (!hasAnyFiles(fullPath)) continue;
    if (COMPONENT_GROUPS.has(entry.name)) {
      for (const child of fs.readdirSync(fullPath, { withFileTypes: true })) {
        if (!child.isDirectory() || SKIP_DIRS.has(child.name)) continue;
        const childPath = path.join(fullPath, child.name);
        if (!hasAnyFiles(childPath)) continue;
        units.push(toPosix(path.join('src/components', entry.name, child.name)));
      }
    }
    else {
      units.push(toPosix(path.join('src/components', entry.name)));
    }
  }
  return units.sort();
}

/**
 * 从 src/main.ts 解析 app.component('Name', ImportedIdent) 全局注册的组件及其所属单元。
 */
function discoverGlobalComponents(srcDir, units) {
  const mainPath = path.join(srcDir, 'main.ts');
  if (!fs.existsSync(mainPath)) return [];
  const source = fs.readFileSync(mainPath, 'utf8');
  const importMap = new Map();
  const importRe = /import\s+([A-Za-z_$][\w$]*)\s+from\s+['"]([^'"]+)['"]/g;
  for (const match of source.matchAll(importRe)) {
    importMap.set(match[1], match[2]);
  }

  const globals = [];
  const registerRe = /\.component\(\s*['"]([A-Za-z][A-Za-z0-9]*)['"]\s*,\s*([A-Za-z_$][\w$]*)\s*\)/g;
  for (const match of source.matchAll(registerRe)) {
    const tagName = match[1];
    const ident = match[2];
    const spec = importMap.get(ident);
    if (!spec || !spec.startsWith('@/components/')) continue;
    const relTarget = `src/${spec.slice(2)}`;
    const unit = units.find(u => relTarget === u || relTarget.startsWith(`${u}/`));
    if (unit) {
      const kebab = tagName.replace(/([a-z0-9])([A-Z])/g, '$1-$2').toLowerCase();
      globals.push({
        tagName,
        kebab,
        unit,
        pattern: new RegExp(`<(${escapeRegExp(tagName)}|${escapeRegExp(kebab)})(?=[\\s/>])`),
      });
    }
  }
  return globals;
}

/**
 * 将消费文件路径归类到所属功能模块（按一级视图域 / 布局域 / 组件单元去重）。
 */
function resolveConsumerModule(relFilePath) {
  const parts = relFilePath.split('/');
  if (parts[0] === 'src' && parts[1] === 'views' && parts[2]) {
    return `views/${parts[2]}`;
  }
  if (parts[0] === 'src' && parts[1] === 'layout' && parts[2]) {
    return `layout/${parts[2]}`;
  }
  if (parts[0] === 'src' && parts[1] === 'components' && parts[2]) {
    if (COMPONENT_GROUPS.has(parts[2]) && parts[3]) {
      return `components/${parts[2]}/${parts[3]}`;
    }
    return `components/${parts[2]}`;
  }
  return relFilePath;
}

function resolveImportToUnit(fromFile, specifier, units, rootDir) {
  let targetRel = null;
  if (specifier.startsWith('@/components/')) {
    targetRel = `src/${specifier.slice(2)}`;
  }
  else if (specifier.startsWith('./') || specifier.startsWith('../')) {
    const resolved = path.resolve(path.dirname(fromFile), specifier);
    const rel = toRel(rootDir, resolved);
    if (rel.startsWith('src/components/')) {
      targetRel = rel;
    }
  }
  if (!targetRel) return null;
  return units.find(u => targetRel === u || targetRel.startsWith(`${u}/`)) ?? null;
}

export function analyzeComponentReuse(rootDir = ROOT_DIR) {
  const srcDir = path.join(rootDir, 'src');
  const componentsDir = path.join(srcDir, 'components');
  const units = discoverComponentUnits(componentsDir);
  const globals = discoverGlobalComponents(srcDir, units);
  const globalUnitSet = new Set(globals.map(g => g.unit));
  const consumersByUnit = new Map(units.map(u => [u, new Set()]));
  const files = fs.existsSync(srcDir) ? collectSourceFiles(srcDir) : [];

  const importRe = /(?:from\s+|import\s*\(\s*)['"]([^'"]+)['"]/g;

  for (const fullPath of files) {
    const relPath = toRel(rootDir, fullPath);
    const source = fs.readFileSync(fullPath, 'utf8');
    const consumerModule = resolveConsumerModule(relPath);

    // 1. 静态 import 与动态 import()
    for (const match of source.matchAll(importRe)) {
      const unit = resolveImportToUnit(fullPath, match[1], units, rootDir);
      if (!unit) continue;
      // 忽略组件自身内部文件互引
      if (relPath === unit || relPath.startsWith(`${unit}/`)) continue;
      // 全局注册组件在 src/main.ts 中的注册语句不计作业务消费，改由模板实际使用统计
      if (relPath === 'src/main.ts' && globalUnitSet.has(unit)) continue;
      consumersByUnit.get(unit).add(consumerModule);
    }

    // 2. 全局注册组件的模板/JSX 标签引用
    if (relPath.endsWith('.vue') || relPath.endsWith('.tsx') || relPath.endsWith('.jsx')) {
      for (const g of globals) {
        if (relPath === g.unit || relPath.startsWith(`${g.unit}/`)) continue;
        if (g.pattern.test(source)) {
          consumersByUnit.get(g.unit).add(consumerModule);
        }
      }
    }
  }

  return units.map((unit) => {
    const modules = [...consumersByUnit.get(unit)].sort();
    return {
      unit,
      isGlobal: globalUnitSet.has(unit),
      moduleCount: modules.length,
      modules,
    };
  }).sort((a, b) => a.moduleCount - b.moduleCount || a.unit.localeCompare(b.unit));
}

const isEntrypoint = Boolean(
  process.argv[1]
  && fs.existsSync(process.argv[1])
  && fs.realpathSync.native(process.argv[1]) === fs.realpathSync.native(fileURLToPath(import.meta.url)),
);

if (isEntrypoint) {
  const strict = process.argv.includes('--strict');
  const results = analyzeComponentReuse();
  const underused = results.filter(r => r.moduleCount < 2);

  console.log(`[report-component-reuse] 共统计 ${results.length} 个组件单元（按消费功能模块去重）：\n`);
  for (const item of results) {
    const flag = item.moduleCount < 2 ? '⚠' : '✓';
    const globalTag = item.isGlobal ? ' [全局注册]' : '';
    const detail = item.moduleCount <= 3 ? ` (${item.modules.join(', ') || '无引用'})` : '';
    console.log(`  ${flag} ${String(item.moduleCount).padStart(2, ' ')} 个模块 | ${item.unit}${globalTag}${detail}`);
  }

  console.log('');
  if (underused.length > 0) {
    console.log(`[report-component-reuse] 共 ${underused.length} 个组件当前消费模块 < 2（仅供架构下沉评估，默认非阻断）。`);
    if (strict) {
      process.exit(1);
    }
  }
  else {
    console.log('[report-component-reuse] 所有公共组件均被 2 个及以上功能模块复用。');
  }
}
