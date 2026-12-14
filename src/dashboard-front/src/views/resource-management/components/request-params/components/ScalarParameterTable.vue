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
    class="scalar-parameter-table"
    :class="{ 'is-readonly': readonly }"
  >
    <div class="scalar-parameter-table__scroll">
      <table>
        <!-- 基础参数表头：名称、类型、必填、默认值、说明，以及编辑态操作列。 -->
        <thead>
          <tr>
            <th class="w-190px">
              {{ t('参数名') }}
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
              class="w-92px"
            >
              {{ t('操作') }}
            </th>
          </tr>
        </thead>

        <!-- 每个 Header、Query 或 Path 参数对应一行。 -->
        <tbody>
          <tr
            v-for="row in rows"
            :key="row.id"
          >
            <!-- 参数名：查看态显示文本，编辑态显示输入框及校验错误。 -->
            <td
              class="w-190px"
              :class="{ 'control-cell': !readonly }"
            >
              <span
                v-if="readonly"
                class="readonly-value"
              >
                {{ row.name || '--' }}
              </span>
              <BkInput
                v-else
                v-model="row.name"
                :class="{ 'is-error': Boolean(errors[row.id]) }"
                :placeholder="t('参数名')"
                @input="emit('clear-error', row.id)"
              >
                <template
                  v-if="errors[row.id]"
                  #suffix
                >
                  <span
                    v-bk-tooltips="{ content: errors[row.id] }"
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
            </td>

            <!-- 参数类型：支持四种基础类型，复杂 Schema 保留原文。 -->
            <td
              class="type-column"
              :class="{ 'control-cell': !readonly }"
            >
              <span
                v-if="readonly"
                class="type-tag"
                :class="`type-tag--${row.type}`"
              >
                {{ schemaFieldTypeLabel(row) }}
              </span>
              <BkSelect
                v-else
                :clearable="false"
                :model-value="row.type"
                @update:model-value="handleTypeChange(row, $event)"
              >
                <BkOption
                  v-if="row.type === 'schema'"
                  id="schema"
                  :name="schemaFieldTypeLabel(row)"
                />
                <BkOption
                  v-for="type in SCALAR_PARAMETER_TYPES"
                  :id="type"
                  :key="type"
                  :name="type"
                />
              </BkSelect>
            </td>

            <!-- 必填状态：Path 参数固定必填，其他位置允许编辑。 -->
            <td class="w-78px text-center">
              <span
                v-if="readonly"
                class="readonly-value"
              >
                {{ row.required ? t('是') : t('否') }}
              </span>
              <BkSwitcher
                v-else
                v-model="row.required"
                :disabled="location === 'path'"
                size="small"
                theme="primary"
              />
            </td>

            <!-- 默认值：boolean 使用下拉框，其余类型使用输入框。 -->
            <td
              class="default-column"
              :class="{ 'control-cell': !readonly }"
            >
              <span
                v-if="readonly"
                class="readonly-value"
              >
                {{ formatValue(row.options.default) }}
              </span>
              <BkSelect
                v-else-if="row.type === 'boolean'"
                :allow-empty-values="[false]"
                :list="booleanOptions"
                :model-value="row.options.default"
                clearable
                @update:model-value="handleDefaultChange(row, $event)"
              />
              <BkInput
                v-else
                :model-value="getEditableDefault(row)"
                :placeholder="t('默认值')"
                :disabled="row.type === 'schema'"
                :precision="row.type === 'integer' ? 0 : undefined"
                :type="['number', 'integer'].includes(row.type) ? 'number' : 'text'"
                @update:model-value="handleDefaultChange(row, $event)"
              />
            </td>

            <!-- Schema 说明在查看态展示文本，编辑态可直接输入。 -->
            <td
              class="w-auto"
              :class="{ 'control-cell': !readonly }"
            >
              <span
                v-if="readonly"
                class="readonly-value"
              >
                {{ row.description || '--' }}
              </span>
              <BkInput
                v-else
                v-model="row.description"
                :placeholder="t('schema说明')"
              />
            </td>

            <!-- 操作列仅在编辑态展示字段设置和删除入口。 -->
            <td
              v-if="!readonly"
              class="w-92px"
            >
              <div class="row-actions">
                <FieldSettingsPopover
                  v-if="row.type !== 'schema'"
                  v-model:description="row.description"
                  v-model:schema="row.options"
                  :field-name="`${location}.${row.name || '--'}`"
                  :type="row.type"
                />
                <BkButton
                  v-bk-tooltips="{ content: t('删除参数') }"
                  class="delete-button"
                  text
                  @click="removeRow(row.id)"
                >
                  <AgIcon
                    name="minus-circle-shape"
                    size="14"
                  />
                </BkButton>
              </div>
            </td>
          </tr>

          <!-- 当前参数分组没有数据时，用合并单元格展示空态。 -->
          <tr v-if="!rows.length">
            <td
              :colspan="readonly ? 5 : 6"
              class="empty-cell"
            >
              {{ t('暂无数据') }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 新增入口位于表格底部，并跟随当前参数位置创建对应行。 -->
    <div
      v-if="!readonly"
      class="add-row"
    >
      <BkButton
        text
        theme="primary"
        @click="addRow"
      >
        <AgIcon name="add-small" />
        {{ t('新增参数') }}
      </BkButton>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { schemaFieldTypeLabel } from '../../schema-fields';
import FieldSettingsPopover from './FieldSettingsPopover.vue';
import { createRequestParameter } from '../utils';
import {
  type IRequestParameterRow,
  type ParameterLocation,
  SCALAR_PARAMETER_TYPES,
  type ScalarParameterType,
} from '../types';

interface IProps {
  errors?: Record<string, string>
  location: ParameterLocation
  readonly?: boolean
}

interface IEmits {
  'clear-error': [id: string]
}

const rows = defineModel<IRequestParameterRow[]>({ default: () => [] });

const {
  errors = {},
  location,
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

/** 将默认值格式化为只读表格可展示的文本。 */
const formatValue = (value: unknown) => {
  if (value === undefined || value === null || value === '') {
    return '--';
  }

  return typeof value === 'object' ? JSON.stringify(value) : String(value);
};

/** 将默认值转换为输入框使用的字符串，空值保持为空。 */
const getEditableDefault = (row: IRequestParameterRow) => {
  const value = row.options.default;
  return value === undefined || value === null ? '' : String(value);
};

/** 更新参数默认值，并按参数类型进行数值转换或清空。 */
const handleDefaultChange = (
  row: IRequestParameterRow,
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

/** 切换基础参数类型，同时清空旧类型遗留的 Schema 配置。 */
const handleTypeChange = (
  row: IRequestParameterRow,
  value: unknown,
) => {
  if (!(SCALAR_PARAMETER_TYPES as readonly unknown[]).includes(value)) {
    return;
  }

  if (row.type === value) {
    return;
  }
  row.type = value as ScalarParameterType;
  delete row.sourceSchema;
  row.options = {};
};

/** 在当前 header、query 或 path 分组末尾新增空参数。 */
const addRow = () => {
  rows.value.push(createRequestParameter(location));
};

/** 删除指定参数行并清除对应校验错误。 */
const removeRow = (id: string) => {
  const index = rows.value.findIndex(row => row.id === id);

  if (index > -1) {
    rows.value.splice(index, 1);
    emit('clear-error', id);
  }
};
</script>

<style lang="scss" scoped>
.scalar-parameter-table {
  border: 1px solid var(--ag-border-color);

  &__scroll {
    overflow-x: auto;
  }

  table {
    width: 100%;
    min-width: 920px;
    table-layout: fixed;
    border-collapse: collapse;
  }

  &.is-readonly table {
    min-width: 800px;
  }

  th,
  td {
    height: 42px;
    padding: 0 12px;
    font-size: var(--ag-font-size-xs);
    text-align: left;
    border-right: 1px solid var(--ag-border-color-light);
    border-bottom: 1px solid var(--ag-border-color-light);

    &:last-child {
      border-right: 0;
    }
  }

  th {
    font-weight: 400;
    color: var(--ag-text-regular);
    background: var(--ag-bg-page);
  }

  tbody tr:last-child td {
    border-bottom: 0;
  }

  .type-column {
    width: 130px;
  }

  .default-column {
    width: 180px;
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
    line-height: 20px;
    word-break: break-all;
    white-space: normal;
  }

  .type-tag {
    display: inline-flex;
    align-items: center;
    height: 22px;
    padding: 0 8px;
    color: var(--ag-color-primary);
    background: #edf4ff;
    border-radius: 11px;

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

  .row-actions {
    display: flex;
    gap: 4px;
    align-items: center;
  }

  .delete-button {
    width: 28px;
    min-width: 28px;
    height: 28px;
    padding: 0;
    color: var(--ag-text-regular);

    &:hover {
      color: var(--ag-color-danger);
      background: #fff0f0;
    }
  }

  .empty-cell {
    height: 88px;
    color: var(--ag-text-muted);
    text-align: center;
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
