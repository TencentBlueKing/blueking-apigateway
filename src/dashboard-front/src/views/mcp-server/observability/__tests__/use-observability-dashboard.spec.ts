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

import { mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent } from 'vue';
import { queryMcpMetricsInstant, queryMcpMetricsRange } from '@/services/source/gateway/mcp-server/metrics';
import { useGateway } from '@/stores/useGateway';
import { type IObservabilityDashboard, provideObservabilityDashboard } from '../use-observability-dashboard';

vi.mock('@/services/source/gateway/mcp-server/metrics', () => ({
  queryMcpMetricsInstant: vi.fn(),
  queryMcpMetricsRange: vi.fn(),
}));

type RangeResult = Awaited<ReturnType<typeof queryMcpMetricsRange>>;
type InstantResult = Awaited<ReturnType<typeof queryMcpMetricsInstant>>;

interface IDeferred<T> {
  promise: Promise<T>
  resolve: (value: T) => void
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
  const promise = new Promise<T>((resolve) => {
    resolveFn = resolve;
  });
  return {
    promise,
    resolve: (value: T) => resolveFn(value),
  };
};

// 手工控制每个请求的返回时机，用于模拟乱序返回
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

const mountDashboard = (): IObservabilityDashboard => {
  const pinia = createPinia();
  setActivePinia(pinia);
  useGateway().apigwId = 1;

  const holder: { dashboard?: IObservabilityDashboard } = {};
  const Harness = defineComponent({
    setup() {
      holder.dashboard = provideObservabilityDashboard();
      return () => null;
    },
  });
  mount(Harness, { global: { plugins: [pinia] } });

  if (!holder.dashboard) throw new Error('仪表盘状态未初始化');
  return holder.dashboard;
};

describe('views/mcp-server/observability/use-observability-dashboard', () => {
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

  it('乱序返回时只有最新一轮能写入走势图、统计值与加载状态', async () => {
    const dashboard = mountDashboard();

    // 第一轮：筛选变化前的查询
    const roundA = dashboard.fetchInitData();
    const rangeCallsOfA = rangeCalls.slice();
    const instantCallsOfA = instantCalls.slice();
    expect(rangeCallsOfA).toHaveLength(11);
    expect(instantCallsOfA).toHaveLength(2);
    expect(dashboard.isRoundInFlight.value).toBe(true);

    // 第二轮：筛选变化后启动的新一轮
    const roundB = dashboard.fetchInitData();
    const rangeCallsOfB = rangeCalls.slice(rangeCallsOfA.length);
    const instantCallsOfB = instantCalls.slice(instantCallsOfA.length);

    // 新一轮先返回
    resolveRangeRound(rangeCallsOfB, 'round-b');
    resolveInstantRound(instantCallsOfB, 'round-b');
    await expect(roundB).resolves.toBe(true);

    // 旧轮次随后返回，不得覆盖任何状态
    resolveRangeRound(rangeCallsOfA, 'round-a');
    resolveInstantRound(instantCallsOfA, 'round-a');
    await expect(roundA).resolves.toBe(false);

    expect(dashboard.chartData.value.requests?.series?.[0]?.alias).toBe('round-b-requests');
    expect(dashboard.chartData.value.response_time_99th?.series?.[0]?.alias).toBe('round-b-response_time_99th');
    expect(dashboard.statistics.value.requests_total?.instant).toBe('round-b-instant');
    expect(dashboard.statistics.value.health_rate?.instant).toBe('round-b-instant');
    expect(Object.values(dashboard.chartLoading.value).some(Boolean)).toBe(false);
    expect(dashboard.isRoundInFlight.value).toBe(false);
  });

  it('只对外暴露整轮请求入口，不暴露需要内部令牌的单指标请求函数', () => {
    const dashboard = mountDashboard();

    expect(typeof dashboard.fetchInitData).toBe('function');
    // 单指标请求依赖内部轮次令牌，外部传入任意 token 会被静默丢弃，故不对外暴露
    expect('fetchPageMetricsData' in dashboard).toBe(false);
    expect('fetchInstantMetricsData' in dashboard).toBe(false);
    expect('fetchSingleMetricsData' in dashboard).toBe(false);
  });

  it('重置/离开页面后在途轮次返回也不再写入，并复位在途标记', async () => {
    const dashboard = mountDashboard();

    const round = dashboard.fetchInitData();
    const rangeCallsOfRound = rangeCalls.slice();
    const instantCallsOfRound = instantCalls.slice();

    dashboard.resetDashboard();
    expect(dashboard.interval.value).toBe('off');
    expect(dashboard.isRoundInFlight.value).toBe(false);

    resolveRangeRound(rangeCallsOfRound, 'round-stale');
    resolveInstantRound(instantCallsOfRound, 'round-stale');
    await expect(round).resolves.toBe(false);

    expect(dashboard.chartData.value).toEqual({});
    expect(dashboard.statistics.value).toEqual({});
    expect(Object.values(dashboard.chartLoading.value).some(Boolean)).toBe(false);
  });
});
