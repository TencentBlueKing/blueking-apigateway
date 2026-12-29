/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 *
 *     http://opensource.org/licenses/MIT
 *
 * Unless required by applicable law or agreed to in writing, software distributed under
 * the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
 * either express or implied. See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * We undertake not to change the open source license (MIT license) applicable
 * to the current version of the project delivered to anyone in the future.
 */

<template>
  <div class="custom-configure-wrapper">
    <div
      v-if="showTitle"
      class="color-#313238 text-16px font-700 pl-24px pt-10px lh-32px"
    >
      {{ t('配置') }}
    </div>
    <BkTab
      v-model:active="manualActiveTab"
      class="server-config-tab flex-1"
      :type="tabType"
      :label-height="tabHeight"
      :border="false"
    >
      <BkTabPanel
        v-for="tab of list"
        :key="tab.name"
        :label="tab.display_name"
        :name="tab.name"
      >
        <template #label>
          <span :title="tab.display_name">{{ tab.display_name }}</span>
        </template>
      </BkTabPanel>
    </BkTab>

    <AgMarkdownViewer
      :markdown-html="selectedConfigContent"
      :install-url="installUrl"
      class="p-16px bg-white ag-mcp-agent-guide"
    />
  </div>
</template>

<script lang="ts" setup>
import { t } from '@/locales';
import type { IMCPAIConfig } from '@/types/mcp-server';
import MarkdownIt from 'markdown-it';
import { highlightCode } from '@/utils/highlight';
import AgMarkdownViewer from '@/components/base/ag-markdown-viewer/Index.vue';

interface IProps {
  tabType?: string
  tabHeight?: number
  showTitle?: boolean
  list?: IMCPAIConfig[]
}

const {
  tabType = 'unborder-card',
  tabHeight = 40,
  showTitle = true,
  list = [],
} = defineProps<IProps>();

const manualActiveTab = ref('');
const installUrl = ref('');

const activeTab = computed(() => {
  if (list.length > 0 && !manualActiveTab.value) {
    return list?.[0]?.name;
  }
  return manualActiveTab.value;
});

const currentTab = computed<IMCPAIConfig | null>(() => {
  if (!activeTab.value) return null;
  return list.find((item: IMCPAIConfig) => item.name === activeTab.value) || null;
});

const selectedConfigContent = computed(() => {
  if (!currentTab.value?.content) return '';
  return md.render(currentTab.value.content);
});

const md = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

watch(currentTab, (newTab) => {
  installUrl.value = newTab?.install_url ?? '';
}, { immediate: true });
</script>

<style lang="scss" scoped>
.custom-configure-wrapper {
  box-sizing: border-box;
  min-width: 0;
  max-width: 100%;
}

.ag-mcp-agent-guide {
  box-sizing: border-box;
  min-width: 0;
  max-width: 100%;

  // 配置内容随面板宽度自适应换行，避免超长键名/地址溢出被裁切
  :deep(.ag-markdown-view) {
    min-width: 0;

    pre {
      box-sizing: border-box;
      max-width: 100%;
      overflow-x: hidden;
      word-break: break-all;
      overflow-wrap: anywhere;
      white-space: pre-wrap;

      code {
        word-break: inherit;
        overflow-wrap: inherit;
        white-space: inherit;
      }
    }
  }
}

:deep(.server-config-tab) {
  .bk-tab-header {
    padding-right: 16px;
    padding-left: 16px;

    // 配置项单行自适应铺满面板宽度，全部完整展示且不换行
    &-nav {
      display: flex;
      flex: 1;
      gap: 8px;
      width: 100%;
      min-width: 0;
      overflow: auto hidden;
      scrollbar-color: var(--ag-border-color) transparent;
      scrollbar-width: thin;

      &::-webkit-scrollbar {
        width: 6px;
        height: 6px;
      }

      &::-webkit-scrollbar-thumb {
        background-color: var(--ag-border-color);
        border-radius: 3px;
      }

      &::-webkit-scrollbar-track {
        background-color: transparent;
        border-radius: 3px;
      }
    }

    &-item {
      flex: 1 0 auto;
      padding: 0 4px;
      white-space: nowrap;
    }
  }

  .bk-tab-content {
    padding: 0;
  }
}
</style>
