import { defineComponent, h } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Loading } from 'bkui-vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import McpMarket from '@/views/agent/mcp-market/Index.vue';
import type { IMCPServerListOutput } from '@/services/types/mcp-marketplace';

const listCalls = vi.hoisted(() => [] as Array<{
  offset: number
  limit: number
  stage_names?: string
}>);
// 模拟服务端返回数量不足一页：大于 0 时只返回前 N 条，用于验证视口未填满会继续补载
const listPageLimit = vi.hoisted(() => ({ value: 0 }));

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

vi.mock('@/services/source/mcp-marketplace', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/source/mcp-marketplace')>();
  return {
    ...original,
    getMcpMarketplace: vi.fn(async ({ offset = 0, limit = 0, stage_names }: {
      offset?: number
      limit?: number
      stage_names?: string
    }) => {
      listCalls.push({
        offset,
        limit,
        stage_names,
      });
      const size = listPageLimit.value > 0 ? Math.min(limit, listPageLimit.value) : limit;
      return {
        results: Array.from({ length: size }, (_, index) => createServer(offset + index)),
        count: 500,
      };
    }),
    getMcpMarketplaceCategories: vi.fn(async () => []),
    getMcpMarketplaceStages: vi.fn(async () => [
      {
        name: 'prod',
        mcp_server_count: 500,
      },
    ]),
    getMarketplaceBatchConfigs: vi.fn(async () => ({})),
  };
});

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

  // 复刻 agent 布局里的滚动容器，AgentMarketHome 会用它量取可见高度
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
};

describe('MCP 市场首屏列表请求', () => {
  beforeEach(() => {
    listCalls.length = 0;
    listPageLimit.value = 0;
  });

  it('banner 图片懒加载完成后，不重复请求第一页', async () => {
    await mountMcpMarket();

    // 等 banner 图片真正解码完成，再多等一段时间给高度监听回调
    const bannerImg = document.querySelector<HTMLImageElement>('.agent-market-banner img');
    expect(bannerImg).not.toBeNull();
    await vi.waitFor(() => {
      expect(bannerImg?.complete).toBe(true);
    });
    await new Promise(resolve => setTimeout(resolve, 300));

    // 第一页只请求一次：banner 图片撑开高度属于被动布局变化，不能触发第一页重载
    expect(listCalls.filter(call => call.offset === 0)).toHaveLength(1);
    // 任何一组分页参数都不应重复请求
    const params = listCalls.map(call => `${call.offset}/${call.limit}`);
    expect(params).toHaveLength(new Set(params).size);
  });

  it('关闭 banner 后只重载一次第一页', async () => {
    await mountMcpMarket();
    await new Promise(resolve => setTimeout(resolve, 400));
    const beforeClose = listCalls.length;
    expect(beforeClose).toBeGreaterThan(0);

    document.querySelector<HTMLElement>('.banner-close')?.click();
    await new Promise(resolve => setTimeout(resolve, 600));

    // 关闭 banner 属于用户主动操作：按新视口重载第一页，且只能发一条列表请求
    const callsAfterClose = listCalls.slice(beforeClose);
    expect(callsAfterClose).toHaveLength(1);
    expect(callsAfterClose[0].offset).toBe(0);
  });

  it('切换筛选只重载第一页，不自动补载下一页', async () => {
    await mountMcpMarket();
    await new Promise(resolve => setTimeout(resolve, 400));

    const getStageFilterOptions = () => Array.from(document.querySelectorAll<HTMLElement>('.bk-select-option'))
      .filter(option => option.style.display !== 'none' && option.querySelector('[data-stage-option-label]'));

    document.querySelector<HTMLButtonElement>('button[aria-pressed]')?.click();
    await vi.waitFor(() => {
      expect(getStageFilterOptions()).toHaveLength(2);
    });
    getStageFilterOptions()[1]?.click();
    await new Promise(resolve => setTimeout(resolve, 600));

    // 切换筛选只重载第一页，不因列表布局尚未稳定误触发自动补载下一页
    const callsAfterFilter = listCalls.filter(call => call.stage_names === 'prod');
    expect(callsAfterFilter).toHaveLength(1);
    expect(callsAfterFilter[0].offset).toBe(0);
  });

  it('切换来源筛选重载后，已勾选卡片的勾选框与高亮保持一致', async () => {
    await mountMcpMarket();

    await vi.waitFor(() => {
      expect(document.querySelectorAll('.ag-mcp-card-wrapper').length).toBeGreaterThan(0);
    });
    const firstCard = document.querySelector<HTMLElement>('.ag-mcp-card-wrapper')!;
    const checkbox = firstCard.querySelector<HTMLInputElement>('input[type="checkbox"]')!;
    checkbox.click();
    await vi.waitFor(() => {
      expect(firstCard.classList.contains('is-checked')).toBe(true);
      expect(checkbox.checked).toBe(true);
    });

    // 切换到「官方」来源 tab 触发列表重载，新挂载的卡片应回填选中态
    const officialTab = Array.from(document.querySelectorAll<HTMLElement>('.mcp-server-tab-item'))
      .find(tab => tab.textContent?.includes('官方'));
    officialTab?.click();
    await vi.waitFor(() => {
      expect(document.querySelectorAll('.ag-mcp-card-wrapper')).toHaveLength(0);
    });

    await vi.waitFor(() => {
      const cardAfterReload = document.querySelector<HTMLElement>('.ag-mcp-card-wrapper');
      expect(cardAfterReload?.classList.contains('is-checked')).toBe(true);
      expect(cardAfterReload?.querySelector<HTMLInputElement>('input[type="checkbox"]')?.checked).toBe(true);
    });
  });

  it('视口未填满时继续自动补载下一页', async () => {
    listPageLimit.value = 3;
    await mountMcpMarket();
    const firstLimit = listCalls[0]?.limit ?? 0;
    expect(firstLimit).toBeGreaterThan(3);

    await vi.waitFor(() => {
      expect(listCalls.length).toBeGreaterThan(1);
    }, { timeout: 2000 });

    // 首屏返回数量不足以填满视口时，应继续补载下一页（按首屏 limit 偏移），而不是等用户滚动
    expect(listCalls[0].offset).toBe(0);
    expect(listCalls.some(call => call.offset === firstLimit)).toBe(true);
  });
});
