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
    class="flex items-center api-gateways-exception"
    :style="{ 'backgroundColor': background }"
  >
    <BkException
      scene="part"
      v-bind="exceptionAttrs"
    >
      <template v-if="exceptionAttrs.type === 'search-empty' || emptyType === 'search-empty'">
        <div class="mt-8px text-12px color-#979ba5 search-empty-tips">
          {{ t('可以尝试 调整关键词 或') }}
          <span
            class="color-#3a84ff cursor-pointer"
            @click="handlerClearFilter"
          >
            {{ t('清空搜索条件') }}
          </span>
        </div>
      </template>
      <BkButton
        v-if="exceptionAttrs.type === 500"
        text
        theme="primary"
        @click="handleRefresh"
      >
        {{ t('刷新') }}
      </BkButton>
      <slot name="action" />
    </BkException>
  </div>
</template>

<script lang="ts" setup>
import { cloneDeep } from 'lodash-es';
import { t } from '@/locales';
import type { ITableEmptyType } from '@/types/common';

interface IExceptionAttrs {
  type: 500 | 'search-empty' | 'empty'
  title: string
  description?: string
}

interface IProps {
  emptyType?: ITableEmptyType
  error?: Error | Record<string, unknown> | null
  queryListParams?: object[]
  noSearchFields?: string[]
  background?: string
  description?: string
  title?: string
}

const {
  emptyType = 'empty',
  background = 'transparent',
  description = '',
  title = '',
  error = null,
  queryListParams = [],
  noSearchFields = [],
} = defineProps<IProps>();

const emit = defineEmits<{
  'clear-filter': []
  'refresh': []
}>();

const exceptionAttrs = computed<IExceptionAttrs>(() => {
  if (error || ['error'].includes(emptyType)) {
    return {
      type: 500,
      title: title || t('数据获取异常'),
    };
  }

  const rawFirst = queryListParams?.[0];
  const queryParams: Record<string, unknown> = rawFirst && typeof rawFirst === 'object'
    ? { ...cloneDeep(rawFirst) }
    : {};
  Object.keys(queryParams).forEach((key) => {
    if ((typeof queryParams[key] === 'string' && !queryParams[key]) || ['offset', 'limit', ...noSearchFields].includes(key)) {
      delete queryParams[key];
    }
  });
  if (Object.keys(queryParams).length > 0 || ['search-empty', 'searchEmpty'].includes(emptyType)) {
    return {
      type: 'search-empty',
      title: title || t('搜索结果为空'),
      description,
    };
  }

  return {
    type: 'empty',
    title: title || t('暂无数据'),
    description,
  };
});

const handlerClearFilter = () => {
  emit('clear-filter');
};

const handleRefresh = () => {
  emit('refresh');
};

</script>

<style lang="scss" scoped>
.api-gateways-exception {
  width: auto !important;
  margin: 0 auto;

  :deep(.bk-exception) {
    .bk-exception-title {
      margin-top: 0;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-regular);
    }

    .bk-exception-img {
      width: 100%;

      .exception-image {
        height: 150px;
      }
    }

    .bk-exception-footer {
      margin-top: 0;
    }
  }
}
</style>
