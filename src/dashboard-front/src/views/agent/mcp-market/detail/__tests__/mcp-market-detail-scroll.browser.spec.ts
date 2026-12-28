import '@/styles/index.scss';
import { defineComponent, h } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import McpMarketDetail from '@/views/agent/mcp-market/detail/Index.vue';

vi.mock('vue-router', () => ({
  useRoute: () => ({
    params: { id: '12' },
    query: {},
  }),
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock('@vueuse/router', async () => {
  const { ref } = await import('vue');
  return { useRouteParams: () => ref(12) };
});

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getServer: vi.fn(),
  getServerTools: vi.fn(),
  getServerToolDoc: vi.fn(),
}));

vi.mock('@/services/source/mcp-marketplace', () => ({
  getMcpServerDetails: vi.fn().mockResolvedValue({
    id: 12,
    name: 'demo-mcp',
    title: 'Demo MCP',
    description: 'demo',
    tools_count: 40,
    prompts_count: 0,
    tools: Array.from({ length: 40 }, (_, i) => ({
      id: i + 1,
      name: `tool_${i + 1}`,
      tool_name: `tool_${i + 1}`,
      description: `description ${i + 1}`,
      labels: [],
    })),
  }),
  getMarketplaceServerConfigs: vi.fn().mockResolvedValue({
    configs: [{
      name: 'CodeBuddy',
      display_name: 'CodeBuddy',
      install_url: 'https://example.com/mcp',
      content: [
        '```json',
        ...Array.from({ length: 60 }, (_, i) => `  "key_${i}": "value_${i}",`),
        '```',
      ].join('\n'),
    }],
  }),
  getMcpServerToolDoc: vi.fn().mockResolvedValue({
    type: 'http',
    content: Array.from({ length: 80 }, (_, i) => `## Section ${i}\n\n${'content '.repeat(30)}`).join('\n\n'),
    updated_time: '2026-12-23 14:16:19+0800',
    schema: {},
  }),
}));

const Host = defineComponent({
  props: {
    viewHeight: {
      type: String,
      default: '900px',
    },
  },

  setup(props) {
    return () => h('div', {
      style: {
        'height': props.viewHeight,
        'overflow': 'auto',
        '--ag-content-view-height': props.viewHeight,
      },
    }, h(McpMarketDetail));
  },
});

describe('MCP 市场详情分栏滚动', () => {
  it('工具列表、正文与右侧配置栏各自滚动且滚动条样式一致', async () => {
    const { screen } = await renderWithApp(Host);

    await vi.waitFor(() => {
      expect(screen.container.querySelector('#toolDocMarkdown')).not.toBeNull();
    });

    const host = screen.container.firstElementChild as HTMLElement;
    const topBar = screen.container.querySelector<HTMLElement>('.top-bar')!;
    const tabWrapper = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;
    const tabHeader = screen.container.querySelector<HTMLElement>('.mcp-tab .bk-tab-header')!;
    const tabContent = screen.container.querySelector<HTMLElement>('.mcp-tab .bk-tab-content')!;
    const toolList = screen.container.querySelector<HTMLElement>('.tool-list')!;
    const mainContent = screen.container.querySelector<HTMLElement>('.main-content-wrap')!;
    const asideContent = screen.container.querySelector<HTMLElement>(
      '.tab-wrapper .bk-resize-layout-right > .bk-resize-layout-aside .bk-resize-layout-aside-content',
    )!;

    asideContent.scrollTop = 200;

    expect(host.scrollHeight).toBeLessThanOrEqual(host.clientHeight + 1);
    expect(host.scrollTop).toBe(0);
    expect(getComputedStyle(topBar).position).not.toBe('sticky');
    expect(getComputedStyle(tabWrapper).position).not.toBe('sticky');
    expect(getComputedStyle(tabContent).overflowY).toBe('auto');
    expect(getComputedStyle(tabHeader).marginBottom).toBe('0px');
    expect(getComputedStyle(toolList, '::-webkit-scrollbar').backgroundColor).toBe('rgba(0, 0, 0, 0)');
    expect(getComputedStyle(toolList, '::-webkit-scrollbar-track').backgroundColor).toBe('rgba(0, 0, 0, 0)');
    const collapseBtn = screen.container.querySelector<HTMLElement>(
      '.bk-resize-layout-left > .bk-resize-layout-aside .bk-resize-collapse',
    )!;
    expect(getComputedStyle(collapseBtn).backgroundColor).toBe('rgb(220, 222, 229)');
    expect(toolList.scrollHeight).toBeGreaterThan(toolList.clientHeight);
    expect(mainContent.scrollHeight).toBeGreaterThan(mainContent.clientHeight);
    expect(getComputedStyle(mainContent, '::-webkit-scrollbar').width)
      .toBe(getComputedStyle(toolList, '::-webkit-scrollbar').width);
    expect(getComputedStyle(asideContent).overflowY).toBe('auto');
    expect(asideContent.scrollHeight).toBeGreaterThan(asideContent.clientHeight);
    expect(asideContent.scrollTop).toBeGreaterThan(0);
  });

  it('短视口下页签保留最小高度，页面滚动可恢复完整内容', async () => {
    const { screen } = await renderWithApp(Host, {
      props: { viewHeight: '600px' },
    });

    await vi.waitFor(() => {
      expect(screen.container.querySelector('#toolDocMarkdown')).not.toBeNull();
    });

    const host = screen.container.firstElementChild as HTMLElement;
    const wrapper = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;
    host.scrollTop = host.scrollHeight;

    expect(wrapper.clientHeight).toBeGreaterThanOrEqual(320);
    expect(host.scrollHeight).toBeGreaterThan(host.clientHeight);
    expect(wrapper.getBoundingClientRect().bottom)
      .toBeLessThanOrEqual(host.getBoundingClientRect().bottom + 1);
  });
});
