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

import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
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
      emits: ['update:searchParams', 'request'],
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

// 手工控制每个请求的返回时机，用于模拟旧轮先完成、旧轮失败等在途场景
let rangeCalls: IRangeCall[] = [];
let instantCalls: IInstantCall[] = [];

const resolveRangeRound = (calls: IRangeCall[], tag: string) => {
  calls.forEach(({ metrics, deferred }) => {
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
};

const resolveInstantRound = (calls: IInstantCall[], tag: string) => {
  calls.forEach(({ deferred }) => {
    deferred.resolve({ instant: `${tag}-instant` });
  });
};

const rejectRound = (ranges: IRangeCall[], instants: IInstantCall[]) => {
  ranges.forEach(({ deferred }) => deferred.reject(new Error('range failed')));
  instants.forEach(({ deferred }) => deferred.reject(new Error('instant failed')));
};

const mountDashboard = () => {
  const pinia = createPinia();
  setActivePinia(pinia);
  useGateway().apigwId = 1;

  // 在 Host 的 setup 内创建状态并捕获，避免测试里再调用一次 provide
  let dashboard!: IObservabilityDashboard;
  const Host = defineComponent({
    setup() {
      dashboard = provideObservabilityDashboard();
      return () => h(ObservabilityDashboard);
    },
  });
  const wrapper = mount(Host, { global: { plugins: [pinia] } });

  if (!dashboard) throw new Error('仪表盘状态未初始化');
  return {
    wrapper,
    dashboard,
  };
};

const allLoading = (dashboard: IObservabilityDashboard) => Object.values(dashboard.chartLoading.value);

enableAutoUnmount(afterEach);

describe('views/mcp-server/components/observability-dashboard', () => {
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
    vi.useRealTimers();
  });

  it('旧轮次先完成时保留新一轮的加载态与在途标记，且不触发图表同步', async () => {
    const { wrapper, dashboard } = mountDashboard();

    // 挂载时发起第一轮 A
    const rangeCallsOfA = rangeCalls.slice();
    const instantCallsOfA = instantCalls.slice();
    expect(rangeCallsOfA).toHaveLength(11);
    expect(instantCallsOfA).toHaveLength(2);
    expect(dashboard.isRoundInFlight.value).toBe(true);
    expect(allLoading(dashboard).every(Boolean)).toBe(true);

    // 第二轮 B：A 仍在途
    await wrapper.get('[data-test="request-refresh"]').trigger('click');
    const rangeCallsOfB = rangeCalls.slice(rangeCallsOfA.length);
    const instantCallsOfB = instantCalls.slice(instantCallsOfA.length);
    expect(rangeCallsOfB).toHaveLength(11);
    expect(instantCallsOfB).toHaveLength(2);

    // 旧轮 A 先完成：不得熄灭新一轮 loading、不得复位在途标记、不得同步图表参数
    resolveRangeRound(rangeCallsOfA, 'round-a');
    resolveInstantRound(instantCallsOfA, 'round-a');
    await flushPromises();

    expect(dashboard.isRoundInFlight.value).toBe(true);
    expect(allLoading(dashboard).every(Boolean)).toBe(true);
    expect(childMocks.syncParamsToCharts).not.toHaveBeenCalled();

    // 新一轮 B 完成后才统一收尾并同步图表
    resolveRangeRound(rangeCallsOfB, 'round-b');
    resolveInstantRound(instantCallsOfB, 'round-b');
    await flushPromises();

    expect(dashboard.isRoundInFlight.value).toBe(false);
    expect(allLoading(dashboard).some(Boolean)).toBe(false);
    expect(dashboard.chartData.value.requests?.series?.[0]?.alias).toBe('round-b-requests');
    expect(childMocks.syncParamsToCharts).toHaveBeenCalledTimes(1);
  });

  it('旧轮次的错误不上报 console.error，最新轮次失败仍会上报并正常收尾', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const { wrapper, dashboard } = mountDashboard();
    const rangeCallsOfA = rangeCalls.slice();
    const instantCallsOfA = instantCalls.slice();

    await wrapper.get('[data-test="request-refresh"]').trigger('click');
    const rangeCallsOfB = rangeCalls.slice(rangeCallsOfA.length);
    const instantCallsOfB = instantCalls.slice(instantCallsOfA.length);

    // 旧轮 A 全部失败：错误已被新一轮取代，不上报
    rejectRound(rangeCallsOfA, instantCallsOfA);
    await flushPromises();

    expect(errorSpy).not.toHaveBeenCalled();
    expect(dashboard.isRoundInFlight.value).toBe(true);
    expect(allLoading(dashboard).every(Boolean)).toBe(true);

    // 最新轮 B 失败：需要上报错误，并结束加载态与在途标记
    rejectRound(rangeCallsOfB, instantCallsOfB);
    await flushPromises();

    expect(errorSpy).toHaveBeenCalled();
    expect(dashboard.isRoundInFlight.value).toBe(false);
    expect(allLoading(dashboard).some(Boolean)).toBe(false);
    expect(childMocks.syncParamsToCharts).toHaveBeenCalledTimes(1);
  });

  it('定时刷新在轮次未完成时跳过调度，轮次结束后下一拍可再次发起', async () => {
    // 只伪造定时器，保留 Promise/微任务与 flushPromises 的正常行为
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    const { wrapper, dashboard } = mountDashboard();
    const rangeCallsOfA = rangeCalls.slice();
    const instantCallsOfA = instantCalls.slice();
    expect(rangeCallsOfA).toHaveLength(11);

    dashboard.handleRefreshTimeChange('10s');
    await nextTick();

    // 第一轮仍在途，到点跳过调度
    await vi.advanceTimersByTimeAsync(10_000);
    expect(rangeCalls).toHaveLength(11);

    resolveRangeRound(rangeCallsOfA, 'round-a');
    resolveInstantRound(instantCallsOfA, 'round-a');
    await flushPromises();
    expect(dashboard.isRoundInFlight.value).toBe(false);

    // 下一拍正常发起新一轮
    await vi.advanceTimersByTimeAsync(10_000);
    expect(rangeCalls).toHaveLength(22);

    // 卸载时在伪造定时器环境下清理定时器，再恢复真实定时器
    wrapper.unmount();
    vi.useRealTimers();
  });
});
