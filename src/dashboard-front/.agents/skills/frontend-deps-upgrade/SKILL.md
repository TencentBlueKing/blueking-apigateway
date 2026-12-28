---
name: frontend-deps-upgrade
description: 蓝鲸 API 网关前端（src/dashboard-front/）安装、升级、降级或替换 npm/pnpm 依赖，调整 overrides/resolutions，以及维护双锁文件（pnpm-lock.yaml 与 package-lock.json）的标准操作流程。每当用户要求新增依赖、升级包版本、解决依赖版本冲突、固定传递依赖版本、排查锁文件不同步，或修改 src/dashboard-front/package.json 依赖项时务必触发。不要用于普通业务代码开发、纯 Lint 修复，或后端 Python/Go 依赖变更。
---

# 前端依赖变更与双锁同步

面向 `src/dashboard-front/` 的依赖治理 SOP，聚焦暂缓升级黑名单核查、构建桥接影响评估、双锁同步与分级回归验证。所有命令默认在 `src/dashboard-front/` 目录执行。

权威参考文档（勿在本文件重复抄写清单，执行前直接查阅）：

- [依赖管理与暂缓升级清单](../../../docs/dependencies.md)
- [前端 AGENTS.md](../../../AGENTS.md)
- [前端 CI 门禁](../../../../../.github/workflows/dashboard-front.yml)

---

## 执行流程

### 1. 变更前核查暂缓清单与环境基线

1. 读取 [dependencies.md](../../../docs/dependencies.md)，确认目标包不在“暂缓升级或替换的依赖”清单中（例如 `tdesign-vue-next`、`@blueking/bk-user-selector`、`@blueking/login-userinfo`、`vue-tsc`、`@blueking/date-picker`、`bkui-vue` 等各有明确阻塞原因）。
2. 若任务明确要求尝试解禁暂缓依赖，先定位清单中记录的对应适配文件或回归用例，确认上游前置条件已解决后再操作，不可静默强升。
3. 检查 [package.json](../../../package.json) 的 `packageManager`、`engines.node` 及 [dependencies.md](../../../docs/dependencies.md#3-浏览器兼容性基线)，确保新依赖版本与 Node 24 及浏览器基线（Chrome 111+ / Edge 111+ / Safari 16.2+ / Firefox 113+）兼容。

### 2. 使用 pnpm 执行依赖变更

CI 与 Docker 镜像构建以 `pnpm-lock.yaml` 为准（`pnpm install --frozen-lockfile`），优先使用 `packageManager` 指定的 pnpm：

```bash
pnpm add <pkg>
pnpm add -D <pkg>
pnpm up <pkg>
pnpm remove <pkg>
```

- 如需强制固定传递依赖版本（如修复已知风险版本），同步维护 `package.json` 中的 `overrides` 与 `resolutions` 两个字段，保证 npm 与 pnpm 解析口径一致。
- 新增运行时依赖时评估首屏体积影响：低频大体积库使用动态 `import()` 按需加载，避免直接进入 `main.ts` 或顶部导航首屏 chunk（详见 [architecture.md](../../../docs/architecture.md#12-运行时与性能注意事项)）。

### 3. 核查本仓专属桥接插件与测试预构建

命中以下任意一类依赖时，必须同步核查对应联动点：

| 变更涉及的依赖 | 必查联动文件与事项 |
| --- | --- |
| `@blueking/tdesign-ui` / `tdesign-vue-next` | 检查 [use-tdesign-table-adapter.ts](../../../src/components/base/ag-table/use-tdesign-table-adapter.ts) 筛选交互与 [vite-tdesign-locale-bridge.mjs](../../../scripts/vite-tdesign-locale-bridge.mjs) 国际化桥接是否仍需保留或更新 |
| `bkui-vue` | 检查 [src/plugins/bkui.ts](../../../src/plugins/bkui.ts) 按需注册与 [vite-bkui-collapse-icons.mjs](../../../scripts/vite-bkui-collapse-icons.mjs) 图标裁剪契约 |
| `vue-i18n` | 检查 [vite-i18n-cn-trim.mjs](../../../scripts/vite-i18n-cn-trim.mjs) 与 `vitest.config.ts` / `vite.config.ts` 的特性裁剪标志 |
| `echarts` | 检查 [src/utils/echarts.ts](../../../src/utils/echarts.ts) 按需注册与主题/轴标签兼容 |
| 浏览器组件测试会加载的新依赖 | 若在 `*.browser.spec.ts` 中高频使用，同步补充到 [vitest.config.ts](../../../vitest.config.ts) `browser.optimizeDeps.include`，避免测试冷启动中途触发依赖重载中断 |

### 4. 同步双 Lockfile（CI 硬门禁）

本仓允许开发者本地备用 npm，但 CI 会强制校验 `package-lock.json` 与 `package.json` 同步（因 `bkui-vue` 与 `highlight.js` peer 冲突需加 `--force`）。每次依赖变动后执行：

```bash
npm install --package-lock-only --ignore-scripts --force
```

执行后检查 `git status --short` 与 `git diff --stat`，确认 `package.json`、`pnpm-lock.yaml`、`package-lock.json` 同步更新，且没有因包管理器版本差异产生无关大面积抖动。

### 5. 分级验证闭环

按改动影响面执行验证（全部在 `src/dashboard-front/` 下运行）：

1. **所有依赖变更必跑**：
   ```bash
   pnpm type-check
   pnpm test:unit
   pnpm build-only
   pnpm check:chunks
   ```
2. **涉及 UI 组件库、表格、构建/Vite 插件、路由、i18n、CodeMirror 或测试框架时追加**：
   ```bash
   pnpm test:ag-table
   pnpm test:browser
   pnpm test:subpath
   ```
3. **涉及 ESLint / Oxlint / Stylelint / TypeScript 插件时追加**：
   ```bash
   pnpm lint:ci
   pnpm lint:ci:oxlint
   pnpm stylelint:ci
   pnpm check:i18n
   pnpm check:conventions
   pnpm check:classes
   ```
4. **涉及暂缓清单解禁或新增暂缓原因**：同步更新 [dependencies.md](../../../docs/dependencies.md)，记录实测现象与验证命令。

---

## 交付检查与汇报格式

完成依赖变更后，向用户简明汇报以下 4 项：

1. **依赖变更摘要**：新增 / 升级 / 移除的包名及版本变化，是否调整 `overrides` / `resolutions`。
2. **暂缓清单与桥接核查**：是否命中已知暂缓依赖，是否更新 [dependencies.md](../../../docs/dependencies.md) 或构建桥接脚本。
3. **双锁同步状态**：确认 `pnpm-lock.yaml` 与 `package-lock.json` 均已更新且可随改动一起提交。
4. **验证结果**：逐项列出已通过的命令、未执行的检查及原因（如有环境限制）。
