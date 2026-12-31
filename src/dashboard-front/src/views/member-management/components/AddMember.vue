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
    :title="t('新增成员')"
    :width="720"
    quick-close
    render-directive="if"
    :before-close="handleBeforeClose"
  >
    <div class="pt-20px px-24px pb-8px">
      <!-- 人员选择器内部 input 不支持 autocomplete 配置，在 form 上统一关闭，避免浏览器输入记忆遮挡候选浮层 -->
      <BkForm
        form-type="vertical"
        autocomplete="off"
        :model="formData"
      >
        <BkFormItem
          :label="t('用户名')"
          property="usernames"
          required
          error-display-type="normal"
        >
          <UserSelector
            v-model="formData.usernames"
            :placeholder="t('请输入人员名称搜索')"
            has-delete-icon
          />
        </BkFormItem>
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
import UserSelector from '@/components/user/user-selector/Index.vue';
import { createGatewayMembers } from '@/services/source/gateway/member';
import { useGateway } from '@/stores/useGateway';
import PermissionModel from './PermissionModel.vue';
import {
  getRoleLabel,
  getRolePermissions,
} from '../utils';
import { MEMBER_ROLES, type MemberRole } from '@/constants/gateway-permission';

const isShow = defineModel<boolean>('isShow', { default: false });

const emit = defineEmits<{
  done: []
}>();

const { t } = useI18n();
const route = useRoute();
const gatewayStore = useGateway();
const { initSidebarFormData, isSidebarClosed } = useSidebar();

const formData = ref<{
  usernames: string[]
  role: MemberRole
}>({
  usernames: [],
  role: 'operator',
});

const apigwId = computed(() => Number(route.params.id));
const isAIGateway = computed(() => gatewayStore.isAIGateway);

const {
  loading: submitting,
  run: submitMembers,
} = useAgRequest(
  (data: {
    username: string
    role: MemberRole
  }[]) => createGatewayMembers(apigwId.value, data),
  {
    immediate: false,
    concurrency: 'drop',
    onSuccess: ({ created, skipped }) => {
      Message({
        theme: skipped.length ? 'warning' : 'success',
        message: skipped.length
          ? t('已添加 {created} 名成员，以下成员已存在，已跳过并保留原角色：{usernames}', {
            created: created.length,
            usernames: skipped.map(member => member.username).join(', '),
          })
          : t('添加成功'),
      });
      isShow.value = false;
      emit('done');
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
    usernames: [],
    role: 'operator',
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

const handleConfirm = () => {
  if (submitting.value) {
    return;
  }
  if (!formData.value.usernames.length) {
    Message({
      theme: 'error',
      message: t('请选择人员'),
    });
    return;
  }

  const data = [...new Set(formData.value.usernames)].map(username => ({
    username,
    role: formData.value.role,
  }));
  // 错误由统一 HTTP 封装提示，保留表单以便重试。
  submitMembers(data);
};

</script>

<style lang="scss" scoped>
.permission-summary {
  padding: 12px 16px;
  margin-top: -18px;
  margin-bottom: 16px;
  font-size: var(--ag-font-size-xs);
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
