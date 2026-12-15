# 编码规范与开发模式

> 本文件归属 `src/dashboard-front/`，承接原 `.agents/rules/ts-style.md`、`vue-code-style.md` 与 `AGENTS.md` 中的详细编码规范及标准开发模板。核心摘要与门禁命令见 [AGENTS.md](../AGENTS.md)。

规范等级说明：【必须】= MUST/REQUIRED，【推荐】= SHOULD，【可选】= MAY。

---

## 1. TypeScript 编码规范

- `interface` 声明的类型**必须**以大写字母 `I` 开头且紧跟大写字母，如 `IProps`、`IEmits`、`IGatewayDetail`、`ITableColumn` 等（由 ESLint `no-restricted-syntax` 强制检查，`*.d.ts` 第三方模块增强豁免）。
- 联合类型、交叉类型、映射类型或函数签名别名使用 `type`（如 `type GatewayRoleStatus = 'idle' | 'loading' | 'ready' | 'error'`）。
- 仅用于类型标注的导入优先使用 `import type`（或内联 `type` 修饰符），由 Oxlint `typescript/consistent-type-imports` 强制检查，避免引入多余的运行时依赖。
- **禁止使用显式 `any`**（由 Oxlint `typescript/no-explicit-any` 全局强制检查），优先复用 `src/services/types/` DTO、泛型或 `unknown` 收窄。

---

## 2. Linter 与格式约定

代码质量由 **ESLint 10 扁平化配置（`eslint.config.ts`）+ Oxlint（`.oxlintrc.json`）+ Stylelint（`stylelint.config.js`）+ 静态约定脚本（`scripts/check-i18n.mjs`、`scripts/check-conventions.mjs`、`scripts/check-dead-classes.mjs`）** 共同强制执行，并辅以非阻断巡检脚本（`scripts/report-style-tokens.mjs`、`scripts/report-component-reuse.mjs`）：

- Oxlint 已启用 `typescript`、`unicorn`、`oxc`、`vue`、`import` 插件，负责 `no-explicit-any`、`consistent-type-imports`、`import/no-cycle`（禁循环依赖）与 Vue 核心 `correctness` 规则（`no-side-effects-in-computed-properties`、`no-lifecycle-after-await`、`no-watch-after-await`、`no-expose-after-await`、`valid-define-props` 等）。
- Stylelint（`stylelint-config-standard-scss` + `stylelint-config-recess-order` + `@stylistic/stylelint-plugin`）负责 SCSS/CSS 属性排序、属性值合法性校验、类名 kebab-case/BEM 约束及纯排版规范（单引号、十六进制色值小写、最多 1 个连续空行、2 空格缩进、禁首行空行与行尾空格、冒号/花括号空格与尾分号）。
- ESLint 在 `defineConfigWithVueTs(...)` 之外末尾挂载 `pluginOxlint.buildFromOxlintConfigFile('./.oxlintrc.json')` 精准去重（避免重复执行或误触 `projectService`），同时通过分层 `no-restricted-imports`、`no-restricted-syntax` 与 `vue/no-restricted-syntax` 守护 ECharts、AgTable（含 `show-settings` 必传 `cache-identifier` 或显式关闭持久化）、TDesign、trace-view、resource-protocol、内部 `staff-selector`、重型编辑器（`monaco-editor`/`mavon-editor`）、`base/` 与 `utils/` 纯函数隔离、`views/stores` 接口封装、`:style` camelCase 键名、`provide`/`inject` 强类型 `InjectionKey`、TSX/`h()`/动态 `.innerHTML` 安全边界、禁直接解构或 Composable 直接返回 `reactive()` 以及禁 `time_range`/`formatText` 等约定；CI 门禁 `pnpm lint:ci` 与 `pnpm stylelint:ci` 均启用 `--max-warnings 0`。注意：Oxlint 接管的规则以 `.oxlintrc.json` 为准，升级 `oxlint` 时需核对 `correctness` 类别是否新增与 ESLint 自定义选项冲突的同名规则。
- 静态脚本 `check:i18n`（含源码静态 `t()`/`$t()` key 存在性校验）、`check:conventions`（含目录/命名/禁桶文件、路径别名同步、非 `<script setup>` 模块顶层 Store 调用及 API 重复定义/`gatewayId: number` 首参校验）与 `check:classes`（校验模板/TSX 中不存在未生效的死 `class` 声明）在本地 pre-commit 与 CI 共同兜底；另提供非阻断巡检命令 `pnpm report:tokens`（巡检 CSS/SCSS 死变量与无回退值的未定义 `var(--*)` 引用，默认仅告警不阻断，传入 `--strict` 可作严格检查，已接入 pre-commit 与 CI 提示）与 `pnpm report:components`（统计 `src/components/` 跨模块复用度）。

### 通用格式规则

| 规则 | 要求 |
| --- | --- |
| 分号 | **必须**（`@stylistic/semi: 'always'`） |
| 引号 | **单引号**（`@stylistic/quotes: 'single'`） |
| 缩进 | **2 空格** |
| 行宽 | **120 字符**（注释、URL、字符串、模板字符串、正则除外） |
| 尾逗号 | **多行时必须**（`@stylistic/comma-dangle: 'always-multiline'`） |
| 导入排序与去重 | 禁止重复导入；成员排序强制（声明排序忽略）；纯类型用 `import type` |
| 对象/数组换行 | 多行对象属性必须换行（`object-property-newline`）；多行花括号首尾强制换行且保持一致（`object-curly-newline: { multiline: true, consistent: true }`）；数组方括号换行保持一致；`curly-newline: 'always'` |

### ESLint 强制的 Vue 规则速查

| 规则 | 要求 |
| --- | --- |
| 块顺序与空行 | **`<template>` → `<script>` → `<style>`**（`vue/block-order`），块间必须空行（`vue/padding-line-between-blocks`） |
| 块语言与作用域 | `<script>` 须为 `ts`/`tsx`，`<style>` 须为 `scss`（`vue/block-lang`）且默认带 `scoped`（`vue/enforce-style-attribute`） |
| 脚本语法 | 必须使用 `<script setup>`（`vue/component-api-style`，禁止 Options API） |
| 宏顺序 | `defineOptions` → `defineModel` → `defineProps` → `defineEmits` → `defineSlots`，`defineExpose` 必须在最后 |
| Props 声明与解构 | 基于类型声明（`type-based`），禁止必填 prop 设默认值，**强制 Vue 3.5+ 响应式解构**（禁止 `withDefaults`） |
| Emits 与事件名 | 类型字面量成员语法（`type-literal`）；自定义事件名须 `kebab-case`（豁免 `update:*`） |
| 模板引用 | 强制使用 Vue 3.5+ `useTemplateRef`（`vue/prefer-use-template-ref`） |
| 响应式与指令 | 无初始值 `ref()` 须标泛型（`vue/require-typed-ref`）；优先 `v-model`、`defineOptions` |
| 模板与安全 | 禁用 `v-html`、静态行内 `style`、无效 `:bind`、根级 `v-if`、模板内 `.filter()`/`.sort()`（`vue/no-restricted-syntax`）；强制全局 PascalCase 组件标签（`registeredComponentsOnly: false`，豁免 `bk-user-display-name`）、单行超过 1 个属性换行（`vue/max-attributes-per-line`）、静态 `class` 分离、布尔属性简写 |
| 未使用检查 | 禁止未使用的 emit / ref / props 属性（`no-unused-emit-declarations`、`no-unused-refs`、`no-unused-properties`） |
| 多词组件名 | 已关闭（兼容 `Index.vue`、`Detail.vue` 等入口组件） |

---

## 3. Vue 3 编码规范

### 基本原则

- 全面拥抱 **Composition API** 与 **`<script setup lang="ts">`**（Vue 3.5+）。
- 保持单一数据源（one source of truth），派生状态优先用 `computed`，副作用集中在 `watch` / `watchEffect` 与事件处理器中。
- 数据流默认遵循 **Props Down / Events Up**，双向绑定优先使用 `defineModel`。
- 含响应式状态或生命周期的逻辑可抽为 Composable，纯计算用普通函数。模块私有逻辑就近维护，跨模块复用时再提取到 `src/hooks/` 或 `src/utils/`。

### 3.1 组件文件结构与命名【必须】

- 单文件组件（SFC）必须使用 `<script setup lang="ts">`，含 JSX 语法时使用 `<script setup lang="tsx">`。
- `<style>` 标签默认带 `scoped` 且 `lang="scss"`（即 `<style lang="scss" scoped>`）。
- 顶级块顺序统一为本仓约定：**`<template>` → `<script>` → `<style>`**。
- 文件命名：
  - 目录型组件/页面入口统一命名为 `Index.vue`（目录名使用 kebab-case）；
  - 独立业务组件与私有子组件文件使用 **PascalCase**（如 `UserProfile.vue`、`CreateSlider.vue`）；
  - 非入口通用组件建议保持多词命名，避免与原生 HTML 标签冲突。
- 自动导入：Vue、Vue Router 与 `useI18n` 的运行时 API 已通过 `unplugin-auto-import` 自动导入，无需手动 `import { ref, computed } from 'vue'`（纯类型仍需 `import type`）。

```vue
<!-- 好的示例: UserProfile.vue -->
<template>
  <div class="user-profile">
    <!-- 模板代码 -->
  </div>
</template>

<script setup lang="ts">
// 逻辑代码（ref / computed / useI18n 等已自动导入）
</script>

<style lang="scss" scoped>
.user-profile {
  // 样式代码
}
</style>
```

### 3.2 响应式数据选型【推荐】

按数据变更方式与体积选择合适的响应式原语，避免无脑深层代理：

| 原语 | 适用场景 | 注意事项 |
| --- | --- | --- |
| `shallowRef` | 原始值（`string`/`number`/`boolean`）、仅整体替换的大数据（如表格 `columns`、长列表、Trace 树）、第三方非响应实例或动态组件 | 仅替换 `.value` 触发更新；嵌套属性变更不响应 |
| `ref` | 需要深层响应且可能整体替换的对象/数组、Composable 返回的响应式状态 | 在 `<script>` 中通过 `.value` 访问 |
| `reactive` | 表单对象等以**原位修改属性为主**、极少整体替换的单状态对象 | **禁止直接解构**（需解构时用 `toRefs()`）；`watch` 单个属性必须传 getter（`watch(() => form.name, ...)`） |
| `markRaw` | 第三方 SDK / 图表 / 编辑器实例（如 ECharts、Monaco），禁止被 Vue Proxy 代理 | 可直接存普通变量或配合 `shallowRef` |

- 普通响应式状态变量名不需要加 `Ref` 匈牙利后缀（模板引用如 `formRef`、`tableRef` 除外）。

```typescript
interface IUser {
  id: number
  name: string
}

// 好的示例
const loading = shallowRef(false);
const user = ref<IUser | null>(null);
const form = reactive({
  name: '',
  description: '',
});

watch(() => form.name, (newName) => {
  // 监听 reactive 单个属性必须使用 getter
  console.log(newName);
});

// 错误示例
const { name } = form; // 直接解构 reactive 会丢失响应性
watch(form.name, () => {}); // 非响应式 source，不会触发监听
const loadingRef = shallowRef(false); // 非模板引用不需要 Ref 后缀
```

### 3.3 Props、`defineModel` 与 Emits 定义【必须】

#### Props

- 必须使用**基于类型的声明**（Type-based Declaration），禁止运行时声明。
- 必须使用 **Vue 3.5+ 响应式 Props 解构**设置默认值，禁止使用 `withDefaults`。
- 常规对象 Props 优先声明为 `interface IProps`（遵循 `I` 前缀约束）；联合/交叉类型可用 `type`。
- 仅对可选属性（`?`）赋默认值，不为必填属性提供默认值。
- **关键避坑**：
  - 将解构出的 prop 传入 `watch()` 或 composable 时，**必须用 getter 包裹**（`watch(() => count, ...)`），直接传 `watch(count, ...)` 会丢失响应性；
  - Vue 对可选 `boolean` prop 做布尔转换：只要运行时类型包含 `Boolean` 且未声明默认值，父组件未传时都会被转为 `false`（即便写成 `boolean | null` 等联合类型也一样）；如需区分“未设置 / 显式关闭”，必须显式声明默认值（如 `flag = undefined`，或 `flag?: boolean | null` 配合 `flag = null`），或改用非布尔的字面量联合类型（如 `'auto' | 'enabled' | 'disabled'`）。

#### 双向绑定（`defineModel`）

- 双向绑定优先使用 `defineModel<T>()`，不再手写 `modelValue` prop + `update:modelValue` emit。
- 修改对象类型 `model` 的内部字段不会自动触发 `update` 事件；需要通知父组件时整体替换或显式 emit。

#### Emits

- 必须使用**类型字面量成员语法**（`eventName: [arg: Type]`），禁止运行时数组声明及旧版调用签名 `(e: 'eventName', arg: Type): void`。
- 简单组件允许内联 `defineEmits<{ ... }>()`；事件较多或需复用时可抽离 `interface IEmits`（同样保持类型字面量成员语法）。

```typescript
interface IProps {
  id: number
  title?: string
  disabled?: boolean
}

const isShow = defineModel<boolean>('isShow', { default: false });

const {
  id,
  title = '',
  disabled = false,
} = defineProps<IProps>();

const emit = defineEmits<{
  change: [id: number]
  update: [value: string]
}>();

// 正确：解构的 prop 传入 watch 必须使用 getter
watch(() => id, (nextId) => {
  emit('change', nextId);
});

// 错误：直接传入解构变量会丢失响应性
// watch(id, (nextId) => { ... });
```

### 3.4 组件引用、模板与 XSS 安全【必须】

- **组件标签与属性**：
  - 模板中使用组件必须使用 **PascalCase**，无内容时使用自闭合标签（如 `<BkButton />`、`<UserProfile :user="user" />`）；
  - 指令使用简写：`:` 代替 `v-bind:`、`@` 代替 `v-on:`、`#` 代替 `v-slot:`；
  - 布尔属性必须使用简写（如 `clearable`、`disabled`，禁止 `:disabled="true"`）；
  - 静态 `class` 与动态 `:class` 分离书写；
  - 超过 1 个属性时每个属性独占一行（`vue/max-attributes-per-line`）。
- **模板保持声明式**：
  - 避免在模板中书写复杂表达式，禁止直接调用 `.filter()` / `.sort()`（由 `vue/no-restricted-syntax` 强制拦截），应提取为 `computed` 或辅助函数；
  - `:style` 对象键名推荐使用 camelCase（如 `{ fontSize: `${size}px` }`）。
- **列表与条件渲染**：
  - `v-for` 必须配稳定的原始值 `:key`（如 `item.id`）；**可增删/重排列表禁止使用数组下标 `index` 作为 `:key`**；
  - **禁止在同一元素上同时使用 `v-if` 和 `v-for`**：在 **Vue 3 中 `v-if` 优先级高于 `v-for`**（与 Vue 2 相反），同元素混用时 `v-if` 无法访问循环变量会直接出错；过滤列表用 `computed`，整表显隐将 `v-if` 放在外层容器或 `<template v-if>`；
  - 按切换频率选择 `v-if` 与 `v-show`：高频切换用 `v-show`，低频或初始渲染开销大用 `v-if`；
  - 禁止在组件根元素使用 `v-if`（`vue/no-root-v-if`）。
- **模板事件处理器**：
  - 仅传静态或循环参数时直接写内联调用（如 `@done="handleDone(item.id)"`），Vue 模板编译器会自动包装并缓存；
  - 需要同时接收事件载荷与额外参数时，使用箭头函数或 `$event`（如 `@change="(val) => handleToggle(row, val)"` 或 `@change="handleToggle(row, $event)"`）；
  - 原生 DOM 事件回调必须显式标注事件类型（如 `event: MouseEvent`、`event: Event`）。
- **XSS 安全**：
  - 禁止对不可信或用户输入的 HTML 直接使用 `v-html`（`vue/no-v-html`），需使用本仓在 `src/main.ts` 注册的 `v-bk-xss-html` 指令（如 `<div v-bk-xss-html="content" />`）或经清洗后再渲染。
- **外部链接与新窗口打开**：
  - 脚本中打开新窗口链接统一使用 `@/utils/safe-open` 的 `openExternalLink(url, target?)`，不要直接调用 `window.open`；
  - 模板中的原生 `<a target="_blank">` 及 Markdown 渲染产出的外链 `<a>` 须附带 `rel="noopener noreferrer"`；
  - `<BkLink target="_blank">` 未声明 `rel` 属性，需配合 `@click.prevent="openExternalLink(url)"` 接管点击；详细说明与示例见 [4.7 外部链接与新窗口打开](#47-外部链接与新窗口打开)。

```vue
<!-- 好的示例 -->
<template>
  <div class="item-list">
    <ul v-if="activeList.length">
      <li
        v-for="item in activeList"
        :key="item.id"
      >
        <BkButton
          theme="primary"
          :disabled="isSubmitting"
          text
          @click="handleSelect(item.id)"
        >
          {{ item.name }}
        </BkButton>
      </li>
    </ul>
  </div>
</template>

<!-- 错误示例 -->
<template>
  <ul>
    <!-- Vue 3 中 v-if 优先级高于 v-for，此时 item 未定义会直接报错 -->
    <li
      v-for="item in list"
      v-if="item.isActive"
      :key="item.id"
    >
      {{ item.name }}
    </li>
  </ul>
</template>
```

### 3.5 计算属性与监听器【必须】

- 派生状态优先用 `computed`，避免通过监听器维护需要手动同步的第二份状态。
- 禁止在 `computed` 中执行副作用（API 请求、修改其他状态、DOM 操作）；对数组排序/反转前先浅拷贝（如 `[...list.value].sort(...)`），避免原地修改源数组。
- 副作用（异步请求、外部订阅、日志等）放在 `watch` / `watchEffect` 或事件处理器中。
- 需要“初始化执行 + 依赖变更重跑”时优先使用 `{ immediate: true }`，避免 `onMounted` 与 `watch` 重复调用。
- 异步监听应防止旧响应覆盖新结果。例如用 `onWatcherCleanup` 或 `onCleanup` 取消旧请求，也可以丢弃过期结果。

```typescript
const query = shallowRef('');
const results = shallowRef<IItem[]>([]);

watch(query, async (keyword) => {
  const controller = new AbortController();
  let active = true;
  onWatcherCleanup(() => {
    active = false;
    controller.abort();
  });

  const data = await searchItems(keyword, controller.signal);
  if (active) {
    results.value = data;
  }
}, { immediate: true });
```

### 3.6 模板引用与命令式访问【必须/推荐】

- 组件通信优先使用 Props / Emits，仅在聚焦、滚动、表单 `validate()`、表格 `fetchData()` 等命令式操作时使用模板引用，子组件通过 `defineExpose` 仅暴露必要 API。
- Vue 3.5+ **必须**使用 `useTemplateRef('refName')`：
  - **泛型组件**（如 `AgTable`）必须显式传入实例接口：`useTemplateRef<IAgTableInstance<IRow>>('tableRef')`，不要用 `InstanceType<typeof GenericComp>`（`InstanceType<typeof AgTable>` 已由 ESLint 强制拦截）；
  - **`v-for` 列表引用**不适用 `useTemplateRef`，保留 `ref<(HTMLElement | null)[]>([])` 并通过 `// eslint-disable-next-line vue/prefer-use-template-ref -- v-for 列表引用保留 ref` 显式豁免；
  - 模板引用在挂载前及 `v-if` 销毁后均为 `null`，访问必须使用可选链 `?.`。

### 3.7 `<script>` 代码组织与函数声明【必须/推荐】

- **编译器宏顺序【必须】**（与 `vue/define-macros-order` 严格对齐）：
  1. 类型定义（`interface IProps` 等）
  2. 顶部宏：`defineOptions` → `defineModel` → `defineProps` → `defineEmits` → `defineSlots`
  3. 业务逻辑代码
  4. `defineExpose`（必须位于 `<script setup>` 最后）
- **逻辑组织【推荐】**：宏之后**允许并推荐按逻辑关注点（Logical Concern）**聚合同一功能相关的 `ref`/state、`computed`、`watch` 与方法（handlers），保持高内聚，不再机械按语法类别拆散；复杂独立工作流直接抽离为 Composable。
  按关注点组织时，须在每组开头用注释说明该关注点的职责，并在末尾用对应的注释标记该关注点结束。
- **函数声明【推荐】**：`<script setup>` 内常规函数可使用 `function handleXxx()`（支持函数提升，配合 `watch(..., { immediate: true })` 无 TDZ 问题）或 `const handleXxx = () => {}`，单文件内保持风格一致即可。

```typescript
// 好的示例：宏在顶部，业务代码按关注点聚合
// --- 搜索筛选开始 ---
const keyword = shallowRef('');
const normalizedKeyword = computed(() => keyword.value.trim());
function handleSearch(value: string) {
  keyword.value = value;
}
// --- 搜索筛选结束 ---

// --- 新建弹窗开始 ---
const dialogVisible = shallowRef(false);
function handleOpenDialog() {
  dialogVisible.value = true;
}
// --- 新建弹窗结束 ---
```

### 3.8 Provide/Inject、Composable 与 Store 边界【推荐】

- **Provide / Inject**：仅在多个后代组件共享依赖且中间层只需透传时使用；必须配合强类型 `InjectionKey<IXxxContext>`，对外暴露 `readonly` 状态与显式变更方法。
- **Composable（`src/hooks/`）**：
  - 命名以 `use` 开头，返回包含 `ref` 的普通对象（禁止直接返回 `reactive` 对象）；
  - 外部只读消费的状态用 `readonly()` 包装并通过方法修改；
  - 通用复用型入参使用 `MaybeRefOrGetter<T>` 并通过 `toValue()` / `toRef()` 归一化；
  - 内部注册的监听器、定时器、请求必须在 `onUnmounted` / `onScopeDispose` 中清理；
  - 纯计算函数无需包装成 `useXxx`。
- **Pinia Store（`src/stores/`）**：
  - 默认使用 **Option Store**，复杂场景（需 `watch`、组合多个 Store/Composable、维护内部非响应式 `Map`/Promise 等）允许使用 **Setup Store**；
  - Setup Store 必须 `return` 全部响应式 state（不得隐藏“私有” `ref`），如需重置需显式实现 `$reset()`；
  - 组件内解构 state / getters 必须使用 `storeToRefs(store)`，actions 直接解构；
  - 禁止在模块顶层调用 `useXxx()`，防止触发 `getActivePinia` 错误。

### 3.9 样式规范【推荐】

- 优先使用 **UnoCSS 原子类**处理常规间距、排版与 Flex/Grid 布局（如 `flex items-center gap-16px mb-16px`），禁止在模板书写静态行内 `style`（`vue/no-static-inline-styles`）。
- **设计令牌与变量约定**：
  - 全站常用视觉值统一在 `src/styles/tokens.scss` 的 `:root` 下以 `--ag-*` CSS 自定义属性维护（覆盖品牌/状态色、文字/表面/边框中性色、字体栈与字号阶梯、圆角、阴影、顶栏/通知栏高度与过渡时长），通过 `src/styles/index.scss` 全局注入，所有 `.vue` 与 `.scss` 可直接零导入使用 `var(--ag-*)`；
  - `uno.config.ts` 保持轻量零自定义色板，UnoCSS 专注布局、间距与字号原子类；需要复用主题色/语义色时，优先在 `<style lang="scss" scoped>` 中使用 `var(--ag-*)`（原生支持 IDE 色块预览与跳转定义）；
  - SCSS 仅用于可复用样式块 `@mixin`（如 `src/styles/mixins.scss` 的 `surface-card`、`custom-scrollbar` 与 `src/styles/navigation-layout.scss`）及单个复杂组件私有配色（如调用链拖拽器），不再新增跨模块分散的局部通用色 SCSS 变量；
  - 避免保留未使用的 CSS/SCSS 变量或引用未定义且无默认回退值的 `var(--*)`，由 `pnpm report:tokens`（`scripts/report-style-tokens.mjs`）在 pre-commit 与 CI 阶段输出非阻断提示（加 `--strict` 可作严格检查）；极少数外部运行时消费的变量可在声明或引用上一行用 `// report-tokens-ignore`（或 `/* report-tokens-ignore */`）显式豁免。
- 组件局部样式**必须**写在 `<style lang="scss" scoped>` 中；确需覆盖挂载在 `body` 下的弹层/弹窗/消息全局样式时，须单独使用 `<style lang="scss">` 并加 `<!-- eslint-disable-next-line vue/enforce-style-attribute -- 原因说明 -->` 显式豁免。
- scoped CSS 中优先使用**类选择器**而非元素选择器（减少属性选择器匹配开销）；克制使用 `:deep()`，避免滥用 `!important`。
- 自定义 `class` 命名须表意清晰（由 Stylelint `selector-class-pattern` 强制 kebab-case / BEM `__`），遵守以下反模式底线：
  - **禁止**无意义流水号（如 `operate1`/`operate2`）、冗余后缀（`-cls`/`-class`/`-style`）、冒用第三方库前缀（如业务自定义 `bk-*`）、拼音及晦涩缩写（如 `lf`/`rg`/`tb`/`cat`/`opt`）或第一人称/口语命名（如 `my-menu`、`super-big-button`）；
  - **禁止**用 HTML 标签名（如 `.li`）或纯动词原形（如 `.describe`、`.explain`、`.respond`）充当容器/名词类名；
  - 状态类统一使用 `is-*` / `has-*` 前缀（如 `.is-active`、`.is-collapsed`、`.has-top-border`），但**避免**拼成 `(is|has)-<CSS 伪类>-<UnoCSS 原子类>` 三段式（如 `is-disabled-hidden`、`has-focus-border`），因 UnoCSS 变体同时支持 `-` 分隔符，会将其误编译为 `:is(...)` / `:has(...)` 规则（`not-*`、`hover-*`、`focus-*` 等前缀同理）；常见合理词根变体（如 `btn`/`button`、`wrap`/`wrapper`、`desc`/`description`）在同一组件内保持一致即可，不强制全仓替换存量命名。
- 禁止保留无样式、无 UnoCSS 命中且无 DOM/测试引用的“死 `class`”声明：由 `pnpm check:classes`（`scripts/check-dead-classes.mjs`）在 CI 与 pre-commit 阶段基于 Vue SFC/TSX AST 与项目实时 `uno.config.ts` 自动校验静态 `class` 及确定性 `:class` 表达式；极少数依赖第三方运行时动态注入的钩子类可在上一行使用 `<!-- check-classes-ignore -->`（TSX 用 `// check-classes-ignore`）显式豁免。
- SCSS 样式中的业务注释统一使用 `//`（静默注释，编译期剥离），紧贴下方对应的选择器或声明书写；`/* ... */` 仅用于文件顶部版权声明及 `/* stylelint-disable ... */` 等工具指令。
- Stylelint 已启用 `declaration-property-value-no-unknown` 校验 CSS 属性值合法性（拦截如 `align-items: items-center`、负 `padding`、带引号的颜色/字重等无效声明），并通过 `stylelint.config.js` 的 `ignoreProperties` 正则白名单默认放行 SCSS 变量（`$`）、插值（`#{...}`）、Sass 内置模块函数（`color.*`、`math.*`、`map.*` 等）及 Vue `v-bind()`。若后续新增无命名空间的自定义 `@function` 触发误报，优先改用标准 CSS `var()` / `calc()` 或 Sass 模块命名空间；确需保留时，在 `stylelint.config.js` 的 `declaration-property-value-no-unknown` -> `ignoreProperties['/.+/']` 中追加对应正则（如 `'/\\bmy-fn\\(/'`），不要全局关闭该规则。

---

## 4. 关键开发模式与标准模板

### 4.1 新增 Vue 组件

```vue
<template>
  <div class="my-component">
    <!-- 使用 PascalCase 引用组件，布尔属性使用简写 -->
    <BkInput
      ref="inputRef"
      v-model="keyword"
      clearable
    />
    <BkButton
      theme="primary"
      :loading="loading"
      @click="handleSubmit"
    >
      {{ t('确定') }}
    </BkButton>
  </div>
</template>

<script setup lang="ts">
// 1. 类型定义（interface 必须以 I 开头；多行成员不加分号）
interface IProps {
  id: number
  name?: string
}

// 2. 编译器宏：defineOptions → defineModel → defineProps → defineEmits → defineSlots
const {
  id,
  name = '',
} = defineProps<IProps>();

const emit = defineEmits<{
  update: [value: string]
}>();

// 3. 业务逻辑：按关注点聚合相关状态、计算属性、监听与方法（ref、shallowRef、computed、watch、useTemplateRef、useI18n 等已自动导入）
const { t } = useI18n();

// --- 表单交互开始 ---
const inputRef = useTemplateRef<{ focus?: () => void }>('inputRef');
const keyword = shallowRef(name);
const loading = shallowRef(false);

const displayLabel = computed(() => `${id}-${keyword.value}`);

// 解构的 prop 传入 watch 必须使用 getter；异步 watch 用 onWatcherCleanup 处理竞态
watch(() => id, async (nextId) => {
  const controller = new AbortController();
  let active = true;
  onWatcherCleanup(() => {
    active = false;
    controller.abort();
  });
  loading.value = true;
  try {
    // 替换为 src/services/source/ 下的实际接口调用
    const detail = await fetchDetail(nextId, controller.signal);
    if (active) {
      keyword.value = detail.name;
    }
  }
  finally {
    if (active) {
      loading.value = false;
    }
  }
});

function handleSubmit() {
  emit('update', displayLabel.value);
}

function focusInput() {
  inputRef.value?.focus?.();
}
// --- 表单交互结束 ---

// 4. defineExpose 必须在最后
defineExpose({
  focusInput,
});
</script>

<style lang="scss" scoped>
.my-component {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
```

### 4.2 新增 API 服务函数

规范：

- **放置位置**：按 URL 前缀放入 [架构文档](./architecture.md)「API 服务层」中对应的文件。同一个后端接口只定义一次，各页面复用；例如环境列表统一使用 `gateway/stage.ts` 的 `getStageList`，不要在页面所属模块里重复定义。
- **网关 ID**：作为第一个参数，命名为 `gatewayId: number`。
- **函数命名**：列表 `get{X}List`、详情 `get{X}Detail`、新建 `create{X}`、更新 `update{X}`（PUT）/ `patch{X}`（PATCH）、删除 `delete{X}`、批量 `batch{Action}{X}`、导出 `export{X}`、校验 `check{X}`；不要使用 `fetch`、`Apigw` 前缀（由 ESLint 强制拦截）。审批、撤销这类动作接口（POST 到 `.../approval/`、`.../cancel/` 等子路径）按动作语义命名，如 `cancelGatewayApplied`。存量代码中还有部分历史命名（如 `getServers`、`getServer`、`getReleaseHistories`），新增接口按规范命名即可。
- **写法**：使用箭头函数直接返回 `http.xxx<T>()`，不写 `async`/`await`，GET 请求必须通过泛型声明返回类型（上述三项由 ESLint 在 `src/services/source/` 作用域强制检查）；统一从 `@/services/http` 引入 `http`；每个文件用 `const path = '/gateways'` 这类常量定义 URL 前缀，不要在函数里写死。
- **参数**：查询参数通过 `params` 传递，不要手动拼接查询串。params 无法表达的检索串（如重复出现的 `include` / `exclude`）用 `@/services/http` 导出的 `withExtraQuery(url, extraStr)` 追加，它会在检索串为空时原样返回地址。注意 `http.delete` 会把 params 放进请求体；如果后端从查询串读取参数，需要拼在 URL 上（参考 `gateway/permission.ts` 的 `deleteApiPermission`）。
- **类型**：在 `services/types/` 对应模块中声明接口出入参，并由服务函数引用。领域类型与视图类型放在 `src/types/`。
- **无副作用**：不要修改调用方传入的对象，也不要在接口函数里触发下载。`application/octet-stream` 响应由 `http/middleware/response.ts` 统一下载，调用方 `await` 之后提示结果即可。

```typescript
// src/services/source/gateway/xxx.ts
import http from '@/services/http';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type {
  IGatewaysXxxListQuery,
  IXxxInputSLZ,
  IXxxListOutput,
} from '@/services/types/gateway/xxx.ts';

const path = '/gateways';

/**
 * 获取 xxx 列表
 * @param gatewayId 网关id
 * @param params 查询参数
 */
export const getXxxList = (gatewayId: number, params: IGatewaysXxxListQuery = {}) =>
  http.get<ICountAndResults<IXxxListOutput>>(`${path}/${gatewayId}/xxx/`, params);

/**
 * 新建 xxx
 * @param gatewayId 网关id
 * @param data 新建参数
 */
export const createXxx = (gatewayId: number, data: IXxxInputSLZ) =>
  http.post(`${path}/${gatewayId}/xxx/`, data);
```

### 4.3 新增 Pinia Store

- **默认使用 Option Store**（自动追踪全部 state、自带 `$reset()`，与存量多数 Store 一致）。
- **复杂场景允许使用 Setup Store**（如需要 `watch` 跨 Store 状态、维护内部非响应式 `Map`/在途请求缓存，参考 `src/stores/useGatewayRole.ts`、`src/stores/useTrace.ts`）。
- **关键约束**：
  - 跨模块共享 Store 放在 `src/stores/useXxx.ts` 并按具体路径直引（不维护 `src/stores/index.ts` 桶文件）；仅单模块使用的私有 Store 放在所属模块目录下；接口请求调用 `src/services/source/` 封装函数，不在 Store 内手写裸 URL；
  - 使用 Setup Store 时，**必须 `return` 全部响应式 state**（不得省略“私有” `ref`，否则破坏 DevTools 与插件；非响应式内部缓存如 `Map`/Promise 可不返回）；如需重置需显式实现 `$reset()`；
  - 组件内解构 state / getters 必须使用 `storeToRefs(store)`，actions 可直接解构；
  - **禁止在模块顶层调用 `useXxx()`**，仅在组件 setup、函数或路由守卫回调内调用（避免 `getActivePinia()` 错误）。

```typescript
// src/stores/useXxx.ts（默认 Option Store）
import { defineStore } from 'pinia';
import { getXxxList } from '@/services/source/gateway/xxx';
import type { IXxxListOutput } from '@/services/types/gateway/xxx';

interface IXxxState {
  list: IXxxListOutput[]
}

export const useXxx = defineStore('useXxx', {
  state: (): IXxxState => ({
    list: [],
  }),
  getters: {
    activeList: state => state.list.filter(item => item.status === 1),
  },
  actions: {
    async fetchList(gatewayId: number) {
      const { results } = await getXxxList(gatewayId, {});
      this.list = results;
    },
  },
});
```

### 4.4 新增组合式函数 (Composable)

- `src/hooks/` 仅存放**含响应式状态或生命周期**的 Composable；纯无状态计算函数请放 `src/utils/`。
- **放置层级**：只在单个模块（含该模块内多个子页面/组件）使用的 Composable 放模块自己的 `hooks/` 目录（如 `src/views/mcp-server/hooks/use-mcp-permission.ts`、`src/views/agent/hooks/use-market-query-filter.ts`），单测同目录 `__tests__/` 下；确认被 2 个以上顶层模块复用后再上提到 `src/hooks/`，并同步 `docs/architecture.md` 第 7 节清单。
- 返回包含 `ref` 的普通对象（禁止直接返回 `reactive` 对象）；需保护内部状态时用 `readonly()` 包装；通用复用型入参考虑 `MaybeRefOrGetter<T>` + `toValue()`/`toRef()`。

```typescript
// src/hooks/use-xxx.ts
export function useXxx<T>(fetchFn: () => Promise<T[]>) {
  const list = shallowRef<T[]>([]);
  const loading = shallowRef(false);
  const error = shallowRef<unknown>(null);

  let requestId = 0;

  const fetchData = async () => {
    const currentId = ++requestId;
    loading.value = true;
    error.value = null;
    try {
      const data = await fetchFn();
      if (currentId === requestId) {
        list.value = data;
      }
    }
    catch (err) {
      if (currentId === requestId) {
        error.value = err;
      }
    }
    finally {
      if (currentId === requestId) {
        loading.value = false;
      }
    }
  };

  return {
    list: readonly(list),
    loading: readonly(loading),
    error: readonly(error),
    fetchData,
  };
}
```

### 4.5 新增路由模块

```typescript
// src/views/xxx/routes.ts
import type { RouteRecordRaw } from 'vue-router';

export default function getXxxRoutes(): RouteRecordRaw[] {
  return [
    {
      path: 'xxx',
      name: 'Xxx',
      component: () => import('./Index.vue'),
    },
  ];
}
```

然后在 `src/router/index.ts` 中默认引入并注册（注意入口文件命名为大写 `Index.vue`）。

### 4.6 新增国际化文本

- 通常要展示的中文文本就是 key，在 `src/locales/cn.json` 和 `src/locales/en.json` 中同时添加对应 key：

```json
// cn.json
{
  "标题": "标题",
  "描述": "描述"
}

// en.json
{
  "标题": "Title",
  "描述": "Description"
}
```

### 4.7 外部链接与新窗口打开

统一通过 [src/utils/safe-open.ts](../src/utils/safe-open.ts)（单测见 [safe-open.spec.ts](../src/utils/__tests__/safe-open.spec.ts)）封装外链校验与新窗口打开行为，避免在业务代码中裸调 `window.open`：

- **`isSafeExternalUrl(url?: string): boolean`**：空值返回 `false`；以 `window.location.origin` 为基准通过 `new URL(url, window.location.origin)` 解析，仅放行 `http:` 与 `https:` 协议（同时兼容 `/gateway/create`、`router.resolve(...).href` 等站内相对路径）；遇到格式异常的 URL 时内部捕获解析错误并返回 `false`，不向上抛出异常。
- **`openExternalLink(url?: string, target = '_blank'): Window | null`**：先经 `isSafeExternalUrl(url)` 校验，未通过时返回 `null` 且不调用 `window.open`；通过后调用 `window.open(url, target, 'noopener,noreferrer')` 打开窗口并返回窗口句柄（`target` 默认为 `'_blank'`）。

按调用场景遵循以下约定：

- **脚本 / 回调中打开链接**：统一导入并调用 `openExternalLink(url)`（或按需显式传入 `target`），涵盖文档链接、工单/授权页以及 `router.resolve(...)` 生成的 `routeData.href`。
- **`<BkLink target="_blank">`**（BKUI 3.0 注意事项）：`BkLink` 未声明 `rel` prop，保留 `:href` 与 `target="_blank"` 以维持链接语义与样式，并增加 `@click.prevent="openExternalLink(url)"` 接管打开逻辑。
- **原生 `<a target="_blank">`**（静态模板）：统一显式声明 `rel="noopener noreferrer"`；若链接来自动态或外部输入，建议先通过 `isSafeExternalUrl` 校验或改用 `openExternalLink`。
- **Markdown 渲染生成的 `<a>`**：在 DOM 后处理遍历设置 `item.target = '_blank'` 时，同步设置 `item.rel = 'noopener noreferrer'`（参考 `src/components/base/ag-markdown-viewer/Index.vue`）。
- **单测断言**：在测试中 spy `window.open` 校验 `openExternalLink` 调用时，预期参数为 `(url, target, 'noopener,noreferrer')`。

```vue
<template>
  <!-- 1. BkLink 新窗口打开：保留 href/target，通过 @click.prevent 走 openExternalLink -->
  <BkLink
    theme="primary"
    :href="docUrl"
    target="_blank"
    @click.prevent="openExternalLink(docUrl)"
  >
    {{ t('产品文档') }}
  </BkLink>

  <!-- 2. 原生 <a target="_blank">：补充 rel="noopener noreferrer" -->
  <a
    :href="guideUrl"
    target="_blank"
    rel="noopener noreferrer"
  >
    {{ t('使用指引') }}
  </a>

  <!-- 3. 事件回调或站内路由新窗口打开：直接调用 openExternalLink -->
  <BkButton
    theme="primary"
    text
    @click="handleOpenDetail"
  >
    {{ t('新窗口查看') }}
  </BkButton>
</template>

<script setup lang="ts">
import { openExternalLink } from '@/utils/safe-open';

const { t } = useI18n();
const router = useRouter();

const docUrl = 'https://bk.tencent.com/docs/';
const guideUrl = 'https://bk.tencent.com/docs/guide';

const handleOpenDetail = () => {
  const routeData = router.resolve({ name: 'ResourceSetting' });
  openExternalLink(routeData.href, '_blank');
};
</script>
```

```typescript
// 4. Markdown 渲染后的 DOM 链接后处理
markdownDom.querySelectorAll('a').forEach((item) => {
  item.target = '_blank';
  item.rel = 'noopener noreferrer';
});
```

---

## 5. 提交规范

使用 Conventional Commits。安装提交钩子后，`commit-msg` 通过 commitlint 校验提交信息。允许的类型：

`feat`、`fix`、`perf`、`style`、`docs`、`test`、`refactor`、`build`、`ci`、`chore`、`revert`、`wip`、`workflow`、`types`

格式：`<type>(<scope>): <subject>`

示例：

```text
feat(resource): 新增资源批量导入功能
fix(permission): 修复权限列表分页异常
refactor(hooks): 重构 use-query-list 支持自定义排序
```

安装后，`pre-commit` 钩子会对暂存文件执行 `oxlint`、`eslint --fix`、`stylelint`（`*.vue` 串行），并运行 `npm run check:i18n`、`npm run check:conventions`、`npm run check:classes`、`npm run report:tokens`（非阻断提示）与 `npm run type-check`（`vue-tsc --build`）。

---

## 6. 人工 Code Review 检查清单（工具无法判定的语义与设计约束）

以下条款依赖业务语境与架构权衡，不适合用静态工具硬拦截，提交 PR 与 Code Review 时按需自查：

| 维度 | Review 重点 |
| --- | --- |
| **代码组织与抽象** | `<script setup>` 按逻辑关注点聚合，复杂独立流程抽 Composable；`src/components/` 公共组件是否具备跨模块复用价值（可辅助参考 `pnpm report:components`）；Option Store 与 Setup Store 选型合理；父子通信优先 Props/Events，仅命令式场景用 `defineExpose` |
| **响应式与模板选型** | 原始值/整块替换大对象用 `shallowRef`、第三方实例（ECharts/Monaco）用 `markRaw`；非模板引用不加 `Ref` 后缀；可选 `boolean` prop 需区分三态时显式赋 `undefined`/`null`；`defineModel` 绑定对象变更时整块替换或显式 emit；派生状态优先 `computed`；异步 `watch` 处理竞态（`onWatcherCleanup`）；可变列表 `v-for` 禁用 `index` 作 `:key`；`v-if` 与 `v-show` 按切换频率选型；原生 DOM 回调显式标注事件类型 |
| **样式与文案质量** | 优先使用 UnoCSS 原子类；scoped CSS 优先类选择器，克制新增 `:deep()` 与 `!important`；SCSS 业务注释使用 `//`（文档注释可用 `/* */`）；中英文词条语义准确自然 |
| **外链与新窗口打开** | 脚本打开新窗口是否统一使用 `@/utils/safe-open` 的 `openExternalLink`（未裸调 `window.open`）；原生 `<a target="_blank">` 与 Markdown 渲染生成的 `<a>` 是否补齐 `rel="noopener noreferrer"`；`<BkLink target="_blank">` 是否通过 `@click.prevent="openExternalLink(...)"` 接管 |
| **局部模块业务契约** | 修改对应领域时核对局部指南：`src/views/stage-management/AGENTS.md`、`src/views/resource-management/AGENTS.md`、`src/views/mcp-server/AGENTS.md`（含 Skill 模块）及 `src/components/plugin/plugin-manage/README.md` |
