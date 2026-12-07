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

import { defineComponent, ref } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/stores', () => ({
  useGateway: () => ({ apigwId: 42 }),
}));

import { useQueryList } from '@/hooks/use-query-list';

interface IDemoRow {
  id: number
  name: string
}

interface IDemoQuery {
  offset: number
  limit: number
  keyword?: string
}

function mountComposable<TResult>(setupFn: () => TResult) {
  let result!: TResult;
  const Host = defineComponent({
    setup() {
      result = setupFn();
      return () => null;
    },
  });
  const wrapper = mount(Host);
  return {
    result,
    wrapper,
  };
}

describe('hooks/use-query-list', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it('可接受具名强类型参数的 API 函数（满足函数参数逆变）并按分页与筛选条件请求数据', async () => {
    // 明确使用具体参数签名的 API 函数，验证在 strictFunctionTypes 下可无断言传入
    const fetchWithGateway = vi.fn(
      async (_gatewayId: number, _params: IDemoQuery): Promise<{
        count: number
        results: IDemoRow[]
      }> => ({
        count: 2,
        results: [
          {
            id: 1,
            name: 'res-a',
          },
          {
            id: 2,
            name: 'res-b',
          },
        ],
      }),
    );

    const filterData = ref({ keyword: 'res' });
    const { result: composable, wrapper } = mountComposable(() => useQueryList<IDemoRow, { keyword: string }>({
      apiMethod: fetchWithGateway,
      filterData,
      immediate: true,
    }));

    await flushPromises();

    expect(fetchWithGateway).toHaveBeenCalledWith(42, {
      offset: 0,
      limit: 10,
      keyword: 'res',
    });
    expect(composable.tableData.value).toHaveLength(2);
    expect(composable.pagination.value.count).toBe(2);
    expect(composable.pagination.value.abnormal).toBe(false);

    wrapper.unmount();
  });

  it('needApigwId 为 false 时跳过网关 ID 传参，并在请求失败时标记异常状态', async () => {
    const fetchGlobal = vi.fn(
      async (_params: IDemoQuery): Promise<{
        count: number
        results: IDemoRow[]
      }> => Promise.reject(new Error('network error')),
    );

    const { result: composable, wrapper } = mountComposable(() => useQueryList<IDemoRow>({
      apiMethod: fetchGlobal,
      needApigwId: false,
      immediate: false,
    }));

    await composable.getList();

    expect(fetchGlobal).toHaveBeenCalledWith({
      offset: 0,
      limit: 10,
    });
    expect(composable.tableData.value).toEqual([]);
    expect(composable.pagination.value.abnormal).toBe(true);

    wrapper.unmount();
  });
});
