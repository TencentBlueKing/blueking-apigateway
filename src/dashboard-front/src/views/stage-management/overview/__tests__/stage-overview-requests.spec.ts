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

/// <reference lib="es2024.promise" />

import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { reactive } from 'vue';
import i18n from '@/locales';
import { getGatewayDetail } from '@/services/source/gateway/gateway';
import { queryMetricsInstant, queryMetricsRange } from '@/services/source/gateway/metrics';
import { getProgrammableStageDetail } from '@/services/source/gateway/programmable';
import { getStageDetail, getStageList } from '@/services/source/gateway/stage';
import type { IProgrammableStageDeployOutput } from '@/services/types/gateway/programmable';
import type { IStageListOutput, IStageRetrieveOutput } from '@/services/types/gateway/stage';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { useStage } from '@/stores/useStage';
import CardMode from '../card-mode/Index.vue';
import StageOverview from '../Index.vue';

const { createStub, routerPushMock } = vi.hoisted(() => ({
  createStub: (exposed: Record<string, unknown> = {}, template = '<div />') => ({
    template,
    setup(_props: Record<string, never>, { expose }: { expose: (exposed: Record<string, unknown>) => void }) {
      expose(exposed);
      return {};
    },
  }),
  routerPushMock: vi.fn(),
}));

const routeState = reactive({
  params: { id: '1' },
  query: {} as Record<string, string>,
});

vi.mock('vue-router', () => ({
  useRoute: () => routeState,
  useRouter: () => ({ push: routerPushMock }),
}));

vi.mock('@/services/source/gateway/stage', () => ({
  deleteStage: vi.fn(),
  getStageDetail: vi.fn(),
  getStageList: vi.fn(),
  updateStageStatus: vi.fn(),
}));

vi.mock('@/services/source/gateway/gateway', () => ({ getGatewayDetail: vi.fn() }));

vi.mock('@/services/source/gateway/programmable', () => ({ getProgrammableStageDetail: vi.fn() }));

vi.mock('@/services/source/gateway/metrics', () => ({
  queryMetricsInstant: vi.fn(),
  queryMetricsRange: vi.fn(),
}));

vi.mock('../card-mode/components/StageCardLineChart.vue', () => ({
  default: {
    props: ['data', 'mountId', 'tone'],
    template: '<div data-test="stage-line-chart" :data-points="JSON.stringify(data)" />',
  },
}));

vi.mock('../components/CreateStage.vue', () => ({
  default: createStub({ handleShowSideslider: vi.fn() }, '<div data-test="create-stage" />'),
}));

vi.mock('../components/ReleaseProgrammable.vue', () => ({
  default: createStub({ showReleaseSideslider: vi.fn() }, '<div data-test="release-programmable" />'),
}));

vi.mock('../../components/ReleaseProgrammableEvent.vue', () => ({
  default: createStub({ showSideslider: vi.fn() }, '<div data-test="release-programmable-event" />'),
}));

vi.mock('@/components/release/release-stage-slider/Index.vue', () => ({
  default: createStub({ showReleaseSideslider: vi.fn() }, '<div data-test="release-stage-slider" />'),
}));

vi.mock('@/components/release/publish-event-slider/Index.vue', () => ({
  default: createStub({ showSideslider: vi.fn() }, '<div data-test="publish-event-slider" />'),
}));

vi.mock('../detail-mode/components/ResourceInfo.vue', () => ({
  default: createStub({ reload: vi.fn() }, '<div data-test="resource-info" />'),
}));

vi.mock('../detail-mode/components/PluginManagement.vue', () => ({
  default: createStub({}, '<div data-test="plugin-management" />'),
}));

vi.mock('../detail-mode/components/VarManagement.vue', () => ({
  default: createStub({}, '<div data-test="var-management" />'),
}));

const getStageListMock = vi.mocked(getStageList);
const getStageDetailMock = vi.mocked(getStageDetail);
const getGatewayDetailMock = vi.mocked(getGatewayDetail);
const getProgrammableStageDetailMock = vi.mocked(getProgrammableStageDetail);
const queryMetricsInstantMock = vi.mocked(queryMetricsInstant);
const queryMetricsRangeMock = vi.mocked(queryMetricsRange);

const createStage = (overrides: Partial<IStageListOutput> = {}): IStageListOutput => ({
  id: 10,
  name: 'prod',
  description: '线上环境',
  description_en: 'prod stage',
  status: 1,
  created_time: '2026-12-10 10:00:00',
  release: {
    status: 'success',
    created_time: '2026-12-10 10:30:00',
    created_by: 'admin',
  },
  resource_version: {
    id: 101,
    version: '1.0.0',
    schema_version: '2.0',
  },
  publish_id: 1,
  publish_version: '1.0.0',
  publish_validate_msg: '',
  new_resource_version: '',
  ...overrides,
});

const createPaasInfo = (
  overrides: Partial<IProgrammableStageDeployOutput> = {},
): IProgrammableStageDeployOutput => ({
  branch: 'main',
  commit_id: 'abc123',
  created_by: 'admin',
  created_time: '2026-12-10 10:30:00',
  deploy_id: 'deploy-1',
  latest_deployment: {
    branch: 'main',
    commit_id: 'abc123',
    deploy_id: 'deploy-1',
    history_id: 1,
    status: '',
    version: '1.0.0',
  },
  repo_info: {
    branch_commit_info: {},
    branch_list: ['main'],
    repo_url: 'https://example.test/repo',
  },
  status: 'success',
  version: '1.0.0',
  ...overrides,
});

const mountOverview = async (options: {
  gatewayId?: number
  gatewayKind?: number
  enableMetrics?: boolean
} = {}) => {
  const {
    gatewayId = 1,
    gatewayKind = 0,
    enableMetrics = true,
  } = options;

  routeState.params.id = String(gatewayId);
  routeState.query = {};

  const pinia = createPinia();
  const gatewayStore = useGateway(pinia);
  gatewayStore.setApigwId(gatewayId);
  gatewayStore.setCurrentGateway({
    id: gatewayId,
    name: `demo-gateway-${gatewayId}`,
    status: 1,
    kind: gatewayKind,
  });

  const envStore = useEnv(pinia);
  envStore.env.BK_API_RESOURCE_URL_TMPL = 'https://example.test/{api_name}/{stage_name}/{resource_path}';

  const featureFlagStore = useFeatureFlag(pinia);
  featureFlagStore.flags.ENABLE_RUN_DATA_METRICS = enableMetrics;
  const stageStore = useStage(pinia);

  const wrapper = mount(StageOverview, {
    global: {
      plugins: [pinia, i18n],
      directives: { 'bk-tooltips': {} },
      stubs: {
        AgIcon: true,
        AgCopyButton: true,
        Spinner: { template: '<span data-test="spinner" />' },
        BkAlert: {
          props: ['title'],
          template: '<div data-test="bk-alert">{{ title }}<slot name="title" /></div>',
        },
        BkBadge: { template: '<span><slot /></span>' },
        BkButton: {
          props: ['disabled', 'loading'],
          template: '<button type="button" :disabled="disabled" :data-loading="loading"><slot /></button>',
        },
        BkDropdown: {
          template: '<div><slot /><slot name="content" /></div>',
        },
        BkDropdownMenu: { template: '<div><slot /></div>' },
        BkDropdownItem: { template: '<button type="button"><slot /></button>' },
        BkLoading: { template: '<div><slot /></div>' },
        BkTab: {
          props: ['active'],
          emits: ['update:active', 'change'],
          template: '<div data-test="bk-tab"><slot /></div>',
        },
        BkTabPanel: {
          props: ['name'],
          template: '<div :data-tab="name"><slot /></div>',
        },
        BkTag: { template: '<span data-test="bk-tag"><slot /></span>' },
      },
    },
  });

  await flushPromises();
  return {
    wrapper,
    gatewayStore,
    featureFlagStore,
    stageStore,
  };
};

enableAutoUnmount(afterEach);

describe('stage-management/overview 复用环境状态与解耦部署轮询和卡片指标', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    getStageListMock.mockReset();
    getStageDetailMock.mockReset();
    getGatewayDetailMock.mockReset();
    getProgrammableStageDetailMock.mockReset();
    queryMetricsInstantMock.mockReset();
    queryMetricsRangeMock.mockReset();
    routerPushMock.mockReset();

    queryMetricsInstantMock.mockResolvedValue({ instant: 42 });
    queryMetricsRangeMock.mockResolvedValue({
      metrics: [],
      series: [{
        alias: 'requests',
        datapoints: Array.from({ length: 72 }, () => [1, 1700000000]),
        dimensions: {},
        metric_field: 'requests',
        target: 'requests',
        unit: '',
      }],
    });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('普通网关：顶栏、卡片视图与详情视图复用同一份环境列表，不重复拉取 getStageList 与 getGatewayDetail', async () => {
    const prod = createStage({
      id: 10,
      name: 'prod',
      status: 1,
    });
    const test = createStage({
      id: 20,
      name: 'test',
      status: 1,
    });
    const dev = createStage({
      id: 30,
      name: 'dev',
      status: 0,
      release: {
        status: 'unreleased',
        created_time: '',
        created_by: '',
      },
    });
    getStageListMock.mockResolvedValue([prod, test, dev]);
    getStageDetailMock.mockResolvedValue(prod as IStageRetrieveOutput);

    const { wrapper } = await mountOverview({
      gatewayId: 1,
      gatewayKind: 0,
      enableMetrics: true,
    });

    // 首次进入卡片模式：顶栏与卡片共享 1 次 getStageList，不再额外查 getGatewayDetail
    expect(getStageListMock).toHaveBeenCalledTimes(1);
    expect(getGatewayDetailMock).not.toHaveBeenCalled();
    // 仅 2 个启用环境查询计数和趋势，未发布环境(status=0)不查询
    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(2);
    expect(queryMetricsRangeMock).toHaveBeenCalledTimes(2);

    // 切换到详情模式：顶栏和详情视图复用共享列表，不重新发 getStageList
    const detailModeButton = wrapper.findAll('.model-type .item').find(node => node.text().trim() === '详情模式');
    expect(detailModeButton).toBeDefined();
    await detailModeButton!.trigger('click');
    await flushPromises();

    expect(getStageListMock).toHaveBeenCalledTimes(1);
    expect(getStageDetailMock).toHaveBeenCalledTimes(1);
    expect(wrapper.findAll('.stage-list .stage-item')).toHaveLength(3);

    // 详情模式切换 Tab 不触发 getStageList
    const bkTab = wrapper.findComponent({ name: 'BkTab' });
    if (bkTab.exists()) {
      bkTab.vm.$emit('change', 'pluginManagement');
      bkTab.vm.$emit('update:active', 'pluginManagement');
      await flushPromises();
    }
    expect(getStageListMock).toHaveBeenCalledTimes(1);
  });

  it('部署状态轮询不重复查指标；仅新版本上线或新启用环境刷新对应卡片指标，切换网关仍正确取数', async () => {
    const prodDoing = createStage({
      id: 10,
      name: 'prod',
      status: 1,
      resource_version: {
        id: 101,
        version: '1.0.0',
        schema_version: '2.0',
      },
      release: {
        status: 'doing',
        created_time: '2026-12-10 10:30:00',
        created_by: 'admin',
      },
    });
    const prodSameVersionSuccess = createStage({
      id: 10,
      name: 'prod',
      status: 1,
      resource_version: {
        id: 101,
        version: '1.0.0',
        schema_version: '2.0',
      },
      release: {
        status: 'success',
        created_time: '2026-12-10 10:31:00',
        created_by: 'admin',
      },
    });
    const prodNewVersionSuccess = createStage({
      id: 10,
      name: 'prod',
      status: 1,
      resource_version: {
        id: 102,
        version: '2.0.0',
        schema_version: '2.0',
      },
      release: {
        status: 'success',
        created_time: '2026-12-10 10:32:00',
        created_by: 'admin',
      },
    });
    const testActive = createStage({
      id: 20,
      name: 'test',
      status: 1,
    });
    const stagingActive = createStage({
      id: 30,
      name: 'staging',
      status: 1,
    });
    const canaryUnreleased = createStage({
      id: 40,
      name: 'canary',
      status: 0,
      release: {
        status: 'unreleased',
        created_time: '',
        created_by: '',
      },
    });
    const canaryOnline = createStage({
      id: 40,
      name: 'canary',
      status: 1,
      release: {
        status: 'success',
        created_time: '2026-12-10 10:33:00',
        created_by: 'admin',
      },
    });

    // 每次轮询都返回全新的环境对象引用（模拟真实 HTTP JSON 反序列化）
    getStageListMock
      .mockResolvedValueOnce([
        createStage(prodDoing),
        createStage(testActive),
        createStage(stagingActive),
        createStage(canaryUnreleased),
      ])
      .mockResolvedValueOnce([
        createStage(prodDoing),
        createStage(testActive),
        createStage(stagingActive),
        createStage(canaryUnreleased),
      ])
      .mockResolvedValueOnce([
        createStage(prodSameVersionSuccess),
        createStage(testActive),
        createStage(stagingActive),
        createStage(canaryUnreleased),
      ]);

    const { wrapper, gatewayStore, stageStore } = await mountOverview({
      gatewayId: 1,
      gatewayKind: 0,
      enableMetrics: true,
    });

    // 首次显示：3 个启用环境各查 1 次计数 + 1 次趋势
    expect(getStageListMock).toHaveBeenCalledTimes(1);
    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(3);
    expect(queryMetricsRangeMock).toHaveBeenCalledTimes(3);
    expect(wrapper.findAll('[data-test="spinner"]')).toHaveLength(1);

    // 第 1 轮部署轮询（仍 doing）：仅 1 次 getStageList，0 次指标重查
    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(2);
    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(3);
    expect(queryMetricsRangeMock).toHaveBeenCalledTimes(3);

    // 第 2 轮部署轮询（同版本转为 success 并停轮询）：仅 1 次 getStageList，0 次指标重查
    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(3);
    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(3);
    expect(queryMetricsRangeMock).toHaveBeenCalledTimes(3);
    expect(wrapper.findAll('[data-test="spinner"]')).toHaveLength(0);

    // 模拟发布日志抽屉先设 doing=true（轮询已停，发 1 次同步），再同时触发 isDoing=false 与 release-success：
    // 两者在同 tick 自动合并为 1 次 getStageList，且仅新版本上线的 prod(v102) 与首次上线的 canary(status 0->1) 重查指标
    const releaseDoneDeferred = Promise.withResolvers<IStageListOutput[]>();
    getStageListMock
      .mockResolvedValueOnce([
        createStage(prodDoing),
        createStage(testActive),
        createStage(stagingActive),
        createStage(canaryUnreleased),
      ])
      .mockReturnValueOnce(releaseDoneDeferred.promise);

    stageStore.setDoing(true);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(4);

    queryMetricsInstantMock.mockResolvedValue({ instant: 99 });
    stageStore.setDoing(false);
    wrapper.findComponent(CardMode).findComponent({ ref: 'releaseStageRef' }).vm.$emit('release-success');
    await flushPromises();
    // setDoing(false) 与 release-success 并发触发，合并复用为第 5 次（而非第 5+6 次）
    expect(getStageListMock).toHaveBeenCalledTimes(5);

    releaseDoneDeferred.resolve([
      createStage(prodNewVersionSuccess),
      createStage(testActive),
      createStage(stagingActive),
      createStage(canaryOnline),
    ]);
    await flushPromises();

    // 仅 prod(新版本 v102) 与 canary(新启用 status 0->1) 补查指标，test/staging 保持 0 重查
    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(5);
    expect(queryMetricsRangeMock).toHaveBeenCalledTimes(5);
    expect(wrapper.text()).toContain('99');

    // 切换网关(1 -> 2)：仅发 1 次新网关 getStageList，并为新网关启用环境重新拉取正确指标
    const gw2Stage = createStage({
      id: 201,
      name: 'gw2-prod',
      status: 1,
    });
    getStageListMock.mockResolvedValueOnce([gw2Stage]);
    queryMetricsInstantMock.mockResolvedValueOnce({ instant: 777 });

    gatewayStore.setApigwId(2);
    gatewayStore.setCurrentGateway({
      id: 2,
      name: 'demo-gateway-2',
      status: 1,
      kind: 0,
    });
    routeState.params.id = '2';
    await flushPromises();

    expect(getStageListMock).toHaveBeenLastCalledWith(2);
    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(6);
    expect(queryMetricsRangeMock).toHaveBeenCalledTimes(6);
    expect(queryMetricsInstantMock).toHaveBeenLastCalledWith(2, expect.objectContaining({ stage_id: 201 }));
    expect(wrapper.text()).toContain('777');
  });

  it('可编程网关：顶栏与卡片共享 PaaS 部署状态，轮询按需更新且不重复查指标', async () => {
    const stageEnv = createStage({
      id: 10,
      name: 'stage',
      status: 1,
      publish_version: '1.0.0',
    });
    const prodEnv = createStage({
      id: 20,
      name: 'prod',
      status: 1,
      publish_version: '2.0.0',
    });

    getStageListMock.mockResolvedValue([stageEnv, prodEnv]);
    getStageDetailMock.mockResolvedValue(prodEnv as IStageRetrieveOutput);
    getProgrammableStageDetailMock
      // 首次加载两个环境的 paasInfo
      .mockResolvedValueOnce(createPaasInfo({
        version: '1.0.0',
        status: 'success',
        latest_deployment: {
          branch: 'main',
          commit_id: 'c1',
          deploy_id: 'd1',
          history_id: 1,
          status: '',
          version: '1.0.0',
        },
      }))
      .mockResolvedValueOnce(createPaasInfo({
        version: '1.0.0',
        status: 'success',
        latest_deployment: {
          branch: 'main',
          commit_id: 'c2',
          deploy_id: 'd2',
          history_id: 2,
          status: 'doing',
          version: '2.0.0',
        },
      }))
      // 轮询时仅拉取正在部署的 prod(id=20)，模拟其发布失败
      .mockResolvedValueOnce(createPaasInfo({
        version: '1.0.0',
        status: 'success',
        latest_deployment: {
          branch: 'main',
          commit_id: 'c2',
          deploy_id: 'd2',
          history_id: 2,
          status: 'failure',
          version: '2.0.0',
        },
      }));

    const { wrapper } = await mountOverview({
      gatewayId: 3,
      gatewayKind: 1,
      enableMetrics: true,
    });

    // 首次加载：1 次 getStageList + 2 次 getProgrammableStageDetail，卡片与指标只查 1 轮
    expect(getStageListMock).toHaveBeenCalledTimes(1);
    expect(getProgrammableStageDetailMock).toHaveBeenCalledTimes(2);
    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(2);
    expect(queryMetricsRangeMock).toHaveBeenCalledTimes(2);
    // prod 卡片展示发布中 Spinner
    expect(wrapper.findAll('[data-test="spinner"]')).toHaveLength(1);

    // 10s 后轮询：只查 prod(id=20)，转为 failure 后停轮询，卡片指标 0 重复
    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();

    expect(getStageListMock).toHaveBeenCalledTimes(2);
    expect(getProgrammableStageDetailMock).toHaveBeenCalledTimes(3);
    expect(getProgrammableStageDetailMock).toHaveBeenLastCalledWith(3, 20);
    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(2);
    expect(queryMetricsRangeMock).toHaveBeenCalledTimes(2);
    expect(wrapper.findAll('[data-test="spinner"]')).toHaveLength(0);
    expect(wrapper.findAll('.dot.failure')).toHaveLength(1);
    expect(wrapper.findAll('.dot.success')).toHaveLength(1);

    // 切到详情模式：顶栏共享同一份 paasInfo 状态，准确展示 prod 失败红点、stage 成功绿点且不重拉列表
    const detailModeButton = wrapper.findAll('.model-type .item').find(node => node.text().trim() === '详情模式');
    await detailModeButton!.trigger('click');
    await flushPromises();

    expect(getStageListMock).toHaveBeenCalledTimes(2);
    expect(getProgrammableStageDetailMock).toHaveBeenCalledTimes(3);
    expect(wrapper.findAll('.stage-list .dot.failure')).toHaveLength(1);
    expect(wrapper.findAll('.stage-list .dot.success')).toHaveLength(1);
  });

  it('卡片指标请求在途时切换网关或环境下架，迟到的旧指标不会回写到当前卡片', async () => {
    const staleInstantDeferred = Promise.withResolvers<{ instant: number }>();
    const gw1Stage = createStage({
      id: 10,
      name: 'prod',
      status: 1,
    });
    const gw2Stage = createStage({
      id: 10,
      name: 'prod',
      status: 1,
    });

    getStageListMock
      .mockResolvedValueOnce([gw1Stage])
      .mockResolvedValueOnce([gw2Stage]);
    queryMetricsInstantMock
      .mockReturnValueOnce(staleInstantDeferred.promise)
      .mockResolvedValueOnce({ instant: 888 });

    const { wrapper, gatewayStore } = await mountOverview({
      gatewayId: 1,
      gatewayKind: 0,
      enableMetrics: true,
    });

    expect(queryMetricsInstantMock).toHaveBeenCalledTimes(1);

    // 旧网关指标请求仍在途时切换到网关 2（刻意使用相同 stage.id=10 验证隔离）
    gatewayStore.setApigwId(2);
    gatewayStore.setCurrentGateway({
      id: 2,
      name: 'demo-gateway-2',
      status: 1,
      kind: 0,
    });
    routeState.params.id = '2';
    await flushPromises();

    expect(wrapper.text()).toContain('888');

    // 旧网关指标迟到返回，不得覆盖网关 2 的 888
    staleInstantDeferred.resolve({ instant: 123 });
    await flushPromises();
    expect(wrapper.text()).toContain('888');
    expect(wrapper.text()).not.toContain('123');
  });
});
