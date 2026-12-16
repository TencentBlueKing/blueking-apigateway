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
    v-model="isShow"
    :show-mask="false"
    :title="title"
    v-bind="$attrs"
    :width="400"
  >
    <template #default>
      <div
        ref="target"
        class="content-wrapper"
      >
        <div class="msg-list">
          <div class="msg-item msg-user">
            {{ message }}
          </div>
          <div
            v-if="response && !loading"
            class="msg-item msg-assistant"
          >
            <div v-bk-xss-html="markdownHTML" />
          </div>
        </div>
        <BkLoading
          v-if="loading"
          class="w-full justify-center"
        />
      </div>
    </template>
  </AgSideslider>
</template>

<script lang="ts" setup>
import { getAICompletion } from '@/services/source/gateway/ai';
import { useGateway } from '@/stores/useGateway';
import { onClickOutside } from '@vueuse/core';
import { Message } from 'bkui-vue';
import MarkdownIt from 'markdown-it';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';
import { highlightCode } from '@/utils/highlight';

interface IProps {
  title?: string
  message?: string
  messageType?: string
}

const isShow = defineModel<boolean>({
  required: true,
  default: false,
});

const {
  title = 'AI',
  message = '',
  messageType = 'log_analysis',
} = defineProps<IProps>();

const gatewayStore = useGateway();
const { t } = useI18n();

const response = ref('');
const markdownHTML = ref('');
const loading = ref(false);
const target = useTemplateRef<HTMLElement>('target');

const md = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

const apigwId = computed(() => gatewayStore.apigwId);

watch(() => message, () => {
  getResponse();
});

const getResponse = async () => {
  if (!message) {
    return;
  }
  try {
    loading.value = true;
    response.value = '';
    markdownHTML.value = '';
    const { content } = await getAICompletion(apigwId.value, {
      inputs: {
        input: message,
        type: messageType,
        enable_streaming: false,
      },
    });
    if (content === null) {
      Message({
        theme: 'warning',
        message: t('AI 未返回内容，请重试'),
      });
      return;
    }
    response.value = content;
    markdownHTML.value = md.render(content);
  }
  finally {
    loading.value = false;
  }
};

onClickOutside(target, () => {
  isShow.value = false;
});

</script>

<style lang="scss" scoped>
:deep(.bk-sideslider-header) {
  // 隐藏关闭按钮
  .bk-sideslider-close {
    display: none;
  }

  .bk-sideslider-title {
    padding-left: 16px;
  }
}

.content-wrapper {
  padding: 16px;

  .msg-list {
    .msg-item {
      padding: 10px 12px;
      margin: 0 0 24px;
      font-size: var(--ag-font-size-base);
      line-height: 1.5;
      color: var(--ag-text-primary);
      word-break: break-all;
      white-space: pre-wrap;
      border-radius: var(--ag-radius-md);

      &.msg-user {
        background: var(--ag-color-primary-light);
      }

      &.msg-assistant {
        white-space: break-spaces;
        background: var(--ag-bg-subtle);
      }
    }
  }
}
</style>
