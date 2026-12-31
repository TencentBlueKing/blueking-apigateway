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

import { createPinia, setActivePinia } from 'pinia';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import RequestError from '@/services/http/lib/request-error';
import { queryAccessLogByRequestId } from '@/services/source/platform/toolbox';
import type { IRequestLogDetailOutput } from '@/services/types/gateway/access-log';
import QueryLog from '../QueryLog.vue';

const routeState: { query: Record<string, string> } = { query: {} };

vi.mock('vue-router', () => ({
  useRoute: () => routeState,
  useRouter: () => ({ resolve: vi.fn() }),
}));

vi.mock('@/services/source/platform/toolbox', () => ({
  queryAccessLogByRequestId: vi.fn(),
}));

enableAutoUnmount(afterEach);

const createLog = (appCode: string) => ({
  fields: [{
    field: 'app_code',
    is_filter: true,
    label: '蓝鲸应用',
  }],
  results: [{
    request_id: `${appCode}-request`,
    app_code: appCode,
  }],
} as unknown as IRequestLogDetailOutput);

const mountQueryLog = async () => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const wrapper = mount(QueryLog, {
    global: {
      plugins: [pinia, i18n],
      directives: { 'bk-tooltips': {} },
      stubs: {
        AgIcon: true,
        AgTableEmpty: {
          props: ['emptyType'],
          template: '<div data-test="empty" :data-type="emptyType" />',
        },
        BkButton: {
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
        },
        BkInput: {
          name: 'BkInputStub',
          props: ['modelValue'],
          emits: ['clear', 'enter', 'update:modelValue'],
          template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        BkLoading: {
          props: ['loading'],
          template: '<div data-test="loading" :data-loading="String(loading)"><slot /></div>',
        },
      },
    },
  });
  await flushPromises();
  return wrapper;
};

type QueryLogWrapper = Awaited<ReturnType<typeof mountQueryLog>>;

const search = async (wrapper: QueryLogWrapper, requestId: string) => {
  await wrapper.get('input').setValue(requestId);
  await wrapper.findAll('button').find(button => button.text() === '查询')!.trigger('click');
  await flushPromises();
};

const getValues = (wrapper: QueryLogWrapper) => wrapper.findAll('dd').map(item => item.text());
const getEmptyType = (wrapper: QueryLogWrapper) => wrapper.get('[data-test="empty"]').attributes('data-type');
const isLoading = (wrapper: QueryLogWrapper) =>
  wrapper.get('[data-test="loading"]').attributes('data-loading') === 'true';

describe('platform-tools/QueryLog 按 Request ID 查询日志', () => {
  beforeEach(() => {
    routeState.query = {};
    vi.mocked(queryAccessLogByRequestId).mockReset();
  });

  it('未携带 request_id 时不自动查询，输入后去除首尾空格再查询并展示字段', async () => {
    vi.mocked(queryAccessLogByRequestId).mockResolvedValue(createLog('demo-app'));
    const wrapper = await mountQueryLog();
    expect(queryAccessLogByRequestId).not.toHaveBeenCalled();
    expect(getEmptyType(wrapper)).toBeUndefined();

    await search(wrapper, '  req-1  ');
    expect(queryAccessLogByRequestId).toHaveBeenCalledExactlyOnceWith('req-1');
    expect(getValues(wrapper)).toEqual(['demo-app']);
    expect(isLoading(wrapper)).toBe(false);
  });

  it('链接携带 request_id 时进入页面自动查询', async () => {
    routeState.query = { request_id: 'req-from-link' };
    vi.mocked(queryAccessLogByRequestId).mockResolvedValue(createLog('demo-app'));
    const wrapper = await mountQueryLog();

    expect(queryAccessLogByRequestId).toHaveBeenCalledExactlyOnceWith('req-from-link');
    expect(getValues(wrapper)).toEqual(['demo-app']);
  });

  it('连续查询只展示最后一次的结果', async () => {
    const staleLog = Promise.withResolvers<IRequestLogDetailOutput>();
    vi.mocked(queryAccessLogByRequestId)
      .mockReturnValueOnce(staleLog.promise)
      .mockResolvedValueOnce(createLog('latest-app'));
    const wrapper = await mountQueryLog();

    await search(wrapper, 'req-1');
    await search(wrapper, 'req-2');
    staleLog.resolve(createLog('stale-app'));
    await flushPromises();
    expect(getValues(wrapper)).toEqual(['latest-app']);
  });

  it('查询未返回时清空输入，结束加载且迟到的结果不再展示', async () => {
    const pendingLog = Promise.withResolvers<IRequestLogDetailOutput>();
    vi.mocked(queryAccessLogByRequestId).mockReturnValue(pendingLog.promise);
    const wrapper = await mountQueryLog();
    await search(wrapper, 'req-1');
    expect(isLoading(wrapper)).toBe(true);

    wrapper.findComponent({ name: 'BkInputStub' }).vm.$emit('clear');
    await flushPromises();
    expect(isLoading(wrapper)).toBe(false);

    pendingLog.resolve(createLog('late-app'));
    await flushPromises();
    expect(getValues(wrapper)).toEqual([]);
    // 已回到未查询的初始状态，不提示“搜索结果为空”
    expect(getEmptyType(wrapper)).toBeUndefined();
  });

  it('查询失败时清空上一次的结果，并提示搜索结果为空', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    vi.mocked(queryAccessLogByRequestId)
      .mockResolvedValueOnce(createLog('demo-app'))
      .mockRejectedValueOnce(new RequestError(404, '日志不存在'));
    const wrapper = await mountQueryLog();
    await search(wrapper, 'req-1');
    expect(getValues(wrapper)).toEqual(['demo-app']);

    await search(wrapper, 'req-2');
    expect(getValues(wrapper)).toEqual([]);
    expect(getEmptyType(wrapper)).toBe('searchEmpty');
    expect(isLoading(wrapper)).toBe(false);
    expect(errorSpy).not.toHaveBeenCalled();
  });
});
