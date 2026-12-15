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

import { describe, expect, it, vi } from 'vitest';

vi.mock('@/locales', () => ({
  t: (key: string) => key,
}));

vi.mock('@/utils/highlight', () => ({
  highlightCode: (str: string) => str,
}));

import {
  RESOURCE_DOC_EDITOR_TOOLBARS,
  buildResourceDocPreviewParams,
  enhanceResourceDocCodeBlocks,
  normalizeResourceDocLanguage,
  renderResourceDocMarkdown,
} from '../resource-doc';

describe('views/resource-management/utils/resource-doc', () => {
  it('规范化文档语言并正确渲染 Markdown 与构建预览参数', () => {
    expect(normalizeResourceDocLanguage('en')).toBe('en');
    expect(normalizeResourceDocLanguage('zh')).toBe('zh');
    expect(normalizeResourceDocLanguage('')).toBe('zh');
    expect(normalizeResourceDocLanguage(null)).toBe('zh');

    expect(renderResourceDocMarkdown('')).toBe('');
    expect(renderResourceDocMarkdown('# 标题')).toContain('<h1>标题</h1>');
    expect(RESOURCE_DOC_EDITOR_TOOLBARS.fullscreen).toBe(true);

    expect(buildResourceDocPreviewParams({
      name: 'preview_api',
      method: 'POST',
      path: '/preview',
      backend: {
        name: 'default',
        config: { timeout: 30 },
      },
      doc: 'ignored',
      _localId: 1,
      _unchecked: false,
    }, 'en')).toEqual({
      review_resource: {
        name: 'preview_api',
        method: 'POST',
        path: '/preview',
        backend_name: 'default',
        backend_config: { timeout: 30 },
      },
      doc_language: 'en',
    });
  });

  it('代码块复制增强重复执行保持单层包裹且容忍空容器', () => {
    expect(() => enhanceResourceDocCodeBlocks(null, '复制')).not.toThrow();

    const container = document.createElement('div');
    const pre = document.createElement('pre');
    const code = document.createElement('code');
    code.textContent = 'const a = 1;';
    pre.appendChild(code);
    container.appendChild(pre);

    enhanceResourceDocCodeBlocks(container, '复制');
    enhanceResourceDocCodeBlocks(container, '复制');

    expect(container.querySelectorAll('.pre-wrapper')).toHaveLength(1);
    expect(container.querySelectorAll('.ag-copy-btn')).toHaveLength(1);
  });
});
