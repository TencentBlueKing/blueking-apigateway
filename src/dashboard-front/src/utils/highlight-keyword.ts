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

import { escapeRegExp } from 'lodash-es';

export interface IHighlightSegment {
  /** 片段文本，命中片段保留原文大小写 */
  text: string
  /** 是否为命中的关键字片段 */
  highlight: boolean
}

/**
 * 按搜索关键字拆分文本片段，渲染层只需决定命中片段的标签与样式（如 strong / em）
 * - 大小写不敏感、全局匹配
 * - 关键字中的正则元字符经 escapeRegExp 转义，避免 SyntaxError 与误匹配
 * - 未命中时返回单个非高亮片段，保持与原文一致
 * - 预检统一使用 toLowerCase，与列表筛选的 includes 规则保持一致（避免 locale 差异导致“能筛出但不高亮”）
 */
export const splitByKeyword = (text: string, keyword: string): IHighlightSegment[] => {
  if (!keyword || !text.toLowerCase().includes(keyword.toLowerCase())) {
    return [{
      text,
      highlight: false,
    }];
  }

  const pattern = new RegExp(`(${escapeRegExp(keyword)})`, 'gi');
  const segments: IHighlightSegment[] = [];
  let lastIndex = 0;

  for (const match of text.matchAll(pattern)) {
    const index = match.index ?? 0;
    if (index > lastIndex) {
      segments.push({
        text: text.slice(lastIndex, index),
        highlight: false,
      });
    }
    segments.push({
      text: match[0],
      highlight: true,
    });
    lastIndex = index + match[0].length;
  }

  if (lastIndex < text.length) {
    segments.push({
      text: text.slice(lastIndex),
      highlight: false,
    });
  }

  return segments;
};
