# 蓝鲸 API Gateway



## 推荐的包管理器

`pnpm`

## Node.js 版本

使用 Node.js 24 LTS，最低版本为 `24.22.1`。`.nvmrc`、Docker 构建和 CI 当前统一使用 `24.22.1`。

使用 nvm 的开发环境可在本目录执行 `nvm install` 和 `nvm use`；nvm-windows 需执行 `nvm install 24.22.1` 和 `nvm use 24.22.1`。

## 推荐安装的 Agent Skills（可选）

推荐开发者及其 AI Agents 在本机按需安装以下与本仓技术栈匹配的外部技能（非强制，仅作最佳实践与调试参考）：

- **Vue 3 核心**（[vuejs-ai/skills](https://github.com/vuejs-ai/skills)）：`vue-best-practices`、`vue-pinia-best-practices`、`vue-router-best-practices`、`vue-testing-best-practices`、`vue-jsx-best-practices`、`vue-debug-guides`、`create-adaptable-composable`。
- **Vue 生态库 API**（[skilld-dev/vue-ecosystem-skills](https://github.com/skilld-dev/vue-ecosystem-skills)）：`vue-i18n-skilld`（vue-i18n v11）、`vueuse-core-skilld`、`vueuse-components-skilld`（VueUse v15）。
- **构建、样式与测试工具链**（[antfu/skills](https://github.com/antfu/skills)、[currents-dev/playwright-best-practices-skill](https://github.com/currents-dev/playwright-best-practices-skill)）：`vitest`、`vite`、`unocss`、`pnpm`、`playwright-best-practices`。

```bash
# Vue 3 核心（交互式勾选上述建议子集）
npx skills add vuejs-ai/skills -g

# Vue I18n / VueUse 生态（与本仓 vue-i18n 11 / VueUse 15 对齐）
npx skills add skilld-dev/vue-ecosystem-skills@vue-i18n-skilld -g
npx skills add skilld-dev/vue-ecosystem-skills@vueuse-core-skilld -g
npx skills add skilld-dev/vue-ecosystem-skills@vueuse-components-skilld -g

# 构建、样式与测试工具链（按子技能安装，避免与 vuejs-ai/skills 重复）
npx skills add antfu/skills@vitest -g
npx skills add antfu/skills@vite -g
npx skills add antfu/skills@unocss -g
npx skills add antfu/skills@pnpm -g
npx skills add currents-dev/playwright-best-practices-skill@playwright-best-practices -g
```

- 本仓已内置面向本项目的专属 Skills（见 `.agents/skills/` 与 [AGENTS.md](./AGENTS.md#按任务查阅)），克隆仓库即可生效，无需额外安装。
- 若外部技能与本仓规范存在差异，以本目录 [AGENTS.md](./AGENTS.md) 与 [docs/coding-style.md](./docs/coding-style.md) 中的本地约定为准。


