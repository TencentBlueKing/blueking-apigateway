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
  <div class="resource-searcher-wrapper">
    <BkSelect
      v-model="id"
      :filter-option="resourceFilterMethod"
      :list="list"
      :popover-options="{ boundary: 'parent', extCls: 'resource-dropdown-wrapper' }"
      :popover-min-width="360"
      class="resource-select"
      display-key="name"
      filterable
      id-key="id"
      :scroll-height="262"
      v-bind="$attrs"
    >
      <template
        v-if="needPrefix"
        #prefix
      >
        <div class="label">
          {{ t('资源') }}
        </div>
      </template>
      <template #optionRender="{ item } ">
        <div class="resource-option-wrapper">
          <strong
            v-bk-tooltips="{ content: item.name, disabled: !item.name }"
            v-bk-xss-html="getHighlightContent(item, 'name')"
          />
          <span
            v-bk-tooltips="{ content: item.path, disabled: !item.path }"
            v-bk-xss-html="getHighlightContent(item, 'path')"
            class="path"
          />
        </div>
      </template>
    </BkSelect>
  </div>
</template>

<script lang="ts" setup>
import { escapeRegExp } from 'lodash-es';
// import { ResourcesItem } from '@/views/resource/setting/types';

interface IResourceOption {
  id: number | string
  name: string
  path: string
}

interface IProp {
  list?: IResourceOption[]
  needPrefix?: boolean
}

const id = defineModel<string | number>();

const {
  list = [],
  needPrefix = true,
} = defineProps<IProp>();

const emit = defineEmits<{ change: [id: string | number | undefined] }>();

const { t } = useI18n();

const keyword = ref('');

const resourceFilterMethod = (searchValue: string, option: { name?: string }) => {
  keyword.value = searchValue || '';
  const resource = list.find(item => item.name === option.name);
  return resource?.name.includes(searchValue) || resource?.path.includes(searchValue);
};

const getHighlightContent = (item: IResourceOption, field: 'name' | 'path') => {
  const value = item[field] ?? '';
  if (keyword.value) {
    return value.replace(new RegExp(`(${escapeRegExp(keyword.value)})`), '<em class="keyword">$1</em>');
  }
  return value;
};

watch(id, () => {
  handleChange();
});

const handleChange = () => {
  emit('change', id.value);
};

</script>

<style lang="scss" scoped>
.resource-searcher-wrapper {
  .resource-select {
    .label {
      padding: 0 8px;
      font-size: var(--ag-font-size-xs);
      line-height: 30px;
      color: var(--ag-text-regular);
      background: var(--ag-bg-subtle);
      border-right: 1px solid var(--ag-border-color-strong);
    }
  }

  // BkSelect 配置了 boundary: 'parent'，弹层挂载在当前容器内
  :deep(.resource-dropdown-wrapper) {
    .bk-select-option {
      height: 43px !important;

      .resource-option-wrapper {
        display: flex;
        flex-direction: column;
        width: 100%;
        padding-block: 4px;
        line-height: 20px;

        strong,
        .path {
          max-width: 100%;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }

        .path {
          font-size: 10px;
          line-height: 14px;
        }

        .keyword {
          color: var(--ag-color-primary) !important;
        }
      }
    }
  }
}
</style>
