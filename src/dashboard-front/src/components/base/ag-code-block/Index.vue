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

<!--
  通用代码块：highlight.js 高亮 + 可选复制按钮
  dark 主题的 token 配色在组件内局部定义，禁止全局引入 highlight.js 主题样式，
  否则会覆盖 main.ts 中的 github 主题，导致其他模块（如 markdown 文档）的代码高亮变样
-->
<template>
  <div
    class="ag-code-block"
    :class="[`is-${theme}`, { 'has-copy': showCopy }]"
  >
    <span
      v-if="showCopy"
      class="ag-code-block-copy"
      @click="handleCopy"
    >
      <AgIcon
        name="copy-info"
        size="16"
      />
    </span>
    <div class="ag-code-block-body">
      <pre><code v-bk-xss-html="highlightedCode" /></pre>
    </div>
  </div>
</template>

<script setup lang="ts">
import { copy } from '@/utils/copy';
import { highlightCode } from '@/utils/highlight';

interface IProps {
  /** 代码内容 */
  code?: string
  /** highlight.js 语言名，未指定或未注册时按纯文本展示 */
  language?: string
  /** dark：深色卡片（CLI 文档）；light：浅色代码块（源码预览、文档） */
  theme?: 'dark' | 'light'
  /** 是否展示右上角复制按钮 */
  showCopy?: boolean
}

const {
  code = '',
  language = 'bash',
  theme = 'dark',
  showCopy = true,
} = defineProps<IProps>();

const highlightedCode = computed(() => highlightCode(code, language));

const handleCopy = () => copy(code);
</script>

<style lang="scss" scoped>
.ag-code-block {
  position: relative;
  overflow: hidden;
  border-radius: var(--ag-radius-sm);

  &-copy {
    position: absolute;
    top: 10px;
    right: 12px;
    z-index: 1;
    display: flex;
    align-items: center;
    font-size: var(--ag-font-size-xs);
    color: #8c8f99;
    cursor: pointer;
    transition: color var(--ag-transition-base);

    &:hover {
      color: var(--ag-text-disabled);
    }
  }

  &-body {
    box-sizing: border-box;
    padding: 12px 16px;
    overflow: auto;

    pre {
      padding: 0;
      margin: 0;
      background: transparent;

      code {
        font-family: var(--ag-font-family-mono);
        font-size: 13px;
        line-height: 20px;
        word-break: normal;
        overflow-wrap: normal;
        tab-size: 2;
        white-space: pre;
      }
    }
  }

  :deep(.hljs-emphasis),
  :deep(.hljs-comment),
  :deep(.hljs-quote) {
    font-style: normal;
  }

  // 深色卡片，token 配色沿用 highlight.js 的 vs2015 主题；
  // 这里覆盖主要 token，未列出的 token 会回落到全局 github 主题（浅色），
  // 若要在深色底上展示更多语言，请在此补充对应 token

  &.is-dark {
    background: #242424;

    .ag-code-block-body pre code {
      color: var(--ag-text-disabled);
    }

    :deep(code) {
      .hljs-comment,
      .hljs-quote {
        color: #57a64a;
      }

      .hljs-string,
      .hljs-meta .hljs-string {
        color: #d69d85;
      }

      .hljs-built_in,
      .hljs-type {
        color: #4ec9b0;
      }

      .hljs-variable,
      .hljs-template-variable {
        color: #bd63c5;
      }

      .hljs-keyword,
      .hljs-literal,
      .hljs-symbol,
      .hljs-name {
        color: #569cd6;
      }

      .hljs-number,
      .hljs-class {
        color: #b8d7a3;
      }

      .hljs-attr,
      .hljs-attribute {
        color: #9cdcfe;
      }

      .hljs-title,
      .hljs-subst,
      .hljs-function,
      .hljs-params {
        color: #dcdcdc;
      }

      .hljs-section {
        color: #ffd700;
      }

      .hljs-meta,
      .hljs-tag,
      .hljs-doctag {
        color: #9b9b9b;
      }

      .hljs-bullet,
      .hljs-selector-tag,
      .hljs-selector-id,
      .hljs-selector-class {
        color: #d7ba7d;
      }
    }
  }

  // 浅色代码块，复用 main.ts 引入的 github 主题配色
  &.is-light {
    background: var(--ag-bg-page);

    .ag-code-block-body {
      padding: 16px;

      pre {
        code {
          font-size: var(--ag-font-size-xs);
          color: var(--ag-text-primary);
          word-break: break-all;
          white-space: pre-wrap;
        }
      }
    }
  }

  &.is-light.has-copy .ag-code-block-body {
    padding-right: 48px;
  }
}
</style>
