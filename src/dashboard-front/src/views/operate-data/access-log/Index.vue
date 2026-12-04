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
  <div class="access-log-wrapper page-wrapper-padding">
    <div class="ag-top-header">
      <BkForm
        class="search-form"
        label-width="auto"
      >
        <BkFormItem
          :label="t('选择时间')"
          class="ag-form-item-datepicker"
        >
          <BkDatePicker
            :key="dateKey"
            v-model="dateValue"
            type="datetimerange"
            class="max-w-290px"
            :clearable="false"
            :placeholder="t('选择日期时间范围')"
            use-shortcut-text
            :shortcuts="shortcutsRange"
            :shortcut-selected-index="shortcutSelectedIndex"
            @change="handleChange"
            @shortcut-change="handleShortcutChange"
            @pick-success="handlePickerConfirm"
            @selection-mode-change="handleSelectionModeChange"
          />
        </BkFormItem>
        <BkFormItem :label="t('环境')">
          <BkSelect
            v-model="searchParams.stage_id"
            :clearable="false"
            @change="handleStageChange"
          >
            <BkOption
              v-for="option in stageList"
              :id="option.id"
              :key="option.id"
              :name="option.name"
            />
          </BkSelect>
        </BkFormItem>
        <BkFormItem
          v-show="!isAIGateway"
          :label="t('后端服务')"
        >
          <BkSelect
            v-model="backend_id"
            clearable
            @change="handleBackendChange"
          >
            <BkOption
              v-for="option in backendList"
              :id="option.id"
              :key="option.id"
              :name="option.name"
            />
          </BkSelect>
        </BkFormItem>
        <BkFormItem
          v-show="isAIGateway"
          :label="t('后端/模型服务')"
        >
          <BkSelect
            v-model="backend_id"
            clearable
            @change="handleBackendChange"
          >
            <BkOptionGroup
              :label="t('后端服务')"
              collapsible
            >
              <BkOption
                v-for="option in standardBackendList"
                :id="option.id"
                :key="option.id"
                :name="option.name"
              />
            </BkOptionGroup>
            <BkOptionGroup
              :label="t('模型服务')"
              collapsible
            >
              <BkOption
                v-for="option in aiBackendList"
                :id="option.id"
                :key="option.id"
                :name="option.name"
              />
            </BkOptionGroup>
          </BkSelect>
        </BkFormItem>
        <BkFormItem :label="t('资源')">
          <ResourceSearcher
            v-model="searchParams.resource_id"
            :list="resourceList"
            :need-prefix="false"
            :placeholder="t('请输入资源名称或资源URL链接')"
            @change="handleResourceChange"
          />
        </BkFormItem>
        <BkFormItem class="ag-form-item-inline">
          <template #label>
            <span class="query-statement-label">
              {{ t('查询语句') }}
              <QueryUsagePopover @choose="handleChoose" />
            </span>
          </template>
          <SearchInput
            v-model:mode-value="keyword"
            class="min-w-220px"
            @search="handleSearch"
          />
        </BkFormItem>
        <BkFormItem label=" ">
          <div class="flex justify-center items-center">
            <BkButton
              theme="primary"
              @click="() => handleSearch(keyword)"
            >
              {{ t('查询') }}
            </BkButton>
            <BkButton
              class="ml-10px"
              @click="handleClearFilterKey"
            >
              {{ t('重置') }}
            </BkButton>
          </div>
        </BkFormItem>
      </BkForm>
    </div>
    <BkLoading
      :loading="!isPageLoading && isDataLoading"
      :z-index="100"
    >
      <BkCollapse v-model="activeIndex">
        <div
          v-show="!!searchConditions?.length"
          class="search-term"
        >
          <Funnel class="icon" />
          <span class="title">{{ t('检索项：') }}</span>
          <BkTag
            v-for="item in searchConditions"
            :key="item"
            closable
            @close="() => handleTagClose(item)"
          >
            <span v-bk-xss-html="generateTagContent(item)" />
          </BkTag>
          <BkButton
            theme="primary"
            text
            @click="handleClearSearch"
          >
            {{ t('清除') }}
          </BkButton>
        </div>
        <BkCollapsePanel
          :name="2"
          class="collapse-panel mb24"
          @change="handlePanelChange"
        >
          <template #header>
            <div class="collapse-panel-header">
              <AngleUpFill
                class="panel-title-icon"
                :class="[activeIndex?.includes(2) ? '' : 'packUp']"
              />
              <span class="panel-title">{{ t('请求数') }}</span>
            </div>
          </template>
          <template #content>
            <div class="chart">
              <div class="chart-container">
                <div class="chart-title">
                  {{ t("请求数") }}
                </div>
                <div
                  v-show="isShowChart"
                  ref="chartContainer"
                  class="chart-el"
                />
                <div
                  v-show="!isShowChart && !isPageLoading"
                  class="no-data-chart"
                >
                  <slot name="empty">
                    <AgTableEmpty
                      :keyword="tableEmptyConf.keyword"
                      :abnormal="tableEmptyConf.isAbnormal"
                      @refresh="getSearchData"
                      @clear-filter="handleClearFilterKey"
                    />
                  </slot>
                </div>
              </div>
            </div>
          </template>
        </BkCollapsePanel>

        <BkCollapsePanel
          :name="3"
          class="collapse-panel"
        >
          <template #header>
            <div class="collapse-panel-header">
              <AngleUpFill
                class="panel-title-icon"
                :class="[activeIndex?.includes(3) ? '' : 'packUp']"
              />
              <span class="panel-title">{{ t('日志详情') }}</span>
              <span class="panel-total">
                {{ t('共') }}
                <span>{{ pageCount }}</span>
                {{ t('条') }}
              </span>
              <span
                v-bk-tooltips="{ content: t('检索出的日志条数为 0，不需要下载'), disabled: pageCount !== 0 }"
                class="download-logs"
                :class="[{ 'disabled-logs': pageCount === 0 || isDownloadLoading }]"
                @click="handleDownload"
              >
                <AgIcon
                  v-show="!isDownloadLoading"
                  name="download"
                  size="16"
                />
                <Spinner
                  v-show="isDownloadLoading"
                  class="font-size-16px"
                />
                {{ t('下载日志') }}
              </span>
              <BkAlert
                v-if="pageCount >= 10000"
                class="flex1"
                theme="warning"
                closable
                :title="t('每次查询操作最多只会返回 10,000 条记录。如果您未能查看全部需要的日志，请尝试缩小查询的时间范围')"
              />
            </div>
          </template>
          <template #content>
            <div class="list">
              <AgTable
                ref="tableRef"
                v-model:table-data="tableData"
                v-model:settings="settings"
                cache-identifier="AccessLog"
                table-row-key="request_id"
                show-settings
                expand-on-row-click
                resizable
                height="auto"
                max-height="none"
                :scroll="{}"
                :immediate="false"
                :filter-value="searchParams"
                :api-method="getTableData"
                :row-class-name="getRowClass"
                :columns="tableColumns"
                @clear-filter="handleClearFilterKey"
              >
                <template #expandedRow="{ row }">
                  <dl class="details">
                    <template v-for="({ label, field }, index) in expandedFields">
                      <div
                        v-if="field !== 'llm_summary' || (field === 'llm_summary' && isAIGateway)"
                        :key="index"
                        class="item"
                      >
                        <dt class="label">
                          {{ label }}
                          <span class="fields">
                            ( <span
                              v-bk-tooltips="t('复制')"
                              class="fields-main"
                              @click.stop="() => copy(field)"
                            >
                              {{ field }}
                            </span> ) :
                          </span>
                        </dt>
                        <dd class="value">
                          <span
                            v-if="field === 'response_body' && Number(row.status) === 200"
                            class="respond"
                          >
                            <InfoLine class="respond-icon" /><span>{{ t('状态码为 200 时不记录响应正文') }}</span>
                          </span>
                          <span v-else>
                            {{ formatValue(row[field], field) }}
                          </span>

                          <span
                            v-if="row[field]"
                            class="opt-btns"
                          >
                            <CopyShape
                              v-bk-tooltips="t('复制')"
                              class="opt-copy opt-icon"
                              @click="() => handleRowCopy(field, row)"
                            />
                            <template v-if="showOpts(field)">
                              <EnlargeLine
                                v-bk-tooltips="t('添加到本次检索')"
                                class="opt-icon"
                                @click="() => handleInclude(field, row)"
                              />
                              <NarrowLine
                                v-bk-tooltips="t('从本次检索中排除')"
                                class="opt-icon"
                                @click="() => handleExclude(field, row)"
                              />
                            </template>
                          </span>
                        </dd>
                      </div>
                    </template>

                    <div class="share-btn">
                      <AiBluekingButton
                        v-if="featureFlagStore.isAIEnabled"
                        @click="() => handleAIChatClick(row)"
                      />
                      <BkButton
                        :loading="isShareLoading"
                        outline
                        theme="primary"
                        @click="() => handleClickCopyLink(row)"
                      >
                        {{ t('复制分享链接') }}
                      </BkButton>
                    </div>
                  </dl>
                </template>
              </AgTable>
            </div>
          </template>
        </BkCollapsePanel>
      </BkCollapse>
    </BkLoading>

    <AiChatSlider
      v-if="featureFlagStore.isAIEnabled"
      v-model="isAISliderShow"
      :message="aiRequestMessage"
      :title="t('日志详情分析')"
    />
  </div>
</template>

<script lang="ts" setup>
import dayjs from 'dayjs';
import {
  type CallbackDataParams,
  type ECharts,
  type EChartsOption,
  type IDataZoomEvent,
  createChart,
} from '@/utils/echarts';
import {
  merge,
  trim,
  uniq,
} from 'lodash-es';

import { copy } from '@/utils';
import {
  RECENT_DATE_PRESETS,
  useChartIntervalOption,
  useDatePicker,
} from '@/hooks';
import QueryUsagePopover from './components/QueryUsagePopover.vue';
import SearchInput from './components/SearchInput.vue';
import { useFeatureFlag, useGateway } from '@/stores';
import {
  exportAccessLogs,
  getAccessLogList,
  getAccessLogShareLink,
  getAccessLogTimechart,
} from '@/services/source/gateway/access-log';
import type { ISearchParamsInterface } from '@/types/access-log';
import { getResourceList } from '@/services/source/gateway/resource';
import { getStageList } from '@/services/source/gateway/stage';
import { getBackendServiceList } from '@/services/source/gateway/backend';
import {
  AngleUpFill,
  CopyShape,
  EnlargeLine,
  Funnel,
  InfoLine,
  NarrowLine,
  Spinner,
} from 'bkui-vue/lib/icon';
import { Message } from 'bkui-vue';
import { useStorage } from '@vueuse/core';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import ResourceSearcher from '@/views/operate-data/dashboard/components/ResourceSearcher.vue';
import AiBluekingButton from '@/components/ai/ai-blueking-button/Index.vue';
import AiChatSlider from '@/components/ai/ai-chat-slider/Index.vue';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import AgTable, {
  type BkUiSettings,
  type IAgTableInstance,
  type ITableColumn,
  type ITableQuery,
  type TableRow,
} from '@/components/base/ag-table';
import type {
  IGatewaysLogsExportListQuery,
  IGatewaysLogsListQuery,
  IGatewaysLogsTimechartReadQuery,
  IRequestLogOutput,
  ITimeChartOutput,
} from '@/services/types/gateway/access-log';
import type {
  ICountAndResults,
  IExtractApiReturn,
  IExtractListApiResults,
} from '@/services/types/utils.ts';
import {
  getBucketRange,
  toTimeRangeSeconds,
} from '@/utils/time-range';

interface IAccessLogRow extends IRequestLogOutput {
  bk_username?: string | null
  response_size?: number | null
  llm_summary?: Record<string, unknown> | null
  [key: string]: unknown
}

type IStageItem = IExtractApiReturn<typeof getStageList>[number];
type IBackendItem = IExtractListApiResults<typeof getBackendServiceList>;
type IResourceItem = IExtractListApiResults<typeof getResourceList>;

const { t } = useI18n();
const { getChartIntervalOption } = useChartIntervalOption();
const gatewayStore = useGateway();
const featureFlagStore = useFeatureFlag();

// 从localStorage 提取搜索历史
const queryHistory = useStorage<string[]>('access-log-query-history', []);

const activeIndex = ref<number[]>([1, 2, 3]);
const keyword = ref('');
const chartInstance = ref<ECharts | null>(null);
const chartContainer = useTemplateRef<HTMLDivElement>('chartContainer');
// 柱状图各桶起点（秒），框选时按下标换算时间，不解析坐标轴文本
const chartTimeline = shallowRef<number[]>([]);
const isPageLoading = ref(false);
const isDataLoading = ref(false);
const isShareLoading = ref(false);
const isDownloadLoading = ref(false);
const dateKey = ref('dateKey');
const resourceList = ref<IResourceItem[]>([]);
const backend_id = ref<number | string>('');
const searchParams = ref<ISearchParamsInterface>({
  stage_id: 0,
  resource_id: '',
  time_start: '',
  time_end: '',
  query: '',
  backend_name: '',
});
const tableEmptyConf = ref<{
  keyword?: string
  emptyType: string
  isAbnormal: boolean
}>({
  emptyType: '',
  isAbnormal: false,
});

const tableData = ref<IAccessLogRow[]>([]);
const expandedFields = ref<{
  label: string
  field: string
}[]>([]);
const pageCount = ref<number>(0);
const tableRef = useTemplateRef<IAgTableInstance<IAccessLogRow>>('tableRef');
const settings = shallowRef({
  checked: ['timestamp', 'method', 'http_path', 'status', 'backend_duration', 'error'],
  fields: [
    {
      label: t('请求ID'),
      field: 'request_id',
    },
    {
      label: t('请求时间'),
      field: 'timestamp',
    },
    {
      label: t('蓝鲸应用'),
      field: 'app_code',
    },
    {
      label: t('蓝鲸用户'),
      field: 'bk_username',
    },
    {
      label: t('客户端IP'),
      field: 'client_ip',
    },
    {
      label: t('环境'),
      field: 'stage',
    },
    {
      label: t('资源ID'),
      field: 'resource_id',
    },
    {
      label: t('资源名称'),
      field: 'resource_name',
    },
    {
      label: t('请求方法'),
      field: 'method',
      disabled: true,
    },
    {
      label: t('请求域名'),
      field: 'http_host',
    },
    {
      label: t('请求路径'),
      field: 'http_path',
      disabled: true,
    },
    {
      label: 'QueryString',
      field: 'params',
    },
    {
      label: 'Body',
      field: 'body',
    },
    {
      label: t('后端请求方法'),
      field: 'backend_method',
    },
    {
      label: t('后端Scheme'),
      field: 'backend_scheme',
    },
    {
      label: t('后端域名'),
      field: 'backend_host',
    },
    {
      label: t('后端路径'),
      field: 'backend_path',
    },
    {
      label: t('响应体大小'),
      field: 'response_size',
    },
    {
      label: t('状态码'),
      field: 'status',
    },
    {
      label: t('请求总耗时'),
      field: 'request_duration',
    },
    {
      label: t('耗时(毫秒)'),
      field: 'backend_duration',
    },
    {
      label: t('错误编码名称'),
      field: 'code_name',
    },
    {
      label: t('错误'),
      field: 'error',
    },
    {
      label: t('响应说明'),
      field: 'response_desc',
    },
  ],
} as unknown as BkUiSettings);

const includeObj = ref<string[]>([]);
const excludeObj = ref<string[]>([]);

const chartData = ref<Partial<ITimeChartOutput>>({});
const stageList = ref<IStageItem[]>([]);
const backendList = ref<IBackendItem[]>([]);
const standardBackendList = computed(() => backendList.value.filter(item => item?.kind === 'standard'));
const aiBackendList = computed(() => backendList.value.filter(item => item?.kind === 'ai'));
const isAISliderShow = ref(false);
const aiRequestMessage = ref('');

const {
  dateValue,
  shortcutsRange,
  shortcutSelectedIndex,
  handleChange,
  handleConfirm,
  handleShortcutChange,
  handleSelectionModeChange,
  applySelectedRange,
  resetSelection,
} = useDatePicker(searchParams, {
  presets: RECENT_DATE_PRESETS,
  defaultPreset: 'last-1h',
});

const apigwId = computed(() => gatewayStore.apigwId);
const isAIGateway = computed(() => gatewayStore.isAIGateway);

const searchConditions = computed(() => {
  const res: string[] = [];
  includeObj.value?.forEach((item: string) => {
    const tempArr = item?.split(':');
    res.push(`${tempArr[0]}=${tempArr[1]}`);
  });
  excludeObj.value?.forEach((item: string) => {
    const tempArr = item?.split(':');
    res.push(`${tempArr[0]}!=${tempArr[1]}`);
  });
  return res;
});

const isShowChart = computed(() => {
  return (chartData.value?.series?.length ?? 0) > 0;
});

const formatterValue = (params: CallbackDataParams) => {
  return `${Number(params.value ?? 0).toLocaleString()}次`;
};

const formatValue = (value: unknown, field: string): string => {
  if (value && ['timestamp'].includes(field)) {
    return dayjs.unix(Number(value)).format('YYYY-MM-DD HH:mm:ss ZZ');
  }
  if (field === 'llm_summary') {
    return JSON.stringify(value, null, 2);
  }
  return value ? String(value) : '--';
};

/**
 * 计算本次查询的秒级区间并写入查询参数
 * @returns 是否得到有效区间；无效时不修改查询参数，调用方不应发起查询
 */
const setSearchTimeRange = () => applySelectedRange();

const handlePanelChange = ({ name }: { name: number | string }) => {
  if (name === 2) {
    chartResize();
  }
};

const renderChart = (data: Partial<ITimeChartOutput>) => {
  const { series = [], timeline = [] } = data;
  chartTimeline.value = timeline;
  const xAxisData = timeline.map((time: number) => dayjs.unix(time).format('YYYY-MM-DD\nHH:mm:ss'));
  const options: EChartsOption = {
    grid: {
      left: 20,
      right: 20,
      top: 16,
      bottom: 16,
      containLabel: true,
    },
    xAxis: {
      type: 'category',
      data: xAxisData,
      axisLabel: { color: '#A0A4AA' },
      axisLine: { lineStyle: { color: '#e9edf0' } },
      axisTick: {
        alignWithLabel: true,
        lineStyle: { color: '#BDC8D3' },
      },
    },
    yAxis: {
      type: 'value',
      axisLabel: { color: '#A0A4AA' },
      splitLine: { lineStyle: { color: '#e9edf0' } },
      axisLine: { show: false },
      axisTick: { show: false },
    },
    series: [
      {
        type: 'bar',
        data: series || [],
        barMaxWidth: 60,
        itemStyle: { color: '#5B8FF9' },
      },
    ],
    tooltip: {
      trigger: 'item',
      backgroundColor: 'rgba(255, 255, 255, 1)',
      textStyle: {
        fontSize: 12,
        color: '#63656E',
        lineHeight: 24,
      },
      padding: [6, 10],
      extraCssText: 'box-shadow: 0 0 12px 4px #31323826;',
      formatter(params: CallbackDataParams | CallbackDataParams[]) {
        const item = Array.isArray(params) ? params[0] : params;
        return `${item.name}<br />${t('请求数')}: ${formatterValue(item)}`;
      },
    },
    toolbox: {
      right: 22,
      top: -10,
      feature: {
        dataZoom: {
          show: true,
          yAxisIndex: 'none',
          iconStyle: { opacity: 0 },
        },
      },
    },
  };
  const timeDuration = timeline[timeline.length - 1] - timeline[0];
  const intervalOption = getChartIntervalOption(timeDuration, 'time', 'xAxis');
  nextTick(() => {
    chartInstance.value?.setOption(merge(options, intervalOption));
    // 必须在配置生效后执行：先清除上一次框选留下的缩放，再开启框选。
    // 若在 setOption 之前开启，首次渲染时 toolbox 尚未注册，拖动鼠标不会产生框选
    chartInstance.value?.dispatchAction({ type: 'restore' });
    chartInstance.value?.dispatchAction({
      type: 'takeGlobalCursor',
      key: 'dataZoomSelect',
      dataZoomSelectActive: true,
    });
  });
  chartResize();
};

const getResources = async () => {
  const pageParams: Parameters<typeof getResourceList>[1] = {
    no_page: true,
    order_by: 'path',
    offset: 0,
    limit: 10000,
    backend_id: (backend_id.value || undefined) as number | undefined,
  };

  try {
    const res = await getResourceList(apigwId.value, pageParams);
    resourceList.value = res.results;
  }
  catch (err) {
    console.error(err);
    isDataLoading.value = false;
  }
};

const tableColumns = shallowRef<ITableColumn<IAccessLogRow>[]>([
  {
    title: t('请求ID'),
    colKey: 'request_id',
    ellipsis: true,
    width: 180,
  },
  {
    title: t('请求时间'),
    colKey: 'timestamp',
    ellipsis: true,
    width: 180,
    cell: (_h, { row }) => {
      return formatValue(row.timestamp, 'timestamp');
    },
  },
  {
    title: t('蓝鲸应用'),
    colKey: 'app_code',
    ellipsis: true,
    width: 100,
  },
  {
    title: t('蓝鲸用户'),
    colKey: 'bk_username',
    ellipsis: true,
    width: 100,
  },
  {
    title: t('客户端IP'),
    colKey: 'client_ip',
    ellipsis: true,
    width: 100,
  },
  {
    title: t('环境'),
    colKey: 'stage',
    ellipsis: true,
    width: 80,
  },
  {
    title: t('资源ID'),
    colKey: 'resource_id',
    ellipsis: true,
    width: 80,
  },
  {
    title: t('资源名称'),
    colKey: 'resource_name',
    ellipsis: true,
    width: 160,
  },
  {
    title: t('请求方法'),
    colKey: 'method',
    ellipsis: true,
    width: 100,
  },
  {
    title: t('请求域名'),
    colKey: 'http_host',
    ellipsis: true,
    width: 160,
  },
  {
    title: t('请求路径'),
    colKey: 'http_path',
    ellipsis: true,
    width: 260,
  },
  {
    title: 'QueryString',
    colKey: 'params',
    ellipsis: true,
    width: 120,
  },
  {
    title: 'Body',
    colKey: 'body',
    ellipsis: true,
    width: 120,
  },
  {
    title: t('后端请求方法'),
    colKey: 'backend_method',
    ellipsis: true,
    width: 120,
  },
  {
    title: t('后端Scheme'),
    colKey: 'backend_scheme',
    ellipsis: true,
    width: 120,
  },
  {
    title: t('后端域名'),
    colKey: 'backend_host',
    ellipsis: true,
    width: 160,
  },
  {
    title: t('后端路径'),
    colKey: 'backend_path',
    ellipsis: true,
    width: 160,
  },
  {
    title: t('响应体大小'),
    colKey: 'response_size',
    ellipsis: true,
    width: 100,
  },
  {
    title: t('状态码'),
    colKey: 'status',
    ellipsis: true,
    width: 100,
  },
  {
    title: t('请求总耗时'),
    colKey: 'request_duration',
    ellipsis: true,
    width: 120,
  },
  {
    title: t('耗时(毫秒)'),
    colKey: 'backend_duration',
    ellipsis: true,
    width: 120,
  },
  {
    title: t('错误编码名称'),
    colKey: 'code_name',
    ellipsis: true,
    width: 120,
  },
  {
    title: t('错误'),
    colKey: 'error',
    ellipsis: true,
    width: 120,
    cell: (_h, { row }) => {
      return row.error || '--';
    },
  },
  {
    title: t('响应说明'),
    colKey: 'response_desc',
    ellipsis: true,
    width: 120,
  },
]);

const handleResourceChange = () => {
  getSearchData();
};

const getApigwStages = async () => {
  const pageParams: Parameters<typeof getStageList>[1] = {};
  const res = await getStageList(apigwId.value, pageParams);
  stageList.value = res || [];
  if (stageList.value.length) {
    searchParams.value.stage_id = stageList.value[0].id;
  }
};

const getBackendServices = async () => {
  const pageParams = {
    offset: 0,
    limit: 10000,
  };
  const res = await getBackendServiceList(apigwId.value, pageParams);
  backendList.value = res?.results || [];
};

const getPayload = () => {
  const params: ISearchParamsInterface & {
    no_page?: boolean
    [key: string]: unknown
  } = {
    ...searchParams.value,
    query: keyword.value,
  };

  let includeStr = '';
  includeObj.value?.forEach((item: string) => {
    includeStr += `&include=${item}`;
  });
  let excludeStr = '';
  excludeObj.value?.forEach((item: string) => {
    excludeStr += `&exclude=${item}`;
  });

  return {
    params,
    path: includeStr + excludeStr,
  };
};

const getList = () => {
  const { params } = getPayload();
  tableRef.value?.fetchData(params, { resetPage: true });
};

const getTableData = async (params: ITableQuery): Promise<ICountAndResults<IAccessLogRow>> => {
  // setSearchTimeRange();
  const { path } = getPayload();
  const results = await getAccessLogList(apigwId.value, params as unknown as IGatewaysLogsListQuery, path);

  expandedFields.value = results?.fields || [];
  pageCount.value = results?.count || 0;

  return results as ICountAndResults<IAccessLogRow>;
};

const getApigwAccessLogChart = async () => {
  // setSearchTimeRange();
  const { params, path } = getPayload();
  params.no_page = true;

  const results = await getAccessLogTimechart(
    apigwId.value,
    params as unknown as IGatewaysLogsTimechartReadQuery,
    path,
  );

  chartData.value = results || {};
  renderChart(chartData.value);
};

const getSearchData = async () => {
  isDataLoading.value = true;
  try {
    if (!setSearchTimeRange()) {
      return;
    }
    await Promise.all([
      getList(),
      getApigwAccessLogChart(),
    ]);
    updateTableEmptyConfig();
  }
  catch (err) {
    console.error(err);
    tableEmptyConf.value.isAbnormal = true;
  }
  finally {
    isPageLoading.value = false;
    isDataLoading.value = false;
  }
};

const handleRowCopy = (field: string, row: IAccessLogRow) => {
  let copyStr = `${field}: ${row[field]}`;
  if (field === 'llm_summary') {
    copyStr = `${field}: ${JSON.stringify(row[field], null, 2)}`;
  }
  copy(copyStr);
};

const handleInclude = (field: string, row: IAccessLogRow) => {
  const fieldStr = `${field}:${row[field]}`;
  includeObj.value?.push(fieldStr);
  includeObj.value = Array.from(new Set(includeObj.value));

  const index = excludeObj.value?.indexOf(fieldStr);
  if (index !== -1) {
    excludeObj.value?.splice(index, 1);
  }

  getSearchData();
};

const handleExclude = (field: string, row: IAccessLogRow) => {
  const fieldStr = `${field}:${row[field]}`;

  excludeObj.value?.push(fieldStr);
  excludeObj.value = Array.from(new Set(excludeObj.value));

  const index = includeObj.value?.indexOf(fieldStr);
  if (index !== -1) {
    includeObj.value?.splice(index, 1);
  }

  getSearchData();
};

const showOpts = (field: string) => {
  const fieldArr = ['request_id', 'app_code', 'client_ip', 'resource_name', 'method', 'status'];
  if (fieldArr?.includes(field)) {
    return true;
  }
  return false;
};

const handleTagClose = (item: string) => {
  if (!item) return;

  if (item?.indexOf('!=') !== -1) { // 排除项
    const tempArr = item?.split('!=');
    const field = `${tempArr[0]}:${tempArr[1]}`;

    const index = excludeObj.value?.indexOf(field);
    if (index !== -1) {
      excludeObj.value?.splice(index, 1);
    }
  }
  else {
    const tempArr = item?.split('=');
    const field = `${tempArr[0]}:${tempArr[1]}`;

    const index = includeObj.value?.indexOf(field);
    if (index !== -1) {
      includeObj.value?.splice(index, 1);
    }
  }
  getSearchData();
};

const generateTagContent = (item: string) => {
  if (!item) {
    return;
  }
  if (item.indexOf('!=') !== -1) {
    return item.replace('!=', '<span class="exclude-equal">!=</span>');
  }
  return item.replace('=', '<span class="include-equal">=</span>');
};

const handleClearSearch = () => {
  includeObj.value = [];
  excludeObj.value = [];
  getSearchData();
};

const handleDownload = async (event: Event) => {
  event.stopPropagation();
  // 后端导出必须带起止时间（只传 time_range 会报错），导出沿用当前列表的时间快照
  const { time_start, time_end } = searchParams.value;
  if (pageCount.value === 0 || isDownloadLoading.value
    || typeof time_start !== 'number' || typeof time_end !== 'number') {
    return;
  }

  try {
    isDownloadLoading.value = true;
    const { params, path } = getPayload();

    await exportAccessLogs(apigwId.value, {
      ...params,
      time_start,
      time_end,
      offset: tableRef.value?.getPagination()?.current || 1,
      limit: 10000,
    } as unknown as IGatewaysLogsExportListQuery, path);

    Message({
      message: t('导出成功'),
      theme: 'success',
    });
  }
  catch (err) {
    const error = err as Error;
    Message({
      message: error.message || t('导出失败'),
      theme: 'error',
    });
  }
  finally {
    isDownloadLoading.value = false;
  }
};

const handleClickCopyLink = async ({ request_id }: IAccessLogRow) => {
  const params = { request_id: request_id ?? '' };
  isShareLoading.value = true;
  try {
    const { link } = await getAccessLogShareLink(apigwId.value, params);
    copy(link || '');
  }
  catch (err) {
    console.error(err);
  }
  finally {
    isShareLoading.value = false;
  }
};

const handlePickerConfirm = () => {
  if (!handleConfirm()) {
    return;
  }
  getSearchData();
};

const handleStageChange = () => {
  getSearchData();
};

const handleBackendChange = async () => {
  searchParams.value.backend_name = backendList.value.find(item => item.id === backend_id.value)?.name || '';
  searchParams.value.resource_id = '';
  await getResources();
  await getSearchData();
};

const handleSearch = (value: string) => {
  keyword.value = value;
  searchParams.value.query = keyword.value;
  // 若是非空字符串则写入搜索历史
  if (trim(value) !== '') {
    queryHistory.value.unshift(value);
    queryHistory.value = uniq(queryHistory.value).slice(0, 10);
  }
  getSearchData();
};

const handleChoose = (search: string) => {
  keyword.value = search;
};

const handleClearFilterKey = () => {
  keyword.value = '';
  if (stageList.value.length) {
    searchParams.value.stage_id = stageList.value[0].id;
  }
  backend_id.value = '';
  searchParams.value.backend_name = '';
  searchParams.value.resource_id = '';
  // 恢复默认快捷项后重建日期组件
  resetSelection();
  dateKey.value = String(+new Date());
  handleSearch('');
};

const updateTableEmptyConfig = () => {
  const time = Array.isArray(dateValue.value) && dateValue.value.some(Boolean);
  if (keyword.value || !tableData.value.length) {
    tableEmptyConf.value.emptyType = 'searchEmpty';
    return;
  }
  if (searchParams.value.stage_id || time) {
    tableEmptyConf.value.emptyType = 'empty';
    return;
  }
  tableEmptyConf.value.emptyType = '';
};

const getRowClass = ({ row }: { row: TableRow<IAccessLogRow> }) => {
  const isSuccess = row.status !== null && row.status >= 200 && row.status < 300;
  return !isSuccess || row.error ? 'exception hover:cursor-pointer' : 'hover:cursor-pointer';
};

const chartResize = () => {
  nextTick(() => {
    chartInstance.value?.resize();
  });
};

const initData = async () => {
  await getApigwStages();
  await getBackendServices();
  await getResources();
  await getSearchData();
};

const initChart = async () => {
  chartInstance.value = markRaw(createChart(chartContainer.value));
  window.addEventListener('resize', chartResize);

  chartInstance.value?.on('datazoom', (event: unknown) => {
    // startValue/endValue 为所选柱子的下标
    const { startValue, endValue } = (event as IDataZoomEvent)?.batch?.[0] ?? {};
    if (typeof startValue !== 'number' || typeof endValue !== 'number') {
      return;
    }
    const { time_start, time_end } = searchParams.value;
    const queryRange = typeof time_start === 'number' && typeof time_end === 'number'
      ? toTimeRangeSeconds(time_start * 1000, time_end * 1000)
      : null;
    const range = getBucketRange(chartTimeline.value, startValue, endValue, queryRange);

    // 空选择不改变当前查询条件；单个柱子也是有效选择
    if (!range) {
      return;
    }

    shortcutSelectedIndex.value = -1;
    dateValue.value = [new Date(range[0] * 1000), new Date(range[1] * 1000)];
    dateKey.value = String(+new Date());
    handlePickerConfirm();
  });
};

const handleAIChatClick = (row: IAccessLogRow) => {
  const res: Record<string, unknown> = {};
  expandedFields.value.forEach(({ label, field }: {
    label: string
    field: string
  }) => {
    res[`${label}(${field})`] = row[field] || '--';
  });
  try {
    aiRequestMessage.value = JSON.stringify(res, null, 2);
    isAISliderShow.value = true;
  }
  catch {
    aiRequestMessage.value = '';
  }
};

onMounted(() => {
  initData();
  initChart();
});

onBeforeUnmount(() => {
  window.removeEventListener('resize', chartResize);
});
</script>

<style lang="scss" scoped>
.access-log-wrapper {
  min-height: calc(100vh - 208px);
  padding: 24px;

  .collapse-panel {
    padding: 24px;
    background-color: #fff;
    box-shadow: 0 2px 4px 0 #1919290d;

    .collapse-panel-header {
      display: flex;
      margin-bottom: 0;
      cursor: pointer;
      align-items: center;

      .panel-title {
        margin-left: 10px;
        font-size: 14px;
        font-weight: 700;
        color: #313238;
      }

      .panel-total {
        margin: 0 10px;
        font-size: 12px;
        color: #63656e;

        span {
          font-weight: bold;
        }
      }

      .download-logs {
        margin-right: 14px;
        font-size: 12px;
        color: #3A84FF;

        .icon-ag-download {
          margin-right: -4px;
          font-size: 16px;
        }

        &.disabled-logs {
          color: #c4c6cc;
          cursor: not-allowed;
        }
      }

      .panel-title-icon {
        transition: .2s;
      }

      .packUp {
        transform: rotate(-90deg);
      }
    }

    &.bk-collapse-item-active .collapse-panel-header {
      margin-bottom: 24px;
    }
  }

  .search-term {
    display: flex;
    flex-wrap: wrap;
    row-gap: 8px;
    margin-bottom: 24px;
    align-items: center;

    .icon {
      padding-top: 2px;
      margin-right: 4px;
      font-size: 16px;
      color: #979BA5;
    }

    .title {
      font-size: 12px;
      color: #63656E;
    }

    :deep(.bk-tag) {
      background-color: #EAEBF0;
      border-radius: 2px;

      &:not(:nth-last-child(1)) {
        margin-right: 8px;
      }
    }
  }

  .mb16 {
    margin-bottom: 16px;
  }

  .mb24 {
    margin-bottom: 24px;
  }

  .ag-top-header {
    margin-bottom: 16px;

    .query-statement-label {
      display: inline-flex;
      align-items: center;
    }

    .search-form {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      flex: 1;
      min-width: 0;

      :deep(.bk-form-item) {
        display: flex;
        max-width: fit-content;
        min-width: auto;
        margin: 0;
        align-items: center;
        flex: 1;

        .bk-form-label {
          width: auto;
          text-align: right;
          white-space: nowrap;
          padding-right: 8px !important;
        }

        .bk-form-content {
          .bk-input,
          .bk-user-selector,
          .member-selector {
            width: 100%;
          }
        }
      }

      :deep(.bk-select) {
        min-width: 160px;
        max-width: 160px;
      }
    }
  }

  .list {
    padding-left: 24px;
    margin-top: 16px;

    .details {
      position: relative;
      padding: 16px 0;
      padding-left: 55px;
      font-size: 12px;
      background-color: #fff;

      .item {
        display: flex;
        align-items: center;
        margin-bottom: 8px;

        .label {
          position: relative;
          width: 212px;
          margin-right: 12px;
          font-size: 12px;
          color: #63656E;
          text-align: right;
          flex: none;

          .fields {
            color: #979BA5;

            .fields-main {
              cursor: pointer;

              &:hover {
                background-color: #f0f1f5;
              }
            }
          }

          .copy-btn {
            position: absolute;
            top: 4px;
            right: -18px;
            font-size: 12px;
            color: #c4c6cc;
            cursor: pointer;

            &:hover {
              color: #3a84ff;
            }
          }
        }

        .value {
          display: flex;
          width: calc(100% - 400px);
          font-family: "Courier New", Courier, monospace;
          line-height: 20px;
          color: #313238;
          word-break: break-word;
          white-space: pre-wrap;
          flex: none;
          align-items: center;

          .respond {
            display: flex;
            font-size: 12px;
            color: #FF9C01;
            align-items: center;

            .respond-icon {
              margin-top: -2px;
              margin-right: 4px;
            }
          }

          .opt-btns {
            padding-top: 3px;
            margin-left: 10px;
            font-size: 16px;
            color: #979BA5;

            &:hover {
              color: #1768EF;
            }

            .opt-copy {
              font-size: 14px;
            }

            .opt-icon {
              margin-right: 4px;
              cursor: pointer;
            }
          }
        }
      }

      .share-btn {
        position: absolute;
        top: 32px;
        right: 28px;
        display: flex;
        align-items: center;
        justify-content: center;
      }
    }
  }
}

:deep(.bk-collapse-content) {
  padding: 0;
}

:deep(.exception) {
  background: #f9edec;

  &:hover {

    td {
      background: #f9edec;
    }
  }

  td {
    background: #f9edec !important;
    border: none !important;
    border-bottom: 1px solid var(--table-border-color) !important;

    &:nth-child(5),
    &:last-child {

      .cell {
        color: #ff5656;
      }
    }
  }
}

.chart {
  padding-left: 24px;
}

.chart-container {
  width: 100%;
  background: #fff;
  border: 1px solid #dcdee5;

  .chart-title {
    padding: 10px 0 0 10px;
    font-size: 14px;
    color: #262625;
  }

  .chart-el {
    width: 100%;
    height: 160px;
  }
}

.search-usage {
  margin-left: 16px;
  font-size: 12px;
  color: #3a84ff;
}

.access-log-search-usage-content {
  padding: 4px;
  font-size: 12px;
  line-height: 26px;

  .sample {

    .mode {
      color: #63656e;
    }

    .value {
      color: #3a84ff;
      cursor: pointer;
    }
  }

  .more {
    padding-top: 8px;
    margin-top: 10px;
    color: #63656e;
    border-top: 1px dashed #c4c6cc;

    .link {
      color: #3a84ff;
    }
  }
}

.no-data-chart {
  height: 280px;
}

:deep(.access-log-table) {

  .head-text {
    font-weight: 700!important;
    color: #63656e!important;
  }
}

.flex1 {
  flex: 1;
}
</style>

<!-- eslint-disable-next-line vue/enforce-style-attribute -- 覆盖挂载在 body 下的表格列设置与气泡弹层样式 -->
<style lang="scss">
.hide-table-setting-line-height .setting-body-line-height {
  display: none !important;
}

.access-log-popover {
  top: 10px !important;
}

.include-equal,
.exclude-equal {
  font-size: 16px;
  font-weight: bold;
  vertical-align: bottom;
}

.exclude-equal {
  color: #EA3636;
}

.include-equal {
  color: #2DCB56;
}
</style>
