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
    v-model="authSliderConfig.isShow"
    :width="800"
    :init-data="initData"
    :title=" t('主动授权') "
    ext-cls="app-auth-slider"
    @closed="handleCancel"
    @compare="handleCompare"
  >
    <template #default>
      <div class="app-auth-slider-content">
        <div class="ag-span-title">
          {{ t('你将对指定的蓝鲸应用添加访问资源的权限') }}
        </div>
        <BkForm
          ref="authFormRef"
          :label-width="120"
          class="mb-20px"
          :model="curAuthData"
        >
          <BkFormItem
            :label="t('蓝鲸应用 ID')"
            :rules="rules.bk_app_code"
            property="bk_app_code"
            class="m-l-15px"
            required
          >
            <BkInput
              ref="appCodeRef"
              v-model="curAuthData.bk_app_code"
              class="w-256px"
              :placeholder="t('请输入应用 ID')"
            />
          </BkFormItem>
          <BkFormItem
            :label="t('有效时间')"
            :rules="rules.expire_type"
            property="expire_type"
            class="m-l-15px m-b-30px"
            required
          >
            <BkRadioGroup v-model="curAuthData.expire_type">
              <BkRadio
                label="permanent"
                class="m-r-15px"
              >
                {{ t('永久有效') }}
              </BkRadio>
              <BkRadio label="custom">
                <BkInput
                  ref="expireTypeRef"
                  v-model="curAuthData.expire_days"
                  type="number"
                  :min="1"
                  :max="MAX_EXPIRE_DAYS"
                  :precision="0"
                  :placeholder="t('请输入正整数')"
                  class="w-117px m-r-5px"
                  @focus="curAuthData.expire_type = 'custom'"
                />
                {{ t('天') }}
              </BkRadio>
            </BkRadioGroup>
          </BkFormItem>
          <BkFormItem
            :rules="rules.dimension"
            :label-width="0"
            property="dimension"
            class="auth-resource m-b-0!"
            required
          >
            <div class="ag-span-title mb-16px!">
              {{ t('请选择要授权的资源') }}
            </div>
            <div class="m-l-20px">
              <BkRadioGroup
                v-model="curAuthData.dimension"
                class="ag-resource-radio"
              >
                <BkRadio label="api">
                  {{ t('按网关') }}
                  <span v-bk-tooltips="t('包括网关下所有资源，包括未来新创建的资源')">
                    <i class="apigateway-icon icon-ag-help" />
                  </span>
                </BkRadio>
                <BkRadio
                  label="resource"
                  class="m-l-0!"
                >
                  {{ t('按资源') }}
                  <span v-bk-tooltips="t('仅包含当前选择的资源')">
                    <i class="apigateway-icon icon-ag-help" />
                  </span>
                </BkRadio>
              </BkRadioGroup>
              <div
                v-if="['resource'].includes(curAuthData.dimension)"
                class="ag-transfer-box"
              >
                <BkTransfer
                  ref="dimensionRef"
                  :source-list="resourceTransferList"
                  display-key="name"
                  setting-key="id"
                  :title="[t('未选资源'), t('已选资源')]"
                  class="proactive-auth-transfer"
                  searchable
                  @change="handleResourceChange"
                >
                  <template #source-option="data">
                    <div class="w-full flex items-center">
                      <span
                        :title="data.name"
                        class="min-w-0 flex-1 transfer-source-item"
                      >
                        {{ data.name }}
                      </span>
                      <BkTag
                        v-if="data.kind === 'ai'"
                        theme="info"
                        class="ml-6px flex-shrink-0"
                      >
                        {{ t('模型代理 API') }}
                      </BkTag>
                    </div>
                  </template>
                  <template #target-option="data">
                    <div class="transfer-source-item">
                      {{ data.name }}
                    </div>
                  </template>
                </BkTransfer>
              </div>
            </div>
          </BkFormItem>
        </BkForm>
      </div>
    </template>
    <template #footer>
      <div class="p-l-50px">
        <BkButton
          class="w-88px"
          theme="primary"
          @click="handleSave"
        >
          {{ t('保存') }}
        </BkButton>
        <BkButton
          class="m-l-8px w-88px"
          @click="handleCancel"
        >
          {{ t('取消') }}
        </BkButton>
      </div>
    </template>
  </AgSideslider>
</template>

<script lang="ts" setup>
import { Transfer as BkTransfer, Form } from 'bkui-vue';
import { cloneDeep } from 'lodash-es';
import { t } from '@/locales';
import type { IBkInputInstance } from '@/types/bkui-extensions';
import type { IFormMethod } from '@/types/common';
import type { IAuthData, IResource } from '@/types/permission';
import {
  authApiPermission,
  authResourcePermission,
} from '@/services/source/gateway/permission';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';

type ISliderParams = {
  isShow: boolean
  isLoading: boolean
  title: string
};

interface IProps {
  sliderParams?: ISliderParams
  authData?: IAuthData
  resourceList?: IResource[]
}

interface IEmits {
  (
    e: 'update:sliderParams',
    value: ISliderParams,
  ): void

  (
    e: 'update:authData',
    value: IAuthData,
  ): void

  (e: 'confirm'): void
}

const {
  sliderParams = {
    isShow: false,
    title: '',
  },
  authData = {
    bk_app_code: '',
    dimension: 'api',
    expire_type: 'permanent',
    expire_days: null,
    resource_ids: [],
  },
  resourceList = [],
} = defineProps<IProps>();

const emits = defineEmits<IEmits>();

// 后端以 2100-01-01（UTC）作为永久授权的到期时间，到期时间达到该时刻的授权会被展示为“永久”。
// 后端对 expire_days 没有上下界校验（负数会立即过期，过大会报错），自定义天数只能由前端约束
const NEVER_EXPIRES_AT = Date.UTC(
  2100,
  0,
  1,
);
const DAY_MS = 24 * 60 * 60 * 1000;
// 自定义有效期的最大天数：保证“当前时间 + 天数”早于永久授权的到期时间
const MAX_EXPIRE_DAYS = Math.floor((NEVER_EXPIRES_AT - Date.now()) / DAY_MS) - 1;

const route = useRoute();

const authFormRef = useTemplateRef<InstanceType<typeof Form> & IFormMethod>('authFormRef');
const appCodeRef = useTemplateRef<IBkInputInstance>('appCodeRef');
const expireTypeRef = useTemplateRef<IBkInputInstance>('expireTypeRef');
const dimensionRef = useTemplateRef<InstanceType<typeof BkTransfer>>('dimensionRef');
const transferIsAllEl = ref<Element | null>(null);
const transferInputEl = ref<HTMLInputElement | null>(null);
const clearIconEl = ref<Element | null>(null);
const transferSourceList = ref<IResource[]>([]);
const transferTargetList = ref<IResource[]>([]);
const searchTargetList = ref<IResource[]>([]);
const resourceTransferList = ref<IResource[]>([]);
const resourceTransferListBack = ref<IResource[]>([]);
const initData = ref({
  bk_app_code: '',
  expire_type: 'permanent',
  expire_days: null,
  resource_ids: [],
  dimension: 'api',
});
const rules = reactive({
  bk_app_code: [
    {
      required: true,
      message: t('请输入蓝鲸应用 ID'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => {
        const codeReg = /^[a-z][a-z0-9-_]+$/;
        if (!codeReg.test(value)) {
          return false;
        }
        return true;
      },
      message: t('蓝鲸应用 ID 格式不正确，只能包含：小写字母、数字、连字符(-)、下划线(_)，首字母必须是字母'),
      trigger: 'blur',
    },
  ],
  expire_type: [
    {
      validator: (value: string) => {
        if (['custom'].includes(value) && !isValidExpireDays(curAuthData.value.expire_days)) {
          return false;
        }
        return true;
      },
      message: t(
        '请输入 1 到 {max} 之间的整数天数',
        { max: MAX_EXPIRE_DAYS },
      ),
      trigger: 'change',
    },
  ],
  dimension: [
    {
      validator: (value: string) => {
        if (['resource'].includes(value) && !curAuthData.value.resource_ids.length) {
          return false;
        }
        return true;
      },
      message: t('请选择要授权的资源'),
      trigger: 'change',
    },
  ],
});

const authSliderConfig = computed({
  get: () => sliderParams,
  set: (params: ISliderParams) => {
    emits(
      'update:sliderParams',
      params,
    );
  },
});

const curAuthData = computed({
  get: () => authData,
  set: (params: IAuthData) => {
    emits(
      'update:authData',
      params,
    );
  },
});

watch(
  authSliderConfig.value,
  ({ isShow }: { isShow: boolean }) => {
    if (isShow) {
      resourceTransferList.value = cloneDeep(resourceList);
      resourceTransferListBack.value = cloneDeep(resourceList);
    }
  },
  { immediate: true },
);

watch(
  curAuthData.value,
  (authData: IAuthData) => {
    if (['resource'].includes(authData.dimension)) {
      nextTick(() => {
        const transferSourceEl = document.querySelector('.proactive-auth-transfer .source-list');
        transferIsAllEl.value = transferSourceEl?.querySelector('.select-all') ?? null;
        transferInputEl.value = transferSourceEl?.querySelector('input') ?? null;
        transferIsAllEl.value?.addEventListener(
          'click',
          handleSetSearchAll,
          { capture: true },
        );
        transferInputEl.value?.addEventListener(
          'input',
          getTransferSearch as EventListener,
          { capture: true },
        );
      });
    }
  },
);

// 自定义有效期：1 到 MAX_EXPIRE_DAYS 之间的整数天（“永久”只通过单选项提交 null）
const isValidExpireDays = (value: number | string | null | undefined) => {
  if (value === null || value === undefined || value === '') {
    return false;
  }
  const days = Number(value);
  return Number.isInteger(days) && days >= 1 && days <= MAX_EXPIRE_DAYS;
};

// 主动授权 不同选项，数据的更改
const formatData = () => {
  const cloned = cloneDeep(curAuthData.value);
  return {
    ...cloned,
    expire_days: cloned.expire_type.includes('permanent') ? null : cloned.expire_days,
    resource_ids: cloned.dimension.includes('api') ? null : cloned.resource_ids,
  };
};

const handleScrollView = (el: HTMLInputElement | HTMLElement) => {
  el.scrollIntoView({
    behavior: 'smooth',
    block: 'center',
  });
};

const handleCompare = (callback: (data: IAuthData) => void) => {
  callback(cloneDeep(curAuthData.value));
};

// 选择授权的资源数量发生改变触发
const handleResourceChange = (
  sourceList: IResource[],
  targetList: IResource[],
  targetValueList: number[],
) => {
  // 这里change会触发两次
  setTimeout(
    () => {
      transferSourceList.value = [...sourceList];
      transferTargetList.value = [...targetList];
      const isTargetEmpty = document.querySelector('.proactive-auth-transfer .target-list .empty');
      if (isTargetEmpty && dimensionRef.value!.selectListSearch.length < resourceTransferListBack.value.length) {
        searchTargetList.value = [];
        curAuthData.value.resource_ids = [];
        resourceTransferList.value = cloneDeep(resourceTransferListBack.value);
      }
      if (searchTargetList.value.length) {
        curAuthData.value.resource_ids = searchTargetList.value.map(item => item.id);
      }
      else {
        curAuthData.value.resource_ids = targetValueList;
      }
    },
    100,
  );
};

// 设置transfer组件搜索状态选择全部交互
function handleSetSearchAll() {
  searchTargetList.value = [];
  const searchKeyword = dimensionRef.value!.selectSearchQuery;
  // 获取搜索列表的数据
  if (searchKeyword) {
    const transferEl = document.querySelector('.proactive-auth-transfer');
    const sourceEl = transferEl?.querySelector('.source-list > ul');
    // 获取所有li下transfer-source-item元素
    const sourceItems = sourceEl?.querySelectorAll('.transfer-source-item');
    if (sourceItems) {
      const itemTexts = Array.from(sourceItems).map((item) => {
        return item.textContent!.trim();
      });
      searchTargetList.value = resourceTransferListBack.value.filter(item =>
        itemTexts.includes(item.name) || transferTargetList.value.map(target => target.id).includes(item.id),
      );
    }
    // 重置已选资源
    setTimeout(
      () => {
        dimensionRef.value!.selectedList = searchTargetList.value;
      },
      0,
    );
  }
};

const handleResetTransferData = () => {
  if (!curAuthData.value.resource_ids.length) {
    searchTargetList.value.map(item => item.id);
  }
  const hasSelected = resourceTransferListBack.value.filter(item =>
    curAuthData.value.resource_ids.includes(item.id),
  );
  resourceTransferList.value = resourceTransferListBack.value.filter(item =>
    item.name.indexOf(dimensionRef.value!.selectSearchQuery) > -1
    && !hasSelected.map(target => target.id).includes(item.id),
  );
  setTimeout(
    () => {
      dimensionRef.value!.selectedList = hasSelected;
    },
    0,
  );
};

function handleClearTransferSearch() {
  dimensionRef.value!.selectSearchQuery = '';
  handleResetTransferData();
}

// 获取transfer实时输入值
function getTransferSearch(e: InputEvent) {
  const target = e.target as HTMLInputElement;
  dimensionRef.value!.selectSearchQuery = target.value;
  // 清空按钮实例
  nextTick(() => {
    clearIconEl.value = document.querySelector('.proactive-auth-transfer .source-list .bk-input--clear-icon');
    clearIconEl.value?.addEventListener(
      'click',
      handleClearTransferSearch,
      { capture: true },
    );
  });
  handleResetTransferData();
};

const handleSave = async () => {
  try {
    await authFormRef?.value?.validate();
  }
  catch {
    const {
      bk_app_code,
      dimension,
      expire_type,
      expire_days,
      resource_ids,
    } = curAuthData.value;
    if (!bk_app_code) {
      appCodeRef.value?.focus?.();
      handleScrollView(appCodeRef?.value?.$el);
      return;
    }
    if (['custom'].includes(expire_type) && !isValidExpireDays(expire_days)) {
      expireTypeRef.value?.focus?.();
      handleScrollView(expireTypeRef?.value?.$el);
      return;
    }
    if (['resource'].includes(dimension) && !resource_ids.length) {
      handleScrollView(dimensionRef?.value?.$el);
      return;
    }
  }
  const params = formatData();
  const fetchMethod = ['resource'].includes(params.dimension)
    ? authResourcePermission
    : authApiPermission;
  await fetchMethod(
    Number(route.params.id),
    params,
  );
  handleCancel();
  emits('confirm');
};

const handleCancel = () => {
  authFormRef?.value?.clearValidate();
  curAuthData.value = cloneDeep(initData.value);
  clearIconEl.value?.removeEventListener(
    'click',
    handleClearTransferSearch,
    { capture: true },
  );
  transferIsAllEl.value?.removeEventListener(
    'click',
    handleSetSearchAll,
    { capture: true },
  );
  transferInputEl.value?.removeEventListener(
    'input',
    getTransferSearch as EventListener,
    { capture: true },
  );
  transferIsAllEl.value = null;
  transferInputEl.value = null;
  clearIconEl.value = null;
  transferSourceList.value = [];
  transferTargetList.value = [];
  searchTargetList.value = [];
  authSliderConfig.value.isShow = false;
};
</script>

<style lang="scss" scoped>
.app-auth-slider {
  .app-auth-slider-content {
    padding: 30px 30px 0;

    .ag-span-title {
      margin-bottom: 20px;
      font-size: var(--ag-font-size-base);
      font-weight: bold;
      line-height: 1;
      color: var(--ag-text-regular);
    }

    .ag-resource-radio {
      display: block;

      label {
        display: block;
      }
    }

    .ag-transfer-box {
      padding: 20px;
      background: var(--ag-bg-subtle);
      border: 1px solid var(--ag-border-color-subtle);
      border-radius: var(--ag-radius-sm);

      .bk-transfer {
        color: var(--ag-text-regular);

        :deep(.header) {
          font-weight: normal;
        }

        .transfer-source-item {
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
      }
    }

    .auth-resource {
      :deep(.bk-form-error) {
        margin-top: 4px;
        margin-left: 20px;
      }
    }
  }
}
</style>
