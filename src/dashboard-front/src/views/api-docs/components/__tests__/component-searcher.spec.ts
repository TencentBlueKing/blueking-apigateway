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

/// <reference lib="es2024.promise" />

import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import RequestError from '@/services/http/lib/request-error';
import { searchAPI } from '@/services/source/docs/esb';
import type { IExtractApiReturn } from '@/services/types/utils';
import ComponentSearcher from '../ComponentSearcher.vue';

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock('@/services/source/docs/esb', () => ({
  searchAPI: vi.fn(),
}));

enableAutoUnmount(afterEach);

type ISearchResultList = IExtractApiReturn<typeof searchAPI>;

const mountSearcher = () => mount(ComponentSearcher, {
  props: {
    versionList: [{
      board: 'default',
      board_label: '默认',
      categories: [],
    }],
  },
  global: {
    plugins: [i18n],
    directives: {
      'bk-xss-html': (el: HTMLElement, binding: { value?: string }) => {
        el.innerHTML = binding.value ?? '';
      },
    },
    stubs: {
      BkDropdown: { template: '<div><slot /><slot name="content" /></div>' },
      BkDropdownMenu: { template: '<div><slot /></div>' },
      BkDropdownItem: { template: '<div><slot /></div>' },
      BkLoading: {
        props: ['loading'],
        template: '<div data-test="loading" :data-loading="String(loading)"><slot /></div>',
      },
      BkInput: {
        props: ['modelValue'],
        emits: ['update:modelValue', 'input'],
        template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value); $emit(\'input\', $event.target.value)" />',
      },
    },
  },
});

describe('ComponentSearcher 组件搜索器', () => {
  it('搜索接口失败时重置 loading 状态且不输出 console.log/error', async () => {
    const logSpy = vi.spyOn(console, 'log').mockImplementation(() => undefined);
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    vi.mocked(searchAPI).mockRejectedValueOnce(new RequestError(500, 'network error'));

    const wrapper = mountSearcher();
    await wrapper.get('input').setValue('test');
    await flushPromises();

    expect(searchAPI).toHaveBeenCalledExactlyOnceWith('default', '-', { keyword: 'test' });
    expect(wrapper.get('[data-test="loading"]').attributes('data-loading')).toBe('false');
    expect(logSpy).not.toHaveBeenCalled();
    expect(errorSpy).not.toHaveBeenCalled();
  });

  it('连续输入时旧搜索失败不会提前关闭新搜索的 loading，最终只展示最新搜索结果', async () => {
    const reqA = Promise.withResolvers<ISearchResultList>();
    const reqB = Promise.withResolvers<ISearchResultList>();
    vi.mocked(searchAPI)
      .mockReturnValueOnce(reqA.promise)
      .mockReturnValueOnce(reqB.promise);

    const wrapper = mountSearcher();
    await wrapper.get('input').setValue('old');
    await wrapper.get('input').setValue('latest');
    expect(wrapper.get('[data-test="loading"]').attributes('data-loading')).toBe('true');

    // 旧请求 A 失败时，新请求 B 仍在等待，loading 必须维持 true
    reqA.reject(new RequestError(500, 'stale failure'));
    await flushPromises();
    expect(wrapper.get('[data-test="loading"]').attributes('data-loading')).toBe('true');

    // 新请求 B 返回后关闭 loading 并渲染最新结果
    reqB.resolve([{
      id: 2,
      name: 'latest_api',
      description: '最新接口',
      system_name: 'demo_sys',
    }] as unknown as ISearchResultList);
    await flushPromises();
    expect(wrapper.get('[data-test="loading"]').attributes('data-loading')).toBe('false');
    expect(wrapper.text()).toContain('latest_api');
  });

  it('旧搜索晚于新搜索成功时不会覆盖最新结果，清空关键字时重置搜索状态', async () => {
    const reqA = Promise.withResolvers<ISearchResultList>();
    const reqB = Promise.withResolvers<ISearchResultList>();
    vi.mocked(searchAPI)
      .mockReturnValueOnce(reqA.promise)
      .mockReturnValueOnce(reqB.promise);

    const wrapper = mountSearcher();
    await wrapper.get('input').setValue('old');
    await wrapper.get('input').setValue('latest');

    reqB.resolve([{
      id: 2,
      name: 'latest_api',
      description: '最新接口',
      system_name: 'demo_sys',
    }] as unknown as ISearchResultList);
    await flushPromises();
    expect(wrapper.text()).toContain('latest_api');

    reqA.resolve([{
      id: 1,
      name: 'stale_api',
      description: '过期接口',
      system_name: 'demo_sys',
    }] as unknown as ISearchResultList);
    await flushPromises();
    expect(wrapper.text()).toContain('latest_api');
    expect(wrapper.text()).not.toContain('stale_api');

    await wrapper.get('input').setValue('');
    await flushPromises();
    expect(searchAPI).toHaveBeenCalledTimes(2);
  });
});
