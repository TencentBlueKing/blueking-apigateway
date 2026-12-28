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

import { gotoLine } from '@codemirror/search';
import { defineComponent, h, nextTick, ref } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { userEvent } from 'vitest/browser';
import AgCodeEditor from '@/components/base/ag-code-editor/Index.vue';
import { EditorView } from '@/components/base/ag-code-editor/codemirror';
import type { CodeEditorTheme } from '@/components/base/ag-code-editor/types';
import { renderWithApp } from '@/components/__tests__/browser-render';

type AgCodeEditorInstance = InstanceType<typeof AgCodeEditor>;

const createEditorHost = (options: {
  initialValue?: string
  language?: 'yaml' | 'json'
  readOnly?: boolean
  theme?: CodeEditorTheme
  showFullScreen?: boolean
  onChange?: (val: string) => void
  onUpdateModelValue?: (val: string) => void
  onFindStateChanged?: (visible: boolean) => void
} = {}) => {
  const visible = ref(true);
  const editorRef = ref<AgCodeEditorInstance | null>(null);
  const content = ref(options.initialValue ?? 'swagger: "2.0"\ninfo:\n  title: demo');

  const Host = defineComponent({
    setup() {
      return () => h('div', {
        style: {
          width: '640px',
          height: '320px',
        },
      }, visible.value
        ? [
          h(AgCodeEditor, {
            'ref': editorRef,
            'modelValue': content.value,
            'language': options.language ?? 'yaml',
            'readOnly': options.readOnly ?? false,
            'theme': options.theme ?? 'vs-dark',
            'showFullScreen': options.showFullScreen ?? false,
            'onChange': (val: string) => {
              content.value = val;
              options.onChange?.(val);
            },
            'onUpdate:modelValue': (val: string) => {
              options.onUpdateModelValue?.(val);
            },
            'onFind-state-changed': (state: boolean) => {
              options.onFindStateChanged?.(state);
            },
          }),
        ]
        : []);
    },
  });

  return {
    Host,
    visible,
    editorRef,
    content,
  };
};

describe('AgCodeEditor 真实浏览器生命周期与交互回归（CodeMirror 6）', () => {
  it('连续挂载与卸载多次后 DOM 完全清理，且错误行装饰、左侧错误图标与诊断标记正常工作', async () => {
    const { Host, visible, editorRef } = createEditorHost();
    const { screen } = await renderWithApp(Host);

    try {
      for (let round = 0; round < 3; round += 1) {
        if (!visible.value) {
          visible.value = true;
          await nextTick();
        }

        await vi.waitFor(() => {
          expect(screen.container.querySelector('.cm-editor')).toBeTruthy();
        });

        expect(editorRef.value!.getVersionId()).toBe(1);
        editorRef.value!.setTheme('import-theme');
        editorRef.value!.updateOptions({ glyphMargin: true });

        // 附加错误行装饰（故意传乱序重复行号，校验不会抛出 RangeSetBuilder 排序异常）与诊断波浪线
        editorRef.value!.setLineDecorations([
          {
            startLineNumber: 2,
            startColumn: 1,
            endLineNumber: 2,
            endColumn: 5,
          },
          {
            startLineNumber: 1,
            startColumn: 1,
            endLineNumber: 1,
            endColumn: 5,
          },
          {
            startLineNumber: 2,
            startColumn: 1,
            endLineNumber: 2,
            endColumn: 5,
          },
        ]);
        editorRef.value!.setMarkers([{
          startLineNumber: 1,
          startColumn: 1,
          endLineNumber: 1,
          endColumn: 8,
          message: `round-${round}-error`,
        }]);

        await vi.waitFor(() => {
          expect(screen.container.querySelectorAll('.cm-line.line-highlight-error').length).toBe(2);
          expect(screen.container.querySelectorAll('.cm-ag-error-icon').length).toBe(2);
          expect(screen.container.querySelector('.cm-lintRange-error')).toBeTruthy();
        });

        visible.value = false;
        await nextTick();

        expect(screen.container.querySelector('.cm-editor')).toBeNull();
      }
    }
    finally {
      await screen.unmount();
    }
  });

  it('多实例并存时完全隔离，卸载其中一个实例不影响其余实例的内容、标记与事件', async () => {
    const onChangeB = vi.fn();
    const hostA = createEditorHost({ initialValue: 'instance: A' });
    const hostB = createEditorHost({
      initialValue: 'instance: B',
      onChange: onChangeB,
    });

    const screenA = (await renderWithApp(hostA.Host)).screen;
    const screenB = (await renderWithApp(hostB.Host)).screen;

    try {
      await vi.waitFor(() => {
        expect(screenA.container.querySelector('.cm-editor')).toBeTruthy();
        expect(screenB.container.querySelector('.cm-editor')).toBeTruthy();
      });

      hostA.editorRef.value!.setMarkers([{
        startLineNumber: 1,
        startColumn: 1,
        endLineNumber: 1,
        endColumn: 9,
        message: 'marker A',
      }]);
      hostB.editorRef.value!.setMarkers([{
        startLineNumber: 1,
        startColumn: 1,
        endLineNumber: 1,
        endColumn: 9,
        message: 'marker B',
      }]);

      await vi.waitFor(() => {
        expect(screenA.container.querySelector('.cm-lintRange-error')).toBeTruthy();
        expect(screenB.container.querySelector('.cm-lintRange-error')).toBeTruthy();
      });

      // 仅卸载实例 A
      hostA.visible.value = false;
      await nextTick();

      expect(screenA.container.querySelector('.cm-editor')).toBeNull();

      // 实例 B 及其诊断标记和编辑事件仍正常存活
      expect(screenB.container.querySelector('.cm-editor')).toBeTruthy();
      expect(screenB.container.querySelector('.cm-lintRange-error')).toBeTruthy();

      hostB.editorRef.value!.setValue('instance: B-updated');
      expect(hostB.editorRef.value!.getValue()).toBe('instance: B-updated');
      expect(onChangeB).toHaveBeenCalledWith('instance: B-updated');
    }
    finally {
      await screenA.unmount();
      await screenB.unmount();
    }
  });

  it('卸载后解绑容器 fullscreenchange 监听，重新挂载后查找面板中文化、字号切换与内容事件均正常', async () => {
    const onChange = vi.fn();
    const onUpdateModelValue = vi.fn();
    const onFindStateChanged = vi.fn();

    const addEventListenerSpy = vi.spyOn(HTMLElement.prototype, 'addEventListener');
    const removeEventListenerSpy = vi.spyOn(HTMLElement.prototype, 'removeEventListener');

    const { Host, visible, editorRef } = createEditorHost({
      initialValue: 'version: 1',
      showFullScreen: true,
      onChange,
      onUpdateModelValue,
      onFindStateChanged,
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.ag-code-editor')).toBeTruthy();
      });

      const containerEl = screen.container.querySelector<HTMLElement>('.ag-code-editor')!;
      const addedFullscreenCall = addEventListenerSpy.mock.calls.find(
        ([type], idx) => type === 'fullscreenchange' && addEventListenerSpy.mock.contexts[idx] === containerEl,
      );
      expect(addedFullscreenCall).toBeDefined();
      const registeredHandler = addedFullscreenCall![1];

      // 首次卸载：校验以相同回调引用解绑容器上的 fullscreenchange 监听
      visible.value = false;
      await nextTick();

      const removedFullscreenCall = removeEventListenerSpy.mock.calls.find(
        ([type, listener], idx) =>
          type === 'fullscreenchange'
          && listener === registeredHandler
          && removeEventListenerSpy.mock.contexts[idx] === containerEl,
      );
      expect(removedFullscreenCall).toBeDefined();

      // 重新打开（再次挂载）
      onChange.mockClear();
      onUpdateModelValue.mockClear();
      onFindStateChanged.mockClear();

      visible.value = true;
      await nextTick();

      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-editor')).toBeTruthy();
      });

      const beforeVersion = editorRef.value!.getVersionId();
      editorRef.value!.setValue('version: 2\nstatus: active');
      expect(editorRef.value!.getValue()).toBe('version: 2\nstatus: active');
      expect(editorRef.value!.getVersionId()).toBe(beforeVersion + 1);
      expect(onChange).toHaveBeenLastCalledWith('version: 2\nstatus: active');
      expect(onUpdateModelValue).toHaveBeenLastCalledWith('version: 2\nstatus: active');
      expect(editorRef.value!.getPositionAt(11)).toEqual({
        lineNumber: 2,
        column: 1,
      });

      // 验证字号档位切换生效
      editorRef.value!.switchFontSize();
      await vi.waitFor(() => {
        const cmEditor = screen.container.querySelector<HTMLElement>('.cm-editor')!;
        expect(getComputedStyle(cmEditor).fontSize).toBe('20px');
      });

      // 重新打开后可正常响应查找面板状态事件且呈现本地化文案与图标按钮
      editorRef.value!.showFindPanel();
      await vi.waitFor(() => {
        expect(onFindStateChanged).toHaveBeenCalledWith(true);
        const searchPanel = screen.container.querySelector('.cm-search.cm-ag-search');
        expect(searchPanel).toBeTruthy();
        expect(searchPanel?.querySelector<HTMLInputElement>('input[name="search"]')?.placeholder).toBe('查找');
        expect(searchPanel?.querySelector('button[name="next"]')?.getAttribute('aria-label')).toBe('下一个');
      });

      editorRef.value!.closeFindPanel();
      await vi.waitFor(() => {
        expect(onFindStateChanged).toHaveBeenCalledWith(false);
        expect(screen.container.querySelector('.cm-search')).toBeNull();
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('JSON 模式支持保留原始大整数与指数的同步格式化（含只读响应体）且编辑态不触发未处理异常', async () => {
    const unhandledReasons: unknown[] = [];
    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      unhandledReasons.push(event.reason);
    };
    window.addEventListener('unhandledrejection', handleUnhandledRejection);

    const { Host, visible, editorRef } = createEditorHost({
      initialValue: '{"id":9007199254740993,"huge":1e400,"name":"demo","nested":{"enabled":true}}',
      language: 'json',
      readOnly: true,
      theme: 'light-muted',
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-editor')).toBeTruthy();
      });

      editorRef.value!.handleFormat();
      const formatted = editorRef.value!.getValue();
      expect(formatted).toContain('\n');
      expect(formatted).toContain('"id": 9007199254740993');
      expect(formatted).toContain('"huge": 1e400');
      expect(formatted).toContain('"enabled": true');
      await vi.waitFor(() => {
        const indentLines = screen.container.querySelectorAll('.cm-line.cm-ag-indent-guides');
        expect(indentLines.length).toBeGreaterThan(0);
      });

      editorRef.value!.setCursorPos({ toBottom: true });
      visible.value = false;
      await nextTick();

      expect(unhandledReasons).toEqual([]);
    }
    finally {
      window.removeEventListener('unhandledrejection', handleUnhandledRejection);
      await screen.unmount();
    }
  });

  it('JSON 模式下输入引号与括号自动成对补全，支持跳过闭合引号与退格成对删除', async () => {
    const { Host, editorRef } = createEditorHost({
      initialValue: '',
      language: 'json',
      readOnly: false,
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-content')).toBeTruthy();
      });

      const contentEl = screen.container.querySelector<HTMLElement>('.cm-content')!;
      await userEvent.click(contentEl);

      // 键入 { 自动补全为 {}，并在其内部键入 " 自动补全为 ""
      await userEvent.keyboard('{{"');
      await vi.waitFor(() => {
        expect(editorRef.value!.getValue()).toBe('{""}');
      });

      // 空引号内按 Backspace 自动成对删除两个引号
      await userEvent.keyboard('{Backspace}');
      await vi.waitFor(() => {
        expect(editorRef.value!.getValue()).toBe('{}');
      });

      // 再次键入 "name"（末尾 " 跳过已补全右引号，不会多出第三个引号）
      await userEvent.keyboard('"name"');
      await vi.waitFor(() => {
        expect(editorRef.value!.getValue()).toBe('{"name"}');
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('可编辑 JSON 模式下内置语法防抖刷新不会冲掉 setMarkers 外部错误，清空外部错误也不影响 JSON 语法报错', async () => {
    const { Host, editorRef } = createEditorHost({
      initialValue: '{\n  "name": "demo"\n}',
      language: 'json',
      readOnly: false,
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-editor')).toBeTruthy();
      });

      // 挂载后立刻注入外部业务校验标记，等待超过 @codemirror/lint 默认 750ms 防抖周期
      editorRef.value!.setMarkers([{
        startLineNumber: 2,
        startColumn: 3,
        endLineNumber: 2,
        endColumn: 9,
        message: 'backend-schema-error',
      }]);

      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-lintRange-error')).toBeTruthy();
      });

      await new Promise<void>((resolve) => {
        setTimeout(resolve, 900);
      });

      // 防抖刷新完成后，外部错误波浪线仍完好保留
      expect(screen.container.querySelector('.cm-lintRange-error')).toBeTruthy();

      // 写入语法错误的 JSON 并同时附加外部标记：外部区间标记（.cm-lintRange-error）与 JSON 零宽语法标记（.cm-lintPoint-error）并存
      editorRef.value!.setValue('{\n  "name": "demo",\n}');
      editorRef.value!.setMarkers([{
        startLineNumber: 2,
        startColumn: 3,
        endLineNumber: 2,
        endColumn: 9,
        message: 'backend-schema-error',
      }]);

      await vi.waitFor(() => {
        expect(screen.container.querySelectorAll('.cm-lintRange-error').length).toBe(1);
        expect(screen.container.querySelectorAll('.cm-lintPoint-error').length).toBe(1);
      });

      // 清空外部标记后仅移除外部区间报错，内置 JSON 语法报错仍保留
      editorRef.value!.setMarkers([]);
      await vi.waitFor(() => {
        expect(screen.container.querySelectorAll('.cm-lintRange-error').length).toBe(0);
        expect(screen.container.querySelectorAll('.cm-lintPoint-error').length).toBe(1);
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('自定义悬浮搜索面板支持匹配计数、区分大小写切换、折叠替换行与全部替换，且只读模式隐藏替换入口', async () => {
    const { Host, editorRef } = createEditorHost({
      initialValue: 'name: foo\ndesc: FOO\nalias: foo',
      language: 'yaml',
      readOnly: false,
      theme: 'import-theme',
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-editor')).toBeTruthy();
      });

      editorRef.value!.showFindPanel();
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-ag-search')).toBeTruthy();
      });

      // 默认折叠替换行，面板悬浮定位
      const panelsTop = screen.container.querySelector<HTMLElement>('.cm-panels-top')!;
      expect(getComputedStyle(panelsTop).position).toBe('absolute');
      const replaceRow = screen.container.querySelector<HTMLElement>('.cm-ag-replace-row')!;
      expect(replaceRow.hidden).toBe(true);

      const searchInput = screen.container.querySelector<HTMLInputElement>('input[name="search"]')!;
      const countEl = screen.container.querySelector<HTMLElement>('.cm-ag-search-count')!;
      const nextBtn = screen.container.querySelector<HTMLButtonElement>('button[name="next"]')!;
      const caseBtn = screen.container.querySelector<HTMLButtonElement>('button[name="case"]')!;

      // 输入 foo：忽略大小写共 3 处命中，点下一个定位到 1 / 3
      await userEvent.fill(searchInput, 'foo');
      await vi.waitFor(() => {
        expect(countEl.textContent).toBe('0 / 3');
      });
      await userEvent.click(nextBtn);
      await vi.waitFor(() => {
        expect(countEl.textContent).toBe('1 / 3');
      });

      // 开启区分大小写（Aa）：命中缩减为 2 处
      await userEvent.click(caseBtn);
      await vi.waitFor(() => {
        expect(caseBtn.getAttribute('aria-pressed')).toBe('true');
        expect(countEl.textContent).toBe('1 / 2');
      });

      // 输入不存在的关键词：展示「无结果」并禁用导航按钮
      await userEvent.fill(searchInput, 'not_found_xyz');
      await vi.waitFor(() => {
        expect(countEl.textContent).toBe('无结果');
        expect(nextBtn.disabled).toBe(true);
      });

      // 恢复关键词 foo，展开替换行并执行全部替换（区分大小写下仅替换 2 处小写 foo）
      await userEvent.fill(searchInput, 'foo');
      const toggleReplaceBtn = screen.container.querySelector<HTMLButtonElement>('button[name="toggleReplace"]')!;
      await userEvent.click(toggleReplaceBtn);
      await vi.waitFor(() => {
        expect(replaceRow.hidden).toBe(false);
      });

      const replaceInput = screen.container.querySelector<HTMLInputElement>('input[name="replace"]')!;
      const replaceAllBtn = screen.container.querySelector<HTMLButtonElement>('button[name="replaceAll"]')!;
      await userEvent.fill(replaceInput, 'bar');
      await userEvent.click(replaceAllBtn);

      await vi.waitFor(() => {
        expect(editorRef.value!.getValue()).toBe('name: bar\ndesc: FOO\nalias: bar');
      });

      // 切换为只读模式后自动收起并隐藏替换入口
      editorRef.value!.updateOptions({ readOnly: true });
      await vi.waitFor(() => {
        expect(toggleReplaceBtn.hidden).toBe(true);
        expect(replaceRow.hidden).toBe(true);
      });

      // 超过 999 条匹配时导航到截断范围外的匹配项，展示 999+ / 999+ 而非 0 / 999+
      editorRef.value!.updateOptions({ readOnly: false });
      editorRef.value!.setValue(Array.from({ length: 1005 }, () => 'hit').join('\n'));
      await userEvent.fill(searchInput, 'hit');
      await vi.waitFor(() => {
        expect(countEl.textContent).toBe('0 / 999+');
      });
      const prevBtn = screen.container.querySelector<HTMLButtonElement>('button[name="prev"]')!;
      await userEvent.click(prevBtn);
      await vi.waitFor(() => {
        expect(countEl.textContent).toBe('999+ / 999+');
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('各主题的当前行与错误行背景保持较低不透明度，不会盖住下方图层中的选区', async () => {
    const getAlpha = (el: Element) => {
      const matched = /^rgba\(.+,\s*([\d.]+)\)$/.exec(getComputedStyle(el).backgroundColor);
      return matched ? Number(matched[1]) : 1;
    };

    for (const theme of ['vs-dark', 'import-theme', 'Visual Studio', 'light-muted'] as const) {
      const { Host, editorRef } = createEditorHost({ theme });
      const { screen } = await renderWithApp(Host);

      try {
        editorRef.value!.setLineDecorations([{
          startLineNumber: 2,
          startColumn: 1,
          endLineNumber: 2,
          endColumn: 5,
        }]);

        await vi.waitFor(() => {
          expect(getAlpha(screen.container.querySelector('.cm-activeLine')!)).toBeLessThan(0.2);
          expect(getAlpha(screen.container.querySelector('.line-highlight-error')!)).toBeLessThan(0.2);
        });
      }
      finally {
        await screen.unmount();
      }
    }
  });

  it('Esc 关闭查找或跳转面板时不冒泡到外层，编辑器未处理时正常冒泡', async () => {
    const onOuterEsc = vi.fn();
    const handleKeydown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onOuterEsc();
      }
    };
    window.addEventListener('keydown', handleKeydown);

    const { Host, editorRef } = createEditorHost();
    const { screen } = await renderWithApp(Host);

    try {
      const view = EditorView.findFromDOM(screen.container.querySelector<HTMLElement>('.cm-editor')!)!;

      editorRef.value!.showFindPanel();
      await userEvent.keyboard('{Escape}');
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-ag-search')).toBeNull();
      });

      gotoLine(view);
      expect(screen.container.querySelector('.cm-goto-line')).toBeTruthy();
      await userEvent.keyboard('{Escape}');
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-goto-line')).toBeNull();
      });
      expect(onOuterEsc).not.toHaveBeenCalled();

      // 面板均已关闭且无选区时，Esc 交还外层（如关闭侧栏）处理
      await userEvent.keyboard('{Escape}');
      expect(onOuterEsc).toHaveBeenCalledTimes(1);
    }
    finally {
      window.removeEventListener('keydown', handleKeydown);
      await screen.unmount();
    }
  });

  it('格式化长 JSON 后光标与滚动位置保持不变，且语法错误标记在实际出错行', async () => {
    const { Host, editorRef } = createEditorHost({
      initialValue: JSON.stringify(Array.from({ length: 300 }, (_, i) => ({ id: i })), null, 4),
      language: 'json',
    });
    const { screen } = await renderWithApp(Host);

    try {
      const view = EditorView.findFromDOM(screen.container.querySelector<HTMLElement>('.cm-editor')!)!;
      const getCursorTop = () => view.coordsAtPos(view.state.selection.main.head)!.top;
      const getCursorLine = () => view.state.doc.lineAt(view.state.selection.main.head).text.trim();

      editorRef.value!.setCursorPos({ lineNumber: 600 });
      await vi.waitFor(() => {
        expect(view.scrollDOM.scrollTop).toBeGreaterThan(0);
      });
      const cursorTop = getCursorTop();
      const cursorLine = getCursorLine();

      editorRef.value!.handleFormat();
      await vi.waitFor(() => {
        expect(editorRef.value!.getValue().startsWith('[\n  {\n    "id": 0')).toBe(true);
        expect(getCursorLine()).toBe(cursorLine);
        expect(Math.abs(getCursorTop() - cursorTop)).toBeLessThan(2);
      });

      // Chrome 的 Unexpected token 报错不带位置，不应退化为标记在首行
      editorRef.value!.setValue('{\n  "a": 1,\n  "b": abc\n}');
      await vi.waitFor(() => {
        const lines = Array.from(screen.container.querySelectorAll('.cm-line'));
        expect(lines.findIndex(line => line.querySelector('.cm-lintPoint-error'))).toBe(2);
      }, { timeout: 3_000 });
    }
    finally {
      await screen.unmount();
    }
  });

  it('格式化 JSON 后已注入的外部错误诊断与错误行高亮保留在重映射后的位置', async () => {
    const { Host, editorRef } = createEditorHost({
      initialValue: '{\n    "name": "demo",\n    "bad": 1\n}',
      language: 'json',
      readOnly: false,
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.cm-editor')).toBeTruthy();
      });

      editorRef.value!.setLineDecorations([{
        startLineNumber: 3,
        startColumn: 1,
        endLineNumber: 3,
        endColumn: 12,
      }]);
      editorRef.value!.setMarkers([{
        startLineNumber: 3,
        startColumn: 5,
        endLineNumber: 3,
        endColumn: 10,
        message: 'field-not-allowed',
      }]);

      await vi.waitFor(() => {
        expect(screen.container.querySelectorAll('.cm-lintRange-error').length).toBe(1);
        expect(screen.container.querySelectorAll('.cm-line.line-highlight-error').length).toBe(1);
      });

      editorRef.value!.handleFormat();

      await vi.waitFor(() => {
        expect(editorRef.value!.getValue()).toBe('{\n  "name": "demo",\n  "bad": 1\n}');
      });

      // 等待超过 @codemirror/lint 750ms 防抖周期，确认外部诊断与错误行高亮仍落在第 3 行
      await new Promise<void>((resolve) => {
        setTimeout(resolve, 900);
      });

      const lintRange = screen.container.querySelector('.cm-lintRange-error');
      expect(lintRange?.textContent).toBe('"bad"');
      const lines = Array.from(screen.container.querySelectorAll('.cm-line'));
      expect(lines[2]?.classList.contains('line-highlight-error')).toBe(true);
    }
    finally {
      await screen.unmount();
    }
  });
});
