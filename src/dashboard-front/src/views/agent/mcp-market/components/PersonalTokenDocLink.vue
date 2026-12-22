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
  <span
    v-if="docLink"
    class="ml-4px color-[var(--ag-color-primary)] cursor-pointer hover:color-[var(--ag-color-primary-hover)]"
    data-test="personal-token-doc-link"
    @click="handleOpenDoc"
  >
    {{ t('查看文档') }}
    <AgIcon
      name="jump"
      size="12"
      class="ml-4px color-inherit"
    />
  </span>
  <template v-else />
</template>

<script lang="ts" setup>
import { openExternalLink } from '@/utils/safe-open';
import { useEnv } from '@/stores/useEnv';
import AgIcon from '@/components/base/ag-icon/Index.vue';

const { t } = useI18n();
const envStore = useEnv();

const docLink = computed(
  () => envStore.env.DOC_LINKS?.AUTH_PERSONAL_TOKEN || envStore.env.DOC_LINKS?.PERSONAL_TOKEN || '',
);

const handleOpenDoc = () => {
  if (docLink.value) {
    openExternalLink(docLink.value, '_blank');
  }
};
</script>
