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
  <div class="resource-config-create-wrapper">
    <BkLoading :loading="isDetailLoading">
      <BkCollapse
        v-if="resourceReady"
        v-model="activeIndex"
        class="p-24px collapse-cls"
        use-card-theme
      >
        <Component
          :is="compMap[activeComp]"
          ref="childCompRef"
          v-model:active-index="activeIndex"
          v-model:has-no-request-params="hasNoRequestParams"
          :resource-detail="resourceDetail"
          :front-config="frontConfig"
          :is-clone="isClone"
          @front-config-change="handleFrontConfigChange"
          @service-init="handleSetFormDataBack"
        />
      </BkCollapse>
    </BkLoading>
    <div class="edit-footer">
      <BkButton
        theme="primary"
        class="min-w-88px ml-24px"
        :loading="submitLoading"
        :disabled="!resourceReady"
        @click="handleSubmit"
      >
        {{ t('提交') }}
      </BkButton>
      <BkButton
        class="min-w-88px ml-8px"
        @click="handleCancel"
      >
        {{ t('取消') }}
      </BkButton>
    </div>
  </div>
</template>

<script setup lang="tsx">
import { Message } from 'bkui-vue';
import { useRouteParams } from '@vueuse/router';
import { useSidebar } from '@/hooks/use-sidebar';
import { useGateway } from '@/stores/useGateway';
import { createResources, getResourceDetail, updateResources } from '@/services/source/gateway/resource';
import type {
  IResourceInputSLZ,
  IResourceOpenApiSchemaInput,
  IResourceRetrieveOutput,
} from '@/services/types/gateway/resource.ts';
import Standard from './components/Standard.vue';
import ModelProxy from './components/ModelProxy.vue';

type ChildCompInstance = InstanceType<typeof Standard> | InstanceType<typeof ModelProxy>;

const { initSidebarFormData, isSidebarClosed } = useSidebar();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const gatewayStore = useGateway();
const gatewayId = useRouteParams('id', 0, { transform: Number });

const compMap: Record<string, Component> = {
  standard: Standard,
  modelProxy: ModelProxy,
};

const childCompRef = useTemplateRef<ChildCompInstance>('childCompRef');
const submitLoading = ref(false);
const hasNoRequestParams = ref(false);
const resourceId = ref(0);
const activeIndex = ref<string[]>(['baseInfo', 'authConfig', 'frontConfig', 'backConfig']);
const resourceDetail = ref<Partial<IResourceRetrieveOutput>>({});
const isDetailLoading = ref(!!route.params.resourceId);
const frontConfig = ref({
  path: '',
  method: 'GET',
  match_subpath: false,
  enable_websocket: false,
});

const resourceReady = computed(() => !route.params.resourceId
  || resourceDetail.value.id === Number(route.params.resourceId));
const isClone = computed(() => route.name === 'ResourceClone');
const activeComp = computed(() => gatewayStore.isAIGateway && route.query.kind === 'ai' ? 'modelProxy' : 'standard');

const init = async () => {
  const resourceIdParams = route.params.resourceId;
  if (resourceIdParams) {
    resourceId.value = Number(resourceIdParams);
    try {
      await getResourceDetails();
    }
    finally {
      isDetailLoading.value = false;
    }
  }
};

const getResourceDetails = async () => {
  const res = await getResourceDetail(gatewayId.value, resourceId.value);
  const { none_schema } = res?.schema ?? {};

  // 判断是否无请求参数
  if (none_schema) {
    hasNoRequestParams.value = true;
  }
  resourceDetail.value = res;
};

const handleSubmit = async () => {
  const childComp = childCompRef.value;
  const authConfigRef = childComp?.authConfigRef;
  const baseInfoRef = childComp?.baseInfoRef;
  const backConfigRef = childComp?.backConfigRef;
  const frontConfigRef = childComp?.frontConfigRef;
  const requestParamsRef = childComp && 'requestParamsRef' in childComp ? childComp.requestParamsRef : undefined;
  const responseParamsRef = childComp && 'responseParamsRef' in childComp ? childComp.responseParamsRef : undefined;

  try {
    await Promise.all([
      baseInfoRef?.validate(),
      frontConfigRef?.validate(),
      backConfigRef?.validate(),
    ]);
  }
  catch {
    const invalidFormElementIds = [
      ...(baseInfoRef?.invalidFormElementIds ?? []),
      ...(frontConfigRef?.invalidFormElementIds ?? []),
      ...(backConfigRef?.invalidFormElementIds ?? []),
    ];

    if (invalidFormElementIds.length) {
      const el = document.querySelector(`#${invalidFormElementIds[0]}`) as HTMLInputElement;
      if (el) {
        el.scrollIntoView({
          behavior: 'smooth',
          block: 'center',
        });
        el.focus?.();
      }
    }
    return;
  }

  try {
    submitLoading.value = true;

    const baseFormData = baseInfoRef?.formData;
    const authFormData = authConfigRef?.formData;
    const frontFormData = frontConfigRef?.frontConfigData;
    const backFormData = backConfigRef?.backConfigData;
    const requestParamsData = hasNoRequestParams.value
      ? undefined
      : await requestParamsRef?.getValue();
    const responseParamsData = await responseParamsRef?.getValue();

    const isModelProxy = activeComp.value === 'modelProxy';
    const openapiSchema: IResourceOpenApiSchemaInput = {};

    if (hasNoRequestParams.value) {
      openapiSchema.none_schema = true;
    }
    else {
      if (requestParamsData?.parameters?.length) {
        openapiSchema.parameters = requestParamsData.parameters;
      }
      if (requestParamsData?.requestBody) {
        openapiSchema.request_body = requestParamsData.requestBody;
      }
    }

    if (Object.keys(responseParamsData || {}).length) {
      openapiSchema.responses = responseParamsData;
    }

    const params: IResourceInputSLZ = {
      name: baseFormData?.name ?? '',
      description: baseFormData?.description ?? '',
      label_ids: baseFormData?.label_ids ?? [],
      auth_config: authFormData?.auth_config ?? {
        auth_verified_required: false,
        app_verified_required: false,
        resource_perm_required: false,
      },
      is_public: authFormData?.is_public,
      allow_apply_permission: authFormData?.allow_apply_permission,
      method: frontFormData?.method ?? '',
      path: frontFormData?.path ?? '',
      backend: {
        id: Number(backFormData?.id ?? 0),
        name: backFormData?.name,
        config: isModelProxy ? {} : { ...backFormData?.config },
      },
    };

    // AI网关模型代理不需要这些表单项
    if (!isModelProxy) {
      if (Object.keys(openapiSchema).length && resourceDetail.value.schema?.version) {
        openapiSchema.version = resourceDetail.value.schema.version;
      }
      params.enable_websocket = frontFormData?.enable_websocket;
      params.match_subpath = frontFormData?.match_subpath;
      params.openapi_schema = openapiSchema;
    }

    if (gatewayStore.isAIGateway && (baseFormData?.kind === 'standard' || baseFormData?.kind === 'ai')) {
      params.kind = baseFormData.kind;
    }

    if (resourceId.value && !unref(isClone)) {
      await updateResources(gatewayId.value, resourceId.value, params);
    }
    else {
      await createResources(gatewayId.value, params);
    }

    Message({
      message: t(`${resourceId.value && !unref(isClone) ? '更新' : '新建'}成功`),
      theme: 'success',
    });

    router.push({
      name: 'ResourceSetting',
      query: { ...route.query },
    });
  }
  finally {
    submitLoading.value = false;
  }
};

const handleCancel = async () => {
  const params = getFormData();
  const result = await isSidebarClosed(JSON.stringify(params));
  if (result) {
    router.back();
  }
};

// 缓存初始表单数据
const handleSetFormDataBack = () => {
  nextTick(() => {
    initSidebarFormData(getFormData());
  });
};

// 获取最新的各个表单配置项数据（含普通资源的请求/响应协议草稿，不触发保存校验）
const getFormData = () => {
  const childComp = childCompRef.value;
  const isModelProxy = activeComp.value === 'modelProxy';
  const requestParamsRef = childComp && 'requestParamsRef' in childComp ? childComp.requestParamsRef : undefined;
  const responseParamsRef = childComp && 'responseParamsRef' in childComp ? childComp.responseParamsRef : undefined;

  return {
    baseFormData: childComp?.baseInfoRef?.formData,
    authFormData: childComp?.authConfigRef?.formData,
    frontFormData: childComp?.frontConfigRef?.frontConfigData,
    backFormData: childComp?.backConfigRef?.backConfigData,
    ...(isModelProxy
      ? {}
      : {
        hasNoRequestParams: hasNoRequestParams.value,
        requestParams: requestParamsRef?.getSnapshot(),
        responseParams: responseParamsRef?.getSnapshot(),
      }),
  };
};

// 前端配置变更同步
const handleFrontConfigChange = (config: typeof frontConfig.value) => {
  frontConfig.value = config;
};

onMounted(async () => {
  await init();
  handleSetFormDataBack();
});
</script>

<style lang="scss" scoped>
.resource-config-create-wrapper {
  display: flex;
  flex-direction: column;
  min-height: 100%;

  :deep(.collapse-cls) {
    margin-bottom: 0;

    .bk-collapse-item {
      margin-bottom: 16px;
      background-color: var(--ag-bg-surface);
      box-shadow: var(--ag-shadow-card);
    }
  }

  .edit-footer {
    position: sticky;
    bottom: 0;
    z-index: 2;
    flex-shrink: 0;
    height: 52px;
    margin-top: auto;
    line-height: 52px;
    background-color: var(--ag-bg-surface);
    border: 1px solid var(--ag-border-color);
    border-right: 0;
    border-left: 0;
  }

  :deep(.panel-header) {
    display: flex;
    align-items: center;
    padding: 24px;
    cursor: pointer;

    .title {
      margin-left: 8px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-primary);
    }

    .sub-title {
      margin-left: 12px;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-muted);
    }

    .panel-header-show {
      transform: rotate(0deg);
      transition: var(--ag-transition-base);
    }

    .panel-header-hide {
      transform: rotate(-90deg);
      transition: var(--ag-transition-base);
    }
  }

  :deep(.bk-collapse-content) {
    padding-top: 0 !important;
    padding-left: 24px !important;

    .bk-input--text,
    .bk-select-tag-input {
      font-size: var(--ag-font-size-base);

      &::placeholder {
        font-size: var(--ag-font-size-base);
      }
    }
  }
}
</style>
