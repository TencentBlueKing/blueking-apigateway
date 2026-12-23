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
    <AgSideslider
      v-model="sliderConfig.isShow"
      ext-cls="backend-service-slider"
      :init-data="initData"
      render-directive="if"
      @closed="handleCancel"
      @compare="handleCompare"
    >
      <template #header>
        <div class="custom-side-header">
          <div class="title">
            {{ currentEditId ? t('编辑后端服务') : t('新建后端服务') }}
          </div>
          <template v-if="currentEditId">
            <span />
            <div class="subtitle">
              {{ baseInfo.name }}
            </div>
          </template>
        </div>
      </template>
      <template #default>
        <div class="slider-content">
          <BkAlert
            v-if="gatewayStore.isProgrammableGateway"
            :title="
              t(
                '发布可编程网关后，系统将在蓝鲸开发者中心部署一个 SaaS 以提供 API 后端服务，并自动获取其访问地址。'
              )
            "
            class="mb-12px"
          />
          <BkAlert
            v-if="currentEditId && isPublish"
            :title="
              t('如果环境和资源已经发布，服务配置修改后，将立即对所有已发布资源生效')
            "
            class="mb-12px"
            theme="warning"
          />

          <BkCollapse
            v-model="activeKey"
            class="service-collapse"
          >
            <BkCollapsePanel name="base-info">
              <template #header>
                <div class="flex items-center panel-header">
                  <AngleUpFill
                    :class="[
                      activeKey?.includes('base-info')
                        ? 'panel-header-show'
                        : 'panel-header-hide',
                    ]"
                  />
                  <div class="title">
                    {{ t("基础信息") }}
                  </div>
                </div>
              </template>
              <template #content>
                <div class="ml-20px">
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
                        ref="nameRef"
                        v-model="baseInfo.name"
                        :disabled="Boolean(currentEditId) || disabled"
                        :placeholder="
                          t('请输入 1-20 字符的字母、数字、连字符(-)，以字母开头')
                        "
                      />
                      <p class="alert-text">
                        {{ t("后端服务唯一标识，创建后不可修改") }}
                      </p>
                    </BkFormItem>
                    <BkFormItem
                      :label="t('描述')"
                      property="description"
                    >
                      <BkInput
                        v-model="baseInfo.description"
                        :disabled="disabled"
                        :placeholder="t('请输入描述')"
                      />
                    </BkFormItem>
                  </BkForm>
                </div>
              </template>
            </BkCollapsePanel>

            <BkCollapsePanel name="stage-config">
              <template #header>
                <div
                  class="flex items-center panel-header"
                  :class="{ 'mb-0!': !activeKey?.includes('stage-config') }"
                >
                  <AngleUpFill
                    :class="[
                      activeKey?.includes('stage-config')
                        ? 'panel-header-show'
                        : 'panel-header-hide',
                    ]"
                  />
                  <div class="title">
                    {{ t('各环境的服务配置') }}
                  </div>
                </div>
              </template>
              <template #content>
                <div class="stage">
                  <BkCollapse
                    v-model="activeIndex"
                    header-icon="right-shape"
                  >
                    <BkCollapsePanel
                      v-for="(stage, index) in stageConfig"
                      :key="stage.id"
                      :name="stage.id"
                      :title="stage.name"
                      icon="right-shape"
                    >
                      <template #content>
                        <BkForm
                          :ref="makeStageConfigRefSetter(index)"
                          class="stage-config-form"
                          :model="stage"
                          form-type="vertical"
                        >
                          <BkFormItem
                            :label="t('负载均衡类型')"
                            property="configs.loadbalance"
                            class="relative"
                            required
                            :rules="configRules.loadbalance"
                          >
                            <BkSelect
                              v-model="stage.configs.loadbalance"
                              :clearable="false"
                              :disabled="disabled"
                              @change="(value: string) => handleLoadBalanceChange(value, stage.id)"
                            >
                              <BkOption
                                v-for="option of loadbalanceList"
                                :key="option.id"
                                :value="option.id"
                                :label="option.name"
                              />
                            </BkSelect>
                            <BkLink
                              class="absolute right-0 top--26px line-height-20px"
                              theme="primary"
                              :href="envStore.env.DOC_LINKS.LOADBALANCE"
                              target="_blank"
                              @click.prevent="openExternalLink(envStore.env.DOC_LINKS.LOADBALANCE)"
                            >
                              <AgIcon
                                name="jump"
                                size="12"
                                class="mr-4px"
                              />
                              <span class="text-12px">{{ t('帮助文档') }}</span>
                            </BkLink>
                          </BkFormItem>

                          <!-- hash_on -->
                          <BkFormItem
                            v-if="stage.configs.loadbalance === 'chash'"
                            :label="t('哈希位置')"
                            property="configs.hash_on"
                            required
                          >
                            <BkSelect
                              v-model="stage.configs.hash_on"
                              :clearable="false"
                              :filterable="false"
                              :disabled="disabled"
                              @change="(value: string) => handleHashOnChange(value, stage.id)"
                            >
                              <BkOption
                                v-for="type in hashOnOptions"
                                :id="type.id"
                                :key="type.id"
                                :name="type.name"
                              />
                            </BkSelect>
                          </BkFormItem>

                          <KeyFormItem
                            v-if="stage.configs.loadbalance === 'chash'"
                            :stage-config="stage"
                            label="Key"
                            property="configs.key"
                            :disabled="disabled"
                            required
                            @change="handleHashOnKeyChange"
                          />

                          <BkFormItem
                            v-for="(hostItem, i) in stage.configs.hosts"
                            :key="i"
                            :label="t('后端服务地址')"
                            :rules="configRules.host"
                            :property="`configs.hosts.${i}.host`"
                            :class="[{ 'form-item-compact': i !== 0 }]"
                            required
                          >
                            <div class="flex items-center host-item">
                              <BkInput
                                :key="i"
                                v-model="hostItem.host"
                                :disabled="disabled"
                                :placeholder="t('格式如：host:port')"
                              >
                                <template #prefix>
                                  <BkSelect
                                    v-model="hostItem.scheme"
                                    class="scheme-select w-80px"
                                    :filterable="false"
                                    :clearable="false"
                                    :disabled="disabled"
                                  >
                                    <BkOption
                                      v-for="(item, idx) in schemeList"
                                      :key="idx"
                                      :value="item.value"
                                      :label="item.value"
                                    />
                                  </BkSelect>
                                  <div class="slash">
                                    ://
                                  </div>
                                </template>
                                <template
                                  v-if="
                                    ['weighted-roundrobin'].includes(
                                      stage?.configs?.loadbalance
                                    )
                                  "
                                  #suffix
                                >
                                  <BkFormItem
                                    :rules="configRules.weight"
                                    :property="`configs.hosts.${i}.weight`"
                                    label=""
                                    class="weight-input"
                                  >
                                    <BkInput
                                      v-model="hostItem.weight"
                                      :disabled="disabled"
                                      class="input-suffix-slot"
                                      :placeholder="t('权重')"
                                      type="number"
                                      :min="1"
                                      :max="10000"
                                    />
                                  </BkFormItem>
                                </template>
                              </BkInput>
                              <i
                                class="add-host-btn apigateway-icon icon-ag-plus-circle-shape"
                                @click="() => handleAddServiceAddress(stage.name)"
                              />
                              <i
                                class="apigateway-icon icon-ag-minus-circle-shape"
                                :class="{ disabled: stage.configs.hosts.length < 2 }"
                                @click="() => handleDeleteServiceAddress(stage.name, i)"
                              />
                            </div>
                          </BkFormItem>

                          <BkFormItem
                            :label="t('超时时间')"
                            property="configs.timeout"
                            class="timeout-item"
                            required
                            :rules="configRules.timeout"
                            error-display-type="normal"
                          >
                            <BkInput
                              v-model="stage.configs.timeout"
                              type="number"
                              :min="1"
                              :max="300"
                              :precision="0"
                              :disabled="disabled"
                            >
                              <template #suffix>
                                <div
                                  class="group-text"
                                  :class="locale === 'en' ? 'long' : ''"
                                >
                                  {{ t('秒') }}
                                </div>
                              </template>
                            </BkInput>
                            <span
                              class="timeout-tip"
                              :class="locale === 'en' ? 'long' : ''"
                            >
                              {{ t('最大 300 秒') }}
                            </span>
                          </BkFormItem>

                          <HealthChecks
                            v-if="featureFlagStore.flags.ENABLE_HEALTH_CHECK"
                            ref="health-checks"
                            :disabled="stage.configs.hosts.length < 2"
                            :checks="stage.configs.checks"
                          />
                        </BkForm>
                      </template>
                    </BkCollapsePanel>
                  </BkCollapse>
                </div>
              </template>
            </BkCollapsePanel>
          </BkCollapse>
        </div>
      </template>
      <template #footer>
        <div class="pl-44px">
          <BkButton
            :disabled="disabled"
            :loading="isSaveLoading"
            class="mr-8px w-88px"
            theme="primary"
            @click="handleConfirm"
          >
            {{ t("确定") }}
          </BkButton>
          <BkButton
            class="w-88px"
            @click="handleCancel"
          >
            {{ t("取消") }}
          </BkButton>
        </div>
      </template>
    </AgSideslider>

    <!-- 提示弹窗 -->
    <ServicePublishDialog
      v-model:is-show="publishDialog.isShow"
      :service-name="baseInfo.name"
      :stage-names="publishDialog.stageNames"
    />
  </div>
</template>

<script lang="ts" setup>
import type { ComponentPublicInstance } from 'vue';
import {
  cloneDeep,
  isEqual,
} from 'lodash-es';
import {
  Form,
  Input,
  Message,
} from 'bkui-vue';
import { AngleUpFill } from 'bkui-vue/lib/icon';
import { useEnv } from '@/stores/useEnv';
import { openExternalLink } from '@/utils/safe-open';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import type { IFormMethod } from '@/types/common';
import {
  createBackendService,
  getBackendServiceDetail,
  updateBackendService,
} from '@/services/source/gateway/backend';
import { getStageList } from '@/services/source/gateway/stage';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';
import KeyFormItem from '@/views/backend-services/components/KeyFormItem.vue';
import HealthChecks from '@/views/backend-services/components/health-checks/Index.vue';
import ServicePublishDialog from '@/views/backend-services/components/ServicePublishDialog.vue';
import type {
  IBackendRetrieveOutput,
  IStandardBackendConfigInput,
  IStandardBackendConfigOutput,
} from '@/services/types/gateway/backend.ts';
import type { IExtractApiReturn } from '@/services/types/utils.ts';

interface ILocalStageConfig {
  id: number
  description: string
  name: string
  configs: IStandardBackendConfigInput
}

type StandardBackendDetail = Omit<IBackendRetrieveOutput, 'configs'> & {
  configs: IStandardBackendConfigOutput[]
};

interface IStageConfigFormInstance extends IFormMethod {
  $el: HTMLElement
  model: ILocalStageConfig & { $index?: number }
}

interface IProps {
  editId?: number
  disabled?: boolean
  base: {
    name: string
    description: string
  }
}

interface IEmits { (e: 'done'): void }

const { editId = 0, base } = defineProps<IProps>();
const emits = defineEmits<IEmits>();

const { t, locale } = useI18n();
const gatewayStore = useGateway();
const envStore = useEnv();
const featureFlagStore = useFeatureFlag();

const hostReg = /^(?=^.{3,255}$)[a-zA-Z0-9][-a-zA-Z0-9]{0,62}(\.[a-zA-Z0-9][-a-zA-Z0-9]{0,62})*(:\d+)?$|^\[([0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}\](:\d+)?$/;
const activeKey = ref(['base-info', 'stage-config']);
// 基础信息
const baseInfo = ref({
  name: '',
  description: '',
});
const curServiceDetail = ref<StandardBackendDetail | null>(null);
const initData = ref();
const stageConfig = ref<ILocalStageConfig[]>([]);
const activeIndex = ref<number[]>([]);
const stageList = ref<IExtractApiReturn<typeof getStageList>>([]);

const stageConfigRef = ref<Array<IStageConfigFormInstance | null>>([]);
const isPublish = ref(false);
const isSaveLoading = ref(false);
const currentEditId = shallowRef(0);
let showRequestSeq = 0;
const nameRef = useTemplateRef<InstanceType<typeof Input> & { focus: () => void }>('nameRef');
const baseInfoEl = useTemplateRef<InstanceType<typeof Form> & IFormMethod>(
  'baseInfoRef',
);
const healthChecksRef = useTemplateRef('health-checks');

let publishDialog = reactive({
  isShow: false,
  stageNames: [] as string[],
});
const sliderConfig = reactive({
  isShow: false,
  title: '',
});
// scheme 类型
const schemeList = [{ value: 'http' }, { value: 'https' }];
// 基础信息校验规则
const baseInfoRules = {
  name: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => {
        const reg = /^[a-zA-Z][a-zA-Z0-9-]{0,19}$/;
        return reg.test(value);
      },
      message: t('请输入 1-20 字符的字母、数字、连字符(-)，以字母开头'),
      trigger: 'blur',
    },
  ],
};
// 服务配置校验规则
const configRules = {
  loadbalance: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'change',
    },
  ],
  host: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
    {
      validator(value: string) {
        return hostReg.test(value);
      },
      message: t('请输入合法Host，如：example.com'),
      trigger: 'blur',
    },
  ],
  weight: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'change',
    },
  ],
  timeout: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
    {
      validator(val: number) {
        if (val < 0 || val > 300) {
          return false;
        }
        return true;
      },
      message: t('超时时间不能小于1且不能大于300'),
      trigger: 'change',
    },
  ],
};
// 负载均衡类型
const loadbalanceList = [
  {
    id: 'roundrobin',
    name: t('轮询（Round-Robin）'),
  },
  {
    id: 'weighted-roundrobin',
    name: t('加权轮询（Weighted Round-Robin）'),
  },
  {
    id: 'chash',
    name: t('一致性哈希（CHash）'),
  },
  {
    id: 'ewma',
    name: t('指数加权移动平均法（EWMA）'),
  },
  {
    id: 'least_conn',
    name: t('最小连接数（least_conn）'),
  },
];

const hashOnOptions = [
  {
    id: 'vars',
    name: 'vars',
  },
  {
    id: 'header',
    name: 'header',
  },
  {
    id: 'cookie',
    name: 'cookie',
  },
];

const apigwId = computed<number>(() => gatewayStore.apigwId);

watch(
  () => base,
  (val: IProps['base']) => {
    baseInfo.value = val;
  },
  { immediate: true },
);

// 获取所有stage服务配置的ref
const getStageConfigRef = (el: Element | ComponentPublicInstance | null, index: number) => {
  if (el) {
    stageConfigRef.value[index] = el as unknown as IStageConfigFormInstance;
  }
};

const makeStageConfigRefSetter = (index: number) => (el: Element | ComponentPublicInstance | null) => {
  getStageConfigRef(el, index);
};

const handleScrollView = (el: HTMLInputElement | HTMLElement) => {
  el.scrollIntoView({
    behavior: 'smooth',
    block: 'center',
  });
};

// 增加服务地址
const handleAddServiceAddress = (name: string) => {
  const isAddItem = stageConfig.value;
  isAddItem.forEach((item: ILocalStageConfig) => {
    if (item.name === name) {
      item.configs.hosts.push({
        scheme: 'http',
        host: '',
        weight: 100,
      });
    }
  });
};

// 删除服务地址
const handleDeleteServiceAddress = (name: string, index: number) => {
  const isDeleteItem = stageConfig.value;
  isDeleteItem.forEach((item: ILocalStageConfig) => {
    if (item.name === name && item.configs.hosts.length !== 1) {
      item.configs.hosts.splice(index, 1);
    }
  });
};

const handleCancel = () => {
  sliderConfig.isShow = false;
  stageConfigRef.value = [];
  baseInfoEl.value?.clearValidate();
};

const handleConfirm = async () => {
  const backendId = currentEditId.value;
  const backendDetail = curServiceDetail.value;
  if (backendId && !backendDetail) {
    return;
  }
  let emptyHostIndex = -1;
  // 基础信息校验
  try {
    await baseInfoEl.value?.validate();
  }
  catch {
    nameRef.value?.focus();
    if (nameRef.value) {
      handleScrollView(nameRef.value.$el);
    }
    return;
  }
  // 逐个stage服务配置的校验
  try {
    for (const item of stageConfigRef.value) {
      if (!item) break;
      const { hosts, timeout } = item.model.configs;
      const isEmpty = hosts.some((config: { host: string }) => !config.host || !hostReg.test(config.host))
        || !String(timeout);
      if (isEmpty && typeof item.model.$index === 'number') {
        emptyHostIndex = item.model.$index;
      }
      await item.validate();
    }
  }
  catch {
    if (emptyHostIndex > -1) {
      const targetEl = stageConfigRef.value[emptyHostIndex]?.$el;
      if (targetEl) {
        handleScrollView(targetEl);
      }
    }
    return;
  }
  if (featureFlagStore.flags.ENABLE_HEALTH_CHECK) {
    for (let index = 0; index < stageConfig.value.length; index++) {
      const healthCheck = healthChecksRef.value?.[index];
      if (healthCheck && !await healthCheck.validate()) {
        if (!activeKey.value.includes('stage-config')) {
          activeKey.value.push('stage-config');
        }
        const stageId = stageConfig.value[index]?.id;
        if (stageId !== undefined && !activeIndex.value.includes(stageId)) {
          activeIndex.value.push(stageId);
        }
        await nextTick();
        healthCheck.scrollIntoView();
        return;
      }
    }
  }
  const finalConfigs = stageConfig.value.map((item, index): IStandardBackendConfigInput => {
    const config: IStandardBackendConfigInput = {
      timeout: item.configs.timeout,
      loadbalance: item.configs.loadbalance,
      hosts: item.configs.hosts,
      stage_id: item.id,
    };
    if (item.configs.hash_on) {
      config.hash_on = item.configs.hash_on;
    }
    if (item.configs.key) {
      config.key = item.configs.key;
    }
    if (featureFlagStore.flags.ENABLE_HEALTH_CHECK) {
      const checks = healthChecksRef.value?.[index]?.getValue();
      if (checks) {
        config.checks = checks;
      }
    }
    return config;
  });
  const { name, description } = baseInfo.value;
  const params = {
    name,
    description,
    configs: finalConfigs,
  };
  if (backendId && backendDetail) {
    const detailContent = {
      name: backendDetail.name,
      description: backendDetail.description,
      configs: backendDetail.configs.map(item => ({
        timeout: item.timeout,
        loadbalance: item.loadbalance,
        hosts: item.hosts,
        stage_id: item.stage.id,
      })),
    };
    // 如果内容一致无需调用编辑接口
    if (isEqual(detailContent, params)) {
      handleCancel();
      return;
    }
  }
  isSaveLoading.value = true;
  try {
    const res = backendId
      ? await updateBackendService(apigwId.value, backendId, params)
      : await createBackendService(apigwId.value, params);
    if (isPublish.value && backendId) {
      sliderConfig.isShow = false;
      if (res?.updated_stages?.length) {
        publishDialog = Object.assign(publishDialog, {
          isShow: true,
          stageNames: res.updated_stages.map(item => item.name),
        });
      }
      else {
        Message({
          message: t('保存成功'),
          theme: 'success',
        });
      }
    }
    else {
      Message({
        message: !backendId ? t('新建成功') : t('更新成功'),
        theme: 'success',
      });
      sliderConfig.isShow = false;
    }
    stageConfigRef.value = [];
    emits('done');
  }
  finally {
    isSaveLoading.value = false;
  }
};

const setInit = () => {
  curServiceDetail.value = null;
  stageConfig.value = stageList.value.map((item: IExtractApiReturn<typeof getStageList>[number]) => {
    const { name, id, description } = item;
    return {
      name,
      id,
      description: description ?? '',
      configs: {
        loadbalance: 'roundrobin',
        timeout: 30,
        hosts: [
          {
            scheme: 'http',
            host: '',
            weight: 100,
          },
        ],
        stage_id: id,
      },
    };
  });
  const sliderParams = {
    curServiceDetail: curServiceDetail.value,
    stageConfig: stageConfig.value,
    baseInfo: baseInfo.value,
  };
  initData.value = cloneDeep(sliderParams);
};

const handleCompare = (callback: (data: {
  curServiceDetail: StandardBackendDetail | null
  stageConfig: ILocalStageConfig[]
  baseInfo: {
    name: string
    description: string
  }
}) => void) => {
  const sliderParams = {
    curServiceDetail: curServiceDetail.value,
    stageConfig: stageConfig.value,
    baseInfo: baseInfo.value,
  };
  callback(cloneDeep(sliderParams));
};

const getStageListData = async () => {
  const res = await getStageList(apigwId.value);
  activeIndex.value = res.map((item: IExtractApiReturn<typeof getStageList>[number]) => item.id);
  isPublish.value = res?.some((item: IExtractApiReturn<typeof getStageList>[number]) => item.publish_id !== 0);
  stageList.value = [...res];
};

const getInfo = async (backendId: number, seq: number) => {
  const { configs, ...detail } = await getBackendServiceDetail(apigwId.value, backendId);
  if (
    seq !== showRequestSeq
    || detail.kind === 'ai'
    || !configs.every((config): config is IStandardBackendConfigOutput => 'hosts' in config)
  ) {
    return false;
  }
  curServiceDetail.value = cloneDeep({
    ...detail,
    configs,
  });
  stageConfig.value = configs.map(({ stage, ...config }) => ({
    id: stage.id,
    name: stage.name,
    description: '',
    configs: {
      ...config,
      stage_id: stage.id,
    },
  }));
  const sliderParams = {
    curServiceDetail: curServiceDetail.value,
    stageConfig: stageConfig.value,
    baseInfo: baseInfo.value,
  };
  initData.value = cloneDeep(sliderParams);
  return true;
};

const handleLoadBalanceChange = (value: string, stageId: number) => {
  const stage = stageConfig.value.find((item: ILocalStageConfig) => item.id === stageId);
  if (stage) {
    if (value === 'chash') {
      stage.configs.hash_on = 'vars';
      stage.configs.key = 'remote_addr';
    }
    else {
      delete stage.configs.hash_on;
      delete stage.configs.key;
    }
  }
};

const handleHashOnChange = (value: string, stageId: number) => {
  const stage = stageConfig.value.find((item: ILocalStageConfig) => item.id === stageId);
  if (stage) {
    if (value === 'vars') {
      stage.configs.key = 'remote_addr';
    }
    else {
      stage.configs.key = '';
    }
  }
};

const handleHashOnKeyChange = (config: {
  id: number
  configs?: { key?: string }
}) => {
  const stage = stageConfig.value.find((item: ILocalStageConfig) => item.id === config.id);
  if (stage && config.configs) {
    stage.configs.key = config.configs.key;
  }
};

const show = async (targetId?: number) => {
  const seq = ++showRequestSeq;
  // 兼容未传 targetId 的旧调用方：等待父组件 prop 刷新后再读取 editId
  if (targetId === undefined) {
    await nextTick();
    if (seq !== showRequestSeq) {
      return;
    }
  }
  const backendId = targetId !== undefined ? targetId : editId;
  currentEditId.value = backendId;
  await getStageListData();
  if (seq !== showRequestSeq) {
    return;
  }
  if (backendId) {
    if (!await getInfo(backendId, seq)) {
      return;
    }
  }
  else {
    setInit();
  }
  if (seq !== showRequestSeq) {
    return;
  }
  sliderConfig.isShow = true;
};

defineExpose({ show });
</script>

<style lang="scss" scoped>
.backend-service-slider {
  :deep(.bk-modal-content) {
    overflow-y: auto;
    scrollbar-gutter: stable;
  }

  :deep(.bk-sideslider-footer) {
    margin-top: 0;
  }

  .title {
    font-size: var(--ag-font-size-base);
    font-weight: 700;
    color: var(--ag-text-primary);

    .icon {
      font-size: var(--ag-font-size-lg);
      color: var(--ag-text-secondary);
    }
  }

  .slider-content {
    padding: 24px 24px 22px;

    .bk-form-label {
      line-height: 22px;
    }

    .alert-text {
      font-size: var(--ag-font-size-xs);
      line-height: 22px;
      color: var(--ag-text-muted);
    }
  }

  .host-item {
    i {
      margin-left: 10px;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-muted);

      &.add-host-btn {
        margin-left: 13px;
      }

      &:hover {
        color: var(--ag-text-regular);
        cursor: pointer;
      }

      &.disabled {
        color: var(--ag-border-color);
        cursor: not-allowed;
      }
    }

    :deep(.bk-form-error) {
      position: relative;
    }
  }

  .form-item-compact {
    :deep(.bk-form-label) {
      display: none;
    }
  }

  .weight-input {
    margin-bottom: 0;
    border-left: 1px solid var(--ag-border-color-strong) !important;
  }

  .input-suffix-slot {
    width: 80px;
    height: 28px;
    font-size: var(--ag-font-size-xs);
    line-height: 28px;
    color: var(--ag-text-regular);
    text-align: center;
    border: none;
    box-shadow: none !important;

    :deep(.bk-input--text) {
      border-radius: 0;
    }
  }

  .scheme-select {
    overflow: hidden;
    color: var(--ag-text-regular);

    :deep(.bk-input--default) {
      border: none;
      border-right: 1px solid var(--ag-border-color-strong);
    }
  }

  .timeout-item {
    position: relative;
    width: 200px;

    .timeout-tip {
      position: absolute;
      top: 0;
      right: -70px;

      &.long {
        right: -120px;
      }
    }

    .group-text {
      width: 20px;

      &.long {
        width: 50px;
      }
    }
  }

  .slash {
    padding: 0 10px;
    color: var(--ag-text-regular);
    background-color: var(--ag-bg-subtle);
    border-right: 1px solid var(--ag-border-color-strong);
  }
}

.service-collapse {
  .panel-header {
    margin-bottom: 16px;
    cursor: pointer;

    .title {
      margin-left: 8px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-primary);
    }

    .panel-header-show,
    .panel-header-hide {
      color: var(--ag-text-secondary);
      transform: rotate(0deg);
      transition: var(--ag-transition-base);
    }

    .panel-header-hide {
      transform: rotate(-90deg);
    }
  }

  :deep(.bk-collapse-content) {
    padding: 0;
  }

  .stage {
    margin-left: 20px;

    :deep(.bk-collapse-title) {
      margin-left: 20px;
      font-size: var(--ag-font-size-xs);
      font-weight: 700;
      color: var(--ag-text-primary);
    }

    :deep(.bk-collapse-item) {
      margin-bottom: 20px;
      background-color: var(--ag-bg-subtle);
      border: 1px solid var(--ag-border-color);
      border-radius: var(--ag-radius-sm);

      .bk-collapse-header {
        height: 32px;
        padding: 0 12px;
        line-height: 32px;
        background-color: var(--ag-bg-muted);
      }

      .bk-collapse-content {
        padding: 16px 31px 0;
      }

      &:last-child {
        margin-bottom: 0;
      }
    }

    :deep(.bk-collapse-icon) {
      top: 10px;
      left: 12px;
      display: flex;
      color: var(--ag-text-muted);

      svg {
        font-size: var(--ag-font-size-xs);
      }
    }

    :deep(.stage-config-form > .bk-form-item:not(.timeout-item) > .bk-form-label) {
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
    }
  }
}
</style>

<!-- eslint-disable-next-line vue/enforce-style-attribute -- 覆盖挂载在 body 下的侧滑抽屉滚动条样式 -->
<style lang="scss">
.backend-service-slider {
  .drawer-content {
    scrollbar-gutter: unset;
  }
}
</style>
