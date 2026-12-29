/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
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
  <div
    ref="mcpPromptRef"
    class="mcp-prompt-wrapper"
  >
    <BkResizeLayout
      :border="false"
      :min="293"
      initial-divide="293px"
      placement="left"
      collapsible
      @collapse-change="handlePromptCollapseChange"
    >
      <template #aside>
        <div
          class="left-aside-wrap"
          :class="promptCollapseMargin"
        >
          <main class="mcp-prompt-list custom-scroll-bar">
            <div
              v-for="prompt in promptList"
              :key="prompt.id"
              :class="{ active: prompt.id === curPromptData?.id }"
              class="flex items-center justify-between color-#4d4f56 prompt-item"
              @click="handlePromptClick(prompt)"
            >
              <div
                v-bk-tooltips="{
                  placement:'top',
                  content: `${prompt.name} (${prompt.code})`,
                  disabled: !prompt.isOverflow,
                }"
                class="truncate color-#4d4f56 text-12px mr-4px prompt-item-name"
                @mouseenter="(e: MouseEvent) => handlePromptMouseenter(e, prompt)"
                @mouseleave="() => handlePromptMouseleave(prompt)"
              >
                <span>{{ prompt.name }}</span>
                <span class="ml-4px">({{ prompt.code }})</span>
              </div>
              <BkTag
                :theme="prompt.is_public ? 'success' : 'warning'"
              >
                {{ prompt.is_public ? t('公开') : t('私有') }}
              </BkTag>
            </div>
          </main>
        </div>
      </template>
      <template #main>
        <BkLoading
          :loading="promptDetailLoading"
          class="main-content-loading"
        >
          <div class="w-full main-content-wrap">
            <div
              v-if="Object.keys(curPromptData)?.length"
              class="w-full p-16px pb-8px prompt-detail-content"
            >
              <div class="flex items-center gap-4px">
                <div class="min-w-0 flex text-14px font-700 color-#4d4f56">
                  <div
                    v-bk-tooltips="{
                      placement:'top',
                      content: `${curPromptData.name} (${curPromptData.code})`,
                      disabled: !curPromptData.isOverflow,
                    }"
                    class="w-full truncate"
                    @mouseenter="(e: MouseEvent) => handlePromptMouseenter(e, curPromptData)"
                    @mouseleave="() => handlePromptMouseleave(curPromptData)"
                  >
                    <span>{{ curPromptData?.name ?? '--' }}</span>
                    <span class="ml-8px">
                      ({{ curPromptData?.code ?? '--' }})
                    </span>
                  </div>
                </div>
                <div class="flex-shrink-0">
                  <BkTag
                    :theme="curPromptData?.is_public ? 'success' : 'warning'"
                  >
                    {{ curPromptData?.is_public ? t('公开') : t('私有') }}
                  </BkTag>
                </div>
              </div>
              <AgExpandableText
                v-if="curPromptData?.content?.length"
                class="mt-12px lh-22px text-14px gap-16px"
                :dynamic-max-height="500"
              >
                <template #description>
                  <code
                    v-bk-xss-html="curPromptData?.content"
                    class="color-#4d4f56 break-all whitespace-pre-line font-unset"
                  />
                </template>
              </AgExpandableText>
              <div
                v-if="curPromptData?.labels?.length"
                class="mt-16px"
              >
                <BkTag
                  v-for="label of curPromptData?.labels"
                  :key="label"
                  class="mr-4px mb-8px"
                >
                  {{ label }}
                </BkTag>
              </div>
            </div>
          </div>
        </BkLoading>
      </template>
    </BkResizeLayout>
  </div>
</template>

<script lang="ts" setup>
import { getServer } from '@/services/source/gateway/mcp-server/server';
import type { IMCPServerPrompt } from '@/types/mcp-server';
import AgExpandableText from '@/components/base/ag-expandable-text/Index.vue';

type MCPServerType = Awaited<ReturnType<typeof getServer>>;

interface IProps {
  server: MCPServerType
}

const { server } = defineProps<IProps>();

const emit = defineEmits<{ 'update-count': [count: number] }>();

const { t } = useI18n();

const mcpPromptRef = useTemplateRef<HTMLDivElement>('mcpPromptRef');
const curPromptData = ref<IMCPServerPrompt>({} as IMCPServerPrompt);
const promptCollapseMargin = ref('mt-16px');
const promptDetailLoading = ref(false);

const promptList = computed<IMCPServerPrompt[]>(() => {
  const results = (server?.prompts ?? []) as IMCPServerPrompt[];
  if (results.length) {
    curPromptData.value = results?.[0] as IMCPServerPrompt;
    emit('update-count', results.length);
  }
  return results;
});

const handlePromptCollapseChange = (isCollapse: boolean) => {
  if (isCollapse) {
    promptCollapseMargin.value = 'hidden mt-0';
  }
  else {
    promptCollapseMargin.value = 'mt-16px';
  }
};

const handlePromptClick = (row: IMCPServerPrompt) => {
  promptDetailLoading.value = true;
  const isRepeat = `${curPromptData.value.id}&${curPromptData.value.code}` === `${row.id}&${row.code}`;
  if (!isRepeat) {
    curPromptData.value = row;
  }
  // 增加个loading效果增加页面美化
  setTimeout(() => {
    promptDetailLoading.value = false;
  }, 300);
};

const handlePromptMouseenter = (e: MouseEvent, row: IMCPServerPrompt) => {
  const cell = (e.target as HTMLElement).closest('.truncate');
  if (cell) {
    row.isOverflow = cell.scrollWidth > cell.clientWidth;
  }
};

const handlePromptMouseleave = (row: IMCPServerPrompt) => {
  delete row.isOverflow;
};
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.mcp-prompt-wrapper {
  display: flex;
  flex: 1;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  box-shadow: var(--ag-shadow-card);

  :deep(.bk-resize-layout-left > .bk-resize-layout-aside .bk-resize-layout-aside-content) {
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  .left-aside-wrap {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-height: 0;
    overflow: hidden;
    background-color: var(--ag-bg-surface);
    border-radius: var(--ag-radius-sm);

    &.hidden {
      display: none;
    }

    .mcp-prompt-list {
      flex: 1;
      min-height: 0;
      overflow-y: auto;

      .prompt-item {
        height: 32px;
        padding: 0 24px;
        line-height: 32px;

        &:hover,
        &.active {
          cursor: pointer;
          background-color: var(--ag-color-primary-lighter);
        }

        &.active {
          .prompt-item-name {
            color: var(--ag-color-primary);
          }
        }
      }
    }
  }

  .main-content-loading {
    box-sizing: border-box;
    height: 100%;
    padding: 16px 24px;
  }

  .main-content-wrap {
    box-sizing: border-box;
    height: 100%;
    min-height: 0;
    overflow-y: auto;

    .prompt-detail-content {
      color: var(--ag-text-secondary);
      border: 1px solid var(--ag-border-color);
      border-radius: var(--ag-radius-sm);

      &:hover {
        cursor: pointer;
        box-shadow: var(--ag-shadow-card);
      }
    }
  }
}

.custom-scroll-bar {
  @include custom-scrollbar($horizontal: true);

  &::-webkit-scrollbar-track {
    background: transparent;
  }
}

:deep(.bk-resize-layout.bk-resize-layout-left) {
  flex: 1;
  min-height: 0;
}

// 折叠按钮不绘制灰底，避免与分割线/滚动条形成双竖条

:deep(.bk-resize-layout > .bk-resize-layout-aside .bk-resize-collapse) {
  color: var(--ag-text-muted);
  background-color: transparent;
  border-radius: 0;

  &:hover {
    color: var(--ag-color-primary);
    background-color: transparent;
  }

  svg {
    width: 16px !important;
    height: 16px !important;
  }
}
</style>
