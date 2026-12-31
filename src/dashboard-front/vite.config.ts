import { URL, fileURLToPath } from 'node:url';
import path from 'path';

import { defineConfig, loadEnv } from 'vite';
import vue from '@vitejs/plugin-vue';
import vueJsx from '@vitejs/plugin-vue-jsx';
import vueDevTools from 'vite-plugin-vue-devtools';
import AutoImport from 'unplugin-auto-import/vite';
import UnoCSS from 'unocss/vite';
import TurboConsole from 'unplugin-turbo-console/vite';
import basicSsl from '@vitejs/plugin-basic-ssl';
import {
  BKUI_COLLAPSE_ICONS_VIRTUAL_ID,
  createBkuiCollapseIconTrimPlugin,
} from './scripts/vite-bkui-collapse-icons.mjs';
import { createIconFontOrderPlugin } from './scripts/vite-icon-font.mjs';
import { createI18nCnTrimPlugin } from './scripts/vite-i18n-cn-trim.mjs';
import { createTDesignLocaleBridgePlugin } from './scripts/vite-tdesign-locale-bridge.mjs';

// https://vite.dev/config/
export default defineConfig(({ mode, command }) => {
  const env = loadEnv(mode, process.cwd());
  const srcDir = fileURLToPath(new URL('./src', import.meta.url));
  // Windows 下盘符大小写可能因启动目录差异不一致，路径前缀比较按平台做大小写归一
  const normalizePathForMatch = (value: string) => {
    const posixPath = value.replace(/\\/g, '/');
    return process.platform === 'win32' ? posixPath.toLowerCase() : posixPath;
  };
  const appSrcPrefix = `${normalizePathForMatch(srcDir)}/`;
  // 生产构建每次生成新的构建标识，用于启动时清空旧构建残留的表格偏好缓存；开发服务器保持稳定标识避免重启清缓存
  const appBuildId = command === 'build'
    ? (process.env.APP_BUILD_ID || Date.now().toString(36))
    : 'dev';
  return {
    define: {
      __APP_BUILD_ID__: JSON.stringify(appBuildId),
      // 全仓统一使用 Composition API（legacy: false）并按需显式导入 I18nT，
      // 编译期裁掉 Legacy API、全局组件注册及 v-t 指令以缩减 vendor-vue 体积
      __VUE_I18N_LEGACY_API__: false,
      __VUE_I18N_FULL_INSTALL__: false,
    },
    server: {
      host: env.VITE_DEV_SERVER_HOST,
      port: 8888,
      strictPort: true,
      // https: true,
      open: true,
    },
    plugins: [
      createIconFontOrderPlugin(),
      vue({
        template: {
          compilerOptions: {
          // 多租户名称展示标签不要解析为组件
            isCustomElement: tag => tag === 'bk-user-display-name',
          },
        },
      }),
      vueJsx(),
      vueDevTools(),
      AutoImport({
        imports: [
          'vue',
          'vue-router',
          { 'vue-i18n': ['useI18n'] },
          { '@/hooks/use-ag-request': ['useAgRequest'] },
        ],
        dts: './src/types/auto-imports.d.ts',
        viteOptimizeDeps: true,
      }),
      UnoCSS(),
      // 仅开发时启用：生产构建下它的功能全部关闭，但仍会逐个解析源文件，白白拖慢构建
      command === 'serve' && TurboConsole({}),
      createBkuiCollapseIconTrimPlugin(),
      createI18nCnTrimPlugin(),
      createTDesignLocaleBridgePlugin(),
      // 仅开发时启用：生产构建下无需启动自签名 HTTPS 证书插件
      command === 'serve' && basicSsl(),
    ],
    resolve: {
      alias: [
        {
          find: '@',
          // 保留内联字面量供 scripts/check-conventions.mjs 静态校验路径别名同步
          replacement: fileURLToPath(new URL('./src', import.meta.url)),
        },
        {
          find: 'bkui-lib',
          replacement: 'bkui-vue/lib',
        },
        // bkui-vue 以子路径引入 CJS 版 lodash/*，统一映射至同版本 ESM 的 lodash-es/*，消除重复打包的双份 lodash
        {
          find: /^lodash\/(.+)$/,
          replacement: 'lodash-es/$1',
        },
      ],
    },
    build: {
      manifest: true,
      rolldownOptions: {
        input: {
          main: path.resolve(import.meta.dirname, 'index.html'),
          default: path.resolve(import.meta.dirname, 'default.html'),
        },
        output: {
          codeSplitting: {
            // 关闭递归吞并依赖：防止高优先级异步分组（如 codemirror / tdesign-table）吞入
            // vite/preload-helper 或 lodash-es 等公共模块，导致首屏反向静态依赖重型异步 chunk
            includeDependenciesRecursively: false,
            groups: [
              // 1. 基础运行时框架（极少变更，长期强缓存）
              {
                name: 'vendor-vue',
                test: /node_modules[\\/](?:vue|@vue[\\/](?:runtime-core|runtime-dom|reactivity|shared|devtools-api)|pinia|vue-router|vue-i18n|@intlify)[\\/]/,
                priority: 40,
              },
              // 2. 重型按需能力：显式命名并保持异步按需加载，避免与业务页混名或反复缓存失效
              {
                name: 'vendor-codemirror',
                test: /node_modules[\\/](?:@codemirror|@lezer|@marijn|style-mod|w3c-keyname|crelt)[\\/]/,
                priority: 35,
              },
              {
                name: 'vendor-echarts',
                test: /node_modules[\\/](?:echarts|zrender)[\\/]/,
                priority: 35,
              },
              {
                name: 'vendor-tdesign-table',
                test: /node_modules[\\/](?:@blueking[\\/]tdesign-ui|tdesign-vue-next)[\\/]/,
                priority: 35,
              },
              {
                name: 'vendor-markdown',
                test: /node_modules[\\/](?:markdown-it|highlight\.js|entities|linkify-it|mdurl|uc\.micro|punycode\.js)[\\/]/,
                priority: 35,
              },
              {
                name: 'vendor-yaml',
                test: /node_modules[\\/]yaml[\\/]/,
                priority: 35,
              },
              // 3. 首屏 UI 组件库底座（仅收拢首屏静态可达的 bkui-vue 高频组件与私有依赖，
              //    同步纳入 Collapse 图标裁剪虚拟模块避免落入 default 入口引发跨 Chunk 循环依赖；
              //    保留 $initial 标签避免将局部按需导入的重型异步组件 Table/DatePicker/CodeDiff/Upload 等倒灌回首屏）
              {
                name: 'vendor-bkui',
                test: (id: string) => (
                  id === BKUI_COLLAPSE_ICONS_VIRTUAL_ID
                  || /node_modules[\\/](?:bkui-vue|vue-types|@popperjs[\\/]core|js-calendar|@babel[\\/]runtime|lodash)[\\/]/.test(id)
                ),
                tags: ['$initial'],
                priority: 30,
              },
              // 4. 统一收敛 bkui-vue 映射后与业务侧共用的 lodash-es 模块，消除双份打包与零碎微块
              {
                name: 'vendor-lodash',
                test: /node_modules[\\/]lodash-es[\\/]/,
                priority: 25,
              },
              // 5. 首屏共用基础工具库与蓝鲸基础设施（含 xss/cssfilter/tslib/@vueuse/semver；
              //    将 tslib 归入公共基础分组而非 vendor-echarts，既消除 echarts 循环依赖，也避免未来首屏依赖 tslib 时倒灌 ECharts）
              {
                name: 'vendor-core-utils',
                test: /node_modules[\\/](?:axios|js-cookie|xss|cssfilter|semver|tslib|@vueuse[\\/][^\\/]+|@blueking[\\/](?:xss-filter|notice-component|login-modal|login-userinfo|bk-user-display-name|platform-config))[\\/]/,
                priority: 20,
              },
              // 6. 收敛首屏静态可达的业务公共模块，消灭几十个 < 2 kB 的首屏微碎片，且绝不吸纳异步路由代码；
              // 用 appSrcPrefix 精确匹配前端 src/ 目录（避免命中上层路径 src/dashboard-front/ 下的 HTML 入口或 node_modules），
              // 并排除入口 src/main.ts，保证 default 入口单向依赖 app-core，无循环引用
              {
                name: 'app-core',
                test: (id: string) => {
                  const normalized = normalizePathForMatch(id);
                  return normalized.startsWith(appSrcPrefix) && !normalized.endsWith('/src/main.ts');
                },
                tags: ['$initial'],
                priority: 10,
              },
            ],
          },
        },
      },
    },
    experimental: {
      renderBuiltUrl(filename, { hostType }) {
        if (hostType === 'js') {
          return { runtime: `window.__loadAssetsUrl__(${JSON.stringify(filename)})` };
        }
        else {
          return { relative: true };
        }
      },
    },
  };
});
