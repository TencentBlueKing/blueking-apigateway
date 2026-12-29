import { defineComponent, h, nextTick } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Loading } from 'bkui-vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import McpMarket from '@/views/agent/mcp-market/Index.vue';
import type { IMCPServerListOutput } from '@/services/types/mcp-marketplace';

const mockState = vi.hoisted(() => ({
  delay: {} as Record<string, number>,
  fail: {} as Record<string, boolean>,
  startedCalls: [] as Array<{ categories?: string }>,
  resolvedCalls: [] as Array<{ categories?: string }>,
}));

const createServer = (index: number): IMCPServerListOutput => ({
  id: index,
  name: `server-${index}`,
  title: `Server ${index}`,
  description: 'demo',
  is_public: true,
  labels: [],
  resource_names: [],
  tool_names: [],
  status: 0,
  protocol_type: 'streamable_http',
  stage: {
    id: 0,
    name: '',
  },
  gateway: {
    id: 0,
    name: '',
    display_name: '',
    maintainers: [],
    is_official: false,
  },
  tools_count: 0,
  prompts_count: 0,
  url: '',
  updated_time: '2026-01-01 00:00:00',
  created_time: '2026-01-01 00:00:00',
  categories: [],
  is_official: false,
  is_featured: false,
  oauth2_public_client_enabled: false,
  oauth2_personal_client_enabled: false,
});

const ALL_CATEGORIES = [
  {
    id: 1,
    name: '未分类',
    display_name: '未分类',
    description: '',
    sort_order: 1,
    mcp_server_count: 19,
  },
  {
    id: 2,
    name: '监控告警',
    display_name: '监控告警',
    description: '',
    sort_order: 2,
    mcp_server_count: 17,
  },
];

vi.mock('@/services/source/mcp-marketplace', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/source/mcp-marketplace')>();
  return {
    ...original,
    getMcpMarketplace: vi.fn(async ({
      offset = 0,
      limit = 0,
      categories,
    }: {
      offset?: number
      limit?: number
      categories?: string
    }) => {
      const key = categories ?? 'all';
      mockState.startedCalls.push({ categories });
      if (mockState.delay[key]) {
        await new Promise(resolve => setTimeout(resolve, mockState.delay[key]));
      }
      if (mockState.fail[key]) {
        throw new Error('mock request failed');
      }
      mockState.resolvedCalls.push({ categories });
      return {
        results: Array.from({ length: limit }, (_, index) => createServer(offset + index)),
        count: categories === '未分类' ? 19 : categories === 'Official' ? 5 : 36,
      };
    }),
    getMcpMarketplaceCategories: vi.fn(async () => ALL_CATEGORIES),
    getMcpMarketplaceStages: vi.fn(async () => []),
    getMarketplaceBatchConfigs: vi.fn(async () => ({})),
  };
});

const allCountText = () => document.querySelector('.categorize-all .categorize-count')?.textContent?.trim();

const observeCountTransitions = () => {
  const readValue = () => {
    const count = document.querySelector('.categorize-all .categorize-count');
    return count?.querySelector('.count-loading') ? 'loading' : count?.textContent?.trim() ?? '';
  };
  const transitions: string[] = [readValue()];
  let loadingAnimationName = '';
  const observer = new MutationObserver(() => {
    const count = document.querySelector('.categorize-all .categorize-count');
    const spinner = count?.querySelector<HTMLElement>('.count-loading');
    if (spinner && !loadingAnimationName) {
      loadingAnimationName = getComputedStyle(spinner).animationName;
    }
    const value = spinner ? 'loading' : count?.textContent?.trim() ?? '';
    if (value && transitions[transitions.length - 1] !== value) {
      transitions.push(value);
    }
  });
  observer.observe(document.querySelector('.categorize-all')!, {
    childList: true,
    characterData: true,
    subtree: true,
  });
  return {
    transitions,
    getLoadingAnimationName: () => loadingAnimationName,
    stop: () => observer.disconnect(),
  };
};

const mountMcpMarket = async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/mcp-market',
        name: 'McpMarket',
        component: McpMarket,
      },
      {
        path: '/mcp-market/:id',
        name: 'McpMarketDetails',
        component: { render: () => null },
      },
    ],
  });
  await router.push('/mcp-market');
  await router.isReady();

  const Host = defineComponent({
    setup() {
      return () => h('div', {
        class: 'default-header-view',
        style: {
          'height': '816px',
          'overflow': 'auto',
          '--ag-content-view-height': '816px',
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
};

const getCategory = (name: string) => Array.from(document.querySelectorAll<HTMLElement>('.categorize-item'))
  .find(item => item.textContent?.includes(name))!;
const getTab = (name: string) => Array.from(document.querySelectorAll<HTMLElement>('.mcp-server-tab-item'))
  .find(tab => tab.textContent?.includes(name))!;

describe('MCP 市场「全部」数量', () => {
  beforeEach(() => {
    mockState.delay = {};
    mockState.fail = {};
    mockState.startedCalls = [];
    mockState.resolvedCalls = [];
  });

  it('只切换左侧分类时「全部」不显示 loading，数量也不变化', async () => {
    await mountMcpMarket();
    await vi.waitFor(() => {
      expect(allCountText()).toBe('36');
    });

    const observer = observeCountTransitions();
    getCategory('未分类').click();
    await vi.waitFor(() => {
      expect(mockState.resolvedCalls.some(call => call.categories === '未分类')).toBe(true);
    });
    getCategory('监控告警').click();
    await vi.waitFor(() => {
      expect(mockState.resolvedCalls.some(call => call.categories === '监控告警')).toBe(true);
    });
    document.querySelector<HTMLElement>('.categorize-all')!.click();
    await vi.waitFor(() => {
      expect(mockState.resolvedCalls.filter(call => !call.categories).length).toBeGreaterThanOrEqual(2);
    });
    await nextTick();
    observer.stop();

    expect(observer.transitions).toEqual(['36']);
    expect(allCountText()).toBe('36');
  });

  it('总数随筛选变化时显示 loading 与最终数量，不闪现旧数量', async () => {
    mockState.delay.Official = 100;
    await mountMcpMarket();
    await vi.waitFor(() => {
      expect(allCountText()).toBe('36');
    });

    const observer = observeCountTransitions();
    getTab('官方').click();
    await vi.waitFor(() => {
      expect(allCountText()).toBe('5');
    });
    await nextTick();
    observer.stop();

    expect(observer.transitions).toEqual(['36', 'loading', '5']);
    expect(observer.getLoadingAnimationName()).toContain('categorize-count-spin');
  });

  it('请求失败时收起 loading 显示失败占位，并可通过重试恢复', async () => {
    mockState.fail.Official = true;
    await mountMcpMarket();
    await vi.waitFor(() => {
      expect(allCountText()).toBe('36');
    });

    const observer = observeCountTransitions();
    getTab('官方').click();
    await vi.waitFor(() => {
      expect(allCountText()).toBe('--');
    });
    await nextTick();
    expect(document.querySelector('.categorize-all .count-loading')).toBeNull();

    mockState.fail.Official = false;
    const refreshButton = Array.from(document.querySelectorAll<HTMLElement>('.bk-button'))
      .find(button => button.textContent?.trim() === '刷新')!;
    refreshButton.click();
    await vi.waitFor(() => {
      expect(allCountText()).toBe('5');
    });
    await nextTick();
    observer.stop();

    expect(observer.transitions).toEqual(['36', 'loading', '--', 'loading', '5']);
  });

  it('防抖窗口内分类旧响应返回时，不污染「全部」数量', async () => {
    mockState.delay.未分类 = 400;
    await mountMcpMarket();
    await vi.waitFor(() => {
      expect(allCountText()).toBe('36');
    });

    const observer = observeCountTransitions();
    getCategory('未分类').click();
    // 等分类请求真正发出后再切回「全部」，制造响应晚于切换的竞态
    await vi.waitFor(() => {
      expect(mockState.startedCalls.some(call => call.categories === '未分类')).toBe(true);
    });
    document.querySelector<HTMLElement>('.categorize-all')!.click();
    await vi.waitFor(() => {
      expect(mockState.resolvedCalls.some(call => call.categories === '未分类')).toBe(true);
    }, { timeout: 3000 });
    await nextTick();
    observer.stop();

    expect(observer.transitions).toEqual(['36']);
    expect(allCountText()).toBe('36');
  });
});
