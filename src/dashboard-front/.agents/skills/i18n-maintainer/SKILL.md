---
name: i18n-maintainer
description: 当提交的文件中的国际化内容发生变化时，检查词条包是否有对应的词条
---

# I18n Maintainer

## Overview

当提交的文件中的国际化内容发生变化时，检查词条包是否有对应的词条

## 流程

1. 检查提交的 `.vue`, `.ts`, `.tsx`, `.js`, `.jsx` 文件，其他文件忽略
2. 检查这些文件中是否有改动包含 `t('...')`、`$t('...')` 或 `<I18nT keypath="...">` 的内容，并确认全部使用**静态字符串字面量 key**（禁止动态变量、三元、模板字符串插值或 `+` 拼接拼 key；带变量应使用 `vue-i18n` 具名插值，模板中不得遗留硬编码中文）
3. 检查对应词条是否在 `src/dashboard-front/src/locales/cn.json` 和 `src/dashboard-front/src/locales/en.json` 中均有同步维护，保持所有静态调用都能在两份词条包中找到
4. 在 `src/dashboard-front/` 执行 `pnpm check:i18n` 验证通过

## 注意

1. 要保证 `src/dashboard-front/src/locales/cn.json` 和 `src/dashboard-front/src/locales/en.json` 是合法的 JSON 文件，不要用 JSON 不支持的语法，且无同层级重复 key
2. 要把 `cn.json` 和 `en.json` 的同一个词条放在同一行里，即保持行号相同
3. 所有词条须符合 `vue-i18n` 消息语法（字面 `{}` / `|` 须用 `{'{}'}` / `{'|'}` 转义），且中英文同词条的 `{placeholder}` 占位符集合须完全一致
4. 完整编码约定见 `src/dashboard-front/docs/coding-style.md#国际化与静态词条约定`
