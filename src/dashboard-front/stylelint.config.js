// 纯排版格式约束（与 JS/TS 侧 @stylistic/eslint-plugin 对齐，全部支持 --fix 自动修复）
const STYLISTIC_RULES = {
  'max-empty-lines': 1,
  'no-empty-first-line': true,
  'indentation': 2,
  'no-eol-whitespace': true,
  'no-missing-end-of-source-newline': true,
  'no-extra-semicolons': true,
  'block-opening-brace-space-before': 'always',
  'block-closing-brace-empty-line-before': 'never',
  'declaration-colon-space-before': 'never',
  'declaration-colon-space-after': 'always-single-line',
  'declaration-block-trailing-semicolon': 'always',
  'declaration-bang-space-before': 'always',
  'declaration-bang-space-after': 'never',
  'string-quotes': 'single',
  'color-hex-case': 'lower',
};

const prefixStylisticRules = prefix => Object.fromEntries(
  Object.entries(STYLISTIC_RULES).map(([rule, value]) => [`${prefix}/${rule}`, value]),
);

/** @type {import('stylelint').Config} */
export default {
  extends: [
    'stylelint-config-standard-scss',
    // 采用现代 RECESS 视觉属性排序（完整覆盖 Flex/Grid/逻辑属性等，替代旧版手写清单）
    'stylelint-config-recess-order',
  ],
  plugins: ['@stylistic/stylelint-plugin'],
  rules: {
    'media-feature-range-notation': null,
    'function-no-unknown': [
      true,
      { ignoreFunctions: ['extend', 'v-bind'] },
    ],
    // 防止 value-keyword-case 把 Vue CSS v-bind(camelCase) 中的响应式变量名误改为小写
    'value-keyword-case': [
      'lower',
      { ignoreFunctions: ['v-bind'] },
    ],
    // 启用 CSS 属性值合法性校验，按正则放行 SCSS 变量/插值/内置模块函数及 Vue v-bind()，避免语法误报
    'declaration-property-value-no-unknown': [
      true,
      {
        ignoreProperties: {
          '/.+/': [
            '/\\$/',
            '/#\\{/',
            '/v-bind\\(/',
            '/\\b(?:color|math|map|list|string|selector|meta)\\./',
          ],
        },
      },
    ],
    // 由 stylelint-config-standard-scss 的 scss/at-rule-no-unknown 接管，支持 @use / @forward / @mixin 等 Sass 语法
    'at-rule-no-unknown': null,
    'no-empty-source': null,
    'selector-pseudo-class-no-unknown': [
      true,
      { ignorePseudoClasses: ['/deep/', '/global/', '/slotted/'] },
    ],
    'import-notation': 'string',
    // 强制 kebab-case（兼容 BEM 双下划线 __），仅精准放行 highlight.js、后端状态枚举及表格 colKey 生成的下划线类名
    'selector-class-pattern': '^(?:[a-z][a-z0-9-]*(?:__[a-z0-9-]+)*|hljs-[a-z0-9_-]+|partial_approved|stage_name)$',
    'alpha-value-notation': 'percentage',
    'no-descending-specificity': null,
    'selector-id-pattern': null,
  },

  overrides: [
    {
      files: ['*.css', './**/*.css'],
      rules: prefixStylisticRules('@stylistic'),
    },
    {
      files: ['*.scss', './**/*.scss'],
      rules: prefixStylisticRules('@stylistic/scss'),
    },
    {
      files: ['*.vue', './**/*.vue'],
      customSyntax: 'postcss-html',
      rules: prefixStylisticRules('@stylistic/scss'),
    },
  ],
};
