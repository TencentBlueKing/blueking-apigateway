---
name: frontend-review-checklist
description: 蓝鲸 API 网关前端（src/dashboard-front/）代码合入前专项自查、PR Code Review 与 CI 门禁闭环检查。重点覆盖通用 Linter 难以拦截的本仓语义规范（外链与新窗口安全、前端字段加密、时间区间语义、多租户适配、异步竞态与内存清理、可选布尔三态、按需加载与首屏体积、脚本硬编码中文与 API/Store/样式约定）以及全量门禁执行。每当用户要求审查前端改动、提 PR 前自检、做前端代码评审、排查改动是否符合前端规范，或跑完合入前检查时务必触发。不要用于纯后端评审或从零搭建页面/还原设计稿（改用 bkui-builder）。
---

# 前端合入前专项自查与评审

面向 `src/dashboard-front/` 的语义评审与门禁闭环 SOP。

职责分工：

- 通用语法、排版、命名、桶文件、死类及词条包结构校验交给 ESLint / Oxlint / Stylelint / `scripts/check-*.mjs`；
- 页面布局与设计稿还原核对参考 [bkui-builder](../bkui-builder/SKILL.md)；
- 本 Skill 专注**静态工具抓不全的本仓业务语义、安全合规、运行时隐患与完整 CI 收口**。

---

## 执行流程

### 1. 识别本次评审范围

先确定待审查的改动文件集合（当前工作区变更或相对基线分支的 diff），不要脱离实际改动泛泛而谈：

```bash
git status --short
git diff --name-only
```

若改动涉及 `src/views/mcp-server/`、`src/views/resource-management/`、`src/views/stage-management/` 或 `src/components/plugin/plugin-manage/`，同步查阅对应目录下的 `AGENTS.md` 或 `README.md` 核对模块专属约束。

### 2. 分维度逐项语义核查

按实际改动命中的文件类型，逐项核查以下高风险点：

#### A. 安全与敏感字段处理

1. **外链与新窗口打开**（[coding-style.md](../../../docs/coding-style.md#外部链接与新窗口打开)）：
   - 脚本/回调统一调用 `@/utils/safe-open` 的 `openExternalLink(url, target?)`，无裸调 `window.open`；
   - `<BkLink target="_blank">` 已保留 `:href` / `target="_blank"` 并通过 `@click.prevent="openExternalLink(...)"` 接管；
   - 原生 `<a target="_blank">` 与 Markdown 渲染 `<a>` 已补充 `rel="noopener noreferrer"`，动态 URL 经过 `isSafeExternalUrl` 校验。
2. **富文本渲染**：禁用 `v-html`，富文本内容统一使用 `v-bk-xss-html`。
3. **前端字段加密**（改动密码、密钥、Token 等凭据提交表单时必查，详见 [frontend-encrypt.md](../../../docs/frontend-encrypt.md)）：
   - 表单响应式 `v-model` 保持纯 `string`，提交 DTO 使用 `@/services/types/utils` 的 `string | IEncryptedFieldValue`；
   - 表单校验使用 `getUtf8ByteLength(value)` 对比 `getMaxPlaintextBytes(publicKey)`（禁止用 `value.length` 校验字符数）；
   - 提交前浅拷贝外层 payload 再加密替换目标字段，禁止原地改写表单状态，且有取消/卸载代际保护；
   - `FRONTEND_ENCRYPT.enabled` 为 `true` 时，缺公钥、公钥无效、明文超长或加密异常必须捕获 `FrontendEncryptError` 并**阻断提交**，严禁静默回退明文；
   - 公钥配置异常或后端返回 `400 INVALID_ARGUMENT` 时触发并复用在途 `envStore.fetchEnv()` 刷新。

#### B. Vue 3.5、响应式与异步健壮性

1. **解构 Props 与三态布尔**：
   - 使用 Vue 3.5 响应式解构 `defineProps<IProps>()`，禁止 `withDefaults`；解构后的 prop 传入 `watch()` / Composable 时已用 getter 包裹（`watch(() => id, ...)`）；
   - 需要区分“未设置”和“显式关闭”的可选 `boolean` prop 已显式声明默认第三态（如 `= undefined` / `= null`），避免 Vue 默认回落为 `false`。
2. **异步竞态与资源释放**：
   - 切换筛选、分页、Tab 或路由触发的异步请求，已通过 `onWatcherCleanup` / `AbortController` / 请求序号防止旧响应晚到后覆盖新数据；
   - 轮询定时器、事件监听、观察器及 ECharts / CodeMirror 实例均在 `onUnmounted` 或 `onScopeDispose` 中清理，同一数据不重复启动多个定时器。
3. **模板与状态性能**：
   - 可增删或重排的 `v-for` 列表使用稳定业务键作为 `:key`，禁止使用 `index`；
   - ECharts、CodeMirror 等第三方实例使用 `markRaw` 或非响应式变量持有，大列表/原始值优先 `shallowRef`；
   - 模板内不使用 `.filter()` / `.sort()` 或直接原地修改响应式数组。

#### C. 时间范围、多租户与接口契约

1. **时间与日期**（[architecture.md](../../../docs/architecture.md#10-时间与日期)）：
   - `time_start` / `time_end` 统一传 Unix 整数秒，不做 ±1 秒补偿；
   - 相对时间（如 `now-10m`）在每轮查询开始时按客户端时钟解析一次，同一轮子请求、分页和导出复用同一结果；
   - 通过 `@/utils/time-range`、`useDatePicker`（查询前 `applySelectedRange()`）或 `resolveDatePickerRange` 转换，不使用 `new Date(文本)` 或展示文本反推。
2. **多租户与人员选择**：人员选择器统一用 `<UserSelector>`，用户展示名称使用 `<bk-user-display-name>`，不在业务页硬编码绕过租户适配。
3. **API 服务与 Store**（[coding-style.md](../../../docs/coding-style.md#3-api-服务函数)）：
   - 接口定义复用 `src/services/source/`，DTO 放 `src/services/types/`；网关实例接口首参固定 `gatewayId: number`；
   - 特别留意 `http.delete` 会将 `params` 放进请求体，若后端按 Query 读取必须拼在 URL 上；
   - 接口函数无副作用（不改入参对象、不内嵌下载逻辑）；Store 仅在需要跨 Store `watch` 或非响应式缓存时用 Setup Store 且补齐 `$reset()`；组件解构 Store 状态用 `storeToRefs`。

#### D. 样式、国际化与首屏体积

1. **国际化**（[coding-style.md](../../../docs/coding-style.md#国际化与静态词条约定)）：
   - 全仓 `t()` / `$t()` / `<I18nT keypath="...">` 使用静态字符串字面量，禁止 `te()` / `$te()`，`<I18nT>` 按需局部导入；
   - **重点排查 `<script>` / `.ts` 中的硬编码中文**（如 `Message` 提示、表单校验 `message`、枚举文案；ESLint 仅拦截 `<template>` 静态中文）；
   - 新增词条前先在 `cn.json` 检索是否已有可复用文案，修改 `cn.json` / `en.json` 时只做局部成对编辑以保持同行号并防止误改动。
2. **样式与 UnoCSS**：语义色优先 `var(--ag-*)`；状态类名避开 `(is|has|not|hover|focus)-<CSS 伪类>-<UnoCSS 原子类>` 三段式组合，避免被 UnoCSS 误编译为变体规则。
3. **按需加载与包体积**（[architecture.md](../../../docs/architecture.md#12-运行时与性能注意事项)）：
   - 低频重型 `bkui-vue` 组件（如 `Table`、`DatePicker`、`CodeDiff`、`TagInput`、`Upload`、`Transfer` 等）在页面具名局部导入，禁止全量导入 `bkui-vue` 或 `bkui-vue/dist/*`；
   - 新增 `<BkCollapse header-icon="...">` 或 `<BkCollapsePanel icon="...">` 时，确认图标在 [vite-bkui-collapse-icons.mjs](../../../scripts/vite-bkui-collapse-icons.mjs) 白名单中；
   - 图表统一通过 `@/utils/echarts` 的 `createChart` 创建，禁止 `import * as echarts from 'echarts'`；
   - 改动依赖时确认 `pnpm-lock.yaml` 与 `package-lock.json` 同步（转交 `frontend-deps-upgrade`）。

### 3. 运行门禁闭环

所有命令在 `src/dashboard-front/` 下执行。不要声称“已通过”，必须实际执行并检查真实输出：

- **常规提交前快速检查**（聚焦改动 + 静态门禁）：
  ```bash
  pnpm type-check
  pnpm lint:ci:oxlint
  pnpm lint:ci
  pnpm stylelint:ci
  pnpm check:i18n
  pnpm check:conventions
  pnpm check:classes
  pnpm report:tokens
  ```
  同时运行受影响模块的单元测试与浏览器测试（如 `pnpm test:unit <path>`、`pnpm test:browser <path>`）。

- **合入前全量 CI 门禁**（与 [.github/workflows/dashboard-front.yml](../../../../../.github/workflows/dashboard-front.yml) 对齐）：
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

---

## 审查报告输出模板

向用户输出评审结果时，统一按以下结构组织（每条发现注明具体文件路径、行号、风险原因与修改建议）：

```markdown
## 前端专项自查报告

### 阻断项（Must Fix）
- [文件路径:行号] 问题描述 → 影响与修复方式

### 建议项（Should Fix）
- [文件路径:行号] 问题描述 → 改进建议

### 门禁验证结果
- 已通过：<命令列表>
- 未运行/跳过：<命令及原因>
```
