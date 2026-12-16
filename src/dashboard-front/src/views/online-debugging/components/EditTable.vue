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
  <BkTable
    class="variable-table"
    :cell-class="getCellClass"
    :checked="checkedList"
    :data="tableData"
    border="outer"
    row-hover="auto"
    @select="handleSelect"
    @select-all="handleSelectAll"
  >
    <BkTableColumn
      :width="55"
      :min-width="55"
      type="selection"
      align="center"
    />
    <BkTableColumn
      :label="t('参数名')"
      prop="name"
    >
      <template #default="{ row, column, index }">
        <BkForm
          :ref="(el: HTMLElement | null) => setRefs(el, 'name-', index)"
          :model="row"
          label-width="0"
          class="table-cell-form"
        >
          <BkFormItem
            property="name"
            error-display-type="tooltips"
            class="table-form-item"
          >
            <BkInput
              v-if="type !== 'headers'"
              :ref="(el: HTMLElement | null) => setInputRefs(el, `name-input-`, index, column?.index)"
              v-model="row.name"
              :clearable="false"
              class="edit-input"
            />
            <BkSelect
              v-else
              :ref="(el: HTMLElement | null) => setInputRefs(el, `name-input-`, index, column?.index)"
              v-model="row.name"
              :placeholder="t('请输入')"
              class="edit-select"
              allow-create
              filterable
              @change="() => handleNameChange(index, row.name)"
              @blur="() => handleSelectBlur(index, row)"
            >
              <BkOption
                v-for="item in headersNameList"
                :id="item.value"
                :key="item.value"
                :name="item.label"
              />
            </BkSelect>
          </BkFormItem>
        </BkForm>
      </template>
    </BkTableColumn>
    <BkTableColumn
      :label="t('参数值')"
      prop="value"
    >
      <template #default="{ row, column, index }">
        <BkForm
          :ref="(el: HTMLElement | null) => setRefs(el, `value-`, index)"
          :model="row"
          label-width="0"
          class="table-cell-form"
        >
          <BkFormItem
            property="value"
            error-display-type="tooltips"
            class="table-form-item"
          >
            <BkSelect
              v-if="!!row?.options?.length"
              :ref="(el: HTMLElement | null) => setInputRefs(el, `value-input-`, index, column?.index)"
              v-model="row.value"
              class="edit-select"
              :clearable="false"
            >
              <BkOption
                v-for="item in row.options"
                :id="item"
                :key="item"
                :name="item"
              />
            </BkSelect>
            <BkInput
              v-else
              :ref="(el: HTMLElement | null) => setInputRefs(el, 'value-input-', index, column?.index)"
              v-model="row.value"
              :clearable="false"
              class="edit-input"
            />
          </BkFormItem>
        </BkForm>
      </template>
    </BkTableColumn>
    <BkTableColumn
      :label="t('类型')"
      prop="type"
    >
      <template #default="{ row, column, index }">
        <BkForm
          :ref="(el: HTMLElement | null) => setRefs(el, 'type-', index)"
          :model="row"
          label-width="0"
          class="table-cell-form"
        >
          <BkFormItem
            property="type"
            error-display-type="tooltips"
            class="table-form-item"
          >
            <BkSelect
              :ref="(el: HTMLElement | null) => setInputRefs(el, 'type-input-', index, column?.index)"
              v-model="row.type"
              class="edit-select"
              :clearable="false"
              :filterable="false"
            >
              <BkOption
                v-for="item in typeList"
                :id="item.value"
                :key="item.value"
                :name="item.label"
              />
            </BkSelect>
          </BkFormItem>
        </BkForm>
      </template>
    </BkTableColumn>
    <BkTableColumn
      :label="t('说明')"
      prop="instructions"
    >
      <template #default="{ row, column, index }">
        <BkForm
          :ref="(el: HTMLElement | null) => setRefs(el, 'instructions-', index)"
          :model="row"
          label-width="0"
          class="table-cell-form"
        >
          <BkFormItem
            property="instructions"
            error-display-type="tooltips"
            class="table-form-item"
          >
            <BkInput
              :ref="(el: HTMLElement | null) => setInputRefs(el, 'instructions-input-', index, column?.index)"
              v-model="row.instructions"
              :clearable="false"
              class="edit-input"
            />
          </BkFormItem>
        </BkForm>
      </template>
    </BkTableColumn>
    <BkTableColumn :label="t('操作')">
      <template #default="{ index }">
        <AgIcon
          class="table-action-btn add-btn"
          name="plus-circle-shape"
          @click="() => addRow(index)"
        />
        <AgIcon
          class="table-action-btn"
          name="minus-circle-shape"
          @click="() => delRow(index)"
        />
      </template>
    </BkTableColumn>
  </BkTable>
</template>

<script lang="ts" setup>
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useUserInfo } from '@/stores/useUserInfo';
import { Message, Table } from 'bkui-vue';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import headersNames from '@/constants/headers-name';
import headersValues from '@/constants/headers-value';
import type { Component } from 'vue';
import type { IEditTableRow, IPayloadRowInput } from '@/views/online-debugging/types';

interface IProps {
  list?: Array<IPayloadRowInput>
  type?: string
}

type IRowType = IEditTableRow;

interface ISelectInputInstance {
  handleInputChange?: (value: string) => void
  $el?: HTMLElement
}

interface ISelectPayload {
  row: IRowType
  index: number
  checked: boolean
  data: IRowType[]
}

const {
  list = [],
  type = '',
} = defineProps<IProps>();

const emit = defineEmits<{ change: [data: IRowType[]] }>();

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkTable: Component = Table;
const BkTableColumn: Component = Table.Column;

const { t } = useI18n();
const userStore = useUserInfo();
const featureFlagStore = useFeatureFlag();

const getDefaultTbRow = () => {
  return {
    name: '',
    value: '',
    type: 'string',
    instructions: '',
  };
};
const tableData = ref<IRowType[]>(
  list?.length
    ? list.map(item => ({
      ...getDefaultTbRow(),
      ...item,
      value: item.value ?? '',
      type: item.type ?? 'string',
      instructions: item.instructions ?? item.description ?? '',
    }))
    : [getDefaultTbRow()],
);
const checkedList = ref<IRowType[]>([]);
const typeList = ref<{
  label: string
  value: string
}[]>([
  {
    label: 'string',
    value: 'string',
  },
  {
    label: 'number',
    value: 'number',
  },
  {
    label: 'boolean',
    value: 'boolean',
  },
]);

const formRefs = ref(new Map());
const setRefs = (el: HTMLElement | null, prefix: string, index: number) => {
  if (el && index !== undefined) {
    formRefs.value?.set(`${prefix}${index}`, el);
  }
};

const formInputRef = ref(new Map<string, HTMLElement | ISelectInputInstance>());
const setInputRefs = (el: HTMLElement | null, prefix: string, index: number, columnIndex: number) => {
  if (el && index !== undefined && columnIndex !== undefined) {
    formInputRef.value?.set(`${prefix}${index}-${columnIndex}`, el);
  }
};

const headersNameList = computed(() => (headersNames.map((item: string) => ({
  label: item,
  value: item,
}))));

const generateUniqueId = () => {
  return `${Date.now().toString(36)}-${Math.random().toString(36).substring(2)}`;
};

const getCellClass = (payload: { index: number }) => {
  if (payload.index !== 5) {
    return 'custom-table-cell';
  }
  return '';
};

const handleNameChange = (index: number, name: string) => {
  if (['Accept', 'Content-Type'].includes(name)) {
    tableData.value[index].options = headersValues;
  }
  else {
    tableData.value[index].options = [];
  }

  tableData.value[index].value = '';

  nextTick(() => {
    const selectRef = formInputRef.value?.get(`name-input-${index}-1`) as ISelectInputInstance | undefined;
    if (selectRef) {
      selectRef.handleInputChange?.(name);
    }
  });
};

// BkSelect allow-create 失焦时自动提交自定义输入值
const handleSelectBlur = (index: number, row: IRowType) => {
  // 直接从 DOM input 读取用户输入，避免组件内部状态在 blur 时被清空
  const selectRef = formInputRef.value?.get(`name-input-${index}-1`) as ISelectInputInstance | undefined;
  const inputEl = selectRef?.$el?.querySelector<HTMLInputElement>('input');
  const typedValue = inputEl?.value || '';
  if (!typedValue || row.name === typedValue) return;

  // 当前 row.name 不为合法选项时，说明是自定义输入，自动提交
  const isExistingOption = headersNameList.value.some((item: { value: string }) => item.value === row.name);
  if (!isExistingOption) {
    row.name = typedValue;
    handleNameChange(index, typedValue);
  }
};

const addRow = (index: number) => {
  const row = {
    ...getDefaultTbRow(),
    id: generateUniqueId(),
  };
  tableData.value?.splice(index + 1, 0, row);
  checkedList.value = [...checkedList.value, row];
};

const delRow = (index: number) => {
  if (tableData.value.length === 1) {
    Message({
      theme: 'warning',
      message: t('至少需要保留一行！'),
    });
    return;
  }
  const row = tableData.value[index];
  checkedList.value = checkedList.value.filter((item: IRowType) => item.id !== row.id);
  tableData.value?.splice(index, 1);
};

const validate = async () => {
  const list = tableData.value;
  let flag = true;

  list?.forEach((item: IRowType) => {
    if (item?.required) {
      if (!item.name) {
        flag = false;
        Message({
          theme: 'error',
          message: t('请确认{name}参数名输入正确', { name: item.name }),
        });
      }

      if (!item.value) {
        flag = false;
        Message({
          theme: 'error',
          message: t('请确认{name}参数值输入正确', { name: item.name }),
        });
      }
    }
  });
  return flag;
};

const getTableData = () => {
  return checkedList.value;
};

const handleSelect = ({ row, checked }: ISelectPayload) => {
  if (checked) {
    checkedList.value = [...checkedList.value, row];
  }
  else {
    const { id } = row;
    checkedList.value = checkedList.value?.filter((item: IRowType) => item.id !== id);
  }
};

const handleSelectAll = ({ checked, data }: ISelectPayload) => {
  if (checked) {
    checkedList.value = data;
  }
  else {
    checkedList.value = [];
  }
};

watch(
  () => list,
  (v: IPayloadRowInput[]) => {
    const nextList: IRowType[] = [];
    v?.forEach((item) => {
      const defaultVal = item.schema?.default !== undefined ? String(item.schema.default) : item.default;
      const schemaType = Array.isArray(item.schema?.type) ? item.schema.type[0] : item.schema?.type;
      nextList.push({
        id: generateUniqueId(),
        name: item.name,
        value: (item.schema?.default !== undefined ? String(item.schema.default) : '') || item.value || '',
        instructions: item.description || item.instructions || '',
        required: !!item.required,
        type: schemaType || item.type || 'string',
        options: item.schema?.enum || item.options || [],
        default: defaultVal,
      });
    });

    if (!nextList?.length) {
      tableData.value = [{
        ...getDefaultTbRow(),
        id: generateUniqueId(),
      }];
    }
    else {
      tableData.value = nextList;
    }

    const tenantHeader = 'x-bk-tenant-id';
    if (type === 'headers' && featureFlagStore.isTenantMode
      && !tableData.value.some(item => item.name.toLowerCase() === tenantHeader)) {
      tableData.value.unshift({
        id: generateUniqueId(),
        name: tenantHeader,
        value: userStore.info?.tenant_id || '',
        instructions: t('租户id'),
        required: false,
        type: 'string',
        default: userStore.info?.tenant_id || '',
      });
    }

    checkedList.value = [...tableData.value];
  },
  {
    deep: true,
    immediate: true,
  },
);

watch(
  () => tableData.value,
  () => {
    emit('change', checkedList.value);
  },
  {
    deep: true,
    immediate: true,
  },
);

defineExpose({
  validate,
  getTableData,
});
</script>

<style lang="scss" scoped>
.table-action-btn {
  font-size: var(--ag-font-size-base);
  color: var(--ag-text-disabled);
  cursor: pointer;

  &:hover {
    color: var(--ag-text-muted);
  }

  &.add-btn {
    margin-right: 16px;
  }
}

.edit-input.bk-input {
  height: 100%;
  border: none;

  &.is-focused:not(.is-readonly) {
    border: 1px solid var(--ag-color-primary);
    box-shadow: none;
  }

  &:hover {
    border: 1px solid var(--ag-color-primary-border);
  }
}

.edit-select {
  height: 100%;

  :deep(.bk-select-trigger) {
    height: 100%;
  }

  :deep(.bk-input) {
    height: 100%;
    border: none;
    border-radius: 0;

    .angle-up {
      display: none !important;
    }

    &:hover {
      border: 1px solid var(--ag-color-primary-border);

      .angle-up {
        display: inline-flex !important;
      }
    }
  }

  &.is-focus {
    :deep(.bk-input) {
      border: 1px solid var(--ag-color-primary);

      .angle-up {
        display: inline-flex !important;
      }
    }
  }
}

.variable-table {
  :deep(.bk-form-error-tips) {
    transform: translate(-50%, 4px);
  }

  :deep(.bk-form.table-cell-form) {
    line-height: 42px;

    .bk-form-item.table-form-item {
      margin-bottom: 0;

      .bk-form-content {
        line-height: 42px !important;

        .bk-input {
          height: 42px;
          line-height: 42px;
          border: 0;

          .bk-input--text {
            // padding: 0 16px;
          }
        }

        .edit-input.bk-input {
          border-radius: 0;

          &:hover {
            border: 1px solid var(--ag-color-primary-border);
          }

          &.is-focused {
            border: 1px solid var(--ag-color-primary);
          }
        }

        .bk-select {
          &:hover {
            .bk-input {
              border: 1px solid var(--ag-color-primary-border);
            }
          }

          &.is-focus {
            .bk-input {
              border: 1px solid var(--ag-color-primary);
            }
          }
        }
      }

      &.is-error {
        .bk-form-content {
          .bk-input--text {
            background: #fee;
          }
        }
      }
    }
  }

  :deep(.bk-table-body-content) {
    .custom-table-cell {
      .cell {
        padding: 0;

        &:hover {
          cursor: pointer;
        }
      }
    }
  }

  :deep(.bk-scrollbar .bk__rail-x) {
    display: none;
    opacity: 0%;
  }
}
</style>
