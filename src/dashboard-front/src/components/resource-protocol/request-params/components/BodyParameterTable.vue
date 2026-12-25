<!--
  TencentBlueKing is pleased to support the open source community by making
  蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
  Copyright (C) Tencent. All rights reserved.
  Licensed under the MIT License (the "License"); you may not use this file except
  in compliance with the License. You may obtain a copy of the License at

  http://opensource.org/licenses/MIT

  Unless required by applicable law or agreed to in writing, software distributed under
  the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
  either express or implied. See the License for the specific language governing permissions and
  limitations under the License.

  We undertake not to change the open source license (MIT license) applicable
  to the current version of the project delivered to anyone in the future.
-->

<template>
  <div
    class="body-parameter-table"
    :class="{ 'is-readonly': readonly }"
    :style="tableStyle"
  >
    <div class="body-parameter-table__scroll">
      <table>
        <!-- Body 表头：字段名称、类型、必填、默认值、说明，以及编辑态操作列。 -->
        <thead>
          <tr>
            <th class="name-column pl-12px!">
              {{ t('字段名称') }}
            </th>
            <th class="type-column">
              {{ t('类型') }}
            </th>
            <th class="w-78px text-center">
              {{ t('必填') }}
            </th>
            <th class="default-column">
              {{ t('默认值') }}
            </th>
            <th class="w-auto">
              {{ t('schema说明') }}
            </th>
            <th
              v-if="!readonly"
              class="w-126px"
            >
              {{ t('操作') }}
            </th>
          </tr>
        </thead>

        <!-- 参数树被扁平化为表格行，并通过缩进保留对象和数组层级。 -->
        <tbody>
          <tr
            v-for="item in flatRows"
            :key="item.row.id"
            :class="{
              'is-array-item': item.isArrayItem,
              'is-root': item.isRoot,
            }"
          >
            <!-- 名称列展示层级缩进和类型图标；根节点、数组元素名称不可编辑。 -->
            <td
              class="name-column"
              :class="{
                'control-cell': !readonly && !item.isRoot && !item.isArrayItem,
              }"
            >
              <div
                class="field-name"
                :style="{ paddingLeft: `${getSchemaFieldIndent(item.depth)}px` }"
              >
                <span
                  class="type-icon"
                  :class="`type-icon--${item.row.type}`"
                >
                  {{ getTypeInitial(item.row.type) }}
                </span>
                <BkOverflowTitle
                  v-if="readonly || item.isRoot || item.isArrayItem"
                  class="field-name__text"
                  type="tips"
                  resizeable
                >
                  {{ getFieldName(item) }}
                </BkOverflowTitle>
                <BkInput
                  v-else
                  v-model="item.row.name"
                  class="field-name__editor"
                  :class="{ 'is-error': Boolean(errors[item.row.id]) }"
                  :placeholder="t('字段名')"
                  @input="emit('clear-error', item.row.id)"
                >
                  <template
                    v-if="errors[item.row.id]"
                    #suffix
                  >
                    <span
                      v-bk-tooltips="{ content: errors[item.row.id] }"
                      class="field-error-icon-wrapper"
                    >
                      <AgIcon
                        class="field-error-icon"
                        name="exclamation-circle-fill"
                        size="13"
                      />
                    </span>
                  </template>
                </BkInput>
              </div>
            </td>

            <!-- 类型列控制当前节点的 Schema 类型。 -->
            <td
              class="type-column"
              :class="{ 'control-cell': !readonly }"
            >
              <span
                v-if="readonly"
                class="type-tag"
                :class="`type-tag--${item.row.type}`"
              >
                {{ schemaFieldTypeLabel(item.row) }}
              </span>
              <BkSelect
                v-else
                :clearable="false"
                :model-value="item.row.type"
                @update:model-value="handleTypeChange(item.row, $event)"
              >
                <BkOption
                  v-if="item.row.type === 'schema'"
                  id="schema"
                  :name="schemaFieldTypeLabel(item.row)"
                />
                <BkOption
                  v-for="type in BODY_PARAMETER_TYPES"
                  :id="type"
                  :key="type"
                  :name="type"
                />
              </BkSelect>
            </td>

            <!-- 根节点对应整个请求体的必填状态，其余行对应字段必填状态。 -->
            <td class="w-78px text-center">
              <span
                v-if="readonly"
                class="readonly-value"
              >
                {{ getRequired(item) ? t('是') : t('否') }}
              </span>
              <BkSwitcher
                v-else
                :model-value="getRequired(item)"
                size="small"
                theme="primary"
                @update:model-value="handleRequiredChange(item, $event)"
              />
            </td>

            <!-- 仅基础类型支持默认值，对象和数组固定展示为空。 -->
            <td
              class="default-column"
              :class="{
                'control-cell': !readonly && !['array', 'object', 'schema'].includes(item.row.type),
              }"
            >
              <div
                v-if="readonly"
                class="readonly-value"
              >
                <BkOverflowTitle
                  type="tips"
                  resizeable
                >
                  {{ formatValue(item.row.options.default) }}
                </BkOverflowTitle>
              </div>
              <span
                v-else-if="['array', 'object', 'schema'].includes(item.row.type)"
                class="color-#c4c6cc"
              >
                --
              </span>
              <BkSelect
                v-else-if="item.row.type === 'boolean'"
                :allow-empty-values="[false]"
                :list="booleanOptions"
                :model-value="item.row.options.default"
                clearable
                @update:model-value="handleDefaultChange(item.row, $event)"
              />
              <BkInput
                v-else
                :model-value="getEditableDefault(item.row)"
                :placeholder="t('默认值')"
                :precision="item.row.type === 'integer' ? 0 : undefined"
                :type="['number', 'integer'].includes(item.row.type) ? 'number' : 'text'"
                @update:model-value="handleDefaultChange(item.row, $event)"
              />
            </td>

            <!-- 查看态单行截断过长说明并提供提示，编辑态可直接输入。 -->
            <td
              class="w-auto"
              :class="{ 'control-cell': !readonly }"
            >
              <div
                v-if="readonly"
                class="readonly-value"
              >
                <BkOverflowTitle
                  type="tips"
                  resizeable
                >
                  {{ item.row.description || '--' }}
                </BkOverflowTitle>
              </div>
              <BkInput
                v-else
                v-model="item.row.description"
                :placeholder="t('schema说明')"
              />
            </td>

            <!-- 操作列提供字段设置、添加子字段和删除当前字段。 -->
            <td
              v-if="!readonly"
              class="w-126px"
            >
              <div class="row-actions">
                <FieldSettingsPopover
                  v-if="item.row.type !== 'schema'"
                  v-model:description="item.row.description"
                  v-model:schema="item.row.options"
                  :field-name="item.path"
                  :type="item.row.type"
                />
                <BkButton
                  v-if="canAddChild(item.row)"
                  v-bk-tooltips="{ content: t('添加子字段') }"
                  text
                  @click="addChild(item.row)"
                >
                  <AgIcon
                    name="plus-circle-shape"
                    size="14"
                  />
                </BkButton>
                <BkButton
                  v-if="!item.isRoot"
                  v-bk-tooltips="{ content: t('删除字段') }"
                  class="delete-button"
                  text
                  @click="removeField(item)"
                >
                  <AgIcon
                    name="minus-circle-shape"
                    size="14"
                  />
                </BkButton>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 根节点为对象时，可从表格底部快速新增一级字段。 -->
    <div
      v-if="!readonly && body.root.type === 'object'"
      class="add-row"
    >
      <BkButton
        text
        theme="primary"
        @click="addChild(body.root)"
      >
        <AgIcon name="add-small" />
        {{ t('新增字段') }}
      </BkButton>
    </div>
  </div>
</template>

<script lang="ts" setup>
import {
  getSchemaFieldIndent,
  getSchemaNameColumnMinWidth,
  schemaFieldTypeLabel,
} from '../../schema-fields';
import FieldSettingsPopover from './FieldSettingsPopover.vue';
import {
  createRequestField,
  flattenRequestFields,
  resetFieldForType,
} from '../utils';
import {
  BODY_PARAMETER_TYPES,
  type BodyParameterType,
  type IFlatRequestFieldRow,
  type IRequestBodyState,
  type IRequestFieldRow,
} from '../types';

interface IProps {
  errors?: Record<string, string>
  readonly?: boolean
}

interface IEmits {
  'clear-error': [id: string]
}

const body = defineModel<IRequestBodyState>({ required: true });

const {
  errors = {},
  readonly = false,
} = defineProps<IProps>();

const emit = defineEmits<IEmits>();

const { t } = useI18n();

const booleanOptions = [
  {
    label: 'true',
    value: true,
  },
  {
    label: 'false',
    value: false,
  },
];

const BASE_NAME_COLUMN_WIDTH = 260;
const BASE_EDITABLE_TABLE_MIN_WIDTH = 1020;
const BASE_READONLY_TABLE_MIN_WIDTH = 800;

const flatRows = computed(() => flattenRequestFields(body.value.root));
const maxDepth = computed(() => flatRows.value.reduce((max, item) => Math.max(max, item.depth), 0));
const nameColumnWidth = computed(() => getSchemaNameColumnMinWidth(maxDepth.value, BASE_NAME_COLUMN_WIDTH));
const tableMinWidth = computed(() => {
  const baseTableMinWidth = readonly ? BASE_READONLY_TABLE_MIN_WIDTH : BASE_EDITABLE_TABLE_MIN_WIDTH;
  return baseTableMinWidth + (nameColumnWidth.value - BASE_NAME_COLUMN_WIDTH);
});
const tableStyle = computed(() => ({
  '--name-column-width': `${nameColumnWidth.value}px`,
  '--table-min-width': `${tableMinWidth.value}px`,
}));

/** 将默认值格式化为只读表格可展示的文本。 */
const formatValue = (value: unknown) => {
  if (value === undefined || value === null || value === '') {
    return '--';
  }

  return typeof value === 'object' ? JSON.stringify(value) : String(value);
};

/** 将默认值转换为输入框使用的字符串，空值保持为空。 */
const getEditableDefault = (row: IRequestFieldRow) => {
  const value = row.options.default;
  return value === undefined || value === null ? '' : String(value);
};

/** 获取字段展示名，并为根节点和数组元素提供固定名称。 */
const getFieldName = (item: IFlatRequestFieldRow) => {
  if (item.isRoot) {
    return t('根节点');
  }

  if (item.isArrayItem) {
    return t('数组元素');
  }

  return item.row.name || '--';
};

/** 获取字段类型在名称列中展示的简写图标文本。 */
const getTypeInitial = (type: BodyParameterType) => {
  const initials: Record<BodyParameterType, string> = {
    array: '[]',
    boolean: 'B',
    integer: 'I',
    number: '#',
    schema: '?',
    object: '{}',
    string: 'S',
  };

  return initials[type];
};

/** 根节点读取请求体必填状态，其余节点读取字段自身的必填状态。 */
const getRequired = (item: IFlatRequestFieldRow) => {
  return item.isRoot ? body.value.required : item.row.required;
};

/** 更新根请求体或普通字段的必填状态。 */
const handleRequiredChange = (
  item: IFlatRequestFieldRow,
  value: unknown,
) => {
  if (item.isRoot) {
    body.value.required = Boolean(value);
  }
  else {
    item.row.required = Boolean(value);
  }
};

/** 更新字段默认值，并按字段类型进行数值转换或清空。 */
const handleDefaultChange = (
  row: IRequestFieldRow,
  value: unknown,
) => {
  if (value === '' || value === undefined || value === null) {
    delete row.options.default;
    return;
  }

  if (['number', 'integer'].includes(row.type)) {
    const parsed = Number(value);
    if (!Number.isFinite(parsed) || (row.type === 'integer' && !Number.isInteger(parsed))) {
      return;
    }
    row.options.default = parsed;
    return;
  }

  row.options.default = value;
};

/** 切换字段类型，并同步清理不兼容的子节点和 Schema 配置。 */
const handleTypeChange = (
  row: IRequestFieldRow,
  value: unknown,
) => {
  if (!(BODY_PARAMETER_TYPES as readonly unknown[]).includes(value)) {
    return;
  }

  const nextType = value as BodyParameterType;
  if (row.type === nextType) {
    return;
  }
  resetFieldForType(row, nextType);
  // 切换为数组时补充默认元素行，避免 OpenAPI 3.0 下保存无 items 的数组定义。
  if (nextType === 'array' && !row.children?.length) {
    row.children = [createRequestField()];
  }
};

/** 判断对象能否继续添加属性，或数组是否还缺少元素定义。 */
const canAddChild = (row: IRequestFieldRow) => {
  if (row.type === 'object') {
    return true;
  }

  return row.type === 'array' && !row.children?.length;
};

/** 为对象追加属性；数组仅保留一个元素 Schema。 */
const addChild = (row: IRequestFieldRow) => {
  const child = createRequestField();
  row.children = row.children ?? [];

  if (row.type === 'array') {
    child.name = '';
    row.children.splice(0, row.children.length, child);
  }
  else {
    row.children.push(child);
  }
};

/** 从父节点移除字段并清理该字段的校验错误。 */
const removeField = (item: IFlatRequestFieldRow) => {
  if (!item.parent) {
    return;
  }

  const index = item.parent.children?.findIndex(child => child.id === item.row.id) ?? -1;

  if (index > -1) {
    item.parent.children?.splice(index, 1);
    emit('clear-error', item.row.id);
  }
};
</script>

<style lang="scss" scoped>
.body-parameter-table {
  border: 1px solid var(--ag-border-color);

  &__scroll {
    overflow-x: auto;
  }

  table {
    width: 100%;
    min-width: var(--table-min-width, 1020px);
    table-layout: fixed;
    border-collapse: collapse;
  }

  th,
  td {
    box-sizing: border-box;
    height: 44px;
    padding: 0 12px;
    overflow: hidden;
    font-size: var(--ag-font-size-xs);
    text-align: left;
    border-right: 1px solid var(--ag-border-color-light);
    border-bottom: 1px solid var(--ag-border-color-light);

    &:last-child {
      border-right: 0;
    }
  }

  th {
    height: 42px;
    font-weight: 400;
    color: var(--ag-text-regular);
    background: var(--ag-bg-page);
  }

  tbody tr:last-child td {
    border-bottom: 0;
  }

  tbody tr.is-root {
    background: var(--ag-bg-subtle);
  }

  tbody tr.is-array-item {
    background: #fcfcfd;
  }

  .name-column {
    width: var(--name-column-width, 260px);
    padding-left: 0;
  }

  .type-column {
    width: 130px;
  }

  .default-column {
    width: 180px;
  }

  .field-name {
    display: flex;
    align-items: center;
    min-width: 0;
    height: 44px;

    &__text {
      flex: 1;
      min-width: 0;
      line-height: 20px;
    }

    &__editor {
      flex: 1;
      min-width: 0;
    }
  }

  .type-icon {
    display: inline-flex;
    flex: 0 0 24px;
    align-items: center;
    justify-content: center;
    height: 24px;
    margin-right: 8px;
    font-size: 10px;
    font-weight: 700;
    color: var(--ag-color-primary);
    background: var(--ag-color-primary-light);
    border-radius: var(--ag-radius-md);

    &--array,
    &--object {
      color: #7a4eab;
      background: #f0e7fa;
    }

    &--integer,
    &--number {
      color: #b95d06;
      background: var(--ag-color-warning-light);
    }

    &--boolean {
      color: #087f5b;
      background: #e6f6f0;
    }

    &--schema {
      color: var(--ag-text-regular);
      background: var(--ag-bg-hover);
    }
  }

  .type-tag {
    display: inline-flex;
    align-items: center;
    height: 22px;
    padding: 0 8px;
    color: var(--ag-color-primary);
    background: #edf4ff;
    border-radius: 11px;

    &--array,
    &--object {
      color: #7a4eab;
      background: #f4ecfa;
    }

    &--integer,
    &--number {
      color: #b95d06;
      background: var(--ag-color-warning-light);
    }

    &--boolean {
      color: #087f5b;
      background: #e6f6f0;
    }

    &--schema {
      color: var(--ag-text-regular);
      background: var(--ag-bg-hover);
    }
  }

  .field-error-icon {
    color: var(--ag-color-danger);
  }

  .field-error-icon-wrapper {
    display: inline-flex;
    flex: 0 0 32px;
    align-items: center;
    justify-content: center;
    height: 100%;
    line-height: 1;
  }

  .readonly-value {
    display: block;
    min-width: 0;
    line-height: 20px;
  }

  .row-actions {
    display: flex;
    gap: 2px;
    align-items: center;

    :deep(.bk-button) {
      width: 28px;
      min-width: 28px;
      height: 28px;
      padding: 0;
      color: var(--ag-text-regular);

      &:hover {
        color: var(--ag-color-primary);
        background: var(--ag-color-primary-light);
      }
    }

    .delete-button:hover {
      color: var(--ag-color-danger);
      background: #fff0f0;
    }
  }

  .add-row {
    display: flex;
    align-items: center;
    height: 42px;
    padding-left: 12px;
    border-top: 1px solid var(--ag-border-color);
  }

  .control-cell {
    padding: 0;

    :deep(.bk-input),
    :deep(.bk-select),
    :deep(.bk-select-trigger) {
      box-sizing: border-box;
      width: 100%;
      height: 100%;
    }

    :deep(.bk-select-trigger .angle-down) {
      /* 固定箭头的旋转区域，避免末行旋转时产生纵向溢出。 */
      top: calc(50% - 10px);
      width: 20px;
      height: 20px;
    }

    :deep(.bk-input) {
      font-size: var(--ag-font-size-xs);
      border: 1px solid transparent;
      border-radius: 0;

      &.is-focused:not(.is-readonly) {
        border-color: var(--ag-color-primary-border);
        box-shadow: none;
      }

      &.is-error,
      &.is-error.is-focused:not(.is-readonly) {
        border-color: var(--ag-color-danger);
        box-shadow: none;
      }
    }

    :deep(.bk-input--text) {
      font-size: var(--ag-font-size-xs) !important;

      &::placeholder {
        font-size: var(--ag-font-size-xs) !important;
      }
    }
  }
}
</style>
