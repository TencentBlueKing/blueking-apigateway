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

import type { ISearchSelectFilter } from '@/types/common';
import type { IMCPServerPrompt } from '@/types/mcp-server';

/** 按中英文名、标签、内容与修改人过滤 Prompt 列表 */
export const filterMcpPrompts = (
  prompts: IMCPServerPrompt[],
  filterValues: ISearchSelectFilter[],
): IMCPServerPrompt[] => {
  const searchConditions = {
    name: filterValues.find(item => item.id === 'name')?.values[0]?.id ?? '',
    content: filterValues.find(item => item.id === 'content')?.values[0]?.id ?? '',
    updated_by: filterValues.find(item => item.id === 'updated_by')?.values[0]?.id ?? '',
    labels: filterValues.find(item => item.id === 'labels')?.values.map(v => String(v.id)) ?? [],
  };
  const nameKeyword = String(searchConditions.name).toLowerCase();
  const contentKeyword = String(searchConditions.content).toLowerCase();
  const userKeyword = String(searchConditions.updated_by).toLowerCase();

  return (prompts ?? []).filter((item: IMCPServerPrompt) => {
    const { name, code, content, updated_by = '', labels = [] } = item;
    let isMatch = true;

    // 匹配中英文名
    if (nameKeyword) {
      isMatch = isMatch && (
        Boolean(name?.toLowerCase().includes(nameKeyword))
        || Boolean(code?.toLowerCase().includes(nameKeyword))
      );
    }

    // 匹配内容
    if (contentKeyword) {
      isMatch = isMatch && Boolean(content?.toLowerCase().includes(contentKeyword));
    }

    // 匹配修改人
    if (userKeyword) {
      isMatch = isMatch && Boolean(updated_by?.toLowerCase().includes(userKeyword));
    }

    // 匹配标签
    if (searchConditions?.labels?.length) {
      // 表格项的labels与搜索标签有交集则匹配
      const hasLabel = searchConditions.labels.some((label: string) => (labels as string[]).includes(label));
      isMatch = isMatch && hasLabel;
    }

    return isMatch;
  });
};
