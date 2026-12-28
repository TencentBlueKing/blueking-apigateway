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
  <div class="stage-check-detail">
    <BkCollapse
      v-model="expandedKeys"
      :has-header-hover="false"
      class="stage-check-collapse"
    >
      <BkCollapsePanel
        v-for="section in sections"
        :key="section.key"
        :name="section.key"
        class="check-panel"
        :class="{
          'is-highlighted': section.isHighlighted,
          'is-expanded': expandedKeySet.has(section.key),
        }"
      >
        <template #header>
          <div class="check-panel-header">
            <AgIcon
              name="down-shape"
              size="10"
              class="check-panel-arrow"
              :class="{ 'is-collapsed': !expandedKeySet.has(section.key) }"
            />
            <span
              class="check-panel-title truncate"
              :title="section.title"
            >
              {{ section.title }}
            </span>
            <BkTag
              v-if="section.isHighlighted"
              theme="info"
              type="filled"
              size="small"
              class="check-panel-tag"
            >
              {{ t('当前服务') }}
            </BkTag>
          </div>
        </template>

        <template #content>
          <div
            class="check-panel-body"
            :class="{ 'is-grouped': section.isGrouped }"
          >
            <table
              v-for="group in section.groups"
              :key="group.key"
              class="check-kv-table"
              :class="{ 'is-bordered': section.isGrouped }"
            >
              <colgroup>
                <col class="check-kv-key-col">
                <col>
              </colgroup>
              <thead v-if="group.title">
                <tr>
                  <th
                    colspan="2"
                    class="check-kv-group-header"
                  >
                    {{ group.title }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in group.rows"
                  :key="row.key"
                >
                  <th
                    v-if="row.kind === 'subgroup'"
                    colspan="2"
                    class="check-kv-subgroup-header"
                  >
                    {{ row.title }}
                  </th>
                  <template v-else>
                    <th
                      scope="row"
                      class="check-kv-key"
                    >
                      {{ row.label }}
                    </th>
                    <td class="check-kv-value">
                      <div
                        v-if="row.copySource"
                        class="check-kv-copy-value"
                      >
                        <span class="break-all">{{ row.value }}</span>
                        <AgCopyButton
                          :source="row.copySource"
                          class="flex-none"
                        />
                      </div>
                      <span
                        v-else
                        class="break-all"
                      >{{ row.value }}</span>
                    </td>
                  </template>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </BkCollapsePanel>
    </BkCollapse>
  </div>
</template>

<script setup lang="ts">
import {
  type IAIStageBackend,
  type IStandardStageBackend,
  buildStageCheckSections,
} from './stage-check';

interface IProps {
  stageName: string
  stageAddress: string
  backends: IStandardStageBackend[]
  aiBackends: IAIStageBackend[]
  selectedBackendName?: string
  getLoadBalanceText: (value: string) => string
}

const {
  stageName,
  stageAddress,
  backends,
  aiBackends,
  selectedBackendName = '',
  getLoadBalanceText,
} = defineProps<IProps>();

const { t } = useI18n();

const sections = computed(() => buildStageCheckSections({
  stageName,
  stageAddress,
  backends,
  aiBackends,
  selectedBackendName,
  getLoadBalanceText,
  t,
}));

const expandedKeys = ref<string[]>([]);
const expandedKeySet = computed(() => new Set(expandedKeys.value));

// 面板集合变化时默认全部展开，避免影响用户手动折叠已有面板
watch(
  () => sections.value.map(section => section.key).join('\0'),
  () => {
    expandedKeys.value = sections.value.map(section => section.key);
  },
  { immediate: true },
);
</script>

<style lang="scss" scoped>
.stage-check-detail {
  padding: 20px 24px 24px;
}

.stage-check-collapse {
  :deep(.bk-collapse-content) {
    padding: 0;
  }
}

.check-panel {
  box-sizing: border-box;
  margin-bottom: 16px;
  overflow: hidden;
  border: 1px solid var(--ag-border-color);
  border-radius: var(--ag-radius-sm);

  &:last-child {
    margin-bottom: 0;
  }

  .check-panel-header {
    display: flex;
    gap: 8px;
    align-items: center;
    min-width: 0;
    height: 40px;
    padding: 0 16px;
    font-size: var(--ag-font-size-xs);
    font-weight: 700;
    color: var(--ag-text-primary);
    cursor: pointer;
    user-select: none;
    background-color: var(--ag-bg-muted);
  }

  &.is-expanded {
    .check-panel-header {
      border-bottom: 1px solid var(--ag-border-color);
    }
  }

  .check-panel-arrow {
    flex-shrink: 0;
    line-height: 1;
    color: var(--ag-text-regular);
    transform: rotate(0deg);
    transition: transform var(--ag-transition-base);

    &.is-collapsed {
      transform: rotate(-90deg);
    }
  }

  .check-panel-title {
    min-width: 0;
    line-height: 20px;
  }

  .check-panel-tag {
    flex-shrink: 0;
  }

  .check-panel-body {
    background-color: var(--ag-bg-surface);

    &.is-grouped {
      display: flex;
      flex-direction: column;
      gap: 16px;
      padding: 16px;
    }
  }

  .check-kv-table {
    width: 100%;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    table-layout: fixed;
    border-collapse: collapse;

    &.is-bordered {
      border: 1px solid var(--ag-border-color);
    }

    &:not(.is-bordered) {
      tbody tr:last-child {
        .check-kv-key,
        .check-kv-value,
        .check-kv-subgroup-header {
          border-bottom: none;
        }
      }
    }
  }

  .check-kv-key-col {
    width: 200px;
  }

  .check-kv-group-header {
    box-sizing: border-box;
    height: 40px;
    padding: 10px 16px;
    font-weight: 700;
    color: var(--ag-text-primary);
    text-align: left;
    background-color: var(--ag-bg-hover);
    border-bottom: 1px solid var(--ag-border-color);
  }

  .check-kv-subgroup-header {
    box-sizing: border-box;
    height: 40px;
    padding: 10px 16px;
    font-weight: 700;
    color: var(--ag-text-primary);
    text-align: left;
    background-color: var(--ag-bg-surface);
    border-top: 1px solid var(--ag-border-color);
    border-bottom: 1px solid var(--ag-border-color);
  }

  .check-kv-key {
    box-sizing: border-box;
    width: 200px;
    padding: 10px 16px;
    font-weight: 400;
    vertical-align: middle;
    color: var(--ag-text-secondary);
    text-align: left;
    overflow-wrap: anywhere;
    background-color: var(--ag-bg-subtle);
    border-right: 1px solid var(--ag-border-color);
    border-bottom: 1px solid var(--ag-border-color);
  }

  .check-kv-value {
    box-sizing: border-box;
    padding: 10px 16px;
    vertical-align: middle;
    color: var(--ag-text-primary);
    text-align: left;
    overflow-wrap: anywhere;
    background-color: var(--ag-bg-surface);
    border-bottom: 1px solid var(--ag-border-color);
  }

  .check-kv-copy-value {
    display: inline-flex;
    gap: 6px;
    align-items: center;
    max-width: 100%;
  }

  &.is-highlighted {
    border-color: var(--ag-color-primary-border);

    .check-panel-header {
      // 对齐设计稿与存量高亮标题底色，当前 tokens.scss 无对应变量
      background-color: #cddffe;
    }

    &.is-expanded {
      .check-panel-header {
        border-bottom-color: var(--ag-color-primary-border);
      }
    }

    .check-panel-body {
      background-color: var(--ag-color-primary-lighter);
    }

    .check-kv-table.is-bordered {
      border-color: var(--ag-color-primary-border);
    }

    .check-kv-group-header {
      background-color: var(--ag-color-primary-light);
      border-bottom-color: var(--ag-color-primary-light);
    }

    .check-kv-subgroup-header {
      background-color: var(--ag-color-primary-lighter);
      border-top-color: var(--ag-color-primary-light);
      border-bottom-color: var(--ag-color-primary-light);
    }

    .check-kv-key {
      background-color: var(--ag-color-primary-lighter);
      border-right-color: var(--ag-color-primary-light);
      border-bottom-color: var(--ag-color-primary-light);
    }

    .check-kv-value {
      background-color: var(--ag-color-primary-lighter);
      border-bottom-color: var(--ag-color-primary-light);
    }
  }
}
</style>
