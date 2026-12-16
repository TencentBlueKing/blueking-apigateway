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

import type { MarkdownFormatAction } from './types';

export interface ITextSelectionResult {
  value: string
  selectionStart: number
  selectionEnd: number
}

export interface IMarkdownActionLabels {
  bold: string
  italic: string
  header: string
  underline: string
  strikethrough: string
  mark: string
  quote: string
  ol: string
  ul: string
  linkText: string
  imageAlt: string
  code: string
  col1: string
  col2: string
  col3: string
  content: string
}

/**
 * 统一计算 [start, end) 选区覆盖的完整行范围：
 * 当选区终点恰好落在下一行行首（前一字符为换行符）时，不将未选中的下一行纳入范围。
 */
const getSelectedLineRange = (text: string, start: number, end: number) => {
  const lineStart = text.lastIndexOf('\n', Math.max(0, start - 1)) + 1;
  const effectiveEnd = end > start && text[end - 1] === '\n' ? end - 1 : end;
  const nextNewline = text.indexOf('\n', effectiveEnd);
  const lineEnd = nextNewline === -1 ? text.length : nextNewline;
  return {
    lineStart,
    lineEnd,
  };
};

const wrapSelection = (
  text: string,
  start: number,
  end: number,
  prefix: string,
  suffix: string,
  placeholder: string,
): ITextSelectionResult => {
  const selected = text.slice(start, end);
  const inner = selected || placeholder;
  const value = `${text.slice(0, start)}${prefix}${inner}${suffix}${text.slice(end)}`;
  const nextStart = start + prefix.length;
  return {
    value,
    selectionStart: nextStart,
    selectionEnd: nextStart + inner.length,
  };
};

const prefixSelectedLines = (
  text: string,
  start: number,
  end: number,
  buildPrefix: (lineIndex: number) => string,
  placeholder: string,
): ITextSelectionResult => {
  const { lineStart, lineEnd } = getSelectedLineRange(text, start, end);
  const block = text.slice(lineStart, lineEnd);

  if (!block) {
    const prefix = buildPrefix(0);
    const inserted = `${prefix}${placeholder}`;
    const value = `${text.slice(0, lineStart)}${inserted}${text.slice(lineEnd)}`;
    return {
      value,
      selectionStart: lineStart + prefix.length,
      selectionEnd: lineStart + inserted.length,
    };
  }

  const lines = block.split('\n');
  const prefixed = lines.map((line, index) => `${buildPrefix(index)}${line}`).join('\n');
  const value = `${text.slice(0, lineStart)}${prefixed}${text.slice(lineEnd)}`;
  return {
    value,
    selectionStart: lineStart,
    selectionEnd: lineStart + prefixed.length,
  };
};

const insertBlockSnippet = (
  text: string,
  start: number,
  end: number,
  snippet: string,
  highlightOffset: number,
  highlightLength: number,
): ITextSelectionResult => {
  const before = text.slice(0, start);
  const after = text.slice(end);
  const needLeadingBreak = before.length > 0 && !before.endsWith('\n');
  const needTrailingBreak = after.length > 0 && !after.startsWith('\n');
  const leading = needLeadingBreak ? '\n' : '';
  const trailing = needTrailingBreak ? '\n' : '';
  const value = `${before}${leading}${snippet}${trailing}${after}`;
  const selectionStart = before.length + leading.length + highlightOffset;
  return {
    value,
    selectionStart,
    selectionEnd: selectionStart + highlightLength,
  };
};

/**
 * 插入符合 CommonMark HTML Block 规范的对齐块：
 * 开标签后保留空行，确保内部已有 Markdown 语法（如加粗、链接、列表）在预览与保存后均能正常解析。
 */
const wrapAlignBlock = (
  text: string,
  start: number,
  end: number,
  align: 'left' | 'center' | 'right',
  placeholder: string,
): ITextSelectionResult => {
  const body = text.slice(start, end) || placeholder;
  const openTag = `<div align="${align}">\n\n`;
  const snippet = `${openTag}${body}\n\n</div>`;
  return insertBlockSnippet(text, start, end, snippet, openTag.length, body.length);
};

/** 对给定选区应用 Markdown 格式化动作并返回新文本与光标区间 */
export const applyToolbarAction = (
  text: string,
  start: number,
  end: number,
  action: MarkdownFormatAction,
  labels: IMarkdownActionLabels,
): ITextSelectionResult => {
  const safeStart = Math.max(0, Math.min(start, text.length));
  const safeEnd = Math.max(safeStart, Math.min(end, text.length));

  switch (action) {
    case 'bold':
      return wrapSelection(text, safeStart, safeEnd, '**', '**', labels.bold);
    case 'italic':
      return wrapSelection(text, safeStart, safeEnd, '*', '*', labels.italic);
    case 'header':
      return prefixSelectedLines(text, safeStart, safeEnd, () => '## ', labels.header);
    case 'underline':
      return wrapSelection(text, safeStart, safeEnd, '<u>', '</u>', labels.underline);
    case 'strikethrough':
      return wrapSelection(text, safeStart, safeEnd, '~~', '~~', labels.strikethrough);
    case 'mark':
      return wrapSelection(text, safeStart, safeEnd, '<mark>', '</mark>', labels.mark);
    case 'quote':
      return prefixSelectedLines(text, safeStart, safeEnd, () => '> ', labels.quote);
    case 'ol':
      return prefixSelectedLines(text, safeStart, safeEnd, idx => `${idx + 1}. `, labels.ol);
    case 'ul':
      return prefixSelectedLines(text, safeStart, safeEnd, () => '- ', labels.ul);
    case 'link': {
      const selected = text.slice(safeStart, safeEnd) || labels.linkText;
      const prefix = `[${selected}](`;
      const url = 'https://';
      const value = `${text.slice(0, safeStart)}${prefix}${url})${text.slice(safeEnd)}`;
      const nextStart = safeStart + prefix.length;
      return {
        value,
        selectionStart: nextStart,
        selectionEnd: nextStart + url.length,
      };
    }
    case 'image': {
      const selected = text.slice(safeStart, safeEnd) || labels.imageAlt;
      const prefix = `![${selected}](`;
      const url = 'https://';
      const value = `${text.slice(0, safeStart)}${prefix}${url})${text.slice(safeEnd)}`;
      const nextStart = safeStart + prefix.length;
      return {
        value,
        selectionStart: nextStart,
        selectionEnd: nextStart + url.length,
      };
    }
    case 'code': {
      const selected = text.slice(safeStart, safeEnd);
      if (selected && !selected.includes('\n')) {
        return wrapSelection(text, safeStart, safeEnd, '`', '`', labels.code);
      }
      const body = selected || labels.code;
      const snippet = `\`\`\`\n${body}\n\`\`\``;
      return insertBlockSnippet(text, safeStart, safeEnd, snippet, 4, body.length);
    }
    case 'table': {
      const snippet = [
        `| ${labels.col1} | ${labels.col2} | ${labels.col3} |`,
        '| --- | --- | --- |',
        `| ${labels.content} | ${labels.content} | ${labels.content} |`,
      ].join('\n');
      return insertBlockSnippet(text, safeStart, safeEnd, snippet, 2, labels.col1.length);
    }
    case 'alignleft':
      return wrapAlignBlock(text, safeStart, safeEnd, 'left', labels.content);
    case 'aligncenter':
      return wrapAlignBlock(text, safeStart, safeEnd, 'center', labels.content);
    case 'alignright':
      return wrapAlignBlock(text, safeStart, safeEnd, 'right', labels.content);
  }
};

/** 处理 Tab / Shift+Tab 缩进与反缩进 */
export const applyTabIndent = (
  text: string,
  start: number,
  end: number,
  tabSize = 4,
  outdent = false,
): ITextSelectionResult => {
  const safeStart = Math.max(0, Math.min(start, text.length));
  const safeEnd = Math.max(safeStart, Math.min(end, text.length));
  const spaces = ' '.repeat(Math.max(1, tabSize));

  if (!outdent && safeStart === safeEnd) {
    const value = `${text.slice(0, safeStart)}${spaces}${text.slice(safeEnd)}`;
    const cursor = safeStart + spaces.length;
    return {
      value,
      selectionStart: cursor,
      selectionEnd: cursor,
    };
  }

  const { lineStart, lineEnd } = getSelectedLineRange(text, safeStart, safeEnd);
  const lines = text.slice(lineStart, lineEnd).split('\n');

  let firstLineDelta = 0;
  let totalDelta = 0;

  const updatedLines = lines.map((line, idx) => {
    if (!outdent) {
      if (idx === 0) firstLineDelta = spaces.length;
      totalDelta += spaces.length;
      return `${spaces}${line}`;
    }

    if (line.startsWith('\t')) {
      if (idx === 0) firstLineDelta = -1;
      totalDelta -= 1;
      return line.slice(1);
    }

    let leadingSpaces = 0;
    while (leadingSpaces < spaces.length && line[leadingSpaces] === ' ') {
      leadingSpaces += 1;
    }
    if (idx === 0) firstLineDelta = -leadingSpaces;
    totalDelta -= leadingSpaces;
    return line.slice(leadingSpaces);
  });

  const value = `${text.slice(0, lineStart)}${updatedLines.join('\n')}${text.slice(lineEnd)}`;
  return {
    value,
    selectionStart: Math.max(lineStart, safeStart + firstLineDelta),
    selectionEnd: Math.max(lineStart, safeEnd + totalDelta),
  };
};

export interface IHistoryEntry {
  value: string
  selectionStart: number
  selectionEnd: number
}

export interface IHistoryPushOptions {
  /** 是否允许在短时间窗口内与上一条连续输入合并（仅普通连续键入/退格开启） */
  coalesce?: boolean
  /** 写入时间戳（ms），默认取 Date.now()，便于单元测试可控校验 */
  timestamp?: number
}

export interface IHistoryStack {
  push: (entry: IHistoryEntry, options?: IHistoryPushOptions) => void
  undo: () => IHistoryEntry | null
  redo: () => IHistoryEntry | null
  canUndo: () => boolean
  canRedo: () => boolean
  reset: (initialValue: string) => void
  current: () => IHistoryEntry
}

const DEFAULT_COALESCE_WINDOW_MS = 300;

const createDefaultEntry = (value: string): IHistoryEntry => ({
  value,
  selectionStart: value.length,
  selectionEnd: value.length,
});

const getSingleCharDirection = (prev: IHistoryEntry, next: IHistoryEntry): 'insert' | 'delete' | null => {
  const delta = next.value.length - prev.value.length;
  if (delta === 1) {
    const insertedChar = next.value[next.selectionStart - 1] ?? '';
    return insertedChar && !/\s/.test(insertedChar) ? 'insert' : null;
  }
  if (delta === -1) {
    const removedChar = prev.value[next.selectionStart] ?? '';
    return removedChar && !/\s/.test(removedChar) ? 'delete' : null;
  }
  return null;
};

/** 创建带选区记忆与输入合并窗口的有界编辑历史栈，用于工具栏与快捷键撤销/重做 */
export const createHistoryStack = (
  initialValue = '',
  maxSize = 100,
  coalesceWindowMs = DEFAULT_COALESCE_WINDOW_MS,
): IHistoryStack => {
  let stack: IHistoryEntry[] = [createDefaultEntry(initialValue)];
  let index = 0;
  let lastPushAt = 0;
  let lastCoalesceDirection: 'insert' | 'delete' | null = null;

  return {
    push(entry: IHistoryEntry, options?: IHistoryPushOptions) {
      const currentEntry = stack[index];
      if (currentEntry.value === entry.value) {
        stack[index] = { ...entry };
        return;
      }

      const timestamp = options?.timestamp ?? Date.now();
      const canCoalesce = Boolean(options?.coalesce);
      const direction = canCoalesce ? getSingleCharDirection(currentEntry, entry) : null;
      const hasRedoBranch = index < stack.length - 1;

      if (hasRedoBranch) {
        stack = stack.slice(0, index + 1);
      }

      if (
        !hasRedoBranch
        && canCoalesce
        && direction !== null
        && direction === lastCoalesceDirection
        && index > 0
        && timestamp - lastPushAt <= coalesceWindowMs
      ) {
        stack[index] = { ...entry };
        lastPushAt = timestamp;
        return;
      }

      stack.push({ ...entry });
      if (stack.length > maxSize) {
        stack.shift();
      }
      else {
        index += 1;
      }
      lastPushAt = timestamp;
      lastCoalesceDirection = canCoalesce ? direction : null;
    },
    undo() {
      if (index <= 0) {
        return null;
      }
      index -= 1;
      lastCoalesceDirection = null;
      return { ...stack[index] };
    },
    redo() {
      if (index >= stack.length - 1) {
        return null;
      }
      index += 1;
      lastCoalesceDirection = null;
      return { ...stack[index] };
    },
    canUndo: () => index > 0,
    canRedo: () => index < stack.length - 1,
    reset(initial: string) {
      stack = [createDefaultEntry(initial)];
      index = 0;
      lastPushAt = 0;
      lastCoalesceDirection = null;
    },
    current: () => ({ ...stack[index] }),
  };
};
