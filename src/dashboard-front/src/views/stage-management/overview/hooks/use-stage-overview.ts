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

import type { MaybeRefOrGetter } from 'vue';
import { getProgrammableStageDetail } from '@/services/source/gateway/programmable';
import { getStageList } from '@/services/source/gateway/stage';
import { useStage } from '@/stores/useStage';
import type { IProgrammableStageInfo, IStageListItem, IStageWithPaasInfo } from '@/types/stage';
import { isStageDeploying } from '@/utils/stage-status';

export type OverviewMode = 'card-mode' | 'detail-mode';

export interface IUseStageOverviewOptions {
  gatewayId: MaybeRefOrGetter<number>
  mode: MaybeRefOrGetter<OverviewMode>
  isProgrammableGateway: MaybeRefOrGetter<boolean>
  onDeployCompleted?: () => void
}

export interface IRefreshStagesOptions {
  /** 是否静默刷新（不触发整页空态 loading） */
  silent?: boolean
  /** 可编程网关是否仅按需刷新部署中或发生状态变更的环境详情 */
  onlyChangedPaas?: boolean
}

const POLL_INTERVAL_BY_MODE: Record<OverviewMode, number> = {
  'card-mode': 10_000,
  'detail-mode': 3_000,
};

/** 判断可编程网关某环境在轮询时是否需要重新拉取 PaaS 部署详情 */
function shouldFetchProgrammableDetail(
  nextStage: IStageListItem,
  prevStage: IStageWithPaasInfo | undefined,
  onlyChangedPaas: boolean,
): boolean {
  if (!nextStage.publish_version) {
    return false;
  }
  if (!onlyChangedPaas || !prevStage?.paasInfo) {
    return true;
  }
  if (isStageDeploying(prevStage, true) || isStageDeploying(nextStage, true)) {
    return true;
  }
  return prevStage.publish_id !== nextStage.publish_id
    || prevStage.publish_version !== nextStage.publish_version
    || prevStage.status !== nextStage.status
    || prevStage.release?.status !== nextStage.release?.status
    || prevStage.release?.created_time !== nextStage.release?.created_time;
}

/**
 * 环境概览共享状态与部署轮询调度：
 * - 同一网关下由概览页统一拉取环境列表与可编程部署详情，供顶栏、卡片视图与详情视图复用；
 * - 仅在存在部署中环境（或发布日志抽屉正在轮询）时开启串行轮询，全部完成后自动停止；
 * - 指标刷新信号与部署状态轮询解耦，避免轮询触发无关卡片指标重查。
 */
export function useStageOverview(options: IUseStageOverviewOptions) {
  const stageStore = useStage();

  const stageList = shallowRef<IStageWithPaasInfo[]>([]);
  const isLoading = shallowRef(false);
  const isPolling = shallowRef(false);
  const loadingProgrammableStageIds = shallowRef<number[]>([]);
  // 独立的指标刷新版本号：部署状态轮询不递增该值，仅显式刷新指标时递增
  const metricsRefreshVersion = shallowRef(0);

  let requestSeq = 0;
  let isDisposed = false;
  let isInFlight = false;
  let pollTimer: ReturnType<typeof setTimeout> | undefined;

  const hasDeployingStage = computed(() => {
    const programmable = toValue(options.isProgrammableGateway);
    return stageList.value.some(stage => isStageDeploying(stage, programmable));
  });

  function clearPollTimer() {
    if (pollTimer !== undefined) {
      clearTimeout(pollTimer);
      pollTimer = undefined;
    }
  }

  function stopPolling() {
    isPolling.value = false;
    clearPollTimer();
  }

  function scheduleNextPoll() {
    clearPollTimer();
    if (isDisposed || !isPolling.value) {
      return;
    }
    const interval = POLL_INTERVAL_BY_MODE[toValue(options.mode)] ?? POLL_INTERVAL_BY_MODE['card-mode'];
    pollTimer = setTimeout(() => {
      pollTimer = undefined;
      if (isDisposed || !isPolling.value) {
        return;
      }
      void refreshStages({
        silent: true,
        onlyChangedPaas: true,
      }).catch(() => {
        stopPolling();
      });
    }, interval);
  }

  function isRequestActive(seq: number, targetGatewayId: number): boolean {
    return !isDisposed && seq === requestSeq && targetGatewayId === toValue(options.gatewayId);
  }

  async function enrichProgrammableStages(
    targetGatewayId: number,
    rawList: IStageListItem[],
    onlyChangedPaas: boolean,
    seq: number,
  ): Promise<IStageWithPaasInfo[] | null> {
    const prevStageMap = new Map(stageList.value.map(stage => [stage.id, stage]));
    const nextLoadingIds: number[] = [];

    const tasks = rawList.map((stage): Promise<IProgrammableStageInfo | undefined> => {
      const prevStage = prevStageMap.get(stage.id);
      if (!stage.publish_version) {
        return Promise.resolve(undefined);
      }
      if (!shouldFetchProgrammableDetail(stage, prevStage, onlyChangedPaas)) {
        return Promise.resolve(prevStage?.paasInfo);
      }
      // 仅在该环境尚未展示过 paasInfo 时标记卡片状态加载中，避免轮询期间指示灯闪烁
      if (!prevStage?.paasInfo) {
        nextLoadingIds.push(stage.id);
      }
      return getProgrammableStageDetail(targetGatewayId, stage.id);
    });

    if (nextLoadingIds.length) {
      loadingProgrammableStageIds.value = nextLoadingIds;
    }

    const paasResponses = await Promise.all(tasks);
    if (!isRequestActive(seq, targetGatewayId)) {
      return null;
    }

    loadingProgrammableStageIds.value = [];
    return rawList.map((stage, index) => ({
      ...stage,
      paasInfo: paasResponses[index],
    }));
  }

  async function refreshStages(refreshOptions: IRefreshStagesOptions = {}): Promise<IStageWithPaasInfo[]> {
    const {
      silent = false,
      onlyChangedPaas = false,
    } = refreshOptions;
    const targetGatewayId = toValue(options.gatewayId);
    if (!targetGatewayId) {
      stopPolling();
      stageList.value = [];
      loadingProgrammableStageIds.value = [];
      stageStore.setStageList([]);
      return [];
    }

    clearPollTimer();
    const seq = ++requestSeq;
    const prevHadDeploying = hasDeployingStage.value;
    const wasPolling = isPolling.value;

    isInFlight = true;
    if (!silent) {
      isLoading.value = true;
    }

    try {
      const response = await getStageList(targetGatewayId);
      if (!isRequestActive(seq, targetGatewayId)) {
        return stageList.value;
      }

      const rawList = (response || []) as IStageListItem[];
      const programmable = toValue(options.isProgrammableGateway);
      let nextList: IStageWithPaasInfo[];

      if (programmable) {
        const enriched = await enrichProgrammableStages(targetGatewayId, rawList, onlyChangedPaas, seq);
        if (!enriched) {
          return stageList.value;
        }
        nextList = enriched;
      }
      else {
        loadingProgrammableStageIds.value = [];
        nextList = rawList;
      }

      stageList.value = nextList;
      stageStore.setStageList(nextList);

      const nextHasDeploying = nextList.some(stage => isStageDeploying(stage, programmable));
      if (nextHasDeploying) {
        isPolling.value = true;
        scheduleNextPoll();
      }
      else {
        stopPolling();
        if (prevHadDeploying || wasPolling) {
          options.onDeployCompleted?.();
        }
      }

      return nextList;
    }
    finally {
      if (seq === requestSeq) {
        isInFlight = false;
        isLoading.value = false;
        loadingProgrammableStageIds.value = [];
      }
    }
  }

  /** 显式触发卡片指标刷新（与部署状态轮询分开调度） */
  function refreshMetrics() {
    metricsRefreshVersion.value += 1;
  }

  // 切换网关时立即作废旧请求、停轮询并拉取新网关环境列表
  watch(
    () => toValue(options.gatewayId),
    (nextGatewayId) => {
      stopPolling();
      requestSeq += 1;
      isInFlight = false;
      loadingProgrammableStageIds.value = [];
      stageList.value = [];
      stageStore.setStageList([]);
      stageStore.setDoing(false);

      if (nextGatewayId) {
        void refreshStages().catch(() => {
          stopPolling();
        });
      }
    },
    { immediate: true },
  );

  // 兜底：若网关详情晚于首轮环境列表到达并识别为可编程网关，仅补拉 PaaS 部署详情，不重复拉环境列表
  watch(
    () => toValue(options.isProgrammableGateway),
    async (programmable, prevProgrammable) => {
      const targetGatewayId = toValue(options.gatewayId);
      if (
        !programmable
        || prevProgrammable
        || !targetGatewayId
        || !stageList.value.length
        || isInFlight
      ) {
        return;
      }
      const needsEnrich = stageList.value.some(stage => Boolean(stage.publish_version) && !stage.paasInfo);
      if (!needsEnrich) {
        return;
      }

      const seq = ++requestSeq;
      isInFlight = true;
      try {
        const enriched = await enrichProgrammableStages(targetGatewayId, stageList.value, false, seq);
        if (!enriched) {
          return;
        }
        stageList.value = enriched;
        stageStore.setStageList(enriched);
        if (enriched.some(stage => isStageDeploying(stage, true))) {
          isPolling.value = true;
          scheduleNextPoll();
        }
      }
      catch {
        stopPolling();
      }
      finally {
        if (seq === requestSeq) {
          isInFlight = false;
          loadingProgrammableStageIds.value = [];
        }
      }
    },
  );

  // 切换缩略/详情模式时，若正在轮询则按新模式频率重排下一次轮询，不重新发起全量请求
  watch(
    () => toValue(options.mode),
    () => {
      if (isPolling.value && !isInFlight) {
        scheduleNextPoll();
      }
    },
  );

  // 发布日志抽屉上报 doing 状态变化时统一同步概览列表与轮询状态
  watch(
    () => stageStore.isDoing,
    (isDoing, prevIsDoing) => {
      if (isDoing === prevIsDoing || !toValue(options.gatewayId)) {
        return;
      }
      void refreshStages({
        silent: true,
        onlyChangedPaas: false,
      }).catch(() => {
        stopPolling();
      });
    },
  );

  onScopeDispose(() => {
    isDisposed = true;
    requestSeq += 1;
    stopPolling();
    stageStore.setDoing(false);
  });

  const readonlyStageList = computed(() => stageList.value);
  const readonlyLoadingProgrammableStageIds = computed(() => loadingProgrammableStageIds.value);

  return {
    stageList: readonlyStageList,
    isLoading: readonly(isLoading),
    isPolling: readonly(isPolling),
    hasDeployingStage,
    loadingProgrammableStageIds: readonlyLoadingProgrammableStageIds,
    metricsRefreshVersion: readonly(metricsRefreshVersion),
    refreshStages,
    refreshMetrics,
    stopPolling,
  };
}
