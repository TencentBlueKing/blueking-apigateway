import { globalIgnores } from 'eslint/config';
import {
  configureVueProject,
  defineConfigWithVueTs,
  vueTsConfigs,
} from '@vue/eslint-config-typescript';
import pluginVue from 'eslint-plugin-vue';
import pluginOxlint from 'eslint-plugin-oxlint';
import stylistic from '@stylistic/eslint-plugin';

configureVueProject({ scriptLangs: ['ts', 'tsx'] });

const TEST_IGNORES = ['**/__tests__/**', '**/*.{test,spec}.{ts,mts,tsx}'];

// 按职责拆分导入边界，统一使用锚定正则（避免 gitignore 风格片段匹配误伤 @/utils/echarts 等路径），
// 并在各作用域显式组合，避免后置 flat config 块覆盖前置 no-restricted-imports 规则。
const ECHARTS_PATTERN = {
  regex: '^echarts(/|$)',
  allowTypeImports: true,
  message: '禁止直接运行时导入 echarts，请统一通过 @/utils/echarts 的 createChart 按需创建图表。',
};

const AG_TABLE_INTERNAL_PATTERN = {
  regex: '^(?:@/components/base/ag-table/|\\.\\.?/(?:.+/)?ag-table/)',
  message: '禁止引用 AgTable 内部子路径，请统一从 @/components/base/ag-table 导入组件与泛型类型。',
};

const TDESIGN_DIRECT_PATTERN = {
  regex: '^(@blueking/tdesign-ui|tdesign-vue-next)(/|$)',
  message: '业务代码禁止直接导入 @blueking/tdesign-ui / tdesign-vue-next；表格相关组件与类型请统一从 @/components/base/ag-table 导入。',
};

const TRACE_VIEW_INTERNAL_PATTERN = {
  regex: '^(?:@/components/mcp/trace-view/|\\.\\.?/(?:.+/)?trace-view/)',
  message: 'trace-view 模块外部禁止引用内部子路径，请统一从 @/components/mcp/trace-view 导入。',
};

const RESOURCE_PROTOCOL_INTERNAL_PATTERN: IRestrictedPattern = {
  regex: '^(?:@/components/resource-protocol/|\\.\\.?/(?:.+/)?resource-protocol/)',
  message: 'resource-protocol 模块外部禁止引用内部子路径，请统一从 @/components/resource-protocol 导入组件与共享类型。',
};

const STAFF_SELECTOR_INTERNAL_PATTERN: IRestrictedPattern = {
  regex: '^(?:@/components/user/staff-selector|\\.\\.?/(?:.+/)?staff-selector)(/|$)',
  message: '业务代码禁止直接导入内部 staff-selector，请使用 @/components/user/user-selector/Index.vue（需独立定制选择器时可直接引入 @blueking/bk-user-selector）。',
};

const CODE_EDITOR_DIRECT_PATTERN: IRestrictedPattern = {
  regex: '^(?:@codemirror|@lezer)(/|$)',
  allowTypeImports: true,
  message: '禁止在业务层直接运行时导入 @codemirror/* 或 @lezer/*，请统一按需使用 @/components/base/ag-code-editor/Index.vue 以保护首屏体积。',
};

const HEAVY_EDITOR_PATTERNS: IRestrictedPattern[] = [
  CODE_EDITOR_DIRECT_PATTERN,
];

const BKUI_RESTRICTED_PATHS: IRestrictedPath[] = [
  {
    name: '@bkui-vue/icon',
    message: '禁止从 @bkui-vue/icon 导入，请使用 AgIcon 或从 bkui-vue/lib/icon 按需导入。',
  },
  {
    name: 'bkui-vue',
    importNames: ['default'],
    message: '禁止全量默认导入 bkui-vue，请按需具名导入所需组件（全局高频组件已在 src/plugins/bkui.ts 统一注册）。',
  },
];

const BKUI_DIST_PATTERN: IRestrictedPattern = {
  regex: '^bkui-vue/dist(/|$)',
  message: '禁止导入 bkui-vue/dist/* 全量产物（含 style.css / style.variable.css / index.esm.js），按需导入组件时会自动携带对应组件样式。',
};

const BASE_ISOLATION_PATTERNS = [
  {
    regex: '^(?:@/stores|\\.\\.?/(?:.+/)?stores|pinia)(/|$)',
    message: '基础组件（src/components/base）禁止直接导入 Pinia Store，请由调用方通过 props 或依赖注入传入状态。',
  },
  {
    regex: '^(?:@/services/(?:source|http)|\\.\\.?/(?:.+/)?services/(?:source|http)|axios)(/|$)',
    message: '基础组件（src/components/base）禁止直接调用业务接口或 http/axios，请通过 props/events 由外部注入数据。',
  },
  {
    regex: '^vue-router(/|$)',
    message: '基础组件（src/components/base）禁止直接依赖 vue-router，请通过 props/events 与外层页面交互。',
  },
  {
    regex: '^(?:@/hooks/use-ag-request|\\.\\.?/(?:.+/)?hooks/use-ag-request)(/|$)',
    message: '基础组件（src/components/base）禁止直接调用 useAgRequest 发起请求，请通过 props/events 由外部注入数据。',
  },
];

const DIRECT_HTTP_PATTERNS = [
  {
    regex: '^(?:@/services/http|\\.\\.?/(?:.+/)?services/http|axios)(/|$)',
    message: '禁止在视图或 Store 中直接调用 http / axios，请先在 src/services/source/ 封装接口函数再引入。',
  },
];

// 纯工具层（src/utils）隔离边界：允许纯类型导入（import type），禁止运行时耦合 Vue / 路由 / Store / 接口请求
const UTILS_PURE_PATTERNS: IRestrictedPattern[] = [
  {
    regex: '^(?:vue|vue-router|pinia)(/|$)',
    allowTypeImports: true,
    message: 'src/utils/ 仅存放纯无状态工具函数，禁止运行时导入 vue / vue-router / pinia；有状态逻辑请放入 src/hooks/。',
  },
  {
    regex: '^(?:@/stores|\\.\\.?/(?:.+/)?stores)(/|$)',
    allowTypeImports: true,
    message: 'src/utils/ 禁止运行时导入 Pinia Store，请由调用方传入所需数据或移入 src/hooks/。',
  },
  {
    regex: '^(?:@/services/(?:source|http)|\\.\\.?/(?:.+/)?services/(?:source|http)|axios)(/|$)',
    allowTypeImports: true,
    message: 'src/utils/ 禁止运行时导入业务接口或 http/axios，请保持工具函数纯无状态。',
  },
  {
    regex: '^(?:@/hooks/use-ag-request|\\.\\.?/(?:.+/)?hooks/use-ag-request)(/|$)',
    allowTypeImports: true,
    message: 'src/utils/ 禁止运行时导入 useAgRequest，请保持工具函数纯无状态。',
  },
];

const GLOBAL_RESTRICTED_PATTERNS = [
  ECHARTS_PATTERN,
  AG_TABLE_INTERNAL_PATTERN,
  TDESIGN_DIRECT_PATTERN,
  TRACE_VIEW_INTERNAL_PATTERN,
  RESOURCE_PROTOCOL_INTERNAL_PATTERN,
  STAFF_SELECTOR_INTERNAL_PATTERN,
  ...HEAVY_EDITOR_PATTERNS,
];

interface IRestrictedPath {
  name: string
  importNames?: string[]
  message: string
}

interface IRestrictedPattern {
  regex: string
  allowTypeImports?: boolean
  message: string
}

interface IRestrictedImportsOption {
  paths: IRestrictedPath[]
  patterns: IRestrictedPattern[]
}

const buildRestrictedImportsRule = (
  patterns: IRestrictedPattern[],
): ['error', IRestrictedImportsOption] => ([
  'error',
  {
    paths: BKUI_RESTRICTED_PATHS,
    patterns: [BKUI_DIST_PATTERN, ...patterns],
  },
]);

const RESTRICTED_SYNTAX_WITH_DEFAULTS = {
  selector: 'CallExpression[callee.name="withDefaults"]',
  message: '禁止使用 withDefaults，请使用 Vue 3.5+ 响应式 Props 解构赋默认值。',
};

const RESTRICTED_SYNTAX_INTERFACE_PREFIX = {
  selector: 'TSInterfaceDeclaration[id.name!=/^I[A-Z]/]',
  message: 'interface 命名必须以大写 I 开头且紧跟大写字母（如 IProps、IGatewayDetail）。',
};

const RESTRICTED_SYNTAX_AG_TABLE_INSTANCE_TYPE = {
  selector: 'TSTypeReference[typeName.name="InstanceType"] > TSTypeParameterInstantiation.typeArguments > TSTypeQuery > Identifier[name="AgTable"]',
  message: 'AgTable 为泛型组件，模板引用请使用 useTemplateRef<IAgTableInstance<IRow>>(...)，禁止使用 InstanceType<typeof AgTable>。',
};

const RESTRICTED_SYNTAX_NEW_DATE_STRING_LITERAL = {
  selector: 'NewExpression[callee.name="Date"][arguments.length=1] > Literal.arguments[raw=/^[\'"]/]',
  message: '禁止使用 new Date(字符串) 解析日期，请统一使用 @/utils/time-range（如 toTimeRangeSeconds）或 dayjs。',
};

const RESTRICTED_SYNTAX_NEW_DATE_TEMPLATE_LITERAL = {
  selector: 'NewExpression[callee.name="Date"][arguments.length=1][arguments.0.type="TemplateLiteral"]',
  message: '禁止使用 new Date(模板字符串) 解析日期，请统一使用 @/utils/time-range（如 toTimeRangeSeconds）或 dayjs。',
};

const RESTRICTED_SYNTAX_SERVICE_NO_ASYNC = {
  selector: ':matches(ExportNamedDeclaration > VariableDeclaration > VariableDeclarator > ArrowFunctionExpression[async=true], ExportNamedDeclaration > FunctionDeclaration[async=true])',
  message: 'API 服务函数请直接使用箭头函数返回 http.xxx<T>()，不要写成 async/await。',
};

const RESTRICTED_SYNTAX_SERVICE_GET_GENERIC = {
  selector: 'CallExpression[callee.type="MemberExpression"][callee.object.name="http"][callee.property.name="get"]:not([typeArguments])',
  message: 'GET 接口请求必须通过泛型声明返回类型，例如 http.get<IResponse>(...)。',
};

const RESTRICTED_SYNTAX_SERVICE_NAMING = {
  selector: ':matches(ExportNamedDeclaration > VariableDeclaration > VariableDeclarator[id.name=/^(fetch|.*Apigw)/], ExportNamedDeclaration > FunctionDeclaration[id.name=/^(fetch|.*Apigw)/])',
  message: 'API 服务函数命名禁止使用 fetch 或 Apigw 前缀，请按 CRUD/动作语义规范命名（如 getXxxList、createXxx）。',
};

const RESTRICTED_SYNTAX_PROVIDE_INJECT_STRING_KEY = {
  selector: ':matches(CallExpression[callee.name=/^(provide|inject)$/][arguments.0.type="Literal"], CallExpression[callee.name=/^(provide|inject)$/][arguments.0.type="TemplateLiteral"])',
  message: 'provide / inject 禁止使用字符串字面量作为 key，请使用强类型 InjectionKey<T> = Symbol(...)。',
};

const RESTRICTED_SYNTAX_JSX_INNER_HTML = {
  selector: 'JSXAttribute[name.name="innerHTML"]',
  message: 'TSX 禁止直接使用 innerHTML，请改用纯 JSX 文本子节点或安全清洗渲染。',
};

const RESTRICTED_SYNTAX_OBJECT_INNER_HTML = {
  selector: 'ObjectExpression > Property[key.name="innerHTML"], ObjectExpression > Property[key.value="innerHTML"]',
  message: '禁止在 render / h() 配置中直接使用 innerHTML，请改用安全文本子节点；确需高亮 HTML 时须先转义并注明豁免原因。',
};

const RESTRICTED_SYNTAX_DYNAMIC_INNER_HTML = {
  selector: 'AssignmentExpression[left.type="MemberExpression"][left.property.name="innerHTML"][right.type!="Literal"], AssignmentExpression[left.type="MemberExpression"][left.property.value="innerHTML"][right.type!="Literal"]',
  message: '禁止将动态表达式直接赋值给 .innerHTML，请改用 textContent、安全 DOM API 或先经 XSS 清洗。',
};

const RESTRICTED_SYNTAX_INSERT_ADJACENT_HTML = {
  selector: 'CallExpression[callee.property.name="insertAdjacentHTML"], CallExpression[callee.property.value="insertAdjacentHTML"]',
  message: '禁止使用 insertAdjacentHTML 插入 HTML 字符串，请改用 createElement + textContent 或先经 XSS 清洗。',
};

const RESTRICTED_SYNTAX_DYNAMIC_OUTER_HTML = {
  selector: 'AssignmentExpression[left.type="MemberExpression"][left.property.name="outerHTML"][right.type!="Literal"], AssignmentExpression[left.type="MemberExpression"][left.property.value="outerHTML"][right.type!="Literal"]',
  message: '禁止将动态表达式赋值给 .outerHTML，请改用安全 DOM API 或先经 XSS 清洗。',
};

const RESTRICTED_SYNTAX_DOCUMENT_WRITE = {
  selector: 'CallExpression[callee.object.name="document"][callee.property.name=/^(write|writeln)$/], CallExpression[callee.object.name="document"][callee.property.value=/^(write|writeln)$/]',
  message: '禁止使用 document.write / document.writeln，请改用安全 DOM API。',
};

const RESTRICTED_SYNTAX_REACTIVE_DIRECT_DESTRUCTURE = {
  selector: 'VariableDeclarator[id.type="ObjectPattern"][init.type="CallExpression"][init.callee.name="reactive"]',
  message: '禁止直接解构 reactive() 返回值（会丢失响应性），请保留对象引用或配合 toRefs() 使用。',
};

const RESTRICTED_SYNTAX_DATE_PICKER_FORMAT_TEXT = {
  selector: 'MemberExpression[property.name="formatText"]',
  message: '禁止依赖 @blueking/date-picker 随显示格式变化的 formatText，请使用 resolveDatePickerRange 解析区间。',
};

const RESTRICTED_SYNTAX_TIME_RANGE_PROP = {
  selector: 'ObjectExpression > Property[key.name="time_range"]',
  message: '禁止向后端发送已废弃的 time_range 字段，请统一解析并成对传递 Unix 秒级 time_start 与 time_end。',
};

const RESTRICTED_SYNTAX_HOOK_RETURN_REACTIVE = {
  selector: 'ReturnStatement > CallExpression[callee.name="reactive"]',
  message: 'Composable 应返回包含 ref 的普通对象，禁止直接 return reactive(...) 以免调用方解构丢失响应性。',
};

const RESTRICTED_SYNTAX_UTILS_NO_VUE_REACTIVITY = {
  selector: 'CallExpression[callee.name=/^(ref|shallowRef|reactive|shallowReactive|computed|watch|watchEffect|watchPostEffect|watchSyncEffect|onMounted|onUnmounted|onBeforeMount|onBeforeUnmount|onScopeDispose|provide|inject|useTemplateRef|useRoute|useRouter|useAgRequest)$/]',
  message: 'src/utils/ 仅存放纯无状态函数，禁止调用 Vue 响应式、生命周期、路由或 useAgRequest API；请改放至 src/hooks/。',
};

const RESTRICTED_SYNTAX_BASE_NO_AG_REQUEST = {
  selector: 'CallExpression[callee.name="useAgRequest"]',
  message: '基础组件（src/components/base）禁止直接调用 useAgRequest 发起请求，请通过 props/events 由外部注入数据。',
};

const RESTRICTED_SYNTAX_DYNAMIC_CODE_EDITOR_IMPORT = {
  selector: ':matches(ImportExpression[source.type="Literal"][source.value=/^(?:@codemirror|@lezer)(\\/|$)/], ImportExpression[source.type="TemplateLiteral"][source.expressions.length=0][source.quasis.0.value.raw=/^(?:@codemirror|@lezer)(\\/|$)/])',
  message: '禁止在业务层直接动态导入 @codemirror/* 或 @lezer/*，请统一按需使用 @/components/base/ag-code-editor/Index.vue 以保护首屏体积。',
};

const RESTRICTED_SYNTAX_DYNAMIC_REGEXP_ARG = {
  selector: ':matches(NewExpression, CallExpression):matches([callee.name="RegExp"], [callee.type="MemberExpression"][callee.property.name="RegExp"])[arguments.length>0]:not([arguments.0.type="Literal"]):not([arguments.0.type="TemplateLiteral"]):not([arguments.0.type="CallExpression"][arguments.0.callee.name="escapeRegExp"])',
  message: '禁止直接将动态表达式传入 RegExp，请改用字符串包含匹配或先经 lodash-es 的 escapeRegExp 转义。',
};

const RESTRICTED_SYNTAX_DYNAMIC_REGEXP_TEMPLATE = {
  selector: ':matches(NewExpression, CallExpression):matches([callee.name="RegExp"], [callee.type="MemberExpression"][callee.property.name="RegExp"])[arguments.0.type="TemplateLiteral"] > TemplateLiteral.arguments:first-child > :not(CallExpression[callee.name="escapeRegExp"]).expressions',
  message: 'RegExp 模板字符串中的所有动态插值必须经 lodash-es 的 escapeRegExp 转义，防止正则注入与 SyntaxError。',
};

const RESTRICTED_SYNTAX_DYNAMIC_I18N_KEY = {
  selector: 'CallExpression:matches([callee.name=/^\\$?t$/], [callee.type="MemberExpression"][callee.property.name="$t"], [callee.type="MemberExpression"][callee.object.name="i18n"][callee.property.name="t"], [callee.type="MemberExpression"][callee.object.type="MemberExpression"][callee.object.property.name="global"][callee.property.name="t"])[arguments.length>0]:not([arguments.0.type="Literal"][arguments.0.raw=/^[\'"]/]):not([arguments.0.type="TemplateLiteral"][arguments.0.expressions.length=0])',
  message: 't() 首参必须为静态字符串字面量，禁止动态变量、三元或模板插值拼 key（带变量请用具名插值 t(\'...{name}...\', { name })，分支请写成 cond ? t(\'A\') : t(\'B\')）。',
};

const COMMON_RESTRICTED_SYNTAX = [
  RESTRICTED_SYNTAX_WITH_DEFAULTS,
  RESTRICTED_SYNTAX_AG_TABLE_INSTANCE_TYPE,
];

const BASE_NON_TEST_SYNTAX = [
  ...COMMON_RESTRICTED_SYNTAX,
  RESTRICTED_SYNTAX_INTERFACE_PREFIX,
  RESTRICTED_SYNTAX_NEW_DATE_STRING_LITERAL,
  RESTRICTED_SYNTAX_NEW_DATE_TEMPLATE_LITERAL,
  RESTRICTED_SYNTAX_PROVIDE_INJECT_STRING_KEY,
  RESTRICTED_SYNTAX_JSX_INNER_HTML,
  RESTRICTED_SYNTAX_OBJECT_INNER_HTML,
  RESTRICTED_SYNTAX_DYNAMIC_INNER_HTML,
  RESTRICTED_SYNTAX_INSERT_ADJACENT_HTML,
  RESTRICTED_SYNTAX_DYNAMIC_OUTER_HTML,
  RESTRICTED_SYNTAX_DOCUMENT_WRITE,
  RESTRICTED_SYNTAX_REACTIVE_DIRECT_DESTRUCTURE,
  RESTRICTED_SYNTAX_DATE_PICKER_FORMAT_TEXT,
  RESTRICTED_SYNTAX_TIME_RANGE_PROP,
  RESTRICTED_SYNTAX_DYNAMIC_REGEXP_ARG,
  RESTRICTED_SYNTAX_DYNAMIC_REGEXP_TEMPLATE,
  RESTRICTED_SYNTAX_DYNAMIC_I18N_KEY,
];

const DEFAULT_NON_TEST_SYNTAX = [
  ...BASE_NON_TEST_SYNTAX,
  RESTRICTED_SYNTAX_DYNAMIC_CODE_EDITOR_IMPORT,
];

const HOOKS_COMPOSABLE_SYNTAX = [
  ...DEFAULT_NON_TEST_SYNTAX,
  RESTRICTED_SYNTAX_HOOK_RETURN_REACTIVE,
];

const UTILS_PURE_SYNTAX = [
  ...DEFAULT_NON_TEST_SYNTAX,
  RESTRICTED_SYNTAX_UTILS_NO_VUE_REACTIVITY,
];

const SERVICES_SOURCE_SYNTAX = [
  ...DEFAULT_NON_TEST_SYNTAX,
  RESTRICTED_SYNTAX_SERVICE_NO_ASYNC,
  RESTRICTED_SYNTAX_SERVICE_GET_GENERIC,
  RESTRICTED_SYNTAX_SERVICE_NAMING,
];

const VUE_TEMPLATE_RESTRICTED_SYNTAX = [
  {
    selector: 'CallExpression[callee.type="MemberExpression"][callee.property.name=/^(filter|sort)$/]',
    message: '避免在模板中直接调用 .filter() 或 .sort()，请提取为 computed 计算属性（排序前注意浅拷贝）。',
  },
  {
    // 模板 :style 对象键名统一使用 camelCase（放行 --xxx CSS 自定义属性）
    selector: 'VAttribute[directive=true][key.name.name="bind"][key.argument.name="style"] ObjectExpression > Property[key.type="Literal"][key.value=/^[a-z]+-[a-z-]+$/]',
    message: '模板 :style 对象键名请使用 camelCase（如 maxHeight、marginBottom），不要使用 kebab-case（CSS 变量 --xxx 除外）。',
  },
  {
    // 开启 show-settings 时须显式传入唯一 cache-identifier，或通过 :cache-settings-in-local-storage="false" 关闭本地持久化
    selector: [
      'VElement[rawName="AgTable"] > VStartTag',
      ':has(',
      'VAttribute[directive=false][key.name=/^show-?settings$/i],',
      'VAttribute[directive=true][key.name.name="bind"][key.argument.name=/^show-?settings$/i]',
      ':not([value.expression.type="Literal"][value.expression.value=false])',
      ')',
      ':not(:has(',
      'VAttribute[directive=false][key.name=/^cache-?identifier$/i],',
      'VAttribute[directive=true][key.name.name="bind"][key.argument.name=/^cache-?identifier$/i],',
      'VAttribute[directive=true][key.name.name="bind"][key.argument.name=/^cache-?settings-?in-?local-?storage$/i][value.expression.value=false]',
      '))',
    ].join(''),
    message: 'AgTable 开启 show-settings 时必须传唯一 cache-identifier 以隔离本地缓存，或显式设置 :cache-settings-in-local-storage="false"。',
  },
  {
    // 拦截 <template> 静态文本节点中的硬编码中文，防止漏包 t()（限定在 template 子树内以排除顶层版权头、script 与 style 文本）
    selector: 'VElement[name="template"] VText[value=/[\\u4e00-\\u9fff]/]',
    message: '模板禁止硬编码中文文本，请使用 {{ t(\'...\') }} 进行国际化包装。',
  },
  {
    // 拦截 <template> 静态属性中的硬编码中文（放行接收词条 key 的 keypath 与 DOM 锚点 id）
    selector: 'VElement[name="template"] VAttribute[directive=false][key.name!=/^(keypath|id)$/][value.value=/[\\u4e00-\\u9fff]/]',
    message: '模板静态属性禁止硬编码中文文案，请改用动态绑定如 :label="t(\'...\')" / :title="t(\'...\')"。',
  },
  RESTRICTED_SYNTAX_DYNAMIC_I18N_KEY,
  {
    // 拦截 <I18nT :keypath="..."> 动态绑定非静态字面量
    selector: 'VElement[rawName=/^(?:I18nT|i18n-t)$/] > VStartTag > VAttribute[directive=true][key.name.name="bind"][key.argument.name="keypath"]:not([value.expression.type="Literal"][value.expression.raw=/^[\'"]/]):not([value.expression.type="TemplateLiteral"][value.expression.expressions.length=0])',
    message: '<I18nT> 的 keypath 必须为静态字符串字面量，禁止绑定动态表达式。',
  },
];

export default [
  ...defineConfigWithVueTs(
    {
      name: 'app/files-to-lint',
      files: ['**/*.{ts,mts,tsx,vue}'],
    },

    globalIgnores([
      '**/dist/**',
      '**/dist-ssr/**',
      '**/coverage/**',
      'lib/**',
      '**/public/**',
      '**/src/assets/**',
      './.agents',
      './AGENTS.md',
    ]),

    pluginVue.configs['flat/recommended'],
    vueTsConfigs.recommended,
    stylistic.configs.recommended,

    // 1. 通用规则与默认导入边界（测试文件豁免导入边界，*.d.ts 豁免接口 I 前缀以兼容第三方模块增强如 RouteMeta）
    {
      name: 'app/custom-rules',
      plugins: { '@stylistic': stylistic },
      rules: {
        // TypeScript（no-explicit-any 与 consistent-type-imports 由 .oxlintrc.json 单一负责）
        '@typescript-eslint/ban-ts-comment': 'off',
        // ESLint
        'no-duplicate-imports': 'error',
        'sort-imports': ['error', { ignoreDeclarationSort: true }],
        'no-restricted-syntax': [
          'error',
          ...DEFAULT_NON_TEST_SYNTAX,
        ],
        // ESLint - stylistic
        '@stylistic/semi': ['error', 'always'],
        '@stylistic/comma-dangle': ['error', 'always-multiline'],
        '@stylistic/quotes': ['error', 'single'],
        '@stylistic/indent': ['error', 2],
        '@stylistic/max-len': [
          'error',
          {
            code: 120,
            ignoreComments: true,
            ignoreUrls: true,
            ignoreStrings: true,
            ignoreTemplateLiterals: true,
            ignoreRegExpLiterals: true,
          },
        ],
        '@stylistic/list-style': [
          'error',
          {
            overrides: {
              ObjectExpression: { singleLine: { maxItems: 1 } },
              TSTypeLiteral: { singleLine: { maxItems: 1 } },
              TSInterfaceBody: { singleLine: { maxItems: 1 } },
            },
          },
        ],
        '@stylistic/curly-newline': ['error', 'always'],
        // Vue
        'vue/block-lang': [
          'error',
          {
            script: { lang: ['ts', 'tsx'] },
            style: { lang: 'scss' },
          },
        ],
        'vue/block-order': ['error', { order: ['template', 'script', 'style'] }],
        'vue/component-api-style': ['error', ['script-setup']],
        'vue/component-name-in-template-casing': [
          'error',
          'PascalCase',
          {
            registeredComponentsOnly: false,
            ignores: ['bk-user-display-name'],
          },
        ],
        'vue/custom-event-name-casing': [
          'error',
          'kebab-case',
          { ignores: ['/^update:[a-z][a-zA-Z0-9]*$/'] },
        ],
        'vue/define-emits-declaration': ['error', 'type-literal'],
        'vue/define-macros-order': [
          'error',
          {
            order: [
              'defineOptions',
              'defineModel',
              'defineProps',
              'defineEmits',
              'defineSlots',
            ],
            defineExposeLast: true,
          },
        ],
        'vue/define-props-declaration': ['error', 'type-based'],
        'vue/define-props-destructuring': 'error',
        'vue/enforce-style-attribute': ['error', { allow: ['scoped'] }],
        'vue/html-comment-content-spacing': 'error',
        'vue/html-comment-indent': 'error',
        'vue/max-attributes-per-line': [
          'error',
          {
            singleline: 1,
            multiline: 1,
          },
        ],
        'vue/no-empty-component-block': 'off',
        'vue/no-import-compiler-macros': 'error',
        'vue/no-required-prop-with-default': 'error',
        'vue/no-root-v-if': 'error',
        'vue/no-restricted-syntax': [
          'error',
          ...VUE_TEMPLATE_RESTRICTED_SYNTAX,
        ],
        'vue/no-static-inline-styles': 'error',
        'vue/no-unused-emit-declarations': 'error',
        'vue/no-unused-properties': 'error',
        'vue/no-unused-refs': 'error',
        'vue/no-use-v-else-with-v-for': 'error',
        'vue/no-useless-mustaches': 'error',
        'vue/no-useless-v-bind': 'error',
        'vue/no-v-html': 'error',
        'vue/padding-line-between-blocks': 'error',
        'vue/padding-lines-in-component-definition': 'error',
        'vue/prefer-define-options': 'error',
        'vue/prefer-separate-static-class': 'error',
        'vue/prefer-true-attribute-shorthand': 'error',
        'vue/prefer-use-template-ref': 'error',
        'vue/prefer-v-model': 'error',
        'vue/require-typed-ref': 'error',
        'vue/multi-word-component-names': 'off',
      },
    },

    // 声明文件允许增强第三方模块已有接口名（如 vue-router 的 RouteMeta）
    {
      name: 'app/dts-interface-exemption',
      files: ['**/*.d.ts'],
      rules: {
        'no-restricted-syntax': [
          'error',
          ...COMMON_RESTRICTED_SYNTAX,
        ],
      },
    },

    // 测试文件允许使用 new Date('...') 构造固定时钟测试夹具，仍保留其余语法约束
    {
      name: 'app/test-syntax-exemption',
      files: TEST_IGNORES,
      rules: {
        'no-restricted-syntax': [
          'error',
          ...COMMON_RESTRICTED_SYNTAX,
          RESTRICTED_SYNTAX_INTERFACE_PREFIX,
        ],
      },
    },

    // API 服务层语法约束：禁止 async/await、GET 必须显式泛型、禁止 fetch/Apigw 命名
    {
      name: 'app/services-source-syntax',
      files: ['src/services/source/**/*.ts'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-syntax': [
          'error',
          ...SERVICES_SOURCE_SYNTAX,
        ],
      },
    },

    // Composable 约束：禁止直接 return reactive(...)
    {
      name: 'app/hooks-composable-syntax',
      files: ['src/hooks/**/*.{ts,tsx}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-syntax': [
          'error',
          ...HOOKS_COMPOSABLE_SYNTAX,
        ],
      },
    },

    // 2. 分层导入边界（测试文件豁免）
    {
      name: 'app/global-restricted-imports',
      files: ['src/**/*.{ts,mts,tsx,vue}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule(GLOBAL_RESTRICTED_PATTERNS),
      },
    },

    // 应用引导入口允许接入 AgTable 的 context 与启动缓存清理
    {
      name: 'app/main-entry-restricted-imports',
      files: ['src/main.ts'],
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule([
          ECHARTS_PATTERN,
          TDESIGN_DIRECT_PATTERN,
          TRACE_VIEW_INTERNAL_PATTERN,
          RESOURCE_PROTOCOL_INTERNAL_PATTERN,
          STAFF_SELECTOR_INTERNAL_PATTERN,
          ...HEAVY_EDITOR_PATTERNS,
        ]),
      },
    },

    // 纯工具函数目录隔离：禁止运行时耦合 Vue 响应式/生命周期、路由、Store 与业务请求
    {
      name: 'app/utils-pure-isolation',
      files: ['src/utils/**/*.{ts,tsx}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-syntax': [
          'error',
          ...UTILS_PURE_SYNTAX,
        ],
        'no-restricted-imports': buildRestrictedImportsRule([
          ...GLOBAL_RESTRICTED_PATTERNS,
          ...UTILS_PURE_PATTERNS,
        ]),
      },
    },

    // ECharts 按需注册中心自身允许导入 echarts/*，同时保持 src/utils 纯工具隔离约束
    {
      name: 'app/echarts-helper-restricted-imports',
      files: ['src/utils/echarts.ts'],
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule([
          AG_TABLE_INTERNAL_PATTERN,
          TDESIGN_DIRECT_PATTERN,
          TRACE_VIEW_INTERNAL_PATTERN,
          RESOURCE_PROTOCOL_INTERNAL_PATTERN,
          STAFF_SELECTOR_INTERNAL_PATTERN,
          ...HEAVY_EDITOR_PATTERNS,
          ...UTILS_PURE_PATTERNS,
        ]),
      },
    },

    // trace-view 内部允许相互引用子路径
    {
      name: 'app/trace-view-internal-restricted-imports',
      files: ['src/components/mcp/trace-view/**/*.{ts,mts,tsx,vue}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule([
          ECHARTS_PATTERN,
          AG_TABLE_INTERNAL_PATTERN,
          TDESIGN_DIRECT_PATTERN,
          RESOURCE_PROTOCOL_INTERNAL_PATTERN,
          STAFF_SELECTOR_INTERNAL_PATTERN,
          ...HEAVY_EDITOR_PATTERNS,
        ]),
      },
    },

    // resource-protocol 内部允许相互引用子路径
    {
      name: 'app/resource-protocol-internal-restricted-imports',
      files: ['src/components/resource-protocol/**/*.{ts,mts,tsx,vue}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule([
          ECHARTS_PATTERN,
          AG_TABLE_INTERNAL_PATTERN,
          TDESIGN_DIRECT_PATTERN,
          TRACE_VIEW_INTERNAL_PATTERN,
          STAFF_SELECTOR_INTERNAL_PATTERN,
          ...HEAVY_EDITOR_PATTERNS,
        ]),
      },
    },

    // 人员选择组件目录内部允许引用内部实现 staff-selector
    {
      name: 'app/user-components-internal-restricted-imports',
      files: ['src/components/user/**/*.{ts,mts,tsx,vue}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule([
          ECHARTS_PATTERN,
          AG_TABLE_INTERNAL_PATTERN,
          TDESIGN_DIRECT_PATTERN,
          TRACE_VIEW_INTERNAL_PATTERN,
          RESOURCE_PROTOCOL_INTERNAL_PATTERN,
          ...HEAVY_EDITOR_PATTERNS,
        ]),
      },
    },

    // 视图与 Store 禁止绕过 src/services/source 直接调用 http / axios
    {
      name: 'app/views-stores-no-direct-http',
      files: ['src/views/**/*.{ts,mts,tsx,vue}', 'src/stores/**/*.{ts,mts,tsx,vue}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule([
          ...GLOBAL_RESTRICTED_PATTERNS,
          ...DIRECT_HTTP_PATTERNS,
        ]),
      },
    },

    // 基础通用组件禁止耦合业务 Store、接口请求与路由
    {
      name: 'app/base-components-isolation',
      files: ['src/components/base/**/*.{ts,mts,tsx,vue}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-syntax': [
          'error',
          ...DEFAULT_NON_TEST_SYNTAX,
          RESTRICTED_SYNTAX_BASE_NO_AG_REQUEST,
        ],
        'no-restricted-imports': buildRestrictedImportsRule([
          ...GLOBAL_RESTRICTED_PATTERNS,
          ...BASE_ISOLATION_PATTERNS,
        ]),
      },
    },

    // AgTable 内部允许引用自身子路径与底层 TDesign 表格组件，但仍保持 base 隔离约束
    {
      name: 'app/ag-table-internal-restricted-imports',
      files: ['src/components/base/ag-table/**/*.{ts,mts,tsx,vue}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule([
          ECHARTS_PATTERN,
          TRACE_VIEW_INTERNAL_PATTERN,
          RESOURCE_PROTOCOL_INTERNAL_PATTERN,
          STAFF_SELECTOR_INTERNAL_PATTERN,
          ...HEAVY_EDITOR_PATTERNS,
          ...BASE_ISOLATION_PATTERNS,
        ]),
      },
    },

    // AgCodeEditor 内部允许静态与动态按需引入 @codemirror/* / @lezer/*，仍保持 base 隔离约束
    {
      name: 'app/ag-code-editor-restricted-imports',
      files: ['src/components/base/ag-code-editor/**/*.{ts,mts,tsx,vue}'],
      ignores: TEST_IGNORES,
      rules: {
        'no-restricted-syntax': [
          'error',
          ...BASE_NON_TEST_SYNTAX,
          RESTRICTED_SYNTAX_BASE_NO_AG_REQUEST,
        ],
        'no-restricted-imports': buildRestrictedImportsRule([
          ECHARTS_PATTERN,
          AG_TABLE_INTERNAL_PATTERN,
          TDESIGN_DIRECT_PATTERN,
          TRACE_VIEW_INTERNAL_PATTERN,
          RESOURCE_PROTOCOL_INTERNAL_PATTERN,
          STAFF_SELECTOR_INTERNAL_PATTERN,
          ...BASE_ISOLATION_PATTERNS,
        ]),
      },
    },
  ),

  // 放在 defineConfigWithVueTs 之外且位于末尾：
  // 1. 避免 pluginOxlint 生成的 '@typescript-eslint/consistent-type-imports': 'off'
  //    误触发 @vue/eslint-config-typescript 自动开启全项目 projectService（拖慢近 4 倍）；
  // 2. 确保 Oxlint 接管的规则（含 no-explicit-any）始终关闭对应 ESLint 规则，避免双跑。
  // 注意：Oxlint 接管的规则以 .oxlintrc.json 为准；升级 oxlint 版本时需确认 correctness 类别未静默覆盖上方带自定义选项的同名 ESLint 规则。
  ...pluginOxlint.buildFromOxlintConfigFile('./.oxlintrc.json'),
];
