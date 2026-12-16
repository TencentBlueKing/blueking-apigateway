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

// @vitest-environment node
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import {
  analyzeChunkGraph,
  checkManifestChunkCycles,
  collectChunkGraphErrors,
} from '../check-chunk-cycles.mjs';

const SCRIPT_PATH = fileURLToPath(new URL('../check-chunk-cycles.mjs', import.meta.url));

describe('scripts/check-chunk-cycles 生产构建静态 Chunk 循环依赖校验', () => {
  it('无环有向依赖图通过校验，且安全跳过不在清单中的外部/未知依赖键', () => {
    const manifest = {
      'default.html': {
        file: 'assets/default.js',
        isEntry: true,
        imports: ['_app-core.js', '_vendor-vue.js', '_external-missing.js'],
      },
      '_app-core.js': {
        file: 'assets/app-core.js',
        imports: ['_vendor-bkui.js', '_vendor-vue.js'],
      },
      '_vendor-bkui.js': {
        file: 'assets/vendor-bkui.js',
        imports: ['_vendor-vue.js', '_vendor-lodash.js'],
      },
      '_vendor-lodash.js': {
        file: 'assets/vendor-lodash.js',
      },
      '_vendor-vue.js': {
        file: 'assets/vendor-vue.js',
      },
    };

    const result = analyzeChunkGraph(manifest);
    expect(result.totalChunks).toBe(5);
    expect(result.entryCount).toBe(1);
    expect(result.cycles).toEqual([]);
    expect(result.entryBackEdges).toEqual([]);
    expect(collectChunkGraphErrors(result)).toEqual([]);
  });

  it('精确捕获入口与三方分组之间的双向循环依赖以及非入口反向依赖入口', () => {
    const manifest = {
      'default.html': {
        file: 'assets/default.js',
        isEntry: true,
        imports: ['_vendor-bkui.js'],
      },
      '_vendor-bkui.js': {
        file: 'assets/vendor-bkui.js',
        imports: ['default.html'],
      },
    };

    const result = analyzeChunkGraph(manifest);
    expect(result.cycles).toHaveLength(1);
    expect(result.cycles[0].nodes.map(n => n.file).sort()).toEqual([
      'assets/default.js',
      'assets/vendor-bkui.js',
    ]);
    expect(result.entryBackEdges).toEqual([
      {
        from: '_vendor-bkui.js',
        fromFile: 'assets/vendor-bkui.js',
        to: 'default.html',
        toFile: 'assets/default.js',
      },
    ]);
  });

  it('精确捕获多节点环、独立异步分组环以及自环', () => {
    const manifest = {
      'default.html': {
        file: 'assets/default.js',
        isEntry: true,
      },
      '_vendor-echarts.js': {
        file: 'assets/vendor-echarts.js',
        imports: ['_echarts.js'],
      },
      '_echarts.js': {
        file: 'assets/echarts.js',
        imports: ['_vendor-echarts.js'],
      },
      '_self.js': {
        file: 'assets/self.js',
        imports: ['_self.js'],
      },
    };

    const result = analyzeChunkGraph(manifest);
    expect(result.cycles).toHaveLength(2);
    expect(result.entryBackEdges).toEqual([]);
  });

  it('空清单、缺失入口或非法根对象均按 fail-closed 报错，不静默放行', () => {
    expect(() => analyzeChunkGraph(null as never)).toThrow('构建清单格式异常');
    expect(() => analyzeChunkGraph([] as never)).toThrow('构建清单格式异常');

    const emptyErrors = collectChunkGraphErrors(analyzeChunkGraph({}));
    expect(emptyErrors).toHaveLength(1);
    expect(emptyErrors[0]).toContain('构建清单为空');

    const noEntryErrors = collectChunkGraphErrors(analyzeChunkGraph({
      '_vendor.js': { file: 'assets/vendor.js' },
    }));
    expect(noEntryErrors).toHaveLength(1);
    expect(noEntryErrors[0]).toContain('缺少入口 Chunk');
  });

  it('通过 CLI 直接执行脚本时正确返回 0 / 非 0 退出码，覆盖真实 CI 调用路径', () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'chunk-cycles-cli-'));
    const validFile = path.join(tmpDir, 'valid-manifest.json');
    const cyclicFile = path.join(tmpDir, 'cyclic-manifest.json');
    const emptyFile = path.join(tmpDir, 'empty-manifest.json');
    const missingFile = path.join(tmpDir, 'missing-manifest.json');

    try {
      fs.writeFileSync(validFile, JSON.stringify({
        'default.html': {
          file: 'assets/default.js',
          isEntry: true,
          imports: ['_vendor.js'],
        },
        '_vendor.js': {
          file: 'assets/vendor.js',
        },
      }));
      fs.writeFileSync(cyclicFile, JSON.stringify({
        'default.html': {
          file: 'assets/default.js',
          isEntry: true,
          imports: ['_vendor-bkui.js'],
        },
        '_vendor-bkui.js': {
          file: 'assets/vendor-bkui.js',
          imports: ['default.html'],
        },
      }));
      fs.writeFileSync(emptyFile, JSON.stringify({}));

      expect(checkManifestChunkCycles(validFile).cycles).toEqual([]);
      expect(() => checkManifestChunkCycles(missingFile)).toThrow('未找到构建清单');

      const validRun = spawnSync(process.execPath, [SCRIPT_PATH, validFile], { encoding: 'utf8' });
      expect(validRun.status).toBe(0);
      expect(validRun.stdout).toContain('[check-chunks] 通过');

      const cyclicRun = spawnSync(process.execPath, [SCRIPT_PATH, cyclicFile], { encoding: 'utf8' });
      expect(cyclicRun.status).toBe(1);
      expect(cyclicRun.stderr).toContain('发现静态 Chunk 循环依赖');
      expect(cyclicRun.stderr).toContain('非入口 Chunk 反向静态依赖入口 Chunk');

      const emptyRun = spawnSync(process.execPath, [SCRIPT_PATH, emptyFile], { encoding: 'utf8' });
      expect(emptyRun.status).toBe(1);
      expect(emptyRun.stderr).toContain('构建清单为空');

      const missingRun = spawnSync(process.execPath, [SCRIPT_PATH, missingFile], { encoding: 'utf8' });
      expect(missingRun.status).toBe(1);
      expect(missingRun.stderr).toContain('未找到构建清单');
    }
    finally {
      fs.rmSync(tmpDir, {
        recursive: true,
        force: true,
      });
    }
  });
});
