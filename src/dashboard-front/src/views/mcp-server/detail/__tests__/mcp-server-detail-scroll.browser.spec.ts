import '@/styles/index.scss';
import { defineComponent, h } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import McpServerDetail from '@/views/mcp-server/detail/Index.vue';

vi.mock('vue-router', () => ({
  useRoute: () => ({
    params: {
      id: '12',
      serverId: '34',
    },
    query: {},
  }),
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
  }),
}));

vi.mock('@/router', () => ({
  default: {
    push: vi.fn(),
    replace: vi.fn(),
  },
}));

vi.mock('@vueuse/router', async () => {
  const { ref } = await import('vue');
  return { useRouteParams: () => ref(12) };
});

const { TOOLS, SERVER, CONFIG_CONTENT } = vi.hoisted(() => {
  const tools = Array.from({ length: 40 }, (_, i) => ({
    id: i + 1,
    name: `tool_${i + 1}`,
    tool_name: `tool_${i + 1}`,
    description: `description ${i + 1}`,
    method: 'GET',
    path: `/api/tool_${i + 1}`,
    labels: [],
  }));
  const prompts = Array.from({ length: 40 }, (_, i) => ({
    id: i + 1,
    name: `prompt_${i + 1}`,
    code: `code_${i + 1}`,
    content: `prompt content ${i + 1}\n${'long prompt detail '.repeat(1000)}`,
    is_public: true,
    labels: [],
  }));
  const configContent = [
    '```json',
    ...Array.from({ length: 60 }, (_, i) => `  "key_${i}": "value_${i}",`),
    '```',
  ].join('\n');

  return {
    TOOLS: tools,
    PROMPTS: prompts,
    CONFIG_CONTENT: configContent,
    SERVER: {
      id: 34,
      name: 'demo-mcp',
      title: 'Demo MCP',
      description: 'demo',
      status: 1,
      is_public: true,
      is_official: false,
      is_featured: false,
      oauth2_public_client_enabled: false,
      raw_response_enabled: false,
      labels: [],
      categories: [],
      prompts,
      tools_count: tools.length,
      url: 'https://example.com/mcp',
      stage: {
        id: 1,
        name: 'prod',
      },
      updated_time: '2026-12-23 14:16:19+0800',
      created_time: '2026-12-23 14:16:19+0800',
    },
  };
});

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getServer: vi.fn().mockResolvedValue(SERVER),
  getServerTools: vi.fn().mockResolvedValue(TOOLS),
  getServerToolDoc: vi.fn().mockResolvedValue({
    type: 'http',
    content: Array.from({ length: 80 }, (_, i) => `## Section ${i}\n\n${'content '.repeat(30)}`).join('\n\n'),
    updated_time: '2026-12-23 14:16:19+0800',
    schema: {},
  }),
  getMcpServerConfigs: vi.fn().mockResolvedValue({
    configs: [{
      name: 'CodeBuddy',
      display_name: 'CodeBuddy',
      content: CONFIG_CONTENT,
      install_url: 'https://example.com/mcp',
    }],
  }),
  getServerGuideDoc: vi.fn().mockResolvedValue({ content: 'guide' }),
  getCustomServerGuideDoc: vi.fn().mockResolvedValue({ content: '' }),
  deleteServer: vi.fn(),
  patchServerStatus: vi.fn(),
}));

const Host = defineComponent({
  props: {
    viewHeight: {
      type: String,
      default: '900px',
    },
  },

  setup(props) {
    useFeatureFlag().flags.ENABLE_MCP_SERVER_PROMPT = true;
    return () => h('div', {
      style: {
        'height': props.viewHeight,
        'overflow': 'auto',
        '--ag-content-view-height': props.viewHeight,
      },
    }, h(McpServerDetail, { gatewayId: 12 }));
  },
});

describe('MCP Server 详情分栏滚动', () => {
  it('搜索框固定，工具列表与正文各自滚动且滚动条样式一致', async () => {
    const { screen } = await renderWithApp(Host);

    await vi.waitFor(() => {
      expect(screen.container.querySelector('#toolDocMarkdown')).not.toBeNull();
    });

    const host = screen.container.firstElementChild as HTMLElement;
    const wrapper = screen.container.querySelector<HTMLElement>('.page-wrapper')!;
    const tabWrapper = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;
    const tabContent = screen.container.querySelector<HTMLElement>('.mcp-tab .bk-tab-content')!;
    const header = screen.container.querySelector<HTMLElement>('.left-aside-header')!;
    const toolList = screen.container.querySelector<HTMLElement>('.tool-list')!;
    const mainContent = screen.container.querySelector<HTMLElement>('.main-content-wrap')!;
    const resizeLayout = screen.container.querySelector<HTMLElement>('.mcp-tool-wrapper .bk-resize-layout')!;
    const headerTop = header.getBoundingClientRect().top;

    toolList.scrollTop = 300;
    mainContent.scrollTop = 300;

    expect(host.scrollHeight).toBeLessThanOrEqual(host.clientHeight + 1);
    expect(getComputedStyle(wrapper).backgroundColor).toBe('rgb(245, 247, 250)');
    expect(getComputedStyle(screen.container.querySelector<HTMLElement>('.mcp-tool-wrapper')!).backgroundColor)
      .toBe('rgb(255, 255, 255)');
    expect(getComputedStyle(tabWrapper).position).not.toBe('sticky');
    expect(getComputedStyle(tabContent).overflowY).toBe('auto');
    expect(header.getBoundingClientRect().top).toBe(headerTop);
    expect(toolList.scrollHeight).toBeGreaterThan(toolList.clientHeight);
    expect(toolList.scrollTop).toBeGreaterThan(0);
    expect(mainContent.scrollHeight).toBeGreaterThan(mainContent.clientHeight);
    expect(mainContent.scrollTop).toBeGreaterThan(0);
    expect(getComputedStyle(mainContent, '::-webkit-scrollbar').width)
      .toBe(getComputedStyle(toolList, '::-webkit-scrollbar').width);
    expect(getComputedStyle(mainContent, '::-webkit-scrollbar').height).toBe('4px');
    expect(getComputedStyle(mainContent, '::-webkit-scrollbar-thumb').width).toBe('5px');
    expect(getComputedStyle(resizeLayout).gap).toBe('16px');
    const gap = mainContent.getBoundingClientRect().left - header.getBoundingClientRect().right;
    expect(gap).toBeGreaterThanOrEqual(16);
    expect(gap).toBeLessThanOrEqual(17);
    const toolItem = screen.container.querySelector<HTMLElement>('.tool-item')!;
    expect(getComputedStyle(toolList).paddingRight).toBe('0px');
    expect(getComputedStyle(toolItem).paddingRight).toBe('16px');
    expect(toolItem.getBoundingClientRect().right).toBe(toolList.getBoundingClientRect().right);
  });

  it('使用指引页签右侧长配置独立滚动，不带动页面滚动', async () => {
    const { screen } = await renderWithApp(Host);

    await vi.waitFor(() => {
      expect(screen.container.querySelector('#toolDocMarkdown')).not.toBeNull();
    });
    await screen.getByText('使用指引').click();

    await vi.waitFor(() => {
      expect(screen.container.querySelector('.tab-wrapper .bk-resize-layout-right > .bk-resize-layout-aside'))
        .not.toBeNull();
    });

    const host = screen.container.firstElementChild as HTMLElement;
    const resizeLayout = screen.container.querySelector<HTMLElement>('.tab-wrapper .bk-resize-layout-right')!;
    const main = screen.container.querySelector<HTMLElement>('.bk-resize-layout-right > .bk-resize-layout-main')!;
    const aside = screen.container.querySelector<HTMLElement>('.bk-resize-layout-right > .bk-resize-layout-aside')!;
    const asideContent = screen.container.querySelector<HTMLElement>(
      '.tab-wrapper .bk-resize-layout-right > .bk-resize-layout-aside .bk-resize-layout-aside-content',
    )!;

    asideContent.scrollTop = 200;

    expect(host.scrollHeight).toBeLessThanOrEqual(host.clientHeight + 1);
    expect(host.scrollTop).toBe(0);
    expect(getComputedStyle(resizeLayout).gap).toBe('16px');
    expect(getComputedStyle(asideContent).overflowY).toBe('auto');
    expect(asideContent.scrollHeight).toBeGreaterThan(asideContent.clientHeight);
    expect(asideContent.scrollTop).toBeGreaterThan(0);
    expect(aside.getBoundingClientRect().left - main.getBoundingClientRect().right)
      .toBeGreaterThanOrEqual(16);
  });

  it('Prompts 页签列表与正文在分栏内各自滚动，不溢出可视区域', async () => {
    const { screen } = await renderWithApp(Host);

    await vi.waitFor(() => {
      expect(screen.container.querySelector('#toolDocMarkdown')).not.toBeNull();
    });
    await screen.getByText('Prompts 40').click();

    await vi.waitFor(() => {
      expect(screen.container.querySelector('.mcp-prompt-list')).not.toBeNull();
    });

    const host = screen.container.firstElementChild as HTMLElement;
    const tabWrapper = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;
    const promptList = screen.container.querySelector<HTMLElement>('.mcp-prompt-list')!;
    const promptContent = screen.container.querySelector<HTMLElement>('.mcp-prompt-wrapper .main-content-wrap')!;

    promptList.scrollTop = 200;
    promptContent.scrollTop = 200;

    expect(host.scrollHeight).toBeLessThanOrEqual(host.clientHeight + 1);
    expect(promptList.scrollHeight).toBeGreaterThan(promptList.clientHeight);
    expect(promptList.scrollTop).toBeGreaterThan(0);
    expect(promptContent.scrollHeight).toBeGreaterThan(promptContent.clientHeight);
    expect(promptContent.scrollTop).toBeGreaterThan(0);
    expect(promptList.getBoundingClientRect().bottom)
      .toBeLessThanOrEqual(tabWrapper.getBoundingClientRect().bottom + 1);
    expect(promptContent.getBoundingClientRect().bottom)
      .toBeLessThanOrEqual(tabWrapper.getBoundingClientRect().bottom + 1);
  });

  it('短视口下页签保留最小高度，页面滚动可恢复完整内容', async () => {
    const { screen } = await renderWithApp(Host, {
      props: { viewHeight: '600px' },
    });

    await vi.waitFor(() => {
      expect(screen.container.querySelector('#toolDocMarkdown')).not.toBeNull();
    });

    const host = screen.container.firstElementChild as HTMLElement;
    const tabWrapper = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;
    host.scrollTop = host.scrollHeight;

    expect(tabWrapper.clientHeight).toBeGreaterThanOrEqual(320);
    expect(host.scrollHeight).toBeGreaterThan(host.clientHeight);
    expect(tabWrapper.getBoundingClientRect().bottom)
      .toBeLessThanOrEqual(host.getBoundingClientRect().bottom + 1);
  });
});
