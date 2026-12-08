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
  <div class="chart-wrapper">
    <div class="chart-title">
      {{ title || '--' }}
    </div>

    <div v-show="!isEmpty">
      <div
        :id="instanceId"
        class="line-chart"
      />

      <!-- <div
        :class="['chart-legend', 'custom-scroll-bar', { 'side-legend': instanceId === 'non_20x_status' }]"
        v-if="chartLegend[instanceId]">
        <div
        v-for="({ color, name, selected }, legendIndex) in chartLegend[instanceId]"
        :key="legendIndex"
        :class="['legend-item', selected]"
        @click.stop="handleClickLegend(legendIndex)">
        <div class="legend-icon" :style="{ background: color }"></div>
        <div class="legend-name">{{name}}</div>
        </div>
        </div> -->
    </div>

    <div
      v-show="isEmpty"
      class="ap-nodata basic-height"
    >
      <AgTableEmpty
        :empty-type="tableEmptyConf.emptyType"
        :abnormal="tableEmptyConf.isAbnormal"
        @refresh="handleInit"
        @clear-filter="handleClearFilterKey"
      />
    </div>
  </div>
</template>

<script lang="ts" setup>
import {
  type BarSeriesOption,
  type CallbackDataParams,
  type ECharts,
  type EChartsOption,
  createChart,
} from '@/utils/echarts';
import { merge } from 'lodash-es';
import dayjs from 'dayjs';
import type { IMetricSummaryOutput } from '@/services/types/gateway/metrics';
import type { ISummarySearchParams } from '@/types/metrics';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import { getColorHue } from '@/utils/chart';

type ISummarySeriesItem = IMetricSummaryOutput['series'][number];

interface IProps {
  instanceId?: string
  chartData?: Partial<IMetricSummaryOutput>
  title?: string
}

const {
  instanceId = '',
  chartData = {},
  title = '响应耗时',
} = defineProps<IProps>();

const emit = defineEmits<{
  'clear-params': [void]
  'report-init': [void]
}>();

const { t } = useI18n();

const myChart = shallowRef<ECharts | null>(null);
// const chartLegend = ref<ChartLegend>({});
const searchParams = ref<ISummarySearchParams>();
const isEmpty = ref<boolean>(false);
const tableEmptyConf = ref<{
  emptyType: 'error' | 'empty' | 'search-empty' | 'searchEmpty' | undefined
  isAbnormal: boolean
}>({
  emptyType: undefined,
  isAbnormal: false,
});

onMounted(() => {
  const chartDom = document.getElementById(instanceId);
  myChart.value = createChart(chartDom as HTMLDivElement);

  window.addEventListener('resize', chartResize);
});

onBeforeUnmount(() => {
  window.removeEventListener('resize', chartResize);
});

watch(
  () => chartData,
  (data) => {
    if (!data?.series?.[0]?.datapoints?.length) {
      isEmpty.value = true;
      updateTableEmptyConfig();
    }
    else {
      isEmpty.value = false;
      renderChart();
    }
  },
  { deep: true },
);

const handleClearFilterKey = () => {
  emit('clear-params');
};

const handleInit = () => {
  emit('report-init');
};

const updateTableEmptyConfig = () => {
  const list = Object.values(searchParams.value ?? {}).filter(item => !!item);
  if (list.length > 0) {
    tableEmptyConf.value.emptyType = 'searchEmpty';
    return;
  }
  if (searchParams.value?.stage_id) {
    tableEmptyConf.value.emptyType = 'empty';
    return;
  }
  tableEmptyConf.value.emptyType = undefined;
};

const chartResize = () => {
  nextTick(() => {
    myChart.value?.resize();
  });
};

const getChartOption = (): EChartsOption => {
  const baseBarSeries: BarSeriesOption = {
    data: [],
    type: 'bar',
  };

  const baseOption: EChartsOption = {
    // 设置距离右侧的间距
    grid: { right: '8%' },
    xAxis: {
      type: 'time',
      boundaryGap: [0, 0],
      axisLabel: { // 坐标轴刻度标签的相关设置
        color: '#666666',
        fontSize: 12,
        padding: [0, 5, 0, 0],
      },
      axisLine: { // 坐标轴轴线相关设置
        lineStyle: { color: '#DCDEE5' },
      },
      axisTick: { // 坐标轴刻度相关设置。
        show: false,
      },
      splitLine: { // 坐标轴在 grid 区域中的分隔线
        show: false,
      },
    },
    yAxis: {
      type: 'value',
      axisLabel: { // 坐标轴刻度标签的相关设置
        color: '#666666',
        fontSize: 12,
        padding: [0, 5, 0, 0],
        formatter: function (value: number | string) {
          const num = Number.parseInt(String(value), 10);
          if (isNaN(num)) {
            return String(value);
          }

          if (num < 10000) {
            return num.toString();
          }
          else if (num < 100000000) {
            return (num / 10000).toFixed(1) + t('万');
          }
          else {
            return (num / 100000000).toFixed(1) + t('亿');
          }
        },
      },
      splitLine: { // 坐标轴在 grid 区域中的分隔线
        lineStyle: {
          color: '#e9edf0',
          type: 'dashed',
        },
      },
      axisLine: { // 坐标轴轴线相关设置
        show: false,
      },
      axisTick: { // 坐标轴刻度相关设置
        show: false,
      },
    },
    series: [baseBarSeries],
    legend: { show: false },
  };

  const seriesList: BarSeriesOption[] = [];
  const tooltipOption: NonNullable<EChartsOption['tooltip']> = {};
  const chartOption: Record<string, unknown> = {
    xAxis: {},
    yAxis: {},
    series: seriesList,
    tooltip: tooltipOption,
    legend: {},
    grid: {},
  };

  let moreOption: {
    xAxis: {
      minInterval?: number
      axisLabel: {
        formatter?: (value: number) => string
        rotate?: number
      }
    }
  } = { xAxis: { axisLabel: {} } };

  chartData?.series?.forEach((item: ISummarySeriesItem) => {
    let datapoints = item.datapoints || [];
    datapoints = datapoints.filter(value => !isNaN(Math.round(value[0])));
    seriesList.push(merge({}, baseBarSeries, {
      name: (item.target?.split('=')[1])?.replace(/"/g, ''),
      data: datapoints.map(point => ([
        point[1],
        point[0],
      ])),
    }));
    moreOption = getChartMoreOption();
    const dataLength = datapoints?.length || 0;
    if (dataLength <= 10) {
      moreOption.xAxis.axisLabel.rotate = 0;
    }
    else {
      moreOption.xAxis.axisLabel.rotate = 20;
    }
  });
  // 设置图表颜色
  chartOption.color = generateChartColor(chartData?.series ?? []);

  // tooltip
  tooltipOption.formatter = (params: CallbackDataParams | CallbackDataParams[]) => {
    const item = Array.isArray(params) ? params[0] : params;
    const dataPoint = Array.isArray(item.data) ? item.data : [];
    const dateVal = dataPoint[0] as number | string | undefined;
    const countVal = dataPoint[1];
    return `<div>
  <p>${dayjs(dateVal).format('YYYY-MM-DD')}</p>
  <p><span class="tooltip-icon">${item.marker ?? ''}${t(title)}: </span><span>${countVal !== null && countVal !== undefined ? Number(countVal).toLocaleString() : '0'} ${t('次')}</span></p>
  </div>`;
  };
  return merge(baseOption, chartOption, moreOption);
};

/**
 * 横轴配置：报表数据是按日、周、月汇总的桶（time_period 为日期文本），横轴只展示日期，
 * 刻度间隔交给 ECharts 按宽度计算，最小间隔一天。
 * 原实现对日期文本取 Math.round 得到 NaN，固定落入“大于 1 年”分支，刻度间隔被强制为约 3 个月
 */
const getChartMoreOption = (): {
  xAxis: {
    minInterval: number
    axisLabel: {
      formatter: (value: number) => string
      rotate?: number
    }
  }
} => ({
  xAxis: {
    minInterval: 24 * 60 * 60 * 1000,
    axisLabel: { formatter: (value: number) => dayjs(value).format('YYYY-MM-DD') },
  },
});

const generateChartColor = (chartData: ISummarySeriesItem[]) => {
  let baseColor = ['#3A84FF', '#5AD8A6', '#5D7092', '#F6BD16', '#FF5656', '#6DC8EC', '#FFB43D', '#4BC7AD', '#FF7756', '#B5E0AB'];
  let angle = 30;
  if (instanceId.indexOf('failed_') !== -1) {
    baseColor = ['#FF5656', '#5AD8A6'];
    angle = 10;
  }
  const colors: string[] = [];
  const interval = Math.ceil(chartData.length / baseColor.length);

  baseColor.forEach((color) => {
    let i = 0;
    while (i < interval) {
      const co = getColorHue(color, i * angle);
      colors.push(co);
      i += 1;
    }
  });

  const finalColors = colors.reduce<string[]>((a, b) => a.concat(b), []);
  return finalColors;
};

const renderChart = () => {
  nextTick(() => {
    const option = getChartOption();
    myChart.value?.setOption(option, { notMerge: true });
    chartResize();
    // generateChartLegend();
  });
};

const syncParams = (params: ISummarySearchParams) => {
  searchParams.value = params;
};

defineExpose({ syncParams });
</script>

<style lang="scss" scoped>
@use "sass:color";

.chart-wrapper {
  position: relative;
  padding-top: 12px;

  .chart-title {
    margin-left: 24px;
    font-size: 14px;
    line-height: 22px;
    color: #313238;
  }

  .line-chart {
    height: 360px;
  }

  .chart-legend {
    display: flex;
    flex-wrap: wrap;
    height: 70px;
    max-height: 110px;
    margin: 0 40px;
    overflow-y: auto;

    .legend-item {
      display: flex;
      flex: none;
      align-items: center;
      margin-right: 12px;
      font-size: 12px;
      line-height: 22px;
      color: #777;
      white-space: nowrap;
      cursor: pointer;

      &:hover,
      &.selected {
        color: #333;
      }

      &.unselected {
        color: #ccc;
      }
    }

    .legend-icon {
      flex: none;
      width: 16px;
      height: 4px;
      margin-right: 3px;
      background: #999;
      border-radius: 2px;
    }
  }

  .side-legend {
    position: absolute;
    top: 10px;
    right: -34px;
    flex-direction: column;
    height: 220px;
    max-height: 242px;
  }

  .custom-scroll-bar {
    &::-webkit-scrollbar {
      width: 4px;
      background-color: color.scale(#C4C6CC, $lightness: 80%);
    }

    &::-webkit-scrollbar-thumb {
      height: 5px;
      background-color: #c4c6cc;
      border-radius: 2px;
    }

    &::-webkit-scrollbar-track {
      background: transparent;
    }
  }
}

:deep(.tooltip-icon) {
  margin-right: 6px;

  span {
    width: 16px !important;
    height: 4px !important;
    vertical-align: middle;
    border-radius: 2px !important;
  }
}

.ap-nodata {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, 100px);

  &.basic-height {
    height: 286px;
  }
}
</style>
