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
  <BkAlert
    :theme="theme"
    class="[&_.bk-alert-wraper]:items-start [&_.bk-alert-wraper]:px-14px [&_.bk-alert-wraper]:py-10px
      [&_.bk-alert-icon-info]:mt-3px [&_.bk-alert-title]:font-700 [&_.bk-alert-title]:lh-20px
      [&_.bk-alert-title]:color-[var(--ag-text-primary)] [&_.bk-alert-description]:mt-4px
      [&_.bk-alert-description]:lh-20px"
  >
    <template #title>
      {{ t('仅脚本、后台服务等需要使用应用凭证调用时，才需申请应用权限。') }}
    </template>
    <template v-if="bothEnabled">
      <div>{{ t('通过以下方式接入 MCP Server，无需申请应用权限：') }}</div>
      <ul class="mx-0 mt-4px mb-0 lh-20px color-[var(--ag-text-secondary)]">
        <li
          v-for="item in tipList"
          :key="item.key"
          class="relative list-none pl-12px not-first:mt-4px before:absolute before:top-8px before:left-2px before:w-4px
            before:h-4px before:rounded-full before:bg-[var(--ag-color-primary)] before:content-['']
            [.bk-alert-warning_&::before]:bg-[var(--ag-color-warning)]"
        >
          {{ item.description }}
          <PersonalTokenDocLink v-if="item.showDoc" />
        </li>
      </ul>
    </template>
    <div
      v-else-if="oauthEnabled"
      class="color-[var(--ag-text-secondary)]"
    >
      {{ t('将配置导入 IDE 后，在自动打开的浏览器中完成授权即可使用，无需申请应用权限。') }}
    </div>
    <div
      v-else-if="personalTokenEnabled"
      class="color-[var(--ag-text-secondary)]"
    >
      {{ t('在请求头中配置个人令牌即可直接调用，无需申请应用权限。') }}
      <PersonalTokenDocLink />
    </div>
  </BkAlert>
</template>

<script lang="ts" setup>
import PersonalTokenDocLink from '@/views/agent/mcp-market/components/PersonalTokenDocLink.vue';

interface IProps {
  theme?: 'info' | 'warning'
  oauthEnabled?: boolean
  personalTokenEnabled?: boolean
}

const {
  theme = 'info',
  oauthEnabled = false,
  personalTokenEnabled = false,
} = defineProps<IProps>();

const { t } = useI18n();

const bothEnabled = computed(() => oauthEnabled && personalTokenEnabled);

const oauthDescription = computed(() => {
  if (theme === 'warning') {
    return t('OAuth2 公开客户端：导入 IDE 配置后自动拉起浏览器授权。');
  }
  return t('OAuth2 公开客户端：将配置导入 IDE 或一键安装后，在自动打开的浏览器中完成授权。');
});

const personalDescription = computed(() => {
  if (theme === 'warning') {
    return t('个人令牌：配置个人令牌即可直接调用。');
  }
  return t('个人令牌：在请求头中配置个人令牌即可直接调用。');
});

const tipList = computed(() => [
  {
    key: 'oauth',
    description: oauthDescription.value,
    showDoc: false,
  },
  {
    key: 'personal',
    description: personalDescription.value,
    showDoc: true,
  },
]);
</script>
