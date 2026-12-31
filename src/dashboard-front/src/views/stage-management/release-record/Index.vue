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
  <div class="p-24px publish-container">
    <div class="operate">
      <div class="flex items-center">
        <BkDatePicker
          :key="dateKey"
          v-model="dateValue"
          use-shortcut-text
          format="yyyy-MM-dd HH:mm:ss"
          clearable
          class="w-500px!"
          type="datetimerange"
          :placeholder="t('选择日期时间范围')"
          :shortcuts="shortcutsRange"
          :shortcut-selected-index="shortcutSelectedIndex"
          @change="handleChange"
          @shortcut-change="handleShortcutChange"
          @clear="handleClear"
          @pick-success="handlePickSuccess"
          @selection-mode-change="handleSelectionModeChange"
        />
      </div>
      <div class="flex justify-end">
        <BkInput
          v-model="filterData.keyword"
          type="search"
          :placeholder="t('请输入已发布的环境或版本号')"
          class="operate-input"
        />
      </div>
    </div>

    <AgTable
      ref="tableRef"
      table-row-key="rowKey"
      cache-identifier="StageReleaseRecord"
      show-settings
      show-cell-empty-content
      :api-method="getTableData"
      :columns="columns"
      @clear-filter="handleClearFilter"
    />

    <!-- 日志抽屉 -->
    <PublishEventSlider
      ref="logDetailsRef"
      :history-id="historyId"
      @release-success="handleReleaseSuccess"
    />

    <!-- 可编程网关日志抽屉 -->
    <ReleaseProgrammableEvent
      ref="programmableLogDetailsRef"
      :deploy-id="deployId"
      :history="currentHistory"
    />
  </div>
</template>

<script lang="tsx" setup>
import { useDatePicker } from '@/hooks/use-date-picker';
import { getReleaseHistories } from '@/services/source/gateway/release';
import { getDeployHistories } from '@/services/source/gateway/programmable';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type { IReleaseHistoryListOutput } from '@/services/types/gateway/release.ts';
import type { IDeployHistoryListOutput } from '@/services/types/gateway/programmable.ts';
import type { IEventResponse } from '@/types/programmable';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { t } from '@/locales';
import PublishEventSlider from '@/components/release/publish-event-slider/Index.vue';
import ReleaseProgrammableEvent from '../components/ReleaseProgrammableEvent.vue';
import AgTable, { type IAgTableInstance, type ITableColumn, type ITableQuery } from '@/components/base/ag-table';
import AgCopyButton from '@/components/base/ag-copy-button/Index.vue';
import type { ITimeRangeFilter } from '@/types/common';
import { DatePicker as BkDatePicker } from 'bkui-vue';

type IReleaseRecordRow = (IReleaseHistoryListOutput | IDeployHistoryListOutput) & {
  rowKey: string | number
};

interface IReleaseRecordFilter extends ITimeRangeFilter {
  keyword: string
}

type Enums = typeof publishSourceEnum | typeof publishStatusEnum;

const router = useRouter();
const gatewayStore = useGateway();
const featureFlagStore = useFeatureFlag();

const filterData = ref<IReleaseRecordFilter>({
  keyword: '',
  time_start: '',
  time_end: '',
});

// datepicker 时间选择器 hooks 适用于列表筛选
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
} = useDatePicker(filterData, {
  presets: [
    'today',
    {
      id: 'last-7d',
      text: t('近7天'),
    },
    'last-15d',
    'last-30d',
  ],
});

const dateKey = ref('dateKey');

const tableRef = useTemplateRef<IAgTableInstance<IReleaseRecordRow>>('tableRef');

const publishSourceEnum = {
  gateway_enable: t('网关启用'),
  gateway_disable: t('网关停用'),
  version_publish: t('版本发布'),
  plugin_bind: t('插件绑定'),
  plugin_update: t('插件更新'),
  plugin_unbind: t('插件解绑'),
  stage_disable: t('环境下架'),
  stage_delete: t('环境删除'),
  stage_update: t('环境更新'),
  backend_update: t('服务更新'),
};
const publishStatusEnum = {
  success: t('执行成功'),
  failure: t('执行失败'),
  doing: t('执行中'),
};

const historyId = ref<number>();
const currentHistory = ref<IEventResponse>();
const deployId = ref<string>();
const logDetailsRef = useTemplateRef('logDetailsRef');
const programmableLogDetailsRef = useTemplateRef('programmableLogDetailsRef');

let timerId: ReturnType<typeof setInterval> | undefined;

const apigwId = computed(() => gatewayStore.apigwId);
const isProgrammableGateway = computed(() => gatewayStore.isProgrammableGateway);
const columns = computed<ITableColumn<IReleaseRecordRow>[]>(() => {
  // 普通网关列
  const normalGatewayColumns: ITableColumn<IReleaseRecordRow>[] = [
    {
      title: t('已发布的环境'),
      colKey: 'stage.name',
      ellipsis: true,
    },
    {
      colKey: 'type',
      title: t('类型'),
      ellipsis: true,
      cell: (_h, { row }) => (
        <span>{getTextFromEnum(publishSourceEnum, row.source)}</span>
      ),
    },
    {
      colKey: 'version',
      title: t('版本号'),
      ellipsis: true,
      width: 200,
      cell: (_h, { row }) => (
        <span
          v-bk-tooltips={{
            content: t('去版本列表'),
            placement: 'top',
          }}
          class="color-#3a84ff cursor-pointer"
          onClick={() => goVersionList(row)}
        >
          {'resource_version_display' in row ? row.resource_version_display : ''}
        </span>
      ),
    },
    {
      colKey: 'status',
      title: t('操作状态'),
      cell: (_h, { row }) => (
        <bk-tag theme={getStatusTheme(row?.status)}>
          {getTextFromEnum(publishStatusEnum, row?.status)}
        </bk-tag>
      ),
    },
    {
      title: t('操作时间'),
      colKey: 'created_time',
      width: 260,
    },
    {
      colKey: 'created_by',
      title: t('操作人'),
      cell: (_h, { row }) => {
        return (
          !featureFlagStore.isEnableDisplayName
            ? <span>{row.created_by || '--'}</span>
            : <span><bk-user-display-name user-id={row.created_by} /></span>
        );
      },
    },
    {
      title: t('耗时'),
      colKey: 'duration',
      ellipsis: true,
    },
    {
      colKey: 'actions',
      title: t('操作'),
      fixed: 'right',
      cell: (_h, { row }) => (
        <bk-button text theme="primary" onClick={() => 'id' in row && showLogs(row.id)}>
          {t('发布日志')}
        </bk-button>
      ),
    },
  ];

  // 可编程网关列
  const programmableGatewayColumns: ITableColumn<IReleaseRecordRow>[] = [
    {
      title: t('已发布的环境'),
      colKey: 'stage.name',
      ellipsis: true,
    },
    {
      colKey: 'type',
      title: t('类型'),
      ellipsis: true,
      cell: (_h, { row }) => (
        <span>{getTextFromEnum(publishSourceEnum, row.source)}</span>
      ),
    },
    {
      title: t('分支'),
      colKey: 'branch',
      ellipsis: true,
    },
    {
      title: 'commit_id',
      colKey: 'commit_id',
      cell: (_h, { row }) => {
        const commitId = 'commit_id' in row ? row.commit_id : '';
        return (
          <div v-bk-tooltips={commitId}>
            { commitId ? (commitId.length > 8 ? `${commitId.slice(0, 8)}...` : commitId) : '--' }
            <AgCopyButton class="ml-4px" source={commitId} />
          </div>
        );
      },
    },
    {
      title: t('版本号'),
      colKey: 'version',
      ellipsis: true,
      width: 200,
    },
    {
      colKey: 'deployStatus',
      title: t('部署状态'),
      cell: (_h, { row }) => (
        <bk-tag theme={getStatusTheme(row?.status)}>
          {getTextFromEnum(publishStatusEnum, row?.status)}
        </bk-tag>
      ),
    },
    {
      title: t('操作时间'),
      colKey: 'created_time',
      width: 260,
    },
    {
      colKey: 'created_by',
      title: t('操作人'),
      ellipsis: true,
      cell: (_h, { row }) => {
        return (
          !featureFlagStore.isEnableDisplayName
            ? <span>{row.created_by || '--'}</span>
            : <span><bk-user-display-name user-id={row.created_by} /></span>
        );
      },
    },
    {
      colKey: 'actions',
      title: t('操作'),
      fixed: 'right',
      cell: (_h, { row }) => {
        const rowDeployId = 'deploy_id' in row ? row.deploy_id : '';
        return (
          <bk-button text theme="primary" disabled={!rowDeployId} onClick={() => showLogs(rowDeployId, row)}>
            {t('发布日志')}
          </bk-button>
        );
      },
    },
  ];

  return isProgrammableGateway.value ? programmableGatewayColumns : normalGatewayColumns;
});

watch(() => isProgrammableGateway.value, () => {
  clearInterval(timerId);
  timerId = setInterval(() => {
    tableRef.value!.fetchData(filterData.value);
  }, 1000 * 30);
}, { immediate: true });

watch(filterData, () => {
  tableRef.value!.fetchData(filterData.value);
}, { deep: true });

// 可编程网关发布记录接口不含 id 字段，且 deploy_id / history_id 均可能为空；按稳定业务字段生成唯一行键
const resolveDeployHistoryRowKey = (row: IDeployHistoryListOutput, index: number) => {
  if (row.deploy_id) {
    return `deploy:${row.deploy_id}`;
  }
  if (row.history_id !== null && row.history_id !== undefined) {
    return `history:${row.history_id}`;
  }
  return `fallback:${row.stage?.id ?? ''}-${row.source ?? ''}-${row.version ?? ''}-${row.created_time ?? ''}-${index}`;
};

const getTableData = async (params: ITableQuery): Promise<ICountAndResults<IReleaseRecordRow>> => {
  if (isProgrammableGateway.value) {
    const response = await getDeployHistories(apigwId.value, params);
    return {
      ...response,
      results: (response.results ?? []).map((item, index) => ({
        ...item,
        rowKey: resolveDeployHistoryRowKey(item, index),
      })),
    };
  }

  const response = await getReleaseHistories(apigwId.value, params);
  return {
    ...response,
    results: (response.results ?? []).map(item => ({
      ...item,
      rowKey: item.id,
    })),
  };
};

const showLogs = (id: number | string, row?: IReleaseRecordRow) => {
  // 可编程网关
  if (isProgrammableGateway.value) {
    deployId.value = id as string;
    currentHistory.value = row as unknown as IEventResponse;
    programmableLogDetailsRef.value?.showSideslider();
  }
  else {
    // 普通网关
    historyId.value = id as number;
    currentHistory.value = undefined;
    logDetailsRef.value?.showSideslider();
  }
};

const handleClearFilter = () => {
  filterData.value = {
    keyword: '',
    time_start: '',
    time_end: '',
  };
  resetSelection();
  dateKey.value = String(+new Date());
  tableRef.value!.fetchData(filterData.value, { resetPage: true });
};

const goVersionList = (data: IReleaseRecordRow) => {
  if (!('resource_version_display' in data)) return;
  router.push({
    name: 'ResourceVersion',
    query: { version: data.resource_version_display },
  });
};

// 操作状态 -> tag 主题
type TagTheme = '' | 'danger' | 'success' | 'warning' | 'info';
const statusThemeMap: Record<string, TagTheme> = {
  success: 'success',
  failure: 'danger',
  doing: '',
};
const getStatusTheme = (status?: unknown): TagTheme => statusThemeMap[String(status)] ?? 'info';

// 从枚举对象中获取文本
const getTextFromEnum = (e: Enums, key?: unknown) => {
  if (!key) return '--';
  return e[key as keyof Enums];
};

const handlePickSuccess = () => {
  handleConfirm();
};

const handleReleaseSuccess = () => {
  tableRef.value!.fetchData(filterData.value);
};

onUnmounted(() => {
  clearInterval(timerId);
});

</script>

<style lang="scss" scoped>
.publish-container {
  .operate {
    display: flex;
    margin-bottom: 16px;

    .operate-input {
      width: 500px;
      margin-inline: 10px;
    }
  }
}
</style>
