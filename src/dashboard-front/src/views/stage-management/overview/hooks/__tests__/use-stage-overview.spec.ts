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

import { flushPromises } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { effectScope, shallowRef } from 'vue';
import { getProgrammableStageDetail } from '@/services/source/gateway/programmable';
import { getStageList } from '@/services/source/gateway/stage';
import type { IProgrammableStageDeployOutput } from '@/services/types/gateway/programmable';
import type { IStageListOutput } from '@/services/types/gateway/stage';
import { useStage } from '@/stores/useStage';
import { type OverviewMode, useStageOverview } from '../use-stage-overview';

vi.mock('@/services/source/gateway/stage', () => ({ getStageList: vi.fn() }));

vi.mock('@/services/source/gateway/programmable', () => ({ getProgrammableStageDetail: vi.fn() }));

const getStageListMock = vi.mocked(getStageList);
const getProgrammableStageDetailMock = vi.mocked(getProgrammableStageDetail);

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

describe('stage-management/overview/hooks/use-stage-overview', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    setActivePinia(createPinia());
    getStageListMock.mockReset();
    getProgrammableStageDetailMock.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('普通网关首次加载仅发一次 getStageList，无部署中环境时不开启轮询', async () => {
    const stages = [
      createStage({
        id: 10,
        name: 'prod',
      }),
      createStage({
        id: 20,
        name: 'test',
      }),
    ];
    getStageListMock.mockResolvedValueOnce(stages);

    const gatewayId = shallowRef(1);
    const mode = shallowRef<OverviewMode>('card-mode');
    const isProgrammable = shallowRef(false);
    const stageStore = useStage();

    const scope = effectScope();
    const overview = scope.run(() => useStageOverview({
      gatewayId,
      mode,
      isProgrammableGateway: isProgrammable,
    }))!;

    await flushPromises();

    expect(getStageListMock).toHaveBeenCalledTimes(1);
    expect(getStageListMock).toHaveBeenCalledWith(1);
    expect(overview.stageList.value).toHaveLength(2);
    expect(stageStore.stageList).toHaveLength(2);
    expect(overview.isPolling.value).toBe(false);

    // 切换模式不触发额外 getStageList
    mode.value = 'detail-mode';
    await flushPromises();
    await vi.advanceTimersByTimeAsync(20_000);

    expect(getStageListMock).toHaveBeenCalledTimes(1);
    scope.stop();
  });

  it('普通网关部署中自动按模式间隔串行轮询，全部完成后停止轮询并递增列表版本号', async () => {
    const prodDoing = createStage({
      id: 10,
      name: 'prod',
      release: {
        status: 'doing',
        created_time: '2026-12-10 10:30:00',
        created_by: 'admin',
      },
    });
    const prodSuccess = createStage({
      id: 10,
      name: 'prod',
      release: {
        status: 'success',
        created_time: '2026-12-10 10:31:00',
        created_by: 'admin',
      },
    });
    const testStable = createStage({
      id: 20,
      name: 'test',
    });

    getStageListMock
      .mockResolvedValueOnce([prodDoing, testStable])
      .mockResolvedValueOnce([prodDoing, testStable])
      .mockResolvedValueOnce([prodSuccess, testStable]);

    const gatewayId = shallowRef(1);
    const mode = shallowRef<OverviewMode>('card-mode');
    const onDeployCompleted = vi.fn();

    const scope = effectScope();
    const overview = scope.run(() => useStageOverview({
      gatewayId,
      mode,
      isProgrammableGateway: () => false,
      onDeployCompleted,
    }))!;

    await flushPromises();
    const versionAfterInit = overview.stageListVersion.value;
    expect(getStageListMock).toHaveBeenCalledTimes(1);
    expect(overview.isPolling.value).toBe(true);

    // 卡片模式 10s 触发第一轮轮询
    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(2);
    expect(overview.isPolling.value).toBe(true);
    expect(overview.stageListVersion.value).toBe(versionAfterInit + 1);
    expect(onDeployCompleted).not.toHaveBeenCalled();

    // 切换到详情模式后改为 3s 频率，切模式本身不额外发请求
    mode.value = 'detail-mode';
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(3_000);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(3);
    expect(overview.isPolling.value).toBe(false);
    expect(overview.stageListVersion.value).toBe(versionAfterInit + 2);
    expect(onDeployCompleted).toHaveBeenCalledTimes(1);

    // 停止轮询后不再发请求
    await vi.advanceTimersByTimeAsync(20_000);
    expect(getStageListMock).toHaveBeenCalledTimes(3);

    scope.stop();
  });

  it('可编程网关轮询阶段仅按需刷新部署中环境的 PaaS 详情，且单个环境 PaaS 失败不中断整轮', async () => {
    const stableStage = createStage({
      id: 10,
      name: 'stage',
      publish_version: '1.0.0',
    });
    const prodStage = createStage({
      id: 20,
      name: 'prod',
      publish_version: '2.0.0',
    });

    getStageListMock
      .mockResolvedValueOnce([stableStage, prodStage])
      .mockResolvedValueOnce([stableStage, prodStage])
      .mockResolvedValueOnce([stableStage, prodStage]);

    getProgrammableStageDetailMock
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
      // 第 1 轮轮询 prod PaaS 偶发失败，应保留上次 doing 快照并继续轮询
      .mockRejectedValueOnce(new Error('paas timeout'))
      // 第 2 轮轮询 prod PaaS 恢复并返回部署成功
      .mockResolvedValueOnce(createPaasInfo({
        version: '2.0.0',
        status: 'success',
        latest_deployment: {
          branch: 'main',
          commit_id: 'c2',
          deploy_id: 'd2',
          history_id: 2,
          status: '',
          version: '2.0.0',
        },
      }));

    const gatewayId = shallowRef(7);
    const mode = shallowRef<OverviewMode>('card-mode');
    const scope = effectScope();
    const overview = scope.run(() => useStageOverview({
      gatewayId,
      mode,
      isProgrammableGateway: () => true,
    }))!;

    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(1);
    expect(getProgrammableStageDetailMock).toHaveBeenCalledTimes(2);
    expect(overview.isPolling.value).toBe(true);

    // 第 1 轮轮询：只查 prod(id=20)，单次 PaaS 失败后保留原 paasInfo 且继续轮询
    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(2);
    expect(getProgrammableStageDetailMock).toHaveBeenCalledTimes(3);
    expect(getProgrammableStageDetailMock).toHaveBeenLastCalledWith(7, 20);
    expect(overview.stageList.value[0].paasInfo?.version).toBe('1.0.0');
    expect(overview.stageList.value[1].paasInfo?.latest_deployment.status).toBe('doing');
    expect(overview.isPolling.value).toBe(true);

    // 第 2 轮轮询：prod 恢复成功并自动停止轮询
    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(3);
    expect(getProgrammableStageDetailMock).toHaveBeenCalledTimes(4);
    expect(overview.stageList.value[1].paasInfo?.version).toBe('2.0.0');
    expect(overview.isPolling.value).toBe(false);

    scope.stop();
  });

  it('旧网关迟到的成功或失败响应不会污染新网关状态，也不会终止新网关的部署轮询', async () => {
    const gateway1Deferred = Promise.withResolvers<IStageListOutput[]>();
    const gateway2Doing = [createStage({
      id: 99,
      name: 'gw2-prod',
      release: {
        status: 'doing',
        created_time: '2026-12-10 10:30:00',
        created_by: 'admin',
      },
    })];
    const gateway2Success = [createStage({
      id: 99,
      name: 'gw2-prod',
      release: {
        status: 'success',
        created_time: '2026-12-10 10:31:00',
        created_by: 'admin',
      },
    })];

    getStageListMock
      .mockReturnValueOnce(gateway1Deferred.promise)
      .mockResolvedValueOnce(gateway2Doing)
      .mockResolvedValueOnce(gateway2Success);

    const gatewayId = shallowRef(1);
    const mode = shallowRef<OverviewMode>('card-mode');
    const scope = effectScope();
    const overview = scope.run(() => useStageOverview({
      gatewayId,
      mode,
      isProgrammableGateway: () => false,
    }))!;

    // 切换到网关 2，网关 2 含 doing 环境并启动轮询
    gatewayId.value = 2;
    await flushPromises();
    expect(overview.stageList.value.map(item => item.name)).toEqual(['gw2-prod']);
    expect(overview.isPolling.value).toBe(true);

    // 网关 1 的旧请求迟到失败，不得影响网关 2 的轮询状态
    gateway1Deferred.reject(new Error('gateway 1 timeout'));
    await flushPromises();
    expect(overview.isPolling.value).toBe(true);

    // 10s 后网关 2 的轮询继续正常执行并完成
    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(3);
    expect(getStageListMock).toHaveBeenLastCalledWith(2);
    expect(overview.isPolling.value).toBe(false);

    scope.stop();
  });

  it('轮询遇到偶发网络失败会有限次重试，连续失败达上限后停止轮询', async () => {
    const prodDoing = createStage({
      id: 10,
      name: 'prod',
      release: {
        status: 'doing',
        created_time: '2026-12-10 10:30:00',
        created_by: 'admin',
      },
    });
    const prodSuccess = createStage({
      id: 10,
      name: 'prod',
      release: {
        status: 'success',
        created_time: '2026-12-10 10:31:00',
        created_by: 'admin',
      },
    });

    // 场景 1：前两次轮询失败后第 3 次恢复成功，不提前冻结
    getStageListMock
      .mockResolvedValueOnce([prodDoing])
      .mockRejectedValueOnce(new Error('502 #1'))
      .mockRejectedValueOnce(new Error('502 #2'))
      .mockResolvedValueOnce([prodSuccess]);

    const gatewayId = shallowRef(1);
    const mode = shallowRef<OverviewMode>('card-mode');
    const scope = effectScope();
    const overview = scope.run(() => useStageOverview({
      gatewayId,
      mode,
      isProgrammableGateway: () => false,
    }))!;

    await flushPromises();
    expect(overview.isPolling.value).toBe(true);

    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(overview.isPolling.value).toBe(true);

    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(overview.isPolling.value).toBe(true);

    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(4);
    expect(overview.isPolling.value).toBe(false);

    // 场景 2：连续失败达上限(3次)后停止轮询，不再继续发包
    getStageListMock.mockReset();
    getStageListMock
      .mockResolvedValueOnce([prodDoing])
      .mockRejectedValueOnce(new Error('err 1'))
      .mockRejectedValueOnce(new Error('err 2'))
      .mockRejectedValueOnce(new Error('err 3'));

    await overview.refreshStages({ force: true });
    expect(overview.isPolling.value).toBe(true);

    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(overview.isPolling.value).toBe(true);

    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(overview.isPolling.value).toBe(true);

    await vi.advanceTimersByTimeAsync(10_000);
    await flushPromises();
    expect(overview.isPolling.value).toBe(false);

    await vi.advanceTimersByTimeAsync(30_000);
    expect(getStageListMock).toHaveBeenCalledTimes(4);

    scope.stop();
  });

  it('同网关全量刷新与 store.isDoing 并发触发时合并为一次请求，被取代的强制请求返回 applied=false', async () => {
    const firstStage = createStage({
      id: 10,
      name: 'prod',
    });
    const inFlightDeferred = Promise.withResolvers<IStageListOutput[]>();
    const forcedDeferred = Promise.withResolvers<IStageListOutput[]>();

    getStageListMock
      .mockResolvedValueOnce([firstStage])
      .mockReturnValueOnce(inFlightDeferred.promise)
      .mockReturnValueOnce(forcedDeferred.promise);

    const gatewayId = shallowRef(1);
    const mode = shallowRef<OverviewMode>('card-mode');
    const stageStore = useStage();

    const scope = effectScope();
    const overview = scope.run(() => useStageOverview({
      gatewayId,
      mode,
      isProgrammableGateway: () => false,
    }))!;

    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(1);

    // 模拟发布日志抽屉同时修改 isDoing 并通过事件触发非强制全量刷新：应合并为 1 次在途请求
    stageStore.setDoing(true);
    const eventRefreshPromise = overview.refreshStages({
      silent: true,
      onlyChangedPaas: false,
    });
    await flushPromises();
    expect(getStageListMock).toHaveBeenCalledTimes(2);

    // 随后发起强制刷新（如新建/下架写操作完成）取代先前的在途请求
    const forcedRefreshPromise = overview.refreshStages({
      silent: true,
      onlyChangedPaas: false,
      force: true,
    });
    expect(getStageListMock).toHaveBeenCalledTimes(3);

    const newStages = [
      firstStage,
      createStage({
        id: 20,
        name: 'newly-created',
      }),
    ];
    forcedDeferred.resolve(newStages);
    const forcedResult = await forcedRefreshPromise;
    expect(forcedResult.applied).toBe(true);
    expect(forcedResult.list.map(item => item.name)).toEqual(['prod', 'newly-created']);

    // 被取代的旧请求晚返回时返回 applied=false 且不覆盖新列表
    inFlightDeferred.resolve([firstStage]);
    const staleResult = await eventRefreshPromise;
    expect(staleResult.applied).toBe(false);
    expect(overview.stageList.value.map(item => item.name)).toEqual(['prod', 'newly-created']);

    scope.stop();
  });
});
