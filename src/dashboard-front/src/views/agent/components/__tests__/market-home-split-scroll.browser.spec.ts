import '@/styles/index.scss';
import { defineComponent, h, nextTick } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { Loading } from 'bkui-vue';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import AgentMarketHome from '@/views/agent/components/AgentMarketHome.vue';

const makeCategories = (count: number) => Array.from({ length: count }, (_, index) => ({
  id: `tag-${index}`,
  label: `Tag ${index}`,
  count: index + 1,
}));

const fetcher = vi.fn(async ({
  offset,
  limit,
}: {
  offset: number
  limit: number
}) => ({
  results: Array.from({ length: limit }, (_, index) => ({ id: offset + index + 1 })),
  count: 500,
}));

const Host = defineComponent({
  props: {
    categoryCount: {
      type: Number,
      default: 40,
    },
  },

  setup(props) {
    return () => h('div', {
      class: 'default-header-view is-split-scroll',
      style: {
        'height': '700px',
        'overflow': 'auto',
        '--ag-content-view-height': '700px',
      },
    }, h(AgentMarketHome, {
      fetcher,
      categories: makeCategories(props.categoryCount),
      activeCategory: 'all',
      allCount: 500,
      categorySearchable: true,
      bannerVisible: false,
      filterKey: '',
    }, {
      toolbar: () => h('div', {
        class: 'test-toolbar',
        style: { height: '32px' },
      }, 'Toolbar'),
      card: ({ item }: { item: { id: number } }) => h('div', {
        class: 'test-card',
        style: {
          height: '60px',
          width: 'calc(33.3333% - 10.6667px)',
        },
      }, `Card ${item.id}`),
    }));
  },
});

describe('AgentMarketHome 分栏滚动', () => {
  it('左右两栏各自滚动，页面不滚动且栏间距稳定', async () => {
    const { screen } = await renderWithApp(Host, {
      global: {
        components: { BkLoading: Loading },
        directives: { 'intersection-observer': vIntersectionObserver },
      },
    });

    const host = screen.container.firstElementChild as HTMLElement;
    const categorize = screen.container.querySelector<HTMLElement>('.agent-market-categorize')!;
    const categoryList = screen.container.querySelector<HTMLElement>('.categorize-list')!;
    const topBar = screen.container.querySelector<HTMLElement>('.market-top-bar')!;
    const rightScroll = screen.container.querySelector<HTMLElement>('.right-scroll')!;

    await vi.waitFor(() => {
      expect(rightScroll.scrollHeight).toBeGreaterThan(rightScroll.clientHeight);
    });

    expect(host.scrollHeight).toBeLessThanOrEqual(host.clientHeight + 1);
    expect(getComputedStyle(categorize).position).not.toBe('sticky');
    expect(getComputedStyle(topBar).position).not.toBe('sticky');
    expect(categoryList.scrollHeight).toBeGreaterThan(categoryList.clientHeight);
    expect(getComputedStyle(categoryList).scrollbarGutter).toBe('stable');
    expect(getComputedStyle(rightScroll).scrollbarGutter).toBe('stable');

    // banner 关闭时左右两栏与顶部、底部均保持 24px 间距
    expect(categorize.getBoundingClientRect().top - host.getBoundingClientRect().top).toBe(24);
    expect(topBar.getBoundingClientRect().top - host.getBoundingClientRect().top).toBe(24);
    expect(host.getBoundingClientRect().bottom - categorize.getBoundingClientRect().bottom).toBe(24);

    const categorizeTop = categorize.getBoundingClientRect().top;
    const toolbarTop = topBar.getBoundingClientRect().top;
    const gap = rightScroll.getBoundingClientRect().left - categorize.getBoundingClientRect().right;

    const rightScrollTop = rightScroll.scrollHeight - rightScroll.clientHeight;
    rightScroll.scrollTop = rightScrollTop;
    await nextTick();

    expect(rightScroll.scrollTop).toBe(rightScrollTop);
    expect(categoryList.scrollTop).toBe(0);
    expect(categorize.getBoundingClientRect().top).toBe(categorizeTop);
    expect(topBar.getBoundingClientRect().top).toBe(toolbarTop);
    expect(rightScroll.getBoundingClientRect().left - categorize.getBoundingClientRect().right).toBe(gap);

    categoryList.scrollTop = 120;
    await nextTick();

    expect(categoryList.scrollTop).toBe(120);
    expect(rightScroll.scrollTop).toBe(rightScrollTop);
    expect(rightScroll.getBoundingClientRect().left - categorize.getBoundingClientRect().right).toBe(gap);
  });

  it('分类较少时面板按内容收起，不拉伸出大片空白', async () => {
    const { screen } = await renderWithApp(Host, {
      props: { categoryCount: 12 },
      global: {
        components: { BkLoading: Loading },
        directives: { 'intersection-observer': vIntersectionObserver },
      },
    });

    const host = screen.container.firstElementChild as HTMLElement;
    const categorize = screen.container.querySelector<HTMLElement>('.agent-market-categorize')!;
    const categoryList = screen.container.querySelector<HTMLElement>('.categorize-list')!;

    expect(categoryList.scrollHeight).toBeLessThanOrEqual(categoryList.clientHeight + 1);
    // 12 项分类按内容收起，不拉伸到分栏底部
    expect(categorize.clientHeight).toBeLessThan(600);
    expect(host.getBoundingClientRect().bottom - categorize.getBoundingClientRect().bottom).toBeGreaterThan(100);
  });
});
