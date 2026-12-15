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

vi.mock('@/utils/highlight', () => ({
  highlightCode: (str: string) => str,
}));

import { createMarkdownRenderer } from '@/utils/markdown';
import {
  type IMarkdownActionLabels,
  applyTabIndent,
  applyToolbarAction,
  createHistoryStack,
} from '../toolbar-actions';

const LABELS: IMarkdownActionLabels = {
  bold: '加粗',
  italic: '斜体',
  header: '标题',
  underline: '下划线',
  strikethrough: '删除线',
  mark: '标记',
  quote: '引用',
  ol: '有序列表',
  ul: '无序列表',
  linkText: '链接文本',
  imageAlt: '图片描述',
  code: '代码块',
  col1: '列1',
  col2: '列2',
  col3: '列3',
  content: '内容',
};

describe('ag-markdown-editor/toolbar-actions 与共享 Markdown 渲染器', () => {
  it('支持常见行内格式化、块级前缀、链接/图片、代码块、表格与 CommonMark 对齐块插入', () => {
    const bold = applyToolbarAction('hello world', 6, 11, 'bold', LABELS);
    expect(bold.value).toBe('hello **world**');
    expect(bold.value.slice(bold.selectionStart, bold.selectionEnd)).toBe('world');

    const italicEmpty = applyToolbarAction('', 0, 0, 'italic', LABELS);
    expect(italicEmpty.value).toBe('*斜体*');

    const header = applyToolbarAction('标题文本', 0, 4, 'header', LABELS);
    expect(header.value).toBe('## 标题文本');

    const underline = applyToolbarAction('abc', 0, 3, 'underline', LABELS);
    expect(underline.value).toBe('<u>abc</u>');

    const strike = applyToolbarAction('abc', 0, 3, 'strikethrough', LABELS);
    expect(strike.value).toBe('~~abc~~');

    const mark = applyToolbarAction('abc', 0, 3, 'mark', LABELS);
    expect(mark.value).toBe('<mark>abc</mark>');

    const ol = applyToolbarAction('a\nb', 0, 3, 'ol', LABELS);
    expect(ol.value).toBe('1. a\n2. b');

    const ul = applyToolbarAction('a\nb', 0, 3, 'ul', LABELS);
    expect(ul.value).toBe('- a\n- b');

    const quote = applyToolbarAction('note', 0, 4, 'quote', LABELS);
    expect(quote.value).toBe('> note');

    const link = applyToolbarAction('文档', 0, 2, 'link', LABELS);
    expect(link.value).toBe('[文档](https://)');
    expect(link.value.slice(link.selectionStart, link.selectionEnd)).toBe('https://');

    const image = applyToolbarAction('', 0, 0, 'image', LABELS);
    expect(image.value).toBe('![图片描述](https://)');

    const inlineCode = applyToolbarAction('const x = 1', 0, 11, 'code', LABELS);
    expect(inlineCode.value).toBe('`const x = 1`');

    const blockCode = applyToolbarAction('line1', 5, 5, 'code', LABELS);
    expect(blockCode.value).toBe('line1\n```\n代码块\n```');

    const table = applyToolbarAction('', 0, 0, 'table', LABELS);
    expect(table.value).toContain('| 列1 | 列2 | 列3 |');
    expect(table.value).toContain('| --- | --- | --- |');

    // 对齐块采用 CommonMark 空行分隔，使块内 Markdown 语法可继续解析
    const alignCenter = applyToolbarAction('**hello**', 0, 9, 'aligncenter', LABELS);
    expect(alignCenter.value).toBe('<div align="center">\n\n**hello**\n\n</div>');
    expect(alignCenter.value.slice(alignCenter.selectionStart, alignCenter.selectionEnd)).toBe('**hello**');
    const { renderMarkdown } = createMarkdownRenderer({ withCopyButton: false });
    const alignHtml = renderMarkdown(alignCenter.value).html;
    expect(alignHtml).toContain('<div align="center">');
    expect(alignHtml).toContain('<strong>hello</strong>');
  });

  it('选区终点落在下一行行首时，行级批量格式化与 Tab 缩进/反缩进不影响未选中的下一行', () => {
    // 选区 [0, 2) 对应 "a\n"，下一行 "b" 未被选中
    expect(applyToolbarAction('a\nb', 0, 2, 'ul', LABELS).value).toBe('- a\nb');
    expect(applyToolbarAction('a\nb', 0, 2, 'ol', LABELS).value).toBe('1. a\nb');
    expect(applyToolbarAction('a\nb', 0, 2, 'header', LABELS).value).toBe('## a\nb');
    expect(applyToolbarAction('a\nb', 0, 2, 'quote', LABELS).value).toBe('> a\nb');

    const indent = applyTabIndent('a\nb', 0, 2, 2, false);
    expect(indent.value).toBe('  a\nb');

    const outdent = applyTabIndent('  a\n  b', 0, 4, 2, true);
    expect(outdent.value).toBe('a\n  b');
  });

  it('Tab 与 Shift+Tab 正确缩进与反缩进单行和多行选区', () => {
    const singleIndent = applyTabIndent('abc', 3, 3, 4, false);
    expect(singleIndent.value).toBe('abc    ');
    expect(singleIndent.selectionStart).toBe(7);

    const multiIndent = applyTabIndent('a\nb', 0, 3, 2, false);
    expect(multiIndent.value).toBe('  a\n  b');

    const multiOutdent = applyTabIndent('  a\n    b', 0, 9, 2, true);
    expect(multiOutdent.value).toBe('a\n  b');
  });

  it('有界历史栈支持选区记忆、连续输入时间窗口合并、分叉裁剪与上限淘汰', () => {
    const history = createHistoryStack('v0', 3, 300);
    expect(history.canUndo()).toBe(false);
    expect(history.canRedo()).toBe(false);

    // 非合并快照按次入栈，超上限淘汰最旧项
    history.push({
      value: 'v1',
      selectionStart: 1,
      selectionEnd: 2,
    });
    history.push({
      value: 'v2',
      selectionStart: 0,
      selectionEnd: 2,
    });
    history.push({
      value: 'v3',
      selectionStart: 2,
      selectionEnd: 2,
    });
    // 上限 3：保留 ['v1', 'v2', 'v3']
    expect(history.undo()).toEqual({
      value: 'v2',
      selectionStart: 0,
      selectionEnd: 2,
    });
    expect(history.undo()).toEqual({
      value: 'v1',
      selectionStart: 1,
      selectionEnd: 2,
    });
    expect(history.undo()).toBeNull();
    expect(history.canRedo()).toBe(true);
    expect(history.redo()).toEqual({
      value: 'v2',
      selectionStart: 0,
      selectionEnd: 2,
    });

    // 从中间节点写入新分支后清空旧重做队列
    history.push({
      value: 'v2-branch',
      selectionStart: 9,
      selectionEnd: 9,
    });
    expect(history.canRedo()).toBe(false);
    expect(history.current().value).toBe('v2-branch');

    // 连续普通键入在时间窗口内合并，遇到空格或超时则切分为新快照
    history.reset('');
    history.push(
      {
        value: 'a',
        selectionStart: 1,
        selectionEnd: 1,
      },
      {
        coalesce: true,
        timestamp: 100,
      },
    );
    history.push(
      {
        value: 'ab',
        selectionStart: 2,
        selectionEnd: 2,
      },
      {
        coalesce: true,
        timestamp: 180,
      },
    );
    history.push(
      {
        value: 'ab ',
        selectionStart: 3,
        selectionEnd: 3,
      },
      {
        coalesce: true,
        timestamp: 220,
      },
    );
    expect(history.undo()).toEqual({
      value: 'ab',
      selectionStart: 2,
      selectionEnd: 2,
    });
    expect(history.undo()).toEqual({
      value: '',
      selectionStart: 0,
      selectionEnd: 0,
    });
  });

  it('共享 createMarkdownRenderer(withCopyButton: false) 渲染标题、无复制按钮代码块与规范链接属性', () => {
    const { renderMarkdown } = createMarkdownRenderer({ withCopyButton: false });
    const { html } = renderMarkdown(
      '# 标题\n\n[官网](https://example.com) [相对](/guide) [锚点](#sec)\n\n```js\nconst a = 1;\n```',
    );
    expect(html).toContain('<h1>标题</h1>');
    expect(html).toContain('href="https://example.com" target="_blank" rel="noopener noreferrer"');
    expect(html).toContain('href="/guide" target="_blank" rel="noopener noreferrer"');
    expect(html).toContain('<a href="#sec">锚点</a>');
    expect(html).toContain('<pre><code');
    expect(html).not.toContain('ag-copy-btn');
  });
});
