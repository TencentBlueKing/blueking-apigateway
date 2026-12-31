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

import { URL, fileURLToPath } from 'node:url';
import vue from '@vitejs/plugin-vue';
import vueJsx from '@vitejs/plugin-vue-jsx';
import { playwright } from '@vitest/browser-playwright';
import AutoImport from 'unplugin-auto-import/vite';
import { configDefaults, defineConfig } from 'vitest/config';
import { resolveBrowserExecutable } from './scripts/browser-executable.mjs';
import { createBkuiCollapseIconTrimPlugin } from './scripts/vite-bkui-collapse-icons.mjs';
import { createTDesignLocaleBridgePlugin } from './scripts/vite-tdesign-locale-bridge.mjs';

const rootDir = fileURLToPath(new URL('./', import.meta.url));
const browserExecutablePath = resolveBrowserExecutable();

export default defineConfig({
  define: {
    __APP_BUILD_ID__: JSON.stringify('test'),
    // 与 vite.config.ts 对齐，确保单测与浏览器测试在相同的 vue-i18n 特性裁剪环境下运行
    __VUE_I18N_LEGACY_API__: false,
    __VUE_I18N_FULL_INSTALL__: false,
  },
  plugins: [
    createBkuiCollapseIconTrimPlugin(),
    createTDesignLocaleBridgePlugin(),
    vue({
      template: {
        compilerOptions: {
          // 与 vite.config.ts 保持一致：多租户名称展示标签不作为 Vue 组件解析
          isCustomElement: tag => tag === 'bk-user-display-name',
        },
      },
    }),
    vueJsx(),
    AutoImport({
      imports: [
        'vue',
        'vue-router',
        { 'vue-i18n': ['useI18n'] },
        { '@/hooks/use-ag-request': ['useAgRequest'] },
      ],
      // 测试环境不改写类型声明文件，避免产生无关改动
      dts: false,
    }),
  ],
  resolve: {
    alias: [
      {
        find: '@',
        replacement: fileURLToPath(new URL('./src', import.meta.url)),
      },
      {
        find: 'bkui-lib',
        replacement: 'bkui-vue/lib',
      },
      // bkui-vue 仅声明 package.json#module 缺少 main/exports，Vitest 需显式指向 ESM 入口
      {
        find: /^bkui-vue$/,
        replacement: 'bkui-vue/lib/index.js',
      },
      // 与 vite.config.ts 保持一致：将 bkui-vue 的 lodash/* 子路径统一映射至 lodash-es/*
      {
        find: /^lodash\/(.+)$/,
        replacement: 'lodash-es/$1',
      },
    ],
  },
  test: {
    root: rootDir,
    clearMocks: true,
    restoreMocks: true,
    coverage: {
      provider: 'v8',
      reporter: [
        'text',
        'html',
        'lcov',
      ],
      reportsDirectory: './coverage',
      // 遵循 Vitest 默认行为仅统计已执行到的源码文件；后续需要全量统计时再按模块逐步配置 include
      exclude: [
        'src/**/*.d.ts',
        'src/**/__tests__/**',
        'src/**/*.{test,spec}.{ts,tsx}',
        'src/types/**',
        'src/locales/**',
        'src/images/**',
      ],
    },
    projects: [
      {
        extends: true,
        test: {
          name: 'unit',
          // 默认提供轻量级浏览器全局对象（window、localStorage 等），纯 Node 用例可按需用 @vitest-environment node 覆盖
          environment: 'happy-dom',
          include: [
            'src/**/*.{test,spec}.{ts,tsx}',
            'scripts/**/*.{test,spec}.{ts,tsx}',
          ],
          exclude: [
            ...configDefaults.exclude,
            'src/**/*.browser.{test,spec}.{ts,tsx}',
            'scripts/e2e/**',
          ],
          server: {
            deps: {
              // 让依赖 bkui-vue 的蓝鲸系包统一走 Vite 管线解析别名与样式
              inline: ['bkui-vue', /^@blueking\//],
            },
          },
        },
      },
      {
        extends: true,
        optimizeDeps: {
          // 预构建浏览器组件测试高频依赖，避免执行中途触发动态 optimizeDeps 重载导致导入中断
          include: [
            '@blueking/login-modal',
            '@blueking/platform-config',
            '@blueking/xss-filter',
            '@codemirror/autocomplete',
            '@codemirror/commands',
            '@codemirror/lang-json',
            '@codemirror/lang-yaml',
            '@codemirror/language',
            '@codemirror/lint',
            '@codemirror/search',
            '@codemirror/state',
            '@codemirror/view',
            '@lezer/highlight',
            '@vueuse/components',
            '@vueuse/core',
            'axios',
            'bkui-vue',
            'dayjs',
            'dayjs/locale/en',
            'dayjs/locale/zh-cn',
            'dayjs/plugin/customParseFormat',
            'dayjs/plugin/localeData',
            'dayjs/plugin/relativeTime',
            'dayjs/plugin/utc',
            'lodash-es',
            'lodash-es/memoize',
            'pinia',
            'vue-i18n',
          ],
        },
        test: {
          name: 'browser',
          include: ['src/**/*.browser.{test,spec}.{ts,tsx}'],
          exclude: [...configDefaults.exclude],
          browser: {
            enabled: true,
            headless: true,
            // 对齐桌面端标准视口，保障高度自适应表格等布局测试可复现
            viewport: {
              width: 1280,
              height: 920,
            },
            provider: playwright({
              launchOptions: browserExecutablePath ? { executablePath: browserExecutablePath } : undefined,
            }),
            instances: [{ browser: 'chromium' }],
          },
        },
      },
    ],
  },
});
