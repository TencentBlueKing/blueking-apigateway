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
    class="trace-chain-log-table"
    v-bind="$attrs"
  >
    <BkTab
      :key="tabKey"
      v-model:active="traceStore.logActiveTab"
      type="unborder-card"
      @change="handleTabChange"
    >
      <BkTabPanel
        v-for="tab of logPanels"
        :key="tab.name"
        :label="tab.label"
        :name="tab.name"
      >
        <AgTable
          v-model:table-data="tableData"
          resizable
          local-page
          :auto-height="false"
          :show-pagination="false"
          :columns="tableColumns"
        />
      </BkTabPanel>
    </BkTab>
  </div>
</template>

<script lang="tsx" setup>
import dayjs from 'dayjs';
import { t } from '@/locales';
import type { ITraceDetail } from '@/types/observability';
import { useTrace } from '@/stores/useTrace';
import AgTable, { type ITableColumn } from '@/components/base/ag-table';

interface IProps { traceChainDetail?: ITraceDetail }

const { traceChainDetail = {} as ITraceDetail } = defineProps<IProps>();

const traceStore = useTrace();

let tabKey: string | number = -1;
const logPanels = [
  {
    name: 'gateway_upstream',
    label: t('网关接入层日志'),
  },
  {
    name: 'proxy_log',
    label: t('MCP Proxy 日志'),
  },
  {
    name: 'gateway_downstream',
    label: t('业务网关日志'),
  },
];

const tableData = computed<ITraceDetail[]>(() => {
  if (['proxy_log'].includes(traceStore.logActiveTab)) {
    return traceChainDetail?.logList?.filter((item: ITraceDetail) => ['http', 'mcp'].includes(item.layer)) ?? [];
  }

  if (['gateway_upstream'].includes(traceStore.logActiveTab)) {
    return traceChainDetail?.logList?.filter((item: ITraceDetail) => ['gateway_upstream'].includes(item.layer)) ?? [];
  }

  if (['gateway_downstream'].includes(traceStore.logActiveTab)) {
    return traceChainDetail?.logList?.filter((item: ITraceDetail) => ['gateway_downstream'].includes(item.layer)) ?? [];
  }

  return traceChainDetail?.logList ?? [];
});

const tableColumns = shallowRef<ITableColumn<ITraceDetail>[]>([
  {
    title: t('时间'),
    colKey: 'timestamp',
    ellipsis: true,
    width: 240,
    cell: (_h, { row }) => {
      return row.timestamp ? <span>{dayjs.unix(row.timestamp).format('YYYY-MM-DD HH:mm:ss ZZ')}</span> : '--';
    },
  },
  {
    title: t('服务'),
    colKey: 'service',
    ellipsis: true,
    cell: (_h, { row }) => {
      return row.service || '--';
    },
  },
  {
    title: 'request_id',
    colKey: 'request_id',
    ellipsis: true,
  },
  {
    title: t('方法'),
    colKey: 'method',
    ellipsis: true,
    cell: (_h, { row }) => {
      return row.mcp_method || row.method;
    },
  },
  {
    title: t('路径/操作'),
    colKey: 'path',
    ellipsis: true,
    width: 260,
    cell: (_h, { row }) => {
      return row.http_path || row.path || row.operation;
    },
  },
  {
    title: t('状态码'),
    colKey: 'status',
    ellipsis: true,
    cell: (_h, { row }) => {
      return row.status || '--';
    },
  },
  {
    title: t('耗时'),
    colKey: 'latency',
    ellipsis: true,
    cell: (_h, { row }) => {
      const duration = row.latency || `${row.request_duration}ms`;
      if (!duration) {
        return '--';
      }
      return String(duration).replace(/(\d+\.\d{2})\d*/, '$1');
    },
  },
]);

const handleTabChange = (tab: string) => {
  traceStore.setTraceLogTab(tab);
};

onMounted(() => {
  tabKey = traceChainDetail?.request_id;
});
</script>

<style lang="scss" scoped>
.trace-chain-log-table {
  box-sizing: border-box;
  background-color: var(--ag-bg-surface);
  border-radius: var(--ag-radius-sm);
  box-shadow: var(--ag-shadow-card);

  :deep(.bk-tab) {
    .bk-tab-header {
      padding: 0 24px;
      line-height: 48px !important;

      &-item {
        padding: 0;
        margin-right: 32px;
        font-size: var(--ag-font-size-base);
      }
    }

    .bk-tab-content {
      padding: 16px;
    }
  }
}
</style>
