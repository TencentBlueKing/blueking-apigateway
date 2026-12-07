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

import hljs from 'highlight.js/lib/common';

// 超过该长度的文本同步高亮会明显阻塞主线程，直接按纯文本展示
const HIGHLIGHT_MAX_LENGTH = 100_000;

const escapeHTML = (str: string) =>
  str.replace(/&/g, '&#38;').replace(/"/g, '&#34;').replace(/'/g, '&#39;').replace(/</g, '&#60;');

/**
 * 高亮代码，返回可直接交给 v-bk-xss-html 渲染的 HTML
 * @param code 原始代码
 * @param language highlight.js 语言名，如 bash、yaml、json、markdown
 * @param fallbackToAuto 语言未指定或未注册时是否自动识别语言；
 *   文档类代码块（markdown 围栏无语言标注）传 true，源码预览传 false 按纯文本转义
 */
export const highlightCode = (code: string, language?: string, fallbackToAuto = false) => {
  if (!code) {
    return '';
  }
  if (code.length > HIGHLIGHT_MAX_LENGTH) {
    return escapeHTML(code);
  }
  if (language && hljs.getLanguage(language)) {
    try {
      return hljs.highlight(code, {
        language,
        ignoreIllegals: true,
      }).value;
    }
    catch {
      return escapeHTML(code);
    }
  }
  if (fallbackToAuto) {
    return hljs.highlightAuto(code).value;
  }
  return escapeHTML(code);
};
