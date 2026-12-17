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

// 安全渲染门禁：禁止绕过 v-bk-xss-html 直接写入 HTML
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

// 动态正则构造门禁：要求动态参数经 escapeRegExp 转义或改为字符串匹配
const DYNAMIC_REGEXP_CALLEE_SELECTOR = ':matches(NewExpression, CallExpression):matches([callee.name="RegExp"], [callee.type="MemberExpression"][callee.computed=false][callee.property.name="RegExp"], [callee.type="MemberExpression"][callee.computed=true][callee.property.type="Literal"][callee.property.value="RegExp"])';

const RESTRICTED_SYNTAX_DYNAMIC_REGEXP_ARG = {
  selector: `${DYNAMIC_REGEXP_CALLEE_SELECTOR}[arguments.length>0]:not([arguments.0.type="Literal"]):not([arguments.0.type="TemplateLiteral"]):not([arguments.0.type="CallExpression"][arguments.0.callee.name="escapeRegExp"])`,
  message: '禁止直接将动态表达式传入 RegExp，请改用字符串包含匹配或先经 lodash-es 的 escapeRegExp 转义。',
};

const RESTRICTED_SYNTAX_DYNAMIC_REGEXP_TEMPLATE = {
  selector: `${DYNAMIC_REGEXP_CALLEE_SELECTOR}[arguments.0.type="TemplateLiteral"] > TemplateLiteral.arguments:first-child > :not(CallExpression[callee.name="escapeRegExp"]).expressions`,
  message: 'RegExp 模板字符串中的所有动态插值必须经 lodash-es 的 escapeRegExp 转义，避免元字符冲突与 SyntaxError。',
};

export default defineConfigWithVueTs(
  {
    name: 'app/files-to-lint',
    files: ['**/*.{ts,mts,tsx,vue}'],
  },

  globalIgnores([
    '**/dist/**',
    '**/dist-ssr/**',
    '**/coverage/**',
    '**/lib/**',
    '**/public/**',
    '**/src/assets/**',
    './.agents',
    './AGENTS.md',
  ]),

  pluginVue.configs['flat/essential'],
  pluginVue.configs['flat/strongly-recommended'],
  pluginVue.configs['flat/recommended'],
  vueTsConfigs.recommended,
  ...pluginOxlint.configs['flat/recommended'],
  stylistic.configs.recommended,

  {
    plugins: { '@stylistic': stylistic },
    rules: {
      // TypeScript
      '@typescript-eslint/no-explicit-any': 'off',
      '@typescript-eslint/ban-ts-comment': 'off',
      // ESLint
      'no-duplicate-imports': 'error',
      'no-restricted-syntax': [
        'error',
        RESTRICTED_SYNTAX_JSX_INNER_HTML,
        RESTRICTED_SYNTAX_OBJECT_INNER_HTML,
        RESTRICTED_SYNTAX_DYNAMIC_INNER_HTML,
        RESTRICTED_SYNTAX_INSERT_ADJACENT_HTML,
        RESTRICTED_SYNTAX_DYNAMIC_OUTER_HTML,
        RESTRICTED_SYNTAX_DOCUMENT_WRITE,
        RESTRICTED_SYNTAX_DYNAMIC_REGEXP_ARG,
        RESTRICTED_SYNTAX_DYNAMIC_REGEXP_TEMPLATE,
      ],
      'sort-imports': ['error', { ignoreDeclarationSort: true }],
      // ESLint - stylistic
      '@stylistic/semi': ['error', 'always'],
      '@stylistic/comma-dangle': ['error', 'always-multiline'],
      // 'comma-spacing': ['error', { before: false, after: true }],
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
      'vue/component-name-in-template-casing': 'error',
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
      'vue/define-props-destructuring': 'error',
      'vue/html-comment-content-spacing': 'error',
      'vue/html-comment-indent': 'error',
      'vue/no-empty-component-block': 'off',
      'vue/no-import-compiler-macros': 'error',
      'vue/no-restricted-v-bind': ['error', '/^innerHTML$/', '/^outerHTML$/'],
      'vue/no-root-v-if': 'error',
      'vue/no-unused-emit-declarations': 'error',
      'vue/no-unused-refs': 'error',
      'vue/no-use-v-else-with-v-for': 'error',
      'vue/no-useless-mustaches': 'error',
      'vue/no-v-html': 'error',
      'vue/padding-line-between-blocks': 'error',
      'vue/padding-lines-in-component-definition': 'error',
      'vue/prefer-separate-static-class': 'error',
      'vue/prefer-true-attribute-shorthand': 'error',
      'vue/multi-word-component-names': 'off',
    },
  },
);
