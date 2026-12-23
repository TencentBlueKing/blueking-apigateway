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
  <div class="w-full flex items-center gap-12px mcp-server-top-bar">
    <!-- 新建按钮模板 -->
    <slot name="mcpServerBtn" />
    <BkPopover
      v-if="showBatchCopy"
      placement="top"
      :content="t('请先在下方卡片左上角 勾选 至少1个 MCP Server, 然后即可点击此按钮进行批量复制。')"
      :popover-delay="0"
      :disabled="Boolean(selections?.size)"
    >
      <BkButton
        :disabled="!selections?.size"
        @click="handleBatchCopy"
      >
        <AgIcon
          name="copy"
          class="mr-4px"
        />
        {{ t("批量复制") }}
      </BkButton>
    </BkPopover>
    <!-- tab选项模板：默认用 tabs prop 渲染，也可通过插槽完全自定义 -->
    <slot name="mcpServerTab">
      <div
        v-if="tabs?.length"
        class="mcp-server-tab"
      >
        <div
          v-for="tab of tabs"
          :key="tab.id"
          class="mcp-server-tab-item"
          :class="{ 'is-active': tab.id === activeTab }"
          @click.stop="emit('tab-change', tab.id)"
        >
          <span>{{ tab.label }}</span>
          <span
            v-if="Boolean(tab.count) && showCount"
            class="seg-count"
          >
            {{ tab.count }}
          </span>
        </div>
      </div>
    </slot>
    <!-- 搜索组件 -->
    <div class="flex-1">
      <slot name="customSearch" />
      <BkSearchSelect
        v-if="!slots?.customSearch"
        v-model="searchValue"
        class="bg-white"
        :data="searchData"
        :placeholder="placeholder"
        value-split-code="+"
        value-behavior="need-key"
        unique-select
      />
    </div>
    <!-- 自定义筛选（如 MCP 市场环境筛选） -->
    <slot name="customFilter" />
    <!-- 发布时间 -->
    <div
      v-if="isShowPublishTime"
    >
      <BkSelect
        v-model="publishTime"
        :input-search="false"
        :multiple="false"
        @toggle="handlePublishToggle"
        @change="handleSortChange"
      >
        <template #trigger="{ selected }">
          <BkButton class="flex items-center justify-between p-8px!">
            <div class="flex items-center justify-around">
              <AgIcon
                name="paixu"
                size="16"
                class="icon-ag-paixu mr-8px"
              />
              <div class="text-12px">
                {{ selected?.[0]?.label }}
              </div>
            </div>
            <AgIcon
              name="down-small"
              class="apigateway-select-icon color-#979ba5 ml-10px"
              :class="[{ 'is-open': isOpen }]"
            />
          </BkButton>
        </template>
        <BkOption
          v-for="item of publishTimeDropData"
          :id="item.value"
          :key="item.value"
          :name="item.label"
        />
      </BkSelect>
    </div>
    <!-- mcp视图切换 -->
    <slot name="mcpServerPreview" />
  </div>
</template>

<script lang="ts" setup>
import { t } from '@/locales';
import type { ISearchItem, ISearchValue } from 'bkui-vue/lib/search-select/utils';
import type { IMCPServerWithUIState } from '@/types/mcp-server';
import type { IMarketplaceItemWithUIState } from '@/types/mcp-marketplace';
import type { Component } from 'vue';
import { SearchSelect } from 'bkui-vue';

export interface IMarketToolbarTab {
  id: string
  label: string
  count?: number | string
}

export interface IMarketToolbarSortOption {
  label: string
  value: string
}

interface IProps {
  placeholder?: string
  isShowPublishTime?: boolean
  searchData?: ISearchItem[]
  selections?: Map<string | number, IMCPServerWithUIState | IMarketplaceItemWithUIState>
  showBatchCopy?: boolean
  // 是否显展示tab数量
  showCount?: boolean
  // 内置 tab：传入后自动渲染，无需再用 #mcpServerTab 插槽
  tabs?: IMarketToolbarTab[]
  activeTab?: string
  // 排序选项，不传时使用 MCP 市场的默认选项
  sortOptions?: IMarketToolbarSortOption[]
}

interface IEmits {
  'sort-change': [sort: string]
  'batch-copy': [void]
  'tab-change': [id: string]
}

const searchValue = defineModel<ISearchValue[]>('searchValue');

const publishTime = defineModel<string>('publishTime', { default: '-updated_time' });

const {
  placeholder = '',
  isShowPublishTime = true,
  searchData = [],
  showBatchCopy = true,
  // 是否显示tab数量
  showCount = false,
  selections = undefined,
  tabs = undefined,
  activeTab = undefined,
  sortOptions = undefined,
} = defineProps<IProps>();

const emit = defineEmits<IEmits>();

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkSearchSelect: Component = SearchSelect;

const slots = useSlots();

const isOpen = ref(false);

// 发布时间选项
const publishTimeDropData = ref<IMarketToolbarSortOption[]>(
  sortOptions?.length
    ? sortOptions
    : [
      {
        label: t('发布时间'),
        value: '-updated_time',
      },
      {
        label: t('字母 A-Z'),
        value: 'name',
      },
    ],
);

const handlePublishToggle = (isVisible: boolean) => {
  isOpen.value = isVisible;
};

const handleSortChange = (value: string) => {
  publishTime.value = value;
  isOpen.value = false;
  emit('sort-change', value);
};

const handleBatchCopy = () => {
  emit('batch-copy');
};
</script>

<style lang="scss" scoped>
.mcp-server-top-bar {
  box-sizing: border-box;
  line-height: 32px;

  :deep(.mcp-server-tab) {
    display: flex;
    align-items: center;
    height: 32px;
    padding: 4px;
    background-color: var(--ag-bg-muted);
    border-radius: var(--ag-radius-sm);

    .mcp-server-tab-item {
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      height: 24px;
      padding: 0 12px;
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-secondary);
      cursor: pointer;

      .seg-count {
        margin-left: 4px;
        font-size: 11px;
        color: var(--ag-text-muted);
      }

      &:not(:first-of-type) {
        &::before {
          position: absolute;
          top: 50%;
          left: 0;
          display: block;
          width: 1px;
          height: 12px;
          margin-top: -6px;
          content: '';
          background-color: var(--ag-border-color-strong);
        }
      }

      &.is-active {
        color: var(--ag-color-primary);
        background-color: var(--ag-bg-surface);
        border-radius: var(--ag-radius-sm);
        box-shadow: 1px 1px 4px 0 #0000001a;

        &::before,
        & + .mcp-server-tab-item::before {
          display: none;
        }
      }
    }
  }

  :deep(.apigateway-select-icon) {
    font-size: var(--ag-font-size-xl) !important;
    transition: transform var(--ag-transition-slow);

    &.is-open {
      transform: rotate(180deg);
    }
  }
}
</style>
