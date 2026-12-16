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

import { ref } from 'vue';
import { describe, expect, it } from 'vitest';
import type { ISearchItem, ISearchValue } from 'bkui-vue/lib/search-select/utils';
import { handleTableFilterChange } from '@/utils/table-filter';

describe('utils/table-filter', () => {
  const createOptions = () => ref<ISearchItem[]>([
    {
      id: 'method',
      name: '请求方法',
      children: [
        {
          id: 'GET',
          name: 'GET',
        },
        {
          id: 'POST',
          name: 'POST',
        },
      ],
    },
    {
      id: 'status',
      name: '状态',
      children: [
        {
          id: 'active',
          name: '启用',
        },
        {
          id: 'inactive',
          name: '停用',
        },
      ],
    },
  ]);

  it('单选与多选筛选联动更新 filterData 与 searchParams，并在置空时清理对应条件', () => {
    const filterData = ref<Record<string, string | string[]>>({});
    const searchOptions = createOptions();
    const searchParams = ref<ISearchValue[]>([]);

    // 单选新增
    handleTableFilterChange({
      filterItem: { status: 'active' },
      filterData,
      searchOptions,
      searchParams,
    });
    expect(filterData.value).toEqual({ status: 'active' });
    expect(searchParams.value).toEqual([
      {
        id: 'status',
        name: '状态',
        values: [{
          id: 'active',
          name: '启用',
        }],
      },
    ]);

    // 多选新增 + 单选原地更新
    handleTableFilterChange({
      filterItem: {
        status: 'inactive',
        method: ['GET', 'POST'],
      },
      filterData,
      searchOptions,
      searchParams,
    });
    expect(filterData.value).toEqual({
      status: 'inactive',
      method: ['GET', 'POST'],
    });
    expect(searchParams.value).toHaveLength(2);
    expect(searchParams.value[0].values).toEqual([{
      id: 'inactive',
      name: '停用',
    }]);
    expect(searchParams.value[1].values).toHaveLength(2);

    // 置空单选与多选数组
    handleTableFilterChange({
      filterItem: {
        status: '',
        method: [],
      },
      filterData,
      searchOptions,
      searchParams,
    });
    expect(filterData.value).toEqual({});
    expect(searchParams.value).toEqual([]);
  });
});
