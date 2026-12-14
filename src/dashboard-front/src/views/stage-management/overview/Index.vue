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
  <div class="py-20px px-24px">
    <!-- 自定义头部 -->
    <TopBar
      v-model:mode="mode"
      :stage-id="stageId"
      :stage-list="stageList"
      @change-stage="handleStageIdChange"
      @created="handleStageCreated"
    />
    <CardMode
      v-if="mode === 'card-mode'"
      :stage-list="stageList"
      :is-loading="isLoading"
      :loading-programmable-stage-ids="loadingProgrammableStageIds"
      :metrics-refresh-version="metricsRefreshVersion"
      @updated="handleStageUpdated"
      @switch-mode="handleSwitchMode"
    />
    <DetailMode
      v-if="mode === 'detail-mode'"
      :stage-id="stageId"
      :stage-list="stageList"
      :deploy-completed-version="deployCompletedVersion"
      @updated="handleStageUpdated"
      @deleted="handleStageDeleted"
    />
  </div>
</template>

<script lang="ts" setup>
import { useGateway } from '@/stores/useGateway';
import { useStage } from '@/stores/useStage';
import TopBar from './components/TopBar.vue';
import CardMode from './card-mode/Index.vue';
import DetailMode from './detail-mode/Index.vue';
import { type OverviewMode, useStageOverview } from './hooks/use-stage-overview';

const route = useRoute();
const gatewayStore = useGateway();
const stageStore = useStage();

const mode = shallowRef<OverviewMode>('card-mode');
const stageId = shallowRef(0);
const deployCompletedVersion = shallowRef(0);

const gatewayId = computed(() => Number(route.params.id) || gatewayStore.apigwId);

const {
  stageList,
  isLoading,
  loadingProgrammableStageIds,
  metricsRefreshVersion,
  refreshStages,
  refreshMetrics,
} = useStageOverview({
  gatewayId,
  mode,
  isProgrammableGateway: () => gatewayStore.isProgrammableGateway,
  onDeployCompleted: () => {
    deployCompletedVersion.value += 1;
  },
});

const selectedStage = computed(() => stageList.value.find(item => item.id === stageId.value) ?? null);

watch(
  stageList,
  (list) => {
    if (!list.length) {
      stageId.value = 0;
      return;
    }
    if (!list.some(item => item.id === stageId.value)) {
      stageId.value = list[0].id;
    }
  },
  { immediate: true },
);

watch(
  selectedStage,
  (stage) => {
    stageStore.curStageData = stage ?? {
      id: null,
      name: '',
    };
  },
  { immediate: true },
);

const handleSwitchMode = (id: number) => {
  stageId.value = id;
  mode.value = 'detail-mode';
};

const handleStageIdChange = (id: number) => {
  stageId.value = id;
};

const handleStageUpdated = () => {
  void refreshStages({
    silent: true,
    onlyChangedPaas: false,
  }).catch(() => {
    // 异常由统一 HTTP 拦截器处理
  });
};

const handleStageCreated = async () => {
  const list = await refreshStages({
    silent: true,
    onlyChangedPaas: false,
  });
  const lastStage = list[list.length - 1];
  if (lastStage) {
    stageId.value = lastStage.id;
  }
};

const handleStageDeleted = () => {
  mode.value = 'card-mode';
  void refreshStages({
    silent: true,
    onlyChangedPaas: false,
  }).catch(() => {
    // 异常由统一 HTTP 拦截器处理
  });
};

defineExpose({
  refreshStages,
  refreshMetrics,
});
</script>
