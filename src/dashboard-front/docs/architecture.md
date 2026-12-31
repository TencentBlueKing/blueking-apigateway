# 架构与模块参考

> 本文件归属 `src/dashboard-front/`，提供目录地图、路由、Store、API、组件、Hooks、类型系统、时间与日期处理、测试配置及运行时专项约束的详细参考。核心入口见 [AGENTS.md](../AGENTS.md)。

---

## 1. 目录结构

```text
src/dashboard-front/
├── bin/                        # 构建脚本（nginx 配置、Docker 入口脚本）
├── docs/                       # 前端工程参考文档（编码规范、架构地图、依赖约束、字段加密）
├── public/                     # 静态资源
├── src/
│   ├── App.vue                 # 根布局（BkNavigation 导航、菜单、用户信息）
│   ├── main.ts                 # 应用入口（安装 Pinia、Router、bkui-vue、i18n、指令）
│   ├── components/             # 跨模块复用的自定义组件
│   │   ├── base/               # 与业务无关的基础组件（常用 ag- 前缀）
│   │   ├── user/               # 人员选择与成员编辑
│   │   ├── ai/                 # AI 助手入口与对话侧栏
│   │   ├── release/            # 生成资源版本、发布、发布事件与版本对比
│   │   ├── resource-protocol/  # 跨模块共享的请求/响应协议组件与类型（资源管理/环境详情/MCP）
│   │   ├── mcp/                # MCP Server 卡片、接入配置、调用链
│   │   └── plugin/             # 插件管理（plugin-manage）与插件表单（plugin-form）
│   ├── constants/              # 常量定义（插件示例、HTTP 头等）
│   ├── directives/             # 自定义指令（bkTooltips、overflowTips）
│   ├── enums/                  # TypeScript 枚举
│   ├── hooks/                  # 共享组合式函数
│   ├── images/                 # Logo 和图片资源
│   ├── layout/                 # 布局与头部组件（my-gateway、platform-tools、docs、agent、personal-workbench、app-header）
│   ├── locales/                # 国际化翻译（cn.json、en.json）
│   ├── router/                 # 路由定义与权限守卫
│   ├── services/
│   │   ├── http/               # Axios 封装（CSRF、中间件、错误处理）
│   │   ├── source/             # API 接口函数，按作用域分目录（见「API 服务层」）
│   │   └── types/              # 按业务模块组织的接口查询、请求体和响应类型
│   ├── stores/                 # 10 个跨模块共享 Pinia Store（按路径直引，无桶文件）
│   ├── styles/                 # 全局 SCSS 样式
│   ├── types/                  # 领域类型与视图类型（见「类型系统」）
│   ├── utils/                  # 纯工具函数（无响应式状态）
│   └── views/                  # 17 个功能视图模块
├── .env                        # 环境变量模板
├── .env.local                  # 本地开发环境覆盖
├── eslint.config.ts            # ESLint 10 扁平化配置
├── stylelint.config.js         # SCSS/CSS 检查
├── tsconfig.json               # TypeScript 配置入口
├── tsconfig.vitest.json        # 单元测试 TypeScript 配置
├── uno.config.ts               # UnoCSS 配置
├── vite.config.ts              # Vite 配置
├── vitest.config.ts            # Vitest 单元测试配置
├── Dockerfile                  # 多阶段构建（Node 24 + pnpm → Nginx）
└── package.json                # 依赖与脚本
```

---

## 2. 入口、路径别名与自动导入

### 入口与引导

- **`main.ts`** — 创建 Vue 应用，安装 Pinia、Vue Router、`bkui-vue` 按需注册插件（[src/plugins/bkui.ts](../src/plugins/bkui.ts)，仅全局注册 25 个高频基础组件及 `v-bkloading` 指令，不引入全量 `dist/style.css`）、vue-i18n、自定义指令（[src/directives/index.ts](../src/directives/index.ts)，全局注册 `v-bk-tooltips`、`v-overflow-tips`，另由插件注册 `v-bk-xss-html`），注册全局组件 `AgIcon`、`AgIconButton`、`AgCopyButton`，并向 `AgTable` 注入上下文（`AG_TABLE_CONTEXT_KEY`）以及通过 `registerHttpEnvProvider` 向 `services/http` 注入 `useEnv` 读取器（避免 HTTP 层与 `useEnv` 形成循环依赖）。
- **`App.vue`** — 根布局，使用 `BkNavigation`（上下导航），包含顶部菜单、语言切换、帮助菜单、用户信息（头部组件位于 `src/layout/app-header/`）。路由变化时获取环境配置和用户信息，通过 Feature Flag 控制菜单显隐。

### 路径别名

| 别名 | 实际路径 | 配置位置 |
| --- | --- | --- |
| `@` | `./src` | `vite.config.ts`、`vitest.config.ts`、`tsconfig.app.json`（由 `check:conventions` 校验同步） |
| `bkui-lib` | `bkui-vue/lib` | `vite.config.ts`、`vitest.config.ts`（运行时别名，由 `check:conventions` 校验同步） |

### 自动导入

通过 `unplugin-auto-import` 插件，以下 API **无需手动导入**即可直接使用（类型声明自动生成于 `src/types/auto-imports.d.ts`）：

- **Vue**：`ref`、`shallowRef`、`reactive`、`computed`、`watch`、`watchEffect`、`onMounted`、`onUnmounted`、`nextTick`、`useTemplateRef`、`onWatcherCleanup` 等
- **Vue Router**：`useRouter`、`useRoute`
- **vue-i18n**：`useI18n`

---

## 3. 路由 (`src/router/index.ts`)

[路由入口](../src/router/index.ts)挂载各模块导出的路由。网关详情以 `/:id` 为前缀，
子路径见对应视图的 `route.ts` 或 `routes.ts`。例如[资源管理](../src/views/resource-management/route.ts)
的配置页是 `/:id/resource/setting`，不要从视图目录名推导 URL。

- 路由使用 `createWebHistory(window.BK_SITE_PATH)` 模式，支持自定义基础路径。
- `src/router/feature-flag-guard.ts` 按路由 `meta.featureFlags` 控制访问，开关关闭时按 `meta.featureFlagFallback` 降级：未声明降级目标时网关内路由回到 `GatewayNotFound`（保留左侧菜单），网关外路由回到 MCP 市场。
- Agent 相关页面统一在 `/agent` 下（`/agent/mcp-market`、`/agent/skill-market`、`/agent/bk-cli`），顶层 `/mcp-market`、`/mcp-market-details/:id`、`/bk-cli` 只是兼容后端下发链接与旧书签的重定向，必须注册在 `/:id` 之前。

### Skill 管理与市场

路由参数名是 `skillId`，两端都传完整的 `skill_id`（网关侧 `g_{网关名}_{name}`，市场侧还展示使用中的内置 `p_{name}` Skill）。
修改[共享详情](../src/views/agent/components/MarketDetail.vue)时验证两侧。

- [网关管理](../src/views/mcp-server/route.ts)要求 `ENABLE_SKILL` 和 `mcp-skill`，仅网关管理员可用。
  [管理接口](../src/services/source/gateway/skill.ts)只接受本网关的 `g_` ID，管理下载包包含 `declaration.yaml`。
- [市场](../src/views/agent/routes.ts)按 `ENABLE_SKILL` 和回退路由控制，不要求网关管理权限。
  [市场接口](../src/services/source/skill.ts)只读，展示使用中的网关和内置 Skill。市场包和免登录包都不含 `declaration.yaml`。
- [安装区](../src/views/agent/components/SkillGetGuide.vue)与[市场弹窗](../src/views/agent/components/SkillInstallDialog.vue)共用安装说明。
  通用安装只有一步：用 `public_download_url` 生成提示词并提供复制/下载按钮；bk-cli 只有默认安装线上版本的一条命令。
  地址为空时隐藏提示词和命令；当前没有独立 npx 命令 UI。
- 共享详情用 `selectedVersion` 标识当前查看的版本，展示历史版本提示并提供「回到线上版本」。复制提示词和 bk-cli
  始终指向线上版本，下载 ZIP 跟随当前查看的版本。文件加载时清空并展示占位，迟到的旧响应不得结束最新请求的加载态。
- 删除前先归档。归档后仍能从管理页登录下载，但需恢复后才能修改或切换版本。`download_url` 需登录，
  `public_download_url` 免登录且归档时为 null。

[上传与更新](../src/views/mcp-server/skill/components/UploadSlider.vue)都要求 ZIP，由后端 `-/check/` 预检通过后展示只读信息并允许提交。
新建时向网关 Skill 列表地址发送 `POST`，更新时向 `{skill_id}/versions/` 发送 `POST`。
侧栏不提供可编辑表单：仅预检通过时用 `package` 解析出的 ID、名称、英文名、描述、发布版本和标签以只读表格展示；
预检有 `errors` 时按数量展示「{count} 项待修正」及详细错误原因并禁止提交，不展示解析信息；`warnings` 按后端返回的条数提示「{count} 项注意事项」，
两者同时存在时文件卡片按 danger 在前、warning 在后的顺序展示「{count} 项待修正」和「{count} 项注意事项」两个标签；既无 `errors` 也无 `warnings` 且解析出内容时展示 success 的「校验通过」标签；上传失败时展示后端返回的详细错误信息；
只有压缩包或 YAML 解析失败时 `package` 为空，展示可关闭的解析失败原因列表并禁止提交。
更新态额外展示变更前（来自 `show(skill)`）与变更后（来自上传包）的逐字段比对，
版本号也参与比对，因此不依赖不含版本的 `basic_info_diffs`。

- 换包直接重新上传，每次选择文件都作废在途预检；文件卡片默认展示状态，hover 时替换为删除图标，
  关闭时按 `initData` 快照比对 `fileName` 提示未提交的文件。
- 版本号来自上传包，前端不再手填或用正则预判格式；收到 409 `CONFLICT` 时用 `error.data`
  弹覆盖确认，确认后带 `overwrite: true` 重提。版本表格自实现三段比较，改动需与 `semver` 工具保持一致。

---

## 4. 状态管理 (`src/stores/`)

基于 Pinia，`src/stores/` 仅存放跨模块共享的全局 Store，调用方按具体模块路径直引（`@/stores/useXxx`，不维护 `stores/index.ts` 桶文件）；仅服务单一模块的私有 Store 放在所属业务/组件目录下（如 `views/resource-management/settings/use-resource-setting.ts`、`views/resource-management/versions/use-resource-version.ts`、`views/online-debugging/use-online-debugging.ts`、`components/user/staff-selector/use-staff.ts`）：

| Store | 说明 |
| --- | --- |
| `useGateway` | 当前网关数据（**核心 Store**，大多数视图依赖） |
| `useGatewayRoleStore` | 当前用户在网关中的角色与缓存（`useGatewayRole.ts`，Setup Store） |
| `useEnv` | 环境配置（`BK_DASHBOARD_URL`、站点路径、`FRONTEND_ENCRYPT` 前端加密配置等） |
| `usePlatformConfig` | 平台级配置（标题、品牌、页脚等） |
| `useUserInfo` | 当前用户和租户信息 |
| `useFeatureFlag` | 功能开关 |
| `useStage` | 环境/阶段状态 |
| `usePermission` | 网关与 MCP 权限待审批计数 |
| `usePersonalWorkbench` | 个人工作台待办计数与当前选项卡状态 |
| `useTrace` | MCP 调用链与瀑布图状态（Setup Store） |

---

## 5. API 服务层 (`src/services/`)

### HTTP 封装 (`http/index.ts` & `http/lib/request.ts`)

```typescript
// 导出方法：get, post, put, patch, delete, download
// 每次调用创建 Request 实例，经过 Axios 中间件处理
http.get<T>(url, params?, payload?): Promise<T>
```

- **CSRF 与请求配置透传**：自动从 Cookie 注入 CSRF Token；`payload` 继承 `AxiosRequestConfig`，支持按需透传 `headers`、`responseType`、`signal`（`AbortController` 取消请求，响应拦截器静默转换为 `RequestError('CANCEL', ...)`）等配置。
- **错误处理**：`payload.permission` 控制策略（`page` 页面级 | `dialog` 弹窗 | `catch` 调用方捕获）。
- **文件下载**：后端返回 `application/octet-stream` 时，响应拦截器自动下载文件，此时 `http` 的返回值为 `undefined`；导出类接口需传 `responseType: 'blob'`，通常配合 `catchError: true` 由调用方处理错误（错误响应体为 Blob）。

### 接口模块 (`services/source/`)

按接口作用域分目录，`gateway/` 下的文件大体按后端 `apis/web/<module>` 划分（下划线改为短横线）：

```text
services/source/
├── platform/            # 平台级接口：account（用户信息）、setting（功能开关、环境变量）、version-log、
│                        #   toolbox（工具箱按请求 ID 查询日志，无需网关权限）
├── external/            # 第三方系统（URL 来自环境变量）：bk-user（用户管理）、chat（拉群、发消息）
├── me/                  # 当前用户：application（可管理的应用）、workbench（个人工作台）
├── gateway/             # /gateways/ 及 /gateways/:id/*
│   ├── gateway.ts       # 网关 CRUD、状态、名称校验、操作指引、发布状态
│   ├── member.ts        # 成员管理、当前用户在网关中的角色
│   ├── label.ts         # 标签
│   ├── stage.ts         # 环境、环境变量、环境后端
│   ├── backend.ts       # 后端服务
│   ├── resource.ts      # 资源 CRUD、导入导出、路径冲突、后端地址校验
│   ├── resource-doc.ts  # 资源文档、文档导入导出
│   ├── resource-version.ts
│   ├── release.ts       # 发布、发布历史、已发布资源及 schema
│   ├── programmable.ts  # 可编程网关部署
│   ├── plugin.ts / permission.ts / sdk.ts / monitor.ts / audit.ts / ai.ts
│   ├── api-test.ts      # 在线调试
│   ├── access-log.ts    # 流水日志（含导出）
│   ├── metrics.ts       # 仪表盘指标、统计报表
│   └── mcp-server/      # server（MCP Server 本体）、permission（应用权限）、log（日志与调用链）、metrics
├── docs/                # /docs/*：gateway（网关文档、网关 SDK 文档）、esb（组件文档）
└── mcp-marketplace.ts   # /mcp-marketplace/*
```

新增接口的写法与命名规范见 [coding-style.md](./coding-style.md#3-api-服务函数)。

---

## 6. 组件体系 (`src/components/`)

- **`base/`**：与业务无关的基础组件（常用 `ag-` 前缀但不强制；`ag-` 前缀仅限 `base/` 使用），不调用业务接口。包括 `ag-icon`、`ag-icon-button`、`ag-copy-button`、`ag-table`、`ag-table-empty`、`ag-sideslider`、`ag-dropdown`、`ag-code-editor`（CodeMirror 6）、`ag-markdown-editor`（基于 `markdown-it` 的轻量双栏编辑器，懒加载）、`ag-markdown-viewer`、`ag-expandable-text`、`ag-status-dot`、`ag-overflow-tags`。
- **`base/ag-table/`**：
  - `use-table-data-source.ts` 统一管理静态数据、本地分页和远程请求；`selection/use-row-selection.ts` 与 `selection/row-selection-column.tsx` 管理行选择；`settings/use-table-settings.ts` 与 `settings/table-preferences.ts` 管理列偏好并兼容旧版行高；`use-table-layout.ts` 根据真实 DOM 剩余高度或外部固定 `maxHeight` 动态计算内容区最大高度并估算首屏条数（传 `:auto-height="false"` 或 `max-height="none"` 可关闭）。
  - `AgTable` 采用 `<script setup generic="TRow extends TableRowData = TableRowData">`，对外统一从 `@/components/base/ag-table` 导入组件与泛型类型（`ITableColumn<TRow>`、`TableRow<TRow>`、`IAgTableInstance<TRow>`、`defineTableColumns` 及筛选/排序/展开/行事件相关类型）；模板引用统一使用 `useTemplateRef<IAgTableInstance<TRow>>('tableRef')`（不要用 `InstanceType<typeof AgTable>`）。完整 API 见 [AgTable README](../src/components/base/ag-table/README.md)。
  - `AgTable` 不直接依赖路由或 Pinia Store（通知栏高度经 `context.ts` 的 `AG_TABLE_CONTEXT_KEY` 在 `main.ts` 注入）；开启 `show-settings` 时必须显式传入稳定 `cache-identifier`（键格式 `table-settings-<cacheIdentifier>`），或显式声明 `:cache-settings-in-local-storage="false"` 关闭本地持久化（由 ESLint 强制校验）。生产构建经 `vite.config.ts` 注入 `__APP_BUILD_ID__`，启动时通过 `pruneTablePreferences` 清理旧构建残留缓存（开发模式固定 `'dev'`，重启不清空）。
- **`user/`**：`user-selector`（人员选择统一入口，按 `useBkUserWeb` 自动切换 `BkUserSelector` / `staff-selector`，`v-model` 统一为用户名数组并暴露 `focus()`）、`staff-selector`（非 `useBkUserWeb` 人员选择，TSX）、`tenant-user-editor`（多租户成员展示与行内编辑）。常规场景优先复用 `user-selector`（禁止在 `src/components/user/` 外直引内部 `staff-selector`，ESLint 强制）；确需独立定制选择器时可直接引入 `@blueking/bk-user-selector`。
- **`ai/`**：`ai-blueking-button`（「问问 AI」入口）、`ai-chat-slider`（AI 对话侧栏）。
- **`release/`**：`create-resource-version-slider`、`release-stage-slider`、`publish-event-slider`、`version-diff`，由资源管理、环境管理和网关布局共用。
- **`resource-protocol/`**：跨模块共享的请求/响应协议组件与类型（`RequestParams`、`ResponseParams`、`ResourceProtocolSchema` 等），由资源管理、环境详情和 MCP 工具详情共用；模块外部只能从入口 `@/components/resource-protocol` 导入（ESLint 强制）。
- **`mcp/`**：`mcp-server-card`、`mcp-server-toolbar`、`mcp-access-config`、`mcp-access-config-dialog`、`mcp-trace-chain`，以及调用链瀑布图模块 `trace-view`（TSX）。`trace-view` 外部只能引用其入口 `@/components/mcp/trace-view`；瀑布树转换、折叠分组、耗时格式化放在 `@/utils/trace`，默认数据 `DEFAULT_TRACE_DATA` 放在 `@/constants/trace`，类型放在 `@/types/trace`。
- **`plugin/`**：`plugin-manage`（结构见 [plugin-manage README](../src/components/plugin/plugin-manage/README.md)）与 `plugin-form`（15+ 插件专用表单，按插件 code 分目录）。
- **全局组件**（`main.ts` 注册，无需导入）：`AgIcon`、`AgIconButton`、`AgCopyButton`。
- **命名与放置原则**：目录名 kebab-case，入口为 `Index.vue`；私有子组件放该目录 `components/` 下并使用 PascalCase；`ag-` 前缀仅用于 `base/`。`src/components/` 只放被 2 个及以上功能模块复用的组件（可运行 `pnpm report:components` 巡检）；单模块私有组件放模块 `components/` 下，仅 `App.vue` 使用的放 `src/layout/app-header/`。

---

## 7. 组合式函数

> 仅存放含响应式状态或生命周期的 Composable；纯无状态计算函数放 `src/utils/`，新增纯函数勿放此处。
> 放置层级：只在单个模块内使用的 Composable 放该模块的 `hooks/`（如 `src/views/mcp-server/hooks/`、`src/views/agent/hooks/`），单测放同目录 `__tests__/`；被 2 个以上顶层模块复用时再上提到 `src/hooks/` 并补入下表。

### `src/hooks/` 跨模块共享清单

| Hook | 说明 |
| --- | --- |
| `use-ag-request` | 组件级轻量异步请求状态、双向防竞态、watch 联动、防抖与条件串行轮询（`useAgRequest` 已配置自动导入，[使用场景与边界](./coding-style.md#组件级异步请求)） |
| `use-bk-user-display-name` | 多租户用户名显示配置 |
| `use-date-picker` | 列表日期范围选择 |
| `use-gateway-display-name-check` | 网关展示名查重 |
| `use-gateway-role` | 当前网关角色与操作权限 |
| `use-mcp-batch-copy-config` | MCP 批量复制配置 |
| `use-mcp-config-divide-ratio` | MCP 配置分栏自适应宽度比例 |
| `use-navigation-layout` | 左侧导航布局菜单折叠与跳转 |
| `use-sidebar` | 抽屉/侧边栏变更检测状态 |

---

## 8. 类型系统

类型按用途分三处存放：

| 位置 | 内容 |
| --- | --- |
| `services/source/**` | API 服务函数，引用对应业务模块的 DTO |
| `services/types/**` | 按业务模块组织的接口出入参类型（如 `gateway/stage.ts` 中的 `IGatewaysStagesListQuery`、`IStageListOutput`） |
| `src/types/` | 领域类型与视图类型，供多个页面、组件、Store 复用 |

DTO 文件路径与对应的 `services/source/` 业务模块一致。查询参数、请求体和响应声明放入同一模块，类型名保留 `Query`、`InputSLZ`、`Output` 等用途标识。同一请求结构被多个 HTTP 方法使用时复用同一声明。分页等通用类型见 `services/types/utils.ts`，表单/表格视图状态放 `src/types/`。

`src/types/` 文件清单：

- `common.ts` — 通用类型（`IPagination`、`IDialog`、`ITableMethod`、`ITimeRangeFilter`、`IExportParams` 等）
- `gateway.ts` — 网关（`Gateway`、`IApiGateway` 等）
- `permission.ts` — 权限（含应用权限导出参数 `IPermissionExportParams`）
- `resource.ts` / `resource-version.ts` — 资源、资源版本（`IVersionItem`、`IDiffData`）
- `stage.ts` — 环境（`IStageListItem`）
- `backend.ts` — 后端服务（`IHealthCheck`）
- `programmable.ts` — 可编程网关部署事件（`IEventResponse` 等）
- `access-log.ts` / `audit-log.ts` / `monitor.ts` — 流水日志、操作记录、监控告警
- `metrics.ts` — 指标图表公共结构（`ISeriesItemType`、`IChartSeries`、`IInstantValue`），及网关仪表盘、统计报表类型
- `observability.ts` — MCP Server 可观测：图表数据，以及日志与调用链（`ITraceLog`、`ISpan`、`ITraceDetail` 等）
- `trace.ts` — 调用链瀑布图数据模型（`ISpan`、`ITraceTree`、`ITraceListItem`、`ISpanListItem` 等），由 `useTrace` 与 `components/mcp/trace-view` 共用
- `mcp-server.ts` / `mcp-marketplace.ts` — MCP Server、MCP 市场
- `auto-imports.d.ts` — 由 `unplugin-auto-import` 自动生成

> **同名导出区分**：
> - `metrics.ts` 与 `observability.ts` 都导出 `IStatisticsType`、`IChartDataType`、`IChartDataLoading`，但字段不同：网关仪表盘用前者，MCP Server 可观测用后者。
> - `observability.ts` 与 `trace.ts` 都导出 `ISpan`：前者是接口返回的 span，后者补充了瀑布图所需的层级、折叠、标签等字段。

---

## 9. 国际化与样式系统

### 国际化 (`src/locales/`)

- vue-i18n Composition API 模式，语言文件为 `cn.json`（`zh-cn`，默认）与 `en.json`（`en`），按 Cookie `blueking_language` 仅懒加载当前语言包（模块顶层 `await` + 单次重试 + 失败降级为空字典回退中文源 key）。
- 组件内使用 `const { t } = useI18n()`（已自动导入），非组件模块直接引入 `@/locales` 导出的 `t` 函数；`<I18nT>` 需显式按需 `import { I18nT } from 'vue-i18n'`。
- **构建期优化**：`vite.config.ts`（及 `vitest.config.ts`）显式关闭 `__VUE_I18N_LEGACY_API__` 与 `__VUE_I18N_FULL_INSTALL__`；生产构建由 [vite-i18n-cn-trim.mjs](../scripts/vite-i18n-cn-trim.mjs) 裁剪 `cn.json` 中与 key 完全一致且不含 `{}\\|@` 消息语法的纯文本条目（源码仍完整保留并与 `en.json` 逐行对齐，运行时配合 `missingWarn: false` 缺键回退源 key，因此全仓禁止调用依赖词条存在性的 `te()/$te()`）。
- **静态门禁**：`pnpm check:i18n`（[check-i18n.mjs](../scripts/check-i18n.mjs)）校验双语同步/行号、基于 `@intlify/message-compiler` 的消息语法与中英占位符集合一致、以及全量 `t()/$t()/<I18nT>` 静态命中并拦截动态 key；[eslint.config.ts](../eslint.config.ts) 同步拦截 `<template>` 硬编码中文与动态翻译 key（详细写法见 [coding-style.md](./coding-style.md#国际化与静态词条约定)）。

### 样式系统

- **设计令牌与全局 SCSS**：位于 `src/styles/`——`tokens.scss` 在 `:root` 下定义全站 `--ag-*` 语义 CSS 变量（颜色、字体/字号、圆角、阴影、顶栏/通知栏高度与过渡时长），`mixins.scss` 提供跨模块 `@mixin`（`surface-card`、`custom-scrollbar`），其余包含 `base.scss`、`app-doc.scss`、`bkui.scss`、`navigation-layout.scss`。
- **UnoCSS（`presetWind4`）**：原子化 CSS 工具类（如 `flex items-center gap-16px`），专注布局、间距与字号；`uno.config.ts` 不额外维护自定义色板，视觉颜色令牌统一由 `tokens.scss` 的 `--ag-*` 承接。
- **静态样式门禁与巡检**：Stylelint 强制 kebab-case（兼容 BEM `__`）与属性排序；`pnpm check:classes` 拦截死 `class`；`pnpm report:tokens` 以非阻断方式巡检提示死 CSS/SCSS 变量与无回退值的未定义 `var(--*)` 引用（加 `--strict` 可严格阻断）。

---

## 10. 时间与日期

时间范围查询的 `time_start`、`time_end` 使用 Unix 整数秒，各接口的开闭区间、成对规则见 `src/services/types/` 的查询类型注释。前端不做 ±1 秒补偿。响应字段按各自类型处理，例如[发布记录](../src/services/types/gateway/release.ts)的 `created_time` 是字符串。

- **转换与校验**：`@/utils/time-range`。`toTimeRangeSeconds` 把 Date、Dayjs、毫秒数或 `YYYY-MM-DD HH:mm:ss` 文本转为秒级区间，无效时返回 `null`；`toTimeRangeQuery` 把筛选状态转为接口参数（两端成对传或都不传）；`getBucketRange` 由柱状图下标计算框选区间。不要用 `new Date(文本)` 解析，也不要从显示文本反推时间。
- **筛选状态**：时间字段使用 `src/types/common.ts` 的 `ITimeRangeFilter`（秒或空字符串）。
- **bkui 列表日期选择**：`useDatePicker(filter, { presets, defaultPreset })`。快捷项用稳定 ID（`RECENT_DATE_PRESETS` 等）由页面显式声明，不按路由或下标推断；查询前调用 `applySelectedRange()`，快捷项会按当前时间重新计算。
- **`@blueking/date-picker`**（网关仪表盘、统计报表）：选择值可能是 `now-10m` 这类相对表达式，每轮查询用 `src/views/operate-data/utils/date-picker-range` 的 `resolveDatePickerRange` 重新解析；不要使用随显示格式变化的 `formatText`。
- **相对时间**：以客户端时钟在每轮查询开始时解析一次，同一轮的子请求、分页和导出共用这次结果；不要改用后端的 `time_range`（会在每个请求中各自取服务器时间导致同一轮时间不一致）。
- **统计报表**：后端按 UTC 自然日分桶，起点需对齐到 UTC 0 点，且不得早于服务器时间的半年前。
- **轮询**：同一份数据只保留一个定时器，由拥有该页面状态的组件启停，并在卸载时清理。

---

## 11. 自动化测试配置

测试配置位于 `vitest.config.ts`，通过 `projects` 拆分为两层，类型检查均由 `tsconfig.vitest.json` 独立承接；生产构建产物的子路径部署端到端基线测试由 `vitest.subpath.config.ts` 单独承接（类型检查归入 `tsconfig.node.json`）：

- **`unit`**：匹配 `src/**/*.{test,spec}.{ts,tsx}`（排除 `*.browser.*`）与 `scripts/**/*.{test,spec}.{ts,tsx}`（排除 `scripts/e2e/**`），默认在 `happy-dom` 环境下运行，纯 Node 用例可按文件通过 `// @vitest-environment node` 覆盖。
- **`browser`**：匹配 `src/**/*.browser.{test,spec}.{ts,tsx}`，使用 `@vitest/browser-playwright` 在真实无头 Chromium（视口 `1280×920`）中运行，覆盖基础组件与核心业务表单（`AgTable` 回归用例位于 `src/components/base/ag-table/__tests__/*.browser.spec.ts`）。执行 `pnpm test:browser` 或 `pnpm test:ag-table` 时，通过 `scripts/browser-executable.mjs` 优先使用 `CHROME_BIN`，其次使用 Playwright Chromium 或自动回退至本机 Chrome。
- **`subpath`（生产构建产物子路径部署基线）**：通过 `pnpm test:subpath` 运行 `scripts/e2e/subpath-deploy.spec.ts`（需先执行 `pnpm build-only` 生成 `dist/`）。测试通过 `scripts/subpath-deploy-harness.mjs` 模拟 Nginx 子路径挂载与 `bin/entrypoint.sh` 占位符替换契约，离线驱动无头 Chromium 验证根路径（`/`）、带/不带尾斜杠子路径（`/apigw/`、`/apigw`）及多级嵌套子路径（`/bk/apigw/`）下的首屏挂载、静态资源防逃逸、深层路由刷新、代码编辑器异步分包加载、多语言按 Cookie 按需加载与首屏加载链路基线。
- **浏览器测试挂载辅助**：`src/components/__tests__/browser-render.ts` 提供 `renderWithApp`，统一装配 Pinia、与生产一致的按需 `bkuiPlugin`（不引入全量 `bkui-vue/dist/style.css`）、`i18n`、`BkXssFilterDirective`、自定义指令及全局基础组件（`AgIcon`、`AgIconButton`、`AgCopyButton`）。新增或修改浏览器组件测试时，须检查运行输出的 `stderr` 无 `[Vue warn]: Failed to resolve component` 告警：若被测页面或其子组件使用了未在 `src/plugins/bkui.ts` 全局注册的低频 `bkui-vue` 组件，应在组件内按需局部导入（而非补充全局兜底）；若引入了未预构建的新依赖（如 `@vueuse/components`），须同步补充到 `vitest.config.ts` 中 `browser` project 的 `optimizeDeps.include`，避免冷启动中途触发依赖重载中断测试。

---

## 12. 运行时与性能注意事项

1. **bkui-vue 为主 UI 库与按需引入约定**：表单、按钮、弹窗、导航等优先使用 `bkui-vue` 组件；仅在需要高级表格功能时使用 `tdesign-vue-next`（经 `AgTable` 封装）。高频基础组件已在 [src/plugins/bkui.ts](../src/plugins/bkui.ts) 全局注册；低频重型组件（如 `Table`、`DatePicker`、`CodeDiff`、`TagInput`、`SearchSelect`、`Upload`、`Timeline`、`Transfer`、`Steps`、`Container`、`Affix`）必须在使用页具名局部导入（`import { Table as BkTable } from 'bkui-vue'`），禁止全量默认导入 `bkui-vue` 或引入 `bkui-vue/dist/*`。此外，`BkCollapse` 通过 [vite-bkui-collapse-icons.mjs](../scripts/vite-bkui-collapse-icons.mjs) 裁剪内置图标集合，新增 `<BkCollapse header-icon="...">` 或 `<BkCollapsePanel icon="...">` 时须同步确认图标名位于 `BKUI_COLLAPSE_KEEP_ICONS` 白名单中。另外，由于 `@blueking/tdesign-ui`（`0.0.7`）内联打包了私有 `tdesign-vue-next`，`AgTable` 的 `<ConfigProvider>` 国际化配置通过 [vite-tdesign-locale-bridge.mjs](../scripts/vite-tdesign-locale-bridge.mjs) 统一桥接两端注入键（契约由 `buildStart` 与 [vite-tdesign-locale-bridge.spec.ts](../scripts/__tests__/vite-tdesign-locale-bridge.spec.ts) 校验），后续升级 `@blueking/tdesign-ui` 时需核对是否可移除该桥接插件。
2. **自定义元素**：`<bk-user-display-name>` 被配置为自定义元素（非 Vue 组件），不会被 Vue 模板编译器解析。
3. **环境变量**：Vite 构建时变量以 `VITE_` 为前缀；运行时全局变量通过 `window.BK_DASHBOARD_URL` 等方式访问。
4. **Feature Flag**：通过 `useFeatureFlag` Store 管理功能开关，控制菜单和功能的显隐。
5. **ECharts 按需引入**：图表实例通过 `@/utils/echarts` 的 `createChart` 创建，不要 `import * as echarts from 'echarts'`（会打入整包，图表页多约 100 KB gzip）。用到新的图表类型或组件时，需在 `src/utils/echarts.ts` 的 `use()` 中注册。默认使用 v5 主题保持 ECharts 5 样式；ECharts 6 会把轴标签收进画布并压缩绘图区，不需要显示的轴标签要显式设置 `axisLabel: { show: false }`。
6. **首屏体积**：`main.ts` 和顶部导航直接引用的内容都会进首屏；`src/hooks/` 与 `src/utils/` 不再设置桶文件，使用处统一按具体文件路径引入，避免无关模块汇入首屏共享 chunk。只在少数场景用到的大组件或大库（如版本日志 `@blueking/release-note`、统一使用的 `yaml` 解析库）用动态 `import()` 按需加载或按路径引入。iconcool 的 SVG 雪碧图在空闲时异步加载，`AgIcon` 的 `svg` 模式图标会稍晚出现，首屏立即可见的图标优先用字体模式。
7. **图标生成物**：`src/assets/bk_icon_font` 包含静态图标字体与 SVG 雪碧图，默认不手改；排查图标引用或构建问题时可查看。开发与构建期由 [vite-icon-font.mjs](../scripts/vite-icon-font.mjs) 自动重排 `style.css` 中 `apigateway` `@font-face` 的加载顺序（`woff2 -> woff -> truetype`）、注入 `font-display: swap`，并剔除已废弃的 `@font-face` `.svg`/`.eot` 字体引用（不影响 `iconcool.js` SVG 雪碧图，`<AgIcon svg />` 与 `<use>` 图标不受影响）；契约由 [vite-icon-font.spec.ts](../scripts/__tests__/vite-icon-font.spec.ts) 在单测中校验。
8. **外链与新窗口打开**：`@/utils/safe-open`（[safe-open.ts](../src/utils/safe-open.ts)）提供 `isSafeExternalUrl` 与 `openExternalLink` 两个纯工具函数，作为全站新窗口打开链接的统一入口。`isSafeExternalUrl` 基于当前 `window.location.origin` 解析 URL，仅放行 `http:` / `https:` 协议（兼容站内相对路径与 `router.resolve` 生成的 `href`），格式异常或空值返回 `false` 不抛异常；`openExternalLink(url?, target = '_blank')` 校验通过后调用 `window.open(url, target, 'noopener,noreferrer')`，未通过时返回 `null`。脚本内统一用 `openExternalLink` 替代裸 `window.open`，模板 `<a target="_blank">`、`BkLink` 及 Markdown 渲染链接写法详见 [coding-style.md](./coding-style.md#外部链接与新窗口打开)。
9. **前端字段加密**：`@/utils/frontend-encrypt`（[frontend-encrypt.ts](../src/utils/frontend-encrypt.ts)）基于 `useEnv().env.FRONTEND_ENCRYPT` 实现 `RSA-OAEP (SHA-256)` 单块字段加密。安全上下文优先使用原生 `crypto.subtle`，纯 HTTP 非安全上下文自动降级为纯 TypeScript 实现（SPKI DER 解析 + `crypto.getRandomValues` + 动态按需加载 `@noble/hashes/sha2.js` + 原生 `BigInt` 模幂），不进入首屏包。协议约定、接入规范与已接入清单详见 [frontend-encrypt.md](./frontend-encrypt.md)。
