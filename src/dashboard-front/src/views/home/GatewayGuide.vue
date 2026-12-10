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
  <section class="guide-wrapper">
    <section class="main">
      <section class="header">
        <p class="success-icon">
          <AgIcon
            name="check-circle-shape"
            size="42"
          />
        </p>
        <div class="title">
          {{ t('网关（{name}）创建成功', { name: gatewayName }) }}
        </div>
        <div class="tips">
          {{ t('接下来您可以按照开发指引，完成网关的开发，或进入环境概览查看环境信息') }}
        </div>
        <div>
          <BkButton
            theme="primary"
            @click="handleGoToEnvOverview"
          >
            {{ t('环境概览') }}
          </BkButton>
          <BkButton
            class="ml-8px"
            @click="handleClose"
          >
            {{ t('关闭') }}
          </BkButton>
        </div>
      </section>
      <section
        v-bkloading="{ loading: isLoading }"
        class="min-h-200px"
      >
        <AgMarkdownViewer
          v-if="markdownHtml"
          :markdown-html="markdownHtml"
        />
        <div
          v-else-if="!isLoading"
          class="text-center"
        >
          <BkException
            scene="part"
            :type="isError ? '500' : 'empty'"
            :description="isError ? t('开发指引获取失败') : t('暂无数据')"
          />
          <BkButton
            v-if="isError"
            class="mt-20px w-120px"
            theme="primary"
            @click="getGuide"
          >
            {{ t('重试') }}
          </BkButton>
        </div>
      </section>
    </section>
  </section>
</template>

<script lang="ts" setup>
import MarkdownIt from 'markdown-it';
import { highlightCode } from '@/utils/highlight';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import AgMarkdownViewer from '@/components/base/ag-markdown-viewer/Index.vue';
import { getGuideDocs } from '@/services/source/gateway/gateway';
import { getGatewayDisplayName } from '@/utils/gateway-name';

const { t } = useI18n();
const router = useRouter();
const route = useRoute();

const gateway = computed(() => ({
  name: route.params.name as string,
  display_name: route.query.displayName as string,
  id: Number(route.params.id),
}));
const gatewayName = computed(() => getGatewayDisplayName(gateway.value));

const markdownHtml = ref('');
const isLoading = ref(false);
const isError = ref(false);

const md = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

const getGuide = async () => {
  isLoading.value = true;
  isError.value = false;
  try {
    const data = await getGuideDocs(gateway.value.id);
    markdownHtml.value = data.content ? md.render(data.content) : '';
  }
  catch {
    markdownHtml.value = '';
    isError.value = true;
  }
  finally {
    isLoading.value = false;
  }
};

watch(
  () => gateway.value.id,
  () => {
    if (gateway.value.id) {
      getGuide();
    }
  },
  { immediate: true },
);

const handleGoToEnvOverview = () => {
  router.push({
    name: 'StageOverview',
    params: { id: gateway.value.id },
  });
};

const handleClose = () => {
  router.push({
    name: 'Home',
  });
};

</script>

<style lang="scss" scoped>
.guide-wrapper {
  box-sizing: border-box;
  width: 1280px;
  padding: 16px 0 24px;
  margin: 0 auto;

  .main {
    padding: 24px;
    background: var(--ag-bg-surface);
    border-radius: var(--ag-radius-sm);
    box-shadow: var(--ag-shadow-card);
  }

  .header {
    margin-bottom: 32px;
    text-align: center;

    .success-icon {
      margin-bottom: 18px;

      i {
        color: #65c389;
      }
    }

    .title {
      font-size: var(--ag-font-size-xl);
      color: var(--ag-text-primary);
    }

    .tips {
      margin: 12px 0 24px;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-secondary);
    }
  }
}

:deep(.timeline-title-with-tag) {
  display: inline-flex;
  gap: 6px;
  align-items: center;
}

:deep(.progress-subtitle) {
  font-size: var(--ag-font-size-xs);
  line-height: 20px;
  color: var(--ag-text-muted);
}

:deep(.progress-p) {
  margin-bottom: 4px;
}

:deep(.bk-timeline-content) {
  word-break: normal !important;
}

:deep(.ag-markdown-view pre) {
  background: var(--ag-bg-page);
}

:deep(.ag-markdown-view code) {
  color: var(--ag-text-secondary);
}

:deep(.ag-markdown-view .ag-copy-btn) {
  color: var(--ag-color-primary);
  background: var(--ag-bg-page);
}

</style>
