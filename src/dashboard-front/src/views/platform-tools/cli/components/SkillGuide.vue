<template>
  <div class="skill-guide">
    <I18nT
      keypath="Skill 是写给 AI Agent 的操作指南。要查蓝鲸命令的用法，直接读 {builtin}。要复用已有的业务流程，从 {market} 搜索并安装。"
      tag="div"
      scope="global"
      class="text-12px lh-20px color-#4d4f56"
    >
      <template #builtin>
        <strong class="guide-strong">{{ t('bk-cli 内置 Skill') }}</strong>
      </template>
      <template #market>
        <strong class="guide-strong">{{ t('网关 Skill 市场') }}</strong>
      </template>
    </I18nT>
    <div class="h-1px bg-#eaebf0" />

    <div class="skill-guide-content">
      <!-- 查看 bk-cli 内置 Skill -->
      <div class="guide-section">
        <div class="section-header">
          <div class="header-icon-wrapper">
            <AgIcon
              class="section-icon"
              name="file"
              size="16"
              color="#3A84FF"
            />
          </div>
          <span class="section-title">{{ t('查看 bk-cli 内置 Skill') }}</span>
          <span class="section-subtitle">{{ t('内置 Skill 随 bk-cli 一起发布，支持离线查阅，无需登录或单独安装。') }}</span>
        </div>

        <AgCodeBlock :code="builtinSkillCode" />

        <I18nT
          keypath="把 {example} 换成列表中的其他 {name}，即可查看对应指南。加上 {flag} 显示 Markdown 原文，省略时返回 JSON。"
          tag="div"
          scope="global"
          class="guide-desc"
        >
          <template #example>
            <code class="inline-code">bk-cli-apigateway</code>
          </template>
          <template #name>
            <code class="inline-code">name</code>
          </template>
          <template #flag>
            <code class="inline-code">--raw</code>
          </template>
        </I18nT>

        <div class="guide-desc">
          {{ t('如果 Agent 能执行终端命令，可以直接把这句话发给它。') }}
        </div>

        <div class="prompt-quote">
          <I18nT
            keypath="请用 {cmd} 读取 {shared} 和 {apigw}，告诉我怎样列出 {gateway} 网关的公开 API。只给出命令，先不要执行。"
            tag="div"
            scope="global"
            class="prompt-quote-text"
          >
            <template #cmd>
              <code class="inline-code">{{ BUILTIN_PROMPT_VARS.cmd }}</code>
            </template>
            <template #shared>
              <code class="inline-code">{{ BUILTIN_PROMPT_VARS.shared }}</code>
            </template>
            <template #apigw>
              <code class="inline-code">{{ BUILTIN_PROMPT_VARS.apigw }}</code>
            </template>
            <template #gateway>
              <code class="inline-code">{{ BUILTIN_PROMPT_VARS.gateway }}</code>
            </template>
          </I18nT>
          <AgCopyButton
            class="shrink-0 mt-2px"
            :source="builtinPromptText"
          />
        </div>
      </div>

      <!-- 从网关 Skill 市场安装 Skill -->
      <div class="guide-section">
        <div class="section-header">
          <div class="header-icon-wrapper">
            <AgIcon
              class="section-icon"
              name="skill-shichang"
              size="16"
              color="#3A84FF"
            />
          </div>
          <span class="section-title">{{ t('从网关 Skill 市场安装 Skill') }}</span>
        </div>

        <I18nT
          keypath="运行 {versionCmd} 确认版本为 {minVersion}，再按本页「{quickStart}」完成「{initContext}」和「{authConfig}」。"
          tag="div"
          scope="global"
          class="guide-desc"
        >
          <template #versionCmd>
            <code class="inline-code">bk-cli version</code>
          </template>
          <template #minVersion>
            <strong class="guide-strong">{{ t('v0.3.1 或更高') }}</strong>
          </template>
          <template #quickStart>
            <BkButton
              class="inline-tab-link"
              theme="primary"
              text
              @click="emit('switch-tab', CLI_TAB_NAME.QUICKSTART)"
            >
              {{ t('快速开始') }}
            </BkButton>
          </template>
          <template #initContext>
            {{ t('初始化上下文') }}
          </template>
          <template #authConfig>
            {{ t('认证配置') }}
          </template>
        </I18nT>

        <div class="steps-wrapper">
          <!-- 1. 搜索 Skill -->
          <div class="step-section">
            <div class="step-header">
              <span class="step-number">1</span>
              <span class="step-title">{{ t('搜索 Skill') }}</span>
            </div>
            <div class="step-body">
              <div class="guide-desc">
                {{ t('以「网关 Skill 创建助手」为例，它能帮你把已经跑通的 API 调用流程整理成可复用的网关 Skill。') }}
              </div>
              <AgCodeBlock :code="SEARCH_SKILL_CODE" />
              <I18nT
                keypath="复制搜索结果中的 {field}，本例为 {example}。查找其他 Skill 时，换个关键词搜索即可。"
                tag="div"
                scope="global"
                class="guide-desc"
              >
                <template #field>
                  <code class="inline-code">skill_id</code>
                </template>
                <template #example>
                  <code class="inline-code">p_bk-apigateway-skill-creator</code>
                </template>
              </I18nT>
            </div>
          </div>

          <!-- 2. 安装到当前项目 -->
          <div class="step-section">
            <div class="step-header">
              <span class="step-number">2</span>
              <span class="step-title">{{ t('安装到当前项目') }}</span>
            </div>
            <div class="step-body">
              <I18nT
                keypath="在项目根目录直接安装，无需先下载 ZIP。把搜索到的 {field} 填在 {prefix} 后面。"
                tag="div"
                scope="global"
                class="guide-desc"
              >
                <template #field>
                  <code class="inline-code">skill_id</code>
                </template>
                <template #prefix>
                  <code class="inline-code">skillhub:</code>
                </template>
              </I18nT>
              <AgCodeBlock :code="INSTALL_SKILL_CODE" />
              <ul class="guide-list">
                <I18nT
                  keypath="使用 {agents} 时，可省略 {flag}，默认安装到 {dir}。"
                  tag="li"
                  scope="global"
                  class="guide-list-item"
                >
                  <template #agents>
                    <strong class="guide-strong">{{ t('Codex、Cursor、Gemini CLI 或 GitHub Copilot') }}</strong>
                  </template>
                  <template #flag>
                    <code class="inline-code">--agent codex</code>
                  </template>
                  <template #dir>
                    <code class="inline-code">.agents/skills/</code>
                  </template>
                </I18nT>
                <I18nT
                  keypath="使用 {agent} 时，将 {from} 换成 {to}，安装到 {dir}。"
                  tag="li"
                  scope="global"
                  class="guide-list-item"
                >
                  <template #agent>
                    <strong class="guide-strong">Claude Code</strong>
                  </template>
                  <template #from>
                    <code class="inline-code">--agent codex</code>
                  </template>
                  <template #to>
                    <code class="inline-code">--agent claude-code</code>
                  </template>
                  <template #dir>
                    <code class="inline-code">.claude/skills/</code>
                  </template>
                </I18nT>
                <I18nT
                  keypath="如需跨项目使用，加上 {flag}，安装到用户主目录下的对应位置。"
                  tag="li"
                  scope="global"
                  class="guide-list-item"
                >
                  <template #flag>
                    <code class="inline-code">--global</code>
                  </template>
                </I18nT>
              </ul>
            </div>
          </div>

          <!-- 3. 确认安装并试用 -->
          <div class="step-section">
            <div class="step-header">
              <span class="step-number">3</span>
              <span class="step-title">{{ t('确认安装并试用') }}</span>
            </div>
            <div class="step-body">
              <I18nT
                keypath="返回结果中，{state} 为 {installed} 表示安装成功，{unchanged} 表示已安装相同内容。打开 {path} 指向的目录即可查看 {file}。"
                tag="div"
                scope="global"
                class="guide-desc"
              >
                <template #state>
                  <code class="inline-code">data.state</code>
                </template>
                <template #installed>
                  <code class="inline-code">installed</code>
                </template>
                <template #unchanged>
                  <code class="inline-code">unchanged</code>
                </template>
                <template #path>
                  <code class="inline-code">data.path</code>
                </template>
                <template #file>
                  <code class="inline-code">SKILL.md</code>
                </template>
              </I18nT>

              <BkAlert
                class="step-alert"
                theme="info"
              >
                <template #title>
                  <I18nT
                    keypath="{cmd} 只列出内置指南，不会显示刚安装的 Skill。"
                    tag="span"
                    scope="global"
                  >
                    <template #cmd>
                      <code class="inline-code">bk-cli skills list</code>
                    </template>
                  </I18nT>
                </template>
              </BkAlert>

              <div class="guide-desc">
                {{ t('在同一项目中打开 Agent，试试这条指令。') }}
              </div>

              <div class="prompt-quote">
                <I18nT
                  keypath="请用「网关 Skill 创建助手」把查询 {gateway} 网关公开 API 的流程做成一个 Skill。先给我看方案，等我确认后再生成文件。"
                  tag="div"
                  scope="global"
                  class="prompt-quote-text"
                >
                  <template #gateway>
                    <code class="inline-code">{{ MARKET_PROMPT_VARS.gateway }}</code>
                  </template>
                </I18nT>
                <AgCopyButton
                  class="shrink-0 mt-2px"
                  :source="marketPromptText"
                />
              </div>

              <I18nT
                keypath="搜索和下载无需单独申请接口权限。执行 Skill 时，请根据搜索结果中的 {gatewaysField} 和 {skillFile} 确认所需的 API 权限。"
                tag="div"
                scope="global"
                class="guide-desc"
              >
                <template #gatewaysField>
                  <code class="inline-code">related_gateways</code>
                </template>
                <template #skillFile>
                  <code class="inline-code">SKILL.md</code>
                </template>
              </I18nT>
            </div>
          </div>
        </div>
      </div>

      <!-- 其他安装方式（可选） -->
      <div class="guide-section">
        <div class="section-header">
          <div class="header-icon-wrapper">
            <AgIcon
              class="section-icon"
              name="download"
              size="16"
              color="#3A84FF"
            />
          </div>
          <span class="section-title">{{ t('其他安装方式（可选）') }}</span>
        </div>

        <div class="sub-section">
          <div class="sub-title">
            {{ t('下载 ZIP 后离线安装') }}
          </div>
          <div class="guide-desc">
            {{ t('在已登录的机器上下载 ZIP。') }}
          </div>
          <AgCodeBlock :code="DOWNLOAD_ZIP_CODE" />
          <div class="guide-desc">
            {{ t('将 ZIP 复制到目标项目根目录，在该目录下执行安装。') }}
          </div>
          <AgCodeBlock :code="INSTALL_ZIP_CODE" />
        </div>

        <div class="sub-section">
          <div class="sub-title">
            {{ t('从 GitHub 安装 bk-cli 的完整 Skill') }}
          </div>
          <I18nT
            keypath="如果希望 Agent 从项目目录加载 bk-cli 的指南，先确保本机已安装 Git，再用 {flag} 选择一个 Skill。下面以通用指南为例。"
            tag="div"
            scope="global"
            class="guide-desc"
          >
            <template #flag>
              <code class="inline-code">--skill</code>
            </template>
          </I18nT>
          <AgCodeBlock :code="INSTALL_GITHUB_SKILL_CODE" />
        </div>

        <I18nT
          keypath="更多用法见 {dirLink} 和 {faqLink}。"
          tag="div"
          scope="global"
          class="guide-desc"
        >
          <template #dirLink>
            <BkLink
              class="inline-doc-link"
              theme="primary"
              :href="SKILL_DIR_URL"
              target="_blank"
              @click.prevent="openExternalLink(SKILL_DIR_URL)"
            >
              {{ t('bk-cli Skill 目录') }}
            </BkLink>
          </template>
          <template #faqLink>
            <BkLink
              class="inline-doc-link"
              theme="primary"
              :href="SKILL_FAQ_URL"
              target="_blank"
              @click.prevent="openExternalLink(SKILL_FAQ_URL)"
            >
              {{ t('Skill 使用指南与常见问题') }}
            </BkLink>
          </template>
        </I18nT>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { I18nT } from 'vue-i18n';
import AgCodeBlock from '@/components/base/ag-code-block/Index.vue';
import { openExternalLink } from '@/utils/safe-open';
import { CLI_TAB_NAME, type CliTabName } from '../constants';

const emit = defineEmits<{
  'switch-tab': [tabName: CliTabName]
}>();

const { t } = useI18n();

const SEARCH_SKILL_CODE = 'bk-cli skills search --keyword skill-creator';
const INSTALL_SKILL_CODE = 'bk-cli skills install skillhub:p_bk-apigateway-skill-creator --agent codex';
const DOWNLOAD_ZIP_CODE = 'bk-cli skills download --skill_id p_bk-apigateway-skill-creator --output ./creator.zip';
const INSTALL_ZIP_CODE = 'bk-cli skills install ./creator.zip --agent codex';
const INSTALL_GITHUB_SKILL_CODE = 'bk-cli skills install TencentBlueKing/bk-cli --skill bk-cli-shared --agent codex';
const SKILL_DIR_URL = 'https://github.com/TencentBlueKing/bk-cli/tree/master/skills';
const SKILL_FAQ_URL = 'https://github.com/TencentBlueKing/bk-cli/blob/master/skills/bk-cli-skills/SKILL.md';

const BUILTIN_PROMPT_VARS = {
  cmd: 'bk-cli skills read',
  shared: 'bk-cli-shared',
  apigw: 'bk-cli-apigateway',
  gateway: 'bk-iam',
} as const;

const MARKET_PROMPT_VARS = {
  gateway: 'bk-iam',
} as const;

const wrapBackticks = <T extends Record<string, string>>(vars: T) => Object.fromEntries(
  Object.entries(vars).map(([key, value]) => [key, `\`${value}\``]),
) as Record<keyof T, string>;

const builtinSkillCode = computed(() => `# ${t('列出内置 Skill，查看名称和用途')}
bk-cli skills list

# ${t('查看通用指南，了解如何登录、切换环境和排查错误')}
bk-cli skills read bk-cli-shared --raw

# ${t('查看 API 网关指南，了解如何查找网关和接口')}
bk-cli skills read bk-cli-apigateway --raw`);

const builtinPromptText = computed(() => t(
  '请用 {cmd} 读取 {shared} 和 {apigw}，告诉我怎样列出 {gateway} 网关的公开 API。只给出命令，先不要执行。',
  wrapBackticks(BUILTIN_PROMPT_VARS),
));

const marketPromptText = computed(() => t(
  '请用「网关 Skill 创建助手」把查询 {gateway} 网关公开 API 的流程做成一个 Skill。先给我看方案，等我确认后再生成文件。',
  wrapBackticks(MARKET_PROMPT_VARS),
));
</script>

<style scoped lang="scss">
.skill-guide {
  display: flex;
  flex-direction: column;
  gap: 16px;
  font-size: var(--ag-font-size-xs);

  .guide-strong {
    font-weight: 700;
    color: var(--ag-text-primary);
  }

  .inline-code {
    padding: 1px 6px;
    margin: 0 2px;
    font-family: var(--ag-font-family-mono);
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-primary);
    background: var(--ag-bg-hover);
    border-radius: var(--ag-radius-sm);
  }

  .inline-tab-link {
    font-size: inherit;
    line-height: inherit;
    vertical-align: baseline;
  }

  .inline-doc-link {
    font-size: var(--ag-font-size-xs);
    vertical-align: baseline;
  }

  .skill-guide-content {
    display: flex;
    flex-direction: column;
    gap: 24px;
  }

  .guide-section {
    display: flex;
    flex-direction: column;
    gap: 12px;

    .section-header {
      display: flex;
      gap: 8px;
      align-items: center;
      min-height: 24px;

      .header-icon-wrapper {
        display: flex;
        flex-shrink: 0;
        align-items: center;
        justify-content: center;
        width: 24px;
        height: 24px;
        color: var(--ag-color-primary);
        background: var(--ag-color-primary-light);
        border-radius: var(--ag-radius-full);

        .section-icon {
          width: 16px;
          height: 16px;
        }
      }

      .section-title {
        font-weight: 700;
        line-height: 20px;
        color: var(--ag-text-primary);
      }

      .section-subtitle {
        line-height: 20px;
        color: var(--ag-text-muted);
      }
    }
  }

  .guide-desc {
    line-height: 20px;
    color: var(--ag-text-secondary);
  }

  .prompt-quote {
    display: flex;
    gap: 12px;
    align-items: flex-start;
    justify-content: space-between;
    padding: 12px 16px;
    line-height: 20px;
    color: var(--ag-text-secondary);
    background: var(--ag-bg-page);
    border-left: 3px solid var(--ag-color-primary);
    border-radius: 0 var(--ag-radius-sm) var(--ag-radius-sm) 0;

    .prompt-quote-text {
      min-width: 0;
    }
  }

  .steps-wrapper {
    display: flex;
    flex-direction: column;
    gap: 16px;
    margin-top: 4px;

    .step-section {
      position: relative;

      &::before {
        position: absolute;
        top: 32px;
        bottom: 8px;
        left: 12px;
        content: '';
        border-left: 1px solid var(--ag-border-color);
      }

      .step-header {
        display: flex;
        gap: 8px;
        align-items: center;
        height: 24px;

        .step-number {
          display: inline-flex;
          flex-shrink: 0;
          align-items: center;
          justify-content: center;
          width: 24px;
          height: 24px;
          font-family: Arial, sans-serif;
          font-size: var(--ag-font-size-base);
          line-height: 22px;
          color: var(--ag-color-primary-hover);
          background: var(--ag-color-primary-light);
          border-radius: var(--ag-radius-full);
        }

        .step-title {
          font-weight: 700;
          line-height: 20px;
          color: var(--ag-text-primary);
        }
      }

      .step-body {
        display: flex;
        flex-direction: column;
        gap: 12px;
        padding: 8px 0 8px 32px;
      }

      .step-alert {
        :deep(.bk-alert-wraper) {
          align-items: flex-start;
          padding: 6px 12px;
        }

        :deep(.bk-alert-icon-info) {
          margin-top: 2px;
        }

        :deep(.bk-alert-title) {
          font-size: var(--ag-font-size-xs);
          line-height: 20px;
        }
      }
    }
  }

  .guide-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 0;
    margin: 0;
    list-style: none;

    .guide-list-item {
      position: relative;
      padding-left: 12px;
      line-height: 20px;
      color: var(--ag-text-secondary);

      &::before {
        position: absolute;
        top: 8px;
        left: 0;
        width: 4px;
        height: 4px;
        content: '';
        background: var(--ag-text-muted);
        border-radius: var(--ag-radius-full);
      }
    }
  }

  .sub-section {
    display: flex;
    flex-direction: column;
    gap: 12px;

    .sub-title {
      font-weight: 700;
      line-height: 20px;
      color: var(--ag-text-primary);
    }
  }
}
</style>
