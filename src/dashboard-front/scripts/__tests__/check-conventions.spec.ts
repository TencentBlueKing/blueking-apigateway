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
import { afterEach, describe, expect, it } from 'vitest';

import {
  analyzeApiSourceFile,
  checkApiServices,
  checkDirectoryConventions,
  checkModuleTopLevelStoreCalls,
  checkPathAliasSync,
  extractTsConfigAliases,
  extractViteAliases,
} from '../check-conventions.mjs';

const tempDirs: string[] = [];

function createFixtureProject(files: Record<string, string>): string {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'apigw-conventions-'));
  tempDirs.push(dir);
  for (const [relPath, content] of Object.entries(files)) {
    const fullPath = path.join(dir, relPath);
    fs.mkdirSync(path.dirname(fullPath), { recursive: true });
    fs.writeFileSync(fullPath, content, 'utf8');
  }
  return dir;
}

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop();
    if (dir && fs.existsSync(dir)) {
      fs.rmSync(dir, {
        recursive: true,
        force: true,
      });
    }
  }
});

describe('scripts/check-conventions', () => {
  describe('目录、桶文件与命名约定（checkDirectoryConventions）', () => {
    it('放行符合约定的目录结构、404.vue 豁免以及 base 下不强制 ag- 前缀', () => {
      const rootDir = createFixtureProject({
        'src/hooks/use-demo.ts': 'export const useDemo = () => ({});',
        'src/stores/useDemo.ts': 'export const useDemo = () => ({});',
        'src/utils/format.ts': 'export const fmt = (v: string) => v;',
        'src/components/base/ag-table/Index.vue': '<template><div /></template>',
        'src/components/base/plain-card/Index.vue': '<template><div /></template>',
        'src/views/404.vue': '<template><div /></template>',
        'src/views/demo-page/DetailPanel.vue': '<template><div /></template>',
        'src/images/apigateway-logo.svg': '<svg />',
        'src/images/agent/mcp-banner-zh.webp': 'webp',
        'src/images/gateway/empty-guide-default.webp': 'webp',
        'src/images/README.md': '# images',
      });

      expect(checkDirectoryConventions(rootDir)).toEqual([]);
    });

    it('拦截桶文件、非 kebab-case 目录、非 PascalCase Vue 文件、越界 ag- 前缀与不规范静态图片命名', () => {
      const rootDir = createFixtureProject({
        'src/hooks/index.ts': 'export {};',
        'src/hooks/badHelper.ts': 'export {};',
        'src/stores/bad-store.ts': 'export {};',
        'src/components/user/ag-illegal/Index.vue': '<template><div /></template>',
        'src/views/BadDir/bad_name.vue': '<template><div /></template>',
        'src/images/APIgateway-logo.svg': '<svg />',
        'src/images/gateway/bare_git.png': 'png',
        'src/images/agent/banner.PNG': 'png',
        'src/images/bad--name.webp': 'webp',
        'src/images/bad-.png': 'png',
        'src/images/BadDir/ok-icon.png': 'png',
      });

      const errors = checkDirectoryConventions(rootDir);
      expect(errors).toEqual(expect.arrayContaining([
        expect.stringContaining('禁止在 src/hooks/ 引入桶文件 "index.ts"'),
        expect.stringContaining('src/hooks/badHelper.ts 不符合 Composable 命名规范'),
        expect.stringContaining('src/stores/bad-store.ts 不符合全局 Store 命名规范'),
        expect.stringContaining('src/components/user/ag-illegal 使用了 "ag-" 前缀'),
        expect.stringContaining('src/views/BadDir 目录名必须使用 kebab-case'),
        expect.stringContaining('src/views/BadDir/bad_name.vue 文件名必须使用 PascalCase'),
        expect.stringContaining('src/images/APIgateway-logo.svg 静态图片文件名必须使用小写 kebab-case'),
        expect.stringContaining('src/images/gateway/bare_git.png 静态图片文件名必须使用小写 kebab-case'),
        expect.stringContaining('src/images/agent/banner.PNG 静态图片文件名必须使用小写 kebab-case'),
        expect.stringContaining('src/images/bad--name.webp 静态图片文件名必须使用小写 kebab-case'),
        expect.stringContaining('src/images/bad-.png 静态图片文件名必须使用小写 kebab-case'),
        expect.stringContaining('src/images/BadDir 目录名必须使用 kebab-case'),
      ]));
    });
  });

  describe('路径别名同步校验（checkPathAliasSync）', () => {
    it('Vite / Vitest（含正则兼容项）/ tsconfig（含 TS-only shim）一致时通过', () => {
      const rootDir = createFixtureProject({
        'vite.config.ts': `
          export default {
            resolve: {
              alias: {
                '@': fileURLToPath(new URL('./src', import.meta.url)),
                'bkui-lib': 'bkui-vue/lib',
              },
            },
          };
        `,
        'vitest.config.ts': `
          export default {
            resolve: {
              alias: [
                { find: '@', replacement: fileURLToPath(new URL('./src', import.meta.url)) },
                { find: 'bkui-lib', replacement: 'bkui-vue/lib' },
                { find: /^bkui-vue$/, replacement: 'bkui-vue/lib/index.js' },
              ],
            },
          };
        `,
        'tsconfig.app.json': JSON.stringify({
          compilerOptions: {
            paths: {
              '@/*': ['./src/*'],
              'tdesign-icons-vue-next': ['./src/types/tdesign-icons.d.ts'],
            },
          },
        }),
      });

      expect(extractViteAliases(fs.readFileSync(path.join(rootDir, 'vitest.config.ts'), 'utf8'), 'vitest.config.ts'))
        .toEqual(new Map([
          ['@', './src'],
          ['bkui-lib', 'bkui-vue/lib'],
        ]));
      expect(extractTsConfigAliases(fs.readFileSync(path.join(rootDir, 'tsconfig.app.json'), 'utf8')))
        .toEqual(new Map([['@', './src']]));
      expect(checkPathAliasSync(rootDir)).toEqual([]);
    });

    it('任一配置文件缺失别名或映射目标不一致时报错', () => {
      const rootDir = createFixtureProject({
        'vite.config.ts': `
          export default {
            resolve: {
              alias: {
                '@': './src',
                '@shared': './src/shared',
                'bkui-lib': 'bkui-vue/lib',
              },
            },
          };
        `,
        'vitest.config.ts': `
          export default {
            resolve: {
              alias: [
                { find: '@', replacement: './src' },
                { find: 'bkui-lib', replacement: 'bkui-vue/es' },
              ],
            },
          };
        `,
        'tsconfig.app.json': JSON.stringify({
          compilerOptions: {
            paths: {
              '@/*': ['./src/*'],
            },
          },
        }),
      });

      const errors = checkPathAliasSync(rootDir);
      expect(errors).toEqual(expect.arrayContaining([
        expect.stringContaining('"@shared" 存在于 vite.config.ts'),
        expect.stringContaining('"bkui-lib" 目标不一致'),
        expect.stringContaining('本地路径别名 "@shared"'),
      ]));
    });
  });

  describe('模块顶层 Pinia Store 调用检测（checkModuleTopLevelStoreCalls）', () => {
    it('放行普通函数、回调、组件 setup、类实例属性与 <script setup> 顶层调用', () => {
      const rootDir = createFixtureProject({
        'src/stores/useGateway.ts': `
          import { defineStore } from 'pinia';
          export const useGateway = defineStore('gateway', () => ({ id: 1 }));
        `,
        'src/utils/safe.ts': `
          import { useGateway } from '@/stores/useGateway';
          export function getId() { return useGateway().id; }
          export const getIdArrow = () => useGateway().id;
          export const factory = (() => () => useGateway().id)();
          setTimeout(() => { useGateway(); }, 0);
          export class SafeService {
            store = useGateway();
            read() { return useGateway(); }
          }
        `,
        'src/views/Demo.vue': `
          <script setup lang="ts">
          import { useGateway } from '@/stores/useGateway';
          const store = useGateway();
          </script>
          <template><div>{{ store.id }}</div></template>
        `,
      });

      expect(checkModuleTopLevelStoreCalls(rootDir)).toEqual([]);
    });

    it('拦截模块顶层直接调用、各类 IIFE（含嵌套/默认参数/call/apply）以及类 static 初始化', () => {
      const rootDir = createFixtureProject({
        'src/stores/useGateway.ts': `
          import { defineStore } from 'pinia';
          export const useGateway = defineStore('gateway', () => ({ id: 1 }));
        `,
        'src/utils/unsafe.ts': `
          import { useGateway } from '@/stores/useGateway';
          const direct = useGateway();
          const arrowIife = (() => useGateway())();
          const fnIife = (function () { return useGateway(); })();
          const nestedIife = (() => (() => useGateway())())();
          const defaultArgIife = ((s = useGateway()) => s)();
          const callIife = (() => useGateway()).call(null);
          class BadStatic {
            static prop = useGateway();
            static iifeProp = (() => useGateway())();
            static {
              useGateway();
            }
          }
          export { direct, arrowIife, fnIife, nestedIife, defaultArgIife, callIife, BadStatic };
        `,
      });

      const errors = checkModuleTopLevelStoreCalls(rootDir);
      expect(errors).toHaveLength(9);
      for (const err of errors) {
        expect(err).toContain('禁止在模块顶层直接调用 Pinia Store "useGateway()"');
      }
    });
  });

  describe('API 服务路径归一化、重复定义与 gatewayId 首参校验（analyzeApiSourceFile / checkApiServices）', () => {
    it('模板字符串与 + 字符串拼接路径归一为一致的 :param 占位符', () => {
      const source = `
        import http from '@/services/http';
        export const byTemplate = (gatewayId: number, stageId: number) =>
          http.get<unknown>(\`/gateways/\${gatewayId}/stages/\${stageId}/\`);
        export const byConcat = (gatewayId: number, id: number) =>
          http.post<unknown>('/gateways/' + gatewayId + '/stages/' + encodeURIComponent(id) + '/');
      `;
      const result = analyzeApiSourceFile(source, 'src/services/source/demo.ts');
      expect(result.paramErrors).toEqual([]);
      expect(result.endpoints.map(e => `${e.method} ${e.path}`)).toEqual([
        'GET /gateways/:param/stages/:param',
        'POST /gateways/:param/stages/:param',
      ]);
    });

    it('拦截同后端地址混用模板与 + 拼接且参数名不同的重复定义，以及拼接路径的非法首参', () => {
      const rootDir = createFixtureProject({
        'src/services/source/a.ts': `
          import http from '@/services/http';
          export const getGatewayA = (gatewayId: number) =>
            http.get<unknown>(\`/gateways/\${gatewayId}/\`);
        `,
        'src/services/source/b.ts': `
          import http from '@/services/http';
          export const getGatewayB = (id: number) =>
            http.get<unknown>('/gateways/' + id + '/');
          export const getGatewayWrongType = (gatewayId: string) =>
            http.post<unknown>('/gateways/' + gatewayId + '/publish/');
        `,
      });

      const { errors } = checkApiServices(rootDir);
      expect(errors).toEqual(expect.arrayContaining([
        expect.stringContaining('API 接口重复定义 [GET /gateways/:param]'),
        expect.stringContaining('API 函数 "getGatewayB" 访问网关实例路径，首参必须为 "gatewayId: number"'),
        expect.stringContaining('API 函数 "getGatewayWrongType" 访问网关实例路径，首参必须为 "gatewayId: number"'),
      ]));
    });

    it('明确跳过无法静态确定的动态 URL，但保留静态环境变量端点与静态查询参数区分', () => {
      const rootDir = createFixtureProject({
        'src/services/source/dynamic.ts': `
          import http from '@/services/http';
          import { useEnv } from '@/stores/useEnv';
          declare function getDynamicBase(): string;

          export const byArg = (url: string) => http.get<unknown>(url);
          export const byUnknownFn = (id: number) => http.get<unknown>(getDynamicBase() + '/gateways/' + id);
          export const byBareVars = (base: string, suffix: string) => http.get<unknown>(base + suffix);
          export const exportYaml = (gatewayId: number) =>
            http.get<unknown>(\`/gateways/\${gatewayId}/export/?format=yaml\`);
          export const exportJson = (gatewayId: number) =>
            http.get<unknown>(\`/gateways/\${gatewayId}/export/?format=json\`);
          export const sendChat = () => {
            const envStore = useEnv();
            return http.post<unknown>(envStore.env.SEND_CHAT_API);
          };
        `,
      });

      const result = checkApiServices(rootDir);
      expect(result.errors).toEqual([]);
      expect(result.endpointCount).toBe(3);
    });
  });
});
