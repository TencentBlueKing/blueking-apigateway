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
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

import {
  TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY,
  TDESIGN_UI_EXPECTED_VERSION,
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
    const transformed = transformHook?.call(
      {} as never,
      sampleCode,
      '/app/node_modules/@blueking/tdesign-ui/vue3/index.es.min.js',
    );
    expect(transformed).toEqual({
      code: `var configProviderInjectKey = Symbol.for('${TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY}');`,
      map: null,
    });
    expect(transformHook?.call({} as never, sampleCode, '/app/src/other.ts')).toBeNull();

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
    expect(depsPlugins[0].transform?.(
      sampleCode,
      '/app/node_modules/tdesign-vue-next/es/config-provider/utils/context.mjs',
    )).toEqual({
      code: `var configProviderInjectKey = Symbol.for('${TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY}');`,
      map: null,
    });
  });
});
