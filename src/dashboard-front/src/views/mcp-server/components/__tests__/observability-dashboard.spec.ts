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

import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent, h, nextTick } from 'vue';
import { queryMcpMetricsInstant, queryMcpMetricsRange } from '@/services/source/gateway/mcp-server/metrics';
import { useGateway } from '@/stores/useGateway';
import {
  type IObservabilityDashboard,
  provideObservabilityDashboard,
} from '@/views/mcp-server/observability/use-observability-dashboard';
import ObservabilityDashboard from '../ObservabilityDashboard.vue';

vi.mock('@/services/source/gateway/mcp-server/metrics', () => ({
  queryMcpMetricsInstant: vi.fn(),
  queryMcpMetricsRange: vi.fn(),
}));

// 子组件只暴露调度相关的回调，真实图表/表单组件依赖过重，这里用轻量替身
const childMocks = vi.hoisted(() => ({
  handleSearchTimeRange: vi.fn(() => true),
  handleClearFilter: vi.fn(),
  syncParamsToCharts: vi.fn(),
}));

vi.mock('@/views/mcp-server/components/ObservabilityBasicForm.vue', async () => {
  const { defineComponent: define, h: createElement } = await import('vue');
  return {
    default: define({
      name: 'ObservabilityBasicForm',
      props: ['searchParams', 'mode', 'apiGatewayId', 'chartLoading', 'chartData', 'statistics'],
      emits: ['update:searchParams', 'clear-filter'],
      setup(_props, { expose }) {
        expose({
          handleSearchTimeRange: () => childMocks.handleSearchTimeRange(),
          handleClearFilter: () => childMocks.handleClearFilter(),
        });
        return () => createElement('div', { 'data-test': 'query-form' });
      },
    }),
  };
});

vi.mock('@/views/mcp-server/components/DashboardQuestMonitor.vue', async () => {
  const { defineComponent: define, h: createElement } = await import('vue');
  return {
    default: define({
      name: 'DashboardQuestMonitor',
      props: ['searchParams', 'mode', 'apiGatewayId', 'chartLoading', 'chartData', 'statistics'],
      emits: ['request'],
      setup(_props, { emit, expose }) {
        expose({
          syncParamsToCharts: () => childMocks.syncParamsToCharts(),
        });
        return () => createElement('button', {
          'data-test': 'request-refresh',
          'onClick': () => emit('request'),
        });
      },
    }),
  };
});

type RangeResult = Awaited<ReturnType<typeof queryMcpMetricsRange>>;
type InstantResult = Awaited<ReturnType<typeof queryMcpMetricsInstant>>;

interface IDeferred<T> {
  promise: Promise<T>
  resolve: (value: T) => void
  reject: (reason?: unknown) => void
}

interface IRangeCall {
  metrics: string
  deferred: IDeferred<RangeResult>
}

interface IInstantCall {
  metrics: string
  deferred: IDeferred<InstantResult>
}

interface IRoundCalls {
  range: IRangeCall[]
  instant: IInstantCall[]
}

const createDeferred = <T>(): IDeferred<T> => {
  let resolveFn: (value: T) => void = () => undefined;
  let rejectFn: (reason?: unknown) => void = () => undefined;
  const promise = new Promise<T>((resolve, reject) => {
    resolveFn = resolve;
    rejectFn = reject;
  });
  return {
    promise,
    resolve: (value: T) => resolveFn(value),
    reject: (reason?: unknown) => rejectFn(reason),
  };
};

// 手工控制每个请求的返回时机，用于模拟乱序返回与失败
let rangeCalls: IRangeCall[] = [];
let instantCalls: IInstantCall[] = [];

const takeRound = (fromRange: number, fromInstant: number): IRoundCalls => ({
  range: rangeCalls.slice(fromRange),
  instant: instantCalls.slice(fromInstant),
});

const resolveRound = (round: IRoundCalls, tag: string) => {
  round.range.forEach(({ metrics, deferred }) => {
    deferred.resolve({
      metrics: [],
      series: [{
        alias: `${tag}-${metrics}`,
        datapoints: [],
        dimensions: {},
        metric_field: metrics,
        target: metrics,
        unit: '',
      }],
    });
  });
  round.instant.forEach(({ deferred }) => {
    deferred.resolve({ instant: `${tag}-instant` });
  });
};

const rejectRound = (round: IRoundCalls) => {
  round.range.forEach(({ deferred }) => deferred.reject(new Error('metrics range failed')));
  round.instant.forEach(({ deferred }) => deferred.reject(new Error('metrics instant failed')));
};

const allLoading = (dashboard: IObservabilityDashboard) =>
  Object.values(dashboard.chartLoading.value).some(Boolean);

const unmountCallbacks: Array<() => void> = [];

const mountDashboard = () => {
  const pinia = createPinia();
  setActivePinia(pinia);
  useGateway().apigwId = 1;

  const holder: { dashboard?: IObservabilityDashboard } = {};
  const Harness = defineComponent({
    setup() {
      holder.dashboard = provideObservabilityDashboard();
      return () => h(ObservabilityDashboard);
    },
  });
  const wrapper = mount(Harness, { global: { plugins: [pinia] } });

  if (!holder.dashboard) throw new Error('仪表盘状态未初始化');

  let unmounted = false;
  const unmount = () => {
    if (unmounted) return;
    unmounted = true;
    wrapper.unmount();
  };
  unmountCallbacks.push(unmount);

  return {
    wrapper,
    dashboard: holder.dashboard,
    unmount,
  };
};

describe('views/mcp-server/components/ObservabilityDashboard', () => {
  beforeEach(() => {
    rangeCalls = [];
    instantCalls = [];
    vi.clearAllMocks();

    vi.mocked(queryMcpMetricsRange).mockImplementation((_gatewayId, params) => {
      const deferred = createDeferred<RangeResult>();
      rangeCalls.push({
        metrics: params.metrics,
        deferred,
      });
      return deferred.promise;
    });
    vi.mocked(queryMcpMetricsInstant).mockImplementation((_gatewayId, params) => {
      const deferred = createDeferred<InstantResult>();
      instantCalls.push({
        metrics: params.metrics,
        deferred,
      });
      return deferred.promise;
    });
  });

  afterEach(() => {
    unmountCallbacks.splice(0).forEach((unmount) => {
      unmount();
    });
    vi.useRealTimers();
  });

  it('旧轮先完成时保留新轮的加载态与在途标记，新轮完成后才同步图表参数', async () => {
    const { wrapper, dashboard } = mountDashboard();
    // onMounted 的首轮查询 A
    const roundA = takeRound(0, 0);
    expect(roundA.range).toHaveLength(11);
    expect(roundA.instant).toHaveLength(2);

    // 手动查询发起新一轮 B
    await wrapper.get('[data-test="request-refresh"]').trigger('click');
    const roundB = takeRound(roundA.range.length, roundA.instant.length);
    expect(roundB.range).toHaveLength(11);
    expect(roundB.instant).toHaveLength(2);

    // 旧轮 A 先完成：不得熄灭新轮 loading、不得写入旧数据、不得提前同步图表
    resolveRound(roundA, 'round-a');
    await flushPromises();

    expect(dashboard.isRoundInFlight.value).toBe(true);
    expect(allLoading(dashboard)).toBe(true);
    expect(dashboard.chartData.value.requests).toBeUndefined();
    expect(dashboard.statistics.value.requests_total).toBeUndefined();
    expect(childMocks.syncParamsToCharts).not.toHaveBeenCalled();

    // 新轮 B 完成后统一收尾并同步图表
    resolveRound(roundB, 'round-b');
    await flushPromises();

    expect(dashboard.isRoundInFlight.value).toBe(false);
    expect(allLoading(dashboard)).toBe(false);
    expect(dashboard.chartData.value.requests?.series?.[0]?.alias).toBe('round-b-requests');
    expect(dashboard.statistics.value.requests_total?.instant).toBe('round-b-instant');
    expect(childMocks.syncParamsToCharts).toHaveBeenCalledTimes(1);
  });

  it('旧轮次的错误不上报 console.error，最新轮次失败仍会上报并正常收尾', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const { wrapper, dashboard } = mountDashboard();
    const roundA = takeRound(0, 0);

    await wrapper.get('[data-test="request-refresh"]').trigger('click');
    const roundB = takeRound(roundA.range.length, roundA.instant.length);

    // 旧轮 A 全部失败：错误已被新一轮取代，不上报
    rejectRound(roundA);
    await flushPromises();

    expect(errorSpy).not.toHaveBeenCalled();
    expect(dashboard.isRoundInFlight.value).toBe(true);
    expect(allLoading(dashboard)).toBe(true);
    expect(childMocks.syncParamsToCharts).not.toHaveBeenCalled();

    // 最新轮 B 失败：需要上报错误，并结束加载态与在途标记
    rejectRound(roundB);
    await flushPromises();

    expect(errorSpy).toHaveBeenCalled();
    expect(dashboard.isRoundInFlight.value).toBe(false);
    expect(allLoading(dashboard)).toBe(false);
    expect(childMocks.syncParamsToCharts).toHaveBeenCalledTimes(1);

    errorSpy.mockRestore();
  });

  it('定时刷新在轮次未完成时跳过调度，轮次结束后下一拍可再次发起', async () => {
    // 只伪造定时器，保留 Promise/微任务与 flushPromises 的正常行为
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    const { dashboard, unmount } = mountDashboard();
    const roundA = takeRound(0, 0);
    expect(roundA.range).toHaveLength(11);

    dashboard.handleRefreshTimeChange('10s');
    await nextTick();

    // 第一轮仍在途，连续到点均跳过调度
    await vi.advanceTimersByTimeAsync(10_000);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(rangeCalls).toHaveLength(11);
    expect(dashboard.isRoundInFlight.value).toBe(true);
    expect(childMocks.syncParamsToCharts).not.toHaveBeenCalled();

    resolveRound(roundA, 'round-a');
    await flushPromises();
    expect(dashboard.isRoundInFlight.value).toBe(false);

    // 下一拍正常发起新一轮
    await vi.advanceTimersByTimeAsync(10_000);
    expect(rangeCalls).toHaveLength(22);

    // 卸载时在伪造定时器环境下清理定时器，再恢复真实定时器
    unmount();
    vi.useRealTimers();
  });
});
