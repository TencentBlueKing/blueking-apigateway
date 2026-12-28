import '@/styles/index.scss';
import { defineComponent, h } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import type { IMCPServerRetrieveOutput } from '@/services/types/gateway/mcp-server/server.ts';
import ServerTools from '@/views/mcp-server/components/ServerTools.vue';

vi.mock('vue-router', () => ({
  useRoute: () => ({
    query: {},
    params: { id: '12' },
  }),
}));

vi.mock('@vueuse/router', async () => {
  const { ref } = await import('vue');
  return {
    useRouteParams: () => ref(12),
  };
});

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getServer: vi.fn(),
  getServerTools: vi.fn(),
  getServerToolDoc: vi.fn(),
}));

vi.mock('@/services/source/mcp-marketplace', () => ({
  getMcpServerToolDoc: vi.fn().mockResolvedValue({
    type: 'http',
    content: Array.from(
      { length: 80 },
      (_, i) => `## Section ${i}\n\n${'content '.repeat(30)}`,
    ).join('\n\n'),
    updated_time: '2026-12-23 14:16:19+0800',
    schema: {},
  }),
}));

const TOOL = {
  id: 1,
  name: 'list_gateways',
  tool_name: 'list_gateways',
  description: '查询网关列表',
  method: 'GET',
  path: '/api/v2/open/gateways/',
  verified_app_required: true,
  verified_user_required: false,
  resource_perm_required: false,
  allow_apply_permission: false,
  labels: [],
};

const Host = defineComponent({
  props: {
    tools: {
      type: Array,
      default: () => [TOOL],
    },

    width: {
      type: String,
      default: '697px',
    },
  },

  setup(props) {
    return () => h('div', { style: `width: ${props.width}; height: 600px` }, h(ServerTools, {
      page: 'market',
      server: {
        id: 12,
        name: 'bk-apigateway-prod-context',
        title: '蓝鲸网关-Context',
        description: '',
        tools: props.tools,
      } as unknown as IMCPServerRetrieveOutput,
    }));
  },
});

describe('ServerTools 1440 视口小屏幕布局', () => {
  it('工具基本信息在窄宽度下自动换行展示，不溢出主内容区', async () => {
    const { screen } = await renderWithApp(Host);

    await vi.waitFor(() => {
      expect(screen.container.querySelector('.tool-basics')).not.toBeNull();
    });
    const mainContent = screen.container.querySelector<HTMLElement>('.main-content-wrap')!;
    const basics = screen.container.querySelector<HTMLElement>('.tool-basics')!;
    const cells = Array.from(screen.container.querySelectorAll<HTMLElement>('.basic-cell'));

    expect(basics.scrollWidth).toBeLessThanOrEqual(basics.clientWidth + 1);
    expect(basics.getBoundingClientRect().right).toBeLessThanOrEqual(mainContent.getBoundingClientRect().right + 1);
    cells.forEach((cell) => {
      expect(cell.getBoundingClientRect().right).toBeLessThanOrEqual(mainContent.getBoundingClientRect().right + 1);
    });
  });

  it('搜索框固定，工具列表与详情正文各自滚动且滚动条样式一致', async () => {
    const manyTools = Array.from({ length: 40 }, (_, i) => ({
      ...TOOL,
      id: i + 1,
      name: `tool_${i + 1}`,
      tool_name: `tool_${i + 1}`,
      description: `description ${i + 1}`,
    }));
    const { screen } = await renderWithApp(Host, {
      props: {
        tools: manyTools,
        width: '1200px',
      },
    });

    await vi.waitFor(() => {
      expect(screen.container.querySelector('#toolDocMarkdown')).not.toBeNull();
    });

    const wrapper = screen.container.querySelector<HTMLElement>('.mcp-tool-wrapper')!;
    const header = screen.container.querySelector<HTMLElement>('.left-aside-header')!;
    const toolList = screen.container.querySelector<HTMLElement>('.tool-list')!;
    const mainContent = screen.container.querySelector<HTMLElement>('.main-content-wrap')!;
    const asideContent = screen.container.querySelector<HTMLElement>(
      '.bk-resize-layout-left > .bk-resize-layout-aside .bk-resize-layout-aside-content',
    )!;
    const headerTop = header.getBoundingClientRect().top;

    toolList.scrollTop = 300;
    mainContent.scrollTop = 300;

    expect(header.getBoundingClientRect().top).toBe(headerTop);
    expect(toolList.scrollHeight).toBeGreaterThan(toolList.clientHeight);
    expect(toolList.scrollTop).toBeGreaterThan(0);
    expect(mainContent.scrollHeight).toBeGreaterThan(mainContent.clientHeight);
    expect(mainContent.scrollTop).toBeGreaterThan(0);
    expect(asideContent.scrollHeight).toBeLessThanOrEqual(asideContent.clientHeight + 1);
    expect(getComputedStyle(mainContent, '::-webkit-scrollbar').width)
      .toBe(getComputedStyle(toolList, '::-webkit-scrollbar').width);
    const leftAside = screen.container.querySelector<HTMLElement>(
      '.bk-resize-layout-left > .bk-resize-layout-aside',
    )!;
    const leftAsideWrap = screen.container.querySelector<HTMLElement>('.left-aside-wrap')!;
    expect(getComputedStyle(wrapper).backgroundColor).toBe('rgb(255, 255, 255)');
    expect(getComputedStyle(leftAside).borderRightWidth).toBe('0px');
    expect(getComputedStyle(leftAsideWrap, '::after').top).toBe('16px');
    expect(getComputedStyle(leftAsideWrap, '::after').bottom).toBe('16px');
    expect(getComputedStyle(leftAsideWrap, '::after').backgroundColor).toBe('rgb(234, 235, 240)');
    expect(getComputedStyle(mainContent, '::-webkit-scrollbar').height).toBe('4px');
    expect(getComputedStyle(mainContent, '::-webkit-scrollbar-thumb').width).toBe('5px');
    const toolItem = screen.container.querySelector<HTMLElement>('.tool-item')!;
    expect(getComputedStyle(toolList).paddingLeft).toBe('8px');
    expect(getComputedStyle(toolList).paddingRight).toBe('8px');
    expect(getComputedStyle(toolItem).paddingRight).toBe('8px');
    expect(getComputedStyle(toolItem).borderRadius)
      .toBe(getComputedStyle(document.documentElement).getPropertyValue('--ag-radius-sm').trim());
    expect(toolItem.getBoundingClientRect().left).toBe(toolList.getBoundingClientRect().left + 8);
    expect(toolList.getBoundingClientRect().right - toolItem.getBoundingClientRect().right).toBeGreaterThanOrEqual(8);
  });
});
