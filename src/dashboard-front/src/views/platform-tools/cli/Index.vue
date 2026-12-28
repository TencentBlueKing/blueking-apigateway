<template>
  <div class="platform-tools-cli-page-content">
    <!-- 顶部横幅 -->
    <div class="cli-banner">
      <div class="banner-left">
        <img
          class="banner-logo"
          :src="mainLogo"
          alt=""
        >
        <div class="banner-info">
          <div class="banner-title">
            bk-cli
          </div>
          <div class="banner-desc">
            {{ t('面向 Agent 和自动化场景的命令行工具，自动发现蓝鲸体系内所有公开 API，天然支持跨网关 API 发现和调用') }}
          </div>
        </div>
      </div>
      <div class="shrink-0 ml-24px">
        <AgIconButton
          class="w-110px"
          theme="primary"
          icon="link"
          @click="openDetailUrl"
        >
          {{ t('查看详情') }}
        </AgIconButton>
      </div>
    </div>

    <!-- 特性卡片 -->
    <div class="feature-cards">
      <div class="feature-card">
        <div class="feature-heading">
          <img
            class="feature-icon"
            :src="agentLogo"
            alt=""
          >
          <div class="feature-title">
            {{ t('Agent 原生设计') }}
          </div>
        </div>
        <div class="feature-desc">
          {{ t('零交互、非阻塞、可预测。统一错误码和输出结构，Agent 可用固定逻辑解析所有响应') }}
        </div>
      </div>
      <div class="feature-card">
        <div class="feature-heading">
          <img
            class="feature-icon"
            :src="crossGatewayLogo"
            alt=""
          >
          <div class="feature-title">
            {{ t('跨网关编排') }}
          </div>
        </div>
        <div class="feature-desc">
          {{ t('天然支持跨网关 API 发现和调用。查主机、跑脚本、看告警，一个 CLI 打通多个系统') }}
        </div>
      </div>
      <div class="feature-card">
        <div class="feature-heading">
          <img
            class="feature-icon"
            :src="skillLogo"
            alt=""
          >
          <div class="feature-title">
            Skill
          </div>
        </div>
        <div class="feature-desc">
          {{ t('内置蓝鲸核心系统 Agent Skill，支持检索与安装网关 Skill，让 Agent 开箱即用') }}
        </div>
      </div>
    </div>

    <!-- 安全与风险提示 -->
    <BkAlert
      class="risk-notice"
      theme="warning"
      closable
    >
      <template #title>
        <div class="font-bold">
          {{ t('安全与风险提示（使用前必读）') }}
        </div>
        <div class="notice-list">
          <div class="notice-item">
            {{ t('本工具可供 AI Agent 调用以自动化操作蓝鲸所有平台，存在模型幻觉、执行不可控、提示词注入等固有风险') }}
          </div>
          <div class="notice-item">
            {{ t('配置应用和用户凭证后，AI Agent 将以您的用户身份在授权范围内执行操作，可能导致敏感数据泄露、越权操作等高风险后果，请您谨慎操作和使用') }}
          </div>
          <div class="notice-item highlight">
            {{ t('建议为 cli 申请单独的应用 ID 和 access_token，避免使用具有高权限的凭证') }}
          </div>
        </div>
      </template>
    </BkAlert>

    <div
      ref="tabWrapperRef"
      class="tab-wrapper"
    >
      <BkTab
        v-model:active="activeTab"
        class="main-tabs"
        type="unborder-card"
        :label-height="42"
      >
        <BkTabPanel
          :name="CLI_TAB_NAME.OVERVIEW"
          :label="t('功能概览')"
        >
          <FunctionOverview />
        </BkTabPanel>
        <BkTabPanel
          :name="CLI_TAB_NAME.QUICKSTART"
          :label="t('快速开始')"
        >
          <QuickStart />
        </BkTabPanel>
        <BkTabPanel
          :name="CLI_TAB_NAME.ADVANCED"
          :label="t('进阶用法')"
        >
          <AdvancedUsage />
        </BkTabPanel>
        <BkTabPanel
          :name="CLI_TAB_NAME.SKILL_GUIDE"
          :label="t('Skill 使用指南')"
        >
          <SkillGuide @switch-tab="activeTab = $event" />
        </BkTabPanel>
      </BkTab>
    </div>
  </div>
</template>

<script setup lang="ts">
import { openExternalLink } from '@/utils/safe-open';
import { CLI_TAB_NAME, type CliTabName } from './constants';
import AdvancedUsage from './components/AdvancedUsage.vue';
import FunctionOverview from './components/FunctionOverview.vue';
import QuickStart from './components/QuickStart.vue';
import SkillGuide from './components/SkillGuide.vue';
import agentLogo from '@/images/bk-cli/agent.png';
import crossGatewayLogo from '@/images/bk-cli/cross-gateway.png';
import mainLogo from '@/images/bk-cli/main-logo.webp';
import skillLogo from '@/images/bk-cli/skill.png';
import { useEnv } from '@/stores/useEnv';

const { t } = useI18n();
const envStore = useEnv();

const tabWrapperRef = useTemplateRef<HTMLElement>('tabWrapperRef');

const activeTab = shallowRef<CliTabName>(CLI_TAB_NAME.OVERVIEW);

const openDetailUrl = () => {
  openExternalLink(envStore.env.CLI.DETAIL_URL, '_blank');
};

// 查找最近的可滚动祖先元素（页面在不同入口下的滚动容器不同）
const getScrollContainer = (el: HTMLElement) => {
  let parent = el.parentElement;
  while (parent) {
    const { overflowY } = window.getComputedStyle(parent);
    if (['auto', 'scroll', 'overlay'].includes(overflowY) && parent.scrollHeight > parent.clientHeight) {
      return parent;
    }
    parent = parent.parentElement;
  }
  return null;
};

// tab 头已吸顶时，切换 tab 后滚回 tab 区域起点，保证新内容从头开始展示
const scrollToTabTop = () => {
  const wrapper = tabWrapperRef.value;
  if (!wrapper) {
    return;
  }
  const container = getScrollContainer(wrapper);
  if (!container) {
    return;
  }
  const offset = wrapper.getBoundingClientRect().top - container.getBoundingClientRect().top;
  if (offset < 0) {
    container.scrollTop += offset;
  }
};

watch(activeTab, scrollToTabTop, { flush: 'post' });

</script>

<style lang="scss" scoped>
.platform-tools-cli-page-content {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
  padding: 24px;

  .cli-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    height: 108px;
    padding: 24px;
    background: var(--ag-bg-surface);
    border-radius: var(--ag-radius-md);
    box-shadow: var(--ag-shadow-card);

    .banner-left {
      display: flex;
      gap: 12px;
      align-items: center;
      min-width: 0;
    }

    .banner-logo {
      display: block;
      flex-shrink: 0;
      width: 64px;
      height: 64px;
    }

    .banner-info {
      min-width: 0;

      .banner-title {
        font-size: var(--ag-font-size-md);
        font-weight: 700;
        line-height: 24px;
        color: var(--ag-text-primary);
      }

      .banner-desc {
        margin-top: 4px;
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
        color: var(--ag-text-secondary);
      }
    }
  }

  .feature-cards {
    display: flex;
    gap: 16px;

    .feature-card {
      display: flex;
      flex: 1;
      flex-direction: column;
      justify-content: flex-start;
      min-width: 0;
      min-height: 152px;
      padding: 24px;
      background: var(--ag-bg-surface);
      border-radius: var(--ag-radius-md);
      box-shadow: var(--ag-shadow-card);

      .feature-heading {
        display: flex;
        gap: 16px;
        align-items: center;
      }

      .feature-icon {
        display: block;
        flex-shrink: 0;
        width: 48px;
        height: 48px;
      }

      .feature-title {
        font-size: var(--ag-font-size-base);
        font-weight: 700;
        line-height: 22px;
        color: var(--ag-text-primary);
      }

      .feature-desc {
        margin-top: 16px;
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
        color: var(--ag-text-secondary);
      }
    }
  }

  .risk-notice {
    color: #f59500;
    background: #fdf4e8;
    border-color: #fce5c0;
    border-radius: var(--ag-radius-md);
    box-shadow: 0 2px 2px 0 #1919290d;

    :deep(.bk-alert-wraper) {
      align-items: flex-start;
      padding: 16px;
    }

    :deep(.bk-alert-icon-info) {
      margin-top: 2px;
      color: #f59500;
    }

    :deep(.bk-alert-title) {
      line-height: 20px;
    }

    :deep(.bk-alert-close) {
      color: #f59500;
    }

    .notice-list {
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin-top: 10px;
    }

    .notice-item {
      position: relative;
      padding-left: 12px;
      font-size: var(--ag-font-size-xs);
      line-height: 20px;

      &::before {
        position: absolute;
        top: 7px;
        left: 0;
        width: 6px;
        height: 6px;
        content: '';
        background: currentcolor;
        border-radius: var(--ag-radius-full);
      }

      &.highlight {
        font-weight: 700;
      }
    }
  }

  .tab-wrapper {
    background: var(--ag-bg-surface);
    border-radius: var(--ag-radius-md);
    box-shadow: 0 2px 2px 0 #1919290d;

    :deep(.main-tabs > .bk-tab-header) {
      position: sticky;
      top: 0;
      z-index: 10;
      padding: 0 24px;
      background: var(--ag-bg-surface);
      border-radius: var(--ag-radius-md) var(--ag-radius-md) 0 0;
    }

    :deep(.main-tabs > .bk-tab-header .bk-tab-header-item) {
      padding: 0;
      margin-right: 32px;
      font-size: var(--ag-font-size-base);

      &:last-child {
        margin-right: 0;
      }
    }

    :deep(.main-tabs > .bk-tab-content) {
      padding: 16px 24px 24px;
    }
  }
}
</style>
