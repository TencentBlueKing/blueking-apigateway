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

import type { ISpan } from '@/types/trace';
import type { TNil } from '@/components/mcp/trace-view/typings';

export type RowState = {
  bgColorIndex?: number
  isDetail: boolean
  span: ISpan
  spanIndex: number
};

export const DEFAULT_HEIGHTS = {
  bar: 28,
  detail: 161,
  detailWithLogs: 197,
};

/**
 * 0 1 0 1 循环，无视层级
 */
export function handleSetBgColorIndex(list: RowState[]): RowState[] {
  return list.map((item, index) => ({
    ...item,
    bgColorIndex: index % 2,
  }));
}

/**
 * 根据展开/折叠状态生成虚拟滚动行状态列表
 */
export function generateRowStates(
  spans: ISpan[] | TNil,
  childrenHiddenIDs: Set<string> | undefined,
  detailStates: Map<string, unknown> | undefined,
): RowState[] {
  if (!spans) {
    return [];
  }

  let collapseDepth = null;
  let rowStates: RowState[] = [];
  for (let i = 0; i < spans.length; i++) {
    const span = spans[i];
    const { span_id, depth } = span;
    let hidden = false;

    if (collapseDepth != null) {
      if (depth >= collapseDepth) {
        hidden = true;
      }
      else {
        collapseDepth = null;
      }
    }
    if (hidden) {
      continue;
    }
    if (childrenHiddenIDs?.has(span_id)) {
      collapseDepth = depth + 1;
    }
    rowStates.push({
      span,
      isDetail: false,
      spanIndex: i,
    });
    if (detailStates?.has(span_id)) {
      rowStates.push({
        span,
        isDetail: true,
        spanIndex: i,
      });
    }
  }

  // 纯 0 1 交替
  rowStates = handleSetBgColorIndex(rowStates);

  return rowStates;
}
