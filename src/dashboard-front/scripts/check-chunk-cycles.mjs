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
 * 校验生产构建产物 dist/.vite/manifest.json 中的静态 Chunk 依赖图：
 * 1. fail-closed 校验构建清单非空且至少包含 1 个入口 Chunk（生产构建经 index.prod.html 替换后存在 default.html 入口）；
 * 2. 使用 Tarjan 强连通分量算法检测任意跨 Chunk 静态循环依赖（含自环）；
 * 3. 定向细化校验：禁止任意非入口 Chunk 反向静态依赖入口 Chunk（同时覆盖环内回边与单向反向引用）。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const DEFAULT_MANIFEST_PATH = path.join(ROOT_DIR, 'dist/.vite/manifest.json');

/**
 * 分析 Vite manifest 静态导入图，返回循环强连通分量与反向依赖入口边。
 * @param {Record<string, { file?: string, isEntry?: boolean, imports?: string[] }>} manifest
 */
export function analyzeChunkGraph(manifest) {
  if (!manifest || typeof manifest !== 'object' || Array.isArray(manifest)) {
    throw new Error('构建清单格式异常：根对象必须为非空 JSON 对象');
  }

  const keys = Object.keys(manifest);
  const entryKeySet = new Set(keys.filter(key => Boolean(manifest[key]?.isEntry)));

  let currentIndex = 0;
  const indices = new Map();
  const lowlink = new Map();
  const onStack = new Set();
  const stack = [];
  const cycles = [];

  function strongConnect(node) {
    indices.set(node, currentIndex);
    lowlink.set(node, currentIndex);
    currentIndex += 1;
    stack.push(node);
    onStack.add(node);

    const deps = manifest[node]?.imports || [];
    for (const dep of deps) {
      if (!Object.hasOwn(manifest, dep)) {
        continue;
      }
      if (!indices.has(dep)) {
        strongConnect(dep);
        lowlink.set(node, Math.min(lowlink.get(node), lowlink.get(dep)));
      }
      else if (onStack.has(dep)) {
        lowlink.set(node, Math.min(lowlink.get(node), indices.get(dep)));
      }
    }

    if (lowlink.get(node) === indices.get(node)) {
      const component = [];
      let member;
      do {
        member = stack.pop();
        onStack.delete(member);
        component.push(member);
      } while (member !== node);

      const hasSelfLoop = (manifest[node]?.imports || []).includes(node);
      if (component.length > 1 || hasSelfLoop) {
        const componentSet = new Set(component);
        const edges = [];
        for (const from of component) {
          for (const to of manifest[from]?.imports || []) {
            if (componentSet.has(to)) {
              edges.push({
                from,
                fromFile: manifest[from]?.file || from,
                to,
                toFile: manifest[to]?.file || to,
              });
            }
          }
        }
        cycles.push({
          nodes: component.map(key => ({
            key,
            file: manifest[key]?.file || key,
          })),
          edges,
        });
      }
    }
  }

  for (const key of keys) {
    if (!indices.has(key)) {
      strongConnect(key);
    }
  }

  const entryBackEdges = [];
  for (const key of keys) {
    if (entryKeySet.has(key)) {
      continue;
    }
    for (const dep of manifest[key]?.imports || []) {
      if (entryKeySet.has(dep)) {
        entryBackEdges.push({
          from: key,
          fromFile: manifest[key]?.file || key,
          to: dep,
          toFile: manifest[dep]?.file || dep,
        });
      }
    }
  }

  return {
    totalChunks: keys.length,
    entryCount: entryKeySet.size,
    cycles,
    entryBackEdges,
  };
}

/**
 * 将分析结果转换为门禁错误列表（空清单或无入口按 fail-closed 判定为失败）。
 * @param {ReturnType<typeof analyzeChunkGraph>} result
 */
export function collectChunkGraphErrors(result) {
  const errors = [];
  if (result.totalChunks === 0) {
    errors.push('构建清单为空（0 个条目），请确认生产构建产物完整');
  }
  else if (result.entryCount < 1) {
    errors.push('构建清单缺少入口 Chunk（isEntry: true 数量为 0），请确认入口配置与构建产物完整');
  }

  for (const cycle of result.cycles) {
    const edgeText = cycle.edges.map(edge => `${edge.fromFile} -> ${edge.toFile}`).join('；');
    errors.push(`发现静态 Chunk 循环依赖（${cycle.nodes.length} 个节点）：${edgeText}`);
  }
  for (const edge of result.entryBackEdges) {
    errors.push(`非入口 Chunk 反向静态依赖入口 Chunk：${edge.fromFile} -> ${edge.toFile}`);
  }
  return errors;
}

/**
 * 读取指定 manifest.json 并执行静态 Chunk 依赖图校验。
 * @param {string} manifestPath
 */
export function checkManifestChunkCycles(manifestPath = DEFAULT_MANIFEST_PATH) {
  if (!fs.existsSync(manifestPath)) {
    throw new Error(`未找到构建清单 ${manifestPath}，请先执行 pnpm build-only`);
  }
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
  return analyzeChunkGraph(manifest);
}

const isEntrypoint = Boolean(
  process.argv[1]
  && fs.existsSync(process.argv[1])
  && fs.realpathSync.native(process.argv[1]) === fs.realpathSync.native(fileURLToPath(import.meta.url)),
);

if (isEntrypoint) {
  const customPath = process.argv[2] ? path.resolve(process.cwd(), process.argv[2]) : DEFAULT_MANIFEST_PATH;
  let result;
  try {
    result = checkManifestChunkCycles(customPath);
  }
  catch (err) {
    console.error(`[check-chunks] 校验失败：${err.message}`);
    process.exit(1);
  }

  const errors = collectChunkGraphErrors(result);
  if (errors.length > 0) {
    console.error('[check-chunks] 生产构建 Chunk 依赖图校验失败：');
    for (const err of errors) {
      console.error(`  ✗ ${err}`);
    }
    process.exit(1);
  }

  console.log(
    `[check-chunks] 通过：已校验 ${result.totalChunks} 个清单条目（${result.entryCount} 个入口），`
    + '未发现跨 Chunk 静态循环依赖或非入口直接反向依赖入口。',
  );
}
