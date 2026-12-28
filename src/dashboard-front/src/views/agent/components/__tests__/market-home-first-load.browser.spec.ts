/* eslint-disable vue/one-component-per-file -- Browser tests use isolated component hosts. */

import { defineComponent, h, nextTick, ref } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { Loading } from 'bkui-vue';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import AgentMarketHome from '@/views/agent/components/AgentMarketHome.vue';

interface IFetcherParams {
  offset: number
  limit: number
}

const renderHome = async (options: {
  fetcher: (params: IFetcherParams) => Promise<{
    results: { id: number }[]
    count: number
  }>
  bannerVisible?: boolean
  bannerHeight?: number
  // 按 item id 定制卡片高度（模拟真实卡片高度不一致：首卡偏矮时按首卡估高会算多行）
  cardHeight?: (id: number) => number
}) => {
  const { fetcher } = options;
  const bannerVisible = ref(options.bannerVisible ?? true);

  const Host = defineComponent({
    setup() {
      // 复刻 agent 布局里的滚动容器，AgentMarketHome 会用它判断触底触发器是否在视口内
      return () => h('div', {
        class: 'default-header-view',
        style: {
          height: '816px',
          overflow: 'auto',
        },
      }, h(AgentMarketHome, {
        fetcher,
        'categories': [],
        'activeCategory': 'all',
        'allCount': 6,
        'bannerVisible': bannerVisible.value,
        'onUpdate:bannerVisible': (value: boolean) => {
          bannerVisible.value = value;
        },
        'filterKey': '',
      }, {
        banner: () => h('div', {
          class: 'test-banner',
          style: {
            height: `${options.bannerHeight ?? 0}px`,
            background: '#eee',
          },
        }),
        // 卡片需要真实高度和三列宽度，否则列表永远填不满视口，会一直自动补载
        card: ({ item }: { item: { id: number } }) => h('div', {
          class: 'test-card',
          style: {
            height: `${options.cardHeight?.(item.id) ?? 200}px`,
            width: 'calc(33.3333% - 10.6667px)',
          },
        }),
      }));
    },
  });

  await renderWithApp(Host, {
    global: {
      components: { BkLoading: Loading },
      directives: { 'intersection-observer': vIntersectionObserver },
    },
  });

  return { bannerVisible };
};

describe('AgentMarketHome 首屏列表请求', () => {
  it('banner 高度变化但可见行数不变时，不重复请求第一页', async () => {
    const fetcher = vi.fn(async () => ({
      results: Array.from({ length: 6 }, (_, index) => ({ id: index + 1 })),
      count: 6,
    }));

    const bannerHeight = ref(0);
    const Host = defineComponent({
      setup() {
        return () => h(AgentMarketHome, {
          fetcher,
          categories: [],
          activeCategory: 'all',
          allCount: 6,
          bannerVisible: true,
          filterKey: '',
        }, {
          banner: () => h('div', {
            class: 'test-banner',
            style: {
              height: `${bannerHeight.value}px`,
              background: '#eee',
            },
          }),
        });
      },
    });

    await renderWithApp(Host, {
      global: {
        components: { BkLoading: Loading },
        directives: { 'intersection-observer': vIntersectionObserver },
      },
    });

    await vi.waitFor(() => {
      expect(fetcher).toHaveBeenCalledTimes(1);
    });

    // 模拟懒加载 banner 撑开高度：可见行数没变，首屏请求不应再发一次
    bannerHeight.value = 1;
    await nextTick();
    await new Promise(resolve => setTimeout(resolve, 120));
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it('banner 高度变化后左右分栏高度同步收敛，不依赖估算的最大高度', async () => {
    const bannerHeight = ref(120);
    const fetcher = vi.fn(async () => ({
      results: [],
      count: 0,
    }));

    const Host = defineComponent({
      setup() {
        return () => h('div', {
          class: 'default-header-view',
          style: {
            'height': '816px',
            'overflow': 'auto',
            '--ag-content-view-height': '816px',
          },
        }, h(AgentMarketHome, {
          fetcher,
          categories: [],
          activeCategory: 'all',
          allCount: 0,
          bannerVisible: true,
          filterKey: '',
        }, {
          banner: () => h('div', {
            class: 'test-banner',
            style: {
              height: `${bannerHeight.value}px`,
            },
          }),
        }));
      },
    });

    await renderWithApp(Host, {
      global: {
        components: { BkLoading: Loading },
        directives: { 'intersection-observer': vIntersectionObserver },
      },
    });

    const categorize = () => document.querySelector<HTMLElement>('.agent-market-categorize')!;
    const rightScroll = () => document.querySelector<HTMLElement>('.right-scroll')!;
    await vi.waitFor(() => {
      expect(rightScroll()).not.toBeNull();
    });
    const firstRightHeight = rightScroll().clientHeight;
    expect(categorize().style.maxHeight).toBe('');
    expect(firstRightHeight).toBeGreaterThan(0);

    bannerHeight.value = 240;
    await nextTick();
    await vi.waitFor(() => {
      expect(rightScroll().clientHeight).toBe(firstRightHeight - 120);
    });
    expect(categorize().clientHeight).toBeLessThanOrEqual(firstRightHeight - 120);
  });

  it('关闭 banner 后只重载一次第一页', async () => {
    const calls: IFetcherParams[] = [];
    const fetcher = vi.fn(async ({ offset, limit }: IFetcherParams) => {
      calls.push({
        offset,
        limit,
      });
      return {
        results: Array.from({ length: limit }, (_, index) => ({ id: offset + index + 1 })),
        count: 500,
      };
    });

    // banner 高到足以让关闭前后的可见行数不同（本地页面 banner 为 160px）
    const { bannerVisible } = await renderHome({
      fetcher,
      bannerHeight: 400,
    });

    await vi.waitFor(() => {
      expect(calls.length).toBeGreaterThan(0);
    });
    const firstPageCalls = () => calls.filter(call => call.offset === 0);
    const firstLimit = firstPageCalls()[0].limit;
    const loadedBeforeClose = calls.length;

    bannerVisible.value = false;
    await nextTick();
    await new Promise(resolve => setTimeout(resolve, 600));

    // 关闭 banner 属于用户主动操作：按新视口重载第一页，且只能发一条列表请求
    // （高度监听不能再补发一条，否则同一个动作会请求两次列表）
    const callsAfterClose = calls.slice(loadedBeforeClose);
    expect(callsAfterClose).toHaveLength(1);
    expect(callsAfterClose[0].offset).toBe(0);
    // 视口变高后可见卡片数不会变少
    expect(callsAfterClose[0].limit).toBeGreaterThanOrEqual(firstLimit);
  });

  it('卡片高度不一致时，关闭 banner 也只重载一次第一页', async () => {
    const calls: IFetcherParams[] = [];
    const fetcher = vi.fn(async ({ offset, limit }: IFetcherParams) => {
      calls.push({
        offset,
        limit,
      });
      return {
        results: Array.from({ length: limit }, (_, index) => ({ id: offset + index + 1 })),
        count: 500,
      };
    });

    // 首卡明显更矮：按首卡估高会算多行，重载后列表仍可能在视口内，
    // 若重载后再自动补载，关闭一次 banner 就会发两条列表请求
    const { bannerVisible } = await renderHome({
      fetcher,
      bannerHeight: 400,
      cardHeight: id => (id === 1 ? 60 : 320),
    });

    await vi.waitFor(() => {
      expect(calls.length).toBeGreaterThan(0);
    });
    const loadedBeforeClose = calls.length;

    bannerVisible.value = false;
    await nextTick();
    await new Promise(resolve => setTimeout(resolve, 800));

    const callsAfterClose = calls.slice(loadedBeforeClose);
    expect(callsAfterClose).toHaveLength(1);
    expect(callsAfterClose[0].offset).toBe(0);
  });
});
