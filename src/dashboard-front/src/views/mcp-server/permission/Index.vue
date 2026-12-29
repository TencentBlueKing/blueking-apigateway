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
  <div class="p-24px">
    <div class="permission">
      <BkTab
        v-model:active="filterData.state"
        type="unborder-card"
        class="tab"
        @change="handleTabChange"
      >
        <BkTabPanel
          v-for="item of panels"
          :key="item.name"
          :name="item.name"
        >
          <template #label>
            <div class="flex items-center">
              {{ item.label }}
              <div
                v-if="item.name === 'unprocessed' && lastCount > 0"
                class="count"
              >
                <div
                  class="text"
                  :class="[filterData.state === item.name ? 'is-active' : 'is-inactive']"
                >
                  {{ lastCount }}
                </div>
              </div>
            </div>
          </template>
        </BkTabPanel>
      </BkTab>

      <div class="pt-6px px-24px pb-42px">
        <div class="mcp-permission-header">
          <BkForm
            class="flex-grow-1 flex-wrap permission-filter-form"
          >
            <BkFormItem
              label="MCP Server"
              label-width="90"
            >
              <BkSelect
                v-model="filterData.mcp_server_id"
                clearable
                filterable
                :placeholder="t('请选择 MCP Server')"
                :scroll-loading="scrollLoading"
                :remote-method="handleMcpServerSearch"
                @toggle="handleMcpToggle"
                @scroll-end="handleMcpServerScrollEnd"
              >
                <BkOption
                  v-for="option of mcpList"
                  :id="option.id"
                  :key="option.id"
                  :name="renderMcpDisplayName(option)"
                />
              </BkSelect>
            </BkFormItem>
            <BkFormItem
              :label="t('蓝鲸应用 ID')"
              :label-width="locale.indexOf('zh-cn') > -1 ? 85 : 56"
            >
              <BkInput
                v-model="filterData.bk_app_code"
                clearable
                type="search"
                :placeholder="t('请输入应用 ID')"
              />
            </BkFormItem>
            <BkFormItem
              v-if="!featureFlagStore.isTenantMode && !isAppPerm"
              :label="t('申请人')"
              :label-width="locale.indexOf('zh-cn') > -1 ? 50 : 72"
            >
              <BkSelect
                v-model="filterData.applied_by"
                clearable
                :placeholder="t('请选择用户')"
              >
                <BkOption
                  v-for="option of applicantList"
                  :id="option"
                  :key="option"
                  :name="option"
                />
              </BkSelect>
            </BkFormItem>
          </BkForm>

          <div
            v-if="isAppPerm"
            class="export-dropdown"
          >
            <AgDropdown
              class="flex-shrink-0 mr-0!"
              placement="bottom"
              :dropdown-list="exportDropData"
              :is-disabled="!tableData.length"
              :text="t('导出')"
              @on-change="handleExportApp"
            />
          </div>
        </div>

        <AgTable
          ref="tableRef"
          v-model:table-data="tableData"
          v-model:settings="settings"
          show-settings
          :filter-value="filterData"
          :api-method="getTableData"
          :columns="tableColumns"
          :cache-identifier="cacheIdentifier"
          :no-search-fields="['state']"
          :table-empty-type="tableEmptyType"
          @filter-icon-click="handleFilterIconClick"
          @filter-change="handleFilterChange"
          @sort-change="handleSortChange"
          @clear-filter="handleClearFilter"
        />
      </div>
    </div>
  </div>

  <BkDialog
    theme="primary"
    :width="600"
    :quick-close="false"
    header-position="left"
    :title="applyActionDialogConf.title"
    :is-show="applyActionDialogConf.isShow"
    @closed="applyActionDialogConf.isShow = false"
  >
    <BkForm
      ref="approveForm"
      :label-width="90"
      :model="curAction"
      :rules="rules"
      class="mt-10px mr-20px mb-30px"
    >
      <BkFormItem
        :label="t('备注')"
        required
        property="comment"
      >
        <BkInput
          v-model="curAction.comment"
          type="textarea"
          :placeholder="t('请输入备注')"
          :rows="4"
          :maxlength="100"
        />
      </BkFormItem>
    </BkForm>
    <template #footer>
      <BkButton
        theme="primary"
        :disabled="applyActionDialogConf.isLoading"
        :loading="applyActionDialogConf.isLoading"
        class="mr-8px"
        @click="handleSubmitApprove"
      >
        {{ t('确定') }}
      </BkButton>
      <BkButton @click="applyActionDialogConf.isShow = false">
        {{ t('取消') }}
      </BkButton>
    </template>
  </BkDialog>

  <ApprovalDetailSlider
    v-model:approval-slider-conf="approvalSliderConf"
    :approval-detail="approvalSliderDetail"
  />
</template>

<script lang="tsx" setup>
import { openExternalLink } from '@/utils/safe-open';
import { Button, Form, Message, PopConfirm, Popover } from 'bkui-vue';
import { cloneDeep, debounce } from 'lodash-es';
import type { IDropList, IFormMethod } from '@/types/common';
import type { ICountAndResults } from '@/services/types/utils.ts';
import { AUTHORIZATION_APPLICATION_OPERATE_TYPE } from '@/constants';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { usePermission } from '@/stores/usePermission';
import { useMcpPermission } from '../hooks/use-mcp-permission';
import {
  getMcpAppPermissionApplicants,
  getMcpAppPermissionApplyList,
  getMcpAppPermissionApplyPendingCount,
  getMcpAppPermissionList,
  patchMcpAppPermissionApplyStatus,
} from '@/services/source/gateway/mcp-server/permission';
import type { IPermissionApprovalAction, IPermissionApprovalFilterValue } from '@/types/mcp-server';
import { getServers } from '@/services/source/gateway/mcp-server/server';
import type {
  IGatewaysMcpServersAppPermissionApplyListQuery,
  IMCPServerAppPermissionApplyListOutput,
  IMCPServerAppPermissionListOutput,
} from '@/services/types/gateway/mcp-server/permission.ts';
import type { IMCPServerListOutput } from '@/services/types/gateway/mcp-server/server.ts';
import { getApiErrorInfo } from '@/utils/error';
import { filterSimpleEmpty } from '@/utils/filter-empty-values';
import { locale, t } from '@/locales';
import ApprovalDetailSlider from '@/views/mcp-server/permission/components/ApprovalDetailSlider.vue';
import AgDropdown from '@/components/base/ag-dropdown/Index.vue';
import AgTable, {
  type FilterValue,
  type IAgTableInstance,
  type ITableColumn,
  type ITableEmptyType,
  type TableSort,
} from '@/components/base/ag-table';

type IMCPPermissionRow = IMCPServerAppPermissionApplyListOutput | IMCPServerAppPermissionListOutput;

interface IProps { gatewayId?: number }

const { gatewayId = 0 } = defineProps<IProps>();

const route = useRoute();
const featureFlagStore = useFeatureFlag();
const permissionStore = usePermission();
const {
  exportDropData,
  getExportDropData,
  handleDelete,
  handleExport,
} = useMcpPermission();

const tableRef = useTemplateRef<IAgTableInstance<IMCPPermissionRow>>('tableRef');
const tableEmptyType = ref<ITableEmptyType>('empty');
const filterData = ref<FilterValue | IPermissionApprovalFilterValue>({
  bk_app_code: '',
  applied_by: '',
  order_by: '',
  mcp_server_id: '',
  state: 'unprocessed',
});
const scrollLoading = ref(false);
const mcpServerName = ref('');
const defaultPagination = ref({
  limit: 10,
  current: 1,
  count: 0,
  hasNoMore: false,
});
const mcpServerPagination = ref(cloneDeep(defaultPagination.value));
const tableData = ref<IMCPPermissionRow[]>([]);
const settings = ref(null);
const lastCount = ref(0);
const panels = ref([
  {
    name: 'unprocessed',
    label: t('待审批'),
  },
  {
    name: 'processed',
    label: t('已审批'),
  },
  {
    name: 'appPerm',
    label: t('应用权限'),
  },
]);
const statusMap = reactive({
  approved: t('通过'),
  rejected: t('驳回'),
  pending: t('待审批'),
});
const mcpList = ref<IMCPServerListOutput[]>([]);
const applicantList = ref<string[]>([]);
const approveForm = useTemplateRef<InstanceType<typeof Form> & IFormMethod>('approveForm');
const applyActionDialogConf = reactive({
  isShow: false,
  isLoading: false,
  title: t('通过申请'),
});
const approvalSliderConf = ref({
  isShow: false,
  title: '',
});
const approvalSliderDetail = ref<IMCPServerAppPermissionApplyListOutput>({
  id: 0,
  bk_app_code: '',
  applied_by: '',
  applied_time: '',
  status: '',
  itsm_ticket_id: '',
  itsm_ticket_url: '',
  mcp_server: {
    id: 0,
    name: '',
    title: '',
  },
});
const curAction = ref<IPermissionApprovalAction>({
  id: 0,
  mcp_server_id: '',
  status: '',
  comment: '',
});
const cacheIdentifier = ref('permission-apply-unprocessed');

const filterFields = ['bk_app_code', 'mcp_server_id', 'grant_type'] as string[];
const rules = {
  comment: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
  ],
};

const tableColumns = computed<ITableColumn<IMCPPermissionRow>[]>(() => {
  const grantTypeColumn: ITableColumn<IMCPPermissionRow>[] = isAppPerm.value
    ? [
      {
        title: t('授权类型'),
        colKey: 'grant_type',
        ellipsis: true,
        filter: {
          type: 'single',
          showConfirmAndReset: true,
          popupProps: { overlayInnerClassName: 'custom-radio-filter-wrapper' },
          list: AUTHORIZATION_APPLICATION_OPERATE_TYPE.map((item: Record<string, string>) => ({
            label: item.name,
            value: item.id,
          })),
        },
        cell: (_h, { row }) => {
          const grantType = 'grant_type' in row ? row.grant_type : '';
          const grantTypeText = AUTHORIZATION_APPLICATION_OPERATE_TYPE.find(item => item.id === grantType)?.name ?? '--';
          return (
            <span>
              { grantTypeText }
            </span>
          );
        },
      },
    ]
    : [];
  const handledByEffectiveColumn: ITableColumn<IMCPPermissionRow>[] = isAppPerm.value
    ? [
      {
        title: t('操作人'),
        colKey: 'handled_by',
        cell: (_h, { row }) => renderDisplayNameColumn(row.handled_by ?? ''),
      },
      {
        title: t('生效时间'),
        colKey: 'effective_time',
        ellipsis: true,
        sorter: true,
        width: 260,
      },
    ]
    : [];
  const appliedTimeColumn: ITableColumn<IMCPPermissionRow>[] = !isAppPerm.value
    ? [
      {
        title: t('申请时间'),
        colKey: 'applied_time',
        ellipsis: true,
        width: 260,
      },
    ]
    : [];
  const approvalColumn: ITableColumn<IMCPPermissionRow>[] = !isAppPerm.value
    ? [
      {
        title: t('审批状态'),
        colKey: 'status',
        ellipsis: true,
        cell: (_h, { row }) => {
          const status = 'status' in row ? row.status : '';
          const statusLabel = statusMap[status as keyof typeof statusMap];

          return (
            <span class={['ag-tag', { [status]: status }]}>
              {statusLabel}
            </span>
          );
        },
      },
    ]
    : [];

  return [
    {
      title: 'MCP Server',
      colKey: 'mcp_server_id',
      fixed: 'left',
      ellipsis: true,
      className: 'need-filter-icon-handler',
      width: 360,
      filter: {
        type: 'single',
        showConfirmAndReset: true,
        popupProps: { overlayInnerClassName: 'custom-radio-filter-wrapper mcp-server-filter-popup' },
        list: mcpList.value.map((item: IMCPServerListOutput) => ({
          label: renderMcpDisplayName(item),
          value: item.id,
        })),
      },
      cell: (_h, { row }) => {
        return row?.mcp_server?.name;
      },
    },
    {
      title: t('蓝鲸应用 ID'),
      colKey: 'bk_app_code',
      ellipsis: true,
    },
    ...grantTypeColumn,
    {
      title: t('申请人'),
      colKey: 'applied_by',
      cell: (_h, { row }) => renderDisplayNameColumn(row.applied_by ?? ''),
    },
    ...appliedTimeColumn,
    ...handledByEffectiveColumn,
    ...approvalColumn,
    {
      title: t('操作'),
      colKey: 'operate',
      fixed: 'right',
      cell: (_h, { row }) => {
        if (isAppPerm.value) {
          const isDisabledDel = ['public', 'personal'].includes(row.bk_app_code);
          return (
            <PopConfirm
              placement="top"
              trigger="click"
              content={t('确认删除？')}
              onConfirm={async () => {
                await handleDelete(gatewayId, row?.mcp_server?.id, row?.id);
                getList();
              }}
            >
              <Popover
                content={t('OAuth2 内置客户端的 MCPServer 应用权限不允许删除。')}
                disabled={!isDisabledDel}
              >
                <Button
                  text
                  theme="primary"
                  disabled={isDisabledDel}
                >
                  { t('删除') }
                </Button>
              </Popover>
            </PopConfirm>
          );
        }

        const applyRow = row as IMCPServerAppPermissionApplyListOutput;
        const isItsm = isEnabledITSMApply.value
          && Boolean(applyRow?.itsm_ticket_url)
          && Boolean(applyRow?.itsm_ticket_id);

        if (filterData.value.state === 'unprocessed') {
          if (isItsm) {
            return (
              <Button
                text
                theme="primary"
                onClick={() => {
                  openExternalLink(applyRow?.itsm_ticket_url);
                }}
              >
                {t('审批')}
              </Button>
            );
          }

          return (
            <div>
              <Button
                text
                theme="primary"
                class="mr-8px"
                onClick={() => handleApprove(applyRow, 'approved')}
              >
                { t('通过') }
              </Button>
              <Button
                text
                theme="primary"
                onClick={() => handleApprove(applyRow, 'rejected')}
              >
                { t('驳回') }
              </Button>
            </div>
          );
        }
        else {
          return (
            <Button
              text
              theme="primary"
              onClick={() => {
                if (isItsm) {
                  openExternalLink(applyRow?.itsm_ticket_url);
                  return;
                }
                approvalSliderConf.value = {
                  isShow: true,
                  title: `${t('申请应用：')}${applyRow.bk_app_code}`,
                };
                approvalSliderDetail.value = { ...applyRow };
              }}
            >
              {t('详情')}
            </Button>
          );
        }
      },
    },
  ];
});
const isEnabledITSMApply = computed(() => featureFlagStore?.flags?.ENABLE_ITSM4_PERMISSION_APPLY);
// 应用权限tab
const isAppPerm = computed(() => filterData.value.state.includes('appPerm'));

const getList = () => {
  const params = { ...filterData.value };
  if (isAppPerm.value) {
    delete params.state;
  }
  tableRef.value?.fetchData(filterData.value, { resetPage: true });
};

// 审批通过/驳回后，通过待审批数量接口同步左侧菜单红点数字
const refreshPendingCount = async () => {
  try {
    const res = await getMcpAppPermissionApplyPendingCount(gatewayId);
    // 校验响应仍属于当前网关，避免切换网关后旧响应回写全局 store
    if (gatewayId === Number(route.params.id)) {
      permissionStore.setMcpCount(res?.count ?? 0);
    }
  }
  catch {
    // 忽略数量刷新失败，不影响审批主流程
  }
};

const getTableData = async (params: {
  offset: number
  limit: number
}): Promise<ICountAndResults<IMCPPermissionRow>> => {
  // 触发表格组件监听刷新
  settings.value = null;

  const { state } = filterData.value;

  // 定义 tab 与对应接口的映射
  const tabApiMap = {
    processed: getMcpAppPermissionApplyList,
    unprocessed: getMcpAppPermissionApplyList,
    appPerm: getMcpAppPermissionList,
  } as const;

  // 获取当前 tab 对应的请求方法
  const remoteApi = tabApiMap[state as keyof typeof tabApiMap];
  if (!remoteApi) {
    return {
      count: 0,
      results: [],
    };
  }

  // 过滤空值参数，并将 mcp_server_id 与 state 收窄为接口要求的精确类型
  const {
    mcp_server_id: rawServerId,
    state: rawState,
    ...restFilter
  } = filterSimpleEmpty(filterData.value);
  const parsedServerId = rawServerId !== undefined && rawServerId !== '' ? Number(rawServerId) : undefined;
  const queryParams: IGatewaysMcpServersAppPermissionApplyListQuery = {
    ...params,
    ...restFilter,
    ...(rawState ? { state: rawState as IGatewaysMcpServersAppPermissionApplyListQuery['state'] } : {}),
    ...(parsedServerId !== undefined && !Number.isNaN(parsedServerId) ? { mcp_server_id: parsedServerId } : {}),
  };

  if (isAppPerm.value) {
    delete queryParams.state;
  }

  const res = await remoteApi(gatewayId, queryParams);

  // 未处理状态记录数量
  if (state === 'unprocessed') {
    lastCount.value = res.count ?? 0;
  }

  return (res ?? {
    count: 0,
    results: [],
  }) as ICountAndResults<IMCPPermissionRow>;
};

const getMcpList = async (customLimit?: number) => {
  // 如果是自定义limit, 重置分页参数
  if (customLimit) {
    mcpServerPagination.value = {
      ...defaultPagination.value,
      limit: customLimit,
    };
  }
  const { hasNoMore, current, limit } = mcpServerPagination.value;
  scrollLoading.value = true;

  if (hasNoMore) {
    scrollLoading.value = false;
    return;
  }

  try {
    const params = {
      limit,
      offset: limit * (current - 1),
      keyword: mcpServerName.value,
    };
    const res = await getServers(gatewayId, filterSimpleEmpty(params));
    const { results = [], count = 0 } = res ?? {};
    mcpList.value = current === 1 ? results : [...mcpList.value, ...results];
    mcpServerPagination.value = {
      ...mcpServerPagination.value,
      count,
      hasNoMore: mcpList.value.length >= count,
      current: current + 1,
    };
  }
  catch {
    mcpServerPagination.value = cloneDeep(defaultPagination.value);
    mcpList.value = [];
  }
  finally {
    scrollLoading.value = false;
  }
};
getMcpList();

const getApplicant = async () => {
  const { mcp_server_id, state } = filterData.value;
  if (featureFlagStore.isTenantMode || (state !== 'processed' && state !== 'unprocessed')) {
    return;
  }
  const response = await getMcpAppPermissionApplicants(gatewayId, mcp_server_id || '-', { state });
  applicantList.value = response?.applicants || [];
};

const renderMcpDisplayName = (option: Pick<IMCPServerListOutput, 'name' | 'title'>) => {
  return option?.title ? `${option.title} (${option.name})` : option.name;
};

const renderDisplayNameColumn = (value: string) => {
  return featureFlagStore.isEnableDisplayName && Boolean(value)
    ? <span><bk-user-display-name user-id={value} /></span>
    : <span>{value || '--'}</span>;
};

// 搜索McpServer列表
const handleMcpServerSearch = debounce((value: string) => {
  mcpServerName.value = value;
  mcpServerPagination.value = cloneDeep(defaultPagination.value);
  getMcpList();
}, 200);

// 滚动加载MCP Server
const handleMcpServerScrollEnd = debounce(() => {
  const { hasNoMore } = mcpServerPagination.value;
  if (hasNoMore) return;
  getMcpList();
}, 200);

const handleExportApp = (payload: IDropList) => {
  handleExport(gatewayId, payload, filterData);
};

const handleTabChange = (name: string) => {
  if (name === filterData.value.state) {
    return;
  }
  cacheIdentifier.value = `permission-apply-${name}`;
  filterData.value.state = name;
  handleClearFilter();
  getApplicant();
};

const handleFilterIconClick = () => {
  mcpServerName.value = '';
  const limit = Math.max(mcpServerPagination.value.count, 10000);
  getMcpList(limit);
};

const handleFilterChange = (filterItem: FilterValue) => {
  filterData.value = { ...filterItem };
};

const handleSortChange = (sort: TableSort | null | undefined) => {
  const sortData = Array.isArray(sort) ? sort[0] : sort;
  if (sortData) {
    const { sortBy: colKey, descending } = sortData;
    filterData.value.order_by = descending ? `-${colKey}` : colKey;
  }
  else {
    filterData.value.order_by = '';
  }
  getList();
};

const handleMcpToggle = (value: boolean) => {
  if (value) {
    mcpServerName.value = '';
    getMcpList(10);
  }
};

const handleClearFilter = () => {
  filterData.value = {
    ...filterData.value,
    bk_app_code: '',
    applied_by: '',
    grant_type: '',
    order_by: '',
    mcp_server_id: '',
  };
};

const handleApprove = (row: IMCPServerAppPermissionApplyListOutput, status: string) => {
  curAction.value = {
    id: row.id,
    mcp_server_id: row.mcp_server.id,
    status: status as 'approved' | 'rejected',
    comment: status === 'approved' ? t('通过') : t('驳回'),
  };
  if (status === 'approved') {
    applyActionDialogConf.title = t('通过申请');
  }
  else {
    applyActionDialogConf.title = t('驳回申请');
  }
  applyActionDialogConf.isShow = true;
};

const handleSubmitApprove = async () => {
  try {
    applyActionDialogConf.isLoading = true;

    await approveForm.value?.validate();
    await patchMcpAppPermissionApplyStatus(
      gatewayId,
      curAction.value.mcp_server_id as number,
      curAction.value.id,
      curAction.value as IPermissionApprovalAction,
    );
    Message({
      message: t('操作成功'),
      theme: 'success',
    });
    getList();
    refreshPendingCount();
    applyActionDialogConf.isShow = false;
  }
  catch (e: unknown) {
    Message({
      message: getApiErrorInfo(e).message,
      theme: 'error',
    });
  }
  finally {
    applyActionDialogConf.isLoading = false;
  }
};

watch(() => route.query.serverId as string, (value: string) => {
  if (value) {
    filterData.value.mcp_server_id = Number(value);
  }
}, {
  immediate: true,
});

watch(
  () => filterData.value.mcp_server_id,
  () => {
    getExportDropData(filterFields, filterData);
    getApplicant();
    filterData.value.applied_by = '';
    tableEmptyType.value = filterData.value.mcp_server_id ? 'searchEmpty' : 'empty';
    getList();
  },
  { immediate: true },
);

watch(
  () => [
    filterData.value.bk_app_code,
    filterData.value.applied_by,
    filterData.value.grant_type,
  ],
  () => {
    getExportDropData(filterFields, filterData);
    getList();
  },
  { immediate: true },
);
</script>

<style lang="scss" scoped>
.permission {
  background-color: var(--ag-bg-surface);
  border-radius: var(--ag-radius-sm);
  box-shadow: var(--ag-shadow-card);

  .tab {
    padding-left: 24px;

    :deep(.bk-tab-header-nav) {
      .bk-tab-header-item {
        &:nth-of-type(2) {
          padding-left: 4px;
        }
      }
    }
  }
}

.count {
  display: flex;
  width: 20px;

  .text {
    padding: 2px 8px;
    margin-left: 8px;
    font-size: var(--ag-font-size-xs);
    line-height: 12px;
    border-radius: var(--ag-radius-lg);

    &.is-active {
      color: var(--ag-color-primary);
      background: var(--ag-color-primary-light);
    }

    &.is-inactive {
      color: var(--ag-text-muted);
      background-color: var(--ag-bg-hover);
    }
  }
}

:deep(.mcp-permission-header) {
  display: grid;
  flex-wrap: wrap;
  grid-template-columns: repeat(3, 1fr);
  column-gap: 16px;
  align-items: flex-start;

  .permission-filter-form {
    display: contents;

    .bk-form-item {
      min-width: 230px;
      margin-bottom: 24px;

      .bk-form-label {
        padding-right: 8px;
        text-align: left;
      }
    }
  }

  .export-dropdown {
    grid-row: 1;
    grid-column: 3;
    text-align: right;
  }
}
</style>
