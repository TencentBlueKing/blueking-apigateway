# 依赖管理与暂缓升级清单

> 本文件归属 `src/dashboard-front/`，在进行依赖安装、升级或替换前阅读。核心入口见 [AGENTS.md](../AGENTS.md)。

---

## 1. 包管理器与双 Lockfile 约定

- **优先使用 `pnpm`**（版本见 `package.json` 的 `packageManager`），CI 与 Dockerfile 均以 `pnpm-lock.yaml` 为准执行 `pnpm install --frozen-lockfile`。
- 也可使用 `npm`（需加 `--force`，因 `bkui-vue` 的 peer 依赖与 `highlight.js` 版本冲突），但 `npm` 解析出的依赖树与 `pnpm` 不完全一致，排查构建或运行问题时以 `pnpm` 为准。
- **两份 lockfile 都要提交**：改动依赖后执行 `npm install --package-lock-only --force` 同步 `package-lock.json`，CI 会检查它是否与 `package.json` 同步。

---

## 2. 暂缓升级或替换的依赖

以下依赖暂不升级或替换，升级前需先确认对应原因已解决：

- **`tdesign-vue-next`（保持 1.18）**：项目版本满足 `@blueking/tdesign-ui` 的范围后两者会合并为同一份，合并为 1.20.11 时 `ag-table` 的单选筛选失效（选中不生效、不触发 `filter-change`）。单选确认依赖弹层 DOM 和选中时序，适配集中在 `src/components/base/ag-table/use-tdesign-table-adapter.ts`，升级时运行 `pnpm test:ag-table`。
- **`@blueking/bk-user-selector`（保持 0.1.1）**：0.1.2 起硬依赖 `bkui-vue` 2，会把 `bkui-vue` 2 部分打包进来。
- **`@blueking/login-userinfo`（保持 0.0.13）**：0.0.14 起内嵌整个 `tippy.js`，首屏 chunk 增加约 36 KB。
- **`bkui-vue` 内嵌 DOMPurify**：`bkui-vue` 在 `lib/tag-input`、`lib/timeline` 内嵌了 DOMPurify 3.2.6，`overrides` 改不了产物，需等 `bkui-vue` 升级。
- **`stylelint`（保持 17）与 `@stylistic/stylelint-plugin`（保持 5.x）**：`stylelint-config-standard-scss` 最新的 17.x 只支持 stylelint 17，`@stylistic/stylelint-plugin` 6.x 起要求 stylelint 18。
- **`vue-tsc`（保持 3.2.9）**：3.3.x（验证到 3.3.14）会把模板中的部分属性访问误报为缺少 `.value`。
- **`js-yaml`（保持 4.x）**：5.0 重写了 API，默认 schema 不再支持 `<<` 合并键，空输入会抛错，会改变 Swagger/OpenAPI 导入的解析结果；4.x 仍在维护。
- **`@blueking/date-picker`（保持 2.0.0-beta.48）**：4.x 要求 `bkui-vue` 2，并额外依赖 `vue-tippy`。
- **`mavon-editor`（暂不替换）**：`md-editor-v3` 打开编辑器时需下载约 884 KB（gzip 304 KB），是 `mavon-editor` 的 2 倍多；如需替换，优先考虑基于项目现有 markdown 渲染器的轻量编辑器。

---

## 3. 浏览器兼容性基线

- **最低支持版本**：Chrome 111+ / Edge 111+ / Safari 16.2+ / Firefox 113+（与 Vite 8 默认 `baseline-widely-available` 目标一致，不再兼容 Chrome < 111 的旧内核）。
- **UnoCSS `presetWind4` 依赖说明**：[uno.config.ts](../uno.config.ts) 使用 `presetWind4`（关闭默认 reset 沿用 `@unocss/reset/tailwind-compat.css`，并在 `blocklist` 屏蔽 `collapse` 避免与 `bkui-vue` 内部类冲突）。该预设生成的颜色与透明度原子类会直接使用现代 CSS 特性（`color-mix(in oklab, ...)` 与 `@property`），上述浏览器基线均原生支持。
