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
  <AgSideslider
    v-model="isShow"
    ext-cls="model-service-slider"
    :init-data="initData"
    render-directive="if"
    @compare="handleCompare"
  >
    <template #header>
      <div class="custom-side-header">
        <div class="title">
          {{ t(isEditing ? '编辑模型服务' : '新建模型服务') }}
        </div>
        <template v-if="isEditing">
          <span />
          <div class="subtitle">
            {{ baseInfo.name }}
          </div>
        </template>
      </div>
    </template>

    <template #default>
      <div class="slider-content">
        <BkCollapse
          v-model="activeKey"
          class="model-service-collapse"
        >
          <BkCollapsePanel name="base-info">
            <template #header>
              <div class="flex items-center panel-header">
                <AngleUpFill
                  :class="activeKey.includes('base-info') ? 'panel-header-show' : 'panel-header-hide'"
                />
                <div class="title">
                  {{ t('基础信息') }}
                </div>
              </div>
            </template>
            <template #content>
              <BkForm
                ref="baseInfoRef"
                :model="baseInfo"
                form-type="vertical"
              >
                <BkFormItem
                  :label="t('服务名称')"
                  property="name"
                  required
                  :rules="baseInfoRules.name"
                >
                  <BkInput
                    v-model="baseInfo.name"
                    :disabled="isEditing"
                    :placeholder="t('请输入 1-20 字符的字母、数字、连字符(-)，以字母开头')"
                  />
                  <p class="help-text">
                    {{ t('模型服务唯一标识，创建后不可修改') }}
                  </p>
                </BkFormItem>
                <BkFormItem
                  :label="t('描述')"
                  property="description"
                  class="mt-12px"
                >
                  <BkInput
                    v-model="baseInfo.description"
                    :placeholder="t('请输入描述')"
                  />
                </BkFormItem>
              </BkForm>
            </template>
          </BkCollapsePanel>

          <BkCollapsePanel name="stage-config">
            <template #header>
              <div class="flex items-center panel-header">
                <AngleUpFill
                  :class="activeKey.includes('stage-config') ? 'panel-header-show' : 'panel-header-hide'"
                />
                <div class="title">
                  {{ t('各环境的服务配置') }}
                </div>
              </div>
            </template>
            <template #content>
              <BkAlert
                class="mt-8px mx-0 mb-12px"
                theme="info"
              >
                <template #icon>
                  <div class="flex items-center mr-8px">
                    <AgIcon
                      color="#3a84ff"
                      name="info"
                      size="16"
                    />
                  </div>
                </template>
                <template #title>
                  <div>{{ t('每个环境（Stage）单独配置，可添加多个实例做负载均衡与故障切换') }}</div>
                </template>
              </BkAlert>
              <BkCollapse
                v-model="activeStageIds"
                class="stage-list"
              >
                <BkCollapsePanel
                  v-for="(stage, index) in stageConfigs"
                  :key="stage.id"
                  :name="stage.id"
                >
                  <template #header>
                    <div class="stage-panel-header">
                      <AngleUpFill
                        class="stage-toggle-icon"
                        :class="activeStageIds.includes(stage.id) ? 'panel-header-show' : 'panel-header-hide'"
                      />
                      <span class="flex-1 font-bold">{{ stage.name }}</span>
                      <span class="stage-instance-count">
                        {{ t('{count} 个实例', { count: stage.config.instances.length }) }}
                      </span>
                      <BkTag :theme="getAIBackendConfigStatusMeta(stage.config).theme">
                        {{ t(getAIBackendConfigStatusMeta(stage.config).text) }}
                      </BkTag>
                    </div>
                  </template>
                  <template #content>
                    <div class="stage-card-content">
                      <AIBackendInstancesForm
                        :ref="makeStageFormRefSetter(index)"
                        v-model="stage.config"
                        :apigw-id="editorTarget?.gatewayId ?? 0"
                        :backend-id="editorTarget?.serviceId ?? 0"
                        :stage-id="stage.id"
                      />
                    </div>
                  </template>
                </BkCollapsePanel>
              </BkCollapse>
            </template>
          </BkCollapsePanel>
        </BkCollapse>
      </div>
    </template>

    <template #footer>
      <div class="pl-40px">
        <BkButton
          class="mr-8px w-88px"
          theme="primary"
          :disabled="!!openingTarget || !stageConfigs.length"
          :loading="isSaveLoading"
          @click="handleConfirm"
        >
          {{ t('保存') }}
        </BkButton>
        <BkButton
          class="w-88px"
          @click="handleCancel"
        >
          {{ t('取消') }}
        </BkButton>
      </div>
    </template>
  </AgSideslider>

  <ServicePublishDialog
    v-model:is-show="publishDialog.isShow"
    :service-name="publishDialog.serviceName"
    :stage-names="publishDialog.stageNames"
  />
</template>

<script setup lang="ts">
import type { ComponentPublicInstance } from 'vue';
import {
  cloneDeep,
  isEqual,
} from 'lodash-es';
import {
  Form,
  Message,
} from 'bkui-vue';
import { AngleUpFill } from 'bkui-vue/lib/icon';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';
import {
  createBackendService,
  getBackendServiceDetail,
  updateBackendService,
} from '@/services/source/gateway/backend';
import { getStageList } from '@/services/source/gateway/stage';
import type { IAIBackendConfigOutput, IBackendInputSLZ } from '@/services/types/gateway/backend.ts';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import { useGateway } from '@/stores/useGateway';
import type { IFormMethod } from '@/types/common';
import ServicePublishDialog from '@/views/backend-services/components/ServicePublishDialog.vue';
import AIBackendInstancesForm from '@/views/model-services/components/AIBackendInstancesForm.vue';
import {
  type IAIBackendConfigFormData,
  type IAIBackendConfigFormMethod,
  buildAIBackendConfig,
  createDefaultAIBackendConfigFormData,
  createEditAIBackendConfigFormData,
  getAIBackendConfigStageId,
  getAIBackendConfigStatusMeta,
  getAIBackendFormSnapshot,
  isAIBackendConfigTestPassed,
  resetAIBackendConfigSecrets,
} from '@/views/model-services/utils/ai-backend-config.ts';

interface IModelStageConfig {
  id: number
  name: string
  config: IAIBackendConfigFormData
}

interface IModelServiceDetail {
  id: number
  name: string
  description: string | null
  kind: 'ai'
  type: 'http'
  configs: IAIBackendConfigOutput[]
}

interface IModelServiceTarget {
  gatewayId: number
  serviceId: number
}

interface IEmits {
  done: []
}

type IStage = IExtractApiReturn<typeof getStageList>[number];

// 关闭前比对用的表单快照，类型直接由 getSnapshot 推导，避免用宽泛的 object 弱化类型
type IModelServiceSnapshot = ReturnType<typeof getSnapshot>;

const emit = defineEmits<IEmits>();

const { t } = useI18n();
const gatewayStore = useGateway();

const activeKey = ref(['base-info', 'stage-config']);
const activeStageIds = ref<number[]>([]);
const baseInfo = ref({
  name: '',
  description: '',
});
const stageConfigs = ref<IModelStageConfig[]>([]);
const stageFormRefs = ref<Array<IAIBackendConfigFormMethod | null>>([]);
const initData = ref<IModelServiceSnapshot>();
const isSaveLoading = shallowRef(false);
const openingTarget = shallowRef<IModelServiceTarget>();
const editorTarget = shallowRef<IModelServiceTarget>();
const publishDialog = ref({
  isShow: false,
  serviceName: '',
  stageNames: [] as string[],
});

const baseInfoEl = useTemplateRef<InstanceType<typeof Form> & IFormMethod>('baseInfoRef');

const nameReg = /^[a-zA-Z][a-zA-Z0-9-]{0,19}$/;
const baseInfoRules = {
  name: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => nameReg.test(value),
      message: t('请输入 1-20 字符的字母、数字、连字符(-)，以字母开头'),
      trigger: 'blur',
    },
  ],
};

const gatewayId = computed(() => gatewayStore.apigwId);
const isEditing = computed(() => Boolean(editorTarget.value?.serviceId));
const handleCancel = () => {
  openingTarget.value = undefined;
  editorTarget.value = undefined;
  stageFormRefs.value = [];
  baseInfoEl.value?.clearValidate();
};
const isShow = computed({
  get: () => Boolean(editorTarget.value),
  set: (visible: boolean) => {
    if (!visible) {
      handleCancel();
    }
  },
});

let isUnmounting = false;
watch(gatewayId, handleCancel, { flush: 'sync' });
onBeforeUnmount(() => {
  isUnmounting = true;
  handleCancel();
});

const setStageFormRef = (el: IAIBackendConfigFormMethod | null, index: number) => {
  if (el) {
    stageFormRefs.value[index] = el;
  }
};

const makeStageFormRefSetter = (index: number) => (el: Element | ComponentPublicInstance | null) => {
  setStageFormRef(el as IAIBackendConfigFormMethod | null, index);
};

const getSnapshot = (info = baseInfo.value, configs = stageConfigs.value) => ({
  baseInfo: info,
  stageConfigs: configs.map(stage => ({
    id: stage.id,
    name: stage.name,
    config: getAIBackendFormSnapshot(stage.config),
  })),
});

const validateForms = async (isCurrent: () => boolean) => {
  try {
    await baseInfoEl.value?.validate();
  }
  catch {
    return false;
  }
  if (!isCurrent()) {
    return false;
  }

  const expandStage = (index: number) => {
    if (!activeKey.value.includes('stage-config')) {
      activeKey.value.push('stage-config');
    }
    const currentStageId = stageConfigs.value[index]?.id;
    if (currentStageId && !activeStageIds.value.includes(currentStageId)) {
      activeStageIds.value.push(currentStageId);
    }
  };

  for (let index = 0; index < stageFormRefs.value.length; index++) {
    const form = stageFormRefs.value[index];
    const valid = await form?.validate();
    if (!isCurrent()) {
      return false;
    }
    if (form && !valid) {
      expandStage(index);
      return false;
    }
  }

  // 所有实例都要通过连通测试才能保存：展开未通过的环境和实例，告诉用户原因
  const untestedIndex = stageConfigs.value.findIndex(stage => !isAIBackendConfigTestPassed(stage.config));
  if (untestedIndex > -1) {
    expandStage(untestedIndex);
    stageFormRefs.value[untestedIndex]?.expandUntested?.();
    Message({
      message: t('存在未通过连通测试的实例，请测试通过后再保存'),
      theme: 'warning',
    });
    return false;
  }
  return true;
};

const handleConfirm = async () => {
  const target = editorTarget.value;
  if (!target || isSaveLoading.value || !stageConfigs.value.length) {
    return;
  }
  const isCurrent = () => editorTarget.value === target
    && !openingTarget.value
    && target.gatewayId === gatewayId.value;
  if (!isCurrent()) {
    return;
  }

  isSaveLoading.value = true;
  try {
    if (!await validateForms(isCurrent) || !isCurrent()) {
      return;
    }
    if (target.serviceId && isEqual(initData.value, getSnapshot())) {
      handleCancel();
      return;
    }

    const params: IBackendInputSLZ = {
      name: baseInfo.value.name,
      description: baseInfo.value.description,
      kind: 'ai',
      type: 'http',
      configs: stageConfigs.value.map(stage => buildAIBackendConfig(stage.config, stage.id)),
    };
    const result = await (target.serviceId
      ? updateBackendService(target.gatewayId, target.serviceId, params)
      : createBackendService(target.gatewayId, params));
    if (isUnmounting || target.gatewayId !== gatewayId.value) {
      return;
    }

    // updated_stages 表示哪些环境触发了发布，发布结果需去发布记录查看
    const updatedStages = result?.updated_stages ?? [];
    if (updatedStages.length) {
      publishDialog.value = {
        isShow: true,
        serviceName: params.name,
        stageNames: updatedStages.map(stage => stage.name),
      };
    }
    else {
      Message({
        message: target.serviceId ? t('更新成功') : t('新建成功'),
        theme: 'success',
      });
    }

    if (isCurrent()) {
      handleCancel();
    }
    emit('done');
  }
  finally {
    isSaveLoading.value = false;
  }
};

const handleCompare = (callback: (data: IModelServiceSnapshot) => void) => {
  callback(cloneDeep(getSnapshot()));
};

const createDefaultStageConfig = (stage: IStage): IModelStageConfig => ({
  id: stage.id,
  name: stage.name,
  config: createDefaultAIBackendConfigFormData(),
});

const createDetailStageConfig = (
  config: IAIBackendConfigOutput,
  stage: IStage,
  isClone = false,
): IModelStageConfig => {
  const formConfig = createEditAIBackendConfigFormData(config);
  if (isClone) {
    resetAIBackendConfigSecrets(formConfig);
  }
  return {
    id: stage.id,
    name: stage.name,
    config: formConfig,
  };
};

const initializeAndShow = async (serviceId?: number, isClone = false) => {
  // 即使重复打开同一个服务，也只接受最后一次打开操作的响应
  const target: IModelServiceTarget = {
    gatewayId: gatewayId.value,
    serviceId: isClone ? 0 : (serviceId ?? 0),
  };
  openingTarget.value = target;
  const isCurrent = () => openingTarget.value === target && target.gatewayId === gatewayId.value;

  try {
    const stages = await getStageList(target.gatewayId);
    if (!isCurrent()) {
      return;
    }
    const detail = serviceId
      ? await getBackendServiceDetail(target.gatewayId, serviceId) as IModelServiceDetail
      : undefined;
    if (!isCurrent()) {
      return;
    }

    const cloneSuffix = isClone ? '-clone' : '';
    const info = detail
      ? {
        name: `${detail.name}${cloneSuffix}`,
        description: `${detail.description || ''}${cloneSuffix}`,
      }
      : {
        name: '',
        description: '',
      };
    const configMap = new Map(detail?.configs.map(config => [getAIBackendConfigStageId(config), config]));
    const configs = stages.map((stage) => {
      const config = configMap.get(Number(stage.id));
      return config
        ? createDetailStageConfig(config, stage, isClone)
        : createDefaultStageConfig(stage);
    });
    const snapshot = cloneDeep(getSnapshot(info, configs));

    stageFormRefs.value = [];
    baseInfoEl.value?.clearValidate();
    activeKey.value = ['base-info', 'stage-config'];
    activeStageIds.value = stages.map(stage => stage.id);
    baseInfo.value = info;
    stageConfigs.value = configs;
    initData.value = snapshot;
    editorTarget.value = target;
  }
  catch (error) {
    if (isCurrent()) {
      throw error;
    }
  }
  finally {
    if (isCurrent()) {
      openingTarget.value = undefined;
    }
  }
};

const show = (serviceId?: number) => {
  return initializeAndShow(serviceId);
};

const showClone = (serviceId: number) => {
  return initializeAndShow(serviceId, true);
};

defineExpose({
  show,
  showClone,
});
</script>

<style lang="scss" scoped>
.model-service-slider {
  :deep(.bk-modal-content) {
    overflow-y: auto;
    scrollbar-gutter: stable;
  }

  :deep(.bk-sideslider-footer) {
    margin-top: 0;
  }

  .title {
    margin-left: 8px;
    font-size: var(--ag-font-size-base);
    font-weight: 700;
    color: var(--ag-text-primary);
  }

  .slider-content {
    padding: 20px 34px 32px 40px;

    .bk-form-label {
      line-height: 22px;
    }
  }

  .model-service-collapse {
    .panel-header {
      margin-bottom: 16px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-primary);
      cursor: pointer;
    }

    .panel-header-show {
      transform: rotate(0deg);
    }

    .panel-header-hide {
      transform: rotate(-90deg);
    }

    :deep(.bk-collapse-content) {
      padding: 0;
    }
  }

  .stage-list {
    :deep(.bk-collapse-item) {
      margin-bottom: 24px;
      background: var(--ag-bg-page);

      .bk-collapse-header {
        height: 40px;
        line-height: 40px;
        background: var(--ag-bg-hover);
      }

      .bk-collapse-content {
        padding: 0 32px;
      }

      &:last-child {
        margin-bottom: 0;
      }
    }
  }

  .stage-panel-header {
    box-sizing: border-box;
    display: flex;
    align-items: center;
    width: 100%;
    height: 40px;
    padding: 0 16px;
    color: var(--ag-text-secondary);
    background: var(--ag-bg-muted);

    .stage-toggle-icon {
      margin-right: 8px;
      transition: transform var(--ag-transition-base);
    }

    .stage-instance-count {
      margin-right: 12px;
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-muted);
    }
  }

  .stage-card-content {
    padding: 20px 0 24px;
    background: var(--ag-bg-page);
  }

  .help-text {
    margin-top: 4px;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-muted);
  }
}
</style>
