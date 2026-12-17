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

import { defineComponent, h, nextTick, ref } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import AgMarkdownEditor from '../Index.vue';
import type { IMarkdownEditorInstance, IMarkdownEditorToolbars } from '../types';

interface IEditorHostOptions {
  initialValue: string
  subfield?: boolean
  defaultOpen?: 'edit' | 'preview'
  theme?: 'light' | 'dark'
  toolbars?: IMarkdownEditorToolbars
}

const createEditorHost = (options: IEditorHostOptions) => {
  const content = ref(options.initialValue);
  const fullscreenEvents: boolean[] = [];
  const editorRef = ref<IMarkdownEditorInstance | null>(null);

  const Host = defineComponent({
    name: 'AgMarkdownEditorTestHost',

    setup() {
      return () => h('div', { style: 'height: 480px;' }, [
        h(AgMarkdownEditor, {
          'ref': editorRef,
          'modelValue': content.value,
          'subfield': options.subfield ?? true,
          'defaultOpen': options.defaultOpen ?? 'edit',
          'theme': options.theme ?? 'light',
          'toolbars': options.toolbars,
          'onUpdate:modelValue': (val: string) => {
            content.value = val;
          },
          'onFull-screen': (val: boolean) => {
            fullscreenEvents.push(val);
          },
        }),
      ]);
    },
  });

  return {
    Host,
    content,
    fullscreenEvents,
    editorRef,
  };
};

const dispatchTextInput = (textarea: HTMLTextAreaElement, nextValue: string, inputType = 'insertText') => {
  textarea.value = nextValue;
  textarea.setSelectionRange(nextValue.length, nextValue.length);
  textarea.dispatchEvent(new InputEvent('input', {
    inputType,
    bubbles: true,
  }));
};

describe('AgMarkdownEditor 轻量 Markdown 编辑器浏览器回归', () => {
  it('支持双栏实时预览、工具栏格式化、沉浸阅读退出重同步 tabindex、全屏与浮层 Esc 隔离', async () => {
    const { Host, content, fullscreenEvents, editorRef } = createEditorHost({
      initialValue: '# Hello',
      subfield: true,
    });
    const { screen } = await renderWithApp(Host);

    try {
      // 1. 双栏模式同时渲染编辑区与实时预览区
      const textarea = screen.container.querySelector<HTMLTextAreaElement>('textarea.ag-md-textarea');
      const preview = screen.container.querySelector<HTMLElement>('.ag-md-preview-content');
      expect(textarea).not.toBeNull();
      expect(preview).not.toBeNull();
      expect(preview!.querySelector('h1')?.textContent).toBe('Hello');

      // 2. 点击工具栏「加粗」按钮，在选区插入 **文本** 并同步更新预览
      textarea!.focus();
      textarea!.setSelectionRange(2, 7);
      const boldBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="加粗"]');
      expect(boldBtn).not.toBeNull();
      boldBtn!.click();
      await nextTick();

      expect(content.value).toBe('# **Hello**');
      expect(screen.container.querySelector('.ag-md-preview-content strong')?.textContent).toBe('Hello');

      // 3. 点击「撤销」与「重做」恢复/重放快照与光标选区
      const undoBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="撤销"]');
      const redoBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="重做"]');
      undoBtn!.click();
      await nextTick();
      expect(content.value).toBe('# Hello');

      redoBtn!.click();
      await nextTick();
      expect(content.value).toBe('# **Hello**');
      expect(textarea!.selectionStart).toBe(4);
      expect(textarea!.selectionEnd).toBe(9);

      // 4. 预览区正确保留允许标签（mark/u/align）并剥离非正文标签
      content.value = '<u>下划线</u> <mark>高亮</mark><script>window.__shouldNotRun = true</script>';
      await nextTick();
      const previewHtml = screen.container.querySelector('.ag-md-preview-content')?.innerHTML ?? '';
      expect(previewHtml).toContain('<u>下划线</u>');
      expect(previewHtml).toContain('<mark>高亮</mark>');
      expect(previewHtml).not.toContain('<script');

      // 5. 全屏切换、顶层弹窗打开时 Esc 不误退全屏、关闭弹窗后 Esc 正常退出
      const fullscreenBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="全屏"]');
      fullscreenBtn!.click();
      await nextTick();
      expect(fullscreenEvents).toEqual([true]);
      expect(editorRef.value?.isFullscreen).toBe(true);
      expect(screen.container.querySelector('.ag-md-editor.is-fullscreen')).not.toBeNull();

      const mockOverlay = document.createElement('div');
      mockOverlay.className = 'bk-infobox';
      mockOverlay.style.position = 'fixed';
      mockOverlay.textContent = 'confirm';
      document.body.appendChild(mockOverlay);
      try {
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
        await nextTick();
        expect(editorRef.value?.isFullscreen).toBe(true);
      }
      finally {
        mockOverlay.remove();
      }

      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      await nextTick();
      expect(fullscreenEvents).toEqual([true, false]);
      expect(editorRef.value?.isFullscreen).toBe(false);

      // 再次进入全屏并通过暴露方法 exitFullscreen 退出
      fullscreenBtn!.click();
      await nextTick();
      expect(editorRef.value?.isFullscreen).toBe(true);
      editorRef.value?.exitFullscreen();
      await nextTick();
      expect(editorRef.value?.isFullscreen).toBe(false);
      expect(fullscreenEvents).toEqual([true, false, true, false]);

      // 6. 沉浸阅读模式进入后退出，工具栏重建并重新同步 roving tabindex
      const readBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="沉浸阅读"]');
      readBtn!.click();
      await nextTick();
      expect(screen.container.querySelector('.ag-md-editor.is-readmodel')).not.toBeNull();
      const exitReadBtn = screen.container.querySelector<HTMLButtonElement>('.ag-md-readmodel-exit');
      exitReadBtn!.click();
      await nextTick();
      await nextTick();
      expect(screen.container.querySelector('.ag-md-editor.is-readmodel')).toBeNull();
      if (!('focusGroup' in HTMLElement.prototype)) {
        const buttons = Array.from(screen.container.querySelectorAll<HTMLButtonElement>('button.ag-md-btn'));
        expect(buttons[0]?.tabIndex).toBe(0);
        expect(buttons.slice(1).every(btn => btn.tabIndex === -1)).toBe(true);
      }
    }
    finally {
      await screen.unmount();
    }
  });

  it('受控 v-model 下真实输入保留历史支持连续撤销/重做，且无改动 Shift+Tab 后外部改写正确重置历史', async () => {
    const { Host, content } = createEditorHost({
      initialValue: 'initial',
      subfield: true,
    });
    const { screen } = await renderWithApp(Host);

    try {
      const textarea = screen.container.querySelector<HTMLTextAreaElement>('textarea.ag-md-textarea')!;
      const boldBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="加粗"]')!;
      const undoBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="撤销"]')!;

      // 1. 真实键入后撤销与重做生效（不再因受控 v-model 异步回传误重置历史）
      textarea.focus();
      dispatchTextInput(textarea, 'initial text', 'insertFromPaste');
      await nextTick();
      expect(content.value).toBe('initial text');
      expect(undoBtn.getAttribute('aria-disabled')).toBeNull();

      // 2. 工具栏格式化后再真实键入，可逐步 Ctrl+Z 回退并 Ctrl+Shift+Z 重做
      textarea.setSelectionRange(8, 12);
      boldBtn.click();
      await nextTick();
      expect(content.value).toBe('initial **text**');

      dispatchTextInput(textarea, 'initial **text**!', 'insertFromPaste');
      await nextTick();
      expect(content.value).toBe('initial **text**!');

      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'z',
        ctrlKey: true,
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();
      expect(content.value).toBe('initial **text**');

      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'z',
        ctrlKey: true,
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();
      expect(content.value).toBe('initial text');

      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'z',
        ctrlKey: true,
        shiftKey: true,
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();
      expect(content.value).toBe('initial **text**');

      // 3. 无缩进文本按 Shift+Tab（无内容改动），随后外部切换文档时必须重置历史栈
      textarea.setSelectionRange(0, 0);
      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'Tab',
        shiftKey: true,
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();

      content.value = 'switched-document';
      await nextTick();
      expect(undoBtn.getAttribute('aria-disabled')).toBe('true');

      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'z',
        ctrlKey: true,
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();
      expect(content.value).toBe('switched-document');
    }
    finally {
      await screen.unmount();
    }
  });

  it('预览区正确解析对齐块内 Markdown，且统一拦截外部/协议相对/相对/原始 HTML 链接在新窗口安全打开', async () => {
    const { Host } = createEditorHost({
      initialValue: [
        '<div align="center">',
        '',
        '**居中加粗**',
        '',
        '</div>',
        '',
        '[外链](https://example.com/doc)',
        '[协议相对](//docs.example.com/path)',
        '[站内相对](/guide/intro)',
        '<a href="/raw-html">原始链接</a>',
        '<a href="#local-anchor">页内锚点</a>',
      ].join('\n'),
      subfield: true,
    });
    const openSpy = vi.spyOn(window, 'open').mockImplementation(() => null);
    const { screen } = await renderWithApp(Host);

    try {
      const preview = screen.container.querySelector<HTMLElement>('.ag-md-preview-content')!;
      expect(preview.querySelector('div[align="center"] strong')?.textContent).toBe('居中加粗');

      const anchors = Array.from(preview.querySelectorAll<HTMLAnchorElement>('a'));
      expect(anchors).toHaveLength(5);

      for (const anchor of anchors.slice(0, 4)) {
        const clickEvent = new MouseEvent('click', {
          bubbles: true,
          cancelable: true,
        });
        anchor.dispatchEvent(clickEvent);
        expect(clickEvent.defaultPrevented).toBe(true);
      }

      expect(openSpy).toHaveBeenCalledTimes(4);
      expect(openSpy).toHaveBeenNthCalledWith(1, 'https://example.com/doc', '_blank', 'noopener,noreferrer');
      expect(openSpy).toHaveBeenNthCalledWith(2, '//docs.example.com/path', '_blank', 'noopener,noreferrer');
      expect(openSpy).toHaveBeenNthCalledWith(3, '/guide/intro', '_blank', 'noopener,noreferrer');
      expect(openSpy).toHaveBeenNthCalledWith(4, '/raw-html', '_blank', 'noopener,noreferrer');

      // 页内锚点不调用 window.open
      const anchorEvent = new MouseEvent('click', {
        bubbles: true,
        cancelable: true,
      });
      anchors[4].dispatchEvent(anchorEvent);
      expect(openSpy).toHaveBeenCalledTimes(4);
    }
    finally {
      openSpy.mockRestore();
      await screen.unmount();
    }
  });

  it('支持 defaultOpen=preview 单栏、theme=dark 主题与隐藏工具栏按钮后禁用对应快捷键', async () => {
    const { Host, content } = createEditorHost({
      initialValue: '# Dark Preview',
      subfield: false,
      defaultOpen: 'preview',
      theme: 'dark',
      toolbars: {
        bold: false,
        italic: false,
        preview: true,
      },
    });
    const { screen } = await renderWithApp(Host);

    try {
      const root = screen.container.querySelector<HTMLElement>('.ag-md-editor')!;
      expect(root.classList.contains('is-theme-dark')).toBe(true);

      const editPane = screen.container.querySelector<HTMLElement>('.ag-md-edit-pane')!;
      const previewPane = screen.container.querySelector<HTMLElement>('.ag-md-preview-pane')!;
      expect(getComputedStyle(editPane).display).toBe('none');
      expect(getComputedStyle(previewPane).display).not.toBe('none');

      // 切换回编辑区后，被隐藏的加粗/斜体快捷键不应生效
      const previewBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="预览"]')!;
      previewBtn.click();
      await nextTick();
      expect(getComputedStyle(editPane).display).not.toBe('none');

      const textarea = screen.container.querySelector<HTMLTextAreaElement>('textarea.ag-md-textarea')!;
      textarea.focus();
      textarea.setSelectionRange(2, 6);
      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'b',
        ctrlKey: true,
        bubbles: true,
        cancelable: true,
      }));
      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'i',
        ctrlKey: true,
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();
      expect(content.value).toBe('# Dark Preview');
    }
    finally {
      await screen.unmount();
    }
  });

  it('长文档编辑时点击工具栏格式化、Tab 缩进与撤销/重做均保持编辑区滚动位置，不跳到底部', async () => {
    const lines = Array.from({ length: 120 }, (_, index) => `Line ${index + 1}: Markdown paragraph sample text.`);
    const initialValue = lines.join('\n');
    const targetPhrase = 'Line 8: Markdown';
    const selectionStart = initialValue.indexOf(targetPhrase);
    const selectionEnd = selectionStart + targetPhrase.length;

    const { Host, content } = createEditorHost({
      initialValue,
      subfield: true,
    });
    const { screen } = await renderWithApp(Host);

    const waitFrame = () => new Promise<void>(resolve => requestAnimationFrame(() => resolve()));

    try {
      const textarea = screen.container.querySelector<HTMLTextAreaElement>('textarea.ag-md-textarea')!;
      const boldBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="加粗"]')!;
      const undoBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="撤销"]')!;
      const redoBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="重做"]')!;

      // 确保长文档在编辑区产生明显纵向滚动条
      expect(textarea.scrollHeight).toBeGreaterThan(textarea.clientHeight * 2);

      // 停留在前段滚动位置，选中可见区域文本后模拟真实鼠标点击工具栏（按钮先获焦导致 textarea 失焦）
      textarea.focus();
      textarea.scrollTop = 120;
      textarea.setSelectionRange(selectionStart, selectionEnd);

      boldBtn.focus();
      boldBtn.click();
      await nextTick();
      await waitFrame();

      expect(content.value).toContain(`**${targetPhrase}**`);
      expect(document.activeElement).toBe(textarea);
      expect(textarea.selectionStart).toBe(selectionStart + 2);
      expect(textarea.selectionEnd).toBe(selectionEnd + 2);
      expect(Math.abs(textarea.scrollTop - 120)).toBeLessThanOrEqual(2);

      // 按 Tab 缩进同样保持原滚动位置，并实际完成 4 空格行首缩进与选区平移
      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'Tab',
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();
      await waitFrame();
      expect(content.value).toContain(`\n    **${targetPhrase}**`);
      expect(document.activeElement).toBe(textarea);
      expect(textarea.selectionStart).toBe(selectionStart + 6);
      expect(textarea.selectionEnd).toBe(selectionEnd + 6);
      expect(Math.abs(textarea.scrollTop - 120)).toBeLessThanOrEqual(2);

      // 点击工具栏撤销与重做按钮，编辑区内容/选区准确恢复且滚动位置保持不跳底
      undoBtn.focus();
      undoBtn.click();
      await nextTick();
      await waitFrame();
      expect(content.value).not.toContain(`\n    **${targetPhrase}**`);
      expect(content.value).toContain(`\n**${targetPhrase}**`);
      expect(document.activeElement).toBe(textarea);
      expect(textarea.selectionStart).toBe(selectionStart + 2);
      expect(textarea.selectionEnd).toBe(selectionEnd + 2);
      expect(Math.abs(textarea.scrollTop - 120)).toBeLessThanOrEqual(2);

      redoBtn.focus();
      redoBtn.click();
      await nextTick();
      await waitFrame();
      expect(content.value).toContain(`\n    **${targetPhrase}**`);
      expect(document.activeElement).toBe(textarea);
      expect(textarea.selectionStart).toBe(selectionStart + 6);
      expect(textarea.selectionEnd).toBe(selectionEnd + 6);
      expect(Math.abs(textarea.scrollTop - 120)).toBeLessThanOrEqual(2);
    }
    finally {
      await screen.unmount();
    }
  });

  it('滚离编辑位置后执行撤销或重做时，自动将落在视口外的历史光标滚回可见区域', async () => {
    const lines = Array.from({ length: 120 }, (_, index) => `Line ${index + 1}: Markdown paragraph sample text.`);
    const initialValue = lines.join('\n');
    const targetPhrase = 'Line 8: Markdown';
    const selectionStart = initialValue.indexOf(targetPhrase);
    const selectionEnd = selectionStart + targetPhrase.length;

    const { Host, content } = createEditorHost({
      initialValue,
      subfield: true,
    });
    const { screen } = await renderWithApp(Host);

    const waitFrame = () => new Promise<void>(resolve => requestAnimationFrame(() => resolve()));

    try {
      const textarea = screen.container.querySelector<HTMLTextAreaElement>('textarea.ag-md-textarea')!;
      const boldBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="加粗"]')!;
      const undoBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="撤销"]')!;
      const redoBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="重做"]')!;

      // 在第 8 行连续产生两条历史记录（加粗 + Tab 缩进）
      textarea.focus();
      textarea.scrollTop = 120;
      textarea.setSelectionRange(selectionStart, selectionEnd);

      boldBtn.focus();
      boldBtn.click();
      await nextTick();
      await waitFrame();

      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'Tab',
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();
      await waitFrame();
      expect(content.value).toContain(`\n    **${targetPhrase}**`);

      // 滚动到文档最底部（第 8 行已完全离开当前视口）
      const bottomScrollTop = textarea.scrollHeight - textarea.clientHeight;
      expect(bottomScrollTop).toBeGreaterThan(800);
      textarea.scrollTop = bottomScrollTop;

      // 撤销后光标回到第 8 行，视口自动将其滚入可见范围，而非冻结在底部
      undoBtn.focus();
      undoBtn.click();
      await nextTick();
      await waitFrame();

      expect(content.value).not.toContain(`\n    **${targetPhrase}**`);
      expect(content.value).toContain(`\n**${targetPhrase}**`);
      expect(document.activeElement).toBe(textarea);
      expect(textarea.selectionStart).toBe(selectionStart + 2);
      expect(textarea.selectionEnd).toBe(selectionEnd + 2);
      expect(textarea.scrollTop).toBeLessThan(300);

      // 再次滚动到底部且保持 textarea 聚焦，按 Ctrl+Y 重做同样自动将第 8 行光标滚回可见范围
      textarea.scrollTop = bottomScrollTop;
      textarea.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'y',
        ctrlKey: true,
        bubbles: true,
        cancelable: true,
      }));
      await nextTick();
      await waitFrame();

      expect(content.value).toContain(`\n    **${targetPhrase}**`);
      expect(document.activeElement).toBe(textarea);
      expect(textarea.selectionStart).toBe(selectionStart + 6);
      expect(textarea.selectionEnd).toBe(selectionEnd + 6);
      expect(textarea.scrollTop).toBeLessThan(300);
      expect(redoBtn.getAttribute('aria-disabled')).toBe('true');
    }
    finally {
      await screen.unmount();
    }
  });

  it('单栏纯预览态点击工具栏按钮切回编辑态时，不强制回写隐藏态零偏移并将新增格式化内容带入视野', async () => {
    const lines = Array.from({ length: 120 }, (_, index) => `Line ${index + 1}: Markdown paragraph sample text.`);
    const initialValue = lines.join('\n');

    const { Host, content } = createEditorHost({
      initialValue,
      subfield: false,
      defaultOpen: 'preview',
    });
    const { screen } = await renderWithApp(Host);

    const waitFrame = () => new Promise<void>(resolve => requestAnimationFrame(() => resolve()));

    try {
      const editPane = screen.container.querySelector<HTMLElement>('.ag-md-edit-pane')!;
      const textarea = screen.container.querySelector<HTMLTextAreaElement>('textarea.ag-md-textarea')!;
      const boldBtn = screen.container.querySelector<HTMLButtonElement>('button[aria-label="加粗"]')!;

      // 初始单栏纯预览态下编辑面板隐藏（captureScrollPosition 命中 !showEditPane 分支返回 null）
      expect(getComputedStyle(editPane).display).toBe('none');
      // 模拟文档末尾光标，验证切回编辑态后不会把滚动条强制钉回 0
      textarea.setSelectionRange(initialValue.length, initialValue.length);

      boldBtn.focus();
      boldBtn.click();
      await nextTick();
      await waitFrame();

      expect(getComputedStyle(editPane).display).not.toBe('none');
      expect(content.value).toBe(`${initialValue}**加粗**`);
      expect(document.activeElement).toBe(textarea);
      expect(textarea.selectionStart).toBe(initialValue.length + 2);
      expect(textarea.selectionEnd).toBe(initialValue.length + 4);
      // 编辑面板恢复显示后，新增在文档末尾的加粗内容应处于可见区底部附近而非停在顶部 0
      expect(textarea.scrollTop).toBeGreaterThan(textarea.scrollHeight - textarea.clientHeight - 100);
    }
    finally {
      await screen.unmount();
    }
  });
});
