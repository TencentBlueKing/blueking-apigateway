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

import { defineComponent, nextTick, ref } from 'vue';
import { mount } from '@vue/test-utils';
import { createMemoryHistory, createRouter } from 'vue-router';
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest';
import { useMarketQueryFilter } from '../use-market-query-filter';

const DEBOUNCE_DELAY = 300;

// 推进防抖计时器并让 router.replace 的微任务链走完，避免用例依赖真实等待
const flushTimers = async (ms = 0) => {
  await vi.advanceTimersByTimeAsync(ms);
  await nextTick();
};

const mountHook = async (initial: string) => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/market',
        name: 'Market',
        component: { render: () => null },
      },
      {
        path: '/detail/:id',
        name: 'Detail',
        component: { render: () => null },
      },
    ],
  });
  await router.push(initial);
  await router.isReady();

  const keyword = ref('');
  const tag = ref('all');
  const source = ref('all');
  const sort = ref('-published_time');
  let flushQuery: () => Promise<void> = async () => {
  };

  const Host = defineComponent({
    setup() {
      const api = useMarketQueryFilter({
        keyword: {
          value: keyword,
          debounce: true,
        },
        tag: { value: tag },
        source: {
          value: source,
          allowed: ['all', 'platform', 'gateway'],
        },
        sort: {
          value: sort,
          allowed: ['-published_time', 'name'],
        },
      }, { debounceDelay: DEBOUNCE_DELAY });
      flushQuery = api.flushQuery;
      return () => null;
    },
  });
  const wrapper = mount(Host, {
    global: {
      plugins: [router],
    },
  });
  return {
    router,
    keyword,
    tag,
    source,
    sort,
    wrapper,
    // 通过函数读取，拿到的是 Host setup 里注册的真实实现
    flushQuery: () => flushQuery(),
  };
};

describe('views/agent/hooks/use-market-query-filter', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('按 URL query 回填筛选值，未携带时保留默认值', async () => {
    const { keyword, source } = await mountHook('/market?keyword=abc&source=gateway');
    expect(keyword.value).toBe('abc');
    expect(source.value).toBe('gateway');
  });

  it('URL 上的非法取值（未知来源/排序、数组参数）回退默认值并从地址栏移除', async () => {
    const {
      router,
      keyword,
      source,
      sort,
    } = await mountHook('/market?source=bar&sort=foo&keyword=a&keyword=b');

    expect(source.value).toBe('all');
    expect(sort.value).toBe('-published_time');
    // 数组参数不是合法的单值，按未携带处理
    expect(keyword.value).toBe('');

    await flushTimers();
    expect(router.currentRoute.value.query).toEqual({});
  });

  it('离散条件（来源、排序、分类）立即写入 URL，不需要等待防抖', async () => {
    const {
      router,
      tag,
      source,
      sort,
    } = await mountHook('/market');

    sort.value = 'name';
    source.value = 'gateway';
    tag.value = 'llm';
    await flushTimers();

    expect(router.currentRoute.value.query).toEqual({
      tag: 'llm',
      source: 'gateway',
      sort: 'name',
    });
  });

  it('关键词走防抖写入，恢复默认值后从 URL 移出', async () => {
    const { router, keyword } = await mountHook('/market');

    keyword.value = 'abc';
    await flushTimers(DEBOUNCE_DELAY - 100);
    expect(router.currentRoute.value.query).toEqual({});

    await flushTimers(100);
    expect(router.currentRoute.value.query).toEqual({ keyword: 'abc' });

    keyword.value = '';
    await flushTimers(DEBOUNCE_DELAY);
    expect(router.currentRoute.value.query).toEqual({});
  });

  it('flushQuery 在防抖窗口内立即落盘，返回列表后可回填', async () => {
    const {
      router,
      keyword,
      wrapper,
      flushQuery,
    } = await mountHook('/market');

    // 用户输完关键词马上点进详情：不等 300ms，交由跳转前主动落盘
    keyword.value = 'abc';
    await flushQuery();
    expect(router.currentRoute.value.query).toEqual({ keyword: 'abc' });

    wrapper.unmount();
    // 模拟从详情返回：列表页重新挂载，按 URL 恢复最后一次输入
    const remounted = await mountHook('/market?keyword=abc');
    expect(remounted.keyword.value).toBe('abc');
  });

  it('跳转到其他路由后不再改写目标页 URL', async () => {
    const { router, keyword } = await mountHook('/market');
    await router.push('/detail/1');

    keyword.value = 'abc';
    await flushTimers(DEBOUNCE_DELAY);
    expect(router.currentRoute.value.query).toEqual({});
  });
});
