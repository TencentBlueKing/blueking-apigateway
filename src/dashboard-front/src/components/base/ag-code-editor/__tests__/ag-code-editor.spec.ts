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

import { undo, undoDepth } from '@codemirror/commands';
import { SearchQuery } from '@codemirror/search';
import { EditorSelection, EditorState, Text } from '@codemirror/state';
import { mount } from '@vue/test-utils';
import { Message } from 'bkui-vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  EditorView,
  applyExternalMarkers,
  applyFormattedJson,
  createCodeEditorView,
  createEditorCompartments,
  createEditorTheme,
  createFontTheme,
  forEachDiagnostic,
  forceLinting,
  formatJsonContent,
  markersToDiagnostics,
  normalizeEditorValue,
  offsetToPosition,
  rangeToOffsets,
  replaceEditorDocument,
  resolveCursorOffset,
  searchPanelOpen,
  setErrorLinesEffect,
  shouldEnableLineWrapping,
} from '../codemirror';
import {
  computeLineIndentLevels,
  countLeadingColumns,
  findActiveIndentBlock,
} from '../indent-guides';
import {
  computeMatchStats,
  openReplacePanel,
  resolveMatchStatsFromCache,
  scanQueryMatches,
} from '../search-panel';

vi.mock('bkui-vue/lib/icon', () => ({
  CopyShape: {
    name: 'CopyShape',
    template: '<span class="copy-shape-stub" />',
  },
  FilliscreenLine: {
    name: 'FilliscreenLine',
    template: '<span class="fullscreen-stub" />',
  },
}));

vi.mock('bkui-vue', () => ({
  Message: vi.fn(),
}));

vi.mock('@/utils/copy', () => ({
  copy: vi.fn(),
}));

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

import AgCodeEditor from '../Index.vue';

const mountEditor = (props: Record<string, unknown> = {}) => mount(AgCodeEditor, {
  props: {
    modelValue: 'key: value',
    language: 'yaml',
    ...props,
  },
  global: {
    directives: {
      'bk-tooltips': {},
    },
  },
});

const createJsonView = (doc: string, readOnly = false) => {
  const host = document.createElement('div');
  document.body.appendChild(host);
  const view = createCodeEditorView({
    parent: host,
    doc,
    language: 'json',
    readOnly,
    theme: 'vs-dark',
    fontSize: 14,
    lineHeight: 24,
    glyphMargin: false,
    phrases: {},
    compartments: createEditorCompartments(),
    onUpdate: () => undefined,
  });

  return {
    view,
    destroy: () => {
      view.destroy();
      host.remove();
    },
  };
};

describe('ag-code-editor/codemirror 纯函数工具契约', () => {
  it('normalizeEditorValue 正确归一化字符串、对象与数组', () => {
    expect(normalizeEditorValue('raw text')).toBe('raw text');
    expect(normalizeEditorValue({ a: 1 })).toBe('{"a":1}');
    expect(normalizeEditorValue(['x', { b: 2 }])).toBe('["x",{"b":2}]');
  });

  it('formatJsonContent 原样保留大整数、长小数、超大指数与字符串转义，非法文本返回 null', () => {
    expect(formatJsonContent('{"a":1,"nested":{"ok":true},"emptyObj":{  },"emptyArr":[ ]}')).toBe(
      '{\n  "a": 1,\n  "nested": {\n    "ok": true\n  },\n  "emptyObj": {},\n  "emptyArr": []\n}',
    );
    expect(formatJsonContent('{"id":9007199254740993,"tapd":1069995498141742052,"huge":1e400,"dec":1.230000,"neg":-0,"text":"\\u4e2d\\"{}[],:"}')).toBe(
      '{\n  "id": 9007199254740993,\n  "tapd": 1069995498141742052,\n  "huge": 1e400,\n  "dec": 1.230000,\n  "neg": -0,\n  "text": "\\u4e2d\\"{}[],:"\n}',
    );
    expect(formatJsonContent('   ')).toBeNull();
    expect(formatJsonContent('{invalid json')).toBeNull();
  });

  it('createEditorTheme 与 createFontTheme 按调色板、字号档位去重缓存样式扩展', () => {
    expect(createEditorTheme('vs')).toBe(createEditorTheme('light'));
    expect(createEditorTheme('Visual Studio')).toBe(createEditorTheme('vs'));
    expect(createEditorTheme('vs-dark')).not.toBe(createEditorTheme('import-theme'));

    expect(createFontTheme(14, 24)).toBe(createFontTheme(14, 24));
    expect(createFontTheme(14, 24)).not.toBe(createFontTheme(20, 30));
  });

  it('offsetToPosition 与 rangeToOffsets 精确互转 0-based 偏移与 1-based 行列并安全裁剪越界值', () => {
    const doc = Text.of(['first line', 'second line', 'third']);

    expect(offsetToPosition(doc, 0)).toEqual({
      lineNumber: 1,
      column: 1,
    });
    expect(offsetToPosition(doc, 11)).toEqual({
      lineNumber: 2,
      column: 1,
    });
    expect(offsetToPosition(doc, 999)).toEqual({
      lineNumber: 3,
      column: 6,
    });

    expect(rangeToOffsets(doc, {
      startLineNumber: 2,
      startColumn: 1,
      endLineNumber: 2,
      endColumn: 7,
    })).toEqual({
      from: 11,
      to: 17,
    });

    expect(rangeToOffsets(doc, {
      startLineNumber: 99,
      startColumn: 99,
      endLineNumber: 1,
      endColumn: 1,
    })).toEqual({
      from: doc.length,
      to: doc.length,
    });

    expect(markersToDiagnostics(doc, [{
      startLineNumber: 1,
      startColumn: 1,
      endLineNumber: 1,
      endColumn: 6,
      message: 'syntax error',
    }])).toEqual([{
      from: 0,
      to: 5,
      severity: 'error',
      message: 'syntax error',
    }]);
  });

  it('resolveCursorOffset 支持跳至末尾、指定行列及行末非空白字符', () => {
    const doc = Text.of(['abc   ', 'defg  ', 'end']);
    expect(resolveCursorOffset(doc, { lineNumber: 1 })).toBe(3);
    expect(resolveCursorOffset(doc, {
      lineNumber: 2,
      column: 3,
    })).toBe(9);
    expect(resolveCursorOffset(doc, { toBottom: true })).toBe(doc.length);
    expect(resolveCursorOffset(doc, {})).toBeNull();
  });

  it('shouldEnableLineWrapping 对正常多行大文件保持软换行，仅对超大压缩单行关闭软换行', () => {
    expect(shouldEnableLineWrapping('{"a":1}')).toBe(true);
    const multilineLarge = `${'key: value_line_content_1234567890\n'.repeat(20_000)}`;
    expect(shouldEnableLineWrapping(multilineLarge)).toBe(true);
    const compressedSingleLine = 'x'.repeat(600_000);
    expect(shouldEnableLineWrapping(compressedSingleLine)).toBe(false);
  });

  it('缩进参考线计算支持空格、Tab、空行继承与活动块高亮', () => {
    expect(countLeadingColumns('    key: val', 2)).toBe(4);
    expect(countLeadingColumns('\tkey: val', 4)).toBe(4);

    const doc = Text.of([
      'paths:',
      '  /users/:',
      '    get:',
      '',
      '      operationId: get_users',
      'info:',
      '  title: demo',
    ]);
    const levels = computeLineIndentLevels(doc, 1, doc.lines, 2, 2);
    expect(levels.get(1)).toBeUndefined();
    expect(levels.get(2)).toBe(1);
    expect(levels.get(3)).toBe(2);
    // 第 4 行空行位于缩进 2 级与 3 级之间，继承较小值 2 保持不断线
    expect(levels.get(4)).toBe(2);
    expect(levels.get(5)).toBe(3);
    expect(levels.get(6)).toBeUndefined();
    expect(levels.get(7)).toBe(1);

    // 光标位于第 3 行（`    get:`）时，因其下方缩进加深，高亮子块参考线（guideIndex = 2）
    expect(findActiveIndentBlock(doc, 3, 2, 2)).toEqual({
      startLine: 4,
      endLine: 5,
      guideIndex: 2,
    });
    // 光标位于第 5 行（`      operationId: get_users`）时，高亮其所属第 3 级块（guideIndex = 2）
    expect(findActiveIndentBlock(doc, 5, 2, 2)).toEqual({
      startLine: 4,
      endLine: 5,
      guideIndex: 2,
    });
  });

  it('可编辑 JSON 模式下外部 setMarkers 与内置 jsonParseLinter 独立合并，互不覆盖且随文本编辑同步偏移', async () => {
    const collectDiagnostics = (view: ReturnType<typeof createCodeEditorView>) => {
      const list: Array<{
        from: number
        to: number
        message: string
      }> = [];
      forEachDiagnostic(view.state, (diag, from, to) => {
        list.push({
          from,
          to,
          message: diag.message,
        });
      });
      return list;
    };

    const host = document.createElement('div');
    document.body.appendChild(host);
    const view = createCodeEditorView({
      parent: host,
      doc: '{\n  "name": "demo"\n}',
      language: 'json',
      readOnly: false,
      theme: 'vs-dark',
      fontSize: 14,
      lineHeight: 24,
      glyphMargin: false,
      phrases: {},
      compartments: createEditorCompartments(),
      onUpdate: () => undefined,
    });

    try {
      // 合法 JSON 下注入外部业务诊断，强制触发内置 linter 刷新后外部诊断仍保留
      applyExternalMarkers(view, [{
        startLineNumber: 2,
        startColumn: 3,
        endLineNumber: 2,
        endColumn: 9,
        message: 'schema-field-error',
      }], true);

      expect(collectDiagnostics(view).map(item => item.message)).toEqual(['schema-field-error']);

      forceLinting(view);
      await Promise.resolve();
      await Promise.resolve();
      expect(collectDiagnostics(view).map(item => item.message)).toEqual(['schema-field-error']);

      // 在第 2 行前插入一行合法字段后，外部诊断偏移同步后移且仍保留
      view.dispatch({
        changes: {
          from: 2,
          to: 2,
          insert: '  "id": 1,\n',
        },
      });
      forceLinting(view);
      await Promise.resolve();
      await Promise.resolve();
      const shifted = collectDiagnostics(view).find(item => item.message === 'schema-field-error');
      expect(shifted).toBeDefined();
      expect(view.state.doc.sliceString(shifted!.from, shifted!.to)).toBe('"name"');

      // 破坏 JSON 语法后，内置 JSON 语法诊断与外部业务诊断并存
      view.dispatch({
        changes: {
          from: view.state.doc.length - 1,
          to: view.state.doc.length,
          insert: ',}',
        },
      });
      forceLinting(view);
      await Promise.resolve();
      await Promise.resolve();
      const combined = collectDiagnostics(view);
      expect(combined.some(item => item.message === 'schema-field-error')).toBe(true);
      expect(combined.length).toBeGreaterThanOrEqual(2);

      // 仅清空外部诊断后，内置 JSON 语法错误仍保留
      applyExternalMarkers(view, [], true);
      const onlyJsonErrors = collectDiagnostics(view);
      expect(onlyJsonErrors.some(item => item.message === 'schema-field-error')).toBe(false);
      expect(onlyJsonErrors.length).toBe(1);
    }
    finally {
      view.destroy();
      host.remove();
    }
  });

  it('computeMatchStats 与缓存查找正确处理命中序号、上限外选区（999+ / 999+）与非法正则', () => {
    const doc = 'alpha beta alpha gamma ALPHA';
    // 选区精准落在第 2 个 alpha（索引 11..16）
    const state = EditorState.create({
      doc,
      selection: EditorSelection.range(11, 16),
    });

    expect(computeMatchStats(state, new SearchQuery({ search: '' }))).toEqual({
      active: 0,
      activeBeyondCap: false,
      total: 0,
      truncated: false,
      invalid: false,
    });

    // 默认忽略大小写：共 3 处命中，当前选区为第 2 处
    expect(computeMatchStats(state, new SearchQuery({ search: 'alpha' }))).toEqual({
      active: 2,
      activeBeyondCap: false,
      total: 3,
      truncated: false,
      invalid: false,
    });

    // 区分大小写：共 2 处命中，当前选区为第 2 处
    expect(computeMatchStats(state, new SearchQuery({
      search: 'alpha',
      caseSensitive: true,
    }))).toEqual({
      active: 2,
      activeBeyondCap: false,
      total: 2,
      truncated: false,
      invalid: false,
    });

    // 超出 maxCount 上限且选区未落在命中项上时，truncated=true 且 activeBeyondCap=false
    expect(computeMatchStats(state, new SearchQuery({ search: 'a' }), 3)).toEqual({
      active: 0,
      activeBeyondCap: false,
      total: 3,
      truncated: true,
      invalid: false,
    });

    // 超出 maxCount 上限且选区落在第 4 处真实命中上时，标记 activeBeyondCap=true
    const beyondCapQuery = new SearchQuery({ search: 'alpha' });
    const beyondCapDoc = 'alpha alpha alpha alpha alpha';
    const fourthMatchStart = beyondCapDoc.indexOf('alpha', 18);
    const beyondCapState = EditorState.create({
      doc: beyondCapDoc,
      selection: EditorSelection.range(fourthMatchStart, fourthMatchStart + 5),
    });
    expect(computeMatchStats(beyondCapState, beyondCapQuery, 3)).toEqual({
      active: 0,
      activeBeyondCap: true,
      total: 3,
      truncated: true,
      invalid: false,
    });

    // 仅选区移动时通过缓存二分定位，无需重新扫描文档
    const cached = scanQueryMatches(beyondCapState, beyondCapQuery, 3);
    const secondMatchState = EditorState.create({
      doc: beyondCapDoc,
      selection: EditorSelection.range(6, 11),
    });
    expect(resolveMatchStatsFromCache(secondMatchState, beyondCapQuery, cached)).toEqual({
      active: 2,
      activeBeyondCap: false,
      total: 3,
      truncated: true,
      invalid: false,
    });

    // 非法正则返回 invalid=true，不抛异常
    expect(computeMatchStats(state, new SearchQuery({
      search: '[unclosed',
      regexp: true,
    }))).toEqual({
      active: 0,
      activeBeyondCap: false,
      total: 0,
      truncated: false,
      invalid: true,
    });
  });

  it('外部 replaceEditorDocument 清空撤销栈，而 applyFormattedJson 写入的格式化结果可撤销', () => {
    const host = document.createElement('div');
    document.body.appendChild(host);
    const compartments = createEditorCompartments();
    const view = createCodeEditorView({
      parent: host,
      doc: '{"a":1}',
      language: 'json',
      readOnly: false,
      theme: 'vs-dark',
      fontSize: 14,
      lineHeight: 24,
      glyphMargin: false,
      phrases: {},
      compartments,
      onUpdate: () => undefined,
    });

    try {
      // 用户编辑产生撤销栈记录
      view.dispatch({
        changes: {
          from: 0,
          to: view.state.doc.length,
          insert: '{"a":2}',
        },
      });
      expect(undoDepth(view.state)).toBeGreaterThan(0);

      // 模拟外部 setValue 加载新文档：清空撤销栈，Ctrl+Z 不应退回旧文档
      replaceEditorDocument(view, compartments, '{"loaded":true}');
      expect(view.state.doc.toString()).toBe('{"loaded":true}');
      expect(undoDepth(view.state)).toBe(0);
      undo(view);
      expect(view.state.doc.toString()).toBe('{"loaded":true}');

      // 模拟用户触发格式化：可经 Ctrl+Z 撤销恢复压缩原文
      const formatted = formatJsonContent(view.state.doc.toString())!;
      applyFormattedJson(view, formatted);
      expect(view.state.doc.toString()).toBe('{\n  "loaded": true\n}');
      expect(undoDepth(view.state)).toBeGreaterThan(0);
      undo(view);
      expect(view.state.doc.toString()).toBe('{"loaded":true}');
    }
    finally {
      view.destroy();
      host.remove();
    }
  });

  it('applyFormattedJson 格式化后保留并重映射外部诊断与错误行，内置 linter 刷新后不丢失', async () => {
    const collectDiagnostics = (view: ReturnType<typeof createCodeEditorView>) => {
      const list: Array<{
        from: number
        to: number
        message: string
      }> = [];
      forEachDiagnostic(view.state, (diag, from, to) => {
        list.push({
          from,
          to,
          message: diag.message,
        });
      });
      return list;
    };

    const source = '{"name":"demo","nested":{"ok":true}}';
    const formatted = formatJsonContent(source)!;
    const { view, destroy } = createJsonView(source);

    try {
      // 同时注入区间诊断（落在 "name" 上）、零宽点诊断（落在嵌套行首）与错误行高亮
      applyExternalMarkers(view, [
        {
          startLineNumber: 1,
          startColumn: 2,
          endLineNumber: 1,
          endColumn: 8,
          message: 'invalid-name-field',
        },
        {
          startLineNumber: 1,
          startColumn: 25,
          endLineNumber: 1,
          endColumn: 25,
          message: 'point-marker',
        },
      ], true);
      view.dispatch({ effects: setErrorLinesEffect.of([1]) });

      applyFormattedJson(view, formatted);
      expect(view.state.doc.toString()).toBe(formatted);

      // 格式化后同步保留两条外部诊断且偏移指向原 token
      const afterFormat = collectDiagnostics(view);
      const nameDiag = afterFormat.find(item => item.message === 'invalid-name-field');
      const pointDiag = afterFormat.find(item => item.message === 'point-marker');
      expect(nameDiag).toBeDefined();
      expect(view.state.doc.sliceString(nameDiag!.from, nameDiag!.to)).toBe('"name"');
      expect(pointDiag).toBeDefined();

      // 强制触发内置 linter 刷新后，externalDiagnosticsField 中的重映射结果仍保留
      forceLinting(view);
      await Promise.resolve();
      await Promise.resolve();
      const afterLint = collectDiagnostics(view);
      expect(afterLint.map(item => item.message)).toEqual(['invalid-name-field', 'point-marker']);
    }
    finally {
      destroy();
    }
  });

  it('openReplacePanel 始终返回 true 以拦截快捷键，且在只读模式下不展开替换行', () => {
    const readonlyCase = createJsonView('{"readonly":true}', true);
    try {
      expect(searchPanelOpen(readonlyCase.view.state)).toBe(false);
      // 只读模式下首次与面板已打开后再次触发均返回 true，且替换行保持隐藏
      expect(openReplacePanel(readonlyCase.view)).toBe(true);
      expect(searchPanelOpen(readonlyCase.view.state)).toBe(true);
      expect(readonlyCase.view.dom.querySelector<HTMLElement>('.cm-ag-replace-row')?.hidden).toBe(true);

      expect(openReplacePanel(readonlyCase.view)).toBe(true);
      expect(readonlyCase.view.dom.querySelector<HTMLElement>('.cm-ag-replace-row')?.hidden).toBe(true);
    }
    finally {
      readonlyCase.destroy();
    }

    const editableCase = createJsonView('{"editable":true}', false);
    try {
      expect(openReplacePanel(editableCase.view)).toBe(true);
      expect(searchPanelOpen(editableCase.view.state)).toBe(true);
      expect(editableCase.view.dom.querySelector<HTMLElement>('.cm-ag-replace-row')?.hidden).toBe(false);
    }
    finally {
      editableCase.destroy();
    }
  });

  it('applyFormattedJson 格式化后光标仍停留在原来的字符旁', () => {
    const source = '  {"a":1,  "text":"x  y",\n\n"list":[1,2],"empty":{ }}\n';
    const formatted = formatJsonContent(source)!;
    const countNonBlank = (text: string) => text.replace(/\s/g, '').length;
    const { view, destroy } = createJsonView(source);

    try {
      for (let offset = 0; offset < source.length; offset += 1) {
        if (!source[offset].trim()) {
          continue;
        }
        view.dispatch({
          changes: {
            from: 0,
            to: view.state.doc.length,
            insert: source,
          },
          selection: { anchor: offset },
        });
        applyFormattedJson(view, formatted);

        const { head } = view.state.selection.main;
        expect(view.state.doc.toString()).toBe(formatted);
        expect(formatted[head]).toBe(source[offset]);
        expect(countNonBlank(formatted.slice(0, head))).toBe(countNonBlank(source.slice(0, offset)));
      }
    }
    finally {
      destroy();
    }
  });

  it('可编辑 JSON 的语法报错标记在实际出错行，空文档不报错', () => {
    const getErrorLines = (doc: string) => {
      const { view, destroy } = createJsonView(doc);
      const lines: number[] = [];
      applyExternalMarkers(view, [], true);
      forEachDiagnostic(view.state, (_diag, from) => {
        lines.push(view.state.doc.lineAt(from).number);
      });
      destroy();
      return lines;
    };

    // V8 的 Unexpected token 报错不带位置，需借助语法树定位
    expect(getErrorLines('{\n  "a": 1,\n  "b": \n}')).toEqual([4]);
    expect(getErrorLines('{\n  "a": 1,\n  "b": \'x\'\n}')).toEqual([3]);
    expect(getErrorLines('{\n  "a": 1,\n  "b": abc\n}')).toEqual([3]);
    // 自带位置的报错沿用原位置
    expect(getErrorLines('{\n  "a": 1,\n}')).toEqual([3]);

    expect(getErrorLines('')).toEqual([]);
    expect(getErrorLines(' \n ')).toEqual([]);
    expect(getErrorLines('{"a":1}')).toEqual([]);
  });

  it('直接粘贴超大压缩单行自动关闭软换行，拆分为多行或缩短后自动恢复软换行', () => {
    const host = document.createElement('div');
    document.body.appendChild(host);
    const compartments = createEditorCompartments();
    const view = createCodeEditorView({
      parent: host,
      doc: '{"short":true}',
      language: 'json',
      readOnly: false,
      theme: 'vs-dark',
      fontSize: 14,
      lineHeight: 24,
      glyphMargin: false,
      phrases: {},
      compartments,
      onUpdate: () => undefined,
    });

    try {
      // 初始短文档默认开启软换行
      expect(compartments.lineWrapping.get(view.state)).toBe(EditorView.lineWrapping);

      // 模拟用户直接粘贴 >500,000 字符压缩单行（不走 setValue），同笔事务即时关闭软换行
      const hugeSingleLine = `"${'x'.repeat(550_000)}"`;
      view.dispatch({
        changes: {
          from: 0,
          to: view.state.doc.length,
          insert: hugeSingleLine,
        },
      });
      expect(compartments.lineWrapping.get(view.state)).not.toBe(EditorView.lineWrapping);

      // 恢复为正常短文档后，自动重新开启软换行
      view.dispatch({
        changes: {
          from: 0,
          to: view.state.doc.length,
          insert: '{\n  "restored": true\n}',
        },
      });
      expect(compartments.lineWrapping.get(view.state)).toBe(EditorView.lineWrapping);
    }
    finally {
      view.destroy();
      host.remove();
    }
  });
});

describe('AgCodeEditor 生命周期、快照与暴露契约单元测试', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('卸载时清理编辑器 DOM 与 fullscreenchange 监听，卸载后调用暴露方法安全且不再触发事件', () => {
    const addListenerSpy = vi.spyOn(HTMLElement.prototype, 'addEventListener');
    const removeListenerSpy = vi.spyOn(HTMLElement.prototype, 'removeEventListener');

    const wrapper = mountEditor();
    expect(wrapper.find('.cm-editor').exists()).toBe(true);
    expect(wrapper.vm.getValue()).toBe('key: value');
    expect(wrapper.vm.getVersionId()).toBe(1);
    expect(wrapper.vm.getPositionAt(5)).toEqual({
      lineNumber: 1,
      column: 6,
    });

    const fullscreenAddCall = addListenerSpy.mock.calls.find(([type]) => type === 'fullscreenchange');
    expect(fullscreenAddCall).toBeDefined();
    const registeredHandler = fullscreenAddCall![1];

    wrapper.unmount();

    expect(removeListenerSpy).toHaveBeenCalledWith('fullscreenchange', registeredHandler);
    expect(() => {
      wrapper.vm.setValue('after-unmount');
      wrapper.vm.setLineDecorations([{
        startLineNumber: 1,
        startColumn: 1,
        endLineNumber: 1,
        endColumn: 4,
      }]);
      wrapper.vm.setMarkers([{
        startLineNumber: 1,
        startColumn: 1,
        endLineNumber: 1,
        endColumn: 4,
        message: 'ignored',
      }]);
      wrapper.vm.setCursorPos({ lineNumber: 1 });
      wrapper.vm.showFindPanel();
      wrapper.vm.closeFindPanel();
      wrapper.vm.switchFontSize();
      wrapper.vm.handleFormat();
      wrapper.vm.setTheme('import-theme');
      wrapper.vm.updateOptions({
        readOnly: true,
        glyphMargin: true,
      });
    }).not.toThrow();

    expect(wrapper.vm.getValue()).toBe('');
    expect(wrapper.vm.getVersionId()).toBe(0);
    expect(wrapper.vm.getPositionAt(0)).toBeNull();
    expect(wrapper.emitted('change')).toBeUndefined();
    expect(wrapper.emitted('find-state-changed')).toBeUndefined();
  });

  it('setValue 递增 versionId 并派发 change/update:modelValue，相同内容不重复触发', () => {
    const wrapper = mountEditor({ modelValue: 'round: 1' });
    expect(wrapper.vm.getVersionId()).toBe(1);

    wrapper.vm.setValue('round: 1');
    expect(wrapper.vm.getVersionId()).toBe(1);
    expect(wrapper.emitted('change')).toBeUndefined();

    wrapper.vm.setValue('round: 2');
    expect(wrapper.vm.getValue()).toBe('round: 2');
    expect(wrapper.vm.getVersionId()).toBe(2);
    expect(wrapper.emitted('change')?.at(-1)?.[0]).toBe('round: 2');
    expect(wrapper.emitted('update:modelValue')?.at(-1)?.[0]).toBe('round: 2');

    wrapper.unmount();
  });

  it('支持 JSON 同步格式化（含只读态）并保护非法 JSON 不被清空', () => {
    const wrapper = mountEditor({
      modelValue: '{"name":"demo","nested":{"enabled":true}}',
      language: 'json',
      readOnly: true,
    });

    wrapper.vm.handleFormat();
    expect(wrapper.vm.getValue()).toBe('{\n  "name": "demo",\n  "nested": {\n    "enabled": true\n  }\n}');

    wrapper.vm.setValue('{broken');
    wrapper.vm.handleFormat();
    expect(wrapper.vm.getValue()).toBe('{broken');

    wrapper.unmount();
  });

  it('支持只读模式下通过 modelValue prop 同步更新，以及查找面板显隐事件派发', () => {
    const wrapper = mountEditor({
      modelValue: 'initial: true',
      readOnly: true,
    });

    wrapper.vm.showFindPanel();
    expect(wrapper.emitted('find-state-changed')?.at(-1)).toEqual([true]);

    wrapper.vm.closeFindPanel();
    expect(wrapper.emitted('find-state-changed')?.at(-1)).toEqual([false]);

    wrapper.unmount();
  });

  it('可编辑时格式化非法 JSON 会给出提示，内容为空或只读时不提示', () => {
    const wrapper = mountEditor({
      modelValue: '{broken',
      language: 'json',
    });
    wrapper.vm.handleFormat();
    expect(wrapper.vm.getValue()).toBe('{broken');
    expect(Message).toHaveBeenCalledTimes(1);
    expect(Message).toHaveBeenCalledWith(expect.objectContaining({ message: '请输入合法的 JSON' }));

    wrapper.vm.setValue('  ');
    wrapper.vm.handleFormat();
    wrapper.unmount();

    // 在线调试的 Pretty 视图会对任意响应体自动调用格式化
    const readOnlyWrapper = mountEditor({
      modelValue: '<html></html>',
      language: 'json',
      readOnly: true,
    });
    readOnlyWrapper.vm.handleFormat();
    readOnlyWrapper.unmount();

    expect(Message).toHaveBeenCalledTimes(1);
  });

  it('打开查找面板仅扫描一次文档，且 macOS 的 Option 组合键可切换查找选项', () => {
    const getCursorSpy = vi.spyOn(SearchQuery.prototype, 'getCursor');
    const wrapper = mountEditor({ modelValue: 'foo: foo' });
    const view = EditorView.findFromDOM(wrapper.find<HTMLElement>('.cm-editor').element)!;

    // 以选中文本作为初始查询词打开面板
    view.dispatch({
      selection: {
        anchor: 0,
        head: 3,
      },
    });
    wrapper.vm.showFindPanel();
    expect(wrapper.find('.cm-ag-search-count').text()).toBe('1 / 2');
    expect(getCursorSpy).toHaveBeenCalledTimes(1);

    // macOS 下 Option+C 的 key 为 ç，仅 code 仍为 KeyC
    wrapper.find('input[name="search"]').element.dispatchEvent(new KeyboardEvent('keydown', {
      key: 'ç',
      code: 'KeyC',
      altKey: true,
      bubbles: true,
    }));
    expect(wrapper.find('button[name="case"]').attributes('aria-pressed')).toBe('true');

    wrapper.unmount();
  });
});
