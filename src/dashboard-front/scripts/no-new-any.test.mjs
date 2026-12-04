import assert from 'node:assert/strict';
import { test } from 'node:test';
import { execFileSync } from 'node:child_process';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { compareInventory, inventory, scanSource } from './no-new-any.mjs';

test('counts all TypeScript type forms, excluding text and comments', async () => {
  const source = `// any is a comment
const text = 'any';
type Values = [any, any[], Array<any>, Record<string, any>];
const value = text as any;
const cast = <any>text;
const callback = (arg: any): any => arg;
`;
  const nodes = await scanSource(source, 'fixture.ts');
  assert.equal(nodes.length, 8);
  assert.ok(nodes.every(node => node.region === 'script'));
});

test('scans script and template assertions, callback annotations and generic arguments', async () => {
  const source = `<template>
  <div :value="row as any" @click="(event: any) => select(event)">
    {{ convert<any>(value) }}
  </div>
</template>
<script setup lang="ts">
const row: any = {};
</script>`;
  const nodes = await scanSource(source, 'fixture.vue');
  assert.equal(nodes.length, 4);
  assert.equal(nodes.filter(node => node.region === 'template').length, 3);
  assert.equal(nodes.filter(node => node.region === 'script').length, 1);
});

test('scans TSX and ambient declarations', async () => {
  assert.equal((await scanSource('const element = <View value={data as any} />;', 'fixture.tsx')).length, 1);
  assert.equal((await scanSource('declare module "example" { export const value: any; }', 'fixture.d.ts')).length, 1);
});

test('allows removals and line shifts, rejects additions, moved escape hatches and stale baseline', () => {
  const old = [{ path: 'src/a.ts',
    line: 1,
    column: 12,
    region: 'script',
    context: 'const row: any = {};' }];
  const shifted = [{ ...old[0],
    line: 15 }];
  assert.deepEqual(compareInventory(shifted, old), { added: [],
    removed: [] });
  assert.equal(compareInventory([], old).removed.length, 1);
  assert.equal(compareInventory([...old, ...old], old).added.length, 1);
  assert.equal(compareInventory([{ ...old[0],
    path: 'src/b.ts' }], old).added.length, 1);
  assert.equal(compareInventory([{ ...old[0],
    context: 'const extra: any = {};' }], old).added.length, 1);
});

test('does not accept malformed TypeScript', async () => {
  await assert.rejects(scanSource('const x: = ;', 'fixture.ts'));
});

test('accepts Vue self closing components and rejects malformed template type expressions', async () => {
  assert.equal((await scanSource('<template><Widget /></template>', 'fixture.vue')).length, 0);
  await assert.rejects(scanSource('<template><Widget :value="row as" /></template>', 'fixture.vue'));
});

test('inventory includes untracked sources, owned HTTP lib, tests and declarations, excluding assets and artifacts', async () => {
  const directory = await mkdtemp(path.join(tmpdir(), 'any-inventory-'));
  try {
    execFileSync('git', ['init', '--quiet', directory]);
    const files = [
      'env.d.ts',
      'src/example.tsx',
      'src/example.vue',
      'src/services/http/lib/request.ts',
      'src/utils/__tests__/example.spec.ts',
      'src/assets/vendor.ts',
      'dist/output.ts',
      'public/vendor.ts',
      'lib/vendor.ts',
    ];
    for (const file of files) {
      await mkdir(path.dirname(path.join(directory, file)), { recursive: true });
      await writeFile(path.join(directory, file), file.endsWith('.vue')
        ? '<template><Widget :value="row as any" /></template><script setup lang="ts">const row = {};</script>'
        : 'type Value = any;');
    }
    // A tracked declaration and new sources both participate.
    execFileSync('git', ['add', 'env.d.ts'], { cwd: directory });
    const current = await inventory(directory);
    assert.deepEqual(current.nodes.map(node => node.path), [
      'env.d.ts',
      'src/example.tsx',
      'src/example.vue',
      'src/services/http/lib/request.ts',
      'src/utils/__tests__/example.spec.ts',
    ]);
    assert.equal(compareInventory(current.nodes, []).added.length, 5);
  }
  finally {
    await rm(directory, { recursive: true,
      force: true });
  }
});
