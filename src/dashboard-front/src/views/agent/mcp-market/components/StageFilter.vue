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
  <BkSelect
    v-model="selectedStage"
    filterable
    :clearable="false"
    :input-search="false"
    :multiple="false"
    :popover-min-width="200"
    :scroll-height="300"
    :search-placeholder="t('搜索环境')"
    @change="handleSelectChange"
    @toggle="handleToggle"
  >
    <template #trigger>
      <BkButton
        class="flex items-center justify-between p-8px!"
        :class="isStageSelected
          ? 'color-[var(--ag-color-primary)]! bg-[var(--ag-color-primary-lighter)]! border-[var(--ag-color-primary)]!'
          : ''"
        :aria-pressed="isStageSelected"
      >
        <div class="flex items-center">
          <AgIcon
            name="huanjingguanli"
            size="14"
            class="mr-8px shrink-0"
          />
          <div
            v-overflow-tips="isStageSelected ? `${t('环境')}: ${selectedStage}` : undefined"
            class="max-w-120px min-w-0 text-12px lh-20px"
          >
            <template v-if="isStageSelected">
              {{ t('环境') }}:<span class="ml-8px">{{ selectedStage }}</span>
            </template>
            <template v-else>
              {{ t('全部环境') }}
            </template>
          </div>
        </div>
        <AgIcon
          v-if="isStageSelected"
          name="close-circle-filled"
          size="14"
          class="ml-10px shrink-0 cursor-pointer color-[var(--ag-color-primary)]!"
          @click.stop="handleClear"
        />
        <AgIcon
          v-else
          name="down-small"
          class="ml-10px shrink-0 text-20px! color-#979ba5 transition-transform duration-200"
          :class="{ 'rotate-180': isOpen }"
        />
      </BkButton>
    </template>
    <BkOption
      v-for="option in stageOptions"
      :id="option.value"
      :key="option.value"
      :name="option.label"
    >
      <template #default>
        <div class="flex min-w-0 flex-1 items-center justify-between text-12px">
          <div
            v-overflow-tips
            data-stage-option-label
            class="mr-8px min-w-0 flex-1"
          >
            {{ option.label }}
          </div>
          <span
            class="flex h-18px min-w-18px shrink-0 items-center justify-center
              rounded-[var(--ag-radius-lg)] px-5px text-10px"
            :class="option.value === selectedStage
              ? 'color-[var(--ag-text-inverse)] bg-[var(--ag-color-primary-border)]'
              : 'color-[var(--ag-text-secondary)] bg-[var(--ag-bg-hover)]'"
          >
            {{ option.count }}
          </span>
        </div>
      </template>
    </BkOption>
  </BkSelect>
</template>

<script lang="ts" setup>
import { MCP_MARKET_ALL_STAGE } from '@/constants';
import type { IMCPServerStageOutput } from '@/services/types/mcp-marketplace';

interface IProps {
  stages: IMCPServerStageOutput[]
}

interface IStageSelectOption {
  value: string
  label: string
  count: number
}

const selectedStage = defineModel<string>({ default: MCP_MARKET_ALL_STAGE });

const { stages } = defineProps<IProps>();

const emit = defineEmits<{
  change: [stage: string]
}>();

const { t } = useI18n();

// prod/stag 为常用环境，固定在环境列表顶部
const PINNED_STAGE_NAMES = ['prod', 'stag'] as const;

const isOpen = ref(false);
const isStageSelected = computed(() => selectedStage.value !== MCP_MARKET_ALL_STAGE);
const totalCount = computed(() => stages.reduce(
  (total, stage) => total + (stage.mcp_server_count ?? 0),
  0,
));
const orderedStages = computed(() => {
  // 置顶判断按小写匹配，但不以小写作为唯一键，避免 Prod 与 prod 等大小写不同的环境互相覆盖
  const getPinnedWeight = (name: string) => {
    const index = (PINNED_STAGE_NAMES as readonly string[]).indexOf(name.toLowerCase());
    return index === -1 ? PINNED_STAGE_NAMES.length : index;
  };
  return stages
    .map((stage, index) => ({
      stage,
      index,
      weight: getPinnedWeight(stage.name),
    }))
    .sort((a, b) => a.weight - b.weight || a.index - b.index)
    .map(item => item.stage);
});
const stageOptions = computed<IStageSelectOption[]>(() => [
  {
    value: MCP_MARKET_ALL_STAGE,
    label: t('全部环境'),
    count: totalCount.value,
  },
  ...orderedStages.value.map(stage => ({
    value: stage.name,
    label: stage.name,
    count: stage.mcp_server_count ?? 0,
  })),
]);

const handleToggle = (isVisible: boolean) => {
  isOpen.value = isVisible;
};

const handleSelectChange = (value: string) => {
  emit('change', value);
};

const handleClear = () => {
  if (!isStageSelected.value) return;
  selectedStage.value = MCP_MARKET_ALL_STAGE;
  emit('change', MCP_MARKET_ALL_STAGE);
};
</script>
