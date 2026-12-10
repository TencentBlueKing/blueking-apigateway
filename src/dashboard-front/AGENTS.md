# AGENTS.md

蓝鲸 API 网关管理前端（`src/dashboard-front/`）—— 基于 Vue 3.5 (Composition API) + TypeScript 5.9 + Vite 8.3 (Rolldown) + Pinia 4.1 + Vue Router 5.5 + vue-i18n 11.4 + bkui-vue 3.0 + tdesign-vue-next 1.18 + UnoCSS + Vitest 5.1 的单页应用。

## 按需参考文档

开始对应任务前按需查阅以下文档（所有命令默认在 `src/dashboard-front/` 目录执行）：

| 文档 | 何时查阅 |
| --- | --- |
| [编码规范与开发模式](docs/coding-style.md) | 编写/重构 `.vue`、`.ts`、API 服务、Pinia Store、Composable、路由、国际化与提交代码前（含完整示例与避坑说明） |
| [架构与模块参考](docs/architecture.md) | 查找目录归属、路由守卫、Store/Hooks/Types 清单、HTTP 封装、时间日期规范、测试配置与性能注意事项 |
| [依赖管理与暂缓升级清单](docs/dependencies.md) | 安装、升级或替换 `package.json` 依赖前（含暂缓升级原因与验证方式） |
| [AgTable 指南](src/components/base/ag-table/README.md) | 新增或改造表格页面前 |
| [插件管理指南](src/components/plugin/plugin-manage/README.md) | 修改插件展示与管理模块前 |
| 视图局部指南 | 涉及对应模块时阅读：`src/views/stage-management/AGENTS.md`、`src/views/resource-management/AGENTS.md`、`src/views/mcp-server/AGENTS.md` |

## Skills

内置 Skills 位于 `./.agents/skills/`；**涉及下表对应场景时，无论当前工具是否自动注册 `.agents/skills/`，均须先读取对应 `./.agents/skills/<ID>/SKILL.md` 再执行**：

| ID | 名称 | 场景 |
| --- | --- | --- |
| `bkui-builder` | 设计稿还原专家 | UI 开发与页面搭建 |
| `bkui-cheatsheet` | BKUI 组件速查 | BKUI 3.0 属性与避坑 |
| `i18n-maintainer` | 国际化词条同步 | 校验并同步中英文词条包 |

可选外部参考：[vuejs-ai/skills](https://github.com/vuejs-ai/skills)（推荐按需选用 Composition API 相关技能，无需 `vue-options-api-best-practices`）。**若外部技能与本仓约定冲突，一律以本仓 `AGENTS.md`、`docs/coding-style.md` 及 ESLint/Oxlint 配置为准。**

## 常用命令与门禁

优先使用 **`pnpm`**（版本见 `package.json` 的 `packageManager`）；CI 与 Dockerfile 均以 `pnpm-lock.yaml` 为准。改动依赖后须同步执行 `npm install --package-lock-only --force` 并提交两份 lockfile（详情见 [docs/dependencies.md](docs/dependencies.md)）。

```bash
pnpm dev                # 开发服务器（端口 8888，SSL）
pnpm dev:tenant         # 多租户模式开发（需 .env.local.tenant）
pnpm build-only         # 仅打包构建（跳过类型检查）
pnpm type-check         # vue-tsc --build（CI 与 pre-commit 必过门禁）
pnpm test:unit          # 单元测试（happy-dom，另提供 test:unit:watch / test:unit:coverage）
pnpm test:browser       # 浏览器组件测试（真实无头 Chromium，另提供 test:browser:watch）
pnpm test:ag-table      # AgTable 浏览器回归用例
pnpm lint:ci            # eslint . --max-warnings 0（CI 门禁；本地修复用 pnpm lint:eslint）
pnpm lint:ci:oxlint     # oxlint 检查（含 typescript/unicorn/oxc/vue/import、no-explicit-any、consistent-type-imports 与 import/no-cycle）
pnpm stylelint          # SCSS/CSS 全量检查（CI 用 pnpm stylelint:ci，本地修复用 pnpm stylelint:fix）
pnpm check:i18n         # 校验 src/locales/cn.json 与 en.json 同步/行号一致及源码静态 t()/$t() key 存在性
pnpm check:conventions  # 校验目录/命名/禁桶文件、路径别名同步、模块顶层 Store 调用及 API 重复定义/gatewayId 首参
pnpm check:classes      # 校验模板与 TSX 中不存在无样式/DOM/测试引用的死 class 声明
pnpm report:components  # 统计 src/components/ 跨模块复用度（非阻断架构巡检，加 --strict 可作严格检查）
pnpm report:tokens      # 巡检 CSS/SCSS 死变量与无回退值的未定义 var() 引用（默认非阻断提示，加 --strict 可作严格检查）
pnpm preview            # 预览生产构建
```

Pre-commit 钩子会自动对暂存文件执行 `oxlint`、`eslint --fix`、`stylelint`（`*.vue` 串行），并运行 `check:i18n`、`check:conventions`、`check:classes`、`report:tokens`（仅提示不阻断）与 `type-check`；提交信息须符合 Conventional Commits（由 commitlint 校验）。

## 核心编码规范与约束

机械格式、部分语法/导入边界与目录/词条/类名一致性已由 **ESLint 10 + Oxlint + Stylelint + `check:i18n` / `check:conventions` / `check:classes`** 自动门禁兜底（另提供非阻断巡检 `report:tokens` 与 `report:components`）；以下重点保留**高频避坑点与工具无法完全覆盖的语义约束**（完整细则与模板见 [docs/coding-style.md](docs/coding-style.md)）：

### TypeScript

- **`interface` 必须以大写 `I` 开头且紧跟大写字母**（如 `IProps`、`IGatewayDetail`，由 ESLint 强制，`*.d.ts` 第三方模块增强豁免）。
- 联合类型、交叉类型、映射类型或函数签名别名使用 `type`；纯类型导入使用 `import type`（Oxlint 强制）。
- **禁止显式 `any`**（由 Oxlint `typescript/no-explicit-any` 强制），优先复用 `src/services/types/` DTO、泛型或 `unknown` 收窄。

### Vue 3 SFC 与响应式

- **块顺序与语法**：统一 **`<template>` → `<script setup lang="ts">`（含 JSX 用 `tsx`）→ `<style lang="scss" scoped>`**；禁止 Options API。目录型组件/页面入口命名为 `Index.vue`（目录 kebab-case），独立与私有子组件用 PascalCase。
- **自动导入**：Vue、Vue Router 与 `useI18n` 运行时 API 由 `unplugin-auto-import` 自动导入，无需手写导入（纯类型仍需 `import type`）。
- **宏顺序与逻辑组织**：`defineOptions` → `defineModel` → `defineProps` → `defineEmits` → `defineSlots` → 业务代码（**推荐按逻辑关注点聚合**，复杂独立流程抽 Composable）→ `defineExpose` 置底。
- **Props / Model / Emits**：
  - Props 必须基于类型声明并强制使用 **Vue 3.5+ 响应式解构**设默认值（**禁止 `withDefaults`**，不为必填 prop 设默认值）。
  - **解构出的 prop 传入 `watch()` 或 Composable 必须用 getter 包裹**（`watch(() => id, ...)`），直接传入会丢失响应性。
  - **可选 `boolean` prop 避坑**：未声明默认值时父组件未传会被 Vue 转为 `false`（含 `boolean | null`）；需区分“未设置 / 显式关闭”时须显式声明默认值（`= undefined` / `= null`）或改用字面量联合类型。
  - 双向绑定优先 `defineModel<T>()`（修改对象内部字段不会自动触发 `update`，需整体替换或显式 emit）。
  - Emits 必须使用类型字面量成员语法（`change: [id: number]`），自定义事件名须 `kebab-case`（豁免 `update:*`）。
- **响应式选型**：原始值与仅整体替换的大数据用 `shallowRef`；需深层响应的对象/数组用 `ref`；表单等原位修改对象用 `reactive`（**禁止直接解构**，`const { ... } = reactive(...)` 由 ESLint 强制拦截，`watch` 单属性须用 getter）；第三方实例（ECharts、Monaco）用 `markRaw`。非模板引用不加 `Ref` 后缀。`provide`/`inject` 须使用强类型 `InjectionKey`（禁字符串字面量 key，ESLint 强制）。
- **计算属性与异步监听**：派生状态一律用 `computed`（禁止 `watch` 同步赋值派生 `ref`，排序/反转前先浅拷贝 `[...list.value]`）；异步 `watch` 必须用 Vue 3.5+ `onWatcherCleanup`（或 `onCleanup`）取消旧请求/丢弃过期结果。
- **模板引用**：强制使用 `useTemplateRef('refName')`；**泛型组件（如 `AgTable`）显式传实例接口** `useTemplateRef<IAgTableInstance<IRow>>('tableRef')`，禁止 `InstanceType<typeof GenericComp>`（`AgTable` 已由 ESLint 强制拦截）；`v-for` 列表引用保留 `ref` 并注释豁免；访问须用可选链 `?.`。
- **模板与安全**：组件标签 PascalCase 且无内容自闭合；指令与布尔属性用简写；静/动态 `class` 分离；`:style` 对象键名须用 camelCase（CSS 变量 `--xxx` 除外，ESLint 强制）；模板内禁止直接 `.filter()`/`.sort()`（ESLint 强制）；`v-for` 必须配稳定 `:key`（可增删/重排列表禁用 `index`）；**禁止同元素混用 `v-if` 与 `v-for`**（Vue 3 中 `v-if` 优先级更高）；禁止根元素 `v-if`；**禁止直接 `v-html` 及 TSX/`h()`/动态 `.innerHTML`**（ESLint 强制），须使用安全文本子节点或 `v-bk-xss-html`。
- **样式**：UnoCSS 专注间距、字号与 Flex/Grid 布局原子类（`uno.config.ts` 保持零自定义色板）；`<style>` 与 `.scss` 统一复用 `src/styles/tokens.scss` 定义的 `--ag-*` 语义变量（公共卡片与细滚动条复用 `src/styles/mixins.scss`），避免重复手写蓝鲸基准色、卡片阴影、圆角与顶栏/通知栏高度，避免保留未使用的 CSS/SCSS 变量或无回退值的未定义 `var(--*)` 引用（由 `report:tokens` 在提交与 CI 中非阻断提示）；禁止静态行内 `style`；覆盖挂载在 `body` 的弹层全局样式时另起 `<style lang="scss">` 并注释豁免；scoped CSS 优先类选择器，克制 `:deep()` 与 `!important`。

## 架构边界与关键约束

- **路径别名**：`@` → `./src`（同步配置于 `vite.config.ts`、`vitest.config.ts` 与 `tsconfig.app.json`），`bkui-lib` → `bkui-vue/lib`（配置于 `vite.config.ts` 与 `vitest.config.ts`），均由 `check:conventions` 校验同步。
- **组件放置与复用**：`src/components/` 只放被 2 个及以上模块复用的组件（可用 `pnpm report:components` 定期巡检；单模块私有放模块 `components/`，仅 `App.vue` 使用放 `src/layout/app-header/`）；`ag-` 前缀仅限 `base/`（`check:conventions` 强制），`base/` 禁止直引 Store/业务接口/路由（ESLint 强制）；全局已注册 `AgIcon`、`AgIconButton`、`AgCopyButton`；人员选择常规场景优先复用 `user-selector`（禁止业务层直引内部 `staff-selector`，ESLint 强制；确需独立定制选择器时可直接引入 `@blueking/bk-user-selector`）；`AgTable`（含开启 `show-settings` 必传 `cache-identifier` 或显式关闭持久化）与 `trace-view` 外部只引各自入口（ESLint 强制）。
- **Composable 与工具函数**：`src/hooks/` 仅放含响应式状态或生命周期的 Composable（返回含 `ref` 的普通对象，禁止直接 `return reactive(...)`，ESLint 强制；清理内部副作用），**只在单个模块内使用的 Composable 放该模块 `hooks/`**（如 `src/views/mcp-server/hooks/`、`src/views/agent/hooks/`，跨 2 个以上模块复用才上提到 `src/hooks/`）；**纯无状态函数必须放 `src/utils/`**（禁止运行时导入/调用 Vue 响应式、生命周期、路由、Store 或接口请求，ESLint 强制）；`hooks/`、`utils/`、`stores/` 均禁止桶文件（`check:conventions` 强制）。
- **Pinia Store**：默认 **Option Store**，复杂场景允许 Setup Store（必须 `return` 全部响应式 state，需重置时显式实现 `$reset()`）；组件内解构 state/getters 必须用 `storeToRefs(store)`；禁止在非 `<script setup>` 模块顶层调用 `useXxx()`（`check:conventions` 强制）。
- **API 与类型分工**：同一后端接口只在 `src/services/source/` 定义一次（重复接口与网关实例首参 `gatewayId: number` 由 `check:conventions` 强制；`views/` 与 `stores/` 禁止直引 `http`/`axios`，`services/source/` 禁 `async`/缺泛型 `http.get`/`fetch*`/`*Apigw*`，均由 ESLint 强制），接口出入参 DTO 放 `src/services/types/`，跨页领域/视图类型放 `src/types/`。
- **循环依赖**：全仓模块禁止循环依赖（由 Oxlint `import/no-cycle` 强制）。
- **时间与日期**：后端一律使用 Unix **整数秒**，前端不做 ±1 秒补偿；统一使用 `@/utils/time-range`、`useDatePicker`、`resolveDatePickerRange`，勿用 `new Date(文本)`、后端 `time_range` 或 `@blueking/date-picker` 的 `formatText`（非测试代码均由 ESLint 强制禁止；细节见 [docs/architecture.md](docs/architecture.md#10-时间与日期)）。
- **UI、性能与忽略项**：
  - 优先使用 `bkui-vue`，高级表格使用 `AgTable`（业务代码禁止直引 `@blueking/tdesign-ui`/`tdesign-vue-next`，ESLint 强制）；`<bk-user-display-name>` 为自定义元素。
  - ECharts 必须通过 `@/utils/echarts` 的 `createChart` 按需引入（运行时根导入由 ESLint 禁止）。
  - 保护首屏体积：低频大组件/大库按需动态 `import()`（`monaco-editor`/`mavon-editor` 运行时导入仅限对应基础编辑器组件，ESLint 强制）；首屏立即可见的 `AgIcon` 优先字体模式。
  - 国际化文案同步维护 `src/locales/cn.json` 与 `en.json` 且保持行号一致，源码静态 `t()`/`$t()` 词条须存在于语言包（`check:i18n` 强制）。
  - 勿分析或修改 `src/assets/bk_icon_font`。
