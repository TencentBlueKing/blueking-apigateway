/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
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

import { defineComponent, nextTick } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';

interface IGatewayListParams {
  limit: number
  offset: number
  order_by?: string
  keyword?: string
  kind?: string | number
}

interface IGatewayListResponse {
  count: number
  results: Record<string, unknown>[]
}

const { getGatewayListMock, intersectionState, pushMock } = vi.hoisted(() => ({
  getGatewayListMock: vi.fn(),
  intersectionState: {
    callback: null as null | ((entries: Array<{ isIntersecting: boolean }>) => void),
  },
  pushMock: vi.fn(),
}));

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>();
  return {
    ...actual,
    useRouter: () => ({
      push: pushMock,
    }),
  };
});

vi.mock('@/services/source/gateway/gateway', () => ({
  getGatewayList: getGatewayListMock,
}));

vi.mock('@vueuse/components', () => ({
  vIntersectionObserver: {
    mounted(_el: HTMLElement, binding: { value: (entries: Array<{ isIntersecting: boolean }>) => void }) {
      intersectionState.callback = binding.value;
    },
  },
}));

vi.mock('@/components/base/ag-icon/Index.vue', () => ({
  default: { template: '<i />' },
}));

vi.mock('@/components/base/ag-table-empty/Index.vue', () => ({
  default: { template: '<div />' },
}));

import Home from '../Index.vue';

const SelectStub = defineComponent({
  name: 'BkSelectStub',

  props: {
    modelValue: {
      type: String,
      default: '',
    },
  },

  template: '<div />',
});

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return {
    promise,
    resolve,
    reject,
  };
};

const createGateway = (id: number, name: string) => ({
  id,
  name,
  display_name: name,
  kind: 0,
  status: 1,
  created_by: 'admin',
  stages: [],
  resource_count: 0,
  is_official: false,
  is_deprecated: false,
  tenant_mode: '',
  tenant_id: '',
});

const mountHome = () => {
  const pinia = createPinia();
  setActivePinia(pinia);

  return mount(Home, {
    global: {
      plugins: [pinia, i18n],
      directives: {
        'bk-tooltips': {},
        'bk-xss-html': {},
      },
      stubs: {
        BkSelect: SelectStub,
        BkInput: true,
        BkButton: true,
        BkLink: true,
        BkLoading: true,
        BkTag: true,
        BkOption: true,
      },
    },
  });
};

describe('home/Index 网关列表排序', () => {
  beforeEach(() => {
    getGatewayListMock.mockReset();
    intersectionState.callback = null;
    pushMock.mockClear();
  });

  it('旧排序请求晚返回时不覆盖最新排序结果，后续分页继续使用最新排序', async () => {
    const requests: Array<{
      params: IGatewayListParams
      deferred: ReturnType<typeof createDeferred<IGatewayListResponse>>
    }> = [];
    getGatewayListMock.mockImplementation((params: IGatewayListParams) => {
      const deferred = createDeferred<IGatewayListResponse>();
      requests.push({
        params,
        deferred,
      });
      return deferred.promise;
    });

    const wrapper = mountHome();
    await nextTick();

    // 首次加载默认排序
    intersectionState.callback!([{ isIntersecting: true }]);
    expect(requests).toHaveLength(1);
    expect(requests[0].params.order_by).toBe('-updated_time');
    requests[0].deferred.resolve({
      count: 1,
      results: [createGateway(1, 'default-gw')],
    });
    await flushPromises();
    expect(wrapper.text()).toContain('default-gw');

    const orderingSelect = wrapper.findAllComponents(SelectStub)[1];

    // 先切换到创建时间，再切换到字母排序
    orderingSelect.vm.$emit('update:modelValue', '-created_time');
    orderingSelect.vm.$emit('change');
    await nextTick();
    expect(requests).toHaveLength(2);
    expect(requests[1].params.order_by).toBe('-created_time');

    orderingSelect.vm.$emit('update:modelValue', 'name');
    orderingSelect.vm.$emit('change');
    await nextTick();
    expect(requests).toHaveLength(3);
    expect(requests[2].params.order_by).toBe('name');
    const { limit } = requests[2].params;

    // 最新排序请求先返回
    requests[2].deferred.resolve({
      count: limit + 1,
      results: [createGateway(20, 'b-gw')],
    });
    await flushPromises();
    expect(wrapper.text()).toContain('b-gw');

    // 旧排序请求晚返回，应被忽略
    requests[1].deferred.resolve({
      count: 1,
      results: [createGateway(10, 'a-gw')],
    });
    await flushPromises();
    expect(wrapper.text()).not.toContain('a-gw');
    expect(wrapper.text()).toContain('b-gw');

    // 加载更多仍沿用最新排序，且基于最新列表追加
    intersectionState.callback!([{ isIntersecting: true }]);
    expect(requests).toHaveLength(4);
    expect(requests[3].params.order_by).toBe('name');
    expect(requests[3].params.offset).toBe(limit);
    requests[3].deferred.resolve({
      count: limit + 1,
      results: [createGateway(21, 'c-gw')],
    });
    await flushPromises();
    expect(wrapper.text()).toContain('b-gw');
    expect(wrapper.text()).toContain('c-gw');
    expect(wrapper.text()).not.toContain('a-gw');

    wrapper.unmount();
  });
});
