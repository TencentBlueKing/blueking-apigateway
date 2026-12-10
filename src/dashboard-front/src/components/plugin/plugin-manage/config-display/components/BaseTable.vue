<template>
  <div class="min-w-0 overflow-x-auto">
    <table class="config-display-table">
      <thead>
        <tr>
          <th
            v-for="(col, index) in columns"
            :key="index"
            :style="index === 0 ? { width: firstColWidth, minWidth: firstColWidth } : undefined"
          >
            {{ col.label }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in data"
          :key="row.key"
        >
          <td
            v-for="(col, index) in columns"
            :key="index"
            :style="index === 0 ? { width: firstColWidth, minWidth: firstColWidth } : undefined"
            :rowspan="row.rowspan"
          >
            <slot
              :name="col.field"
              :row="row"
            >
              {{ renderValue(row, col) }}
            </slot>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup lang="ts" generic="TRow extends IBaseTableRow = IBaseTableRow">
import type { IBaseTableRow, IColumn } from '../types';

interface IProps {
  columns: IColumn<TRow>[]
  data: TRow[]
}

const { columns, data } = defineProps<IProps>();

// auto 使用统一的基础列宽，长字段仍可通过自动表格布局撑宽第一列。
const firstColWidth = computed(() => {
  const width = columns[0]?.width;
  if (width === undefined || width === 'auto') {
    return '200px';
  }
  return typeof width === 'number' || /^\d+(\.\d+)?$/.test(width) ? `${width}px` : width;
});

const renderValue = (row: TRow, col: IColumn<TRow>) => {
  const rawValue = col.field ? (row as Record<string, unknown>)[col.field] : undefined;
  const cellWithRender = rawValue && typeof rawValue === 'object' && 'valueRender' in rawValue
    ? (rawValue as { valueRender?: (ctx: { row: TRow }) => unknown })
    : null;
  const rowField = cellWithRender?.valueRender?.({ row }) || rawValue;
  if (['boolean', 'number'].includes(typeof rowField)) {
    return String(rowField);
  }
  return rowField || '--';
};

</script>

<style scoped lang="scss">
.config-display-table {
  width: 100%;
  font-size: var(--ag-font-size-xs);
  table-layout: auto;
  border-collapse: collapse;
  border: 1px solid var(--ag-border-color);

  tr {
    height: 40px;

    th {
      font-weight: normal;
      color: var(--ag-text-primary);
      text-align: left;
      background-color: var(--ag-bg-subtle);
    }

    th:first-of-type, td:first-child {
      text-align: right;
      white-space: nowrap;
      background-color: var(--ag-bg-subtle);
    }

    th, td {
      box-sizing: border-box;
      padding: 0 16px;
      overflow-wrap: anywhere;
      border: 1px solid var(--ag-border-color);
    }

    td {
      color: var(--ag-text-regular);
    }
  }
}
</style>
