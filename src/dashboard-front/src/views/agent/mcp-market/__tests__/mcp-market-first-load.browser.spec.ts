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
}>);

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
    getMcpMarketplace: vi.fn(async ({ offset = 0, limit = 0 }) => {
      listCalls.push({
        offset,
        limit,
      });
      return {
        results: Array.from({ length: limit }, (_, index) => createServer(offset + index)),
        count: 500,
      };
    }),
    getMcpMarketplaceCategories: vi.fn(async () => []),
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
});
