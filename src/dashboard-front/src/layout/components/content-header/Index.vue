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
  <div class="content-header flex items-center">
    <AgIcon
      v-if="showBackIcon"
      name="return-small"
      :size="backIconSize"
      @click="handleBack"
    />
    {{ title }}
    <slot />
    <div
      :ref="setActionsElement"
      class="content-header-actions"
    />
  </div>
</template>

<script lang="ts" setup>
import type { ComponentPublicInstance } from 'vue';
import { headerActionsRef } from './keys';

const {
  title,
  showBackIcon = false,
  backIconSize = '14',
} = defineProps<{
  title: string
  showBackIcon?: boolean
  backIconSize?: string
}>();

const emit = defineEmits<{
  back: []
}>();

// 把操作区节点暴露给页面组件，页面通过 Teleport 渲染自己的操作按钮
let actionsElement: HTMLElement | null = null;

const setActionsElement = (el: Element | ComponentPublicInstance | null) => {
  actionsElement = (el as HTMLElement | null) || null;
  if (actionsElement) {
    headerActionsRef.value = actionsElement;
  }
};

onBeforeUnmount(() => {
  if (actionsElement && headerActionsRef.value === actionsElement) {
    headerActionsRef.value = undefined;
  }
  actionsElement = null;
});

const handleBack = () => {
  emit('back');
};
</script>

<style lang="scss" scoped>
.content-header {
  box-sizing: border-box;
  display: flex;
  flex-basis: var(--ag-content-header-height);
  align-items: center;
  height: var(--ag-content-header-height);
  padding: 0 24px;
  margin-right: auto;
  font-size: var(--ag-font-size-md);
  color: var(--ag-text-primary);
  background-color: var(--ag-bg-surface);
  border-bottom: 1px solid var(--ag-border-color);
  box-shadow: var(--ag-shadow-header);

  :deep(.icon-ag-return-small) {
    margin-right: 4px;
    font-size: 32px;
    color: var(--ag-color-primary);
    cursor: pointer;
  }
}

.content-header-actions {
  display: flex;
  flex-shrink: 0;
  gap: 8px;
  align-items: center;
  margin-left: auto;
}
</style>
