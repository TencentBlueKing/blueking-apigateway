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
  <BkCollapse
    v-model="activeIndex"
    class="params-collapse"
  >
    <BkCollapsePanel
      :name="1"
      class="mb-20px"
    >
      <template #header>
        <div class="params-header">
          <div class="params-header-title">
            <AgIcon
              name="down-shape"
              class="params-header-fold"
              :class="[activeIndex?.includes(1) ? '' : 'fold']"
            />
            <span>{{ t('Query 参数') }}</span>
          </div>
        </div>
      </template>
      <template #content>
        <div>
          <EditTable
            ref="queryRef"
            :list="queryList"
            @change="handleQueryChange"
          />
        </div>
      </template>
    </BkCollapsePanel>
    <BkCollapsePanel :name="2">
      <template #header>
        <div class="params-header">
          <div class="params-header-title">
            <AgIcon
              name="down-shape"
              class="params-header-fold"
              :class="[activeIndex?.includes(2) ? '' : 'fold']"
            />
            <span>{{ t('Path 参数') }}</span>
          </div>
        </div>
      </template>
      <template #content>
        <div>
          <EditTable
            ref="pathRef"
            :list="pathList"
            @change="handlePathChange"
          />
        </div>
      </template>
    </BkCollapsePanel>
  </BkCollapse>
</template>

<script lang="ts" setup>
import AgIcon from '@/components/base/ag-icon/Index.vue';
import EditTable from '@/views/online-debugging/components/EditTable.vue';
import type { IEditTableRow, IPayloadRowInput } from '@/views/online-debugging/types';

interface IProps {
  queryPayload?: IPayloadRowInput[]
  pathPayload?: IPayloadRowInput[]
  priorityPath?: IPayloadRowInput[]
}

const {
  queryPayload = [],
  pathPayload = [],
  priorityPath = [],
} = defineProps<IProps>();

const emit = defineEmits<{
  'query-change': [data: IEditTableRow[]]
  'path-change': [data: IEditTableRow[]]
}>();

const { t } = useI18n();

const queryRef = useTemplateRef('queryRef');
const queryList = ref<IPayloadRowInput[]>([]);
const pathRef = useTemplateRef('pathRef');
const pathList = ref<IPayloadRowInput[]>([]);
const activeIndex = ref<number[]>([1]);

watch(
  () => [queryPayload, pathPayload, priorityPath] as const,
  ([v1, v2, v3]) => {
    queryList.value = v1;
    pathList.value = v3?.length ? v3 : v2;
  },
  {
    deep: true,
    immediate: true,
  },
);

watch(
  () => pathList.value,
  (value) => {
    if (value?.length && value[0]?.name) {
      activeIndex.value = [1, 2];
    }
    else {
      activeIndex.value = [1];
    }
  },
  { immediate: true },
);

const validate = async () => {
  const query = await queryRef.value?.validate();
  const path = await pathRef.value?.validate();

  if (query && path) {
    return true;
  }
  return false;
};

const getData = () => {
  return {
    query: queryRef.value?.getTableData(),
    path: pathRef.value?.getTableData(),
  };
};

const handleQueryChange = (list: IEditTableRow[]) => {
  emit('query-change', list);
};

const handlePathChange = (list: IEditTableRow[]) => {
  emit('path-change', list);
};

defineExpose({
  validate,
  getData,
});

</script>

<style lang="scss" scoped>
.params-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  cursor: pointer;

  .params-header-title {
    display: flex;
    align-items: center;
    font-size: var(--ag-font-size-base);
    font-weight: 700;
    color: var(--ag-text-primary);

    .params-header-fold {
      margin-right: 8px;
      transition: all var(--ag-transition-base);

      &.fold {
        transform: rotate(-90deg);
      }
    }
  }
}

.params-collapse {
  :deep(.bk-collapse-content) {
    padding: 0;
  }
}
</style>
