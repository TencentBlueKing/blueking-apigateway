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

/* eslint-disable vue/one-component-per-file */
import { defineComponent, h } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';

const { getServersMock, getMcpAppPermissionAppCodesMock } = vi.hoisted(() => ({
  getServersMock: vi.fn(),
  getMcpAppPermissionAppCodesMock: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRoute: () => ({ query: {} }),
}));

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getServers: getServersMock,
}));

vi.mock('@/services/source/gateway/mcp-server/permission', () => ({
  getMcpAppPermissionAppCodes: getMcpAppPermissionAppCodesMock,
}));

vi.mock('@/views/mcp-server/components/QueryStatement.vue', () => ({
  default: defineComponent({
    name: 'QueryStatementStub',
    template: '<div />',
  }),
}));

import ObservabilityBasicForm from '../ObservabilityBasicForm.vue';

enableAutoUnmount(afterEach);

const createServerList = (prefix: string, start: number, size: number) => (
  Array.from({ length: size }, (_, idx) => ({
    id: start + idx + 1,
    name: `${prefix}-${start + idx + 1}`,
    title: `${prefix} ${start + idx + 1}`,
  }))
);

const mountForm = () => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const BkSelectStub = defineComponent({
    name: 'BkSelectStub',

    props: {
      modelValue: {
        type: String,
        default: '',
      },

      scrollLoading: Boolean,

      remoteMethod: {
        type: Function,
        default: undefined,
      },
    },

    setup(props, { slots }) {
      return () => h('div', {
        'class': 'bk-select-stub',
        'data-has-remote': String(Boolean(props.remoteMethod)),
        'data-scroll-loading': String(Boolean(props.scrollLoading)),
      }, slots.default?.());
    },
  });

  const BkOptionStub = defineComponent({
    name: 'BkOptionStub',

    props: {
      id: {
        type: String,
        default: '',
      },

      name: {
        type: String,
        default: '',
      },
    },

    setup(props) {
      return () => h('span', { 'data-option-id': props.id }, props.name);
    },
  });

  return mount(ObservabilityBasicForm, {
    props: {
      apiGatewayId: 42,
      mode: 'Dashboard',
      searchParams: {},
      includeQuery: [],
      excludeQuery: [],
    },
    global: {
      plugins: [pinia, i18n],
      directives: { 'bk-xss-html': {} },
      stubs: {
        AgIcon: true,
        BkButton: { template: '<button><slot /></button>' },
        BkForm: { template: '<form><slot /></form>' },
        BkFormItem: { template: '<div><slot /></div>' },
        BkSelect: BkSelectStub,
        BkOption: BkOptionStub,
        BkTag: { template: '<span><slot /></span>' },
        DatePicker: { template: '<div />' },
        Funnel: { template: '<i />' },
      },
    },
  });
};

describe('views/mcp-server/components/ObservabilityBasicForm', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    getServersMock.mockReset();
    getMcpAppPermissionAppCodesMock.mockReset();
    getMcpAppPermissionAppCodesMock.mockResolvedValue({ bk_app_codes: ['app-1'] });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('首屏立即拉取第一页 MCP Server 与 AppCode，滚动触底按防抖追加下一页', async () => {
    getServersMock
      .mockResolvedValueOnce({
        count: 15,
        results: createServerList('srv', 0, 10),
      })
      .mockResolvedValueOnce({
        count: 15,
        results: createServerList('srv', 10, 5),
      });

    const wrapper = mountForm();
    // 首次请求应立即发出（不等待 200ms 防抖）
    await flushPromises();

    expect(getMcpAppPermissionAppCodesMock).toHaveBeenCalledTimes(1);
    expect(getServersMock).toHaveBeenCalledTimes(1);
    expect(getServersMock).toHaveBeenLastCalledWith(42, {
      limit: 10,
      offset: 0,
    });

    const mcpSelect = wrapper.findAllComponents({ name: 'BkSelectStub' })[0];
    expect(mcpSelect.findAll('[data-option-id]')).toHaveLength(10);

    // 触发滚动加载第 2 页：走 200ms 防抖后以 offset=10 请求并追加
    mcpSelect.vm.$emit('scroll-end');
    vi.advanceTimersByTime(199);
    expect(getServersMock).toHaveBeenCalledTimes(1);

    vi.advanceTimersByTime(1);
    await flushPromises();
    expect(getServersMock).toHaveBeenCalledTimes(2);
    expect(getServersMock).toHaveBeenLastCalledWith(42, {
      limit: 10,
      offset: 10,
    });
    expect(mcpSelect.findAll('[data-option-id]')).toHaveLength(15);

    // 已达总条数（hasNoMore=true），再次触底不再发请求
    mcpSelect.vm.$emit('scroll-end');
    vi.advanceTimersByTime(300);
    await flushPromises();
    expect(getServersMock).toHaveBeenCalledTimes(2);
  });

  it('搜索防抖等待期与在途期间触发 scroll-end 不覆盖 reset 意图，不混入旧关键词分页数据', async () => {
    let resolveAlphaPage1!: (val: {
      count: number
      results: ReturnType<typeof createServerList>
    }) => void;

    getServersMock
      .mockResolvedValueOnce({
        count: 25,
        results: createServerList('old', 0, 10),
      })
      .mockImplementationOnce(() => new Promise((res) => {
        resolveAlphaPage1 = res;
      }))
      .mockResolvedValueOnce({
        count: 15,
        results: createServerList('alpha', 10, 5),
      });

    const wrapper = mountForm();
    await flushPromises();

    const mcpSelect = wrapper.findAllComponents({ name: 'BkSelectStub' })[0];
    const remoteSearch = mcpSelect.props('remoteMethod') as (val: string) => void;
    expect(mcpSelect.findAll('[data-option-id]').map(el => el.attributes('data-option-id'))[0]).toBe('old-1');

    // 1. 输入新关键词后 100ms（防抖窗口内）触发 scroll-end：应被忽略，不覆盖搜索 reset
    remoteSearch('alpha');
    vi.advanceTimersByTime(100);
    mcpSelect.vm.$emit('scroll-end');
    vi.advanceTimersByTime(100);
    await flushPromises();

    expect(getServersMock).toHaveBeenCalledTimes(2);
    expect(getServersMock).toHaveBeenLastCalledWith(42, {
      limit: 10,
      offset: 0,
      keyword: 'alpha',
    });

    // 2. 搜索请求在途期间再次触发 scroll-end：应被忽略，不中止搜索也不发错误 offset 请求
    mcpSelect.vm.$emit('scroll-end');
    vi.advanceTimersByTime(300);
    await flushPromises();
    expect(getServersMock).toHaveBeenCalledTimes(2);

    // 3. 搜索首页落地：列表完全替换为 alpha 结果，无 old-* 混入
    resolveAlphaPage1({
      count: 15,
      results: createServerList('alpha', 0, 10),
    });
    await flushPromises();

    const afterSearchIds = mcpSelect.findAll('[data-option-id]').map(el => el.attributes('data-option-id'));
    expect(afterSearchIds).toHaveLength(10);
    expect(afterSearchIds.every(id => id?.startsWith('alpha-'))).toBe(true);

    // 4. 搜索落地后再触底：正常拉取 alpha 第 2 页并追加
    mcpSelect.vm.$emit('scroll-end');
    vi.advanceTimersByTime(200);
    await flushPromises();
    expect(getServersMock).toHaveBeenCalledTimes(3);
    expect(getServersMock).toHaveBeenLastCalledWith(42, {
      limit: 10,
      offset: 10,
      keyword: 'alpha',
    });
    expect(mcpSelect.findAll('[data-option-id]')).toHaveLength(15);
  });

  it('旧关键词翻页在途时输入新关键词：防抖窗口内旧翻页返回既不回写列表也不清除搜索守卫，后续触底不顶掉首页搜索', async () => {
    let resolveOldPage2!: (val: {
      count: number
      results: ReturnType<typeof createServerList>
    }) => void;

    getServersMock
      .mockResolvedValueOnce({
        count: 30,
        results: createServerList('old', 0, 10),
      })
      .mockImplementationOnce(() => new Promise((res) => {
        resolveOldPage2 = res;
      }))
      .mockResolvedValueOnce({
        count: 5,
        results: createServerList('beta', 0, 5),
      });

    const wrapper = mountForm();
    await flushPromises();

    const mcpSelect = wrapper.findAllComponents({ name: 'BkSelectStub' })[0];
    const remoteSearch = mcpSelect.props('remoteMethod') as (val: string) => void;

    // 1. 滚动加载旧关键词第 2 页并保持在途
    mcpSelect.vm.$emit('scroll-end');
    vi.advanceTimersByTime(200);
    expect(getServersMock).toHaveBeenCalledTimes(2);
    expect(getServersMock).toHaveBeenLastCalledWith(42, {
      limit: 10,
      offset: 10,
    });

    // 2. 在旧翻页在途期间输入新关键词 beta（进入 200ms 防抖等待）
    remoteSearch('beta');

    // 3. 防抖窗口内旧第 2 页返回：应被丢弃，既不追加到列表也不清除搜索待落地守卫
    vi.advanceTimersByTime(100);
    resolveOldPage2({
      count: 30,
      results: createServerList('old', 10, 10),
    });
    await flushPromises();
    expect(mcpSelect.findAll('[data-option-id]')).toHaveLength(10);

    // 4. 旧第 2 页返回后仍在防抖窗口内再次触底：不得覆盖待执行的 beta 首页搜索
    mcpSelect.vm.$emit('scroll-end');
    vi.advanceTimersByTime(100);
    await flushPromises();

    expect(getServersMock).toHaveBeenCalledTimes(3);
    expect(getServersMock).toHaveBeenLastCalledWith(42, {
      limit: 10,
      offset: 0,
      keyword: 'beta',
    });
    const finalIds = mcpSelect.findAll('[data-option-id]').map(el => el.attributes('data-option-id'));
    expect(finalIds).toEqual(['beta-1', 'beta-2', 'beta-3', 'beta-4', 'beta-5']);
  });
});
