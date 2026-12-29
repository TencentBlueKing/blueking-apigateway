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

import { describe, expect, it } from 'vitest';
import { createMarkdownRenderer } from '@/utils/markdown';

const parseFragment = (html: string) => {
  const template = document.createElement('template');
  template.innerHTML = html;
  return template.content;
};

describe('createMarkdownRenderer', () => {
  it('默认渲染链接并按锚点区分打开方式', () => {
    const { renderMarkdown } = createMarkdownRenderer();
    const { html } = renderMarkdown('[官网](https://example.com) [相对](./guide.md) [锚点](#sec)');

    expect(html).toContain('<a href="https://example.com" target="_blank" rel="noopener noreferrer">官网</a>');
    expect(html).toContain('<a href="./guide.md" target="_blank" rel="noopener noreferrer">相对</a>');
    expect(html).toContain('<a href="#sec">锚点</a>');
  });

  it('withLink 为 false 时关闭链接渲染，仅保留链接文本', () => {
    const { renderMarkdown } = createMarkdownRenderer({ withLink: false });
    const { html } = renderMarkdown([
      '[技能说明](./references/guide.md) 与 [官网](https://example.com)',
      '',
      '<https://raw.example.com> [引用链接][ref]',
      '',
      '<a href="./html-guide.md" title="guide">HTML 链接</a> <span>普通标签</span>',
      '',
      '[ref]: ./references/ref.md',
    ].join('\n'));
    const fragment = parseFragment(html);

    expect(fragment.querySelectorAll('a')).toHaveLength(0);
    expect(fragment.querySelectorAll('[href]')).toHaveLength(0);
    expect(fragment.textContent).toContain('技能说明');
    expect(fragment.textContent).toContain('官网');
    expect(fragment.textContent).toContain('https://raw.example.com');
    expect(fragment.textContent).toContain('引用链接');
    expect(fragment.textContent).toContain('HTML 链接');
    expect(fragment.querySelector('span')?.textContent).toBe('普通标签');
  });

  it('withLink 为 false 时按实际元素移除 a，不破坏属性字面量也不重新拼出链接', () => {
    const { renderMarkdown } = createMarkdownRenderer({ withLink: false });
    const { html } = renderMarkdown([
      '<div><img alt="示例 <a> 标签"><a href="./html-guide.md">Guide</a><span>普通标签</span></div>',
      '',
      '<div><<a>a href="./value-guide.md">Value Guide</a></div>',
      '',
      '<div><a href="./nested.md"><span class="inner">嵌套内容</span><img src="./logo.png" alt="logo"></a></div>',
    ].join('\n'));
    const fragment = parseFragment(html);

    expect(fragment.querySelectorAll('a')).toHaveLength(0);
    expect(fragment.querySelectorAll('[href]')).toHaveLength(0);
    const [attrBlock, rebuiltBlock, nestedBlock] = Array.from(fragment.querySelectorAll('div'));
    expect(attrBlock?.querySelector('img')?.getAttribute('alt')).toBe('示例 <a> 标签');
    expect(attrBlock?.textContent).toBe('Guide普通标签');
    expect(attrBlock?.querySelector('span')?.textContent).toBe('普通标签');
    expect(rebuiltBlock?.textContent).toContain('Value Guide');
    expect(nestedBlock?.querySelector('span.inner')?.textContent).toBe('嵌套内容');
    expect(nestedBlock?.querySelector('img')?.getAttribute('alt')).toBe('logo');
  });
});
