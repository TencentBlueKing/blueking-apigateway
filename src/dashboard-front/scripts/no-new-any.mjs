import { execFileSync } from 'node:child_process';
import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ESLint } from 'eslint';
import ts from 'typescript';

const root = fileURLToPath(new URL('../', import.meta.url));
const baselinePath = path.join(root, 'scripts/any-baseline.json');
const eslint = new ESLint({ cwd: root });
let vueConfig;

function location(source, offset, region) {
  const before = source.slice(0, offset);
  const line = before.split('\n').length;
  const column = offset - before.lastIndexOf('\n');
  return {
    line,
    column,
    region,
    context: source.split('\n')[line - 1].trim().replace(/\s+/g, ' '),
  };
}

export async function scanSource(source, filename) {
  const nodes = [];
  if (filename.endsWith('.vue')) {
    vueConfig ??= await eslint.calculateConfigForFile(path.join(root, 'fixture.vue'));
    const { parser, parserOptions } = vueConfig.languageOptions;
    const { ast } = parser.parseForESLint(source, {
      ...parserOptions,
      filePath: path.join(root, filename),
      ecmaVersion: 'latest',
      sourceType: 'module',
    });
    const seen = new WeakSet();
    const visit = (node, region) => {
      if (!node || typeof node !== 'object' || seen.has(node)) {
        return;
      }
      seen.add(node);
      if (node.type === 'TSAnyKeyword') {
        nodes.push(location(source, node.range[0], region));
      }
      for (const [key, value] of Object.entries(node)) {
        if (['parent', 'tokens', 'comments', 'templateBody', 'loc', 'range'].includes(key)) {
          continue;
        }
        if (Array.isArray(value)) {
          value.forEach(child => visit(child, region));
        }
        else if (value && typeof value === 'object') {
          visit(value, region);
        }
      }
    };
    visit(ast, 'script');
    visit(ast.templateBody, 'template');
    // vue-eslint-parser stores invalid template expression diagnostics here.
    const expressionError = ast.templateBody?.errors?.find(error => error.code !== 'non-void-html-element-start-tag-with-trailing-solidus');
    if (expressionError) {
      throw new Error(`${filename}: ${expressionError.message}`);
    }
  }
  else {
    const ast = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true);
    if (ast.parseDiagnostics.length) {
      throw new Error(`${filename}: ${ts.flattenDiagnosticMessageText(ast.parseDiagnostics[0].messageText, '\n')}`);
    }
    const visit = (node) => {
      if (node.kind === ts.SyntaxKind.AnyKeyword) {
        nodes.push(location(source, node.getStart(ast), 'script'));
      }
      ts.forEachChild(node, visit);
    };
    visit(ast);
  }
  return nodes.sort((a, b) => a.line - b.line || a.column - b.column);
}

function key(node) {
  return JSON.stringify([node.path, node.region, node.context]);
}

export function compareInventory(current, baseline) {
  const remaining = new Map();
  baseline.forEach((node) => {
    const id = key(node);
    remaining.set(id, [...(remaining.get(id) ?? []), node]);
  });
  const added = current.filter((node) => {
    const matches = remaining.get(key(node));
    if (!matches?.length) {
      return true;
    }
    matches.pop();
    return false;
  });
  return { added,
    removed: [...remaining.values()].flat() };
}

export async function inventory(directory = root) {
  // Include new, non-ignored sources before commit. Owned HTTP lib is deliberately included.
  const files = execFileSync('git', ['ls-files', '-z', '--cached', '--others', '--exclude-standard'], {
    cwd: directory,
    encoding: 'utf8',
  }).split('\0').filter(file => /\.(?:ts|tsx|mts|vue)$/.test(file)
    && !/^(?:node_modules|dist|dist-ssr|coverage|lib|public|\.agents)\//.test(file)
    && !file.startsWith('src/assets/'));
  const results = [];
  for (const file of [...new Set(files)].sort()) {
    const source = await readFile(path.join(directory, file), 'utf8');
    results.push(...(await scanSource(source, file)).map(node => ({ path: file,
      ...node })));
  }
  return { files: files.length,
    nodes: results };
}

function serializeInventory(current) {
  return `{\n  "files": ${current.files},\n  "nodes": [\n${current.nodes.map(node => `    ${JSON.stringify(node)}`).join(',\n')}\n  ]\n}\n`;
}

async function main() {
  const mode = process.argv[2];
  if (mode && !['--initialize', '--update-baseline', '--inventory'].includes(mode)) {
    throw new Error('Usage: node scripts/no-new-any.mjs [--inventory | --update-baseline | --initialize]');
  }
  const current = await inventory();
  if (mode === '--inventory') {
    console.log(JSON.stringify(current, null, 2));
    return;
  }
  if (mode === '--initialize') {
    // Exclusive creation prevents accidentally replacing a reviewed baseline.
    await writeFile(baselinePath, serializeInventory(current), { flag: 'wx' });
    console.log(`Initialized ${current.nodes.length} explicit any nodes.`);
    return;
  }
  const baseline = JSON.parse(await readFile(baselinePath, 'utf8'));
  const { added, removed } = compareInventory(current.nodes, baseline.nodes);
  if (added.length) {
    added.forEach(node => console.error(`${node.path}:${node.line}:${node.column} [${node.region}] ${node.context}`));
    throw new Error(`${added.length} new explicit any nodes. Replace them with concrete types or unknown with narrowing.`);
  }
  if (mode === '--update-baseline') {
    await writeFile(baselinePath, serializeInventory(current));
    console.log(`Removed ${removed.length} resolved nodes from the baseline.`);
  }
  else if (removed.length) {
    throw new Error(`${removed.length} resolved nodes: run pnpm any:update to shrink the reviewed baseline.`);
  }
  console.log(`Scanned ${current.files} files: ${current.nodes.length} explicit any nodes in ${new Set(current.nodes.map(node => node.path)).size} files; no additions.`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await main();
}
