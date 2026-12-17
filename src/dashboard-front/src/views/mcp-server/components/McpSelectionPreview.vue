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
  <div
    class="px-24px py-16px result-preview"
    :style="{ width: previewWidth }"
  >
    <div class="min-h-0 flex-1 flex flex-col">
      <div class="header-title-wrapper">
        <div class="font-bold color-#4d4f56 text-14px lh-22px">
          {{ t('结果预览') }}
        </div>
        <BkButton
          text
          theme="primary"
          :disabled="!selections.length"
          @click="emit('clear')"
        >
          {{ t('清空') }}
        </BkButton>
      </div>
      <div
        v-if="selections.length"
        class="sticky top-0 result-preview-list"
        :style="previewListStyle"
      >
        <div
          v-for="selection in selections"
          :key="selection.id ?? selection.name"
          class="list-main"
        >
          <div class="list-item">
            <div class="list-item-content">
              <div
                v-bk-tooltips="{
                  placement:'top',
                  content: selection.tool_name || selection.name,
                  disabled: !isOverflow
                }"
                class="truncate name"
                @mouseenter="(e: MouseEvent) => handleMouseenter(e)"
                @mouseleave="handleMouseleave"
              >
                {{ selection.tool_name || selection.name }}
              </div>
              <div
                v-if="activeTab === 'prompt' || isEnabledOAuth"
                class="list-tags"
              >
                <BkTag
                  v-if="activeTab === 'prompt'"
                  :theme="selection.is_public ? 'success' : 'warning'"
                >
                  {{ selection.is_public ? t('公开') : t('私有') }}
                </BkTag>
                <template v-if="activeTab === 'tool' && isEnabledOAuth">
                  <BkTag
                    v-if="getMcpToolAuthConfig(selection).auth_verified_required"
                    theme="info"
                  >
                    {{ t('用户态') }}
                  </BkTag>
                  <template v-if="getMcpToolAuthConfig(selection).app_verified_required">
                    <BkTag theme="warning">
                      {{ t('应用态') }}
                    </BkTag>
                    <BkTag theme="danger">
                      <template #icon>
                        <AgIcon name="zhiming" />
                      </template>
                      {{ t('风险') }}
                    </BkTag>
                  </template>
                </template>
              </div>
            </div>
            <AgIcon
              class="delete-icon"
              name="icon-close"
              size="20"
              @click="emit('remove', selection)"
            />
          </div>
        </div>
      </div>
      <AgTableEmpty
        v-else
        class="h-[calc(100%-50px)]"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { Tag as BkTag } from 'bkui-vue';
import type { IMCPSelections, IMCPTabType } from '@/types/mcp-server';
import { t } from '@/locales';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import { getMcpToolAuthConfig } from '@/views/mcp-server/components/mcp-server-tool-auth';

interface IProps {
  activeTab: IMCPTabType
  selections: IMCPSelections[]
  isEnabledOAuth: boolean
  previewWidth?: string
  previewListStyle?: Record<string, string>
}

const {
  activeTab,
  selections,
  isEnabledOAuth,
  previewWidth = '100%',
  previewListStyle = {},
} = defineProps<IProps>();

const emit = defineEmits<{
  remove: [selection: IMCPSelections]
  clear: []
}>();

const isOverflow = ref(false);

const handleMouseenter = (e: MouseEvent) => {
  const cell = (e.target as HTMLElement).closest('.truncate');
  if (cell) {
    isOverflow.value = cell.scrollWidth > cell.clientWidth;
  }
};

const handleMouseleave = () => {
  isOverflow.value = false;
};
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.result-preview {
  display: flex;
  flex-direction: column;
  height: 100%;

  .header-title-wrapper {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 16px;
    font-size: var(--ag-font-size-base);

    .name {
      font-weight: 700;
      color: var(--ag-text-secondary);
    }
  }

  &-list {
    flex: 1;
    min-height: 0;
    overflow: hidden auto;

    @include custom-scrollbar;

    .list-main {
      .list-item {
        display: flex;
        gap: 8px;
        align-items: center;
        min-height: 32px;
        padding: 6px 8px 6px 10px;
        margin-bottom: 4px;
        background-color: var(--ag-bg-surface);
        border-radius: var(--ag-radius-sm);

        .list-item-content {
          display: flex;
          flex: 1;
          flex-wrap: nowrap;
          gap: 6px;
          align-items: center;
          min-width: 0;
        }

        .name {
          flex: 1;
          min-width: 0;
          max-width: 100%;
          font-size: var(--ag-font-size-xs);
          line-height: 20px;
          color: var(--ag-text-secondary);
        }

        .list-tags {
          display: flex;
          flex-shrink: 0;
          flex-wrap: nowrap;
          gap: 4px;
          align-items: center;
        }

        .delete-icon {
          flex-shrink: 0;
          color: var(--ag-text-disabled);
          cursor: pointer;
          transition: color var(--ag-transition-base);

          &:hover {
            color: var(--ag-color-primary);
          }
        }
      }
    }
  }
}
</style>
