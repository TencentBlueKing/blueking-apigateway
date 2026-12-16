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
    class="agent-market-categorize"
    :style="{ maxHeight }"
  >
    <div
      v-if="searchable"
      class="categorize-search pt-12px px-12px pb-8px"
    >
      <BkInput
        v-model="keyword"
        type="search"
        size="small"
        clearable
        :placeholder="t('搜索标签')"
      />
    </div>
    <div class="categorize-list">
      <div
        v-if="allVisible"
        class="categorize-item categorize-all"
        :class="{ active: activeId === 'all' }"
        @click="emit('change', 'all')"
      >
        <div class="categorize-content">
          <svg class="icon all-icon">
            <use xlink:href="#icon-ag-quanbu" />
          </svg>
          <span class="categorize-text">{{ allLabel }}</span>
        </div>
        <span class="categorize-count">{{ allCount }}</span>
      </div>
      <div
        v-for="item in filteredItems"
        :key="item.id"
        class="categorize-item"
        :class="{ active: activeId === item.id }"
        @click="emit('change', item.id)"
      >
        <div class="categorize-content">
          <span class="dot"><i /></span>
          <span
            v-bk-tooltips="{
              placement: 'top',
              content: item.label,
              disabled: !item.isOverflow,
            }"
            class="categorize-text truncate"
            @mouseenter="(e: MouseEvent) => handleMouseenter(e, item)"
            @mouseleave="item.isOverflow = false"
          >
            {{ item.label }}
          </span>
        </div>
        <span class="categorize-count">{{ item.count }}</span>
      </div>
      <div
        v-if="showEmpty"
        class="categorize-empty"
      >
        <AgTableEmpty
          empty-type="search-empty"
          @clear-filter="keyword = ''"
        />
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';

export interface ICategorizeItem {
  id: string
  label: string
  count: number
  isOverflow?: boolean
}

interface IProps {
  items: ICategorizeItem[]
  activeId: string
  allCount?: number | string
  searchable?: boolean
  maxHeight?: string
}

const keyword = defineModel<string>('keyword', { default: '' });

const {
  items,
  allCount = 0,
  searchable = false,
  maxHeight = '',
} = defineProps<IProps>();

const emit = defineEmits<{
  change: [id: string]
}>();

const { t } = useI18n();

const allLabel = computed(() => t('全部'));

const filteredItems = computed(() => {
  const word = keyword.value.trim().toLowerCase();
  return word
    ? items.filter(item => item.label.toLowerCase().includes(word))
    : items;
});

// 「全部」也参与标签搜索：关键词不匹配「全部」时一起隐藏
const allVisible = computed(() => {
  const word = keyword.value.trim().toLowerCase();
  return !word || allLabel.value.toLowerCase().includes(word);
});

// 空态判断要把「全部」算进去：只要还有一项可见就不算搜索为空
const hasVisibleItem = computed(() => allVisible.value || filteredItems.value.length > 0);

const showEmpty = computed(() => searchable && keyword.value.trim() && !hasVisibleItem.value);

const handleMouseenter = (e: MouseEvent, item: ICategorizeItem) => {
  const cell = (e.target as HTMLElement)?.closest<HTMLElement>('.categorize-text');
  item.isOverflow = (cell?.scrollWidth ?? 0) > (cell?.clientWidth ?? 0);
};
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.agent-market-categorize {
  position: sticky;
  top: 24px;
  box-sizing: border-box;
  display: flex;
  flex-shrink: 0;
  flex-direction: column;
  align-self: flex-start;
  width: 200px;
  min-width: 200px;
  overflow: hidden;
  background-color: var(--ag-bg-surface);
  border-radius: var(--ag-radius-sm);
  box-shadow: var(--ag-shadow-card);

  .categorize-search {
    flex-shrink: 0;
  }

  .categorize-list {
    box-sizing: border-box;
    flex: 1;
    min-height: 0;
    margin-bottom: 16px;
    overflow-y: auto;

    @include custom-scrollbar;
  }

  .categorize-item {
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: space-between;
    height: 36px;
    padding: 0 12px;
    color: var(--ag-text-primary);
    cursor: pointer;
    transition: background-color var(--ag-transition-base);

    .categorize-content {
      display: flex;
      flex: 1;
      align-items: center;
      min-width: 0;
      height: 36px;
      font-size: var(--ag-font-size-base);
    }

    .dot {
      display: flex;
      flex-shrink: 0;
      justify-content: center;
      width: 14px;

      i {
        width: 4px;
        height: 4px;
        background-color: #d9d9d9;
        border-radius: var(--ag-radius-full);
      }
    }

    .all-icon {
      flex-shrink: 0;
      width: 16px;
      height: 16px;
    }

    .categorize-text {
      max-width: 120px;
      margin-left: 8px;
      font-size: var(--ag-font-size-xs);
    }

    .categorize-count {
      display: flex;
      gap: 0 4px;
      align-items: center;
      min-width: fit-content;
      height: 16px;
      padding: 0 6px;
      font-size: 10px;
      color: var(--ag-text-secondary);
      background-color: var(--ag-bg-hover);
      border-radius: var(--ag-radius-lg);
    }

    &.categorize-all {
      border-bottom: 1px solid var(--ag-border-color-light);
    }

    &.active {
      color: var(--ag-color-primary);
      background-color: var(--ag-color-primary-light);
    }

    &:hover:not(.active) {
      background-color: #f9fafc;
    }
  }

  .categorize-empty {
    padding: 16px 12px 8px;

    :deep(.bk-exception-img) {
      width: 100%;

      .exception-image {
        height: 90px;
      }
    }
  }
}
</style>
