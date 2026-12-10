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
  <div>
    <BkAlert
      v-if="gatewayStore.isProgrammableGateway"
      :title="t('可编程网关的环境由平台内置，不能修改和新增')"
      class="mb-24px"
      closable
    />
    <div>
      <BkLoading :loading="isLoading && !stageList.length">
        <div class="w-full" />
      </BkLoading>
      <div class="card-list">
        <template v-if="stageList.length">
          <StageCardItem
            v-for="stage in stageList"
            :key="stage.id"
            :loading="loadingProgrammableStageIds.includes(stage.id)"
            :stage="stage"
            @click="() => handleToDetail(stage)"
            @delist="() => handleStageUnlist(stage.id)"
            @publish="() => handleRelease(stage)"
            @check-log="() => showLogs(stage)"
          />
        </template>

        <div
          v-if="!gatewayStore.isProgrammableGateway && !isLoading"
          class="card-item add-stage"
          @click="handleAddStage"
        >
          <div class="flex flex-col add-stage-text">
            <AgIcon
              name="add-small"
              size="40"
            />
            <div>{{ t('新建环境') }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 新建/编辑环境 -->
    <CreateStage
      ref="stageSidesliderRef"
      @done="fetchStageList"
    />

    <!-- 发布普通网关的资源至环境 -->
    <ReleaseStageSlider
      ref="releaseStageRef"
      :current-assets="currentStage"
      @hidden="handleReleaseSuccess"
      @release-success="handleReleaseSuccess"
      @closed-on-publishing="handleSliderHideWhenPending"
    />

    <!-- 发布可编程网关的资源至环境 -->
    <ReleaseProgrammable
      ref="releaseProgrammableRef"
      :current-stage="currentStage!"
      @hidden="handleReleaseSuccess"
      @release-success="handleReleaseSuccess"
      @closed-on-publishing="handleSliderHideWhenPending"
    />

    <!-- 日志抽屉 -->
    <PublishEventSlider
      ref="logDetailsRef"
      :history-id="historyId"
      @release-doing="handleSliderHideWhenPending"
    />

    <!-- 可编程网关日志抽屉 -->
    <ReleaseProgrammableEvent
      ref="programmableEventSliderRef"
      :deploy-id="deployId"
      :history-id="historyId"
      :stage="currentStage"
      @retry="handleRetry"
      @hide-when-pending="handleSliderHideWhenPending"
    />
  </div>
</template>

<script setup lang="ts">
import StageCardItem from './components/StageCardItem.vue';
import { useGateway } from '@/stores/useGateway';
import { Message } from 'bkui-vue';
import { getStageList, updateStageStatus } from '@/services/source/gateway/stage';
import type { IStageListItem } from '@/types/stage';
import { getGatewayDetail } from '@/services/source/gateway/gateway';
import { getProgrammableStageDetail } from '@/services/source/gateway/programmable';
import { useTimeoutPoll } from '@vueuse/core';
import ReleaseStageSlider from '@/components/release/release-stage-slider/Index.vue';
import ReleaseProgrammable from '../components/ReleaseProgrammable.vue';
import CreateStage from '../components/CreateStage.vue';
import PublishEventSlider from '@/components/release/publish-event-slider/Index.vue';
import ReleaseProgrammableEvent from '../../components/ReleaseProgrammableEvent.vue';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import { popInfoBox } from '@/utils/pop-info-box';

type IPaasInfo = Awaited<ReturnType<typeof getProgrammableStageDetail>>;

interface ILocalStageItem extends IStageListItem { paasInfo?: IPaasInfo }

const emit = defineEmits<{
  'updated': [void]
  'switch-mode': [number]
}>();

const { t } = useI18n();
const route = useRoute();
const gatewayStore = useGateway();

const historyId = ref<number>();
const deployId = ref<string>();
const currentStage = ref<IStageListItem>();

const releaseStageRef = useTemplateRef('releaseStageRef');
const releaseProgrammableRef = useTemplateRef('releaseProgrammableRef');
const logDetailsRef = useTemplateRef('logDetailsRef');
const programmableEventSliderRef = useTemplateRef('programmableEventSliderRef');

// 当前网关基本信息
const basicInfoData = ref<IExtractApiReturn<typeof getGatewayDetail>>();

const stageList = ref<ILocalStageItem[]>([]);
const stageSidesliderRef = useTemplateRef('stageSidesliderRef');
const isLoading = ref(false);
const loadingProgrammableStageIds = ref<number[]>([]);

const {
  pause: pausePollingStages,
  resume: startPollingStages,
} = useTimeoutPoll(fetchStageList, 10000, { immediate: false });

// 网关id
const gatewayId = computed(() => Number(route.params.id));

watch(gatewayId, () => {
  setTimeout(() => {
    pausePollingStages();
    if (!gatewayId.value) {
      return;
    }
    fetchStageList();
    startPollingStages();
  });
}, { immediate: true });

async function fetchStageList() {
  isLoading.value = true;
  const response = await getStageList(gatewayId.value);
  const _stageList = response as ILocalStageItem[] || [];

  // 获取可编程网关的 stage 详情
  if (basicInfoData.value?.kind === 1) {
    const tasks: (ReturnType<typeof getProgrammableStageDetail> | Promise<undefined>)[] = [];

    for (const stage of _stageList) {
      if (stage.publish_version) {
        tasks.push(getProgrammableStageDetail(gatewayId.value, stage.id));
        loadingProgrammableStageIds.value.push(stage.id);
      }
      else {
        tasks.push(Promise.resolve(undefined));
        const index = loadingProgrammableStageIds.value.findIndex((id: number) => id === stage.id);
        if (index !== -1) {
          loadingProgrammableStageIds.value.splice(index, 1);
        }
      }
    }

    const responses = await Promise.all(tasks);

    for (let i = 0; i < _stageList.length; i++) {
      _stageList[i].paasInfo = responses[i];
    }
    loadingProgrammableStageIds.value = [];
  }
  stageList.value = _stageList || [];
  isLoading.value = false;

  // 所有环境都不是 doing 或 pending 状态时，暂停轮询
  if (stageList.value.every((stage: ILocalStageItem) => {
    let _status = '';
    if (stage.paasInfo?.latest_deployment?.status) {
      _status = stage?.paasInfo.latest_deployment.status;
    }
    else if (stage.paasInfo?.status) {
      _status = stage.paasInfo.status;
    }
    else if (stage.release?.status) {
      _status = stage.release.status;
    }
    return _status !== 'doing' && _status !== 'pending';
  })) {
    pausePollingStages();
  }
}

// 环境详情
const handleToDetail = (stage: IStageListItem) => {
  if (isLoading.value) {
    return;
  }
  emit('switch-mode', stage.id);
};

// 发布资源
const handleRelease = async (stage: IStageListItem) => {
  currentStage.value = stage;
  // 普通网关
  if (!gatewayStore.isProgrammableGateway) {
    releaseStageRef.value?.showReleaseSideslider();
  }
  else {
    // 可编程网关
    releaseProgrammableRef.value?.showReleaseSideslider();
  }
};

// 发布成功
const handleReleaseSuccess = () => {
  // await mitt.emit('get-environment-list-data', loading);
  emit('updated');
  fetchStageList();
};

// 查看日志
const showLogs = (stage: ILocalStageItem) => {
  currentStage.value = stage;
  // 普通网关
  if (!gatewayStore.isProgrammableGateway) {
    deployId.value = undefined;
    historyId.value = stage.publish_id;
    logDetailsRef.value?.showSideslider();
  }
  else {
    // 可编程网关
    historyId.value = undefined;
    if (stage.paasInfo?.latest_deployment?.deploy_id) {
      deployId.value = stage.paasInfo.latest_deployment.deploy_id;
    }
    else {
      deployId.value = stage.paasInfo?.deploy_id;
    }
    programmableEventSliderRef.value?.showSideslider();
  }
};

// 下架环境
const handleStageUnlist = async (id: number) => {
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认下架环境？'),
    subTitle: t('可能会导致正在使用该接口的服务异常，请确认'),
    confirmText: t('确认'),
    cancelText: t('取消'),
    onConfirm: async () => {
      const data = { status: 0 };
      await updateStageStatus(gatewayId.value, id, data);
      Message({
        message: t('下架成功'),
        theme: 'success',
      });
      emit('updated');
      // 获取网关列表
      await fetchStageList();
      startPollingStages();
    },
  });
};

const handleAddStage = () => {
  stageSidesliderRef.value?.handleShowSideslider('add');
};

// 获取网关基本信息
const getBasicInfo = async (id: number) => {
  basicInfoData.value = await getGatewayDetail(id);
};

const handleRetry = async () => {
  await fetchStageList();
  releaseProgrammableRef.value?.showReleaseSideslider();
};

const handleSliderHideWhenPending = () => {
  pausePollingStages();
  fetchStageList();
  startPollingStages();
};

onBeforeMount(() => {
  getBasicInfo(gatewayId.value);
});

onUnmounted(() => {
  pausePollingStages();
});

</script>

<style lang="scss" scoped>
.card-list {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 18px;
}

@media screen and (max-width: 1919px) {
  .card-list {
    grid-template-columns: repeat(2, 1fr);
  }
}

.card-item {
  height: 238px;
  padding: 0 24px;
  font-size: var(--ag-font-size-xs);
  background: var(--ag-bg-surface);
  border-radius: var(--ag-radius-sm);
  box-shadow: var(--ag-shadow-card);

  &:hover {
    box-shadow: var(--ag-shadow-elevated);
  }

  &.add-stage {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 100%;
    cursor: pointer;

    .add-stage-text {
      color: var(--ag-text-muted);

      i {
        font-size: 40px;
      }

      &:hover {
        color: var(--ag-color-primary);
        cursor: pointer;
      }
    }
  }

  .dot {
    width: 8px;
    height: 8px;
    cursor: pointer;
    border-radius: var(--ag-radius-full);

    &.success {
      background: var(--ag-color-success-light);
      border: 1px solid #3fc06d;
    }

    &.unreleased {
      background: var(--ag-bg-hover);
      border: 1px solid var(--ag-border-color-strong);
    }

    &.delist {
      background: var(--ag-bg-hover);
      border: 1px solid var(--ag-border-color-strong);
    }

    &.failure {
      background: var(--ag-color-danger-light);
      border: 1px solid var(--ag-color-danger);
    }
  }
}
</style>
