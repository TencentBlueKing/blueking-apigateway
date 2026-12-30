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
    :title="hasAlternativeAuth ? t('申请应用权限') : t('申请权限')"
    :quick-close="false"
    width="480"
    @closed="handleCloseApplyPermissionDialog"
  >
    <PermissionApplyAlert
      v-if="hasAlternativeAuth"
      theme="warning"
      class="mb-16px"
      :oauth-enabled="oauthEnabled"
      :personal-token-enabled="personalTokenEnabled"
    />
    <BkForm
      ref="formRef"
      :model="permissionFormData"
      :rules="rules"
      form-type="vertical"
    >
      <BkFormItem
        property="application"
        class="mb-0! relative"
      >
        <template #label>
          <span class="flex items-center">
            {{ t('选择应用') }}
            <span class="color-#ea3636 pl-4px">*</span>
          </span>
        </template>
        <BkSelect
          v-model="permissionFormData.application"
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
          <template #extension>
            <div class="select-extension">
              <div
                class="select-extension-action"
                @click.stop="handleCreateNewApp"
              >
                <AgIcon
                  name="plus-circle"
                  size="16"
                  class="extension-icon"
                />
                <span>{{ t('新建应用') }}</span>
              </div>
              <div class="select-extension-divider" />
              <div
                class="select-extension-action"
                @click.stop="handleRefreshApps"
              >
                <AgIcon
                  name="refresh-line"
                  size="16"
                  class="extension-icon"
                  :class="{ 'is-loading': isRefreshingApps }"
                />
                <span>{{ t('刷新') }}</span>
              </div>
            </div>
          </template>
        </BkSelect>
      </BkFormItem>
      <div
        v-if="permissionAutoApproveEnabled"
        class="text-12px color-#979ba5 lh-18px mt-4px"
      >
        {{ t('此 MCP Server 已开启权限免审批，提交后将自动审批通过。') }}
      </div>
    </BkForm>
    <template #footer>
      <BkButton
        theme="primary"
        class="mr-8px"
        :loading="isSubmitting"
        :disabled="!permissionFormData.application"
        @click="handleApplyConfirm"
      >
        {{ hasAlternativeAuth ? t('仍要申请') : t('确定') }}
      </BkButton>
      <BkButton @click="handleCloseApplyPermissionDialog">
        {{ t('取消') }}
      </BkButton>
    </template>
  </BkDialog>
</template>

<script lang="tsx" setup>
import { openExternalLink } from '@/utils/safe-open';
import {
  Form,
  InfoBox,
} from 'bkui-vue';
import { marketplacePermissionApply } from '@/services/source/mcp-marketplace';
import { getUserApplicationList } from '@/services/source/me/application';
import type { IMarketplacePermissionApplyOutput } from '@/services/types/mcp-marketplace.ts';
import type { IUserApplicationOutput } from '@/services/types/me/application.ts';
import { useEnv } from '@/stores/useEnv';
import PermissionApplyAlert from '@/views/agent/mcp-market/components/PermissionApplyAlert.vue';
import AgIcon from '@/components/base/ag-icon/Index.vue';

interface IProps {
  mcpId: number
  mcpName?: string
  oauthEnabled?: boolean
  personalTokenEnabled?: boolean
  permissionAutoApproveEnabled?: boolean
}

const isShow = defineModel<boolean>('isShow', { default: false });

const {
  mcpId,
  mcpName = '',
  oauthEnabled = false,
  personalTokenEnabled = false,
  permissionAutoApproveEnabled = false,
} = defineProps<IProps>();

const { t } = useI18n();
const envStore = useEnv();

const hasAlternativeAuth = computed(() => oauthEnabled || personalTokenEnabled);

const formRef = useTemplateRef<InstanceType<typeof Form>>('formRef');
const itsmTicketUrl = ref('');
const permissionFormData = ref<{
  application: string
}>({
  application: '',
});

// 弹窗打开时自动拉取可申请应用列表，支持手动刷新并在关闭/卸载时自动清理过期请求
const {
  data: applicableApps,
  loading: isRefreshingApps,
  refresh: refreshApplicableApps,
} = useAgRequest(
  async () => (await getUserApplicationList()) ?? [],
  {
    initialData: () => [] as IUserApplicationOutput[],
    enabled: isShow,
    onError: () => {
      applicableApps.value = [];
    },
  },
);

const {
  loading: isSubmitting,
  run: submitApplyPermission,
} = useAgRequest(
  async (bkAppCode: string, appName: string) => {
    const res = await marketplacePermissionApply(mcpId, {
      reason: t('申请权限'),
      bk_app_code: bkAppCode,
    });
    const [applyResult] = res as unknown as IMarketplacePermissionApplyOutput[];
    return {
      appName,
      ticketUrl: applyResult?.itsm_ticket_url ?? '',
    };
  },
  {
    immediate: false,
    concurrency: 'drop',
    onSuccess: ({ appName, ticketUrl }) => {
      // 申请接口成功仅代表申请已提交（ITSM 模式下由异步回调完成审批/授权），文案只描述自动审批预期
      const applySuccessParams = {
        name: appName,
        mcp: mcpName,
      };
      itsmTicketUrl.value = ticketUrl;
      isShow.value = false;

      InfoBox({
        type: 'success',
        title: t('权限申请已提交'),
        confirmText: t('完成'),
        content: () => (
          <div>
            <div class="py-12px px-16px text-align-left bg-#f5f7fa mb-16px">
              {permissionAutoApproveEnabled
                ? t('申请成功后，{name} 应用将拥有 {mcp} MCP 所有工具的权限。该服务已开启权限免审批，将自动审批通过。', applySuccessParams)
                : t('申请成功后，{name} 应用将拥有 {mcp} MCP 所有工具的权限。权限审批通过后即可正常使用。', applySuccessParams)}
            </div>
            {
              itsmTicketUrl.value && (
                <div
                  class="color-#3a84ff font-size-14px cursor-pointer"
                  onClick={() => openExternalLink(itsmTicketUrl.value, '_blank')}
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
    onError: (e) => {
      console.error(e);
    },
  },
);

const rules = {
  application: [
    {
      required: true,
      message: t('请选择应用'),
    },
  ],
};

const selectedAppName = computed(() => {
  const app = applicableApps.value.find(item => item.bk_app_code === permissionFormData.value.application);
  return app?.name ?? '';
});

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

const handleApplyConfirm = async () => {
  if (isSubmitting.value) {
    return;
  }
  try {
    await formRef.value?.validate();
  }
  catch (e) {
    console.error(e);
    return;
  }
  submitApplyPermission(permissionFormData.value.application, selectedAppName.value);
};

const handleCloseApplyPermissionDialog = () => {
  isShow.value = false;
  permissionFormData.value.application = '';
  formRef.value?.clearValidate();
};
</script>

<style lang="scss" scoped>
.select-extension {
  display: flex;
  align-items: center;
  width: 100%;
  height: 100%;
  cursor: pointer;

  .select-extension-action {
    display: flex;
    flex: 1;
    align-items: center;
    justify-content: center;
    height: 100%;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-regular);
    transition: color var(--ag-transition-base);

    &:hover {
      color: var(--ag-color-primary);
    }
  }

  .select-extension-divider {
    width: 1px;
    height: 16px;
    background-color: var(--ag-border-color);
  }

  .extension-icon {
    margin-right: 4px;
    color: var(--ag-text-muted);

    &.is-loading {
      cursor: not-allowed;
      opacity: 70%;
      animation: refresh-spin 0.8s linear infinite;
    }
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
</style>
