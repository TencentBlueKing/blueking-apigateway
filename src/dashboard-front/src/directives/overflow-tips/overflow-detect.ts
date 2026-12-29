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

import type { OverflowTipsContent } from './types';

const SUBPIXEL_TOLERANCE = 0.5;
const PIXEL_TOLERANCE = 1;

const parsePixel = (value: string): number => {
  const parsed = Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : 0;
};

const isClippedOverflow = (overflowValue: string): boolean => (
  overflowValue === 'hidden'
  || overflowValue === 'clip'
  || overflowValue === 'scroll'
  || overflowValue === 'auto'
);

/**
 * 使用 Range 测量元素内部文本的真实渲染宽度，用于纠正高 DPI / 缩放下的亚像素取整误差。
 */
const measureInlineContentWidth = (element: HTMLElement): number | null => {
  if (typeof document === 'undefined' || typeof document.createRange !== 'function') {
    return null;
  }
  try {
    const range = document.createRange();
    range.selectNodeContents(element);
    const rect = range.getBoundingClientRect();
    return Number.isFinite(rect.width) ? rect.width : null;
  }
  catch {
    return null;
  }
};

/**
 * 判断元素内容是否实际发生了横向或纵向截断溢出：
 * - 单行省略：结合 scrollWidth/clientWidth 与 Range 精确宽度，避免亚像素舍入误判；
 * - 多行省略（-webkit-line-clamp）：结合 overflow-y 与 scrollHeight/clientHeight 判断。
 */
export const isElementTextOverflow = (element: HTMLElement | null): boolean => {
  if (!element || !element.isConnected) {
    return false;
  }

  const rect = element.getBoundingClientRect();
  const hasLayoutBox = rect.width > 0 || rect.height > 0 || element.clientWidth > 0 || element.clientHeight > 0;
  if (!hasLayoutBox) {
    return false;
  }

  const style = window.getComputedStyle(element);
  if (style.display === 'none' || style.visibility === 'hidden') {
    return false;
  }

  // 纵向截断（仅针对可折行/多行容器，如 line-clamp-* 或固定高度多行容器；单行 nowrap 不折行，避免紧高度字体行盒差异误判）
  if (style.whiteSpace !== 'nowrap') {
    const verticalDiff = element.scrollHeight - element.clientHeight;
    if (isClippedOverflow(style.overflowY) && verticalDiff > PIXEL_TOLERANCE) {
      return true;
    }
  }

  // 横向截断（例如 truncate / white-space: nowrap + overflow-x: hidden）
  if (!isClippedOverflow(style.overflowX)) {
    return false;
  }

  const horizontalDiff = element.scrollWidth - element.clientWidth;
  if (horizontalDiff > PIXEL_TOLERANCE) {
    return true;
  }

  // 处于 [0, 1] 临界区间或依赖精确宽度时，用 Range 测量扣除内边距与边框后的可用内容宽度
  const shouldMeasureRange = style.whiteSpace === 'nowrap' || style.textOverflow === 'ellipsis';
  if (shouldMeasureRange) {
    const rangeWidth = measureInlineContentWidth(element);
    if (rangeWidth !== null && rangeWidth > 0 && rect.width > 0) {
      const paddingHorizontal = parsePixel(style.paddingLeft) + parsePixel(style.paddingRight);
      const borderHorizontal = parsePixel(style.borderLeftWidth) + parsePixel(style.borderRightWidth);
      const availableWidth = rect.width - paddingHorizontal - borderHorizontal;
      return rangeWidth - availableWidth > SUBPIXEL_TOLERANCE;
    }
  }

  return horizontalDiff > 0;
};

/**
 * 解析溢出提示的纯文本内容：
 * - 显式传入 content 时直接转为纯文本并去除首尾空白；
 * - 缺省时读取目标元素 textContent 并压缩模板缩进产生的连续空白。
 */
export const resolveOverflowTipsText = (
  element: HTMLElement,
  content?: OverflowTipsContent,
): string => {
  if (content !== undefined && content !== null) {
    const raw = typeof content === 'function' ? content() : content;
    if (raw === undefined || raw === null) {
      return '';
    }
    return String(raw).trim();
  }

  return (element.textContent ?? '').replace(/\s+/g, ' ').trim();
};
