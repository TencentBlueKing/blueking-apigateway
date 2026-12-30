import { defineComponent, h } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Loading } from 'bkui-vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import McpMarket from '@/views/agent/mcp-market/Index.vue';

const listQueries = vi.hoisted(() => [] as Array<Record<string, unknown>>);
const categoryQueries = vi.hoisted(() => [] as Array<Record<string, unknown>>);
const stageQueries = vi.hoisted(() => [] as Array<Record<string, unknown>>);
const DEFAULT_STAGES = [
  {
    name: 'dev',
    mcp_server_count: 2,
  },
  {
    name: 'stag',
    mcp_server_count: 4,
  },
  {
    name: 'prod',
    mcp_server_count: 5,
  },
  {
    name: 'gray',
    mcp_server_count: 1,
  },
];
const stageResult = vi.hoisted(() => ({
  list: [] as Array<{
    name: string
    mcp_server_count: number
  }>,
}));

vi.mock('@/services/source/mcp-marketplace', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/source/mcp-marketplace')>();
  return {
    ...original,
    getMcpMarketplace: vi.fn(async (query: Record<string, unknown>) => {
      listQueries.push(query);
      return {
        results: [],
        count: 12,
      };
    }),
    getMcpMarketplaceCategories: vi.fn(async (query: Record<string, unknown>) => {
      categoryQueries.push(query);
      return [
        {
          id: 1,
          name: 'devops',
          display_name: '研发运维',
          description: '',
          sort_order: 1,
          mcp_server_count: 3,
        },
      ];
    }),
    getMcpMarketplaceStages: vi.fn(async (query: Record<string, unknown>) => {
      stageQueries.push(query);
      return stageResult.list;
    }),
    getMarketplaceBatchConfigs: vi.fn(async () => ({})),
  };
});

const mountMcpMarket = async (initialPath = '/mcp-market') => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/mcp-market',
        name: 'McpMarket',
        component: McpMarket,
      },
      {
        path: '/mcp-market-details/:id',
        name: 'McpMarketDetails',
        component: { render: () => null },
      },
    ],
  });
  await router.push(initialPath);
  await router.isReady();

  const Host = defineComponent({
    setup() {
      return () => h('div', {
        class: 'default-header-view',
        style: {
          height: '816px',
          overflow: 'auto',
        },
      }, h(McpMarket));
    },
  });

  await renderWithApp(Host, {
    global: {
      plugins: [router],
      components: { BkLoading: Loading },
      directives: { 'intersection-observer': vIntersectionObserver },
    },
  });
  return router;
};

const getTrigger = () => document.querySelector<HTMLButtonElement>('button[aria-pressed]');
const getVisibleOptions = () => Array.from(document.querySelectorAll<HTMLElement>('.bk-select-option'))
  .filter(option => option.style.display !== 'none' && option.querySelector('[data-stage-option-label]'));
const getOptionNames = () => getVisibleOptions()
  .map(option => option.querySelector('[data-stage-option-label]')?.textContent?.trim());
const getOptionCounts = () => getVisibleOptions()
  .map(option => option.querySelector('span')?.textContent?.trim());

describe('MCP 市场环境筛选', () => {
  beforeEach(() => {
    stageResult.list = DEFAULT_STAGES.map(stage => ({ ...stage }));
  });

  it('支持下拉搜索、prod/stag 置顶、选择后联动列表与分类计数并同步 URL', async () => {
    listQueries.length = 0;
    categoryQueries.length = 0;
    stageQueries.length = 0;
    const router = await mountMcpMarket();

    await vi.waitFor(() => {
      expect(getTrigger()?.textContent).toContain('全部环境');
    });

    getTrigger()?.click();
    await vi.waitFor(() => {
      expect(getVisibleOptions()).toHaveLength(5);
    });

    expect(getOptionNames()).toEqual(['全部环境', 'prod', 'stag', 'dev', 'gray']);
    expect(getOptionCounts()).toEqual(['12', '5', '4', '2', '1']);

    const searchInput = document.querySelector<HTMLInputElement>('.bk-select-search-input');
    expect(searchInput).not.toBeNull();
    searchInput!.value = 'pr';
    searchInput!.dispatchEvent(new Event('input', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getOptionNames()).toEqual(['prod']);
    });
    searchInput!.value = '';
    searchInput!.dispatchEvent(new Event('input', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getOptionNames()).toHaveLength(5);
    });

    getVisibleOptions()[1]?.click();

    await vi.waitFor(() => {
      expect(listQueries.at(-1)?.stage_names).toBe('prod');
      expect(categoryQueries.at(-1)?.stage_names).toBe('prod');
      expect(router.currentRoute.value.query.stage).toBe('prod');
    });
    expect(getTrigger()?.textContent).toMatch(/环境:\s*prod/);
    expect(getTrigger()?.getAttribute('aria-pressed')).toBe('true');

    getTrigger()?.querySelector<HTMLElement>('.icon-ag-close-circle-filled')?.click();
    await vi.waitFor(() => {
      expect(listQueries.at(-1)?.stage_names).toBeUndefined();
      expect(categoryQueries.at(-1)?.stage_names).toBeUndefined();
      expect(router.currentRoute.value.query.stage).toBeUndefined();
    });
    expect(getTrigger()?.textContent).toContain('全部环境');
  });

  it('从 URL 恢复环境筛选，并用于首屏列表与分类统计请求', async () => {
    listQueries.length = 0;
    categoryQueries.length = 0;
    await mountMcpMarket('/mcp-market?stage=stag');

    await vi.waitFor(() => {
      expect(getTrigger()?.textContent).toMatch(/环境:\s*stag/);
      expect(listQueries.at(-1)?.stage_names).toBe('stag');
      expect(categoryQueries.at(-1)?.stage_names).toBe('stag');
    });
  });

  it('真实环境 all 与「全部环境」互不冲突，大小写不同的同名环境不会互相覆盖', async () => {
    listQueries.length = 0;
    categoryQueries.length = 0;
    stageResult.list = [
      {
        name: 'Prod',
        mcp_server_count: 1,
      },
      {
        name: 'prod',
        mcp_server_count: 2,
      },
      {
        name: 'all',
        mcp_server_count: 3,
      },
      {
        name: 'dev',
        mcp_server_count: 4,
      },
    ];
    const router = await mountMcpMarket();

    await vi.waitFor(() => {
      expect(getTrigger()?.textContent).toContain('全部环境');
    });
    getTrigger()?.click();
    await vi.waitFor(() => {
      expect(getVisibleOptions()).toHaveLength(5);
    });
    expect(getOptionNames()).toEqual(['全部环境', 'Prod', 'prod', 'all', 'dev']);

    // 选择真实环境 all 必须按 stage_names=all 查询，而不是被当成未筛选
    getVisibleOptions()[3]?.click();
    await vi.waitFor(() => {
      expect(listQueries.at(-1)?.stage_names).toBe('all');
      expect(categoryQueries.at(-1)?.stage_names).toBe('all');
      expect(router.currentRoute.value.query.stage).toBe('all');
    });
    expect(getTrigger()?.textContent).toMatch(/环境:\s*all/);

    getTrigger()?.querySelector<HTMLElement>('.icon-ag-close-circle-filled')?.click();
    await vi.waitFor(() => {
      expect(listQueries.at(-1)?.stage_names).toBeUndefined();
      expect(router.currentRoute.value.query.stage).toBeUndefined();
    });
  });

  it('清空筛选只刷新一次分类统计', async () => {
    listQueries.length = 0;
    categoryQueries.length = 0;
    await mountMcpMarket();

    await vi.waitFor(() => {
      expect(getTrigger()?.textContent).toContain('全部环境');
    });
    getTrigger()?.click();
    await vi.waitFor(() => {
      expect(getVisibleOptions()).toHaveLength(5);
    });
    const prodIndex = getOptionNames().indexOf('prod');
    expect(prodIndex).toBeGreaterThan(-1);
    getVisibleOptions()[prodIndex]?.click();
    await vi.waitFor(() => {
      expect(listQueries.at(-1)?.stage_names).toBe('prod');
      expect(categoryQueries.at(-1)?.stage_names).toBe('prod');
    });

    const clearFilter = document.querySelector<HTMLElement>('.search-empty-tips span');
    expect(clearFilter).not.toBeNull();
    categoryQueries.length = 0;
    clearFilter?.click();

    await vi.waitFor(() => {
      expect(categoryQueries.length).toBeGreaterThan(0);
    });
    await new Promise(resolve => setTimeout(resolve, 100));
    expect(categoryQueries).toHaveLength(1);
  });
});
