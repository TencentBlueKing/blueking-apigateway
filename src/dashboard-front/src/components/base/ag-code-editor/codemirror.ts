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

import { closeBrackets, closeBracketsKeymap } from '@codemirror/autocomplete';
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands';
import { json, jsonParseLinter } from '@codemirror/lang-json';
import { yaml } from '@codemirror/lang-yaml';
import {
  bracketMatching,
  ensureSyntaxTree,
  foldGutter,
  foldKeymap,
  indentOnInput,
} from '@codemirror/language';
import { type Diagnostic, forEachDiagnostic, forceLinting, linter, setDiagnostics } from '@codemirror/lint';
import {
  closeSearchPanel,
  highlightSelectionMatches,
  openSearchPanel,
  search,
  searchKeymap,
  searchPanelOpen,
} from '@codemirror/search';
import {
  type ChangeDesc,
  type ChangeSet,
  Compartment,
  EditorSelection,
  EditorState,
  type Extension,
  MapMode,
  RangeSet,
  RangeSetBuilder,
  StateEffect,
  StateField,
  type Text,
  Transaction,
} from '@codemirror/state';
import {
  Decoration,
  type DecorationSet,
  EditorView,
  GutterMarker,
  type ViewUpdate,
  drawSelection,
  dropCursor,
  gutter,
  highlightActiveLine,
  highlightActiveLineGutter,
  highlightSpecialChars,
  keymap,
  lineNumbers,
} from '@codemirror/view';
import { indentGuidesExtension } from './indent-guides';
import { applyFormattedJsonChanges, formatJsonContent } from './json-format';
import { createCustomSearchPanel, openReplacePanel } from './search-panel';
import { createEditorTheme, createFontTheme } from './theme';
import type {
  CodeEditorLanguage,
  CodeEditorTheme,
  ICodeEditorMarker,
  ICodeEditorPosition,
  ICodeEditorRange,
} from './types';

// 超过该体积且平均行长极大（典型为未换行压缩 JSON）时自动关闭软换行，防止排版阻塞主线程
const LARGE_DOC_LENGTH = 500_000;
const LARGE_AVG_LINE_LENGTH = 4_000;

// 错误行高亮装饰（整行底色）与左侧错误图标 Gutter
const errorLineDecoration = Decoration.line({ class: 'line-highlight-error' });

class ErrorGutterMarker extends GutterMarker {
  toDOM() {
    const icon = document.createElement('span');
    icon.className = 'apigateway-icon icon-ag-exclamation-circle-fill f14 cm-ag-error-icon';
    icon.setAttribute('aria-hidden', 'true');
    return icon;
  }
}

class ErrorGutterSpacer extends GutterMarker {
  toDOM() {
    const spacer = document.createElement('span');
    spacer.className = 'cm-ag-error-spacer';
    return spacer;
  }
}

const errorGutterMarker = new ErrorGutterMarker();
const errorGutterSpacer = new ErrorGutterSpacer();

export const setErrorLinesEffect = StateEffect.define<number[]>();

const normalizeSortedLines = (doc: Text, lineNumbersInput: number[]): number[] => {
  const unique = new Set<number>();
  for (const rawLine of lineNumbersInput) {
    if (!Number.isFinite(rawLine)) {
      continue;
    }
    const clamped = Math.min(Math.max(Math.trunc(rawLine), 1), doc.lines);
    unique.add(clamped);
  }
  return Array.from(unique).sort((a, b) => a - b);
};

const errorLineDecorationsField = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(decorations, tr) {
    let next = tr.docChanged ? decorations.map(tr.changes) : decorations;
    for (const effect of tr.effects) {
      if (effect.is(setErrorLinesEffect)) {
        const builder = new RangeSetBuilder<Decoration>();
        for (const lineNumber of normalizeSortedLines(tr.state.doc, effect.value)) {
          const line = tr.state.doc.line(lineNumber);
          builder.add(line.from, line.from, errorLineDecoration);
        }
        next = builder.finish();
      }
    }
    return next;
  },
  provide: field => EditorView.decorations.from(field),
});

const errorGutterMarkersField = StateField.define<RangeSet<GutterMarker>>({
  create: () => RangeSet.empty,
  update(markers, tr) {
    let next = tr.docChanged ? markers.map(tr.changes) : markers;
    for (const effect of tr.effects) {
      if (effect.is(setErrorLinesEffect)) {
        const builder = new RangeSetBuilder<GutterMarker>();
        for (const lineNumber of normalizeSortedLines(tr.state.doc, effect.value)) {
          const line = tr.state.doc.line(lineNumber);
          builder.add(line.from, line.from, errorGutterMarker);
        }
        next = builder.finish();
      }
    }
    return next;
  },
});

/** 动态控制行号左侧的错误提示列（对应原 glyphMargin） */
export const createErrorGutterExtension = (enabled: boolean): Extension => (
  enabled
    ? gutter({
      class: 'cm-ag-error-gutter',
      markers: view => view.state.field(errorGutterMarkersField),
      initialSpacer: () => errorGutterSpacer,
    })
    : []
);

// 用语法树定位 JSON 报错时的解析耗时上限，超大文档超时后仍标记在文档开头
const JSON_ERROR_LOCATE_TIMEOUT_MS = 100;

const jsonParseSource = jsonParseLinter();

// 返回语法树中首个错误节点的偏移，未找到时返回 0
const findFirstJsonErrorOffset = (state: EditorState): number => {
  const cursor = ensureSyntaxTree(state, state.doc.length, JSON_ERROR_LOCATE_TIMEOUT_MS)?.cursor();
  if (cursor) {
    do {
      if (cursor.type.isError) {
        return cursor.from;
      }
    } while (cursor.next());
  }
  return 0;
};

/**
 * 可编辑 JSON 的语法诊断：
 * - 空文档视为尚未填写，不报错；
 * - Chrome 的 `Unexpected token` 等报错不带位置，jsonParseLinter 会统一落在文档开头，改用语法树定位。
 */
const jsonSyntaxLinterSource = (view: EditorView): Diagnostic[] => {
  if (!view.state.doc.toString().trim()) {
    return [];
  }
  return jsonParseSource(view).map((diagnostic) => {
    if (diagnostic.from > 0) {
      return diagnostic;
    }
    const offset = findFirstJsonErrorOffset(view.state);
    return {
      ...diagnostic,
      from: offset,
      to: offset,
    };
  });
};

export const setExternalDiagnosticsEffect = StateEffect.define<readonly Diagnostic[]>();

const mapDiagnosticsAcrossChanges = (
  diagnostics: readonly Diagnostic[],
  changes: ChangeDesc,
  docLength: number,
  dropDeleted = true,
): Diagnostic[] => {
  const mapped: Diagnostic[] = [];
  for (const diag of diagnostics) {
    if (diag.from < diag.to) {
      if (dropDeleted) {
        const trackedFrom = changes.mapPos(diag.from, 1, MapMode.TrackDel);
        const trackedTo = changes.mapPos(diag.to, -1, MapMode.TrackDel);
        if (trackedFrom === null && trackedTo === null) {
          continue;
        }
      }
      const from = Math.min(Math.max(changes.mapPos(diag.from, 1), 0), docLength);
      const to = Math.min(Math.max(changes.mapPos(diag.to, -1), from), docLength);
      mapped.push(
        from === diag.from && to === diag.to
          ? diag
          : {
            ...diag,
            from,
            to,
          },
      );
    }
    else {
      const tracked = dropDeleted
        ? changes.mapPos(diag.from, 1, MapMode.TrackDel)
        : changes.mapPos(diag.from, 1);
      if (tracked === null) {
        continue;
      }
      const pos = Math.min(Math.max(tracked, 0), docLength);
      mapped.push(
        pos === diag.from
          ? diag
          : {
            ...diag,
            from: pos,
            to: pos,
          },
      );
    }
  }
  return mapped;
};

// 独立保存外部通过 setMarkers 注入的诊断，避免可编辑 JSON 模式下内置 jsonParseLinter 周期刷新将其覆盖
const externalDiagnosticsField = StateField.define<readonly Diagnostic[]>({
  create: () => [],
  update(diagnostics, tr) {
    let next = tr.docChanged
      ? mapDiagnosticsAcrossChanges(diagnostics, tr.changes, tr.state.doc.length)
      : diagnostics;
    for (const effect of tr.effects) {
      if (effect.is(setExternalDiagnosticsEffect)) {
        next = effect.value;
      }
    }
    return next;
  },
});

const externalDiagnosticsLinter = linter(view => view.state.field(externalDiagnosticsField));

const extractDiagnosticEffects = (
  state: EditorState,
  diagnostics: readonly Diagnostic[],
): readonly StateEffect<unknown>[] => {
  const { effects } = setDiagnostics(state, diagnostics);
  if (!effects) {
    return [];
  }
  return effects instanceof StateEffect ? [effects] : effects;
};

/** 将外部错误标记写入独立诊断槽位，并在可编辑 JSON 模式下与内置语法诊断合并后立即生效 */
export const applyExternalMarkers = (
  view: EditorView,
  markers: ICodeEditorMarker[],
  includeJsonSyntax: boolean,
): void => {
  const externalDiagnostics = markersToDiagnostics(view.state.doc, markers);
  const mergedDiagnostics = includeJsonSyntax
    ? [...externalDiagnostics, ...jsonSyntaxLinterSource(view)]
    : externalDiagnostics;
  view.dispatch({
    effects: [
      setExternalDiagnosticsEffect.of(externalDiagnostics),
      ...extractDiagnosticEffects(view.state, mergedDiagnostics),
    ],
  });
};

/** 根据语言与只读状态返回语言高亮及 JSON 语法实时诊断扩展 */
export const createLanguageExtension = (
  language: CodeEditorLanguage,
  readOnly: boolean,
): Extension => {
  if (language === 'json') {
    // 只读场景（如在线调试响应体 cURL Tab）可能承接非 JSON 纯文本，仅在可编辑 JSON 时启用实时语法诊断
    return readOnly ? [json()] : [json(), linter(jsonSyntaxLinterSource)];
  }
  return [yaml()];
};

/** 归一化外部传入的编辑器内容（兼容 string / object / array） */
export const normalizeEditorValue = (value: string | object | Array<string | object>): string => {
  if (typeof value === 'string') {
    return value;
  }
  try {
    return JSON.stringify(value);
  }
  catch {
    return '';
  }
};

/** 判断是否开启软换行：超大压缩单行文本自动关闭软换行以保护主线程 */
export const shouldEnableLineWrapping = (content: string): boolean => {
  if (content.length <= LARGE_DOC_LENGTH) {
    return true;
  }
  let lineCount = 1;
  for (let i = 0; i < content.length; i += 1) {
    if (content.charCodeAt(i) === 10) {
      lineCount += 1;
    }
  }
  return (content.length / lineCount) <= LARGE_AVG_LINE_LENGTH;
};

/** 基于 CodeMirror Text 树 O(1) 判断是否开启软换行（供文档变更事务即时切换） */
export const shouldEnableLineWrappingForDoc = (doc: Text): boolean => {
  if (doc.length <= LARGE_DOC_LENGTH) {
    return true;
  }
  return (doc.length / Math.max(doc.lines, 1)) <= LARGE_AVG_LINE_LENGTH;
};

/** 将 0-based 文档字符偏移转换为 1-based 行列坐标 */
export const offsetToPosition = (doc: Text, offset: number): ICodeEditorPosition => {
  const clamped = Math.min(Math.max(Math.trunc(offset), 0), doc.length);
  const line = doc.lineAt(clamped);
  return {
    lineNumber: line.number,
    column: clamped - line.from + 1,
  };
};

/** 将 1-based 源码范围安全转换为 0-based 文档偏移范围 */
export const rangeToOffsets = (doc: Text, range: ICodeEditorRange): {
  from: number
  to: number
} => {
  const startLineNo = Math.min(Math.max(Math.trunc(range.startLineNumber), 1), doc.lines);
  const endLineNo = Math.min(Math.max(Math.trunc(range.endLineNumber), 1), doc.lines);
  const startLine = doc.line(startLineNo);
  const endLine = doc.line(endLineNo);

  const from = Math.min(
    startLine.from + Math.max(Math.trunc(range.startColumn) - 1, 0),
    startLine.to,
  );
  const rawTo = Math.min(
    endLine.from + Math.max(Math.trunc(range.endColumn) - 1, 0),
    endLine.to,
  );
  return {
    from,
    to: Math.max(from, rawTo),
  };
};

/** 解析跳转光标目标偏移；未指定 column 时与原行为一致定位到该行末非空白字符之后 */
export const resolveCursorOffset = (
  doc: Text,
  target: Partial<ICodeEditorPosition> & { toBottom?: boolean },
): number | null => {
  const targetLineNumber = target.toBottom ? doc.lines : target.lineNumber;
  if (!targetLineNumber || !Number.isFinite(targetLineNumber)) {
    return null;
  }
  const clampedLine = Math.min(Math.max(Math.trunc(targetLineNumber), 1), doc.lines);
  const line = doc.line(clampedLine);

  if (typeof target.column === 'number' && Number.isFinite(target.column)) {
    return Math.min(line.from + Math.max(Math.trunc(target.column) - 1, 0), line.to);
  }
  const trimmedEnd = line.text.trimEnd().length;
  return line.from + trimmedEnd;
};

/** 将外部错误标记数组转换为 CodeMirror Diagnostic 数组 */
export const markersToDiagnostics = (doc: Text, markers: ICodeEditorMarker[]): Diagnostic[] => (
  markers.map((marker) => {
    const { from, to } = rangeToOffsets(doc, marker);
    return {
      from,
      to,
      severity: 'error',
      message: marker.message,
    };
  })
);

export interface ICodeEditorCompartments {
  language: Compartment
  readOnly: Compartment
  theme: Compartment
  font: Compartment
  glyphMargin: Compartment
  phrases: Compartment
  lineWrapping: Compartment
  history: Compartment
}

export const createEditorCompartments = (): ICodeEditorCompartments => ({
  language: new Compartment(),
  readOnly: new Compartment(),
  theme: new Compartment(),
  font: new Compartment(),
  glyphMargin: new Compartment(),
  phrases: new Compartment(),
  lineWrapping: new Compartment(),
  history: new Compartment(),
});

// 监听所有文档变更事务（含粘贴/输入/格式化/setValue），在本轮布局前按 O(1) 判定动态开关软换行
const createAutoLineWrappingExtender = (lineWrappingCompartment: Compartment): Extension =>
  EditorState.transactionExtender.of((tr) => {
    if (!tr.docChanged) {
      return null;
    }
    const currentlyEnabled = lineWrappingCompartment.get(tr.startState) === EditorView.lineWrapping;
    const shouldEnable = shouldEnableLineWrappingForDoc(tr.newDoc);
    if (currentlyEnabled === shouldEnable) {
      return null;
    }
    return {
      effects: lineWrappingCompartment.reconfigure(shouldEnable ? EditorView.lineWrapping : []),
    };
  });

/** 整体替换编辑器内容（外部加载、回显）并重置撤销栈，对齐原 Monaco setValue 行为 */
export const replaceEditorDocument = (
  view: EditorView,
  compartments: ICodeEditorCompartments,
  nextText: string,
): void => {
  // 先卸载 history 扩展再替换内容并重装新 history，清空撤销栈同时保留主题、查找面板与装饰器状态
  view.dispatch({
    changes: {
      from: 0,
      to: view.state.doc.length,
      insert: nextText,
    },
    annotations: Transaction.addToHistory.of(false),
    effects: compartments.history.reconfigure([]),
  });
  view.dispatch({
    effects: compartments.history.reconfigure(history()),
  });
};

const collectMappedErrorLines = (
  view: EditorView,
  whitespaceChanges: ChangeSet,
): number[] | null => {
  const cursor = view.state.field(errorLineDecorationsField).iter();
  if (!cursor.value) {
    return null;
  }
  const formattedDoc = whitespaceChanges.apply(view.state.doc);
  const lines: number[] = [];
  while (cursor.value) {
    const line = view.state.doc.lineAt(cursor.from);
    const firstNonSpaceOffset = line.from + (line.text.length - line.text.trimStart().length);
    const mappedOffset = Math.min(
      Math.max(whitespaceChanges.mapPos(firstNonSpaceOffset, 1), 0),
      formattedDoc.length,
    );
    lines.push(formattedDoc.lineAt(mappedOffset).number);
    cursor.next();
  }
  return lines;
};

/**
 * 写入 JSON 格式化结果：保留可撤销历史、光标与可视区域锚点，并通过空白变更集重映射外部诊断与错误行装饰，
 * 避免整篇替换事务误清仍有效的业务错误提示。
 */
export const applyFormattedJson = (view: EditorView, formatted: string): void => {
  applyFormattedJsonChanges(view, formatted, (whitespaceChanges) => {
    const effects: StateEffect<unknown>[] = [];
    const mappedErrorLines = collectMappedErrorLines(view, whitespaceChanges);
    if (mappedErrorLines) {
      effects.push(setErrorLinesEffect.of(mappedErrorLines));
    }
    const prevExternal = view.state.field(externalDiagnosticsField);
    if (prevExternal.length > 0) {
      const mappedExternal = mapDiagnosticsAcrossChanges(
        prevExternal,
        whitespaceChanges,
        formatted.length,
        false,
      );
      effects.push(
        setExternalDiagnosticsEffect.of(mappedExternal),
        ...extractDiagnosticEffects(view.state, mappedExternal),
      );
    }
    return effects;
  });
};

export interface ICreateEditorViewOptions {
  parent: HTMLElement
  doc: string
  language: CodeEditorLanguage
  readOnly: boolean
  theme: CodeEditorTheme
  fontSize: number
  lineHeight: number
  glyphMargin: boolean
  phrases: Record<string, string>
  compartments: ICodeEditorCompartments
  onUpdate: (update: ViewUpdate) => void
}

/** 创建 CodeMirror 6 EditorView 实例 */
export const createCodeEditorView = (options: ICreateEditorViewOptions): EditorView => {
  const {
    parent,
    doc,
    language,
    readOnly,
    theme,
    fontSize,
    lineHeight,
    glyphMargin,
    phrases,
    compartments,
    onUpdate,
  } = options;

  const state = EditorState.create({
    doc,
    extensions: [
      compartments.glyphMargin.of(createErrorGutterExtension(glyphMargin)),
      lineNumbers(),
      highlightActiveLineGutter(),
      highlightSpecialChars(),
      compartments.history.of(history()),
      foldGutter(),
      drawSelection(),
      dropCursor(),
      EditorState.allowMultipleSelections.of(true),
      indentOnInput(),
      bracketMatching(),
      closeBrackets(),
      highlightActiveLine(),
      highlightSelectionMatches(),
      indentGuidesExtension,
      search({
        top: true,
        createPanel: createCustomSearchPanel,
      }),
      keymap.of([
        ...closeBracketsKeymap,
        ...defaultKeymap,
        ...searchKeymap,
        {
          key: 'Ctrl-h',
          mac: 'Cmd-Alt-f',
          run: openReplacePanel,
          scope: 'editor search-panel',
          preventDefault: true,
        },
        ...historyKeymap,
        ...foldKeymap,
        indentWithTab,
      ]),
      errorLineDecorationsField,
      errorGutterMarkersField,
      externalDiagnosticsField,
      externalDiagnosticsLinter,
      compartments.language.of(createLanguageExtension(language, readOnly)),
      compartments.readOnly.of(EditorState.readOnly.of(readOnly)),
      compartments.theme.of(createEditorTheme(theme)),
      compartments.font.of(createFontTheme(fontSize, lineHeight)),
      compartments.phrases.of(EditorState.phrases.of(phrases)),
      compartments.lineWrapping.of(shouldEnableLineWrapping(doc) ? EditorView.lineWrapping : []),
      createAutoLineWrappingExtender(compartments.lineWrapping),
      EditorView.updateListener.of(onUpdate),
    ],
  });

  return new EditorView({
    state,
    parent,
  });
};

export {
  EditorSelection,
  EditorState,
  EditorView,
  closeSearchPanel,
  createEditorTheme,
  createFontTheme,
  forEachDiagnostic,
  forceLinting,
  formatJsonContent,
  openSearchPanel,
  searchPanelOpen,
  setDiagnostics,
};
