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
  <BkSideslider
    v-model:is-show="isShow"
    :width="720"
    quick-close
    render-directive="if"
    :before-close="handleBeforeClose"
  >
    <template #header>
      <span class="text-14px">{{ t('变更角色') }}</span>
    </template>
    <div class="member-change-slider">
      <div class="member-info">
        <span>{{ t('人员') }}：</span>
        <span v-if="!featureFlagStore.isEnableDisplayName">{{ formData.username }}</span>
        <span v-else><bk-user-display-name :user-id="formData.username" /></span>
      </div>
      <BkForm
        form-type="vertical"
        :model="formData"
      >
        <BkFormItem
          :label="t('角色')"
          property="role"
          required
        >
          <BkRadioGroup v-model="formData.role">
            <BkRadio
              v-for="role in MEMBER_ROLES"
              :key="role"
              :label="role"
            >
              {{ getRoleLabel(role) }}
            </BkRadio>
          </BkRadioGroup>
        </BkFormItem>
      </BkForm>

      <div class="permission-summary">
        <div class="summary-title">
          {{ t('权限内容') }}
        </div>
        <div>
          {{ summaryText }}
        </div>
      </div>

      <PermissionModel
        v-model:highlight-role="formData.role"
        :ai-gateway="isAIGateway"
      />
    </div>
    <template #footer>
      <div class="slider-footer">
        <BkButton
          theme="primary"
          class="min-w-88px"
          :loading="submitting"
          @click="handleConfirm"
        >
          {{ t('确定') }}
        </BkButton>
        <BkButton
          class="min-w-88px"
          @click="handleCancel"
        >
          {{ t('取消') }}
        </BkButton>
      </div>
    </template>
  </BkSideslider>
</template>

<script setup lang="ts">
import { Message } from 'bkui-vue';
import { useSidebar } from '@/hooks/use-sidebar';
import { popInfoBox } from '@/utils/pop-info-box';
import { patchGatewayMember } from '@/services/source/gateway/member';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { useUserInfo } from '@/stores/useUserInfo';
import PermissionModel from './PermissionModel.vue';
import type { IMember } from '../types';
import {
  getRoleLabel,
  getRolePermissions,
} from '../utils';
import { MEMBER_ROLES, type MemberRole } from '@/constants/gateway-permission';

interface IProps {
  adminCount?: number
  member?: IMember
}

const isShow = defineModel<boolean>('isShow', { default: false });

const {
  adminCount = 0,
  member = undefined,
} = defineProps<IProps>();

const emit = defineEmits<{
  done: [member: IMember]
}>();

const { t } = useI18n();
const route = useRoute();
const gatewayStore = useGateway();
const userStore = useUserInfo();
const featureFlagStore = useFeatureFlag();
const { initSidebarFormData, isSidebarClosed } = useSidebar();

const formData = ref<{
  username: string
  role: MemberRole
}>({
  username: '',
  role: 'operator',
});

const apigwId = computed(() => Number(route.params.id));
const isAIGateway = computed(() => gatewayStore.isAIGateway);
const currentUsername = computed(() => userStore.info.username);

const {
  loading: submitting,
  runAsync: submitMemberRoleAsync,
} = useAgRequest(
  (memberId: number, role: MemberRole) => patchGatewayMember(apigwId.value, memberId, { role }),
  {
    immediate: false,
    concurrency: 'drop',
    onSuccess: (updatedMember) => {
      isShow.value = false;
      Message({
        theme: 'success',
        message: t('角色变更成功'),
      });
      emit('done', updatedMember);
    },
  },
);

const summaryText = computed(() => {
  if (formData.value.role === 'administrator') {
    return t('拥有全部权限');
  }
  return getRolePermissions(formData.value.role, isAIGateway.value)
    .map(item => item.label)
    .join(', ');
});

watch(isShow, () => {
  if (isShow.value) {
    resetForm();
    initSidebarFormData(formData.value);
  }
});

const resetForm = () => {
  formData.value = {
    username: member?.username || '',
    role: member?.role || 'operator',
  };
};

const handleBeforeClose = () => {
  return isSidebarClosed(JSON.stringify(formData.value));
};

const handleCancel = async () => {
  const canClose = await handleBeforeClose();
  if (canClose) {
    isShow.value = false;
  }
};

const persist = async (memberId: number, role: MemberRole) => {
  if (submitting.value) {
    return false;
  }
  try {
    // 组件卸载后 runAsync 返回 undefined，但变更可能已生效，因此以是否抛错而非返回值判断能否关闭确认框
    await submitMemberRoleAsync(memberId, role);
    return true;
  }
  catch {
    // 错误由统一 HTTP 封装提示，保留表单/确认框以便重试。
    return false;
  }
};

const handleConfirm = async () => {
  const { username, role } = formData.value;
  if (!member || submitting.value) {
    return;
  }
  if (member.role === role) {
    isShow.value = false;
    return;
  }

  if (member.role === 'administrator' && role !== 'administrator' && adminCount <= 1) {
    Message({
      theme: 'error',
      message: t('至少保留一名管理员'),
    });
    return;
  }

  const memberId = member.id;
  if (username === currentUsername.value && role !== 'administrator') {
    popInfoBox({
      isShow: true,
      type: 'warning',
      title: () => t('确认移除自己的管理员权限？'),
      subTitle: t('您已将自己从管理员列表中移除，移除后您将失去查看和编辑网关的权限。请确认！'),
      confirmText: t('确定'),
      cancelText: t('取消'),
      beforeClose: action => action === 'confirm' ? persist(memberId, role) : true,
    });
    return;
  }

  await persist(memberId, role);
};

</script>

<style lang="scss" scoped>
.member-change-slider {
  padding: 20px 24px 8px;
  font-size: var(--ag-font-size-base);

  :deep(.permission-matrix) {
    font-size: inherit;
  }
}

.member-info {
  display: flex;
  padding: 8px 16px;
  margin-bottom: 24px;
  line-height: 22px;
  color: var(--ag-text-regular);
  overflow-wrap: anywhere;
  background: var(--ag-bg-page);
}

.permission-summary {
  padding: 12px 16px;
  margin: 8px 0 16px;
  font-size: inherit;
  line-height: 20px;
  color: var(--ag-text-regular);
  background: var(--ag-bg-page);
  border-radius: var(--ag-radius-sm);
}

.summary-title {
  margin-bottom: 8px;
  font-weight: 700;
  color: var(--ag-text-primary);
}

.slider-footer {
  display: flex;
  gap: 8px;
}
</style>
