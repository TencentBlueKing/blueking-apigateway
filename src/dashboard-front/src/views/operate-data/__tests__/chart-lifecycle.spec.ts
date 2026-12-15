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

/* eslint-disable vue/one-component-per-file -- 多个子组件替身共用同一组接口模拟。 */
import { flushPromises, mount, shallowMount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { nextTick } from 'vue';

interface IFakeChart {
  setOption: ReturnType<typeof vi.fn>
  resize: ReturnType<typeof vi.fn>
  dispatchAction: ReturnType<typeof vi.fn>
  getOption: ReturnType<typeof vi.fn>
  on: ReturnType<typeof vi.fn>
  off: ReturnType<typeof vi.fn>
  dispose: ReturnType<typeof vi.fn>
}

interface IChartSession {
  getDom: () => HTMLElement | null
  render: () => Promise<void>
  unmount: () => void
}

interface ILifecycleHooks {
  beforeFirstUnmount?: (chart: IFakeChart) => void
  afterFirstUnmount?: (chart: IFakeChart) => void
}

const {
  createChartMock,
  getInstanceByDomMock,
  chartRegistry,
} = vi.hoisted(() => {
  const charts = new Map<HTMLElement, IFakeChart>();
  const createChart = vi.fn((dom?: HTMLElement | null): IFakeChart => {
    const chart: IFakeChart = {
      setOption: vi.fn(),
      resize: vi.fn(),
      dispatchAction: vi.fn(),
      getOption: vi.fn(() => ({
        series: [{ name: 'api1' }],
        color: ['#3A84FF'],
      })),
      on: vi.fn(),
      off: vi.fn(),
      dispose: vi.fn(),
    };
    chart.dispose.mockImplementation(() => {
      if (dom) {
        charts.delete(dom);
      }
    });
    if (dom) {
      charts.set(dom, chart);
    }
    return chart;
  });
  const getInstanceByDom = vi.fn((dom?: HTMLElement | null) => (dom ? charts.get(dom) : undefined));
  return {
    createChartMock: createChart,
    getInstanceByDomMock: getInstanceByDom,
    chartRegistry: charts,
  };
});

vi.mock('@/utils/echarts', () => ({
  createChart: createChartMock,
  getInstanceByDom: getInstanceByDomMock,
}));

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>();
  return {
    ...actual,
    useRouter: () => ({
      push: vi.fn(),
      replace: vi.fn(),
    }),
  };
});

vi.mock('vue-i18n', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-i18n')>();
  return {
    ...actual,
    useI18n: () => ({ t: (key: string) => key }),
  };
});

vi.mock('@/services/source/gateway/access-log', () => ({
  exportAccessLogs: vi.fn(),
  getAccessLogList: vi.fn(),
  getAccessLogTimechart: vi.fn(),
}));
vi.mock('@/services/source/gateway/resource', () => ({ getResourceList: vi.fn() }));
vi.mock('@/services/source/gateway/stage', () => ({ getStageList: vi.fn() }));
vi.mock('@/services/source/gateway/backend', () => ({ getBackendServiceList: vi.fn() }));
vi.mock('@/stores/useGateway', () => ({
  useGateway: () => ({
    apigwId: 1,
    isAIGateway: false,
  }),
}));
vi.mock('@/stores/useFeatureFlag', () => ({ useFeatureFlag: () => ({ isAIEnabled: false }) }));

vi.mock('@/views/operate-data/access-log/components/QueryUsagePopover.vue', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      name: 'QueryUsagePopover',
      setup: () => () => h('div'),
    }),
  };
});
vi.mock('@/views/operate-data/access-log/components/SearchInput.vue', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      name: 'SearchInput',
      setup: () => () => h('div'),
    }),
  };
});
vi.mock('@/views/operate-data/dashboard/components/ResourceSearcher.vue', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      name: 'ResourceSearcher',
      setup: () => () => h('div'),
    }),
  };
});
vi.mock('@/components/base/ag-icon/Index.vue', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      name: 'AgIcon',
      setup: () => () => h('i'),
    }),
  };
});
vi.mock('@/components/ai/ai-blueking-button/Index.vue', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      name: 'AiBluekingButton',
      setup: () => () => h('div'),
    }),
  };
});
vi.mock('@/components/ai/ai-chat-slider/Index.vue', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      name: 'AiChatSlider',
      setup: () => () => h('div'),
    }),
  };
});
vi.mock('@/components/base/ag-table-empty/Index.vue', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      name: 'AgTableEmpty',
      setup: () => () => h('div'),
    }),
  };
});
vi.mock('@/components/base/ag-table', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      name: 'AgTable',

      setup: (_, { expose }) => {
        expose({
          fetchData: vi.fn(),
          getPagination: () => ({
            current: 1,
            limit: 20,
          }),
        });
        return () => h('div');
      },
    }),
  };
});

import type { IMetricSummaryOutput } from '@/services/types/gateway/metrics';
import type { IChartSeries } from '@/types/metrics';
import { getAccessLogList, getAccessLogTimechart } from '@/services/source/gateway/access-log';
import { getResourceList } from '@/services/source/gateway/resource';
import { getStageList } from '@/services/source/gateway/stage';
import { getBackendServiceList } from '@/services/source/gateway/backend';
import AccessLog from '@/views/operate-data/access-log/Index.vue';
import DashboardLineChart from '@/views/operate-data/dashboard/components/LineChart.vue';
import ReportChart from '@/views/operate-data/report/components/Chart.vue';

const requireChartInstance = (dom: HTMLElement | null) => {
  if (!dom) {
    throw new Error('chart container not found');
  }
  const chart = getInstanceByDomMock(dom);
  if (!chart) {
    throw new Error('chart instance not found');
  }
  return chart;
};

const dispatchWindowResize = async () => {
  window.dispatchEvent(new Event('resize'));
  await flushPromises();
  await nextTick();
};

/**
 * 验证某个图表入口的完整生命周期：
 * 首次进入绘图并响应 resize -> 卸载销毁实例、移除 resize 监听且原容器取不到实例
 * -> 再次进入创建新实例并可继续绘图与响应 resize
 */
const verifyChartLifecycle = async (
  openChart: (host: HTMLElement) => Promise<IChartSession>,
  hooks: ILifecycleHooks = {},
) => {
  const host = document.createElement('div');
  document.body.appendChild(host);
  const addEventListenerSpy = vi.spyOn(window, 'addEventListener');
  const removeEventListenerSpy = vi.spyOn(window, 'removeEventListener');

  try {
    const first = await openChart(host);
    expect(createChartMock).toHaveBeenCalledTimes(1);

    const firstDom = first.getDom();
    const firstChart = requireChartInstance(firstDom);
    const resizeAddCalls = addEventListenerSpy.mock.calls.filter(([type]) => type === 'resize');
    expect(resizeAddCalls).toHaveLength(1);
    const resizeHandler = resizeAddCalls[0][1];

    await first.render();
    expect(firstChart.setOption).toHaveBeenCalled();

    firstChart.resize.mockClear();
    await dispatchWindowResize();
    expect(firstChart.resize).toHaveBeenCalledTimes(1);

    hooks.beforeFirstUnmount?.(firstChart);
    first.unmount();
    expect(firstChart.dispose).toHaveBeenCalledTimes(1);
    expect(getInstanceByDomMock(firstDom)).toBeUndefined();
    expect(
      removeEventListenerSpy.mock.calls.some(([type, handler]) => type === 'resize' && handler === resizeHandler),
    ).toBe(true);
    hooks.afterFirstUnmount?.(firstChart);

    // 卸载后窗口尺寸变化不应再触发已销毁实例
    firstChart.resize.mockClear();
    firstChart.setOption.mockClear();
    await dispatchWindowResize();
    expect(firstChart.resize).not.toHaveBeenCalled();
    expect(firstChart.setOption).not.toHaveBeenCalled();

    // 重新进入：创建新实例，原容器只取得到新实例
    const second = await openChart(host);
    expect(createChartMock).toHaveBeenCalledTimes(2);

    const secondDom = second.getDom();
    expect(secondDom).not.toBeNull();
    expect(secondDom).not.toBe(firstDom);
    expect(getInstanceByDomMock(firstDom)).toBeUndefined();
    const secondChart = requireChartInstance(secondDom);
    expect(secondChart).not.toBe(firstChart);

    await second.render();
    expect(secondChart.setOption).toHaveBeenCalled();

    secondChart.resize.mockClear();
    await dispatchWindowResize();
    expect(secondChart.resize).toHaveBeenCalledTimes(1);
    expect(firstChart.resize).not.toHaveBeenCalled();

    second.unmount();
    expect(secondChart.dispose).toHaveBeenCalledTimes(1);
    expect(getInstanceByDomMock(secondDom)).toBeUndefined();
  }
  finally {
    addEventListenerSpy.mockRestore();
    removeEventListenerSpy.mockRestore();
    host.remove();
  }
};

describe('operate-data 图表卸载释放 ECharts 实例', () => {
  beforeEach(() => {
    chartRegistry.clear();
    createChartMock.mockClear();
    getInstanceByDomMock.mockClear();

    vi.mocked(getStageList).mockResolvedValue([]);
    vi.mocked(getBackendServiceList).mockResolvedValue({
      count: 0,
      results: [],
    });
    vi.mocked(getResourceList).mockResolvedValue({
      count: 0,
      results: [],
    });
    vi.mocked(getAccessLogList).mockResolvedValue({
      count: 0,
      results: [],
      fields: [],
      has_next: false,
      has_previous: false,
    });
    vi.mocked(getAccessLogTimechart).mockResolvedValue({
      series: [1, 3],
      timeline: [1700000000, 1700000060],
    });
  });

  afterEach(() => {
    document.body.innerHTML = '';
  });

  it('运营仪表盘 LineChart：卸载销毁实例并移除 resize 监听，重新进入可再次绘图', async () => {
    const chartData: IChartSeries = {
      series: [
        {
          alias: '',
          metric_field: 'requests',
          unit: '',
          dimensions: {},
          target: 'resource_name="api1"',
          datapoints: [[12, 1700000000000], [15, 1700000060000]],
        },
      ],
    };

    await verifyChartLifecycle(async (host) => {
      const instanceId = 'test-dashboard-line-chart';
      const wrapper = shallowMount(DashboardLineChart, {
        props: {
          instanceId,
          title: '请求数',
          chartData: {},
        },
        attachTo: host,
      });
      await nextTick();

      return {
        getDom: () => document.getElementById(instanceId),
        render: async () => {
          await wrapper.setProps({ chartData });
          await flushPromises();
        },
        unmount: () => wrapper.unmount(),
      };
    });
  });

  it('统计报表 Chart：卸载销毁实例并移除 resize 监听，重新进入可再次绘图', async () => {
    const chartData: Partial<IMetricSummaryOutput> = {
      series: [
        {
          target: 'resource_name="api1"',
          datapoints: [[12, '1700000000000'], [15, '1700086400000']],
        },
      ],
    };

    await verifyChartLifecycle(async (host) => {
      const instanceId = 'test-report-chart';
      const wrapper = shallowMount(ReportChart, {
        props: {
          instanceId,
          title: '请求数',
          chartData: {},
        },
        attachTo: host,
      });
      await nextTick();

      return {
        getDom: () => document.getElementById(instanceId),
        render: async () => {
          await wrapper.setProps({ chartData });
          await flushPromises();
        },
        unmount: () => wrapper.unmount(),
      };
    });
  });

  it('访问日志页面：卸载销毁实例、移除 resize 与 datazoom 监听，重新进入可再次绘图', async () => {
    const openAccessLogChart = async (host: HTMLElement): Promise<IChartSession> => {
      const wrapper = mount(AccessLog, {
        attachTo: host,
        global: {
          directives: {
            'bk-xss-html': {},
            'bk-tooltips': {},
          },
          stubs: {
            BkAlert: true,
            BkButton: { template: '<button type="button"><slot /></button>' },
            BkCollapse: { template: '<div><slot /></div>' },
            BkCollapsePanel: { template: '<div><slot name="header" /><slot name="content" /><slot /></div>' },
            BkDatePicker: true,
            DatePicker: true,
            BkForm: { template: '<form><slot /></form>' },
            BkFormItem: { template: '<div><slot /><slot name="label" /></div>' },
            BkLoading: { template: '<div><slot /></div>' },
            BkOption: { template: '<div />' },
            BkOptionGroup: { template: '<div><slot /></div>' },
            BkSelect: { template: '<div><slot /></div>' },
            BkTag: { template: '<span><slot /></span>' },
          },
        },
      });
      await flushPromises();
      await nextTick();
      await flushPromises();

      return {
        getDom: () => wrapper.find('.chart-container .w-full.h-160px').element as HTMLElement | null,
        render: async () => {
          await flushPromises();
          await nextTick();
          await flushPromises();
        },
        unmount: () => wrapper.unmount(),
      };
    };

    let dataZoomHandler: unknown;
    await verifyChartLifecycle(openAccessLogChart, {
      beforeFirstUnmount: (chart) => {
        const onCalls = chart.on.mock.calls.filter(([eventName]) => eventName === 'datazoom');
        expect(onCalls).toHaveLength(1);
        dataZoomHandler = onCalls[0][1];
      },
      afterFirstUnmount: (chart) => {
        const offCalls = chart.off.mock.calls.filter(([eventName]) => eventName === 'datazoom');
        expect(offCalls).toHaveLength(1);
        expect(offCalls[0][1]).toBe(dataZoomHandler);
      },
    });
  });
});
