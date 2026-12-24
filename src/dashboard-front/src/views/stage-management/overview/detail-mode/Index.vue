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
      v-if="displayStage?.status === 0 && displayStage?.release.status !== 'unreleased'"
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
          :class="[displayStage?.release.status === 'unreleased' ? 'no-release' : '']"
        >
          <template v-if="displayStage?.release.status === 'unreleased'">
            <span class="no-release-label">{{ t('未发布') }}</span>
            <span class="no-release-label">{{ t('未发布') }}</span>
            <span class="no-release-dot" />
          </template>
          <span class="name">
            {{ displayStage?.name || '--' }}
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
                  v-bk-tooltips="{ content: getStageAddress(displayStage?.name) }"
                  class="link"
                >
                  {{ getStageAddress(displayStage?.name) || '--' }}
                </p>
                <AgCopyButton
                  v-if="getStageAddress(displayStage?.name)"
                  :source="getStageAddress(displayStage?.name)"
                />
              </div>
            </div>
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('当前资源版本')}：` }}
              </div>
              <div class="value">
                <span
                  v-if="displayStage?.release.status === 'unreleased'"
                  class="unreleased-tag"
                >
                  --
                </span>
                <span v-else>{{ displayStage?.resource_version.version || '--' }}</span>
                <BkTag
                  v-if="displayStageStatus === 'doing'"
                  class="ml-8px h-16px text-10px"
                  theme="info"
                >
                  {{
                    displayStage?.paasInfo?.latest_deployment?.version || displayStage?.publish_version
                  }} {{ t('发布中') }}
                </BkTag>
              </div>
            </div>
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('描述')}：` }}
              </div>
              <div class="value">
                {{ displayStage?.description || '--' }}
              </div>
            </div>
          </div>
          <div class="column">
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('发布人')}：` }}
              </div>
              <div class="value">
                <span v-if="!featureFlagStore.isEnableDisplayName">{{ displayStage?.release.created_by || '--' }}</span>
                <span v-else><bk-user-display-name :user-id="displayStage?.release.created_by" /></span>
              </div>
            </div>
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('发布时间')}：` }}
              </div>
              <div class="value">
                {{ displayStage?.release.created_time || '--' }}
              </div>
            </div>
            <div class="apigw-form-item">
              <div class="label">
                {{ `${t('创建时间')}：` }}
              </div>
              <div class="value">
                {{ displayStage?.created_time || '--' }}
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
                : (displayStage?.publish_validate_msg || '--'),
              disabled: !isPublishDisabled
            }"
            theme="primary"
            class="mr-10px"
            :disabled="!!displayStage?.publish_validate_msg || displayStageStatus === 'doing'"
            @click="handleRelease"
          >
            {{ t('发布资源') }}
          </BkButton>
          <BkButton
            v-if="!gatewayStore.isProgrammableGateway"
            v-bk-tooltips="{
              content: t('当前有版本正在发布，请稍后再操作'),
              disabled: displayStageStatus !== 'doing'
            }"
            class="mr-10px"
            :disabled="displayStageStatus === 'doing'"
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
                    displayStage?.release.status === 'unreleased' ?
                      t('尚未发布，不可下架') :
                      displayStage?.status === 0 && displayStage?.release.status !== 'unreleased' ?
                        t('已下架') :
                        t('下架环境')"
                  :ext-cls="displayStage?.status !== 1 ? 'disabled' : ''"
                  @click="displayStage?.status === 1 ? handleStageUnlist() : void 0"
                >
                  {{ t('下架') }}
                </BkDropdownItem>
                <BkDropdownItem
                  v-if="!gatewayStore.isProgrammableGateway"
                  v-bk-tooltips="displayStage?.status === 1 ? t('环境下架后，才能删除') : t('删除环境')"
                  :ext-cls="displayStage?.status !== 0 ? 'disabled' : ''"
                  @click="displayStage?.status === 0 ? handleStageDelete() : void 0"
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
            {{ t('修改环境的配置信息（含后端服务配置、插件配置、变量配置）后，') }}<span
              class="warning-emphasis"
            >{{ t('会立即在线上环境生效，请谨慎操作') }}</span>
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
            :stage-address="getStageAddress(displayStage?.name)"
            :version-id="displayStage?.resource_version?.id"
            :stage-id="stageId"
            :stage="displayStage"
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
      :current-assets="displayStage"
      @release-success="handleReleaseSuccess"
      @closed-on-publishing="handleClosedOnPublishing"
    />

    <!-- 发布可编程网关的资源至环境 -->
    <ReleaseProgrammable
      ref="releaseProgrammableRef"
      :current-stage="displayStage!"
      @release-success="handleReleaseSuccess"
      @closed-on-publishing="handleClosedOnPublishing"
    />
  </div>
</template>

<script setup lang="ts">
import { openExternalLink } from '@/utils/safe-open';
import { Message } from 'bkui-vue';
import { getStageStatus } from '@/utils/stage-status';
import {
  deleteStage,
  getStageDetail,
  updateStageStatus,
} from '@/services/source/gateway/stage';
import type { IStageDetailWithPaasInfo, IStageWithPaasInfo } from '@/types/stage';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { popInfoBox } from '@/utils/pop-info-box';
import ReleaseProgrammable from '../components/ReleaseProgrammable.vue';
import CreateStage from '../components/CreateStage.vue';
import ReleaseStageSlider from '@/components/release/release-stage-slider/Index.vue';
import ResourceInfo from './components/ResourceInfo.vue';
import PluginManagement from './components/PluginManagement.vue';
import VarManagement from './components/VarManagement.vue';

interface IProps {
  stageId: number
  stageList?: IStageWithPaasInfo[]
  stageListVersion?: number
  deployCompletedVersion?: number
}

const {
  stageId,
  stageList = [],
  stageListVersion = 0,
  deployCompletedVersion = 0,
} = defineProps<IProps>();

const emit = defineEmits<{
  updated: [force?: boolean]
  deleted: [void]
}>();

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const gatewayStore = useGateway();
const envStore = useEnv();
const featureFlagStore = useFeatureFlag();

// 当前环境详情及其对应的共享列表快照版本，用于避免旧列表覆盖刚取回的最新详情
const currentStage = ref<IStageDetailWithPaasInfo>();
const detailListVersion = shallowRef(0);
let detailRequestSeq = 0;

const releaseStageRef = useTemplateRef('releaseStageRef');
const releaseProgrammableRef = useTemplateRef('releaseProgrammableRef');
const stageSidesliderRef = useTemplateRef('stageSidesliderRef');
// eslint-disable-next-line vue/prefer-use-template-ref -- v-for 列表引用保留 ref
const tabComponentRefs = ref();

const showDropdown = shallowRef(false);

// 当前激活name
const active = shallowRef('resourceInfo');

// 正在执行下架的环境锁（按 网关 ID:环境 ID 隔离，避免跨环境误拦截或误释放）
const pendingUnlistKeys = new Set<string>();
const isStageLoading = shallowRef(false);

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

// 网关id（与概览入口及其他视图保持一致）
const gatewayId = computed(() => Number(route.params.id) || gatewayStore.apigwId);

// 从概览共享列表中查找当前环境，同步部署轮询带来的最新状态与可编程 PaaS 信息
const stageFromList = computed(() => stageList.find(stage => stage.id === Number(stageId)));

// 仅当共享列表在当前详情拉取之后产生新快照（例如轮询更新）时，才以列表部署状态覆盖详情
const isListNewerThanDetail = computed(() => stageListVersion > detailListVersion.value);

const displayStage = computed<IStageDetailWithPaasInfo | undefined>(() => {
  const detail = currentStage.value;
  const listStage = stageFromList.value;
  if (!detail || detail.id !== Number(stageId)) {
    return listStage;
  }
  if (!listStage || listStage.id !== detail.id) {
    return detail;
  }
  if (!isListNewerThanDetail.value) {
    // 刚通过详情接口拿回最新结果（如编辑、下架或关闭发布抽屉），保留详情字段仅补齐 paasInfo
    return {
      ...detail,
      paasInfo: listStage.paasInfo ?? detail.paasInfo,
    };
  }
  // 列表快照晚于当前详情时，同步列表的部署/运行状态字段
  return {
    ...detail,
    status: listStage.status,
    release: listStage.release,
    resource_version: listStage.resource_version,
    publish_id: listStage.publish_id,
    publish_version: listStage.publish_version,
    publish_validate_msg: listStage.publish_validate_msg,
    new_resource_version: listStage.new_resource_version,
    paasInfo: listStage.paasInfo ?? detail.paasInfo,
  };
});

const displayStageStatus = computed(() => getStageStatus(displayStage.value, gatewayStore.isProgrammableGateway));

// 发布资源是否禁用
const isPublishDisabled = computed(() => displayStageStatus.value === 'doing');

/** 获取并校验与当前 stageId 一致的操作目标，避免展示与破坏性操作目标错位 */
function getValidatedTargetStage(): IStageDetailWithPaasInfo | null {
  const target = displayStage.value;
  if (!target || target.id !== Number(stageId)) {
    return null;
  }
  return target;
}

/** 拉取指定环境详情，仅当返回时仍处于同一网关、同一环境且为最新请求才回写 */
async function fetchStageDetailIfCurrent(
  targetGatewayId: number,
  targetStageId: number,
  isActive: () => boolean = () => true,
): Promise<IStageDetailWithPaasInfo | null> {
  if (!targetGatewayId || !targetStageId) {
    return null;
  }
  const seq = ++detailRequestSeq;
  const detail = await getStageDetail(targetGatewayId, targetStageId);
  if (
    !isActive()
    || seq !== detailRequestSeq
    || gatewayId.value !== targetGatewayId
    || Number(stageId) !== targetStageId
  ) {
    return null;
  }
  currentStage.value = detail;
  detailListVersion.value = stageListVersion;
  return detail;
}

watch(
  () => stageId,
  async (targetStageId) => {
    let activeRequest = true;
    onWatcherCleanup(() => {
      activeRequest = false;
    });
    // 切换环境时立即清空上一环境详情，防止新详情慢返回或失败时残留旧对象
    if (currentStage.value && currentStage.value.id !== Number(targetStageId)) {
      currentStage.value = undefined;
    }
    const targetGatewayId = gatewayId.value;
    if (!targetGatewayId || !targetStageId) {
      return;
    }
    try {
      await fetchStageDetailIfCurrent(targetGatewayId, targetStageId, () => activeRequest);
    }
    catch {
      // 异常由统一 HTTP 拦截器处理，保持 currentStage 为空避免误操作旧环境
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

// 概览统一部署轮询检测到部署完成后，同步刷新当前环境详情与子页签
watch(
  () => deployCompletedVersion,
  async (nextVersion, prevVersion) => {
    if (nextVersion === prevVersion || !gatewayId.value || !stageId) {
      return;
    }
    const targetGatewayId = gatewayId.value;
    const targetStageId = stageId;
    try {
      const detail = await fetchStageDetailIfCurrent(targetGatewayId, targetStageId);
      if (detail) {
        tabComponentRefs.value?.forEach((component: InstanceType<typeof ResourceInfo>) => {
          component.reload?.();
        });
      }
    }
    catch {
      // 异常由统一 HTTP 拦截器处理
    }
  },
);

// 发布成功，重新请求环境详情并通知概览入口同步列表
const handleReleaseSuccess = () => {
  void handleClosedOnPublishing();
};

// 处理在版本还在发布时关闭抽屉的情况（同步通知概览入口按需轮询/合并去重，并并发刷新当前详情）
const handleClosedOnPublishing = async () => {
  const targetGatewayId = gatewayId.value;
  const targetStageId = stageId;
  if (targetGatewayId) {
    emit('updated');
  }
  try {
    await fetchStageDetailIfCurrent(targetGatewayId, targetStageId);
  }
  catch {
    // 异常由统一 HTTP 拦截器处理
  }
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
  const targetStage = getValidatedTargetStage();
  if (!targetStage) {
    return;
  }
  const targetGatewayId = gatewayId.value;
  const targetStageId = targetStage.id;
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认下架环境？'),
    subTitle: t('可能会导致正在使用该接口的服务异常，请确认'),
    confirmText: t('确认'),
    cancelText: t('取消'),
    onConfirm: async () => {
      // 确认时再次核对目标环境与网关，避免弹窗停留期间切换后误操作原环境
      if (gatewayId.value !== targetGatewayId || Number(stageId) !== targetStageId) {
        return;
      }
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
        // 通知概览入口强制刷新共享列表
        if (gatewayId.value === targetGatewayId) {
          emit('updated', true);
        }
        if (gatewayId.value === targetGatewayId && Number(stageId) === targetStageId) {
          const detail = await fetchStageDetailIfCurrent(targetGatewayId, targetStageId);
          if (detail) {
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
  const targetStage = getValidatedTargetStage();
  if (!targetStage) {
    return;
  }
  if (targetStage.name === 'prod') {
    return Message({
      message: t('prod 环境不可删除'),
      theme: 'warning',
    });
  }
  const targetGatewayId = gatewayId.value;
  const targetStageId = targetStage.id;
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认删除吗？'),
    confirmText: t('确认删除'),
    confirmButtonTheme: 'primary',
    contentAlign: 'left',
    showContentBgColor: false,
    onConfirm: async () => {
      if (gatewayId.value !== targetGatewayId || Number(stageId) !== targetStageId) {
        return;
      }
      await deleteStage(targetGatewayId, targetStageId);
      Message({
        message: t('删除成功'),
        theme: 'success',
      });
      if (gatewayId.value === targetGatewayId) {
        emit('deleted');
      }
    },
  });
};

// 编辑环境
const handleEditStage = () => {
  stageSidesliderRef.value?.handleShowSideslider('edit');
};

const handleCreateStageDone = async () => {
  const targetGatewayId = gatewayId.value;
  const targetStageId = stageId;
  try {
    await fetchStageDetailIfCurrent(targetGatewayId, targetStageId);
  }
  catch {
    // 异常由统一 HTTP 拦截器处理
  }
  if (gatewayId.value === targetGatewayId) {
    emit('updated', true);
  }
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
    openExternalLink('https://github.com/TencentBlueKing/bk-apigateway-framework/blob/master/docs/python.md');
  }
  else {
    openExternalLink('https://github.com/TencentBlueKing/bk-apigateway-framework/blob/master/docs/golang.md');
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
    padding: 20px;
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
