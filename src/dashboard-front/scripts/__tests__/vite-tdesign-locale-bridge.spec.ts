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
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { describe, expect, it, vi } from 'vitest';

import {
  TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY,
  TDESIGN_UI_EXPECTED_VERSION,
  assertTDesignLocaleBridgeContracts,
  createTDesignLocaleBridgePlugin,
  isTDesignConfigProvideTarget,
  rewriteTDesignConfigProvideKey,
} from '../vite-tdesign-locale-bridge.mjs';

const ROOT_DIR = fileURLToPath(new URL('../../', import.meta.url));
const TDESIGN_UI_PKG_PATH = path.join(ROOT_DIR, 'node_modules/@blueking/tdesign-ui/package.json');
const TDESIGN_UI_ENTRY_PATH = path.join(ROOT_DIR, 'node_modules/@blueking/tdesign-ui/vue3/index.es.min.js');
const TDESIGN_CONTEXT_PATH = path.join(ROOT_DIR, 'node_modules/tdesign-vue-next/es/config-provider/utils/context.mjs');

describe('scripts/vite-tdesign-locale-bridge', () => {
  it('已安装的 @blueking/tdesign-ui 与 tdesign-vue-next 均各自声明私有 Symbol("configProvide") 且可被精确改写', () => {
    const pkg = JSON.parse(fs.readFileSync(TDESIGN_UI_PKG_PATH, 'utf8'));
    expect(pkg.version).toBe(TDESIGN_UI_EXPECTED_VERSION);

    const tdesignContextSource = fs.readFileSync(TDESIGN_CONTEXT_PATH, 'utf8');
    const bkTDesignSource = fs.readFileSync(TDESIGN_UI_ENTRY_PATH, 'utf8');

    expect(tdesignContextSource.match(/Symbol\(\s*(['"])configProvide\1\s*\)/g)).toHaveLength(1);
    expect(bkTDesignSource.match(/Symbol\(\s*(['"])configProvide\1\s*\)/g)).toHaveLength(1);

    const rewrittenContext = rewriteTDesignConfigProvideKey(tdesignContextSource);
    const rewrittenBkTDesign = rewriteTDesignConfigProvideKey(bkTDesignSource);

    const expectedExpr = `Symbol.for('${TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY}')`;
    expect(rewrittenContext).toContain(expectedExpr);
    expect(rewrittenBkTDesign).toContain(expectedExpr);
    expect(rewrittenContext).not.toMatch(/Symbol\(\s*(['"])configProvide\1\s*\)/);
    expect(rewrittenBkTDesign).not.toMatch(/Symbol\(\s*(['"])configProvide\1\s*\)/);
  });

  it('仅匹配目标模块路径（兼容 Windows 反斜杠与 query 后缀），无关模块原样放行', () => {
    expect(isTDesignConfigProvideTarget(
      'C:\\repo\\node_modules\\tdesign-vue-next\\es\\config-provider\\utils\\context.mjs?v=abc123',
    )).toBe(true);
    expect(isTDesignConfigProvideTarget(
      '/app/node_modules/@blueking/tdesign-ui/vue3/index.es.min.js',
    )).toBe(true);
    expect(isTDesignConfigProvideTarget(
      '/app/node_modules/tdesign-vue-next/es/table/index.mjs',
    )).toBe(false);
    expect(isTDesignConfigProvideTarget(
      '/app/src/components/base/ag-table/Index.vue',
    )).toBe(false);
  });

  it('插件同时在 Vite transform 与 optimizeDeps.rolldownOptions.plugins 生效，覆盖开发/测试/构建全链路', () => {
    const plugin = createTDesignLocaleBridgePlugin();
    expect(plugin.enforce).toBe('pre');
    expect(plugin.apply).toBeUndefined();

    const transformHook = typeof plugin.transform === 'function'
      ? plugin.transform
      : plugin.transform?.handler;
    const configHook = typeof plugin.config === 'function'
      ? plugin.config
      : plugin.config?.handler;

    const sampleCode = 'var configProviderInjectKey = Symbol("configProvide");';
    const unrelatedTargetCode = 'export const otherKey = Symbol("other");';
    const viteDebug = vi.fn();
    const transformed = transformHook?.call(
      { debug: viteDebug } as never,
      sampleCode,
      '/app/node_modules/@blueking/tdesign-ui/vue3/index.es.min.js',
      {} as never,
    );
    expect(transformed).toEqual({
      code: `var configProviderInjectKey = Symbol.for('${TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY}');`,
      map: null,
    });
    expect(viteDebug).toHaveBeenCalledTimes(1);
    expect(viteDebug).toHaveBeenCalledWith(expect.stringContaining('1 处 Symbol("configProvide")'));
    expect(transformHook?.call({ debug: viteDebug } as never, sampleCode, '/app/src/other.ts', {} as never)).toBeNull();
    // 命中目标路径但源码不包含目标符号时原样返回 null，不产生无效改写
    expect(transformHook?.call(
      { debug: viteDebug } as never,
      unrelatedTargetCode,
      '/app/node_modules/@blueking/tdesign-ui/vue3/index.es.min.js',
      {} as never,
    )).toBeNull();
    expect(viteDebug).toHaveBeenCalledTimes(1);

    const injectedConfig = configHook?.call({} as never, {}, {
      command: 'serve',
      mode: 'development',
    }) as {
      optimizeDeps?: {
        rolldownOptions?: {
          plugins?: Array<{
            name: string
            transform?: (code: string, id: string) => unknown
          }>
        }
      }
    };
    const depsPlugins = injectedConfig?.optimizeDeps?.rolldownOptions?.plugins ?? [];
    expect(depsPlugins).toHaveLength(1);

    const depsDebug = vi.fn();
    expect(depsPlugins[0].transform?.call(
      { debug: depsDebug },
      sampleCode,
      '/app/node_modules/tdesign-vue-next/es/config-provider/utils/context.mjs',
    )).toEqual({
      code: `var configProviderInjectKey = Symbol.for('${TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY}');`,
      map: null,
    });
    expect(depsDebug).toHaveBeenCalledTimes(1);
    expect(depsDebug).toHaveBeenCalledWith(expect.stringContaining('1 处 Symbol("configProvide")'));
    expect(depsPlugins[0].transform?.call(
      { debug: depsDebug },
      unrelatedTargetCode,
      '/app/node_modules/tdesign-vue-next/es/config-provider/utils/context.mjs',
    )).toBeNull();
    expect(depsDebug).toHaveBeenCalledTimes(1);
  });

  it('buildStart 在契约满足时静默通过，版本漂移告警，目标文件缺失或符号漂移时通过 this.error 阻断构建', () => {
    const plugin = createTDesignLocaleBridgePlugin();
    const buildStartHook = typeof plugin.buildStart === 'function'
      ? plugin.buildStart
      : plugin.buildStart?.handler;

    const warn = vi.fn();
    const error = vi.fn();
    buildStartHook?.call({
      warn,
      error,
    } as never, {} as never);
    expect(warn).not.toHaveBeenCalled();
    expect(error).not.toHaveBeenCalled();

    const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'tdesign-locale-bridge-'));
    try {
      const writeFixture = (relPath: string, content: string) => {
        const fullPath = path.join(tempRoot, relPath);
        fs.mkdirSync(path.dirname(fullPath), { recursive: true });
        fs.writeFileSync(fullPath, content, 'utf8');
      };

      // 1. 缺失目标产物文件时 fail-closed 报错
      expect(() => assertTDesignLocaleBridgeContracts(tempRoot)).toThrow(/未找到 tdesign-vue-next 的目标产物文件/);
      const missingPlugin = createTDesignLocaleBridgePlugin({ rootDir: tempRoot });
      const missingBuildStart = typeof missingPlugin.buildStart === 'function'
        ? missingPlugin.buildStart
        : missingPlugin.buildStart?.handler;
      const missingError = vi.fn();
      missingBuildStart?.call({
        warn: vi.fn(),
        error: missingError,
      } as never, {} as never);
      expect(missingError).toHaveBeenCalledWith(expect.stringContaining('未找到 tdesign-vue-next 的目标产物文件'));

      // 2. 两端文件存在，但 @blueking/tdesign-ui 已不含 Symbol("configProvide") 时 fail-closed 报错
      writeFixture(
        'node_modules/tdesign-vue-next/es/config-provider/utils/context.mjs',
        'export const configProviderInjectKey = Symbol("configProvide");',
      );
      writeFixture(
        'node_modules/@blueking/tdesign-ui/vue3/index.es.min.js',
        'export const table = {};',
      );
      writeFixture(
        'node_modules/@blueking/tdesign-ui/package.json',
        JSON.stringify({ version: '0.0.8' }),
      );

      expect(() => assertTDesignLocaleBridgeContracts(tempRoot)).toThrow(/未匹配到 Symbol\("configProvide"\)/);
      const driftWarn = vi.fn();
      const driftError = vi.fn();
      missingBuildStart?.call({
        warn: driftWarn,
        error: driftError,
      } as never, {} as never);
      expect(driftWarn).toHaveBeenCalledWith(expect.stringContaining('0.0.8'));
      expect(driftError).toHaveBeenCalledWith(expect.stringContaining('未匹配到 Symbol("configProvide")'));

      // 3. 两端均包含目标符号但版本升级时：发出版本提示且不阻断构建
      writeFixture(
        'node_modules/@blueking/tdesign-ui/vue3/index.es.min.js',
        'const k = Symbol("configProvide");',
      );
      expect(() => assertTDesignLocaleBridgeContracts(tempRoot)).not.toThrow();
      const okWarn = vi.fn();
      const okError = vi.fn();
      missingBuildStart?.call({
        warn: okWarn,
        error: okError,
      } as never, {} as never);
      expect(okWarn).toHaveBeenCalledTimes(1);
      expect(okError).not.toHaveBeenCalled();
    }
    finally {
      fs.rmSync(tempRoot, {
        recursive: true,
        force: true,
      });
    }
  });

  it('真实 Vite 8 依赖预构建（optimizeDeps）会将两端产物中的 Symbol("configProvide") 全部改写为共享注入键', async () => {
    const tempCacheDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vite-tdesign-locale-bridge-'));
    let server: Awaited<ReturnType<typeof createServer>> | undefined;

    try {
      server = await createServer({
        root: ROOT_DIR,
        configFile: false,
        cacheDir: tempCacheDir,
        logLevel: 'silent',
        plugins: [createTDesignLocaleBridgePlugin()],
        server: {
          middlewareMode: true,
          watch: null,
          hmr: false,
        },
        optimizeDeps: {
          force: true,
          noDiscovery: true,
          include: ['tdesign-vue-next', '@blueking/tdesign-ui'],
        },
      });

      const optimizer = server.environments.client.depsOptimizer;
      await optimizer?.init();
      await server.environments.client.pluginContainer.resolveId('tdesign-vue-next');
      await server.environments.client.pluginContainer.resolveId('@blueking/tdesign-ui');

      const depsDir = path.join(tempCacheDir, 'deps');
      const metadataPath = path.join(depsDir, '_metadata.json');
      // 全量单测并行执行时依赖预构建耗时较长，放宽轮询等待上限
      const deadline = Date.now() + 90_000;
      while (Date.now() < deadline && !fs.existsSync(metadataPath)) {
        await new Promise(resolve => setTimeout(resolve, 50));
      }

      expect(fs.existsSync(metadataPath)).toBe(true);
      const jsFiles = fs.readdirSync(depsDir).filter(file => file.endsWith('.js'));
      const tdesignFile = jsFiles.find(file => file.includes('tdesign-vue-next'));
      const bkTDesignFile = jsFiles.find(file => file.includes('tdesign-ui'));
      expect(tdesignFile).toBeTruthy();
      expect(bkTDesignFile).toBeTruthy();

      const rawSymbolRe = /Symbol\(\s*(['"`])configProvide\1\s*\)/g;
      const sharedSymbolRe = new RegExp(
        `Symbol\\.for\\(\\s*(['"\`])${TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY}\\1\\s*\\)`,
        'g',
      );

      for (const file of [tdesignFile!, bkTDesignFile!]) {
        const content = fs.readFileSync(path.join(depsDir, file), 'utf8');
        expect(content.match(rawSymbolRe), `${file} 不应再残留私有 Symbol("configProvide")`).toBeNull();
        expect(content.match(sharedSymbolRe)?.length ?? 0, `${file} 应包含共享 Symbol.for(...)`).toBeGreaterThanOrEqual(1);
      }
    }
    finally {
      await server?.close();
      fs.rmSync(tempCacheDir, {
        recursive: true,
        force: true,
      });
    }
  }, 120_000);
});
