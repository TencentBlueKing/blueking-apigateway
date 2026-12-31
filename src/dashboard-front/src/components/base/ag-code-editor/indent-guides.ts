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

import { getIndentUnit } from '@codemirror/language';
import { RangeSetBuilder, type Text } from '@codemirror/state';
import {
  Decoration,
  type DecorationSet,
  type EditorView,
  ViewPlugin,
  type ViewUpdate,
} from '@codemirror/view';

// CodeMirror 默认 .cm-line 左内边距为 6px，缩进参考线从该偏移起按字符宽度（ch）对齐
const LINE_PADDING_LEFT_PX = 6;
// 限制向上/向下扫描空行与活动缩进块的最大行数，避免超大文档移动光标时阻塞主线程
const MAX_SCAN_LINES = 500;
// 单行最多渲染的参考线层级上限，防止极端深层嵌套生成过长 CSS 字符串
const MAX_INDENT_LEVELS = 32;

export interface IActiveIndentBlock {
  startLine: number
  endLine: number
  /** 0-based 参考线索引（0 表示第 1 级缩进线） */
  guideIndex: number
}

/** 计算单行行首空白对应的视觉列宽（兼容空格与 Tab） */
export const countLeadingColumns = (lineText: string, tabSize: number): number => {
  const safeTabSize = Math.max(tabSize, 1);
  let columns = 0;
  for (let i = 0; i < lineText.length; i += 1) {
    const ch = lineText.charCodeAt(i);
    if (ch === 32) {
      columns += 1;
    }
    else if (ch === 9) {
      columns += safeTabSize - (columns % safeTabSize);
    }
    else {
      break;
    }
  }
  return columns;
};

const isBlankLine = (text: string): boolean => text.trim().length === 0;

const getLineIndentLevel = (text: string, indentUnit: number, tabSize: number): number => (
  Math.min(Math.floor(countLeadingColumns(text, tabSize) / indentUnit), MAX_INDENT_LEVELS)
);

const findNearestNonBlankLevel = (
  doc: Text,
  fromLine: number,
  step: -1 | 1,
  indentUnit: number,
  tabSize: number,
): number => {
  let scanned = 0;
  for (let lineNo = fromLine + step; lineNo >= 1 && lineNo <= doc.lines && scanned < MAX_SCAN_LINES; lineNo += step) {
    scanned += 1;
    const text = doc.line(lineNo).text;
    if (!isBlankLine(text)) {
      return getLineIndentLevel(text, indentUnit, tabSize);
    }
  }
  return 0;
};

/** 计算指定行区间内各行的缩进级数（空行继承上下最近非空行的较小缩进级数以保持线条连续） */
export const computeLineIndentLevels = (
  doc: Text,
  startLine: number,
  endLine: number,
  indentUnit: number,
  tabSize: number,
): Map<number, number> => {
  const result = new Map<number, number>();
  const safeIndentUnit = Math.max(indentUnit, 1);
  const clampedStart = Math.max(startLine, 1);
  const clampedEnd = Math.min(endLine, doc.lines);

  for (let lineNo = clampedStart; lineNo <= clampedEnd; lineNo += 1) {
    const text = doc.line(lineNo).text;
    if (!isBlankLine(text)) {
      const level = getLineIndentLevel(text, safeIndentUnit, tabSize);
      if (level > 0) {
        result.set(lineNo, level);
      }
      continue;
    }
    const prevLevel = findNearestNonBlankLevel(doc, lineNo, -1, safeIndentUnit, tabSize);
    const nextLevel = findNearestNonBlankLevel(doc, lineNo, 1, safeIndentUnit, tabSize);
    const inherited = Math.min(prevLevel, nextLevel);
    if (inherited > 0) {
      result.set(lineNo, inherited);
    }
  }

  return result;
};

/** 计算当前光标所处的活动缩进块范围及需高亮的参考线索引 */
export const findActiveIndentBlock = (
  doc: Text,
  cursorLineNo: number,
  indentUnit: number,
  tabSize: number,
): IActiveIndentBlock | null => {
  if (cursorLineNo < 1 || cursorLineNo > doc.lines) {
    return null;
  }
  const safeIndentUnit = Math.max(indentUnit, 1);
  const currentText = doc.line(cursorLineNo).text;
  const currentIsBlank = isBlankLine(currentText);

  let targetLevel = currentIsBlank
    ? Math.min(
      findNearestNonBlankLevel(doc, cursorLineNo, -1, safeIndentUnit, tabSize),
      findNearestNonBlankLevel(doc, cursorLineNo, 1, safeIndentUnit, tabSize),
    )
    : getLineIndentLevel(currentText, safeIndentUnit, tabSize);

  let anchorLine = cursorLineNo;
  // 光标停留在块头（如 `paths:` 或 `info:`）时，高亮其紧邻子块的参考线
  if (!currentIsBlank && cursorLineNo < doc.lines) {
    const nextNonBlankLevel = findNearestNonBlankLevel(doc, cursorLineNo, 1, safeIndentUnit, tabSize);
    if (nextNonBlankLevel > targetLevel) {
      targetLevel = targetLevel + 1;
      anchorLine = cursorLineNo + 1;
    }
  }

  if (targetLevel < 1) {
    return null;
  }

  let startLine = anchorLine;
  let upScanned = 0;
  for (let lineNo = anchorLine - 1; lineNo >= 1 && upScanned < MAX_SCAN_LINES; lineNo -= 1) {
    upScanned += 1;
    const text = doc.line(lineNo).text;
    if (isBlankLine(text)) {
      startLine = lineNo;
      continue;
    }
    if (getLineIndentLevel(text, safeIndentUnit, tabSize) < targetLevel) {
      break;
    }
    startLine = lineNo;
  }

  let endLine = anchorLine;
  let downScanned = 0;
  for (let lineNo = anchorLine + 1; lineNo <= doc.lines && downScanned < MAX_SCAN_LINES; lineNo += 1) {
    downScanned += 1;
    const text = doc.line(lineNo).text;
    if (isBlankLine(text)) {
      continue;
    }
    if (getLineIndentLevel(text, safeIndentUnit, tabSize) < targetLevel) {
      break;
    }
    endLine = lineNo;
  }

  return {
    startLine,
    endLine,
    guideIndex: targetLevel - 1,
  };
};

const decorationCache = new Map<string, Decoration>();

/** 按缩进层级与高亮索引生成并缓存行背景参考线装饰 */
export const getIndentGuideDecoration = (
  levels: number,
  indentUnit: number,
  activeIndex: number | null,
): Decoration => {
  const safeLevels = Math.min(Math.max(Math.trunc(levels), 1), MAX_INDENT_LEVELS);
  const safeUnit = Math.max(indentUnit, 1);
  const cacheKey = `${safeLevels}:${safeUnit}:${activeIndex ?? -1}`;
  const cached = decorationCache.get(cacheKey);
  if (cached) {
    return cached;
  }

  const images: string[] = [];
  const positions: string[] = [];
  const sizes: string[] = [];

  for (let i = 0; i < safeLevels; i += 1) {
    const colorVar = i === activeIndex
      ? 'var(--cm-indent-guide-active-color)'
      : 'var(--cm-indent-guide-color)';
    images.push(`linear-gradient(to right, ${colorVar}, ${colorVar})`);
    positions.push(`calc(${LINE_PADDING_LEFT_PX}px + ${i * safeUnit}ch) 0`);
    sizes.push('1px 100%');
  }

  const decoration = Decoration.line({
    class: 'cm-ag-indent-guides',
    attributes: {
      style: `background-image:${images.join(',')};background-position:${positions.join(',')};background-size:${sizes.join(',')};background-repeat:no-repeat;`,
    },
  });
  decorationCache.set(cacheKey, decoration);
  return decoration;
};

const buildVisibleDecorations = (view: EditorView): DecorationSet => {
  const { doc, selection, tabSize } = view.state;
  const indentUnit = Math.max(getIndentUnit(view.state), 1);
  const cursorLineNo = doc.lineAt(selection.main.head).number;
  const activeBlock = findActiveIndentBlock(doc, cursorLineNo, indentUnit, tabSize);

  const builder = new RangeSetBuilder<Decoration>();
  let lastProcessedLine = 0;

  for (const { from, to } of view.visibleRanges) {
    const startLine = Math.max(doc.lineAt(from).number, lastProcessedLine + 1);
    const endLine = doc.lineAt(to).number;
    if (startLine > endLine) {
      continue;
    }

    const levels = computeLineIndentLevels(doc, startLine, endLine, indentUnit, tabSize);
    for (let lineNo = startLine; lineNo <= endLine; lineNo += 1) {
      const level = levels.get(lineNo);
      if (!level) {
        continue;
      }
      const activeIndex = activeBlock
        && lineNo >= activeBlock.startLine
        && lineNo <= activeBlock.endLine
        && activeBlock.guideIndex < level
        ? activeBlock.guideIndex
        : null;
      const line = doc.line(lineNo);
      builder.add(line.from, line.from, getIndentGuideDecoration(level, indentUnit, activeIndex));
    }
    lastProcessedLine = endLine;
  }

  return builder.finish();
};

/** CodeMirror 6 缩进参考线扩展（仅渲染可见视口行，支持活动块高亮与动态字号缩放） */
export const indentGuidesExtension = ViewPlugin.fromClass(
  class {
    decorations: DecorationSet;

    constructor(view: EditorView) {
      this.decorations = buildVisibleDecorations(view);
    }

    update(update: ViewUpdate) {
      if (update.docChanged || update.viewportChanged || update.selectionSet) {
        this.decorations = buildVisibleDecorations(update.view);
      }
    }
  },
  {
    decorations: plugin => plugin.decorations,
  },
);
