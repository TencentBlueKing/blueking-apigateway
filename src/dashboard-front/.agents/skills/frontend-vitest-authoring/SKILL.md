---
name: frontend-vitest-authoring
description: 蓝鲸 API 网关前端（src/dashboard-front/）编写、重构与调试 Vitest 自动化测试（unit、browser 组件测试、AgTable 浏览器回归及 subpath 生产产物部署基线）的本仓专属规范与工作流。每当用户要求为前端组件、Composable、Store、工具函数、插件表单、AgTable、构建脚本或子路径部署补充或修复 Vitest 测试、排查 browser test Vue 告警、处理 optimizeDeps 重载或消除测试 flakiness 时务必触发。不要用于 test-bdd/ 下的真实环境 Playwright BDD 脚本生成（改用 bdd-test-gen）或后端 pytest/Go 测试。
---

# 前端 Vitest 测试选型与编写指南

面向 `src/dashboard-front/` 的自动化测试 SOP，已对齐 [vitest.config.ts](../../../vitest.config.ts)、[vitest.subpath.config.ts](../../../vitest.subpath.config.ts) 与 [architecture.md](../../../docs/architecture.md#11-自动化测试配置)。所有命令在 `src/dashboard-front/` 下执行。

---

## 1. 测试层级选型矩阵

动笔前先按被测对象选对测试层，避免把纯逻辑塞进重型浏览器测试，也避免用 happy-dom 硬测真实布局与弹层：

| 被测场景 | Project / 配置 | 文件位置与命名 | 聚焦运行命令 |
| --- | --- | --- | --- |
| 纯工具函数、DTO/协议转换、Store、Composable、轻量组件逻辑 | `unit`（默认 `happy-dom`；纯 Node 逻辑可在首行写 `// @vitest-environment node`） | 就近 `__tests__/*.spec.ts` | `pnpm test:unit <path>` |
| `scripts/*.mjs` 构建插件与校验脚本契约 | `unit` | `scripts/__tests__/*.spec.ts` | `pnpm test:unit scripts/__tests__/<file>` |
| 真实 DOM 布局/滚动、BKUI/TDesign 弹层交互、插件表单校验、视图加载竞态 | `browser`（真实无头 Chromium `1280×920`） | 就近 `__tests__/*.browser.spec.ts` | `pnpm test:browser <path>` |
| `AgTable` 分页、单选筛选、嵌套子表、列设置、多语言回归 | `browser` | `src/components/base/ag-table/__tests__/*.browser.spec.ts` | `pnpm test:ag-table` |
| 生产构建产物 `dist/` 根路径与多级子路径部署、Worker、Cookie 语言基线 | `subpath`（[vitest.subpath.config.ts](../../../vitest.subpath.config.ts)） | `scripts/e2e/subpath-deploy.spec.ts` | 先 `pnpm build-only` 再 `pnpm test:subpath` |

> **关键规则**：
> - `browser` 测试文件名**必须**包含 `.browser.spec.ts`（或 `.browser.test.ts`），否则会被 `unit` 匹配到在 `happy-dom` 下运行。
> - `src/` 下的测试类型由 [tsconfig.vitest.json](../../../tsconfig.vitest.json) 承接，`scripts/e2e/` 归入 `tsconfig.node.json`；测试代码同样遵守 ESLint / Oxlint（如 `interface` 以 `I` 开头、禁用显式 `any`）。

---

## 2. 本仓编写范式

### A. Unit 测试（`*.spec.ts`）

1. **Composable 与异步竞态**：
   - 使用 Vue 的 `effectScope()` 承载 Composable 并在用例结束调用 `scope.stop()`，避免响应式副作用泄漏；
   - 构造可控 `deferred` Promise 验证并发请求竞态（参考 [use-table-data-source.spec.ts](../../../src/components/base/ag-table/__tests__/use-table-data-source.spec.ts)），确保过期响应成功或失败都不会覆盖最新数据与 loading 状态。
2. **轻量组件挂载（`@vue/test-utils`）**：
   - 每个用例独立执行 `const pinia = createPinia(); setActivePinia(pinia)`，挂载时传入 `global.plugins: [pinia, i18n]`；
   - 供 `vi.mock(...)` 使用的 mock 函数统一放进 `vi.hoisted(() => ({ ... }))`（参考 [edit-basic-info-dialog.spec.ts](../../../src/views/basic-info/components/__tests__/edit-basic-info-dialog.spec.ts)）。
3. **本仓特色断言**：
   - 校验外链打开（`openExternalLink`）时，spy `window.open` 的预期参数固定为 `(url, target, 'noopener,noreferrer')`；
   - 测试时间区间时不要依赖本机时区隐式转换，使用固定时间戳或 `vi.useFakeTimers()` 并在 `afterEach` 恢复。

### B. Browser 组件测试（`*.browser.spec.ts`）

1. **优先复用统一挂载辅助 [renderWithApp](../../../src/components/__tests__/browser-render.ts)**：
   - `renderWithApp` 已统一装配 `Pinia`、与生产一致的按需 `bkuiPlugin`（不引入全量 `bkui-vue/dist/style.css`）、`i18n`、`BkXssFilterDirective`、自定义指令及全局组件（`AgIcon`、`AgIconButton`、`AgCopyButton`）；
   - 如需透传自定义组件替身或额外插件，通过 `options.global.components` / `options.global.plugins` 传入；
   - 需要验证 `defineExpose` 方法（如插件表单的 `getValue()`）时，用轻宿主 `defineComponent` 持 `shallowRef` 挂载目标组件（参考 [bk-header-rewrite.browser.spec.ts](../../../src/components/plugin/plugin-form/bk-header-rewrite/__tests__/bk-header-rewrite.browser.spec.ts)）。
2. **`AgTable` 专属回归复用 [helpers.ts](../../../src/components/base/ag-table/__tests__/helpers.ts)**：
   - 使用 `mountIsolated`、`cleanupFixtures` 与 `waitUntil`，并在 `beforeEach` / `afterEach` 中清理 `localStorage`，确保测试间列设置缓存和弹层完全隔离。
3. **多宿主组件注释**：在同一测试文件定义多个局部 stub / 宿主组件时，文件首行按需添加：
   ```ts
   /* eslint-disable vue/one-component-per-file -- Browser tests use isolated component hosts. */
   ```

### C. 高频避坑清单（写完必查）

1. **清零 `stderr` 中的 `[Vue warn]: Failed to resolve component`**：
   - 运行 `browser` 测试后务必检查终端 `stderr` 输出；
   - 若被测页面或子组件用到了未在 [src/plugins/bkui.ts](../../../src/plugins/bkui.ts) 全局注册的低频 `bkui-vue` 组件，应在**被测源码组件内按需局部导入**（不要为了消告警往全局注册或 `browser-render.ts` 里硬塞兜底）。
2. **避免冷启动 `optimizeDeps` 重载中断**：
   - 若新增的 `*.browser.spec.ts` 引入了此前未被浏览器测试预构建的新三方依赖（例如某些 `@vueuse/*` 或工具子路径），导致首次执行中途触发 Vite 依赖优化重载报错，须同步将该依赖加入 [vitest.config.ts](../../../vitest.config.ts) `browser` project 的 `optimizeDeps.include`。
3. **反 Flaky 与状态隔离**：
   - 统一使用 `await vi.waitFor(() => { ... })` 或条件轮询等待 DOM/异步状态，禁止用固定 `setTimeout` 赌时序；
   - [vitest.config.ts](../../../vitest.config.ts) 已开启 `clearMocks: true` 与 `restoreMocks: true`，但 `localStorage`、`sessionStorage`、手动修改的 `document.cookie` / URL / `vi.hoisted` 队列仍须在 `beforeEach` / `afterEach` 清理。
4. **环境对齐**：
   - `vitest.config.ts` 已同步生产构建的 `__VUE_I18N_LEGACY_API__: false`、`__VUE_I18N_FULL_INSTALL__: false`、`bk-user-display-name` 自定义元素配置及 `vite-tdesign-locale-bridge` 插件，测试中禁止依赖已关闭的 legacy i18n API 或 `te()/$te()`；
   - 本机浏览器解析由 [scripts/browser-executable.mjs](../../../scripts/browser-executable.mjs) 负责（`CHROME_BIN` → Playwright Chromium → 本机 Chrome）。

---

## 3. 编写与验收步骤

1. **先读同类范例**：编写前先看被测模块相邻的 `__tests__/` 或上文提到的代表性 spec，沿用一致的版权头、mock 组织和断言风格。
2. **覆盖关键行为而非实现细节**：至少覆盖主路径、关键边界/错误分支（以及异步竞态、权限/空态或回显一致性等业务不变量）。
3. **聚焦运行并核查告警**：
   ```bash
   # Unit
   pnpm test:unit <spec-path>

   # Browser（核对 stderr 无 Vue warn / 未捕获异常）
   pnpm test:browser <browser-spec-path>
   ```
4. **通过静态类型与代码规范门禁**：
   ```bash
   pnpm type-check
   pnpm lint:ci:oxlint
   pnpm lint:ci
   ```
5. **公共夹具或配置变更加跑全组**：若修改了 `browser-render.ts`、`ag-table/__tests__/helpers.ts`、`vitest.config.ts` 或 `scripts/e2e/`，加跑对应整组（`pnpm test:unit` / `pnpm test:browser` / `pnpm build-only && pnpm test:subpath`）。
