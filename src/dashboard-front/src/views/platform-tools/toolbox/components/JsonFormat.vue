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
  <div class="jwt-decoder-wrapper">
    <div class="encoded-section-wrapper">
      <div class="section-header encode-section-header">
        <span class="header-title">JSON</span>
        <span class="header-subtitle">{{ t('（可以在文本框内粘贴待转化的内容）') }}</span>
      </div>
      <div
        class="section-main"
        @click="handleInputClick"
      >
        <BkInput
          ref="jsonInputRef"
          v-model="jsonString"
          class="encoded-input-wrapper"
          type="textarea"
          :placeholder="t('请输入')"
          clearable
          :resize="false"
        />
      </div>
      <div class="section-footer">
        <BkButton
          theme="primary"
          class="w-330px"
          @click="handleDecodeClick"
        >
          {{ t('格式化') }}
        </BkButton>
        <BkButton
          class="w-160px"
          @click="handleClear"
        >
          {{ t('清空') }}
        </BkButton>
      </div>
    </div>
    <div class="decode-section-wrapper">
      <div class="flex items-center justify-between decode-section-header">
        <div class="section-header">
          <span class="header-title">{{ t('转化结果') }}</span>
          <span class="header-subtitle">{{ t('（以下是转化的结果）') }}</span>
        </div>
        <div>
          <BkButton
            theme="primary"
            text
            class="copy-btn"
            @click="handleCopyClick"
          >
            <AgIcon
              class="icon"
              name="copy"
            />
            <span>{{ t('复制') }}</span>
          </BkButton>
        </div>
      </div>
      <div class="section-main">
        <div
          v-if="!errorMsg"
          class="decode-result"
        >
          <pre v-bk-xss-html="highlightJson(result)" />
        </div>
        <div
          v-else
          class="decode-result decode-error-message"
        >
          <span>{{ t('转化失败') }}:</span>
          <span>{{ errorMsg }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import AgIcon from '@/components/base/ag-icon/Index.vue';
import { copy as copyToClipboard } from '@/utils/copy';
import highlightJs from 'highlight.js/lib/common';

const { t } = useI18n();

const jsonString = ref<string>('');
const result = ref<string>('');
const errorMsg = ref<string>('');

const jsonInputRef = useTemplateRef('jsonInputRef');

const handleInputClick = () => {
  jsonInputRef.value?.focus();
};

const handleDecodeClick = () => {
  errorMsg.value = '';
  try {
    result.value = JSON.stringify(JSON.parse(jsonString.value), null, 4);
  }
  catch (e) {
    const err = e as Error;
    errorMsg.value = err.message;
    result.value = '';
  }
};

const handleClear = () => {
  errorMsg.value = '';
  jsonString.value = '';
  result.value = '';
};

const handleCopyClick = () => {
  copyToClipboard(result.value);
};

const highlightJson = (value: string) => {
  if (!value) {
    return '';
  }

  return highlightJs.highlight(value, { language: 'json' }).value;
};

</script>

<style lang="scss" scoped>
.jwt-decoder-wrapper {
  display: flex;
  gap: 16px;
  height: 100%;

  .encoded-section-wrapper, .decode-section-wrapper {
    .encode-section-header,
    .decode-section-header {
      margin-bottom: 12px;
    }

    .section-header {
      .header-title {
        font-size: var(--ag-font-size-base);
        font-weight: 700;
        color: var(--ag-text-primary);
      }

      .header-subtitle {
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
        color: var(--ag-text-muted);
      }
    }

    .section-main {
      flex-grow: 1;
      margin-bottom: 16px;

      .encoded-input-wrapper {
        position: relative;
        height: 100%;

        :deep(textarea) {
          height: 100%;
          padding: 10px 16px;
        }

        :deep(.show-clear-only-hover.bk-textarea--clear-icon) {
          position: absolute;
          top: 8px;
          right: -2px;
          display: block !important;
        }
      }
    }
  }

  .encoded-section-wrapper {
    display: flex;
    flex-direction: column;
    width: 500px;
    height: 100%;
    padding-bottom: 26px;

    .section-footer {
      display: flex;
      justify-content: space-between;
    }
  }

  .decode-section-wrapper {
    display: flex;
    flex-grow: 1;
    flex-direction: column;
    padding-bottom: 58px;
    overflow-y: auto;

    .decode-section-header {
      position: sticky;
      top: 0;
      background-color: var(--ag-bg-surface);

      .copy-btn {
        font-size: var(--ag-font-size-xs);

        span {
          margin-left: 2px;
        }
      }
    }

    .decode-result {
      height: 100%;
      padding: 12px 28px;
      background: var(--ag-bg-subtle);

      pre {
        white-space: pre-wrap;
      }
    }

    .decode-error-message {
      color: var(--ag-color-danger-hover);
    }
  }
}

.show-notice-wrapper {
  .encoded-section-wrapper {
    padding-bottom: 66px;
  }

  .decode-section-wrapper {
    padding-bottom: 98px;
  }
}
</style>
