#!/usr/bin/env node
/**
 * 校验前端仓库的目录结构、命名约定、路径别名同步、模块顶层 Store 调用与 API 服务约束：
 * 1. 禁止在 src/hooks、src/utils、src/stores 根目录重新引入 index 桶文件（保护首屏体积与按路径直引）；
 * 2. ag- 目录前缀仅限 src/components/base/ 下使用（不强制 base/ 下目录必须以 ag- 开头）；
 * 3. src/ 下所有非空目录须为 kebab-case（跳过 __tests__ 与 assets）；
 * 4. src/ 下所有 .vue 文件名须为 PascalCase（含 Index.vue / App.vue，豁免 src/views/404.vue）；
 * 5. src/hooks/ 顶层文件须为 use-*.ts，src/stores/ 顶层文件须为 use[A-Z]*.ts；
 * 6. src/images/ 下所有静态图片文件名须为小写 kebab-case（含小写扩展名）；
 * 7. vite.config.ts、vitest.config.ts 与 tsconfig.app.json 的路径别名保持同步；
 * 8. 非 <script setup> 模块顶层（import 执行期）禁止直接调用 Pinia Store useXxx()；
 * 9. src/services/source/ 同 HTTP method + 规范化路径不得重复定义，且网关实例接口首参须为 gatewayId: number。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { parse as parseSfc } from 'vue/compiler-sfc';

const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const KEBAB_CASE_RE = /^[a-z][a-z0-9-]*$/;
const PASCAL_VUE_RE = /^[A-Z][a-zA-Z0-9]*\.vue$/;
const HOOK_FILE_RE = /^use-[a-z0-9-]+\.ts$/;
const STORE_FILE_RE = /^use[A-Z][a-zA-Z0-9]*\.ts$/;
const IMAGE_EXT_RE = /\.(?:png|jpe?g|webp|svg|gif|avif|ico|bmp)$/i;
const IMAGE_FILE_RE = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*\.[a-z0-9]+$/;
const BARREL_NAMES = new Set(['index.ts', 'index.tsx', 'index.js', 'index.mjs']);
const SKIP_DIRS = new Set(['__tests__', 'assets', 'node_modules']);
const VUE_NAME_EXEMPTIONS = new Set(['src/views/404.vue']);
const TEST_OR_DTS_RE = /\.(test|spec|d)\.[tj]sx?$/;
const TS_ONLY_ALIASES = new Set(['tdesign-icons-vue-next']);
const HTTP_METHODS = new Set(['get', 'post', 'put', 'patch', 'delete', 'download']);

function hasAnyFiles(dirPath) {
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isFile()) return true;
    if (entry.isDirectory() && hasAnyFiles(fullPath)) return true;
  }
  return false;
}

function toRel(rootDir, fullPath) {
  return path.relative(rootDir, fullPath).replace(/\\/g, '/');
}

function collectFiles(dirPath, filterFn, files = []) {
  if (!fs.existsSync(dirPath)) return files;
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isDirectory()) {
      if (SKIP_DIRS.has(entry.name)) continue;
      collectFiles(fullPath, filterFn, files);
    }
    else if (filterFn(fullPath, entry.name)) {
      files.push(fullPath);
    }
  }
  return files;
}

// ============================================================================
// 1. 目录结构、桶文件与命名约定
// ============================================================================
export function checkDirectoryConventions(rootDir = ROOT_DIR) {
  const errors = [];
  const srcDir = path.join(rootDir, 'src');

  for (const dirRel of ['src/hooks', 'src/utils', 'src/stores']) {
    const dirPath = path.join(rootDir, dirRel);
    if (!fs.existsSync(dirPath)) continue;
    for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
      if (entry.isFile() && BARREL_NAMES.has(entry.name)) {
        errors.push(`禁止在 ${dirRel}/ 引入桶文件 "${entry.name}"，调用方须按具体文件路径直引。`);
      }
    }
  }

  const hooksDir = path.join(srcDir, 'hooks');
  if (fs.existsSync(hooksDir)) {
    for (const entry of fs.readdirSync(hooksDir, { withFileTypes: true })) {
      if (!entry.isFile()) continue;
      if (!HOOK_FILE_RE.test(entry.name)) {
        errors.push(`src/hooks/${entry.name} 不符合 Composable 命名规范（须为 use-*.ts，纯函数请放入 src/utils/）。`);
      }
    }
  }

  const storesDir = path.join(srcDir, 'stores');
  if (fs.existsSync(storesDir)) {
    for (const entry of fs.readdirSync(storesDir, { withFileTypes: true })) {
      if (!entry.isFile()) continue;
      if (!STORE_FILE_RE.test(entry.name)) {
        errors.push(`src/stores/${entry.name} 不符合全局 Store 命名规范（须为 useXxx.ts）。`);
      }
    }
  }

  const componentsDir = path.join(srcDir, 'components');
  const baseDir = path.join(componentsDir, 'base');
  const imagesDir = path.join(srcDir, 'images');

  function walkSrc(dirPath) {
    for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
      const fullPath = path.join(dirPath, entry.name);
      const relPath = toRel(rootDir, fullPath);

      if (entry.isDirectory()) {
        if (SKIP_DIRS.has(entry.name)) continue;
        if (!hasAnyFiles(fullPath)) continue;

        if (!KEBAB_CASE_RE.test(entry.name)) {
          errors.push(`${relPath} 目录名必须使用 kebab-case。`);
        }

        const isInsideComponents = fullPath.startsWith(`${componentsDir}${path.sep}`);
        const isInsideBase = fullPath === baseDir || fullPath.startsWith(`${baseDir}${path.sep}`);
        if (isInsideComponents && !isInsideBase && entry.name.startsWith('ag-')) {
          errors.push(`${relPath} 使用了 "ag-" 前缀，但该前缀仅限 src/components/base/ 基础组件使用。`);
        }

        walkSrc(fullPath);
      }
      else if (entry.isFile() && entry.name.endsWith('.vue')) {
        if (!VUE_NAME_EXEMPTIONS.has(relPath) && !PASCAL_VUE_RE.test(entry.name)) {
          errors.push(`${relPath} 文件名必须使用 PascalCase（目录型入口命名为 Index.vue）。`);
        }
      }
      else if (
        entry.isFile()
        && fullPath.startsWith(`${imagesDir}${path.sep}`)
        && IMAGE_EXT_RE.test(entry.name)
        && !IMAGE_FILE_RE.test(entry.name)
      ) {
        errors.push(`${relPath} 静态图片文件名必须使用小写 kebab-case（含小写扩展名）。`);
      }
    }
  }

  if (fs.existsSync(srcDir)) {
    walkSrc(srcDir);
  }

  return errors;
}

// ============================================================================
// 2. Vite / Vitest / TS 路径别名同步校验
// ============================================================================
function normalizeAliasTarget(rawTarget) {
  const cleaned = rawTarget.replace(/\\/g, '/').replace(/\/+$/, '');
  return cleaned;
}

function resolveViteAliasExpr(expr) {
  if (ts.isStringLiteral(expr) || ts.isNoSubstitutionTemplateLiteral(expr)) {
    return normalizeAliasTarget(expr.text);
  }
  // 支持 fileURLToPath(new URL('./src', import.meta.url))
  if (ts.isCallExpression(expr) && ts.isIdentifier(expr.expression) && expr.expression.text === 'fileURLToPath') {
    const arg0 = expr.arguments[0];
    if (arg0 && ts.isNewExpression(arg0) && arg0.arguments?.length) {
      const urlArg = arg0.arguments[0];
      if (ts.isStringLiteral(urlArg) || ts.isNoSubstitutionTemplateLiteral(urlArg)) {
        return normalizeAliasTarget(urlArg.text);
      }
    }
  }
  // 支持 path.resolve(__dirname / import.meta.dirname, './src')
  if (ts.isCallExpression(expr) && ts.isPropertyAccessExpression(expr.expression) && expr.expression.name.text === 'resolve') {
    const lastArg = expr.arguments[expr.arguments.length - 1];
    if (lastArg && (ts.isStringLiteral(lastArg) || ts.isNoSubstitutionTemplateLiteral(lastArg))) {
      const val = normalizeAliasTarget(lastArg.text);
      return val.startsWith('.') ? val : `./${val}`;
    }
  }
  return null;
}

function getPropNameText(nameNode) {
  if (ts.isIdentifier(nameNode) || ts.isStringLiteral(nameNode)) {
    return nameNode.text;
  }
  return null;
}

export function extractViteAliases(sourceText, fileName) {
  const sf = ts.createSourceFile(fileName, sourceText, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
  const aliases = new Map();

  function parseAliasValue(node) {
    if (ts.isObjectLiteralExpression(node)) {
      for (const prop of node.properties) {
        if (!ts.isPropertyAssignment(prop)) continue;
        const key = getPropNameText(prop.name);
        const target = resolveViteAliasExpr(prop.initializer);
        if (key && target) {
          aliases.set(key, target);
        }
      }
    }
    else if (ts.isArrayLiteralExpression(node)) {
      for (const el of node.elements) {
        if (!ts.isObjectLiteralExpression(el)) continue;
        let findVal = null;
        let replacementVal = null;
        for (const prop of el.properties) {
          if (!ts.isPropertyAssignment(prop)) continue;
          const propName = getPropNameText(prop.name);
          if (propName === 'find' && (ts.isStringLiteral(prop.initializer) || ts.isNoSubstitutionTemplateLiteral(prop.initializer))) {
            findVal = prop.initializer.text;
          }
          else if (propName === 'replacement') {
            replacementVal = resolveViteAliasExpr(prop.initializer);
          }
        }
        if (findVal && replacementVal) {
          aliases.set(findVal, replacementVal);
        }
      }
    }
  }

  function visit(node) {
    if (ts.isPropertyAssignment(node) && getPropNameText(node.name) === 'resolve' && ts.isObjectLiteralExpression(node.initializer)) {
      for (const prop of node.initializer.properties) {
        if (ts.isPropertyAssignment(prop) && getPropNameText(prop.name) === 'alias') {
          parseAliasValue(prop.initializer);
        }
      }
    }
    ts.forEachChild(node, visit);
  }

  visit(sf);
  return aliases;
}

export function extractTsConfigAliases(tsconfigText, fileName = 'tsconfig.app.json') {
  const parsed = ts.parseConfigFileTextToJson(fileName, tsconfigText);
  if (parsed.error) {
    throw new Error(`解析 ${fileName} 失败: ${parsed.error.messageText}`);
  }
  const paths = parsed.config?.compilerOptions?.paths || {};
  const aliases = new Map();
  for (const [rawKey, targets] of Object.entries(paths)) {
    if (TS_ONLY_ALIASES.has(rawKey)) continue;
    if (!Array.isArray(targets) || targets.length === 0) continue;
    const key = rawKey.endsWith('/*') ? rawKey.slice(0, -2) : rawKey;
    const rawTarget = String(targets[0]);
    const target = normalizeAliasTarget(rawTarget.endsWith('/*') ? rawTarget.slice(0, -2) : rawTarget);
    aliases.set(key, target);
  }
  return aliases;
}

export function checkPathAliasSync(rootDir = ROOT_DIR) {
  const errors = [];
  const vitePath = path.join(rootDir, 'vite.config.ts');
  const vitestPath = path.join(rootDir, 'vitest.config.ts');
  const tsconfigPath = path.join(rootDir, 'tsconfig.app.json');

  const viteAliases = extractViteAliases(fs.readFileSync(vitePath, 'utf8'), 'vite.config.ts');
  const vitestAliases = extractViteAliases(fs.readFileSync(vitestPath, 'utf8'), 'vitest.config.ts');
  const tsAliases = extractTsConfigAliases(fs.readFileSync(tsconfigPath, 'utf8'), 'tsconfig.app.json');

  // 1. vite.config.ts 与 vitest.config.ts 的字符串别名须双向完全一致
  for (const [key, target] of viteAliases) {
    const vitestTarget = vitestAliases.get(key);
    if (!vitestTarget) {
      errors.push(`路径别名 "${key}" 存在于 vite.config.ts（-> "${target}"），但未同步到 vitest.config.ts。`);
    }
    else if (vitestTarget !== target) {
      errors.push(`路径别名 "${key}" 目标不一致：vite.config.ts 为 "${target}"，vitest.config.ts 为 "${vitestTarget}"。`);
    }
  }
  for (const [key, target] of vitestAliases) {
    if (!viteAliases.has(key)) {
      errors.push(`路径别名 "${key}" 存在于 vitest.config.ts（-> "${target}"），但未在 vite.config.ts 中声明。`);
    }
  }

  // 2. tsconfig.app.json（排除 TS-only shim）与 vite.config.ts 的本地目录别名须保持同步
  for (const [key, target] of tsAliases) {
    const viteTarget = viteAliases.get(key);
    if (!viteTarget) {
      errors.push(`路径别名 "${key}" 存在于 tsconfig.app.json（-> "${target}"），但未同步到 vite.config.ts。`);
    }
    else if (viteTarget !== target) {
      errors.push(`路径别名 "${key}" 目标不一致：tsconfig.app.json 为 "${target}"，vite.config.ts 为 "${viteTarget}"。`);
    }
  }
  for (const [key, target] of viteAliases) {
    if (target.startsWith('./') || target.startsWith('../')) {
      const tsTarget = tsAliases.get(key);
      if (!tsTarget) {
        errors.push(`本地路径别名 "${key}"（-> "${target}"）存在于 vite.config.ts，但未同步到 tsconfig.app.json。`);
      }
    }
  }

  return errors;
}

// ============================================================================
// 3. 非 <script setup> 模块顶层禁止调用 Pinia Store useXxx()
// ============================================================================
function resolveImportToFile(fromFile, specifier, srcDir) {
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

  const candidates = [
    base,
    `${base}.ts`,
    `${base}.tsx`,
    `${base}.js`,
    `${base}.mjs`,
    path.join(base, 'index.ts'),
    path.join(base, 'index.tsx'),
    path.join(base, 'index.js'),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) {
      return path.normalize(candidate);
    }
  }
  return null;
}

function collectPiniaStoreRegistry(srcDir) {
  const registry = new Map();
  const tsFiles = collectFiles(
    srcDir,
    (_full, name) => /\.[tj]sx?$/.test(name) && !TEST_OR_DTS_RE.test(name),
  );

  for (const filePath of tsFiles) {
    const code = fs.readFileSync(filePath, 'utf8');
    if (!code.includes('defineStore')) continue;
    const sf = ts.createSourceFile(
      filePath,
      code,
      ts.ScriptTarget.Latest,
      true,
      filePath.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
    );
    const exportedHooks = new Set();

    function isDefineStoreCall(expr) {
      if (!expr) return false;
      if (ts.isCallExpression(expr) && ts.isIdentifier(expr.expression) && expr.expression.text === 'defineStore') {
        return true;
      }
      return false;
    }

    for (const stmt of sf.statements) {
      if (ts.isVariableStatement(stmt)) {
        const isExported = Boolean(stmt.modifiers?.some(m => m.kind === ts.SyntaxKind.ExportKeyword));
        for (const decl of stmt.declarationList.declarations) {
          if (ts.isIdentifier(decl.name) && isDefineStoreCall(decl.initializer)) {
            if (isExported) exportedHooks.add(decl.name.text);
          }
        }
      }
      else if (ts.isExportAssignment(stmt) && !stmt.isExportEquals && isDefineStoreCall(stmt.expression)) {
        exportedHooks.add('default');
      }
    }

    if (exportedHooks.size > 0) {
      registry.set(path.normalize(filePath), exportedHooks);
    }
  }

  return registry;
}

function unwrapExpression(expr) {
  let current = expr;
  while (current) {
    if (
      ts.isParenthesizedExpression(current)
      || ts.isAsExpression(current)
      || ts.isTypeAssertionExpression(current)
      || ts.isNonNullExpression(current)
      || ts.isSatisfiesExpression(current)
    ) {
      current = current.expression;
    }
    else {
      break;
    }
  }
  return current;
}

function getImmediateInvokedFunction(callNode) {
  const callee = unwrapExpression(callNode.expression);
  if (ts.isArrowFunction(callee) || ts.isFunctionExpression(callee)) {
    return callee;
  }
  // 识别 (() => useStore()).call(...) / .apply(...) 立即执行写法
  if (
    ts.isPropertyAccessExpression(callee)
    && (callee.name.text === 'call' || callee.name.text === 'apply')
  ) {
    const receiver = unwrapExpression(callee.expression);
    if (ts.isArrowFunction(receiver) || ts.isFunctionExpression(receiver)) {
      return receiver;
    }
  }
  return null;
}

function isDeferredBodyNode(node) {
  return (
    ts.isFunctionDeclaration(node)
    || ts.isFunctionExpression(node)
    || ts.isArrowFunction(node)
    || ts.isMethodDeclaration(node)
    || ts.isGetAccessorDeclaration(node)
    || ts.isSetAccessorDeclaration(node)
    || ts.isConstructorDeclaration(node)
  );
}

/**
 * 扫描单个非 <script setup> 模块文本，检测模块顶层立即执行流中的 Pinia Store 调用。
 */
export function findTopLevelStoreCallsInSource(code, filePath, baseLine, storeRegistry, srcDir, rootDir = ROOT_DIR) {
  const sf = ts.createSourceFile(
    filePath,
    code,
    ts.ScriptTarget.Latest,
    true,
    filePath.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  const localStoreHooks = new Set();

  // 收集从已识别 Store 文件导入的运行时 hook 标识符
  for (const stmt of sf.statements) {
    if (!ts.isImportDeclaration(stmt) || !ts.isStringLiteral(stmt.moduleSpecifier)) continue;
    const clause = stmt.importClause;
    if (!clause || clause.isTypeOnly) continue;
    const resolved = resolveImportToFile(filePath, stmt.moduleSpecifier.text, srcDir);
    if (!resolved) continue;
    const hooks = storeRegistry.get(resolved);
    if (!hooks) continue;

    if (clause.name && hooks.has('default')) {
      localStoreHooks.add(clause.name.text);
    }
    if (clause.namedBindings && ts.isNamedImports(clause.namedBindings)) {
      for (const el of clause.namedBindings.elements) {
        if (el.isTypeOnly) continue;
        const importedName = el.propertyName ? el.propertyName.text : el.name.text;
        if (hooks.has(importedName)) {
          localStoreHooks.add(el.name.text);
        }
      }
    }
  }

  // 同时收集文件自身通过 defineStore 定义的本地 Store hook
  for (const stmt of sf.statements) {
    if (!ts.isVariableStatement(stmt)) continue;
    for (const decl of stmt.declarationList.declarations) {
      if (
        ts.isIdentifier(decl.name)
        && decl.initializer
        && ts.isCallExpression(decl.initializer)
        && ts.isIdentifier(decl.initializer.expression)
        && decl.initializer.expression.text === 'defineStore'
      ) {
        localStoreHooks.add(decl.name.text);
      }
    }
  }

  if (localStoreHooks.size === 0) return [];

  const violations = [];
  const relPath = toRel(rootDir, filePath);

  function visitImmediate(node) {
    if (isDeferredBodyNode(node)) return;
    // 类实例属性初始值仅在 new 时求值，static 属性初始值则在模块加载期立即求值
    if (ts.isPropertyDeclaration(node)) {
      const isStatic = Boolean(node.modifiers?.some(m => m.kind === ts.SyntaxKind.StaticKeyword));
      if (!isStatic) return;
    }
    if (ts.isCallExpression(node)) {
      const callee = unwrapExpression(node.expression);
      if (ts.isIdentifier(callee) && localStoreHooks.has(callee.text)) {
        const { line } = sf.getLineAndCharacterOfPosition(node.getStart(sf));
        violations.push(
          `${relPath}:${baseLine + line} 禁止在模块顶层直接调用 Pinia Store "${callee.text}()"（请移入函数、组件 setup 或路由守卫内部调用）。`,
        );
      }
      // 顶层立即执行函数（IIFE）的函数体与默认参数属于模块初始化期立即执行流
      const iifeFn = getImmediateInvokedFunction(node);
      if (iifeFn) {
        for (const arg of node.arguments) {
          visitImmediate(arg);
        }
        for (const param of iifeFn.parameters) {
          if (param.initializer) {
            visitImmediate(param.initializer);
          }
        }
        if (iifeFn.body) {
          visitImmediate(iifeFn.body);
        }
        return;
      }
    }
    ts.forEachChild(node, visitImmediate);
  }

  for (const stmt of sf.statements) {
    visitImmediate(stmt);
  }

  return violations;
}

export function checkModuleTopLevelStoreCalls(rootDir = ROOT_DIR) {
  const srcDir = path.join(rootDir, 'src');
  const storeRegistry = collectPiniaStoreRegistry(srcDir);
  const errors = [];

  const files = collectFiles(
    srcDir,
    (_full, name) => /\.(vue|[tj]sx?)$/.test(name) && !TEST_OR_DTS_RE.test(name),
  );

  for (const fullPath of files) {
    const code = fs.readFileSync(fullPath, 'utf8');
    if (fullPath.endsWith('.vue')) {
      const { descriptor } = parseSfc(code, { filename: fullPath });
      // <script setup> 顶层执行在组件 setup() 内合法；仅检查普通 <script> 块
      if (descriptor.script) {
        errors.push(
          ...findTopLevelStoreCallsInSource(
            descriptor.script.content,
            fullPath,
            descriptor.script.loc.start.line,
            storeRegistry,
            srcDir,
            rootDir,
          ),
        );
      }
      continue;
    }
    errors.push(...findTopLevelStoreCallsInSource(code, fullPath, 1, storeRegistry, srcDir, rootDir));
  }

  return errors;
}

// ============================================================================
// 4. API 服务重复定义与 gatewayId: number 首参校验
// ============================================================================
function resolveEnvPropertyTag(expr, sf) {
  const text = expr.getText(sf).trim();
  const match = text.match(/(?:envStore\.env|window)\.([A-Z0-9_]+)/);
  if (match) return `<env:${match[1]}>`;
  return null;
}

function createUrlResolver(sf, fileConsts, helpers) {
  // 顶层完整 URL 表达式求值：未绑定标识符视为无法静态解析的完整动态 URL（<dynamic-arg>），
  // 由 normalizeEndpointPath 明确跳过，避免把 http.get(url) 误当作静态路径。
  function resolveExpr(expr, localConsts, depth = 0) {
    if (!expr || depth > 8) return ['<dynamic>'];

    const unwrapped = unwrapExpression(expr);
    if (unwrapped !== expr) {
      return resolveExpr(unwrapped, localConsts, depth + 1);
    }
    if (ts.isStringLiteral(expr) || ts.isNoSubstitutionTemplateLiteral(expr)) {
      return [expr.text];
    }
    if (ts.isTemplateExpression(expr)) {
      let acc = [expr.head.text];
      for (const span of expr.templateSpans) {
        const subVals = resolveSegmentExpr(span.expression, localConsts, depth + 1);
        const next = [];
        for (const prefix of acc) {
          for (const sub of subVals) {
            next.push(`${prefix}${sub}${span.literal.text}`);
          }
        }
        acc = next;
      }
      return acc;
    }
    if (ts.isBinaryExpression(expr) && expr.operatorToken.kind === ts.SyntaxKind.PlusToken) {
      const leftVals = resolveSegmentExpr(expr.left, localConsts, depth + 1);
      const rightVals = resolveSegmentExpr(expr.right, localConsts, depth + 1);
      const combined = [];
      for (const l of leftVals) {
        for (const r of rightVals) {
          combined.push(`${l}${r}`);
        }
      }
      return combined;
    }
    if (ts.isConditionalExpression(expr)) {
      return [
        ...resolveExpr(expr.whenTrue, localConsts, depth + 1),
        ...resolveExpr(expr.whenFalse, localConsts, depth + 1),
      ];
    }
    if (ts.isIdentifier(expr)) {
      if (localConsts.has(expr.text)) return localConsts.get(expr.text);
      if (fileConsts.has(expr.text)) return fileConsts.get(expr.text);
      return ['<dynamic-arg>'];
    }
    if (ts.isCallExpression(expr)) {
      if (ts.isIdentifier(expr.expression)) {
        const fnName = expr.expression.text;
        if (fnName === 'withExtraQuery' && expr.arguments.length >= 1) {
          return resolveExpr(expr.arguments[0], localConsts, depth + 1);
        }
        if (fnName === 'encodeURIComponent' && expr.arguments.length >= 1) {
          return resolveSegmentExpr(expr.arguments[0], localConsts, depth + 1);
        }
        const helper = helpers.get(fnName);
        if (helper) {
          const scopedConsts = new Map(localConsts);
          helper.params.forEach((paramName, idx) => {
            const arg = expr.arguments[idx];
            if (arg) {
              scopedConsts.set(paramName, resolveSegmentExpr(arg, localConsts, depth + 1));
            }
            else {
              scopedConsts.set(paramName, [':param']);
            }
          });
          return resolveExpr(helper.returnExpr, scopedConsts, depth + 1);
        }
      }
      return ['<dynamic>'];
    }
    const envTag = resolveEnvPropertyTag(expr, sf);
    if (envTag) return [envTag];
    return ['<dynamic>'];
  }

  // 模板插值（${...}）与字符串拼接（+）共享同一片段解析逻辑，保证路径占位符归一一致：
  // - 已知常量 / 辅助函数 / 环境变量标签 / 嵌套拼接与模板继续静态展开；
  // - 未绑定参数标识符、encodeURIComponent(...) 与非环境变量属性访问统一归一为 :param；
  // - 未知函数调用等无法静态确定的表达式标记为 <dynamic>，由 normalizeEndpointPath 跳过。
  function resolveSegmentExpr(expr, localConsts, depth) {
    if (!expr || depth > 8) return ['<dynamic>'];

    const unwrapped = unwrapExpression(expr);
    if (unwrapped !== expr) {
      return resolveSegmentExpr(unwrapped, localConsts, depth + 1);
    }
    if (ts.isIdentifier(expr)) {
      if (localConsts.has(expr.text)) return localConsts.get(expr.text);
      if (fileConsts.has(expr.text)) return fileConsts.get(expr.text);
      return [':param'];
    }
    if (
      ts.isStringLiteral(expr)
      || ts.isNoSubstitutionTemplateLiteral(expr)
      || ts.isTemplateExpression(expr)
      || (ts.isBinaryExpression(expr) && expr.operatorToken.kind === ts.SyntaxKind.PlusToken)
    ) {
      return resolveExpr(expr, localConsts, depth + 1);
    }
    if (ts.isConditionalExpression(expr)) {
      return [
        ...resolveSegmentExpr(expr.whenTrue, localConsts, depth + 1),
        ...resolveSegmentExpr(expr.whenFalse, localConsts, depth + 1),
      ];
    }
    if (ts.isCallExpression(expr)) {
      if (ts.isIdentifier(expr.expression)) {
        const fnName = expr.expression.text;
        if (fnName === 'encodeURIComponent') {
          return expr.arguments.length >= 1
            ? resolveSegmentExpr(expr.arguments[0], localConsts, depth + 1)
            : [':param'];
        }
        if (fnName === 'withExtraQuery' && expr.arguments.length >= 1) {
          return resolveSegmentExpr(expr.arguments[0], localConsts, depth + 1);
        }
        if (helpers.has(fnName)) {
          return resolveExpr(expr, localConsts, depth + 1);
        }
      }
      return ['<dynamic>'];
    }
    const envTag = resolveEnvPropertyTag(expr, sf);
    if (envTag) return [envTag];
    if (ts.isPropertyAccessExpression(expr) || ts.isElementAccessExpression(expr)) {
      return [':param'];
    }
    return ['<dynamic>'];
  }

  return resolveExpr;
}

function normalizeEndpointPath(rawUrl) {
  if (!rawUrl || rawUrl.includes('<dynamic>') || rawUrl.includes('<dynamic-arg>')) return null;
  const [rawPath, rawQuery] = rawUrl.split('?');
  const cleanedPath = rawPath.replace(/\/{2,}/g, '/').replace(/\/+$/, '') || '/';
  // 排除不含静态路径分隔符且非环境变量端点的纯动态拼接（如 baseUrl + suffix -> ":param:param"）
  if (!cleanedPath.includes('/') && !cleanedPath.startsWith('<env:')) return null;
  if (!rawQuery) return cleanedPath;
  // 保留静态 query 键名（如 ?format=yaml）以区分同路径不同导出格式接口，动态值归一为 :param
  const normalizedQuery = rawQuery
    .split('&')
    .filter(Boolean)
    .map((pair) => {
      const [k, v] = pair.split('=');
      return v === undefined ? k : `${k}=${v}`;
    })
    .join('&');
  return normalizedQuery ? `${cleanedPath}?${normalizedQuery}` : cleanedPath;
}

function extractHelperReturnExpr(fnNode) {
  if (!fnNode.body) return null;
  if (!ts.isBlock(fnNode.body)) return fnNode.body;
  for (const stmt of fnNode.body.statements) {
    if (ts.isReturnStatement(stmt) && stmt.expression) {
      return stmt.expression;
    }
  }
  return null;
}

function isGatewayInstancePath(normalizedPath) {
  if (!normalizedPath) return false;
  const pathOnly = normalizedPath.split('?')[0];
  return /^\/gateways\/:param(\/|$)/.test(pathOnly);
}

function isNumberTypeNode(typeNode) {
  if (!typeNode) return false;
  return typeNode.kind === ts.SyntaxKind.NumberKeyword;
}

/**
 * 扫描单个 API 服务文件，返回解析到的接口条目和 gatewayId 首参违规。
 */
export function analyzeApiSourceFile(source, relPath) {
  const sf = ts.createSourceFile(relPath, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
  const fileConsts = new Map();
  const helpers = new Map();

  // 第一遍：收集文件顶层 URL 辅助函数与字符串常量
  for (const stmt of sf.statements) {
    if (ts.isFunctionDeclaration(stmt) && stmt.name) {
      const returnExpr = extractHelperReturnExpr(stmt);
      if (returnExpr) {
        helpers.set(stmt.name.text, {
          params: stmt.parameters.map(p => (ts.isIdentifier(p.name) ? p.name.text : '_')),
          returnExpr,
        });
      }
    }
    else if (ts.isVariableStatement(stmt)) {
      const isExported = Boolean(stmt.modifiers?.some(m => m.kind === ts.SyntaxKind.ExportKeyword));
      for (const decl of stmt.declarationList.declarations) {
        if (!ts.isIdentifier(decl.name) || !decl.initializer) continue;
        if (!isExported && (ts.isArrowFunction(decl.initializer) || ts.isFunctionExpression(decl.initializer))) {
          const returnExpr = extractHelperReturnExpr(decl.initializer);
          if (returnExpr) {
            helpers.set(decl.name.text, {
              params: decl.initializer.parameters.map(p => (ts.isIdentifier(p.name) ? p.name.text : '_')),
              returnExpr,
            });
          }
        }
      }
    }
  }

  const resolveExpr = createUrlResolver(sf, fileConsts, helpers);

  for (const stmt of sf.statements) {
    if (!ts.isVariableStatement(stmt)) continue;
    for (const decl of stmt.declarationList.declarations) {
      if (!ts.isIdentifier(decl.name) || !decl.initializer) continue;
      if (ts.isArrowFunction(decl.initializer) || ts.isFunctionExpression(decl.initializer)) continue;
      if (
        ts.isStringLiteral(decl.initializer)
        || ts.isNoSubstitutionTemplateLiteral(decl.initializer)
        || ts.isTemplateExpression(decl.initializer)
        || ts.isBinaryExpression(decl.initializer)
      ) {
        fileConsts.set(decl.name.text, resolveExpr(decl.initializer, new Map()));
      }
    }
  }

  const endpoints = [];
  const paramErrors = [];

  function inspectExportedFn(exportName, fnNode) {
    const localConsts = new Map();
    const fnPaths = new Set();

    function collectLocalConsts(node) {
      if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.initializer) {
        if (
          ts.isStringLiteral(node.initializer)
          || ts.isNoSubstitutionTemplateLiteral(node.initializer)
          || ts.isTemplateExpression(node.initializer)
          || ts.isBinaryExpression(node.initializer)
          || ts.isConditionalExpression(node.initializer)
          || ts.isCallExpression(node.initializer)
        ) {
          localConsts.set(node.name.text, resolveExpr(node.initializer, localConsts));
        }
      }
      ts.forEachChild(node, collectLocalConsts);
    }

    if (fnNode.body) {
      collectLocalConsts(fnNode.body);
    }

    function visitBody(node) {
      if (
        ts.isCallExpression(node)
        && ts.isPropertyAccessExpression(node.expression)
        && ts.isIdentifier(node.expression.expression)
        && node.expression.expression.text === 'http'
        && HTTP_METHODS.has(node.expression.name.text)
        && node.arguments.length >= 1
      ) {
        const method = node.expression.name.text.toUpperCase();
        const { line } = sf.getLineAndCharacterOfPosition(node.getStart(sf));
        const rawUrls = resolveExpr(node.arguments[0], localConsts);
        for (const rawUrl of rawUrls) {
          const normalized = normalizeEndpointPath(rawUrl);
          if (!normalized) continue;
          fnPaths.add(normalized);
          endpoints.push({
            file: relPath,
            line: line + 1,
            exportName,
            method,
            path: normalized,
          });
        }
      }
      ts.forEachChild(node, visitBody);
    }

    if (fnNode.body) {
      visitBody(fnNode.body);
    }

    // 校验网关实例接口的首参是否为 gatewayId: number
    const hasGatewayInstanceRoute = [...fnPaths].some(isGatewayInstancePath);
    if (hasGatewayInstanceRoute) {
      const firstParam = fnNode.parameters[0];
      const firstParamName = firstParam && ts.isIdentifier(firstParam.name) ? firstParam.name.text : '';
      const firstParamIsNumber = firstParam ? isNumberTypeNode(firstParam.type) : false;
      if (firstParamName !== 'gatewayId' || !firstParamIsNumber) {
        const { line } = sf.getLineAndCharacterOfPosition(fnNode.getStart(sf));
        const actualDesc = firstParam ? firstParam.getText(sf) : '无参数';
        paramErrors.push(
          `${relPath}:${line + 1} API 函数 "${exportName}" 访问网关实例路径，首参必须为 "gatewayId: number"（当前为 "${actualDesc}"）。`,
        );
      }
    }
  }

  for (const stmt of sf.statements) {
    if (ts.isVariableStatement(stmt) && stmt.modifiers?.some(m => m.kind === ts.SyntaxKind.ExportKeyword)) {
      for (const decl of stmt.declarationList.declarations) {
        if (
          ts.isIdentifier(decl.name)
          && decl.initializer
          && (ts.isArrowFunction(decl.initializer) || ts.isFunctionExpression(decl.initializer))
        ) {
          inspectExportedFn(decl.name.text, decl.initializer);
        }
      }
    }
    else if (
      ts.isFunctionDeclaration(stmt)
      && stmt.name
      && stmt.modifiers?.some(m => m.kind === ts.SyntaxKind.ExportKeyword)
    ) {
      inspectExportedFn(stmt.name.text, stmt);
    }
  }

  return {
    endpoints,
    paramErrors,
  };
}

export function checkApiServices(rootDir = ROOT_DIR) {
  const sourceDir = path.join(rootDir, 'src/services/source');
  const files = collectFiles(
    sourceDir,
    (_full, name) => name.endsWith('.ts') && !TEST_OR_DTS_RE.test(name),
  );
  const errors = [];
  const seenEndpoints = new Map();
  let endpointCount = 0;

  for (const fullPath of files) {
    const relPath = toRel(rootDir, fullPath);
    const source = fs.readFileSync(fullPath, 'utf8');
    const { endpoints, paramErrors } = analyzeApiSourceFile(source, relPath);
    errors.push(...paramErrors);

    for (const ep of endpoints) {
      endpointCount += 1;
      const key = `${ep.method} ${ep.path}`;
      const existing = seenEndpoints.get(key);
      if (existing) {
        // 同一导出函数内的条件分支不视为重复定义
        if (existing.file === ep.file && existing.exportName === ep.exportName) continue;
        errors.push(
          `API 接口重复定义 [${key}]：${existing.file}:${existing.line} (${existing.exportName}) 与 ${ep.file}:${ep.line} (${ep.exportName})。`,
        );
      }
      else {
        seenEndpoints.set(key, ep);
      }
    }
  }

  return {
    errors,
    fileCount: files.length,
    endpointCount,
  };
}

const isEntrypoint = Boolean(
  process.argv[1]
  && fs.existsSync(process.argv[1])
  && fs.realpathSync.native(process.argv[1]) === fs.realpathSync.native(fileURLToPath(import.meta.url)),
);

if (isEntrypoint) {
  const dirErrors = checkDirectoryConventions(ROOT_DIR);
  const aliasErrors = checkPathAliasSync(ROOT_DIR);
  const storeErrors = checkModuleTopLevelStoreCalls(ROOT_DIR);
  const apiResult = checkApiServices(ROOT_DIR);
  const errors = [
    ...dirErrors,
    ...aliasErrors,
    ...storeErrors,
    ...apiResult.errors,
  ];

  if (errors.length > 0) {
    console.error('[check-conventions] 前端结构与代码约定校验失败：');
    for (const err of errors) {
      console.error(`  ✗ ${err}`);
    }
    process.exit(1);
  }

  console.log(
    '[check-conventions] 通过：目录/命名/桶文件、路径别名同步、模块顶层 Store 调用，'
    + `以及 ${apiResult.fileCount} 个 API 服务文件（${apiResult.endpointCount} 条接口定义）全部符合约定。`,
  );
}
