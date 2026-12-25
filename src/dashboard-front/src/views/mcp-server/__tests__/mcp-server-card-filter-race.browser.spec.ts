/* eslint-disable vue/one-component-per-file -- Browser tests use isolated component hosts. */

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import McpServerList from '@/views/mcp-server/Index.vue';

interface IListParams {
  offset: number
  limit: number
  status?: string
}

interface IListResult {
  count: number
  results: { id: number }[]
}

interface IPendingRequest {
  params: IListParams
  resolve: (result: IListResult) => void
}

// 列表请求由用例手动放行，用来精确构造“请求在途时切换筛选”的时序
const pendingRequests = vi.hoisted(() => [] as IPendingRequest[]);

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getServers: vi.fn((_gatewayId: number, params: IListParams) => new Promise((resolve) => {
    pendingRequests.push({
      params,
      resolve,
    });
  })),
  getMcpServerFilterOptions: vi.fn(async () => ({
    stages: [],
    labels: [],
    categories: [],
  })),
  getMcpServerBatchConfigs: vi.fn(async () => ({})),
  deleteServer: vi.fn(async () => undefined),
  patchServerStatus: vi.fn(async () => undefined),
}));

// 卡片只渲染主键并撑高，保证列表超过视口后可以靠滚动触发触底加载
vi.mock('@/components/mcp/mcp-server-card/Index.vue', async () => {
  const { defineComponent, h } = await import('vue');
  return {
    default: defineComponent({
      props: {
        server: {
          type: Object,
          required: true,
        },
      },

      setup: props => () => h(
        'div',
        {
          class: 'stub-card',
          style: { height: '1000px' },
        },
        String((props.server as { id: number }).id),
      ),
    }),
  };
});

vi.mock('@/views/mcp-server/components/CreateSlider.vue', async () => {
  const { defineComponent } = await import('vue');
  return {
    default: defineComponent({
      setup: (_props: unknown, { expose }: { expose: (api: Record<string, unknown>) => void }) => {
        expose({ show: () => undefined });
        return () => null;
      },
    }),
  };
});

vi.mock('@/views/mcp-server/components/ServerCardTable.vue', async () => {
  const { defineComponent } = await import('vue');
  return {
    default: defineComponent({
      setup: (_props: unknown, { expose }: { expose: (api: Record<string, unknown>) => void }) => {
        expose({ getList: () => undefined });
        return () => null;
      },
    }),
  };
});

vi.mock('@/components/mcp/mcp-access-config-dialog/Index.vue', async () => {
  const { defineComponent } = await import('vue');
  return {
    default: defineComponent({
      setup: () => () => null,
    }),
  };
});

const createServers = (ids: number[]) => ids.map(id => ({ id }));

const mountList = async () => {
  const { screen } = await renderWithApp(McpServerList, {
    props: { gatewayId: 1 },
    global: {
      directives: { 'intersection-observer': vIntersectionObserver },
    },
  });
  return screen;
};

// 第一个 tab 组是状态筛选：全部 / 已启用 / 已停用
const selectStatusTab = (index: number) => {
  const [statusTabs] = document.querySelectorAll<HTMLElement>('.mcp-server-tab');
  statusTabs.querySelectorAll<HTMLElement>('.mcp-server-tab-item')[index].click();
};

const getCardIds = (container: HTMLElement) =>
  [...container.querySelectorAll<HTMLElement>('.stub-card')].map(card => card.textContent);

const getTrigger = (container: HTMLElement) => container.firstElementChild?.lastElementChild as HTMLElement;

// 触底元素自身高 40px，直接位移它比滚动容器更可靠地触发 IntersectionObserver；
// 首屏请求结束后还有 100ms 的收尾延迟，先等过去再位移，否则会被加载锁挡掉
const setTriggerInView = async (container: HTMLElement, inView: boolean) => {
  await new Promise(resolve => setTimeout(resolve, 200));
  getTrigger(container).style.transform = inView ? `translateY(-${window.innerHeight}px)` : '';
  await new Promise(resolve => setTimeout(resolve, 200));
};

describe('MCP Server 卡片列表筛选与滚动加载的请求时序', () => {
  beforeEach(() => {
    pendingRequests.length = 0;
  });

  it('首屏请求在途时切换筛选：新的第一页重新发出，旧响应不覆盖列表', async () => {
    const screen = await mountList();
    await vi.waitFor(() => expect(pendingRequests).toHaveLength(1));

    selectStatusTab(1);
    await vi.waitFor(() => expect(pendingRequests).toHaveLength(2));
    expect(pendingRequests[1].params.offset).toBe(0);
    expect(pendingRequests[1].params.status).toBe('1');

    // 旧筛选的响应晚到：不能写入新筛选的列表
    pendingRequests[0].resolve({
      count: 3,
      results: createServers([1, 2, 3]),
    });
    await new Promise(resolve => setTimeout(resolve, 300));
    expect(getCardIds(screen.container)).toEqual([]);

    pendingRequests[1].resolve({
      count: 4,
      results: createServers([7, 8, 9, 10]),
    });
    await vi.waitFor(() => expect(getCardIds(screen.container)).toEqual(['7', '8', '9', '10']));
  });

  it('加载更多在途时切换筛选：旧响应不追加内容，也不推进下一页偏移', async () => {
    const screen = await mountList();
    await vi.waitFor(() => expect(pendingRequests).toHaveLength(1));
    const firstPage = pendingRequests[0];
    firstPage.resolve({
      count: 100,
      results: createServers([1, 2, 3]),
    });
    await vi.waitFor(() => expect(getCardIds(screen.container)).toEqual(['1', '2', '3']));

    // 触底加载更多：同一筛选条件下的滚动加载仍复用加载锁，不产生并发请求
    await setTriggerInView(screen.container, true);
    await vi.waitFor(() => expect(pendingRequests).toHaveLength(2));
    const loadMore = pendingRequests[1];
    expect(loadMore.params.offset).toBe(firstPage.params.limit);
    await new Promise(resolve => setTimeout(resolve, 200));
    expect(pendingRequests).toHaveLength(2);

    selectStatusTab(2);
    await vi.waitFor(() => expect(pendingRequests).toHaveLength(3));
    const refreshed = pendingRequests[2];
    expect(refreshed.params.offset).toBe(0);
    expect(refreshed.params.status).toBe('0');

    // 旧筛选的加载更多响应晚到：既不追加列表，也不改写页码
    loadMore.resolve({
      count: 500,
      results: createServers([101, 102, 103, 104]),
    });
    await new Promise(resolve => setTimeout(resolve, 300));
    expect(getCardIds(screen.container)).toEqual(['1', '2', '3']);

    refreshed.resolve({
      count: 40,
      results: createServers([7, 8]),
    });
    await vi.waitFor(() => expect(getCardIds(screen.container)).toEqual(['7', '8']));

    // 下一页偏移按新筛选的第一页重新计算，不受旧响应影响
    await setTriggerInView(screen.container, false);
    await setTriggerInView(screen.container, true);
    await vi.waitFor(() => expect(pendingRequests.length).toBeGreaterThan(3));
    const nextPageRequests = pendingRequests.slice(3);
    expect(nextPageRequests.every(request => request.params.offset === refreshed.params.limit)).toBe(true);
    expect(nextPageRequests.every(request => request.params.status === '0')).toBe(true);
  });

  it('筛选已停用无数据时点击清空搜索条件：状态页签回到全部并重新拉取', async () => {
    const screen = await mountList();
    await vi.waitFor(() => expect(pendingRequests).toHaveLength(1));
    pendingRequests[0].resolve({
      count: 0,
      results: [],
    });
    await vi.waitFor(() => expect(screen.container.querySelector('.add-server-card')).toBeTruthy());

    selectStatusTab(2);
    await vi.waitFor(() => expect(pendingRequests).toHaveLength(2));
    expect(pendingRequests[1].params.status).toBe('0');
    pendingRequests[1].resolve({
      count: 0,
      results: [],
    });

    const clearButton = await vi.waitFor(() => {
      const element = screen.container.querySelector<HTMLElement>('.search-empty-tips span');
      expect(element).toBeTruthy();
      return element as HTMLElement;
    });
    clearButton.click();

    await vi.waitFor(() => expect(pendingRequests).toHaveLength(3));
    expect(pendingRequests[2].params.status).toBeUndefined();
    const statusTabs = screen.container.querySelectorAll<HTMLElement>('.mcp-server-tab')[0]
      .querySelectorAll<HTMLElement>('.mcp-server-tab-item');
    expect(statusTabs[0].classList.contains('is-active')).toBe(true);

    pendingRequests[2].resolve({
      count: 1,
      results: createServers([9]),
    });
    await vi.waitFor(() => expect(getCardIds(screen.container)).toEqual(['9']));
  });
});
