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
  <div class="detail-mode">
    <BkAlert
      v-if="currentStage?.status === 0 && currentStage?.release.status !== 'unreleased'"
      theme="warning"
      :title="t('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布')"
      class="mb-16px"
    />
    <BkAlert
      v-if="gatewayStore.isProgrammableGateway"
      :title="t('可编程网关的环境由平台内置，不能修改和新增')"
      class="mb-24px"
      closable
    />
    <BkLoading :loading="isStageLoading">
      <section class="stage-info">
        <div
          class="stage-name"
          :class="[currentStage?.release.status === 'unreleased' ? 'no-release' : '']"
        >
          <template v-if="currentStage?.release.status === 'unreleased'">
            <span class="no-release-label">{{ t('未发布') }}</span>
            <span class="no-release-label">{{ t('未发布') }}</span>
            <span class="no-release-dot" />
          </template>
          <span class="name">
            {{ currentStage?.name || '--' }}
          </span>
        </div>
        <div class="info">
          <div class="column">
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('访问地址')}：` }}
              </div>
              <div class="value url">
                <p
                  v-bk-tooltips="{ content: getStageAddress(currentStage?.name) }"
                  class="link"
                >
                  {{ getStageAddress(currentStage?.name) || '--' }}
                </p>
                <AgCopyButton
                  v-if="getStageAddress(currentStage?.name)"
                  :source="getStageAddress(currentStage?.name)"
                />
              </div>
            </div>
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('当前资源版本')}：` }}
              </div>
              <div class="value">
                <span
                  v-if="currentStage?.release.status === 'unreleased'"
                  class="unreleased-tag"
                >
                  --
                </span>
                <span v-else>{{ currentStage?.resource_version.version || '--' }}</span>
                <BkTag
                  v-if="[getStageStatus(currentStage), currentStage?.release?.status].includes('doing')"
                  class="ml-8px h-16px text-10px"
                  theme="info"
                >
                  {{ currentStage?.publish_version }} {{ t('发布中') }}
                </BkTag>
              </div>
            </div>
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('描述')}：` }}
              </div>
              <div class="value">
                {{ currentStage?.description || '--' }}
              </div>
            </div>
          </div>
          <div class="column">
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('发布人')}：` }}
              </div>
              <div class="value">
                <span v-if="!featureFlagStore.isEnableDisplayName">{{ currentStage?.release.created_by || '--' }}</span>
                <span v-else><bk-user-display-name :user-id="currentStage?.release.created_by" /></span>
              </div>
            </div>
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('发布时间')}：` }}
              </div>
              <div class="value">
                {{ currentStage?.release.created_time || '--' }}
              </div>
            </div>
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('创建时间')}：` }}
              </div>
              <div class="value">
                {{ currentStage?.created_time || '--' }}
              </div>
            </div>
          </div>
        </div>
        <div class="operate">
          <div class="line" />
          <BkButton
            v-if="gatewayStore.currentGateway?.status === 0"
            v-bk-tooltips="{ content: t('当前网关已停用，如需使用，请先启用'), delay: 300 }"
            class="mr-10px"
            disabled
            theme="primary"
          >
            {{ t('发布资源') }}
          </BkButton>
          <BkButton
            v-else
            v-bk-tooltips="{
              content: isPublishDisabled
                ? t('当前有版本正在发布，请稍后再操作')
                : (currentStage?.publish_validate_msg || '--'),
              disabled: !isPublishDisabled
            }"
            theme="primary"
            class="mr-10px"
            :disabled="!!currentStage?.publish_validate_msg || getStageStatus(currentStage) === 'doing'"
            @click="handleRelease"
          >
            {{ t('发布资源') }}
          </BkButton>
          <BkButton
            v-if="!gatewayStore.isProgrammableGateway"
            v-bk-tooltips="{
              content: t('当前有版本正在发布，请稍后再操作'),
              disabled: getStageStatus(currentStage) !== 'doing'
            }"
            class="mr-10px"
            :disabled="getStageStatus(currentStage) === 'doing'"
            @click="handleEditStage"
          >
            {{ t('编辑') }}
          </BkButton>
          <BkDropdown
            v-model:is-show="showDropdown"
            trigger="click"
          >
            <BkButton
              class="more-action-btn"
              @click="showDropdown = true"
            >
              <AgIcon
                name="gengduo"
                size="16"
              />
            </BkButton>
            <template #content>
              <BkDropdownMenu ext-cls="stage-more-actions">
                <BkDropdownItem
                  v-bk-tooltips="
                    currentStage?.release.status === 'unreleased' ?
                      t('尚未发布，不可下架') :
                      currentStage?.status === 0 && currentStage?.release.status !== 'unreleased' ?
                        t('已下架') :
                        t('下架环境')"
                  :ext-cls="currentStage?.status !== 1 ? 'disabled' : ''"
                  @click="currentStage?.status === 1 ? handleStageUnlist() : void 0"
                >
                  {{ t('下架') }}
                </BkDropdownItem>
                <BkDropdownItem
                  v-if="!gatewayStore.isProgrammableGateway"
                  v-bk-tooltips="currentStage?.status === 1 ? t('环境下架后，才能删除') : t('删除环境')"
                  :ext-cls="currentStage?.status !== 0 ? 'disabled' : ''"
                  @click="currentStage?.status === 0 ? handleStageDelete() : void 0"
                >
                  {{ t('删除') }}
                </BkDropdownItem>
              </BkDropdownMenu>
            </template>
          </BkDropdown>
        </div>
      </section>
    </BkLoading>
    <div class="mt-15px">
      <BkAlert
        v-if="gatewayStore.isProgrammableGateway"
        class="mb-15px"
      >
        <template #title>
          <div>
            <span>{{ t('可编程网关的配置信息（如后端服务、插件配置、变量配置等）均在代码仓库中声明。') }}</span>
            <BkButton
              text
              theme="primary"
              @click="handleDevGuideClick"
            >
              {{ t('查看开发指南') }}
            </BkButton>
          </div>
        </template>
      </BkAlert>
      <BkAlert
        v-else
        class="mb-15px"
        theme="warning"
      >
        <template #title>
          <div>
            {{ t('修改环境的配置信息（含后端服务配置、插件配置、变量配置）后，会') }}<span
              class="warning-emphasis"
            >{{ t('立即在线上环境生效，请谨慎操作') }}</span>
          </div>
        </template>
      </BkAlert>
    </div>
    <div class="tab-wrapper">
      <BkTab
        v-model:active="active"
        type="card-tab"
        @change="handleTabChange"
      >
        <BkTabPanel
          v-for="item in panels"
          :key="item.name"
          :name="item.name"
          :label="item.label"
          render-directive="if"
        >
          <component
            :is="componentMap[item.name as keyof typeof componentMap]"
            ref="tabComponentRefs"
            :stage-address="getStageAddress(currentStage?.name)"
            :version-id="currentStage?.resource_version?.id"
            :stage-id="stageId"
            :stage="currentStage"
          />
        </BkTabPanel>
      </BkTab>
    </div>

    <!-- 新建/编辑环境 -->
    <CreateStage
      ref="stageSidesliderRef"
      :stage-id="stageId"
      @done="handleCreateStageDone"
    />

    <!-- 发布普通网关的资源至环境 -->
    <ReleaseStageSlider
      ref="releaseStageRef"
      :current-assets="currentStage"
      @release-success="handleReleaseSuccess"
      @closed-on-publishing="handleClosedOnPublishing"
    />

    <!-- 发布可编程网关的资源至环境 -->
    <ReleaseProgrammable
      ref="releaseProgrammableRef"
      :current-stage="currentStage!"
      @hidden="handleReleaseSuccess"
      @release-success="handleReleaseSuccess"
      @closed-on-publishing="handleClosedOnPublishing"
    />
  </div>
</template>

<script setup lang="ts">
import { Message } from 'bkui-vue';
import { getStageStatus } from '@/utils/stage-status';
import { getProgrammableStageDetail } from '@/services/source/gateway/programmable';
import {
  deleteStage,
  getStageDetail,
  getStageList,
  updateStageStatus,
} from '@/services/source/gateway/stage';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { useStage } from '@/stores/useStage';
import { popInfoBox } from '@/utils/pop-info-box';
import { useTimeoutPoll } from '@vueuse/core';
import ReleaseProgrammable from '../components/ReleaseProgrammable.vue';
import CreateStage from '../components/CreateStage.vue';
import ReleaseStageSlider from '@/components/release/release-stage-slider/Index.vue';
import ResourceInfo from './components/ResourceInfo.vue';
import PluginManagement from './components/PluginManagement.vue';
import VarManagement from './components/VarManagement.vue';
import type { IExtractApiReturn } from '@/services/types/utils.ts';

type IPaasInfo = IExtractApiReturn<typeof getProgrammableStageDetail>;

type IStageListItem = IExtractApiReturn<typeof getStageList>[number];

interface ILocalStageItem extends IStageListItem { paasInfo?: IPaasInfo }

interface ILocalStageDetail extends IExtractApiReturn<typeof getStageDetail> { paasInfo?: IPaasInfo }

interface IProps { stageId: number }

const { stageId } = defineProps<IProps>();

const emit = defineEmits<{
  updated: [void]
  deleted: [void]
}>();

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const gatewayStore = useGateway();
const envStore = useEnv();
const featureFlagStore = useFeatureFlag();
const stageStore = useStage();
const {
  pause: pausePollingStages,
  resume: startPollingStages,
} = useTimeoutPoll(fetchStageList, 3 * 1000, { immediate: false });

const stageList = ref<ILocalStageItem[]>([]);
const loadingProgrammableStageIds = ref<number[]>([]);
// 当前环境信息
const currentStage = ref<ILocalStageDetail>();
const releaseStageRef = useTemplateRef('releaseStageRef');
const releaseProgrammableRef = useTemplateRef('releaseProgrammableRef');
const stageSidesliderRef = useTemplateRef('stageSidesliderRef');
// eslint-disable-next-line vue/prefer-use-template-ref -- v-for 列表引用保留 ref
const tabComponentRefs = ref();

const showDropdown = ref(false);

// 当前激活name
const active = ref('resourceInfo');

// 正在执行下架的环境锁（按 网关 ID:环境 ID 隔离，避免跨环境误拦截或误释放）
const pendingUnlistKeys = new Set<string>();
const isStageLoading = ref(false);

// tab 选项卡
const panels = [
  {
    name: 'resourceInfo',
    label: t('资源信息'),
  },
  {
    name: 'pluginManagement',
    label: t('插件管理'),
  },
  {
    name: 'varManagement',
    label: t('变量管理'),
  },
];

const componentMap = {
  resourceInfo: ResourceInfo,
  pluginManagement: PluginManagement,
  varManagement: VarManagement,
};

// 网关id
const gatewayId = computed(() => Number(route.params.id));

const publishStatus = computed(() => {
  if (!currentStage.value) {
    return '';
  }
  // 未发布
  if (currentStage.value?.status === 0 || currentStage.value?.release?.status === 'unreleased') {
    return 'unreleased';
  }
  return currentStage.value?.release?.status;
});

// 发布资源是否禁用
const isPublishDisabled = computed(() => {
  return ['doing', 'pending'].includes(publishStatus.value);
});

watch(
  () => stageId,
  async () => {
    if (stageId) {
      currentStage.value = await getStageDetail(gatewayId.value, stageId);
    }
  },
  { immediate: true },
);

watch(
  () => route.query,
  () => {
    if (route.query.tab) {
      active.value = route.query.tab as string;
    }
  },
  { immediate: true },
);

watch(() => stageStore.isDoing, (isPending: boolean) => {
  if (isPending) {
    setPollingStatus();
  }
  else {
    pausePollingStages();
    emit('updated');
  }
}, { deep: true });

watch(() => gatewayStore.currentGateway?.id, () => {
  pausePollingStages();
  if (gatewayStore.currentGateway?.id) {
    setRefreshPolling();
  }
}, { immediate: true });

// 监听刷新页面，切换stage后是否存在doing
watch(() => active.value, () => {
  setRefreshPolling();
}, { deep: true });

async function fetchStageList() {
  const response = await getStageList(gatewayId.value);
  stageList.value = response as ILocalStageItem[] || [];
  if (stageList.value.length) {
    // 获取可编程网关的 stage 详情
    if (gatewayStore.isProgrammableGateway) {
      const tasks: (ReturnType<typeof getProgrammableStageDetail> | Promise<undefined>)[] = [];
      for (const stage of stageList.value) {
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

      const taskList = await Promise.all(tasks);

      for (let i = 0; i < stageList.value.length; i++) {
        stageList.value[i].paasInfo = taskList[i];
      }
      loadingProgrammableStageIds.value = [];
    }
    // 所有环境都不是 doing 或 pending 状态时，暂停轮询
    const isComplete = stageList.value.every((stage: ILocalStageItem) => {
      const publishStatus = stage?.paasInfo?.latest_deployment?.status
        || stage?.paasInfo?.status || stage?.release?.status;
      return !['doing', 'pending'].includes(publishStatus);
    });
    const curData = stageList.value.find((stage: ILocalStageItem) => stage.id === Number(stageId));
    if (curData) {
      currentStage.value = {
        ...currentStage.value,
        ...curData,
      };
    }
    stageStore.setStageList(stageList.value);
    if (isComplete) {
      emit('updated');
      // 列表轮询任务队列完成后抛出事件变更信息
      tabComponentRefs.value?.forEach((component: InstanceType<typeof ResourceInfo>) => {
        component.reload?.();
      });
      pausePollingStages();
    }
  }
}

function setRefreshPolling() {
  // 刷新页面后如果没找到doing项，不需要开启轮询
  if (!stageList.value?.length) {
    getStageList(gatewayId.value).then((res) => {
      if (res?.length) {
        const isDoing = res.some(st => ['doing'].includes(st?.release?.status));
        if (isDoing) {
          startPollingStages();
        }
        else {
          emit('updated');
        }
      }
    });
  }
}

// 轮询stage列表发布状态
const setPollingStatus = async () => {
  // 首先先抛出事件发通知，进行第一次doing状态变更
  emit('updated');
  startPollingStages();
};

// 发布成功，重新请求环境详情
const handleReleaseSuccess = () => {
  handleClosedOnPublishing();
};

// 处理在版本还在发布时关闭抽屉的情况（刷新 stage 状态）
const handleClosedOnPublishing = async () => {
  currentStage.value = await getStageDetail(gatewayId.value, stageId);
  setPollingStatus();
};

// 选项卡切换
const handleTabChange = (name: string) => {
  active.value = name;
  // 更新query参数
  router.push({ query: { tab: name } });
};

// 发布资源
const handleRelease = () => {
  // 普通网关
  if (gatewayStore.currentGateway?.kind !== 1) {
    releaseStageRef.value?.showReleaseSideslider();
  }
  else {
    // 可编程网关
    releaseProgrammableRef.value?.showReleaseSideslider();
  }
};

// 下架环境
const handleStageUnlist = () => {
  showDropdown.value = false;
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认下架环境？'),
    subTitle: t('可能会导致正在使用该接口的服务异常，请确认'),
    confirmText: t('确认'),
    cancelText: t('取消'),
    onConfirm: async () => {
      if (!currentStage.value) {
        return;
      }
      const targetGatewayId = gatewayId.value;
      const targetStageId = currentStage.value.id;
      const lockKey = `${targetGatewayId}:${targetStageId}`;
      if (pendingUnlistKeys.has(lockKey)) {
        return;
      }
      pendingUnlistKeys.add(lockKey);
      const data = { status: 0 };
      try {
        await updateStageStatus(targetGatewayId, targetStageId, data);
        Message({
          message: t('下架成功'),
          theme: 'success',
        });
        // 获取网关列表
        if (gatewayId.value === targetGatewayId) {
          emit('updated');
        }
        if (gatewayId.value === targetGatewayId && stageId === targetStageId) {
          const detail = await getStageDetail(targetGatewayId, targetStageId);
          if (gatewayId.value === targetGatewayId && stageId === targetStageId) {
            currentStage.value = detail;
            tabComponentRefs.value?.forEach((component: InstanceType<typeof ResourceInfo>) => {
              component.reload?.();
            });
          }
        }
      }
      finally {
        pendingUnlistKeys.delete(lockKey);
        showDropdown.value = false;
      }
    },
  });
};

// 删除环境
const handleStageDelete = async () => {
  showDropdown.value = false;
  if (currentStage.value!.name === 'prod') {
    return Message({
      message: t('prod 环境不可删除'),
      theme: 'warning',
    });
  }
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认删除吗？'),
    confirmText: t('确认删除'),
    confirmButtonTheme: 'primary',
    contentAlign: 'left',
    showContentBgColor: false,
    onConfirm: async () => {
      await deleteStage(gatewayId.value, currentStage.value!.id);
      Message({
        message: t('删除成功'),
        theme: 'success',
      });
      // 获取网关列表
      // await mitt.emit('rerun-init', {
      //   isUpdate: false,
      //   isDelete: true,
      // });
      emit('deleted');
      // 切换前一个环境, 并且不需要获取当前环境详情
      // await mitt.emit('switch-stage', true);
    },
  });
};

// 编辑环境
const handleEditStage = () => {
  stageSidesliderRef.value?.handleShowSideslider('edit');
};

const handleCreateStageDone = async () => {
  currentStage.value = await getStageDetail(gatewayId.value, stageId);
  setPollingStatus();
};

// 访问地址
const getStageAddress = (name?: string) => {
  if (!name) return '';

  const keys: Record<string, string> = {
    api_name: gatewayStore.currentGateway?.name || '',
    stage_name: name,
    resource_path: '',
  };

  let url = envStore.env.BK_API_RESOURCE_URL_TMPL;
  for (const name of Object.keys(keys)) {
    url = url?.replace(`{${name}}`, () => keys[name]);
  }
  return url;
};

const handleDevGuideClick = () => {
  const lang = gatewayStore.currentGateway?.extra_info?.language || 'python';
  if (lang === 'python') {
    window.open('https://github.com/TencentBlueKing/bk-apigateway-framework/blob/master/docs/python.md');
  }
  else {
    window.open('https://github.com/TencentBlueKing/bk-apigateway-framework/blob/master/docs/golang.md');
  }
};

</script>

<style lang="scss" scoped>
.detail-mode {
  min-width: calc(1280px - 260px);
  font-size: var(--ag-font-size-xs);

  .stage-info {
    display: flex;
    min-height: 128px;
    padding: 24px;
    background: var(--ag-bg-surface);
    box-shadow: var(--ag-shadow-card);

    .stage-name {
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      width: 120px;
      height: 96px;
      margin-right: 35px;
      background-color: var(--ag-color-primary-lighter);
      border-radius: var(--ag-radius-sm);

      &.no-release {
        background-color: var(--ag-bg-hover);

        .name {
          color: var(--ag-text-muted);
        }
      }

      .no-release-dot {
        width: 8px;
        height: 8px;
        margin-right: 2px;
        background: var(--ag-bg-hover);
        border: 1px solid var(--ag-border-color-strong);
        border-radius: var(--ag-radius-full);
      }

      .no-release-label {
        position: absolute;
        top: 3px;
        left: 3px;
        padding: 2px 6px;
        font-size: var(--ag-font-size-xs);
        color: var(--ag-text-regular);
        background-color: var(--ag-bg-subtle);
        border-radius: var(--ag-radius-sm);
      }
    }

    .name {
      display: inline-block;
      padding: 0 3px;
      overflow: hidden;
      text-overflow: ellipsis;
      font-size: var(--ag-font-size-md);
      font-weight: 700;
      color: var(--ag-color-primary);
      white-space: nowrap;
    }
  }

  .info {
    display: flex;

    .column {
      &:first-child {
        margin-right: 80px;
      }
    }

    .apigw-form-item {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      line-height: 32px;
      color: var(--ag-text-regular);

      .value {
        max-width: 220px;
        color: var(--ag-text-primary);

        &.url {
          display: flex;
          align-items: center;
          max-width: 200px;

          .link {
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
          }

          i {
            padding: 3px;
            margin-left: 3px;
            font-size: var(--ag-font-size-xs);
            color: var(--ag-color-primary);
            cursor: pointer;
          }
        }
      }

      .unreleased-tag {
        display: inline-block;
        padding: 2px 5px;
        font-size: 10px;
        line-height: 1;
        border-radius: var(--ag-radius-sm);
      }
    }
  }

  .operate {
    display: flex;
    margin-left: 40px;

    .line {
      width: 1px;
      height: 32px;
      margin-right: 20px;
      background: var(--ag-border-color);
    }
  }
}

.tab-wrapper {
  font-size: var(--ag-font-size-base);
  background: var(--ag-bg-surface);
  border-radius: 0 0 var(--ag-radius-sm) var(--ag-radius-sm);
  box-shadow: var(--ag-shadow-card);

  :deep(.bk-tab-panel) {
    min-height: 420px;
  }

  :deep(.bk-tab-content) {
    padding: 24px;
  }
}

.stage-more-actions {
  :deep(.disabled) {
    color: var(--ag-text-disabled) !important;
    cursor: not-allowed;
    background-color: var(--ag-bg-surface) !important;
    border-color: var(--ag-border-color) !important;
  }
}

.more-action-btn {
  padding: 5px 7px;

  i {
    font-size: var(--ag-font-size-md);
    transform: rotate(90deg);
  }
}

.warning-emphasis {
  color: red;
}
</style>
