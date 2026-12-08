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
  <div class="page-wrapper-padding alarm-strategy-container">
    <div class="header flex justify-between m-b-16px">
      <div class="header-btn flex ">
        <span class="m-r-10px">
          <BkButton
            theme="primary"
            class="m-r-5px w-80px"
            @click="handleAdd"
          >
            {{ t('新建') }}
          </BkButton>
        </span>
      </div>
      <div class="header-search">
        <BkInput
          v-model="filterData.keyword"
          class="w-380px search-input"
          type="search"
          :placeholder="t('请输入告警策略名称，按Enter搜索')"
        />
      </div>
    </div>

    <div class="alarm-strategy-content">
      <AgTable
        ref="tableRef"
        v-model:table-data="tableData"
        cache-identifier="MonitorAlarmStrategy"
        show-settings
        resizable
        :filter-value="filterData"
        :api-method="getTableData"
        :columns="tableColumns"
        @clear-filter="handleClearFilter"
      />
    </div>

    <!-- 新建/编辑 -->
    <AddAlarmStrategy
      v-model:slider-params="sliderConfig"
      v-model:effective-stage="effectiveStage"
      :strategy="editingStrategy"
      :init-data="initData"
      :label-list="labelList"
      :stage-list="stageList"
      @done="getList"
    />
  </div>
</template>

<script lang="tsx" setup>
import { cloneDeep } from 'lodash-es';
import { Button, Loading, Message, Switcher } from 'bkui-vue';
import { useGateway } from '@/stores/useGateway';
import { popInfoBox } from '@/utils/pop-info-box';
import { getLabelList } from '@/services/source/gateway/label';
import {
  deleteStrategy,
  getStrategyDetail,
  getStrategyList,
  patchStrategyStatus,
} from '@/services/source/gateway/monitor';
import type { IAlarmStrategyListOutput } from '@/services/types/gateway/monitor';
import type { IAlarmStrategy } from '@/types/monitor';
import { getStageList } from '@/services/source/gateway/stage';
import type { ICountAndResults, IExtractApiReturn } from '@/services/types/utils';
import AgTable, {
  type FilterValue,
  type IAgTableInstance,
  type ITableColumn,
  type ITableQuery,
} from '@/components/base/ag-table';
import AddAlarmStrategy from '@/views/monitor-alarm/alarm-strategy/components/AddAlarmStrategy.vue';

// 扩展 IAlarmStrategy 用于新建/编辑弹窗表单
type IAlarmStrategyRow = IAlarmStrategy & {
  statusUpdating?: boolean
  gateway_label_ids?: number[]
};

interface IAlarmStrategyTableRow extends IAlarmStrategyListOutput {
  statusUpdating?: boolean
}

type IGatewayLabelItem = IExtractApiReturn<typeof getLabelList>[number];

const { t } = useI18n();
const gatewayStore = useGateway();

const tableRef = useTemplateRef<IAgTableInstance<IAlarmStrategyTableRow>>('tableRef');
const tableColumns = shallowRef<ITableColumn<IAlarmStrategyTableRow>[]>([
  {
    title: t('告警策略名称'),
    colKey: 'name',
    ellipsis: true,
    fixed: 'left',
  },
  {
    title: t('标签'),
    colKey: 'gateway_labels',
    cell: (_h, { row }) => {
      if (row.gateway_labels?.length) {
        const labels = row.gateway_labels;
        return (
          <div class="lh-1 single-hide">
            <span
              v-bk-tooltips={{
                content: labelTooltip(labels),
                placement: 'top',
              }}
              class="label-box"
            >
              {
                labels.map((label, index) => {
                  if (index < 4) {
                    return (
                      <span class="ag-label">
                        { label.name }
                      </span>
                    );
                  }
                  if (index === labels.length - 1 && index > 3) {
                    return (
                      <span class="ag-label">
                        ...
                      </span>
                    );
                  }
                })
              }
            </span>
          </div>
        );
      }
      return '--';
    },
  },
  {
    title: t('生效环境'),
    colKey: 'effective_stages',
    ellipsis: true,
    cell: (_h, { row }) => {
      if (Array.isArray(row.effective_stages)) {
        return (
          <span>{ row.effective_stages.length > 0 ? row.effective_stages.join() : t('所有环境')}</span>
        );
      }
      return '--';
    },
  },
  {
    title: t('更新时间'),
    colKey: 'updated_time',
    ellipsis: true,
  },
  {
    title: t('是否启用'),
    colKey: 'enabled',
    cell: (_h, { row }) => {
      if (row.statusUpdating) {
        return (
          <Loading
            style="width: 48px;"
            loading
            theme="default"
            size="small"
            opacity={1}
          >
            <div style="height: 20px;" />
          </Loading>
        );
      }
      return (
        <Switcher
          v-model={row.enabled}
          theme="primary"
          true-value
          false-value={false}
          disabled={statusSwitcherDisabled.value}
          onChange={() => handleIsEnable(row)}
        />
      );
    },
  },
  {
    title: t('操作'),
    colKey: 'operate',
    fixed: 'right',
    cell: (_h, { row }) => {
      return (
        <div>
          <Button
            class="mr-24px"
            theme="primary"
            text
            onClick={() => handleEdit(row)}
          >
            { t('编辑') }
          </Button>
          <Button
            theme="primary"
            text
            onClick={() => handleDelete(row)}
          >
            { t('删除') }
          </Button>
        </div>
      );
    },
  },
]);

const filterData = ref<FilterValue>({});
const statusSwitcherDisabled = ref(false);
const tableData = ref<IAlarmStrategyTableRow[]>([]);
const labelList = ref<IGatewayLabelItem[]>([]);
const effectiveStage = ref('');

// 新建初始数据
const editingStrategy = ref<IAlarmStrategyRow>({
  id: 0,
  name: '',
  alarm_type: 'resource_backend',
  alarm_subtype: '',
  gateway_label_ids: [],
  config: {
    detect_config: {
      duration: 300,
      method: 'gte',
      count: 3,
    },
    filter_config: undefined,
    converge_config: { duration: 86400 },
    notice_config: {
      notice_way: ['im'],
      notice_role: ['maintainer'],
      notice_extra_receiver: [],
    },
  },
  effective_stages: [],
});

const stageList = ref<IExtractApiReturn<typeof getStageList>>([]);
const sliderConfig = ref({
  isShow: false,
  title: '',
});
let initData = reactive<{
  form?: IAlarmStrategyRow
  effectiveStage?: string
}>({});

const apigwId = computed(() => gatewayStore.apigwId);

const getTableData = async (params: ITableQuery): Promise<ICountAndResults<IAlarmStrategyTableRow>> => {
  const results = await getStrategyList(apigwId.value, params);
  return results ?? {
    count: 0,
    results: [],
  };
};

const getList = () => {
  tableRef.value!.fetchData(filterData.value, { resetPage: true });
};

const handleSearch = () => {
  getList();
};

watch(filterData, () => {
  handleSearch();
}, { deep: true });

const labelTooltip = (labels: {
  id: number
  name: string
}[]) => {
  const labelNameList = labels.map((item: {
    id: number
    name: string
  }) => {
    return item.name;
  });
  return labelNameList.join('; ');
};

const handleAdd = () => {
  sliderConfig.value = Object.assign({}, {
    isShow: true,
    title: t('新建告警策略'),
  });
  editingStrategy.value = {
    id: 0,
    name: '',
    alarm_type: 'resource_backend',
    alarm_subtype: '',
    gateway_label_ids: [],
    config: {
      detect_config: {
        duration: 300,
        method: 'gte',
        count: 3,
      },
      filter_config: undefined,
      converge_config: { duration: 86400 },
      notice_config: {
        notice_way: ['im'],
        notice_role: ['maintainer'],
        notice_extra_receiver: [],
      },
    },
    effective_stages: [],
  };
  initData = cloneDeep({
    form: editingStrategy.value,
    effectiveStage: 'all',
  });
  effectiveStage.value = 'all';
};

// 是否启用
const handleIsEnable = async (item: IAlarmStrategyTableRow) => {
  const { enabled, id } = item;
  try {
    if (item.statusUpdating) {
      return;
    }
    item.statusUpdating = true;
    await patchStrategyStatus(apigwId.value, id, { enabled });
    Message({
      message: enabled ? t('启用成功') : t('禁用成功'),
      theme: 'success',
      width: 'auto',
    });
    await getList();
  }
  finally {
    item.statusUpdating = false;
  }
};

const handleEdit = async ({ id }: { id: number }) => {
  try {
    const res = await getStrategyDetail(apigwId.value, id);
    editingStrategy.value = res as unknown as IAlarmStrategyRow;
    // 当生效环境为空时，应该把生效环境初始化为 ‘全部环境’
    effectiveStage.value = res?.effective_stages?.length > 0 ? 'custom' : 'all';
    initData = cloneDeep({
      form: editingStrategy.value,
      effectiveStage: effectiveStage.value,
    });
  }
  finally {
    sliderConfig.value = Object.assign({}, {
      isShow: true,
      title: t('编辑告警策略'),
    });
  }
};

const handleDelete = (
  {
    id,
    name,
  }: {
    id: number
    name: string
  }) => {
  popInfoBox({
    isShow: true,
    title: t(`确定要删除告警策略【${name}】?`),
    type: 'warning',
    subTitle: t('策略删除后，将不再接收相关通知'),
    confirmText: t('删除'),
    confirmButtonTheme: 'danger',
    onConfirm: async () => {
      await deleteStrategy(apigwId.value, id);
      Message({
        message: t('删除成功'),
        theme: 'success',
      });
      getList();
    },
  });
};

const handleClearFilter = () => {
  filterData.value.keyword = '';
  getList();
};

const getStages = async () => {
  const res = await getStageList(apigwId.value);
  stageList.value = res ?? [];
};

const init = async () => {
  labelList.value = await getLabelList(apigwId.value);
  nextTick(() => {
    tableData.value.forEach((item) => {
      item.statusUpdating = false;
    });
  });
};
init();

onBeforeMount(() => {
  getStages();
});
</script>

<style lang="scss" scoped>
:deep(.label-box) {

  .ag-label {
    display: inline-block;
    height: 24px;
    max-width: 90px;
    padding: 0 10px;
    margin-right: 4px;
    overflow: hidden;
    line-height: 22px;
    text-align: center;
    text-overflow: ellipsis;
    white-space: normal;
    white-space: nowrap;
    border: 1px solid #dcdee5;
    border-radius: 2px;
  }
}
</style>
