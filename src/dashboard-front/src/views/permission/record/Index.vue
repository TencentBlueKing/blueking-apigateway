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
  <div class="permission-record-container p-24px">
    <div class="header">
      <BkForm
        class="flex"
        label-width="120"
      >
        <BkFormItem
          :label="t('蓝鲸应用 ID')"
          label-width="98"
        >
          <BkInput
            v-model="filterData.bk_app_code"
            :placeholder="t('请输入应用 ID，按 Enter 搜索')"
            clearable
            class="w-282px"
          />
        </BkFormItem>
        <BkFormItem
          :label="t('授权维度')"
        >
          <BkSelect
            v-model="filterData.grant_dimension"
            class="w-282px"
          >
            <BkOption
              v-for="option of AUTHORIZATION_DIMENSION"
              :id="option.id"
              :key="option.id"
              :name="option.name"
            />
          </BkSelect>
        </BkFormItem>
        <BkFormItem
          :label="t('选择时间')"
          class="m-b-15px"
        >
          <BkDatePicker
            :key="dateKey"
            v-model="dateValue"
            class="w-282px"
            :placeholder="t('选择日期时间范围')"
            type="datetimerange"
            use-shortcut-text
            :shortcuts="shortcutsRange"
            :shortcut-selected-index="shortcutSelectedIndex"
            @shortcut-change="handleShortcutChange"
            @change="handleChange"
            @clear="handlePickClear"
            @pick-success="handlePickSuccess"
            @selection-mode-change="handleSelectionModeChange"
          />
        </BkFormItem>
      </BkForm>
    </div>
    <div>
      <AgTable
        ref="permissionTableRef"
        v-model:table-data="tableData"
        cache-identifier="PermissionRecord"
        show-settings
        resizable
        :expand-icon="false"
        :expandable="expandableConfig"
        :expanded-row-keys="expandableConfig.expandedRowKeys"
        :filter-value="filterValue"
        :api-method="getTableData"
        :columns="getTableColumns"
        :row-class-name="handleSetRowClass"
        @row-click="handleRowClick"
        @filter-change="handleFilterChange"
        @clear-filter="handleClearFilter"
      >
        <template #expandedRow="{row}">
          <AgTable
            v-model:table-data="row.handled_resources"
            size="small"
            local-page
            :max-height="378"
            :columns="historyExpandColumn"
          />
        </template>
      </AgTable>
    </div>

    <!-- 详情 -->
    <BkSideslider
      v-model:is-show="detailSliderConf.isShow"
      quick-close
      :title="detailSliderConf.title"
      :width="600"
    >
      <template #default>
        <div class="p-30px">
          <div class="ag-kv-list">
            <div class="item">
              <div class="key">
                {{ t("蓝鲸应用 ID：") }}
              </div>
              <div class="value">
                {{ curRecord.bk_app_code }}
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("申请人：") }}
              </div>
              <div class="value">
                <span v-if="!featureFlagStore.isEnableDisplayName">{{ curRecord.applied_by }}</span>
                <span v-else><bk-user-display-name :user-id="curRecord.applied_by" /></span>
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("授权维度：") }}
              </div>
              <div class="value">
                {{ curRecord.grant_dimension_display || "--" }}
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("权限期限：") }}
              </div>
              <div class="value">
                {{ curRecord.expire_days_display || "--" }}
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("申请理由：") }}
              </div>
              <div class="value">
                {{ curRecord.reason || "--" }}
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("申请时间：") }}
              </div>
              <div class="value">
                {{ curRecord.applied_time }}
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("审批人：") }}
              </div>
              <div class="value">
                <span v-if="!featureFlagStore.isEnableDisplayName">{{ curRecord.handled_by }}</span>
                <span v-else><bk-user-display-name :user-id="curRecord.handled_by" /></span>
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("审批时间：") }}
              </div>
              <div class="value">
                {{ curRecord.handled_time }}
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("审批状态：") }}
              </div>
              <div class="value">
                {{ APPROVAL_HISTORY_STATUS_MAP[curRecord.status as keyof typeof APPROVAL_HISTORY_STATUS_MAP] }}
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("审批内容：") }}
              </div>
              <div class="value">
                {{ curRecord.comment }}
              </div>
            </div>
            <div class="item">
              <div class="key">
                {{ t("资源信息：") }}
              </div>
              <div class="value">
                <AgTable
                  v-model:table-data="curRecord.handled_resources"
                  size="small"
                  :max-height="378"
                  local-page
                  :columns="resourceInfoColumn"
                />
              </div>
            </div>
          </div>
        </div>
      </template>
    </BkSideslider>
  </div>
</template>

<script setup lang="tsx">
import { openExternalLink } from '@/utils/safe-open';
import { DatePicker as BkDatePicker, Button } from 'bkui-vue';
import { getPermissionRecordList } from '@/services/source/gateway/permission';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type { ITimeRangeFilter } from '@/types/common';
import type { IResource } from '@/types/permission';
import type {
  IAppPermissionHandledResource,
  IAppPermissionRecordListOutput,
} from '@/services/types/gateway/permission.ts';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { RECENT_DATE_PRESETS, useDatePicker } from '@/hooks/use-date-picker';
import { sortByKey } from '../utils';
import { AUTHORIZATION_DIMENSION } from '@/constants';
import { APPROVAL_HISTORY_STATUS_MAP } from '@/enums';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import AgTable, {
  type FilterValue,
  type IAgTableInstance,
  type ITableColumn,
  type ITableQuery,
  type RowEventContext,
  type TableRow,
} from '@/components/base/ag-table';

// 扩展审批记录 DTO，补充运行时展开与详情视图状态
interface IRecordRow extends IAppPermissionRecordListOutput {
  isExpand?: boolean
  selection?: unknown[]
  isSelectAll?: boolean
  resourceList?: IResource[]
}

interface IRecordFilterData extends ITimeRangeFilter {
  bk_app_code: string
  grant_dimension: string
  [key: string]: unknown
}

const { t } = useI18n();
const featureFlagStore = useFeatureFlag();
const gatewayStore = useGateway();

const historyExpandColumn = shallowRef<ITableColumn<IAppPermissionHandledResource>[]>([
  {
    title: '#',
    colKey: 'serial-number',
    align: 'center',
  },
  {
    title: t('资源名称'),
    colKey: 'name',
    ellipsis: true,
  },
  {
    title: t('请求路径'),
    colKey: 'path',
    ellipsis: true,
    cell: (_h, { row }) => {
      return <span>{row.path || '--'}</span>;
    },
  },
  {
    title: t('请求方法'),
    colKey: 'method',
    ellipsis: true,
    cell: (_h, { row }) => {
      return <span>{row.method || '--'}</span>;
    },
  },
  {
    title: t('审批状态'),
    colKey: 'status',
    ellipsis: true,
    cell: (_h, { row }) => {
      return (
        <span class={['ag-tag', { [row.apply_status]: row.apply_status }]}>
          { row.apply_status === 'rejected' ? t('驳回') : t('通过') }
        </span>
      );
    },
  },
]);
const resourceInfoColumn = shallowRef<ITableColumn<IAppPermissionHandledResource>[]>([
  {
    title: t('资源名称'),
    colKey: 'name',
    ellipsis: true,
  },
  {
    title: t('审批状态'),
    colKey: 'status',
    ellipsis: true,
    cell: (_h, { row }) => {
      return (
        <span class={['ag-tag', { [row.apply_status]: row.apply_status }]}>
          { row.apply_status === 'rejected' ? t('驳回') : t('通过') }
        </span>
      );
    },
  },
]);
const tableRef = useTemplateRef<IAgTableInstance<IRecordRow>>('permissionTableRef');
const tableData = ref<IRecordRow[]>([]);
const filterData = ref<IRecordFilterData>({
  bk_app_code: '',
  grant_dimension: '',
  time_start: '',
  time_end: '',
});
const filterValue = ref<FilterValue>({});
const resourceList = ref<IResource[]>([]);
const expandableConfig = ref({
  expandColumn: false,
  expandedRowKeys: [] as number[],
  canExpand: (row: IRecordRow) => {
    return ['resource'].includes(row.grant_dimension);
  },
});
const dateKey = ref('dateKey');
const curRecord = ref<IRecordRow>({
  id: 0,
  bk_app_code: '',
  applied_by: '',
  applied_time: '',
  handled_by: '',
  handled_time: '',
  status: '',
  grant_dimension: '',
  comment: '',
  resourceList: [],
  resource_ids: [],
  grant_dimension_display: '',
  expire_days: 0,
  expire_days_display: '',
  reason: '',
  handled_resources: [],
  itsm_ticket_id: '',
  itsm_ticket_url: '',
});
const detailSliderConf = reactive({
  title: '',
  isShow: false,
});

const {
  dateValue,
  shortcutsRange,
  shortcutSelectedIndex,
  handleChange,
  handleClear,
  resetSelection,
  handleConfirm,
  handleShortcutChange,
  handleSelectionModeChange,
} = useDatePicker(filterData, { presets: RECENT_DATE_PRESETS });

const apigwId = computed(() => gatewayStore.apigwId);
const isEnabledITSMApply = computed(() => featureFlagStore?.flags?.ENABLE_ITSM4_PERMISSION_APPLY);
const getTableColumns = computed<ITableColumn<IRecordRow>[]>(() => {
  return [
    {
      title: t('蓝鲸应用 ID'),
      colKey: 'bk_app_code',
      ellipsis: true,
    },
    {
      title: t('授权维度'),
      colKey: 'grant_dimension',
      ellipsis: true,
      filter: {
        type: 'single',
        showConfirmAndReset: true,
        popupProps: { overlayInnerClassName: 'custom-radio-filter-wrapper' },
        list: AUTHORIZATION_DIMENSION.map(({ name, id }) => ({
          label: name,
          value: id,
        })),
      },
      cell: (_h, { row }) => {
        if (['resource'].includes(row.grant_dimension)) {
          return (
            <div class="flex items-center">
              <AgIcon
                name={row.isExpand ? 'down-shape' : 'right-shape'}
                size="10"
                class="mr-4px"
              />
              {`${row.grant_dimension_display} (${row.resource_ids?.length || '--'})`}
            </div>
          );
        }
        return row.grant_dimension_display || '--';
      },
    },
    {
      title: t('权限期限'),
      colKey: 'expire_days_display',
      ellipsis: true,
      cell: (_h, { row }) => {
        return row.expire_days_display || '--';
      },
    },
    {
      title: t('申请人'),
      colKey: 'applied_by',
      ellipsis: true,
      cell: (_h, { row }) =>
        !featureFlagStore.isEnableDisplayName
          ? <span>{row.applied_by || '--'}</span>
          : <span><bk-user-display-name user-id={row.applied_by} /></span>,
    },
    {
      title: t('审批时间'),
      colKey: 'handled_time',
      width: 260,
      ellipsis: true,
    },
    {
      title: t('审批人'),
      colKey: 'handled_by',
      ellipsis: true,
      cell: (_h, { row }) =>
        !featureFlagStore.isEnableDisplayName
          ? <span>{row.handled_by}</span>
          : <span><bk-user-display-name user-id={row.handled_by} /></span>,
    },
    {
      title: t('审批状态'),
      colKey: 'status',
      ellipsis: true,
      cell: (_h, { row }) => {
        const status = row.status as keyof typeof APPROVAL_HISTORY_STATUS_MAP | undefined;
        if (!status) return <span>--</span>;
        return (
          <span class={['ag-tag', status]}>
            {APPROVAL_HISTORY_STATUS_MAP[status]}
          </span>
        );
      },
    },
    {
      title: t('操作'),
      colKey: 'operate',
      fixed: 'right',
      ellipsis: true,
      cell: (_h, { row }) => {
        return (
          <div>
            <Button
              theme="primary"
              text
              onClick={(e: MouseEvent) => {
                handleShowRecord(e, row);
              }}
            >
              { t('详情') }
            </Button>
          </div>
        );
      },
    },
  ];
});

watch(() => filterData, () => {
  filterValue.value = Object.assign({}, filterData.value);
  getList();
}, { deep: true });

function getList() {
  tableRef.value?.fetchData(filterData.value, { resetPage: true });
};

const getTableData = async (params: ITableQuery): Promise<ICountAndResults<IRecordRow>> => {
  const results = await getPermissionRecordList(apigwId.value, params);
  return results ?? {
    count: 0,
    results: [],
  };
};

const handleFilterChange = (filterItem: FilterValue) => {
  filterData.value = Object.assign(filterData.value, filterItem);
  filterValue.value = { ...filterItem };
};

const handleRowClick = ({ e, row }: RowEventContext<TableRow<IRecordRow>>) => {
  e.stopPropagation();
  if (row.grant_dimension.includes('resource')) {
    row.isExpand = !row.isExpand;
    expandableConfig.value.expandedRowKeys
      = expandableConfig.value.expandedRowKeys.filter(item => item === row.id);
    const curExpandRow = row.isExpand ? row : null;
    if (row.isExpand) {
      expandableConfig.value.expandedRowKeys.push(row.id);
    }
    else {
      expandableConfig.value.expandedRowKeys
        = expandableConfig.value.expandedRowKeys.filter(item => item !== row.id);
    }
    tableData.value.forEach((item) => {
      const isExpand = item.id === curExpandRow?.id;
      item.isExpand = isExpand;
      if (!isExpand) {
        Object.assign(item, {
          isExpand: false,
          selection: [],
          isSelectAll: true,
        });
      }
    });
  }
};

const handlePickSuccess = () => {
  handleConfirm();
};

const handlePickClear = () => {
  handleClear();
};

const handleSetRowClass = ({ row }: { row: IRecordRow }) => {
  if (row.grant_dimension.includes('resource')) {
    return 'cursor-pointer';
  }
  return '';
};

// 展示详情
const handleShowRecord = (e: MouseEvent, data: IRecordRow) => {
  e.stopPropagation();
  // 如果是itsm单据，跳转去itsm查看详情
  if (isEnabledITSMApply.value && Boolean(data?.itsm_ticket_url) && Boolean(data?.itsm_ticket_id)) {
    openExternalLink(data.itsm_ticket_url);
    return;
  }
  const results: IResource[] = [];
  detailSliderConf.title = `${t('申请应用：')}${data.bk_app_code}`;
  curRecord.value = Object.assign({}, {
    ...data,
    resourceList: [],
  });
  curRecord.value.resource_ids.forEach((resourceId) => {
    resourceList.value.forEach((item) => {
      if (item.id === resourceId) {
        results.push(item);
      }
    });
  });

  curRecord.value.resourceList = sortByKey(results, 'path');
  detailSliderConf.isShow = true;
};

const handleClearFilter = () => {
  filterData.value = {
    bk_app_code: '',
    grant_dimension: '',
    time_start: '',
    time_end: '',
  };
  filterValue.value = {};
  resetSelection();
  dateKey.value = String(+new Date());
};
</script>

<style lang="scss" scoped>
.permission-record-container {
  .header {
    .bk-form-item {
      margin-bottom: 16px;
    }
  }
}

.ag-kv-list {
  padding: 10px 20px;
  background: var(--ag-bg-subtle);
  border: 1px solid var(--ag-border-color-subtle);
  border-radius: var(--ag-radius-sm);

  .item {
    display: flex;
    font-size: var(--ag-font-size-base);
    line-height: 40px;
    border-bottom: 1px dashed var(--ag-border-color);

    &:last-child {
      border-bottom: none;
    }

    .key {
      min-width: 130px;
      padding-right: 24px;
      color: var(--ag-text-regular);
      text-align: right;
    }

    .value {
      flex: 1;
      padding-top: 10px;
      line-height: 22px;
      color: var(--ag-text-primary);
    }
  }
}

:deep(.t-table__header) {
  .t-table__ellipsis {
    font-weight: 700 !important;
    color: var(--ag-text-regular) !important;
  }
}

:deep(.t-table__expanded-row) {
  .t-table__row-full-element {
    padding: 0;
  }

  td,
  th {
    height: 42px !important;
    padding: 0 !important;
    cursor: default !important;
  }
}
</style>
