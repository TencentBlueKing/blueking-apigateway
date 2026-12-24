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
  <BkPopover
    theme="light"
    placement="bottom"
    :arrow="false"
    :padding="0"
    disable-outside-click
  >
    <div class="toggle-language-icon">
      <AgIcon
        size="22"
        :name="locale === 'en' ? 'toggle-english' : 'toggle-chinese'"
      />
    </div>
    <template #content>
      <div
        class="language-item"
        @click="() => toggleLanguage('zh-cn')"
      >
        <AgIcon
          class="v-middle mr-4px"
          size="18"
          name="toggle-chinese"
        />
        <!-- eslint-disable-next-line vue/no-restricted-syntax -- 语言切换选项固定展示中文自称 -->
        <span>中文</span>
      </div>
      <div
        class="language-item"
        @click="() => toggleLanguage('en')"
      >
        <AgIcon
          class="v-middle mr-4px"
          size="18"
          name="toggle-english"
        />
        <span>English</span>
      </div>
    </template>
  </BkPopover>
</template>

<script setup lang="ts">
import Cookie from 'js-cookie';
import { useEnv } from '@/stores/useEnv';
import { useUserInfo } from '@/stores/useUserInfo';
import { updateUserLanguage } from '@/services/source/external/bk-user';

const { locale } = useI18n();
const router = useRouter();
const envStore = useEnv();
const userInfoStore = useUserInfo();

const toggleLanguage = async (lang: string) => {
  try {
    Cookie.set('blueking_language', lang, { domain: envStore.env.BK_DASHBOARD_COOKIE_DOMAIN || getDomain() });
    const urlTemplate = envStore.env.BK_API_RESOURCE_URL_TMPL?.trim();
    // 环境变量未就绪或未配置模板时跳过接口同步，直接按新语言 Cookie 刷新页面
    if (urlTemplate) {
      const url = urlTemplate
        .replace('{api_name}', 'bk-user-web')
        .replace('{stage_name}', 'prod')
        .replace('{resource_path}', 'api/v3/open-web/tenant/current-user/language/');
      await updateUserLanguage(url, { language: lang }, userInfoStore.info.tenant_id);
    }
  }
  finally {
    router.go(0);
  }
};

const getDomain = () => {
  const { hostname } = window.location;
  if (hostname === 'localhost') {
    return hostname;
  }
  const nameArr = hostname.split('.');
  nameArr.shift();
  return `${nameArr.join('.')}`;
};

</script>

<style lang="scss" scoped>
.toggle-language-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  cursor: pointer;
  border-radius: var(--ag-radius-full);
}

.toggle-language-icon:hover {
  color: var(--ag-text-inverse);
  background-color: #303d55;
}

.language-item {
  display: flex;
  align-items: center;
  padding: 4px 12px;
  margin-top: 5px;
  font-size: var(--ag-font-size-xs);
  color: var(--ag-text-regular);
  cursor: pointer;
}

.language-item:hover {
  background-color: #f3f6f9;
}

.language-item:nth-of-type(1) {
  margin-top: 0;
}
</style>
