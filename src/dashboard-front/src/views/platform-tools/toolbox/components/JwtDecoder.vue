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
      <div class="section-header">
        <span class="header-title">Encoded</span>
        <span class="header-subtitle">{{ t('（可以在文本框内粘贴令牌）') }}</span>
      </div>
      <div
        class="section-main"
        @click="handleInputClick"
      >
        <BkInput
          ref="tokenInputRef"
          v-model="token"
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
          {{ t('解密') }}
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
      <div class="section-header">
        <span class="header-title">Decode</span>
        <span class="header-subtitle">{{ t('（以下是解密的内容）') }}</span>
      </div>
      <div class="section-main">
        <Collapse title="Header">
          <template #header>
            <div class="jwt-block-header">
              <span class="jwt-block-title">Header</span>
              <span
                class="copy-action"
                @click.stop
              >
                <BkButton
                  theme="primary"
                  text
                  class="copy-btn"
                  @click="() => handleCopy(decodedHeader)"
                >
                  <AgIcon
                    class="icon"
                    name="copy"
                  />
                  <span>{{ t('复制') }}</span>
                </BkButton>
              </span>
            </div>
          </template>
          <pre v-bk-xss-html="highlightJson(decodedHeader)" />
        </Collapse>
        <Collapse title="Payload">
          <template #header>
            <div class="jwt-block-header">
              <span class="jwt-block-title">Payload</span>
              <span
                class="copy-action"
                @click.stop
              >
                <BkButton
                  theme="primary"
                  text
                  class="copy-btn"
                  @click="() => handleCopy(decodedPayload)"
                >
                  <AgIcon
                    class="icon"
                    name="copy"
                  />
                  <span>{{ t('复制') }}</span>
                </BkButton>
              </span>
            </div>
          </template>
          <pre v-bk-xss-html="highlightJson(decodedPayload)" />
        </Collapse>
        <div
          v-if="decodeErrorMsg"
          class="decode-error-message"
        >
          <span>{{ t('Decode 失败') }}:</span>
          <span>{{ decodeErrorMsg }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import {
  type JwtHeader,
  type JwtPayload,
  jwtDecode,
} from 'jwt-decode';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import { copy as copyToClipboard } from '@/utils/copy';
import { highlightCode } from '@/utils/highlight';
import Collapse from '@/views/platform-tools/components/Collapse.vue';

const { t } = useI18n();

const token = ref('');
const decodedHeader = ref<JwtHeader>({});
const decodedPayload = ref<JwtPayload>({});
const decodeErrorMsg = ref('');

const tokenInputRef = useTemplateRef('tokenInputRef');

const handleInputClick = () => {
  tokenInputRef.value?.focus();
};

const handleDecodeClick = () => {
  decodeErrorMsg.value = '';
  try {
    decodedHeader.value = jwtDecode<JwtHeader>(token.value, { header: true });
    decodedPayload.value = jwtDecode<JwtPayload>(token.value);
  }
  catch (e) {
    const err = e as Error;
    decodeErrorMsg.value = err.message;
    decodedHeader.value = {};
    decodedPayload.value = {};
  }
};

const handleClear = () => {
  decodeErrorMsg.value = '';
  token.value = '';
  decodedHeader.value = {};
  decodedPayload.value = {};
};

const stringifyJson = (value: unknown) => JSON.stringify(value, null, 4);

const highlightJson = (value: unknown) => highlightCode(stringifyJson(value), 'json');

const handleCopy = (value: unknown) => {
  copyToClipboard(stringifyJson(value));
};

</script>

<style lang="scss" scoped>
.jwt-decoder-wrapper {
  display: flex;
  gap: 16px;
  height: 100%;

  .encoded-section-wrapper, .decode-section-wrapper {
    .section-header {
      margin-bottom: 12px;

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
  }

  .encoded-section-wrapper {
    display: flex;
    flex-direction: column;
    width: 500px;
    height: 100%;
    padding-bottom: 26px;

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

    .section-footer {
      display: flex;
      justify-content: space-between;
    }
  }

  .decode-section-wrapper {
    flex-grow: 1;
    height: 100%;

    .section-main {
      max-height: calc(100% - 61px);
      overflow-y: auto;
    }

    .jwt-block-header {
      display: flex;
      flex: 1;
      align-items: center;
      justify-content: space-between;
      width: 100%;
      height: 32px;
      padding-right: 12px;
      line-height: 32px;

      .jwt-block-title {
        margin-left: 5px;
        font-size: var(--ag-font-size-base);
        font-weight: 700;
        line-height: 32px;
        color: var(--ag-text-primary);
      }

      .copy-action {
        display: inline-flex;
        align-items: center;
        height: 32px;
        line-height: 1;
      }

      .copy-btn {
        display: inline-flex;
        align-items: center;
        font-size: var(--ag-font-size-xs);
        line-height: 1;

        span {
          margin-left: 2px;
        }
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
}
</style>
