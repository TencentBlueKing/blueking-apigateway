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

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT_DIR = fileURLToPath(new URL('../', import.meta.url));

export const TDESIGN_UI_EXPECTED_VERSION = '0.0.7';
export const TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY = 'bk-apigw:tdesign-config-provide';

const TARGET_FILE_SUFFIXES = Object.freeze([
  '/tdesign-vue-next/es/config-provider/utils/context.mjs',
  '/tdesign-vue-next/es/config-provider/utils/context.js',
  '/@blueking/tdesign-ui/vue3/index.es.min.js',
  '/@blueking/tdesign-ui/vue3/index.es.js',
]);

const CONTRACT_TARGETS = Object.freeze([
  {
    pkg: 'tdesign-vue-next',
    candidates: [
      'node_modules/tdesign-vue-next/es/config-provider/utils/context.mjs',
      'node_modules/tdesign-vue-next/es/config-provider/utils/context.js',
    ],
  },
  {
    pkg: '@blueking/tdesign-ui',
    candidates: [
      'node_modules/@blueking/tdesign-ui/vue3/index.es.min.js',
      'node_modules/@blueking/tdesign-ui/vue3/index.es.js',
    ],
  },
]);

const CONFIG_PROVIDE_SYMBOL_RE = /Symbol\(\s*(['"])configProvide\1\s*\)/g;
const SHARED_SYMBOL_EXPRESSION = `Symbol.for('${TDESIGN_CONFIG_PROVIDE_GLOBAL_KEY}')`;

/**
 * 判断模块路径是否属于需要桥接 TDesign ConfigProvider 注入键的目标文件。
 */
export function isTDesignConfigProvideTarget(id) {
  const cleanId = id.split('?')[0].replace(/\\/g, '/');
  return TARGET_FILE_SUFFIXES.some(suffix => cleanId.endsWith(suffix));
}

/**
 * 将本地私有 `Symbol("configProvide")` 替换为跨包共享的 `Symbol.for(...)`，
 * 解决 `@blueking/tdesign-ui` 内联私有 `tdesign-vue-next` 导致外层 `<ConfigProvider>` 注入键隔离的问题。
 */
export function rewriteTDesignConfigProvideKey(code) {
  return code.replace(CONFIG_PROVIDE_SYMBOL_RE, SHARED_SYMBOL_EXPRESSION);
}

/**
 * 校验已安装依赖的目标文件均存在且包含待桥接的 `Symbol("configProvide")` 声明，
 * 避免上游产物路径或注入键变更时在离线构建（如直接执行 pnpm build-only）中静默失效。
 */
export function assertTDesignLocaleBridgeContracts(rootDir = ROOT_DIR) {
  for (const { pkg, candidates } of CONTRACT_TARGETS) {
    const existingFiles = candidates.filter(relPath => fs.existsSync(path.join(rootDir, relPath)));
    if (existingFiles.length === 0) {
      throw new Error(
        `[apigw-tdesign-locale-bridge] 未找到 ${pkg} 的目标产物文件（检查路径：${candidates.join(', ')}），`
        + '无法确认 ConfigProvider 注入键桥接生效，请核对依赖安装状态与产物路径。',
      );
    }

    for (const relPath of existingFiles) {
      const content = fs.readFileSync(path.join(rootDir, relPath), 'utf8');
      const matches = content.match(CONFIG_PROVIDE_SYMBOL_RE);
      if (!matches?.length) {
        throw new Error(
          `[apigw-tdesign-locale-bridge] 目标文件 ${relPath} 中未匹配到 Symbol("configProvide")，`
          + '上游注入键声明可能已变更，请确认是否需要更新或移除桥接插件。',
        );
      }
    }
  }
}

function transformTDesignConfigProvide(code, id, logger) {
  if (!isTDesignConfigProvideTarget(id)) {
    return null;
  }

  const matches = code.match(CONFIG_PROVIDE_SYMBOL_RE);
  if (!matches?.length) {
    return null;
  }

  const rewritten = rewriteTDesignConfigProvideKey(code);
  logger?.debug?.(
    `[apigw-tdesign-locale-bridge] 已改写 ${id} 中 ${matches.length} 处 Symbol("configProvide") 为共享注入键`,
  );

  // 仅在单行内原地替换 Symbol("configProvide") 字面量，不改变行号映射，返回 map: null 避免额外生成 sourcemap
  return {
    code: rewritten,
    map: null,
  };
}

/**
 * 桥接 `tdesign-vue-next` 的 `<ConfigProvider>` 与 `@blueking/tdesign-ui` 内联 `PrimaryTable` 的配置注入键：
 * - 生产构建与未预构建模块通过 Vite `transform` 钩子改写；
 * - 开发服务器与 Vitest 浏览器模式通过 `optimizeDeps.rolldownOptions.plugins` 在依赖预构建阶段同步改写；
 * 待上游 `@blueking/tdesign-ui` 将 `tdesign-vue-next` 改为 external（或导出配套 ConfigProvider）后可移除本插件。
 */
export function createTDesignLocaleBridgePlugin(options = {}) {
  const rootDir = options.rootDir ?? ROOT_DIR;
  const tdesignUiPkgPath = path.join(rootDir, 'node_modules/@blueking/tdesign-ui/package.json');

  return {
    name: 'apigw-tdesign-locale-bridge',
    enforce: 'pre',
    config() {
      return {
        optimizeDeps: {
          rolldownOptions: {
            plugins: [
              {
                name: 'apigw-tdesign-locale-bridge-deps',
                transform(code, id) {
                  return transformTDesignConfigProvide(code, id, this);
                },
              },
            ],
          },
        },
      };
    },
    buildStart() {
      if (fs.existsSync(tdesignUiPkgPath)) {
        const pkg = JSON.parse(fs.readFileSync(tdesignUiPkgPath, 'utf8'));
        if (pkg.version !== TDESIGN_UI_EXPECTED_VERSION) {
          this.warn(
            `[apigw-tdesign-locale-bridge] 检测到 @blueking/tdesign-ui 版本已变为 ${pkg.version}`
            + `（预期 ${TDESIGN_UI_EXPECTED_VERSION}），请确认上游是否已将 tdesign-vue-next 设为 external 或仍需保留注入键桥接插件。`,
          );
        }
      }

      try {
        assertTDesignLocaleBridgeContracts(rootDir);
      }
      catch (error) {
        this.error(error instanceof Error ? error.message : String(error));
      }
    },
    transform(code, id) {
      return transformTDesignConfigProvide(code, id, this);
    },
  };
}
