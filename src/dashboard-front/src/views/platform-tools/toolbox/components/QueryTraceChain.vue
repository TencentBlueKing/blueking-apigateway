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
  <div class="query-trace-chain">
    <!-- 查询输入区域 -->
    <div class="flex items-center justify-center mb-24px pt-36px">
      <BkInput
        v-model.trim="searchKeyword"
        class="w-640px mr-8px"
        clearable
        :placeholder="t('请输入 X-Bkapi-Request-ID 进行查询')"
        @enter="handleQueryTrace"
        @clear="handleReset"
      />

      <BkButton
        theme="primary"
        :loading="queryLoading"
        @click="handleQueryTrace"
      >
        {{ t('查询') }}
      </BkButton>
    </div>

    <!-- 内容展示区域 -->
    <div class="query-trace-chain-body">
      <!-- 查询结果标题 -->
      <div
        class="body-header lh-22px mb-12px"
      >
        <span class="color-#4d4f56 font-bold">{{ t('查询结果') }}</span>
      </div>
      <BkLoading
        :loading="queryLoading"
        color="#ffffff"
        :z-index="99"
      >
        <!-- 空状态 -->
        <div
          v-if="isEmptyResult"
          class="pt-126px"
        >
          <AgTableEmpty
            :empty-type="emptyConfig.emptyType"
            :abnormal="emptyConfig.isAbnormal"
            @refresh="handleQueryTrace"
            @clear-filter="handleReset"
          />
        </div>

        <!-- 追踪链详情 -->
        <div
          v-else
          class="body-content"
        >
          <McpTraceChain
            :key="componentKey"
            :trace-chain-detail="traceData"
          />
        </div>
      </BkLoading>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { cloneDeep } from 'lodash-es';
import { Message } from 'bkui-vue';
import { useTrace } from '@/stores/useTrace';
import { parseTraceChainLogs } from '@/utils/trace';
import { t } from '@/locales';
import type { ITraceDetail } from '@/types/observability';
import {
  queryMcpLogByRequestId,
  queryMcpLogChain,
  queryMcpLogSummary,
} from '@/services/source/platform/toolbox';
import { DEFAULT_TRACE_DATA } from '@/constants/trace';
import McpTraceChain from '@/components/mcp/mcp-trace-chain/Index.vue';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';

const route = useRoute();
const traceStore = useTrace();

const searchKeyword = ref('');
const componentKey = ref(0);
const traceData = ref<ITraceDetail>(cloneDeep(DEFAULT_TRACE_DATA) as ITraceDetail);

// 空状态配置
const emptyConfig = ref<{
  emptyType: 'error' | 'empty' | 'search-empty' | 'searchEmpty' | undefined
  isAbnormal: boolean
}>({
  emptyType: undefined,
  isAbnormal: false,
});

const queryLoading = computed<boolean>(() => traceStore.traceLoading);

const isEmptyResult = computed<boolean>(() => {
  return !traceData.value?.spans?.length && !traceData.value?.logList?.length;
});

// 更新空状态展示配置
const updateEmptyConfig = () => {
  emptyConfig.value.emptyType = searchKeyword.value ? 'searchEmpty' : undefined;
};

// 重置清空
const handleReset = () => {
  searchKeyword.value = '';
  traceData.value = cloneDeep(DEFAULT_TRACE_DATA) as ITraceDetail;
  updateEmptyConfig();
};

// 并行请求处理
const getParallelRequestResult = <T>(item: PromiseSettledResult<T>): Partial<T> => {
  return item.status === 'fulfilled' ? item.value : {};
};

// 查询追踪链详情
const handleQueryTrace = async () => {
  const keyword = searchKeyword.value.trim();

  // 空值直接重置
  if (!keyword) {
    handleReset();
    return;
  }

  componentKey.value++;
  traceStore.setTraceLoading(true);

  try {
    const [logInfoRes, logSummaryRes, traceChainRes] = await Promise.allSettled([
      queryMcpLogByRequestId(keyword),
      queryMcpLogSummary(keyword),
      queryMcpLogChain(keyword),
    ]);

    const logInfo = getParallelRequestResult(logInfoRes);
    const logSummary = getParallelRequestResult(logSummaryRes);
    const traceChain = getParallelRequestResult(traceChainRes);

    const { upstream_log, downstream_log } = parseTraceChainLogs(traceChain);

    const logList = [
      ...(logInfo.results ?? []).filter(logs => !['gateway_upstream', 'gateway_downstream'].includes(logs.layer)),
      upstream_log,
      downstream_log,
    ].filter((item): item is NonNullable<typeof item> => Boolean(item));

    traceData.value = {
      ...cloneDeep(DEFAULT_TRACE_DATA),
      ...traceChain,
      ...logSummary,
      logList,
    } as ITraceDetail;
    // 同步存储至全局trace信息
    traceStore.setMcpTraceInfo(traceData.value);
  }
  catch (err) {
    const errMsg = (err as Error)?.message ?? '';
    Message({
      theme: 'error',
      message: errMsg,
    });
  }
  finally {
    updateEmptyConfig();
    traceStore.setTraceLoading(false);
  }
};

// 从路由参数自动查询
const initPage = () => {
  const traceId = route.query.request_id as string;

  if (traceId) {
    searchKeyword.value = traceId;
    handleQueryTrace();
  }
};

onMounted(() => {
  initPage();
});
</script>

<style lang="scss" scoped>
.query-trace-chain {
  box-sizing: border-box;

  .query-trace-chain-body {
    padding: 0 76px 26px 68px;

    :deep(.body-content) {
      height: calc(100vh - 240px);
      overflow: hidden auto;

      .ag-trace-chain-info {
        padding: 16px;
        border: 1px solid #dcdee5;
        box-shadow: none;
      }

      .ag-trace-chain-chart {
        padding: 0;
        margin: 24px 0;
      }

      .ag-trace-chain-table {
        margin: 0;
        box-shadow: none;

        .bk-tab {

          &-header {
            padding: 0;
          }

          &-content {
            padding: 16px 0;
          }
        }
      }
    }
  }
}
</style>
