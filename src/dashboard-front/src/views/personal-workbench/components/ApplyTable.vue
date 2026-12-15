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
    class="p-16px personal-workbench-table"
    :class="applyStatus"
  >
    <BasicForm
      ref="basicFormRef"
      v-model:form-data="filterData"
      :selected-rows="selectedRows"
      :is-show-selection="isShowSelection"
      :is-show-applicant="!['applied'].includes(applyStatus)"
      @batch-approval="handleBatchApproval"
    />
    <AgTable
      ref="tableRef"
      v-model:table-data="tableData"
      v-model:selected-row-keys="selectedRowKeys"
      v-model:settings="settings"
      show-settings
      show-cell-empty-content
      :immediate="false"
      :show-selection="isShowSelection"
      :table-empty-type="tableEmptyType"
      :expand-icon="false"
      :expandable="expandableConfig"
      :expanded-row-keys="expandableConfig.expandedRowKeys"
      :show-first-full-row="selectedRows.length > 0"
      :disabled-check-selection="isITSMApproval"
      :filter-value="filterData"
      :api-method="getTableData"
      :columns="tableColumns"
      :row-class-name="getRowClass"
      :loading="tableLoading"
      :cache-identifier="cacheIdentifier"
      @row-click="handleRowClick"
      @filter-change="handleFilterChange"
      @selection-change="handleSelectionChange"
      @clear-filter="handleClearFilter"
    >
      <template #selectionPopoverContent>
        {{ t('单据接入了 ITSM，ITSM 不支持批量审批') }}
      </template>
      <template #expandedRow="{ row }">
        <BkLoading
          :loading="lastExpandRow?.isLoading"
          :z-index="999"
        >
          <AgTable
            ref="childTableRef"
            v-model:table-data="row.resources"
            v-model:selected-row-keys="curPermission.resource_ids"
            size="small"
            local-page
            :max-height="378"
            :show-first-full-row="isShowSelection && curPermission.resource_ids?.length > 0"
            :show-selection="isShowSelection && !isITSMApproval(row)"
            :columns="childrenColumns"
            @selection-change="(selection) => handleChildSelectionChange(row, selection)"
          />
        </BkLoading>
      </template>
    </AgTable>
  </div>

  <!-- 审批详情 -->
  <ApprovalDetailSlider
    v-model:approval-slider-conf="approvalSliderConf"
    :active-tab="activeTab"
    :approval-detail="approvalSliderDetail"
  />

  <!-- 批量审批 -->
  <BatchApproval
    v-model:dialog-params="batchApplyDialogConf"
    v-model:action-params="curAction"
    :title="batchApplyDialogConfTitle"
    :selections="selectedRows"
    @approved="handleApprovedPermission"
    @rejected="handleRejectedPermission"
  />

  <!-- 全部通过/全部驳回操作 -->
  <ApprovalDialog
    v-model:dialog-config="applyActionDialogConf"
    v-model:form-data="curAction"
    :is-gateway="isGateway"
    :cur-permission="curPermission"
    @approved="handleSubmitApprove"
  />
</template>

<script setup lang="tsx">
import { openExternalLink } from '@/utils/safe-open';
import { Button, Message, Popover } from 'bkui-vue';
import { debounce } from 'lodash-es';
import { locale, t } from '@/locales';
import type { IResource } from '@/types/permission';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type {
  IApplyStatus,
  IFomDataQuery,
  IPermission,
  IPersonalWorkbenchFilter,
  IPersonalWorkbenchUIState,
  ITabKey,
} from '@/types/personal-workbench.ts';
import type {
  IApprovalStatus,
  IPersonalWorkbenchFilterOptionResponse,
  IPersonalWorkbenchListQuery,
  IPersonalWorkbenchListResponse,
} from '@/services/types/me/workbench.ts';
import type { IAppPermissionApplyApprovalInputSLZ } from '@/services/types/gateway/permission.ts';
import type { IMCPServerAppPermissionApplyUpdateInputSLZ } from '@/services/types/gateway/mcp-server/permission.ts';
import {
  cancelGatewayApplied,
  cancelMcpApplied,
  deleteGatewayApplied,
  deleteMcpApplied,
  getGatewayFilterOptions,
  getMcpGatewayFilterOptions,
  getWorkbenchMcpServerOptions,
} from '@/services/source/me/workbench';
import { updatePermissionStatus } from '@/services/source/gateway/permission';
import { patchMcpAppPermissionApplyStatus } from '@/services/source/gateway/mcp-server/permission';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { usePersonalWorkbench } from '@/stores/usePersonalWorkbench';
import { popInfoBox } from '@/utils/pop-info-box';
import { GRANT_DIMENSION_TYPE_LIST } from '@/constants';
import { APPROVAL_HISTORY_STATUS_MAP, APPROVAL_STATUS_MAP } from '@/enums';
import { getDefaultFormData } from '@/views/personal-workbench/common/constants';
import { resolveApproverTagsProps } from '@/views/personal-workbench/common/approver-display';
import { filterSimpleEmpty } from '@/utils/filter-empty-values';
import { toTimeRangeQuery } from '@/utils/time-range';
import { getGatewayDisplayName, getGatewayFullName } from '@/utils/gateway-name';
import BatchApproval from '@/views/permission/apply/components/BatchApproval.vue';
import ApprovalDialog from '@/views/permission/apply/components/ApprovalDialog.vue';
import ApprovalDetailSlider from '@/views/mcp-server/permission/components/ApprovalDetailSlider.vue';
import BasicForm from '@/views/personal-workbench/components/Form.vue';
import AgTable, {
  type FilterValue,
  type IAgTableInstance,
  type ITableColumn,
  type ITableEmptyType,
  type ITableSelection,
  type RowEventContext,
  type TableRow,
} from '@/components/base/ag-table';
import AgOverflowTags from '@/components/base/ag-overflow-tags/Index.vue';

type IWorkbenchRow = TableRow<IPersonalWorkbenchUIState>;

interface IProps {
  activeTab?: ITabKey
  applyStatus?: IApprovalStatus
  remoteMethod?: (params: IPersonalWorkbenchListQuery) => Promise<ICountAndResults<IPersonalWorkbenchListResponse>>
}

const {
  applyStatus = 'pending',
  activeTab = 'gateway',
  remoteMethod = undefined,
} = defineProps<IProps>();

const featureFlagStore = useFeatureFlag();
const { getMyPendingData } = usePersonalWorkbench();

const basicFormRef = useTemplateRef<InstanceType<typeof BasicForm>>('basicFormRef');
const tableRef = useTemplateRef<IAgTableInstance<IPersonalWorkbenchUIState>>('tableRef');
const childTableRef = useTemplateRef<IAgTableInstance<IResource>>('childTableRef');
const tableData = ref<IPersonalWorkbenchUIState[]>([]);
const selectedRows = ref<IPersonalWorkbenchUIState[]>([]);
const selectedRowKeys = ref<(string | number)[]>([]);
const settings = ref(null);
const tableLoading = ref(false);
const tableEmptyType = ref<ITableEmptyType>('empty');
const applyActionDialogConf = ref({
  isShow: false,
  isLoading: false,
  title: t('通过申请'),
});
const batchApplyDialogConf = ref({
  isLoading: false,
  isShow: false,
});
const approvalSliderConf = ref({
  isShow: false,
  title: '',
});
const approvalSliderDetail = ref<Partial<IPersonalWorkbenchListResponse> | null>(null);
const filterData = ref<FilterValue | IPersonalWorkbenchFilter>(getDefaultFormData());
const expandableConfig = ref({
  expandColumn: false,
  expandedRowKeys: [] as number[],
  canExpand: (row: IPersonalWorkbenchUIState) => {
    return ['resource'].includes(row.grant_dimension ?? '');
  },
});
const curAction = ref<IFomDataQuery>({
  status: '',
  ids: [],
  part_resource_ids: {},
});
const curPermission = ref<IPermission>({
  bk_app_code: '',
  grant_dimension: '',
  resources: [],
  selection: [],
  resource_ids: [],
  isSelectAll: true,
});
// 缓存上一个展开行
const lastExpandRow = ref<IWorkbenchRow | null>(null);
const gatewayList = ref<IPersonalWorkbenchFilterOptionResponse[]>([]);
const mcpServerList = ref<IPersonalWorkbenchFilterOptionResponse[]>([]);
const childrenColumns = shallowRef<ITableColumn<IResource>[]>([
  {
    title: '',
    colKey: 'serial-number',
    align: 'center',
    width: 80,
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
  },
  {
    title: t('请求方法'),
    colKey: 'method',
    ellipsis: true,
  },
]);

const isEnabledITSMApply = computed(() => featureFlagStore?.flags?.ENABLE_ITSM4_PERMISSION_APPLY);
const isGateway = computed(() => ['gateway'].includes(activeTab));
const isPending = computed(() => ['pending'].includes(applyStatus));
const isApplied = computed(() => ['applied'].includes(applyStatus));
const isShowSelection = computed(() => isGateway.value && isPending.value);
// 操作列宽度：我的待办需展示审批按钮，我的申请需展示详情/撤销/删除
const operateColumnWidth = computed(() => {
  if (isPending.value) return locale.value.indexOf('en') > -1 ? 200 : 140;
  if (isApplied.value) return 160;
  return 84;
});
// 批量审批dialog的title
const batchApplyDialogConfTitle = computed(() => {
  return t(
    '将对以下{permissionSelectListTemplate}个权限申请单进行审批',
    { permissionSelectListTemplate: selectedRows.value.length });
});
const approvalStatusMap = computed(() => isGateway.value ? APPROVAL_HISTORY_STATUS_MAP : APPROVAL_STATUS_MAP);
const approvalStatusList = computed(() =>
  Object.entries(approvalStatusMap.value)
    .filter(([value]) => {
      // 已撤销状态仅在"我的申请"中提供筛选
      if (value === 'canceled') return applyStatus === 'applied';
      // 我的已办不展示待审批筛选项
      if (value === 'pending' && applyStatus === 'handled') return false;
      return true;
    })
    .map(([value, label]) => ({
      value,
      label,
    })),
);

// 授权维度：资源维度需要带上资源数量
const getGrantDimensionText = (row: IWorkbenchRow) =>
  `${row.grant_dimension_display} (${row.resources?.length || 0})`;

const checkTextOverflow = (el: HTMLElement | null) => Boolean(el && el.scrollWidth > el.clientWidth);

// 文本溢出时才展示 tooltip，避免完整可见时重复提示
const handleDimensionMouseEnter = (e: MouseEvent, row: IWorkbenchRow) => {
  const isOverflow = checkTextOverflow(e.currentTarget as HTMLElement);
  if (row.isGrantDimensionOverflow !== isOverflow) {
    row.isGrantDimensionOverflow = isOverflow;
  }
};

const handleDimensionMouseLeave = (row: IWorkbenchRow) => {
  if (row.isGrantDimensionOverflow) {
    delete row.isGrantDimensionOverflow;
  }
};

const getWorkbenchGateway = (row: IWorkbenchRow) => {
  const name = row.gateway_name || row?.mcp_server?.gateway_name || '';
  const matchedGateway = gatewayList.value.find(item =>
    item.id === row.gateway_id || item.name === name,
  );
  const displayName = row.gateway_display_name
    || row?.mcp_server?.gateway_display_name
    || matchedGateway?.display_name;

  return {
    name,
    displayName: getGatewayDisplayName({
      name,
      display_name: displayName,
    }),
    // 原始展示名是否有值，用于决定是否展示 ID 辅助行
    hasDisplayName: Boolean(displayName),
  };
};

const tableColumns = computed<ITableColumn<IPersonalWorkbenchUIState>[]>(() => {
  const gatewayAppCodeColumn: ITableColumn<IPersonalWorkbenchUIState>[] = [
    {
      title: t('网关'),
      colKey: 'gateway_id',
      ellipsis: false,
      width: 200,
      fixed: 'left',
      filter: {
        type: 'single',
        showConfirmAndReset: true,
        popupProps: { overlayInnerClassName: 'custom-radio-filter-wrapper' },
        list: gatewayList.value.map((item: IPersonalWorkbenchFilterOptionResponse) => ({
          label: getGatewayFullName(item),
          value: item.id,
        })),
      },
      cell: (_h, { row }) => {
        const { name, displayName, hasDisplayName } = getWorkbenchGateway(row);

        // 展示名与 ID 两行共用同一套溢出 tooltip 逻辑，抽成小函数避免重复
        const renderLine = (content: string, className: string) => (
          <span
            class={`truncate ${className}`}
            v-bk-tooltips={{
              content,
              placement: 'top',
              disabled: !row.isOverflow,
              extCls: 'max-w-480px',
            }}
            onMouseenter={(e: MouseEvent) => tableRef.value?.handleCellEnter({
              e,
              row,
            })}
            onMouseleave={() => tableRef.value?.handleCellLeave({ row })}
          >
            {content}
          </span>
        );

        return (
          <div class="min-w-0 flex flex-col justify-center lh-20px">
            {renderLine(displayName, 'color-#63656e font-700')}
            {hasDisplayName && renderLine(name, 'color-#979ba5 text-12px')}
          </div>
        );
      },
    },
    {
      title: t('蓝鲸应用 ID'),
      colKey: 'bk_app_code',
      width: 180,
      ellipsis: true,
    },
  ];

  const rawColumns: ITableColumn<IPersonalWorkbenchUIState>[] = [
    {
      colKey: 'applied_by',
      title: t('申请人'),
      ellipsis: true,
      width: 120,
      cell: (_h, { row }) => {
        if (!row?.applied_by) return '--';

        return featureFlagStore.isEnableDisplayName
          ? <span><bk-user-display-name user-id={row.applied_by} /></span>
          : <span>{row.applied_by}</span>;
      },
    },
    {
      title: t('申请时间'),
      colKey: 'applied_time',
      ellipsis: true,
      width: 220,
      cell: (_h, { row }) => {
        return row?.applied_time || row?.created_time || '--';
      },
    },
    {
      colKey: 'approvers',
      title: t('审批人'),
      ellipsis: true,
      width: 160,
      cell: (_h, { row }) => {
        const approverProps = resolveApproverTagsProps(row, featureFlagStore.isEnableDisplayName);
        if (!approverProps) return '--';

        return (
          <div class="w-full">
            <AgOverflowTags
              data={approverProps.data}
              is-enable-display-name={approverProps.isEnableDisplayName}
            />
          </div>
        );
      },
    },
    {
      title: t('审批状态'),
      colKey: 'status',
      ellipsis: true,
      width: 160,
      filter: {
        type: 'single',
        showConfirmAndReset: true,
        popupProps: { overlayInnerClassName: 'custom-radio-filter-wrapper' },
        list: approvalStatusList.value.map(({ label, value }) => ({
          label,
          value,
        })),
      },
      cell: (_h, { row }) => {
        const statusKey = row?.status as keyof typeof approvalStatusMap.value;
        const status = approvalStatusMap.value[statusKey] ?? '--';
        return (
          <span class={['ag-tag', { [row.status]: row.status }]}>
            {status}
          </span>
        );
      },
    },
    {
      title: t('操作'),
      colKey: 'operate',
      fixed: 'right',
      width: operateColumnWidth.value,
      cell: (_h, { row }) => {
        const isItsm = isITSMApproval(row);

        if (isPending.value) {
          if (isItsm) {
            return (
              <Button
                text
                theme="primary"
                onClick={() => {
                  openExternalLink(row?.itsm_ticket_url);
                }}
              >
                {t('跳转到ITSM')}
              </Button>
            );
          }

          if (isGateway.value) {
            // 是否展开了资源行
            const isExpandResource = expandableConfig.value.expandedRowKeys.includes(row.id)
              && !['api'].includes(row.grant_dimension ?? '');

            // 当前行自己的选中数量
            const selectedLen = row.selection?.length || lastExpandRow.value?.resource_ids?.length || 0;
            const totalLen = row.resources?.length ?? 0;

            // 没展开 → 全部通过
            // 已展开未选中 → 全部通过
            if (!isExpandResource || (isExpandResource && selectedLen < 1)) {
              row.isSelectAll = true;
            }
            else {
              // 选中 == 总数 → 全部通过
              // 选中 != 总数 → 部分通过
              row.isSelectAll = (isExpandResource && selectedLen < 1) || (totalLen > 0 && selectedLen === totalLen);
            }

            // 展开了 + 一个都没选 → 才 disabled
            const disabled = isExpandResource && selectedLen === 0;

            return (
              <div class="flex">
                <Popover content={t('请选择资源')} disabled={!disabled}>
                  <Button
                    class="mr-8px"
                    theme="primary"
                    text
                    disabled={disabled}
                    onClick={(e: MouseEvent) => {
                      handleShowGatewayApprove(e, row);
                    }}
                  >
                    {row.isSelectAll ? t('全部通过') : t('部分通过')}
                  </Button>
                </Popover>
                <Button
                  theme="primary"
                  text
                  onClick={(e: MouseEvent) => {
                    handleShowGatewayReject(e, row);
                  }}
                >
                  {t('全部驳回')}
                </Button>
              </div>
            );
          }

          return (
            <div>
              <Button
                text
                theme="primary"
                class="mr-8px"
                onClick={(e: MouseEvent) => {
                  handleShowMcpApprove(row, 'approved', e);
                }}
              >
                { t('通过') }
              </Button>
              <Button
                text
                theme="primary"
                onClick={(e: MouseEvent) => {
                  handleShowMcpApprove(row, 'rejected', e);
                }}
              >
                { t('驳回') }
              </Button>
            </div>
          );
        }

        if (isApplied.value) {
          // 待审批的申请支持撤销，已撤销的申请支持删除
          const canCancel = row.status === 'pending';
          const isCanceled = row.status === 'canceled';
          const detailText = isItsm && canCancel ? t('跳转到ITSM') : t('详情');

          return (
            <div class="flex items-center">
              <Button
                text
                theme="primary"
                class="mr-8px"
                onClick={(e: MouseEvent) => {
                  e?.stopPropagation();
                  handleShowDetail(row);
                }}
              >
                {detailText}
              </Button>
              {canCancel && (
                <Button
                  text
                  theme="primary"
                  onClick={(e: MouseEvent) => {
                    e?.stopPropagation();
                    handleCancelApply(row);
                  }}
                >
                  {t('撤销')}
                </Button>
              )}
              {isCanceled && (
                <Button
                  text
                  theme="primary"
                  onClick={(e: MouseEvent) => {
                    e?.stopPropagation();
                    handleDeleteApply(row);
                  }}
                >
                  {t('删除')}
                </Button>
              )}
            </div>
          );
        }

        return (
          <Button
            text
            theme="primary"
            onClick={(e: MouseEvent) => {
              e?.stopPropagation();
              handleShowDetail(row);
            }}
          >
            {t('详情')}
          </Button>
        );
      },
    },
  ];

  const columns = rawColumns.filter((col) => {
    if (['applied_by'].includes(col.colKey ?? '') && ['applied'].includes(applyStatus)) {
      return false;
    }

    if (['handled_by'].includes(col.colKey ?? '') && !['applied'].includes(applyStatus)) {
      return false;
    }

    return true;
  });

  const gatewayColumns: ITableColumn<IPersonalWorkbenchUIState>[] = [
    ...gatewayAppCodeColumn,
    {
      title: t('授权维度'),
      colKey: 'grant_dimension',
      ellipsis: true,
      width: 120,
      filter: {
        type: 'single',
        showConfirmAndReset: true,
        popupProps: { overlayInnerClassName: 'custom-radio-filter-wrapper' },
        list: GRANT_DIMENSION_TYPE_LIST,
      },
      cell: (_h, { row }) => {
        if (['resource'].includes(row.grant_dimension ?? '')) {
          return (
            <div class="flex items-center min-w-0">
              <ag-icon
                name={expandableConfig.value.expandedRowKeys.includes(Number(row.id)) ? 'down-shape' : 'right-shape'}
                size="10"
                class="mr-4px shrink-0"
              />
              <span
                v-bk-tooltips={{
                  content: getGrantDimensionText(row),
                  disabled: !row.isGrantDimensionOverflow,
                }}
                class="truncate"
                onMouseenter={(e: MouseEvent) => handleDimensionMouseEnter(e, row)}
                onMouseleave={() => handleDimensionMouseLeave(row)}
              >
                {getGrantDimensionText(row)}
              </span>
            </div>
          );
        }
        return row.grant_dimension_display || '--';
      },
    },
    {
      colKey: 'expire_days_display',
      title: t('权限期限'),
      ellipsis: true,
      width: 100,
    },
    {
      colKey: 'reason',
      title: t('申请理由'),
      ellipsis: true,
      width: 100,
    },
    ...columns,
  ];

  const mcpColumns: ITableColumn<IPersonalWorkbenchUIState>[] = [
    ...gatewayAppCodeColumn,
    {
      title: 'MCP Server',
      colKey: 'mcp_server_id',
      ellipsis: true,
      filter: {
        type: 'single',
        showConfirmAndReset: true,
        popupProps: { overlayInnerClassName: 'custom-radio-filter-wrapper' },
        list: mcpServerList.value.map((item: IPersonalWorkbenchFilterOptionResponse) => ({
          label: `${item.title} (${item.name})`,
          value: item.id,
        })),
      },
      cell: (_h, { row }) => {
        const { name, title = '' } = row?.mcp_server ?? {};

        if (!name) return '--';

        const validTitle = title && typeof title === 'string' ? title : '';

        return validTitle ? `${validTitle} (${name})` : name;
      },
    },
    ...columns,
  ];

  return isGateway.value ? gatewayColumns : mcpColumns;
});
const getAppliedBy = computed(() =>
  Array.isArray(filterData.value.applied_by) ? filterData.value.applied_by.join() : filterData.value.applied_by,
);
const cacheIdentifier = computed(() => `personal-workbench-${applyStatus}-${activeTab}`);

const getList = async () => {
  const params = {
    ...filterData.value,
    applied_by: getAppliedBy.value,
  };
  tableLoading.value = true;
  try {
    return await tableRef.value?.fetchData(filterSimpleEmpty(params), { resetPage: true });
  }
  finally {
    tableLoading.value = false;
  }
};

const getTableData = async (params: {
  offset: number
  limit: number
}): Promise<ICountAndResults<IPersonalWorkbenchUIState>> => {
  // 触发表格组件watch
  settings.value = null;
  const { time_start, time_end, ...filters } = filterData.value;
  const queryParams: IPersonalWorkbenchListQuery = {
    ...params,
    ...filters,
    // 时间两端都是有效秒数时才成对传，不传空字符串
    ...toTimeRangeQuery({
      time_start,
      time_end,
    }),
    applied_by: getAppliedBy.value,
  };
  const res = await remoteMethod?.(filterSimpleEmpty(queryParams));
  return res ?? {
    count: 0,
    results: [],
  };
};

const fetchGatewayFilterOptions = async () => {
  try {
    const requestList = isGateway.value
      ? getGatewayFilterOptions({ type: applyStatus })
      : getMcpGatewayFilterOptions({ type: applyStatus });

    const res = await requestList;
    gatewayList.value = Array.isArray(res) ? res : [];
  }
  catch {
    gatewayList.value = [];
  }
};

const fetchMcpServerFilterOptions = async () => {
  try {
    const res = await getWorkbenchMcpServerOptions({ type: applyStatus });
    mcpServerList.value = res ?? [];
  }
  catch {
    mcpServerList.value = [];
  }
};
fetchMcpServerFilterOptions();

const isITSMApproval = (row: IWorkbenchRow) => {
  return Boolean(isEnabledITSMApply.value && row.itsm_ticket_url && row.itsm_ticket_id);
};

// 查看申请详情
const handleShowDetail = (row: IWorkbenchRow) => {
  if (isITSMApproval(row)) {
    openExternalLink(row?.itsm_ticket_url);
    return;
  }

  approvalSliderConf.value = {
    isShow: true,
    title: `${t('申请应用：')}${row.bk_app_code}`,
  };
  approvalSliderDetail.value = { ...row };
};

// 撤销申请（仅待审批的申请支持撤销）
const handleCancelApply = (row: IWorkbenchRow) => {
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认撤销该申请？'),
    subTitle: t('撤销后该申请将无法继续审批，请谨慎操作'),
    confirmText: t('撤销'),
    cancelText: t('取消'),
    onConfirm: async () => {
      try {
        const request = isGateway.value ? cancelGatewayApplied : cancelMcpApplied;
        await request(row.id);
        Message({
          message: t('撤销成功'),
          theme: 'success',
        });
        getList();
      }
      catch (e: unknown) {
        const err = e as { error?: { message?: string } };
        Message({
          message: err?.error?.message,
          theme: 'error',
        });
      }
    },
  });
};

// 删除申请（仅已撤销的申请支持删除）
const handleDeleteApply = (row: IWorkbenchRow) => {
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认删除该申请？'),
    subTitle: t('删除后该申请将无法恢复，请谨慎操作'),
    confirmText: t('删除'),
    cancelText: t('取消'),
    confirmButtonTheme: 'danger',
    onConfirm: async () => {
      try {
        const request = isGateway.value ? deleteGatewayApplied : deleteMcpApplied;
        await request(row.id);
        Message({
          message: t('删除成功'),
          theme: 'success',
        });
        getList();
      }
      catch (e: unknown) {
        const err = e as { error?: { message?: string } };
        Message({
          message: err?.error?.message,
          theme: 'error',
        });
      }
    },
  });
};

// 批量网关审批提交
const handleGatewayApproveReject = async () => {
  try {
    let params = { ...curAction.value };
    const { isSelectAll, selection } = curPermission.value;

    const id = params?.ids?.[0] || '';

    // 部分通过逻辑
    if (
      ['approved'].includes(params.status as IApplyStatus)
      && expandableConfig.value.expandedRowKeys.includes(id as number)
      && !!selection?.length
      && !isSelectAll
    ) {
      params = Object.assign(params, {
        status: 'partial_approved',
        part_resource_ids: { [id]: selection?.map((item: IResource) => item.id) },
      });
    }
    let gatewayIdList: number[] = [curAction.value.gateway_id!];

    if (batchApplyDialogConf.value.isShow) {
      gatewayIdList = selectedRows.value.map(item => item.gateway_id ?? 0);
    }

    const validUniqueIds = [...new Set(gatewayIdList.filter(id => id && !isNaN(id)))];

    const requestPromises = validUniqueIds.map(agId =>
      updatePermissionStatus(agId as number, params as IAppPermissionApplyApprovalInputSLZ),
    );

    await Promise.all(requestPromises);

    batchApplyDialogConf.value.isShow = false;
    applyActionDialogConf.value.isShow = false;

    Message({
      message: t('操作成功'),
      theme: 'success',
    });
    handleClearSelection();
    getList();
    getMyPendingData();
  }
  catch (e: unknown) {
    const err = e as { error?: { message?: string } };
    Message({
      message: err?.error?.message,
      theme: 'error',
    });
  }
};

//  MCP审批提交
const handleMcpApproveReject = async () => {
  try {
    applyActionDialogConf.value.isLoading = true;

    const { id, gateway_id, mcp_server_id } = curAction.value;

    await patchMcpAppPermissionApplyStatus(
      gateway_id as number,
      mcp_server_id as number,
      id as number,
      curAction.value as IMCPServerAppPermissionApplyUpdateInputSLZ,
    );

    applyActionDialogConf.value.isShow = false;

    Message({
      message: t('操作成功'),
      theme: 'success',
    });
    getList();
    getMyPendingData();
  }
  catch (e: unknown) {
    const err = e as { error?: { message?: string } };
    Message({
      message: err?.error?.message,
      theme: 'error',
    });
  }
  finally {
    applyActionDialogConf.value.isLoading = false;
  }
};

const handleFilterChange = (filterItem: FilterValue) => {
  filterData.value = { ...filterItem };
};

const handleRowClick = ({ e, row }: RowEventContext<IWorkbenchRow>) => {
  e.stopPropagation();

  if (!row?.grant_dimension?.includes('resource')) return;

  const rowId = Number(row.id);
  const isNowExpand = expandableConfig.value.expandedRowKeys.includes(rowId);

  // 切换展开/收起
  expandableConfig.value.expandedRowKeys = isNowExpand ? [] : [rowId];

  // 重置上一个展开行
  if (lastExpandRow.value && lastExpandRow.value !== row) {
    handleResetExpandSelection();
    Object.assign(lastExpandRow.value, {
      isLoading: false,
      isExpand: false,
    });
  }

  lastExpandRow.value = !isNowExpand ? row : null;

  if (lastExpandRow.value) lastExpandRow.value.isLoading = true;

  setTimeout(() => {
    if (lastExpandRow.value) {
      lastExpandRow.value.isLoading = false;
    }
  }, 300);
};

const handleSelectionChange = ({ selections, selectionsRowKeys }: ITableSelection<IWorkbenchRow>) => {
  selectedRows.value = selections;
  selectedRowKeys.value = selectionsRowKeys;
};

const handleChildSelectionChange = (
  row: IWorkbenchRow,
  { selections, selectionsRowKeys }: ITableSelection<TableRow<IResource>>,
) => {
  const selectedIds = selectionsRowKeys as number[];
  const total = row.resources?.length ?? 0;

  const rowState = {
    selection: selections,
    resource_ids: selectedIds,
    isSelectAll: total > 0 && selectedIds.length === total,
  };

  Object.assign(row, rowState);

  if (lastExpandRow.value?.id === row.id) {
    Object.assign(lastExpandRow.value!, rowState);
  }

  curPermission.value = {
    ...curPermission.value,
    ...rowState,
  };
};

// 全部通过/部分通过 Dialog
const handleShowGatewayApprove = (e: MouseEvent, row: IWorkbenchRow) => {
  e.stopPropagation();
  const targetRow = lastExpandRow.value || row;
  curPermission.value = {
    bk_app_code: targetRow.bk_app_code,
    grant_dimension: targetRow.grant_dimension,
    resources: targetRow.resources,
    selection: targetRow.selection,
    resource_ids: targetRow.resource_ids ?? [],
    isSelectAll: targetRow.isSelectAll ?? true,
  };
  curAction.value = {
    ids: [row.id],
    gateway_id: row.gateway_id,
    status: 'approved',
    comment: t('全部通过'),
    part_resource_ids: {},
  };
  // 全部通过不需要带 resource_ids
  if (curPermission.value.isSelectAll) {
    curPermission.value.resource_ids = [];
    curPermission.value.selection = [];
  }
  else {
    curAction.value.comment = t('部分通过');
  }
  applyActionDialogConf.value = Object.assign(applyActionDialogConf.value, {
    isShow: true,
    title: t('通过申请'),
  });
};

// 全部驳回 Dialog
const handleShowGatewayReject = (e: MouseEvent, row: IWorkbenchRow) => {
  e.stopPropagation();
  const targetRow = lastExpandRow.value || row;
  curPermission.value = {
    bk_app_code: targetRow.bk_app_code,
    grant_dimension: targetRow.grant_dimension,
    resources: targetRow.resources,
    selection: targetRow.selection,
    resource_ids: targetRow.resource_ids ?? [],
    isSelectAll: targetRow.isSelectAll ?? true,
  };
  if (curPermission.value.isSelectAll) {
    curPermission.value.resource_ids = [];
    curPermission.value.selection = [];
  }
  curAction.value = {
    ids: [row.id],
    gateway_id: row.gateway_id,
    status: 'rejected',
    comment: t('全部驳回'),
    part_resource_ids: {},
  };
  applyActionDialogConf.value = Object.assign(applyActionDialogConf.value, {
    isShow: true,
    title: t('驳回申请'),
  });
};

// Mcp审批 Dialog
const handleShowMcpApprove = (row: IWorkbenchRow, status: string, e: MouseEvent) => {
  e?.stopPropagation();
  curAction.value = {
    id: row.id,
    mcp_server_id: row?.mcp_server?.id,
    gateway_id: row?.mcp_server?.gateway_id,
    status: status as IApplyStatus,
    comment: status === 'approved' ? t('通过') : t('驳回'),
  };
  if (status === 'approved') {
    applyActionDialogConf.value.title = t('通过申请');
  }
  else {
    applyActionDialogConf.value.title = t('驳回申请');
  }
  applyActionDialogConf.value.isShow = true;
};

// 网关全部通过/部分通过/全部驳回、MCP审批
const handleSubmitApprove = () => {
  if (isGateway.value) {
    handleGatewayApproveReject();
  }
  else {
    handleMcpApproveReject();
  }
};

// 全部通过
const handleApprovedPermission = () => {
  curAction.value = Object.assign(curAction.value, {
    status: 'approved',
    ids: selectedRows.value.map((permission: IPersonalWorkbenchUIState) => permission.id),
  });
  handleGatewayApproveReject();
};

// 全部驳回
const handleRejectedPermission = () => {
  curAction.value = Object.assign(curAction.value, {
    status: 'rejected',
    ids: selectedRows.value.map((permission: IPersonalWorkbenchUIState) => permission.id),
  });
  handleGatewayApproveReject();
};

// 批量审批
const handleBatchApproval = () => {
  curAction.value = Object.assign({}, {
    ids: [] as number[],
    status: '' as IApplyStatus,
    comment: '',
    part_resource_ids: {} as Record<string, unknown>,
  });
  batchApplyDialogConf.value.isShow = true;
};

const handleResetExpandSelection = () => {
  const rowState = {
    selection: [],
    resource_ids: [],
    isSelectAll: true,
  };

  if (lastExpandRow.value) {
    Object.assign(lastExpandRow.value, rowState);
  }

  Object.assign(curPermission.value, rowState);
};

const handleClearSelection = () => {
  selectedRows.value = [];
  selectedRowKeys.value = [];
  tableRef.value?.handleResetSelection();
  childTableRef.value?.handleResetSelection();
  handleResetExpandSelection();
};

const handleClearFilter = () => {
  filterData.value = getDefaultFormData();
  basicFormRef.value?.handleResetFormData();
  handleClearSelection();
};

const getRowClass = ({ row }: { row: IWorkbenchRow }) => {
  if (row?.grant_dimension?.includes('resource')) {
    return 'hover:cursor-pointer';
  }
  return '';
};

const debounceSearch = debounce(getList, 200);

watch(() => filterData, () => {
  tableEmptyType.value = Object.keys(filterSimpleEmpty(filterData.value))?.length > 0 ? 'searchEmpty' : 'empty';
  // 防抖等待期间就进入加载态，避免空状态占位图闪现
  tableLoading.value = true;
  debounceSearch();
}, { deep: true });

watch(isGateway, () => {
  fetchGatewayFilterOptions();
}, { immediate: true });

defineExpose({
  handleClearFilter,
});
</script>

<style lang="scss" scoped>
.personal-workbench-table {
  box-sizing: border-box;

  :deep(.t-table__body) {
    tr > td {
      padding: 7.5px 16px;
    }
  }

  &.pending {
    :deep(.t-table__th-status) {
      .t-table__filter-icon-wrap {
        display: none;
      }
    }
  }
}

:deep(.t-table__expanded-row) {
  td,
  th {
    height: 42px !important;
    padding: 0 !important;
    cursor: default !important;
  }
}

:deep(.is-exist-member) {
  .tag-input-item {
    display: none !important;
  }
}

:deep(.t-table__body > tr:not(.t-table__expanded-row, .t-table__row--full, :last-child) > td) {
  border-bottom-color: transparent;
  box-shadow: inset 0 -1px 0 var(--ag-border-color);
}

:deep(.t-table__cell--fixed-left-last::before),
:deep(.t-table__cell--fixed-right-first::before) {
  inset: 0 0 1px !important;
}

:deep(.t-table__expanded-row > td) {
  position: relative;
  border-bottom-color: transparent;

  &::after {
    position: absolute;
    right: 0;
    bottom: 0;
    left: 0;
    height: 1px;
    pointer-events: none;
    content: '';
    background-color: var(--ag-border-color);
  }
}
</style>
