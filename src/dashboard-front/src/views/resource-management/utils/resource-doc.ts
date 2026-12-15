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

import MarkdownIt from 'markdown-it';
import type { IMavonEditorToolbars } from '@/components/base/ag-markdown-editor';
import { t } from '@/locales';
import type { IResourceImportDocPreviewInputSLZ } from '@/services/types/gateway/resource.ts';
import { createCodeCopyButton } from '@/utils/copy';
import { highlightCode } from '@/utils/highlight';

export type ResourceDocLanguage = 'zh' | 'en';
export type ResourceDocEditMode = 'create' | 'edit';

export interface IResourceDocBackend {
  name?: string
  config?: object | null
}

export interface IResourceDocTarget {
  id?: number | null
  name?: string
  method?: string
  path?: string
  backend?: IResourceDocBackend
  doc?: unknown
  _localId?: unknown
  _unchecked?: unknown
}

export interface IResourceDocLanguageOption {
  label: string
  value: ResourceDocLanguage
}

/** 资源文档 Markdown 编辑器统一工具栏配置 */
export const RESOURCE_DOC_EDITOR_TOOLBARS: IMavonEditorToolbars = {
  bold: true,
  italic: true,
  header: true,
  underline: true,
  strikethrough: false,
  mark: true,
  superscript: false,
  subscript: false,
  quote: true,
  ol: true,
  ul: true,
  link: true,
  imagelink: false,
  code: true,
  table: true,
  fullscreen: true,
  readmodel: true,
  htmlcode: false,
  help: false,
  undo: false,
  redo: false,
  trash: false,
  save: false,
  navigation: false,
  alignleft: true,
  aligncenter: true,
  alignright: true,
  subfield: true,
  preview: true,
};

const markdownRenderer = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

/** 规范化资源文档语言，仅接受 zh / en，默认回退为 zh */
export const normalizeResourceDocLanguage = (lang?: string | null): ResourceDocLanguage => (
  lang === 'en' ? 'en' : 'zh'
);

/** 将资源文档 Markdown 内容渲染为带代码高亮的 HTML */
export const renderResourceDocMarkdown = (content: string): string => (
  content ? markdownRenderer.render(content) : ''
);

/** 为预览容器中的代码块包裹复制按钮，跳过已包裹节点避免重复嵌套 */
export const enhanceResourceDocCodeBlocks = (container: HTMLElement | null, copyTitle = t('复制')): void => {
  if (!container) {
    return;
  }

  container.querySelectorAll('pre').forEach((preEl) => {
    if (preEl.parentElement?.classList.contains('pre-wrapper')) {
      return;
    }

    const parentDiv = document.createElement('div');
    const codeBox = document.createElement('div');
    const codeEl = preEl.querySelector('code');
    const code = codeEl?.innerText ?? codeEl?.textContent ?? '';

    parentDiv.className = 'pre-wrapper';
    codeBox.className = 'code-box';
    parentDiv.appendChild(createCodeCopyButton(code, copyTitle));
    if (codeEl) {
      codeBox.appendChild(codeEl);
    }
    preEl.appendChild(codeBox);
    preEl.parentNode?.replaceChild(parentDiv, preEl);
    parentDiv.appendChild(preEl);
  });
};

/** 组装资源导入预览文档接口入参 */
export const buildResourceDocPreviewParams = (
  resource: IResourceDocTarget,
  docLanguage: ResourceDocLanguage,
): IResourceImportDocPreviewInputSLZ => {
  const { backend, doc: _doc, _localId, _unchecked, ...restOfResource } = resource;

  return {
    review_resource: {
      ...restOfResource,
      backend_name: backend?.name,
      backend_config: { ...backend?.config },
    },
    doc_language: docLanguage,
  };
};
