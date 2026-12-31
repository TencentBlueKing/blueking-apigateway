# 编码规范与开发模式

> 本文件归属 `src/dashboard-front/`，面向开发者与 AI Agents，聚焦**本仓特有约定、高频易错差异与工具无法判定的语义规范**。门禁命令见 [AGENTS.md](../AGENTS.md)，目录地图与模块归属见 [architecture.md](./architecture.md)。
>
> 通用排版与大部分静态规则由 [eslint.config.ts](../eslint.config.ts)、[.oxlintrc.json](../.oxlintrc.json)、[stylelint.config.js](../stylelint.config.js) 及 [check-conventions.mjs](../scripts/check-conventions.mjs) 强制执行（提交前跑门禁即可，此处不再重复罗列配置全集）。

---

## 1. TypeScript 与 Vue SFC 约定

### TypeScript

- `interface` **必须**以大写 `I` 开头且紧跟大写字母（如 `IProps`、`IGatewayDetail`，`*.d.ts` 第三方模块增强豁免）；联合、交叉、映射类型及函数签名别名使用 `type`。
- 仅用于类型标注的导入使用 `import type`；全局禁止显式 `any`，优先复用 `src/services/types/` DTO、泛型或 `unknown` 收窄。

### SFC 结构、命名与模板

- 顶级块顺序固定为 **`<template>` → `<script setup lang="ts|tsx">` → `<style lang="scss" scoped>`**，块间空行；全面使用 Composition API + `<script setup>`。
- 目录名使用 `kebab-case`，目录型组件/页面入口统一命名 `Index.vue`，独立业务组件与私有子组件命名使用 `PascalCase`。
- Vue、Vue Router 与 `useI18n` 运行时 API 已通过 `unplugin-auto-import` 自动导入，无需手写 `import`（纯类型仍需 `import type`）。
- 模板组件标签强制 **PascalCase**（自定义元素 `<bk-user-display-name>` 豁免），布尔属性使用简写（如 `clearable`），静态 `class` 与动态 `:class` 分离，单行超过 1 个属性时换行，`:style` 对象键名用 camelCase；禁用 `v-html`（富文本用 `v-bk-xss-html`）、静态行内 `style`、根级 `v-if` 以及模板内 `.filter()`/`.sort()`；外链与新窗口打开见[外部链接与新窗口打开](#外部链接与新窗口打开)。
- 可增删/重排列表禁止用 `index` 作为 `v-for` 的 `:key`；原生 DOM 事件回调显式标注事件类型（如 `event: MouseEvent`）。

### 宏顺序、Props / Emits、模板引用与响应式语义

- **宏顺序**：`defineOptions` → `defineModel` → `defineProps` → `defineEmits` → `defineSlots`，`defineExpose` 置底；业务代码推荐按**逻辑关注点**聚合，并用 `// --- 关注点名称开始 ---` / `// --- 关注点名称结束 ---` 标明边界，复杂流程抽为 Composable。
- **Props**：必须基于类型声明，且使用 **Vue 3.5+ 响应式解构**赋默认值（禁止 `withDefaults`、禁止给必填 prop 赋默认值）；解构后的 prop 传给 `watch()` 或 Composable 时须用 getter 包裹（`watch(() => id, ...)`）。
- **可选 `boolean` prop 三态陷阱**：未声明默认值时 Vue 会将缺省值转为 `false`（即便类型是 `boolean | null`）；如需区分“未设置 / 显式关闭”，须显式声明默认值（如 `flag = undefined` 或 `flag = null`）或改用字面量联合类型。
- **`defineModel` 与 `defineEmits`**：双向绑定优先用 `defineModel<T>()`（修改对象内部字段不会触发 `update`，需整体替换或显式 emit）；`defineEmits` 必须使用类型字面量成员语法（`change: [id: number]`），自定义事件名须 `kebab-case`（豁免 `update:*`）。
- **模板引用**：仅在聚焦、校验、`fetchData()` 等命令式操作时使用，子组件通过 `defineExpose` 仅暴露必要 API。强制使用 `useTemplateRef('refName')`：
  - 泛型组件（如 `AgTable`）必须显式传入实例接口 `useTemplateRef<IAgTableInstance<IRow>>('tableRef')`，禁止 `InstanceType<typeof AgTable>`；
  - `v-for` 列表引用保留 `ref<(HTMLElement | null)[]>([])` 并配 `// eslint-disable-next-line vue/prefer-use-template-ref -- v-for 列表引用保留 ref`。
- **响应式与异步**：原始值或仅整体替换的大数据优先用 `shallowRef`，第三方实例（ECharts、CodeMirror 等）用 `markRaw` 或非响应式变量持有；非模板引用不加 `Ref` 后缀。派生状态优先用 `computed`（排序/反转前先浅拷贝）；异步 `watch` 须通过 `onWatcherCleanup` / `AbortController` 或请求序号防止旧响应覆盖新结果。

### 标准 SFC 骨架

```vue
<template>
  <div class="search-bar flex items-center gap-8px">
    <BkInput
      ref="inputRef"
      v-model="keyword"
      clearable
    />
    <BkButton
      theme="primary"
      @click="handleSubmit"
    >
      {{ t('确定') }}
    </BkButton>
  </div>
</template>

<script setup lang="ts">
interface IProps {
  defaultKeyword?: string
}

const {
  defaultKeyword = '',
} = defineProps<IProps>();

const emit = defineEmits<{
  submit: [keyword: string]
}>();

const { t } = useI18n();

// --- 搜索输入开始 ---
const inputRef = useTemplateRef<{ focus?: () => void }>('inputRef');
const keyword = shallowRef(defaultKeyword);

// 解构的 prop 传入 watch 必须使用 getter
watch(() => defaultKeyword, (nextVal) => {
  keyword.value = nextVal;
});

function handleSubmit() {
  emit('submit', keyword.value.trim());
}

function focusInput() {
  inputRef.value?.focus?.();
}
// --- 搜索输入结束 ---

defineExpose({
  focusInput,
});
</script>

<style lang="scss" scoped>
.search-bar {
  // 语义色优先使用 tokens.scss 提供的 --ag-* 变量
  color: var(--ag-text-primary);
}
</style>
```

---

## 2. 样式与类名规范

- **原子类与设计令牌**：常规间距、字号与 Flex/Grid 布局优先使用 UnoCSS 原子类；全站视觉色、圆角、阴影与字号阶梯统一使用 [tokens.scss](../src/styles/tokens.scss) 的 `var(--ag-*)`（`uno.config.ts` 不维护自定义色板）；跨模块复用样式块使用 [mixins.scss](../src/styles/mixins.scss) 的 `@mixin`，不再新增分散的通用色 SCSS 变量。
- **作用域与写法**：默认写在 `<style lang="scss" scoped>`；确需覆写挂载在 `body` 下的弹层全局样式时，另起 `<style lang="scss">` 并加 `<!-- eslint-disable-next-line vue/enforce-style-attribute -- 原因说明 -->`。scoped 内优先类选择器，克制 `:deep()` 与 `!important`；业务注释统一用 `//`（`/* ... */` 仅用于版权头和 lint 指令）。
- **类名底线与 UnoCSS 避坑**：
  - 自定义类名须 `kebab-case` 或 BEM `__`（Stylelint 强制），禁止无意义流水号（`operate1`）、冗余后缀（`-cls`/`-style`）、冒用第三方前缀（`bk-*`）、拼音/晦涩缩写、口语化命名，以及用 HTML 标签名（`.li`）或纯动词原形（`.describe`）充当容器类名。
  - 状态类统一用 `is-*` / `has-*` 前缀，但**避免拼成 `(is|has|not|hover|focus)-<CSS 伪类>-<UnoCSS 原子类>` 三段式**（如 `is-disabled-hidden`、`has-focus-border`），否则 UnoCSS 会将其误编译为 `:is(...)` / `:has(...)` 变体规则。
- **静态校验豁免**：运行时动态注入的钩子类可用 `<!-- check-classes-ignore -->`（TSX 用 `// check-classes-ignore`）豁免 `pnpm check:classes`；外部运行时消费的变量可用 `// report-tokens-ignore`（或 `/* report-tokens-ignore */`）豁免 `pnpm report:tokens`。

---

## 3. API 服务函数

- **位置与复用**：按 URL 前缀放入 `src/services/source/` 对应模块（目录划分见 [architecture.md](./architecture.md#5-api-服务层-srcservices)），同一后端接口全仓只定义一次（如环境列表统一复用 [stage.ts](../src/services/source/gateway/stage.ts) 的 `getStageList`）。接口出入参类型放 `src/services/types/` 对应模块，领域/视图类型放 `src/types/`。
- **首参与命名**：网关实例接口第一个参数固定为 `gatewayId: number`。命名按语义统一为 `get{X}List`、`get{X}Detail`、`create{X}`、`update{X}`（PUT）、`patch{X}`（PATCH）、`delete{X}`、`batch{Action}{X}`、`export{X}`、`check{X}`，动作子路径按动作语义命名（如 `cancelGatewayApplied`）；禁止 `fetch` 或 `Apigw` 前缀（存量历史命名保持兼容，新增按规范执行）。
- **写法**：统一从 `@/services/http` 引入 `http`，文件顶部用 `const path = '/gateways'` 等常量声明 URL 前缀；使用箭头函数直接返回 `http.xxx<T>()`，不写 `async`/`await`，GET 请求必须通过泛型声明返回类型（ESLint 强制）。
- **查询串与 `http.delete` 陷阱**：常规查询参数传 `params`；`params` 无法表达的检索串（如重复出现的 `include`/`exclude`）使用 `@/services/http` 导出的 `withExtraQuery(url, extraStr)` 追加。**注意 `http.delete` 会把 `params` 放进请求体**，若后端从查询串读取参数，须拼在 URL 上（参考 [permission.ts](../src/services/source/gateway/permission.ts) 的 `deleteApiPermission`）。
- **无副作用**：不修改调用方传入对象，不在接口函数中触发下载。`application/octet-stream` 响应由 [response.ts](../src/services/http/middleware/response.ts) 统一下载；导出类接口按需传入 `{ responseType: 'blob', catchError: true }`。

```typescript
// src/services/source/gateway/xxx.ts
import http from '@/services/http';
import type { ICountAndResults } from '@/services/types/utils';
import type {
  IGatewaysXxxListQuery,
  IXxxInputSLZ,
  IXxxListOutput,
} from '@/services/types/gateway/xxx';

const path = '/gateways';

export const getXxxList = (gatewayId: number, params: IGatewaysXxxListQuery = {}) =>
  http.get<ICountAndResults<IXxxListOutput>>(`${path}/${gatewayId}/xxx/`, params);

export const createXxx = (gatewayId: number, data: IXxxInputSLZ) =>
  http.post<void>(`${path}/${gatewayId}/xxx/`, data);
```

---

## 4. 常用模块与通用约定

- **Pinia Store**：
  - 默认使用 **Option Store**（自带 `$reset()`，参考 [useStage.ts](../src/stores/useStage.ts)）；仅在需要跨 Store `watch` 或维护非响应式 `Map`/在途请求缓存时使用 **Setup Store**（参考 [useGatewayRole.ts](../src/stores/useGatewayRole.ts)、[useTrace.ts](../src/stores/useTrace.ts)）。Setup Store 必须 `return` 全部响应式 state 并按需显式实现 `$reset()`。
  - 跨模块共享 Store 放 `src/stores/useXxx.ts` 并按具体路径直引（禁止建 `index.ts` 桶文件），单模块私有 Store 就近放在模块目录；Store 内调用 `src/services/source/` 封装函数，不手写裸 URL；组件内解构 state/getters 须用 `storeToRefs(store)`；禁止在非 `<script setup>` 模块顶层调用 `useXxx()`。
- **Composable 与 Provide / Inject**：
  - 仅含响应式状态或生命周期的逻辑抽为 `use-*.ts`，纯无状态计算放 `src/utils/`；单模块私有放模块 `hooks/`（如 [use-mcp-permission.ts](../src/views/mcp-server/hooks/use-mcp-permission.ts)、[use-market-query-filter.ts](../src/views/agent/hooks/use-market-query-filter.ts)），被 2 个以上顶层模块复用再上提至 `src/hooks/` 并同步 [architecture.md](./architecture.md#7-组合式函数) 清单。
  - Composable 返回包含 `ref` 的普通对象（禁止直接 `return reactive(...)`），对外只读状态用 `readonly()` 或只读 `computed()` 包装，复用型入参使用 `MaybeRefOrGetter<T>` + `toValue()`/`toRef()`，内部监听器/定时器/请求在 `onUnmounted` / `onScopeDispose` 中清理。
  - **组件级异步请求**：常规请求样板优先使用已自动导入的 `useAgRequest`（实现见 [use-ag-request.ts](../src/hooks/use-ag-request.ts)），适用场景、代码位置及应避开的模块见[组件级异步请求](#组件级异步请求)。
  - 多层级 `provide`/`inject` 必须使用强类型 `InjectionKey<IXxxContext>`，对外暴露 `readonly` 状态与变更方法。
- **路由模块**：在视图目录新建 `routes.ts`（或 `route.ts`），默认导出 `getXxxRoutes(): RouteRecordRaw[]`（参考 [agent/routes.ts](../src/views/agent/routes.ts)），在 [src/router/index.ts](../src/router/index.ts) 注册；页面入口命名为大写 `Index.vue`。
- **静态图片**：统一存放于 `src/images/`（全局复用图置根目录，成组业务专属图按模块归入一级 `kebab-case` 子目录，如 `agent/`、`bk-cli/`、`gateway/`）；文件名强制小写 `kebab-case` 且扩展名小写（由 `pnpm check:conventions` 校验），多语言变体显式使用 `-zh` / `-en`，版本变体用语义后缀（如 `-te` / `-default`）取代数字编号；优先采用 WebP 或精简 SVG，组件内 `import` 变量名统一 `camelCase`。
- **国际化**：中文展示文本直接作为 key，同步维护 [cn.json](../src/locales/cn.json) 与 [en.json](../src/locales/en.json)，详细写法与静态约束见[国际化与静态词条约定](#国际化与静态词条约定)。

### 国际化与静态词条约定

全仓 `t('...')` / `$t('...')` 首参及 `<I18nT keypath="...">` **必须使用静态字符串字面量**，禁止动态拼 key（由 [eslint.config.ts](../eslint.config.ts) 与 `pnpm check:i18n` 双重拦截）；组件内使用自动导入的 `useI18n()`，非组件模块导入 `@/locales` 的 `t`。

- **带运行时变量**：使用 `vue-i18n` 具名插值 `t('确定删除【{name}】该服务？', { name })`，禁止用模板字符串 ``t(`确定删除【${name}】`)`` 拼入 key。
- **条件分支与长文本**：分支拆写为 `cond ? t('A') : t('B')`（不要写 `t(cond ? 'A' : 'B')`）；长文案保持单条完整字面量（`@stylistic/max-len` 已启用 `ignoreStrings: true`，若在 `<template>` 中超行宽可抽为 `computed(() => t('...'))`），不要用 `'...' + '...'` 折行拼接。
- **跨组件透传与枚举查表**：组件 props / 错误消息在调用方或产生源头完成静态 `t('...')`，下游直接渲染、不做二次 `t(prop)`；枚举映射在组件内用 `computed(() => ({ a: t('文案A') }))` 或模块顶层静态 `t('...')`，带动态插值参数或纯工具层（外部注入 `t`）时用 `switch` 或函数映射表 `Record<K, (t) => string>` 返回静态 `t('...')`。
- **模板与构建约束**：`<I18nT>` 须按需局部导入（`import { I18nT } from 'vue-i18n'`，构建期关闭 `LEGACY_API` 与 `FULL_INSTALL`）；`<template>` 静态文本与静态属性禁止硬编码中文（`keypath`、`id` 除外）；禁止调用依赖完整词条字典存在性的 `te()/$te()`（生产构建由 [vite-i18n-cn-trim.mjs](../scripts/vite-i18n-cn-trim.mjs) 裁剪 `cn.json` 纯文本同键条目）。
- **词条包同步**：新增或修改词条须同时更新 `cn.json` 与 `en.json` 并保持相同行号，词条消息语法与中英文 `{placeholder}` 占位符集合须一致（由 `pnpm check:i18n` 校验）。

```typescript
// 推荐：静态字面量 + 具名插值 / 分支拆写 / 映射函数返回静态 t()
const confirmTitle = t('确定删除【{name}】该服务？', { name: row.name });
const statusLabel = isActive ? t('已启用') : t('已停用');

function getMethodLabel(method: 'personal' | 'oauth', translate: (key: string) => string) {
  switch (method) {
    case 'personal':
      return translate('个人令牌');
    case 'oauth':
      return translate('OAuth2 授权');
  }
}

// 避免：动态拼 key、三元包在 t() 内部或下游二次 t(prop)
// t(`确定删除【${row.name}】该服务？`)
// t(isActive ? '已启用' : '已停用')
// t(METHOD_KEY_MAP[method])
```

### 外部链接与新窗口打开

统一通过 `@/utils/safe-open`（[safe-open.ts](../src/utils/safe-open.ts)）处理外链校验与新窗口打开：`isSafeExternalUrl(url?)` 基于 `window.location.origin` 解析并仅放行 `http:`/`https:`（兼容站内相对路径与 `router.resolve(...).href`，非法或空值返回 `false` 不抛错）；`openExternalLink(url?, target = '_blank')` 校验通过后调用 `window.open(url, target, 'noopener,noreferrer')`，未通过时返回 `null`。

- **脚本 / 回调**（文档链接、工单/授权页、`router.resolve(...).href`）：统一调用 `openExternalLink(url, target?)`，勿裸调 `window.open`。
- **`<BkLink target="_blank">`**（BKUI 3.0 未声明 `rel` prop）：保留 `:href` 与 `target="_blank"`，并加 `@click.prevent="openExternalLink(url)"` 接管。
- **原生 `<a target="_blank">`** 与 **Markdown 渲染 `<a>`**：显式补 `rel="noopener noreferrer"`（动态链接先经 `isSafeExternalUrl` 校验或改走 `openExternalLink`；Markdown DOM 后处理参考 [ag-markdown-viewer/Index.vue](../src/components/base/ag-markdown-viewer/Index.vue)）。
- **客户端深链**（如 Cursor 一键安装 `cursor://anysphere.cursor-deeplink/mcp/install`）：走 `isSafeDeepLinkUrl(url)` / `openDeepLink(url)`，通过临时 `<a>` 触发以避免 `window.open` 留下空白标签页；不要将自定义协议加入全局外链白名单。
- **单测断言**：spy `window.open` 校验 `openExternalLink` 时，预期参数为 `(url, target, 'noopener,noreferrer')`。

```vue
<!-- 1. BkLink：保留 href/target，通过 @click.prevent 走 openExternalLink -->
<BkLink
  theme="primary"
  :href="docUrl"
  target="_blank"
  @click.prevent="openExternalLink(docUrl)"
>
  {{ t('产品文档') }}
</BkLink>

<!-- 2. 原生 <a>：显式补 rel="noopener noreferrer" -->
<a
  :href="guideUrl"
  target="_blank"
  rel="noopener noreferrer"
>
  {{ t('使用指引') }}
</a>
```

### 文本溢出提示

单行或多行纯文本截断后的溢出气泡提示统一使用全局指令 `v-overflow-tips`（定义于 [src/directives/overflow-tips/index.ts](../src/directives/overflow-tips/index.ts)，全局类型见 [shims-vue.d.ts](../shims-vue.d.ts)），**不再使用**已移除全局注册的 `<BkOverflowTitle>`、历史未注册的 `v-bk-overflow-tips` 或 `v-bk-ellipsis`，也无需再为动态文案写 `:key` 强制重建节点。

- **工作原理与默认行为**：指令在启用状态下默认自动附加单行截断样式（`overflow: hidden; text-overflow: ellipsis; white-space: nowrap`），仅在 `mouseenter` / `focusin` 时实时测量真实溢出（结合 `scrollWidth/clientWidth`、`Range` 宽度与 `scrollHeight/clientHeight`），全局共享唯一懒挂载 `BkPopover` 单例，按纯文本展示，支持鼠标移入气泡复制文本与 `Escape` 键关闭；禁用（`v-overflow-tips="false"` 或 `{ disabled: true }`）时不注入截断样式。
- **支持入参与修饰符**：
  - 无参 / 布尔开关：`v-overflow-tips`、`v-overflow-tips="enabled"`（`false` 时禁用且不改变元素布局）；
  - 显式纯文本：`v-overflow-tips="item.name"`（元素内含高亮标签或自定义节点时，推荐显式传入原始纯文本）；
  - 对象配置：`{ content, placement, theme, disabled, extCls, maxWidth, delay, hideDelay, multiline, targetSelector, boundary }`；
  - 常用修饰符：`.top` / `.bottom` / `.left` / `.right`、`.light`、`.multiline`。
- **样式分工与边界**：
  - 常规单行场景直接写 `v-overflow-tips` 即可，无需再重复叠写 `class="truncate"`；仅当需要在 `disabled: true` 时仍保持单行省略，才在宿主显式保留 `class="truncate"` 或局部省略样式；
  - 多行截断元素（如 `line-clamp-2` / `-webkit-line-clamp`）会自动跳过单行样式注入，也可显式加 `.multiline` 或 `{ multiline: true }`；
  - 若截断发生在子元素内部（如嵌套组件），可将指令放到内部文本节点，或通过 `targetSelector` 指定待测量子元素；
  - 气泡内需要渲染交互按钮、链接或复杂 VNode 时，改用 `<BkPopover>` 组件。
- **测试约定**：浏览器组件测试通过 `renderWithApp` 自动装配 `@/directives`；使用 `@vue/test-utils` `mount()` 的单元测试如需 stub，请在 `global.directives` 中声明 `'overflow-tips': {}`。

```vue
<!-- 1. 单行默认（指令自动附加单行截断，无需额外写 truncate 或 :key） -->
<div v-overflow-tips>
  {{ title }}
</div>

<!-- 2. 自定义样式类 / 显式纯文本 / 禁用仍保截断 / 多行截断 -->
<div v-overflow-tips="{ extCls: 'break-all' }">
  {{ url }}
</div>
<div v-overflow-tips="item.name">
  <span v-bk-xss-html="renderHighlightedName(item.name)" />
</div>
<div
  v-overflow-tips="tipsEnabled"
  class="truncate"
>
  {{ label }}
</div>
<p
  v-overflow-tips.multiline
  class="line-clamp-2"
>
  {{ description }}
</p>
```

### 组件级异步请求

`useAgRequest`（实现见 [use-ag-request.ts](../src/hooks/use-ag-request.ts)）已在 [vite.config.ts](../vite.config.ts) 与 [vitest.config.ts](../vitest.config.ts) 配置 `AutoImport`，业务组件与业务 Hook 中可直接调用，无需手写 `import`。`service` 同步调用栈内发出的 `GET` 请求会由 [request.ts](../src/services/http/lib/request.ts) 自动挂载当前 `AbortSignal`，在竞态覆写、手动 `cancel()` / `reset()`、门控关闭或组件卸载时中止底层网络连接；写请求（`POST`/`PUT`/`PATCH`/`DELETE`）与文件下载（`GET` + `responseType: 'blob'`）不会自动中断。

- **适用场景**：
  - **常规读取与依赖联动**：自动维护 `data` / `loading` / `error`，通过 `watch` 与 `initialData` 消除手工 `requestSeq` 与 `try/catch/finally` 样板。
  - **弹窗 / 抽屉 / 折叠面板按需加载**：通过 `enabled` 控制何时拉取（关闭时自动中止在途请求），切换目标不希望闪现旧数据时配合 `keepPreviousData: false` 或关闭时调用 `reset()`。
  - **表单与操作防连点提交**：设置 `immediate: false` 与 `concurrency: 'drop'`，在途期间自动忽略重复点击。
  - **远程搜索防抖**：通过 `debounceMs` 合并高频输入并自动丢弃过期响应。
  - **条件串行轮询**：通过 `pollingInterval: (data, error) => number | false` 按结果动态续轮或自动停止，默认切后台标签页暂停、切回恢复、连续失败超限停止（`pollingMaxErrors` 默认 `0`）且卸载自动清理。
- **应避开的模块与场景**：
  - **纯工具层与通用基础组件（ESLint 强制拦截）**：`src/utils/` 与 `src/components/base/`（含 `AgTable`、`AgCodeEditor` 等）禁止显式导入或隐式调用 `useAgRequest`，保持工具纯无状态与基础组件业务解耦。
  - **跨组件共享状态 / 全局缓存**：`useAgRequest` 仅面向单组件作用域，不维护跨组件缓存；网关详情、环境列表、全局配置、权限角色等共享状态仍归 `src/stores/`（Pinia Store）。
  - **`AgTable` 远程分页列表**：表格分页、筛选与排序已由内置 `use-table-data-source.ts` 托管，勿在外部重复包裹 `useAgRequest`。
  - **复杂领域状态机**：自带多会话隔离、共享在途 Promise 去重或复杂多阶段编排的模块（如 `useGatewayRole`、`useStageOverview`、`useResourceDoc`、`useGatewayReleasingStatus` 等）保持独立实现，不强行迁移。
  - **API 服务定义层**：`src/services/source/` 仅声明纯 HTTP 调用函数，不嵌套 Composable。
- **代码组织与防竞态细节**：
  - 在 `<script setup>` 中将 `useAgRequest` 前置到顶部状态声明区（紧跟 `props` / `emits` / `store` 与基础输入 `ref` 之后、业务方法之前），让读者第一时间看清组件核心 `data` / `loading` 来源；较长的 `onSuccess` / `onError` 回调可通过下方 `function` 声明承接。
  - 避免在 `service` 内 `await` 之后直接改写外部响应式状态（过期请求虽不会触发 `onSuccess`，但 `service` 函数体仍会执行完）；应将结果 `return` 交由 `data` 或 `onSuccess` 统一落盘。
  - 仅 `service` 首个 `await` 之前同步发出的 `GET` 请求会自动继承 `AbortSignal`（多步串行 `await` 后的请求仍由请求序号防止过期回写，但不自动中断底层连接）；`service` 内勿直接调用带跨组件“共享在途 Promise 去重”的 Store 方法，以免单组件取消或卸载中止其他消费者共享的请求。
  - `initialData` 若为普通对象或嵌套结构，请统一传入工厂函数（如 `() => ({ list: [], total: 0 })`），避免原地修改污染 `reset()` 后的初始值（仅数组字面量会自动浅复制）。
  - 返回的 `data` 刻意保留为可写 `ShallowRef`（其余派生状态 `loading` / `error` / `polling` / `params` 均为只读），便于业务在 `onError` 中清空或做局部回写；注意后续成功响应或 `reset()` 会覆盖该值。
  - `runAsync` 被 `drop` 忽略、被取代或组件已卸载时返回 `undefined`，与无返回体的成功结果（如 `204`）无法区分，且此时写请求可能已生效。需据此决定能否关闭确认框等后续动作时，先用 `loading` 拦截重复提交，再以是否抛错判断（参考 [EditMember.vue](../src/views/member-management/components/EditMember.vue)），勿写 `Boolean(await runAsync(...))`。
- **错误处理与上报**：hook 内部区分代码错误与接口错误并统一分流上报，业务侧无需再为此手写 `console.error`。
  - **回调抛错**（`onSuccess` / `onError` / `onFinally` / `pollingInterval`）：同步抛错或 `async` 回调返回的被拒绝 Promise 均经浏览器的 `reportError` 单独上报（控制台可见完整堆栈，后续接入前端监控可直接收到），不改变请求结果。`onSuccess` 抛错时 `error` 仍为 `null`、`runAsync` 仍正常返回；`pollingInterval` 抛错时停止轮询。
  - **请求发出前抛错**（`onBefore` / `initialData` 工厂）：请求不会发出，按请求失败处理并经 `reportError` 上报。
  - **`service` 内的代码错误**（如数据转换时的 `TypeError`）：按请求失败处理，无论是否提供 `onError` 或由 `runAsync` 捕获，均经 `reportError` 上报。
  - **接口错误**：提供 `onError` 或由 `runAsync` / `refreshAsync` 抛给调用方自行处理时不再额外记录；未提供 `onError` 且经 `run` / `refresh` / 自动触发吞掉拒绝时，通过 `console.error` 输出错误来源与原始错误（不触发全局 `error` / `pageerror` 事件，避免误伤预期 4xx/5xx 流程与 BDD 守卫）。设置了 `catchError: true` 的接口没有全局提示，须在 `onError` 中给出用户反馈。
  - **不上报**：请求取消（含 `RequestError('CANCEL')` 与 `DOMException('AbortError')`）、被取代或组件卸载后的错误。
  - 用例模拟接口失败时使用 [RequestError](../src/services/http/lib/request-error.ts) 或后端错误体 `{ error: { code, message } }`，普通 `Error` 会被识别为代码错误。

```typescript
// 1. 依赖联动读取（前置在顶部状态区，自动防竞态与卸载清理）
const { data: members, loading, refreshAsync } = useAgRequest(
  () => getGatewayMemberList(apigwId.value),
  {
    initialData: () => [] as IMember[],
    watch: apigwId,
  },
);

// 2. 防连点表单提交
const { loading: submitting, run: submitForm } = useAgRequest(
  (payload: IFormPayload) => updateItem(apigwId.value, payload),
  {
    immediate: false,
    concurrency: 'drop',
    onSuccess: () => {
      isShow.value = false;
      emit('done');
    },
  },
);
```

---

## 5. 提交规范

使用 Conventional Commits（配置见 [.commitlintrc.cjs](../.commitlintrc.cjs)），格式为 `<type>(<scope>): <subject>`。

- 允许的 `type`：`feat`、`fix`、`perf`、`style`、`docs`、`test`、`refactor`、`build`、`ci`、`chore`、`revert`、`wip`、`workflow`、`types`。
- 示例：`feat(resource): 新增资源批量导入功能`、`fix(permission): 修复权限列表分页异常`。
- 安装本地 git hooks 后，`simple-git-hooks`（见 [package.json](../package.json)）会在 `commit-msg` 校验提交信息，并在 `pre-commit` 执行 lint、静态约定脚本与 `type-check`。

---

## 延伸参考

- 涉及后端公钥加密提交表单字段时，遵循 [frontend-encrypt.md](./frontend-encrypt.md) 的协议、字节上限校验与接入规范。
- 修改特定领域模块时，核对对应局部指南：[stage-management](../src/views/stage-management/AGENTS.md)、[resource-management](../src/views/resource-management/AGENTS.md)、[mcp-server](../src/views/mcp-server/AGENTS.md)（含 Skill 模块）、[plugin-manage](../src/components/plugin/plugin-manage/README.md)。
- 搭建标准业务页（列表/仪表盘/详情/向导）时，直接参考 [bkui-builder](../.agents/skills/bkui-builder/SKILL.md) 内的完整页面模板。
