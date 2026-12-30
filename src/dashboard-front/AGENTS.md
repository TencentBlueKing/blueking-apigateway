# 网关管理前端

## 开发与验证

从 `src/dashboard-front/` 执行命令。优先用 [package.json](package.json) 指定的 pnpm。
安装或调整依赖前查[依赖管理](docs/dependencies.md)。CI 和镜像构建使用 `pnpm-lock.yaml`，
依赖变更还须同步 `package-lock.json`，两份锁文件一起提交。

- `pnpm dev` 启动开发服务器。多租户用 `pnpm dev:tenant`，本地专用配置可放 `.env.tenant.local`。
- `pnpm test:ag-table` 可单跑表格浏览器回归；`pnpm test:subpath` 可对 `dist/` 运行生产构建产物子路径部署端到端基线测试（需先执行 `pnpm build-only`）。Chromium 选择见[测试配置](docs/architecture.md#11-自动化测试配置)。
- `pnpm stylelint` 检查 Vue、SCSS 和 CSS。CI 使用 `pnpm stylelint:ci`，不允许警告。
- 提交遵循 [Conventional Commits](docs/coding-style.md#5-提交规范)。本地钩子是否执行取决于安装情况。

[前端 CI](../../.github/workflows/dashboard-front.yml) 检查双锁，并运行以下门禁。
`pnpm build-only` 只打包，`pnpm build` 同时做类型检查和打包。

```bash
pnpm type-check
pnpm lint:ci
pnpm lint:ci:oxlint
pnpm stylelint:ci
pnpm check:i18n
pnpm check:conventions
pnpm check:classes
pnpm test:unit
pnpm test:browser
pnpm build-only
pnpm check:chunks
pnpm test:subpath
```

CI 还运行 `pnpm report:tokens`，仅提示样式变量问题。组件复用情况可用 `pnpm report:components` 查看。

## 容易遗漏的行为

- 接口复用 `src/services/source/`，请求和响应类型见 `src/services/types/`。私有组件和 Hook 就近放置，跨模块共享再提取。
- [时间范围查询](docs/architecture.md#10-时间与日期)按接口约定传 Unix 整数秒。同轮查询、分页和导出共用解析结果，不做 ±1 秒补偿。
- 可选布尔属性缺省时可能变成 `false`，需区分未设置和显式关闭时保留第三种状态。可重排列表使用稳定业务键。
- 切换筛选或路由后，旧响应不得覆盖新数据。卸载时清理轮询和订阅。常规组件级异步样板（数据读取、防竞态、`watch`/`enabled` 联动、防抖、防连点提交、条件串行轮询）优先复用已自动导入的 `useAgRequest`（[使用场景与禁用边界](docs/coding-style.md#组件级异步请求)），避开 `src/utils/`、`src/components/base/`、Pinia Store、`AgTable` 远程分页及 `useGatewayRole` / `useStageOverview` 等复杂状态机。
- 人员选择用 `user-selector` 适配租户模式。富文本用 `v-bk-xss-html`。图表通过 `@/utils/echarts` 的 `createChart` 按需引入。
- [文本溢出提示](docs/coding-style.md#文本溢出提示)统一使用全局指令 `v-overflow-tips`（默认自带单行省略并在 hover/focus 时按需测量，多行搭配 `line-clamp-*` 或 `.multiline`，完整配置项与样式分工见该小节），不再使用 `<BkOverflowTitle>`、`v-bk-overflow-tips` 或 `v-bk-ellipsis`；仅气泡内需渲染交互元素或富节点时使用 `<BkPopover>`。
- [新窗口打开链接](docs/coding-style.md#外部链接与新窗口打开)统一通过 `@/utils/safe-open` 的 `openExternalLink` 打开，勿直接调用 `window.open`；原生 `<a target="_blank">` 补 `rel="noopener noreferrer"`，`<BkLink target="_blank">` 用 `@click.prevent="openExternalLink(...)"` 接管。
- [前端字段加密](docs/frontend-encrypt.md)统一通过 `@/utils/frontend-encrypt` 的 `buildEncryptedFieldValue` 与 `getUtf8ByteLength` 处理（读取 `useEnv().env.FRONTEND_ENCRYPT`，兼容 HTTP/HTTPS，按 UTF-8 字节数校验 190 字节上限，开启状态下缺公钥或加密失败须阻断提交，不得静默回退明文）。
- [国际化文案](docs/coding-style.md#国际化与静态词条约定)必须使用静态字面量 key（禁止动态拼 key、模板硬编码中文与 `te()/$te()`，`<I18nT>` 按需导入），同步维护 `src/locales/cn.json` 与 `en.json` 并保持同行号。图标生成物 `src/assets/bk_icon_font` 默认不手改。

## 按任务查阅

- [架构与模块](docs/architecture.md)、[编码示例](docs/coding-style.md)、[前端字段加密](docs/frontend-encrypt.md)、[Skill 管理与市场](docs/architecture.md#skill-管理与市场)
- [AgTable](src/components/base/ag-table/README.md)、[插件管理](src/components/plugin/plugin-manage/README.md)
- [设计稿还原](.agents/skills/bkui-builder/SKILL.md)、[BKUI 组件速查](.agents/skills/bkui-cheatsheet/SKILL.md)、[依赖变更与双锁](.agents/skills/frontend-deps-upgrade/SKILL.md)、[合入前自查](.agents/skills/frontend-review-checklist/SKILL.md)、[Vitest 测试编写](.agents/skills/frontend-vitest-authoring/SKILL.md)
