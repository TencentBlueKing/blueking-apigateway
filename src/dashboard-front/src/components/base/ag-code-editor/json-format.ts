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

import { ChangeSet, type ChangeSpec, type StateEffect } from '@codemirror/state';
import { EditorView } from '@codemirror/view';

const isJsonWhitespace = (code: number): boolean => (
  code === 32 || code === 9 || code === 10 || code === 13
);

const isJsonDelimiter = (code: number): boolean => (
  isJsonWhitespace(code)
  || code === 123 // {
  || code === 125 // }
  || code === 91 // [
  || code === 93 // ]
  || code === 58 // :
  || code === 44 // ,
);

const skipJsonWhitespace = (content: string, index: number): number => {
  let cursor = index;
  while (cursor < content.length && isJsonWhitespace(content.charCodeAt(cursor))) {
    cursor += 1;
  }
  return cursor;
};

/**
 * 格式化合法 JSON 字符串（默认 2 空格缩进），仅重写空白与换行，原样保留原始字面量 token
 * （避免经由 JS Number 重建导致 64 位整数精度丢失或超大指数变为 null）；解析失败时返回 null。
 */
export const formatJsonContent = (content: string, indentUnit = '  '): string | null => {
  if (!content.trim()) {
    return null;
  }
  try {
    JSON.parse(content);
  }
  catch {
    return null;
  }

  const out: string[] = [];
  let indent = 0;
  let i = skipJsonWhitespace(content, 0);

  while (i < content.length) {
    const code = content.charCodeAt(i);
    if (isJsonWhitespace(code)) {
      i = skipJsonWhitespace(content, i + 1);
      continue;
    }

    // 字符串字面量：完整保留原文与转义序列
    if (code === 34) {
      const start = i;
      i += 1;
      while (i < content.length) {
        const ch = content.charCodeAt(i);
        if (ch === 92) {
          i += 2;
          continue;
        }
        i += 1;
        if (ch === 34) {
          break;
        }
      }
      out.push(content.slice(start, i));
      continue;
    }

    // 对象与数组起始符：空对象 {} / 空数组 [] 保持紧凑不折行
    if (code === 123 || code === 91) {
      const expectedClose = code === 123 ? 125 : 93;
      const next = skipJsonWhitespace(content, i + 1);
      if (next < content.length && content.charCodeAt(next) === expectedClose) {
        out.push(code === 123 ? '{}' : '[]');
        i = next + 1;
        continue;
      }
      indent += 1;
      out.push(content[i], '\n', indentUnit.repeat(indent));
      i += 1;
      continue;
    }

    if (code === 125 || code === 93) {
      indent = Math.max(indent - 1, 0);
      out.push('\n', indentUnit.repeat(indent), content[i]);
      i += 1;
      continue;
    }

    if (code === 44) {
      out.push(',\n', indentUnit.repeat(indent));
      i += 1;
      continue;
    }

    if (code === 58) {
      out.push(': ');
      i += 1;
      continue;
    }

    // 数值 / true / false / null：原样保留原始 token
    const start = i;
    while (i < content.length && !isJsonDelimiter(content.charCodeAt(i))) {
      i += 1;
    }
    out.push(content.slice(start, i));
  }

  return out.join('');
};

// 对比格式化前后的 JSON（两者仅空白不同），返回用于映射光标、滚动锚点与外部诊断位置的变更集
export const diffJsonWhitespace = (source: string, formatted: string): ChangeSet => {
  const changes: ChangeSpec[] = [];
  let sourceIndex = 0;
  let formattedIndex = 0;
  while (sourceIndex < source.length) {
    const sourceEnd = skipJsonWhitespace(source, sourceIndex);
    const formattedEnd = skipJsonWhitespace(formatted, formattedIndex);
    const insert = formatted.slice(formattedIndex, formattedEnd);
    if (source.slice(sourceIndex, sourceEnd) !== insert) {
      changes.push({
        from: sourceIndex,
        to: sourceEnd,
        insert,
      });
    }
    // 跨过两侧相同的非空白字符
    sourceIndex = sourceEnd + 1;
    formattedIndex = formattedEnd + 1;
  }
  return ChangeSet.of(changes, source.length);
};

/**
 * 写入 JSON 格式化结果：可撤销，且光标、可视区域与可选的附加状态（如外部诊断）停留在原内容上。
 * 逐处提交空白改动在压缩单行 JSON 上是平方级开销，因此整体替换文本，变更集用于精确映射位置。
 */
export const applyFormattedJsonChanges = (
  view: EditorView,
  formatted: string,
  buildMappedEffects?: (whitespaceChanges: ChangeSet) => readonly StateEffect<unknown>[],
): void => {
  const { state } = view;
  const whitespaceChanges = diffJsonWhitespace(state.doc.toString(), formatted);

  // 以光标为锚点（不可见时取可视区域左上角的字符），格式化后保持锚点的屏幕高度不变
  const viewportRect = view.scrollDOM.getBoundingClientRect();
  let anchor = state.selection.main.head;
  let anchorRect = view.coordsAtPos(anchor);
  if (!anchorRect || anchorRect.top < viewportRect.top || anchorRect.bottom > viewportRect.bottom) {
    anchor = view.posAtCoords({
      x: viewportRect.left,
      y: viewportRect.top,
    }, false);
    anchorRect = view.coordsAtPos(anchor);
  }

  const mappedEffects = buildMappedEffects?.(whitespaceChanges) ?? [];
  view.dispatch({
    changes: {
      from: 0,
      to: state.doc.length,
      insert: formatted,
    },
    selection: state.selection.map(whitespaceChanges, 1),
    effects: mappedEffects.length > 0 ? mappedEffects : undefined,
  });
  // CodeMirror 按更新前的文档长度裁剪滚动目标，需在内容写入后单独派发
  view.dispatch({
    effects: EditorView.scrollIntoView(whitespaceChanges.mapPos(anchor, 1), {
      y: 'start',
      yMargin: anchorRect ? anchorRect.top - viewportRect.top : 0,
    }),
  });
};
