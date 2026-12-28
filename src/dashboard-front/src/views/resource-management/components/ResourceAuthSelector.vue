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
  <div
    class="resource-auth-selector"
    :class="{ 'is-compact': compact }"
  >
    <DefinePermissionRow>
      <div class="auth-followup-row">
        <span>{{ t('校验应用权限') }}</span>
        <BkSwitcher
          :model-value="resourcePermRequired"
          theme="primary"
          size="small"
          @change="setResourcePermRequired"
        />
        <p class="auth-hint">
          {{ resourcePermHint }}
        </p>
      </div>
    </DefinePermissionRow>

    <BkRadioGroup
      v-model="selectedAuthOption"
      class="auth-options"
    >
      <div class="auth-option-row">
        <div
          class="auth-option"
          :class="{ 'is-active': selectedAuthKind === 'user' }"
          @click="handleSelectKind('user')"
        >
          <BkRadio label="user">
            {{ t('用户认证') }}
          </BkRadio>
          <div class="auth-hint auth-option-hint">
            <BkOverflowTitle
              type="tips"
              resizeable
              class="auth-option-hint-text"
            >
              {{ t('适用于需要校验用户身份的接口') }}
            </BkOverflowTitle>
          </div>
        </div>
        <div
          class="auth-option"
          :class="{ 'is-active': selectedAuthKind === 'app' }"
          @click="handleSelectKind('app')"
        >
          <BkRadio label="app">
            {{ t('应用认证') }}
          </BkRadio>
          <div class="auth-hint auth-option-hint">
            <BkOverflowTitle
              type="tips"
              resizeable
              class="auth-option-hint-text"
            >
              {{ t('适用于需要校验应用身份的接口') }}
            </BkOverflowTitle>
          </div>
        </div>
        <div
          v-bk-tooltips="{
            content: t('当前网关不允许设置为不认证'),
            disabled: allowNoAuth,
          }"
          class="auth-option"
          :class="{
            'is-active': selectedAuthOption === 'none',
            'is-disabled': !allowNoAuth,
          }"
          @click="handleSelectKind('')"
        >
          <BkRadio
            label="none"
            :disabled="!allowNoAuth"
          >
            {{ t('不认证') }}
          </BkRadio>
          <div class="auth-hint auth-option-hint">
            <BkOverflowTitle
              type="tips"
              resizeable
              class="auth-option-hint-text"
            >
              {{ t('适用于完全无需校验的接口') }}
            </BkOverflowTitle>
          </div>
        </div>
      </div>
      <div
        v-if="selectedAuthKind === 'user'"
        class="auth-extra"
        @click.stop
      >
        <BkCheckboxGroup
          v-model="selectedUserAuthMethods"
          class="auth-method-group"
        >
          <div
            v-for="option in userAuthOptions"
            :key="option.value"
            class="auth-method-item"
          >
            <div class="auth-method-main">
              <BkCheckbox
                :label="option.value"
                :before-change="option.value === 'oauth' ? beforeOAuthChange : undefined"
              >
                {{ option.label }}
              </BkCheckbox>
              <BkOverflowTitle
                :key="option.hint"
                type="tips"
                resizeable
                class="auth-hint"
              >
                {{ option.hint }}
              </BkOverflowTitle>
            </div>
            <div
              v-if="option.value === 'oauth' && oauthEnabled"
              class="auth-followup"
            >
              <ReusePermissionRow />
            </div>
          </div>
        </BkCheckboxGroup>
      </div>

      <div
        v-if="selectedAuthKind === 'app'"
        class="auth-extra"
        @click.stop
      >
        <ReusePermissionRow />
      </div>
    </BkRadioGroup>

    <BkAlert
      v-if="isAuthEmpty"
      theme="warning"
      :title="t('网关不校验调用方身份，请确认接口无需提供任何票据可以直接调用。')"
    />

    <div
      v-if="authDocLink"
      class="auth-doc-row"
    >
      <BkButton
        size="small"
        theme="primary"
        text
        class="inline-flex items-center text-12px!"
        @click.stop="handleViewAuthDoc"
      >
        {{ t('查看认证详细说明文档') }}
        <AgIcon
          name="jump"
          size="12"
          class="ml-4px"
        />
      </BkButton>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { openExternalLink } from '@/utils/safe-open';
import { createReusableTemplate } from '@vueuse/core';
import { popInfoBox } from '@/utils/pop-info-box';
import { useEnv } from '@/stores/useEnv';
import type { IResourceAuthFormConfig } from '@/types/resource';
import {
  type AuthKind,
  type UserAuthMethod,
  applyAuthKind,
  applyUserAuthMethods,
  getAuthKind,
  getUserAuthMethods,
  isAuthConfigEmpty,
} from '@/utils/auth-config';

interface IProps {
  compact?: boolean
  allowNoAuth?: boolean
  hasSavedAuthorization?: boolean
}

const authConfig = defineModel<IResourceAuthFormConfig>('authConfig', {
  type: Object,
  required: true,
});

const {
  compact = false,
  allowNoAuth = true,
  hasSavedAuthorization = false,
} = defineProps<IProps>();

const { t } = useI18n();
const envStore = useEnv();
const [DefinePermissionRow, ReusePermissionRow] = createReusableTemplate();

const userAuthOptions = computed(() => [
  {
    value: 'personal' as const,
    label: t('个人令牌'),
    hint: t('适用于 Agent、脚本、本地工具等，以指定用户身份调用接口。'),
  },
  {
    value: 'public' as const,
    label: t('公开客户端'),
    hint: t('适用于移动端 App、桌面客户端及单页应用等调用接口场景。'),
  },
  {
    value: 'oauth' as const,
    label: t('OAuth2 授权'),
    hint: t('适用于用户委托蓝鲸应用场景，登录用户完成跳转授权后，应用可以使用该用户授权身份调用接口。'),
  },
]);

const userAuthMethods = computed<UserAuthMethod[]>(() => getUserAuthMethods(authConfig.value));
const pendingOAuthRemoval = shallowRef<(confirmed: boolean) => void>();
const pendingOAuthInfoBox = shallowRef<ReturnType<typeof popInfoBox>>();
const lastUserAuthMethods = ref<UserAuthMethod[]>(['oauth']);
const selectedUserAuthMethods = computed<UserAuthMethod[]>({
  get: () => userAuthMethods.value,
  set: (methods: UserAuthMethod[]) => {
    authConfig.value = applyUserAuthMethods(authConfig.value, methods);
  },
});
const selectedAuthKind = computed<AuthKind>({
  get: () => getAuthKind(authConfig.value),
  set: (kind: AuthKind) => {
    if (kind === '' && !allowNoAuth) {
      return;
    }
    authConfig.value = applyAuthKind(authConfig.value, kind, lastUserAuthMethods.value);
  },
});
const selectedAuthOption = computed<AuthKind | 'none'>({
  get: () => selectedAuthKind.value || 'none',
  set: (option) => {
    selectedAuthKind.value = option === 'none' ? '' : option;
  },
});
const authDocLink = computed(() => envStore.env.DOC_LINKS.AUTH || envStore.env.DOC_LINKS.GUIDE);
const oauthEnabled = computed(() => userAuthMethods.value.includes('oauth'));
const resourcePermRequired = computed(() => !!authConfig.value.resource_perm_required);
const isAuthEmpty = computed(() => isAuthConfigEmpty(authConfig.value));
const resourcePermHint = computed(() => {
  if (resourcePermRequired.value) {
    return t('开启后，应用需先申请资源权限，通过后才能调用。');
  }
  return selectedAuthKind.value === 'user'
    ? t('关闭后，任意蓝鲸应用经用户授权后都可以调用。')
    : t('关闭后，任意蓝鲸应用都可以调用。');
});

watch(userAuthMethods, (methods) => {
  if (selectedAuthKind.value === 'user') {
    lastUserAuthMethods.value = methods;
  }
}, { immediate: true });

const finishOAuthRemoval = (confirmed: boolean, hideDialog = false) => {
  const resolve = pendingOAuthRemoval.value;
  const infoBox = pendingOAuthInfoBox.value;
  pendingOAuthRemoval.value = undefined;
  pendingOAuthInfoBox.value = undefined;
  if (hideDialog) {
    infoBox?.hide?.();
  }
  resolve?.(confirmed);
};

// 只有直接取消已保存的 OAuth2 授权才需要确认。
const beforeOAuthChange = (checked: boolean | string | number) => {
  if (checked || !hasSavedAuthorization) return true;
  return new Promise<boolean>((resolve) => {
    finishOAuthRemoval(false, true);
    pendingOAuthRemoval.value = resolve;
    pendingOAuthInfoBox.value = popInfoBox({
      isShow: true,
      type: 'warning',
      title: t('确定取消 OAuth2 授权？'),
      subTitle: () => h('div', [
        h('div', t('取消 OAuth2 授权后，网关不再校验应用 ID、应用密钥。')),
        h('div', { class: 'mt-8px' }, t('已按应用配置的频率限制、权限校验都会失效。')),
      ]),
      confirmText: t('确定取消'),
      cancelText: t('取消'),
      confirmButtonTheme: 'danger',
      onConfirm: () => finishOAuthRemoval(true),
      onCancel: () => finishOAuthRemoval(false),
    });
  });
};

const handleSelectKind = (kind: AuthKind) => {
  selectedAuthKind.value = kind;
};

const setResourcePermRequired = (required: boolean) => {
  authConfig.value = {
    ...authConfig.value,
    resource_perm_required: required,
  };
};

const handleViewAuthDoc = () => {
  if (authDocLink.value) {
    openExternalLink(authDocLink.value, '_blank');
  }
};

onBeforeUnmount(() => finishOAuthRemoval(false, true));
</script>

<style lang="scss" scoped>
.resource-auth-selector {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 700px;

  &.is-compact {
    max-width: none;
  }
}

.auth-doc-row {
  display: flex;
  align-items: center;
}

.auth-option-hint {
  display: flex;
  align-items: center;
  min-width: 0;
}

.auth-option-hint-text {
  flex: 1;
  min-width: 0;
}

:deep(.bk-radio-label),
:deep(.bk-checkbox-label) {
  font-size: var(--ag-font-size-base);
  line-height: 22px;
  color: var(--ag-text-primary);
}

:deep(.bk-checkbox),
:deep(.bk-radio) {
  display: flex;
  align-items: center;
  height: auto;
  min-height: 0;
  margin-bottom: 0;
  line-height: 22px;
}

.auth-options {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}

.auth-option-row {
  display: flex;
  gap: 12px;
  align-items: stretch;
  width: 100%;
}

.auth-option {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding: 14px 16px;
  cursor: pointer;
  background: var(--ag-bg-surface);
  border: 1px solid var(--ag-border-color);
  border-radius: var(--ag-radius-sm);
  transition: border-color var(--ag-transition-base), background-color var(--ag-transition-base);

  &:hover {
    border-color: var(--ag-color-primary-border);
  }

  &.is-active {
    background: #f5f9ff;
    border-color: var(--ag-color-primary);
  }

  &.is-disabled {
    cursor: not-allowed;
    background: var(--ag-bg-subtle);
    border-color: var(--ag-border-color);

    :deep(.bk-radio-label),
    :deep(.bk-checkbox-label) {
      color: var(--ag-text-disabled);
    }
  }

  .auth-hint {
    padding-left: 22px;
  }
}

.auth-method-item .auth-method-main {
  display: flex;
  gap: 12px;
  align-items: center;
  min-width: 0;

  :deep(.bk-checkbox) {
    flex-shrink: 0;
  }

  .auth-hint {
    flex: 1;
    min-width: 0;
    padding-left: 0;
  }
}

.auth-hint {
  margin: 0;
  font-size: var(--ag-font-size-xs);
  line-height: 18px;
  color: var(--ag-text-muted);
}

.auth-method-group {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 100%;
}

.auth-method-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px;
  background: var(--ag-bg-surface);
  border: 1px solid transparent;
  border-radius: var(--ag-radius-sm);
  transition: border-color var(--ag-transition-base), background-color var(--ag-transition-base);

  &:hover {
    border-color: var(--ag-border-color);
  }

  .auth-hint {
    padding-left: 24px;
  }
}

.auth-followup {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  margin-top: 8px;
  margin-left: 24px;
  background: var(--ag-bg-page);
  border-radius: var(--ag-radius-sm);
}

.auth-extra {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  background: var(--ag-bg-page);
  border-radius: var(--ag-radius-sm);

  > .auth-hint {
    padding-left: 0;
  }
}

.auth-followup-row {
  display: flex;
  gap: 12px;
  align-items: center;
  min-width: 0;

  > span {
    flex-shrink: 0;
    font-size: 13px;
    line-height: 20px;
    color: var(--ag-text-primary);
  }
}

.auth-followup .auth-hint {
  padding-left: 0;
}

</style>
