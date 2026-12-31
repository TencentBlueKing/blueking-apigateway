/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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
  <BkDialog
    v-model:is-show="isShow"
    :title="t('申请权限')"
    :quick-close="false"
    width="480"
    @closed="handleClose"
  >
    <BkForm
      ref="formRef"
      :model="formData"
      :rules="rules"
      form-type="vertical"
    >
      <BkFormItem
        property="application"
        class="relative"
      >
        <template #label>
          <span class="flex items-center">
            {{ t('选择应用') }}
            <span class="color-#ea3636 pl-4px">*</span>
            <AgIcon
              v-bk-tooltips="t('刷新')"
              name="refresh-line"
              size="16"
              color="#3A84FF"
              class="refresh-apps cursor-pointer ml-8px"
              :class="{ 'is-loading': isRefreshingApps }"
              @click.stop="handleRefreshApps"
            />
          </span>
        </template>
        <BkSelect
          v-model="formData.application"
          clearable
          filterable
          :placeholder="t('请选择要申请权限的应用')"
        >
          <BkOption
            v-for="app of applicableApps"
            :id="app.bk_app_code"
            :key="app.bk_app_code"
            :name="`${app.name} (${app.bk_app_code})`"
          />
        </BkSelect>
        <div
          class="new-application flex items-center cursor-pointer"
          @click="handleCreateNewApp"
        >
          <AgIcon
            name="add-small"
            size="22"
            color="#3A84FF"
          />
          <span class="color-#3A84FF ml--2px">{{ t('新建应用') }}</span>
        </div>
      </BkFormItem>
    </BkForm>
    <template #footer>
      <BkButton
        theme="primary"
        class="mr-8px"
        :loading="isSubmitting"
        :disabled="!formData.application"
        @click="handleConfirm"
      >
        {{ t('确定') }}
      </BkButton>
      <BkButton @click="handleClose">
        {{ t('取消') }}
      </BkButton>
    </template>
  </BkDialog>
</template>

<script lang="tsx" setup>
import { openExternalLink } from '@/utils/safe-open';
import {
  type Form,
  InfoBox,
} from 'bkui-vue';
import { getUserApplicationList } from '@/services/source/me/application';
import type { IUserApplicationOutput } from '@/services/types/me/application.ts';
import { useEnv } from '@/stores/useEnv';
import AgIcon from '@/components/base/ag-icon/Index.vue';

interface IProps {
  /** 提交权限申请，返回 ITSM 单据地址（无审批单时返回空字符串） */
  submitPermission: (bkAppCode: string) => Promise<string>
  /** 申请成功提示文案，入参为所选应用名称 */
  getSuccessMessage: (appName: string) => string
}

const isShow = defineModel<boolean>('isShow', { default: false });

const {
  submitPermission,
  getSuccessMessage,
} = defineProps<IProps>();

const { t } = useI18n();
const envStore = useEnv();

const formRef = useTemplateRef<InstanceType<typeof Form>>('formRef');
const formData = ref<{
  application: string
}>({
  application: '',
});

// 弹窗打开时自动拉取可申请应用列表，支持手动刷新（新建应用后无需关闭弹窗），关闭/卸载自动中止过期请求
const {
  data: applicableApps,
  loading: isRefreshingApps,
  refresh: refreshApplicableApps,
} = useAgRequest(
  async () => dedupedApps((await getUserApplicationList()) ?? []),
  {
    initialData: () => [] as IUserApplicationOutput[],
    enabled: isShow,
    onError: (error) => {
      console.error(error);
      applicableApps.value = [];
    },
  },
);

const {
  loading: isSubmitting,
  run: submitApplyPermission,
} = useAgRequest(
  async (bkAppCode: string, appName: string) => ({
    appName,
    ticketUrl: await submitPermission(bkAppCode),
  }),
  {
    immediate: false,
    concurrency: 'drop',
    onSuccess: ({ appName, ticketUrl }) => {
      handleClose();
      InfoBox({
        type: 'success',
        title: t('权限申请已提交'),
        confirmText: t('完成'),
        content: () => (
          <div>
            <div class="py-12px px-16px text-align-left bg-#f5f7fa mb-16px">
              {getSuccessMessage(appName)}
            </div>
            {
              ticketUrl && (
                <div
                  class="color-#3a84ff font-size-14px cursor-pointer"
                  onClick={() => openExternalLink(ticketUrl, '_blank')}
                >
                  {t('查看审批进度')}
                  <AgIcon name="jump" color="#3A84FF" size="16" class="ml-6px" />
                </div>
              )
            }
          </div>
        ),
      });
    },
    onError: (error) => {
      console.error(error);
    },
  },
);

const rules = {
  application: [
    {
      required: true,
      message: t('请选择应用'),
      trigger: 'change',
    },
  ],
};

const selectedAppName = computed(() => {
  const app = applicableApps.value.find(item => item.bk_app_code === formData.value.application);
  return app?.name ?? '';
});

// 重复的 bk_app_code 会让 BkOption 以 id 为键的注册互相覆盖，未被注册的选项在搜索时不会被隐藏，导致搜索结果混入无关项
function dedupedApps(apps: IUserApplicationOutput[]) {
  const seen = new Set<string>();
  return apps.filter((app) => {
    if (seen.has(app.bk_app_code)) return false;
    seen.add(app.bk_app_code);
    return true;
  });
}

// 手动刷新应用列表：新建应用后无需关闭弹窗即可拉取最新列表
const handleRefreshApps = () => {
  if (isRefreshingApps.value) return;
  refreshApplicableApps();
};

const handleCreateNewApp = () => {
  const url = envStore.env.PAAS_APP_CREATE_LINK;
  if (url) {
    openExternalLink(url, '_blank');
  }
};

function handleClose() {
  isShow.value = false;
  formData.value.application = '';
  formRef.value?.clearValidate?.();
}

const handleConfirm = async () => {
  if (isSubmitting.value) {
    return;
  }
  try {
    await formRef.value?.validate();
  }
  catch {
    return;
  }

  submitApplyPermission(formData.value.application, selectedAppName.value);
};
</script>

<style lang="scss" scoped>
.refresh-apps {
  display: inline-flex;
  vertical-align: middle;

  &.is-loading {
    cursor: not-allowed;
    opacity: 70%;
    animation: refresh-spin 0.8s linear infinite;
  }
}

@keyframes refresh-spin {
  from {
    transform: rotate(0deg);
  }

  to {
    transform: rotate(360deg);
  }
}

.new-application {
  position: absolute;
  top: -32px;
  right: 0;
  cursor: pointer;
}
</style>
