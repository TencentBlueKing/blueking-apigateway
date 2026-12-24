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
    content: '## 请求地址\n\n| 环境 | 请求方法 | 请求地址 |\n| --- | --- | --- |\n| prod | GET | https://bkapi-dev.paas3-dev.bktencent.com/api/bk-apigateway/prod/api/v2/open/gateways/ |',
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

describe('ServerTools 1440 视口小屏幕布局', () => {
  it('工具基本信息在窄宽度下自动换行展示，不溢出主内容区', async () => {
    const Host = defineComponent({
      setup() {
        return () => h('div', { style: 'width: 697px; height: 600px' }, h(ServerTools, {
          page: 'market',
          server: {
            id: 12,
            name: 'bk-apigateway-prod-context',
            title: '蓝鲸网关-Context',
            description: '',
            tools: [TOOL],
          } as unknown as IMCPServerRetrieveOutput,
        }));
      },
    });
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
});
