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

import hljs from 'highlight.js/lib/core';
import bash from 'highlight.js/lib/languages/bash';
import diff from 'highlight.js/lib/languages/diff';
import dockerfile from 'highlight.js/lib/languages/dockerfile';
import go from 'highlight.js/lib/languages/go';
import http from 'highlight.js/lib/languages/http';
import ini from 'highlight.js/lib/languages/ini';
import java from 'highlight.js/lib/languages/java';
import javascript from 'highlight.js/lib/languages/javascript';
import json from 'highlight.js/lib/languages/json';
import markdown from 'highlight.js/lib/languages/markdown';
import plaintext from 'highlight.js/lib/languages/plaintext';
import python from 'highlight.js/lib/languages/python';
import shell from 'highlight.js/lib/languages/shell';
import sql from 'highlight.js/lib/languages/sql';
import typescript from 'highlight.js/lib/languages/typescript';
import xml from 'highlight.js/lib/languages/xml';
import yaml from 'highlight.js/lib/languages/yaml';
// 随高亮模块按需加载代码高亮样式，避免进入首屏 CSS
import 'highlight.js/styles/github.css';

// 按需注册 API 网关文档、SDK 示例与调试工具实际涉及的语言白名单，避免打包 common 全套 37 种语言；
// 如后续文档需高亮其他语言，请在此显式按需注册。
hljs.registerLanguage('bash', bash);
hljs.registerLanguage('diff', diff);
hljs.registerLanguage('dockerfile', dockerfile);
hljs.registerLanguage('go', go);
hljs.registerLanguage('http', http);
hljs.registerLanguage('ini', ini);
hljs.registerLanguage('java', java);
hljs.registerLanguage('javascript', javascript);
hljs.registerLanguage('json', json);
hljs.registerLanguage('markdown', markdown);
hljs.registerLanguage('plaintext', plaintext);
hljs.registerLanguage('python', python);
hljs.registerLanguage('shell', shell);
hljs.registerLanguage('sql', sql);
hljs.registerLanguage('typescript', typescript);
hljs.registerLanguage('xml', xml);
hljs.registerLanguage('yaml', yaml);

export { hljs };

// 超过该长度的文本同步高亮会明显阻塞主线程，直接按纯文本展示
const HIGHLIGHT_MAX_LENGTH = 100_000;

const escapeHTML = (str: string) =>
  str.replace(/&/g, '&#38;').replace(/"/g, '&#34;').replace(/'/g, '&#39;').replace(/</g, '&#60;');

/**
 * 高亮代码，返回可直接交给 v-bk-xss-html 渲染的 HTML
 * @param code 原始代码
 * @param language highlight.js 语言名，如 bash、yaml、json、markdown；
 *   显式传入未注册语言时直接按纯文本安全转义，避免在有限语言集内误判错高亮
 * @param fallbackToAuto 仅当未标注 language 时是否自动识别语言；
 *   文档类无标注围栏代码块传 true，源码预览传 false 按纯文本转义
 */
export const highlightCode = (code: string, language?: string, fallbackToAuto = false) => {
  if (!code) {
    return '';
  }
  if (code.length > HIGHLIGHT_MAX_LENGTH) {
    return escapeHTML(code);
  }
  const normalizedLanguage = language?.trim();
  if (normalizedLanguage) {
    if (!hljs.getLanguage(normalizedLanguage)) {
      return escapeHTML(code);
    }
    try {
      return hljs.highlight(code, {
        language: normalizedLanguage,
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
