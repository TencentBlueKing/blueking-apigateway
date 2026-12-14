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
    ref="queryStatement"
    class="relative"
  >
    <BkDropdown
      ref="drownDownRef"
      :popover-options="popoverOptions"
      :disabled="queryHistory.length === 0"
      class="w-full"
    >
      <BkInput
        v-model="localValue"
        :placeholder="localPlaceholder"
        clearable
        @enter="handleEnter"
        @clear="handleClear"
      />
      <template #content>
        <BkDropdownMenu>
          <BkDropdownItem
            v-for="history in queryHistory"
            :key="history"
            @click="() => handleHistoryClick(history)"
          >
            {{ history }}
          </BkDropdownItem>
        </BkDropdownMenu>
      </template>
    </BkDropdown>
  </div>
</template>

<script lang="ts" setup>
import { useStorage } from '@vueuse/core';
import { Dropdown } from 'bkui-vue';
import { t } from '@/locales';

interface IProps { placeholder?: string }

interface IEmits { search: [data: string] }

const localValue = defineModel('localValue', { type: String });

const { placeholder = '' } = defineProps<IProps>();

const emit = defineEmits<IEmits>();

// 从本地存储获取搜索历史
const queryHistory = useStorage('observability-flow-log-query-history', []);

const popoverOptions = {
  trigger: 'click',
  placement: 'bottom-start',
};

const queryStatement = useTemplateRef<HTMLDivElement>('queryStatement');
const drownDownRef = useTemplateRef<InstanceType<typeof Dropdown>>('drownDownRef');
const localPlaceholder = ref(placeholder ?? t('请输入查询语句'));

const handleEnter = () => {
  emit('search', localValue.value ?? '');
};

const handleHistoryClick = (value: string) => {
  localValue.value = value;
  handleEnter();
  drownDownRef.value?.popoverRef?.hide();
};

const handleClear = () => {
  handleHistoryClick('');
};

defineExpose({ queryStatement: queryStatement.value });
</script>
