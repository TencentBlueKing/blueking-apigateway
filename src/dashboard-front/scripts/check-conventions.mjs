#!/usr/bin/env node
/**
 * 校验前端仓库的目录结构与命名硬约定（零第三方依赖）：
 * 1. 禁止在 src/hooks、src/utils、src/stores 根目录重新引入 index 桶文件（保护首屏体积与按路径直引）；
 * 2. ag- 目录前缀仅限 src/components/base/ 下使用，且 src/components/base/ 下组件目录均须以 ag- 开头；
 * 3. src/components/ 下所有非空目录须为 kebab-case（跳过 __tests__）；
 * 4. src/hooks/ 顶层文件须为 use-*.ts，src/stores/ 顶层文件须为 use[A-Z]*.ts。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC_DIR = path.join(ROOT_DIR, 'src');

const KEBAB_CASE_RE = /^[a-z][a-z0-9-]*$/;
const HOOK_FILE_RE = /^use-[a-z0-9-]+\.ts$/;
const STORE_FILE_RE = /^use[A-Z][a-zA-Z0-9]*\.ts$/;
const BARREL_NAMES = new Set(['index.ts', 'index.tsx', 'index.js', 'index.mjs']);

const errors = [];

/**
 * 判断目录（含子目录）是否包含任何实际文件，忽略本地残留的未跟踪空目录。
 */
function hasAnyFiles(dirPath) {
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isFile()) return true;
    if (entry.isDirectory() && hasAnyFiles(fullPath)) return true;
  }
  return false;
}

function toRel(fullPath) {
  return path.relative(ROOT_DIR, fullPath).replace(/\\/g, '/');
}

// 1. 禁止在 hooks / utils / stores 根目录引入桶文件
for (const dirRel of ['src/hooks', 'src/utils', 'src/stores']) {
  const dirPath = path.join(ROOT_DIR, dirRel);
  if (!fs.existsSync(dirPath)) continue;
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    if (entry.isFile() && BARREL_NAMES.has(entry.name)) {
      errors.push(`禁止在 ${dirRel}/ 引入桶文件 "${entry.name}"，调用方须按具体文件路径直引。`);
    }
  }
}

// 2. 校验 src/hooks 与 src/stores 顶层文件命名
const hooksDir = path.join(SRC_DIR, 'hooks');
if (fs.existsSync(hooksDir)) {
  for (const entry of fs.readdirSync(hooksDir, { withFileTypes: true })) {
    if (!entry.isFile()) continue;
    if (!HOOK_FILE_RE.test(entry.name)) {
      errors.push(`src/hooks/${entry.name} 不符合 Composable 命名规范（须为 use-*.ts，纯函数请放入 src/utils/）。`);
    }
  }
}

const storesDir = path.join(SRC_DIR, 'stores');
if (fs.existsSync(storesDir)) {
  for (const entry of fs.readdirSync(storesDir, { withFileTypes: true })) {
    if (!entry.isFile()) continue;
    if (!STORE_FILE_RE.test(entry.name)) {
      errors.push(`src/stores/${entry.name} 不符合全局 Store 命名规范（须为 useXxx.ts）。`);
    }
  }
}

// 3. 校验 src/components/ 目录命名与 ag- 前缀归属
const componentsDir = path.join(SRC_DIR, 'components');
const baseDir = path.join(componentsDir, 'base');

if (fs.existsSync(baseDir)) {
  for (const entry of fs.readdirSync(baseDir, { withFileTypes: true })) {
    if (!entry.isDirectory() || entry.name === '__tests__') continue;
    const fullPath = path.join(baseDir, entry.name);
    if (!hasAnyFiles(fullPath)) continue;
    if (!entry.name.startsWith('ag-')) {
      errors.push(`${toRel(fullPath)} 位于 src/components/base/ 下，目录名必须以 "ag-" 开头。`);
    }
  }
}

function walkComponentDirs(dirPath) {
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    if (!entry.isDirectory() || entry.name === '__tests__') continue;
    const fullPath = path.join(dirPath, entry.name);
    if (!hasAnyFiles(fullPath)) continue;

    if (!KEBAB_CASE_RE.test(entry.name)) {
      errors.push(`${toRel(fullPath)} 目录名必须使用 kebab-case。`);
    }

    const isInsideBase = fullPath === baseDir || fullPath.startsWith(`${baseDir}${path.sep}`);
    if (!isInsideBase && entry.name.startsWith('ag-')) {
      errors.push(`${toRel(fullPath)} 使用了 "ag-" 前缀，但该前缀仅限 src/components/base/ 基础组件使用。`);
    }

    walkComponentDirs(fullPath);
  }
}

if (fs.existsSync(componentsDir)) {
  walkComponentDirs(componentsDir);
}

if (errors.length > 0) {
  console.error('[check-conventions] 前端目录与结构约定校验失败：');
  for (const err of errors) {
    console.error(`  ✗ ${err}`);
  }
  process.exit(1);
}

console.log('[check-conventions] 通过：桶文件限制、目录 kebab-case、ag- 前缀归属及 hooks/stores 命名均符合约定。');
