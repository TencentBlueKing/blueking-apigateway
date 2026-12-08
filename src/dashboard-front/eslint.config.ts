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

const BKUI_ICON_PATH = {
  name: '@bkui-vue/icon',
  message: '禁止从 @bkui-vue/icon 导入，请使用 AgIcon 或从 bkui-vue/lib/icon 按需导入。',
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
];

const DIRECT_HTTP_PATTERNS = [
  {
    regex: '^(?:@/services/http|\\.\\.?/(?:.+/)?services/http|axios)(/|$)',
    message: '禁止在视图或 Store 中直接调用 http / axios，请先在 src/services/source/ 封装接口函数再引入。',
  },
];

const GLOBAL_RESTRICTED_PATTERNS = [
  ECHARTS_PATTERN,
  AG_TABLE_INTERNAL_PATTERN,
  TDESIGN_DIRECT_PATTERN,
  TRACE_VIEW_INTERNAL_PATTERN,
];

interface IRestrictedPattern {
  regex: string
  allowTypeImports?: boolean
  message: string
}

interface IRestrictedImportsOption {
  paths: typeof BKUI_ICON_PATH[]
  patterns: IRestrictedPattern[]
}

const buildRestrictedImportsRule = (
  patterns: IRestrictedPattern[],
): ['error', IRestrictedImportsOption] => ([
  'error',
  {
    paths: [BKUI_ICON_PATH],
    patterns,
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
          RESTRICTED_SYNTAX_WITH_DEFAULTS,
          RESTRICTED_SYNTAX_INTERFACE_PREFIX,
        ],
        // ESLint - stylistic
        '@stylistic/semi': ['error', 'always'],
        '@stylistic/comma-dangle': ['error', 'always-multiline'],
        '@stylistic/quotes': ['error', 'single'],
        '@stylistic/indent': ['error', 2],
        '@stylistic/max-len': ['error',
          {
            code: 120,
            ignoreComments: true,
            ignoreUrls: true,
            ignoreStrings: true,
            ignoreTemplateLiterals: true,
            ignoreRegExpLiterals: true,
          }],
        '@stylistic/object-property-newline': ['error'],
        '@stylistic/object-curly-newline': ['error', { consistent: true }],
        '@stylistic/curly-newline': ['error', 'always'],
        '@stylistic/array-bracket-newline': ['error', 'consistent'],
        '@stylistic/array-element-newline': ['error',
          {
            multiline: true,
            consistent: true,
          }],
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
        'no-restricted-syntax': ['error', RESTRICTED_SYNTAX_WITH_DEFAULTS],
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
        ]),
      },
    },

    // ECharts 按需注册中心自身允许导入 echarts/*
    {
      name: 'app/echarts-helper-restricted-imports',
      files: ['src/utils/echarts.ts'],
      rules: {
        'no-restricted-imports': buildRestrictedImportsRule([
          AG_TABLE_INTERNAL_PATTERN,
          TDESIGN_DIRECT_PATTERN,
          TRACE_VIEW_INTERNAL_PATTERN,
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
