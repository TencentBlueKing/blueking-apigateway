import '@/styles/index.scss';
import { defineComponent, h } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import McpAccessConfig from '@/components/mcp/mcp-access-config/Index.vue';
import { renderWithApp } from '@/components/__tests__/browser-render';

const CONFIG_TABS = ['WorkBuddy Code', 'Grok Build', 'Claude', 'VSCode', 'AIDev'].map((displayName, index) => ({
  name: `client-${index}`,
  display_name: displayName,
  install_url: '',
  content: `\`\`\`json\n{"name":"${displayName}"}\n\`\`\``,
}));

const mountInPanel = async (width: number) => {
  const Host = defineComponent({
    setup() {
      return () => h('div', { style: `width: ${width}px` }, h(McpAccessConfig, {
        list: CONFIG_TABS,
      }));
    },
  });
  return renderWithApp(Host);
};

describe('McpAccessConfig 配置项页签展示', () => {
  it('常规面板宽度下所有页签单行完整展示，不省略且保留完整标题提示', async () => {
    const { screen } = await mountInPanel(520);

    await vi.waitFor(() => {
      expect(screen.container.querySelectorAll('.bk-tab-header-item')).toHaveLength(CONFIG_TABS.length);
    });
    const nav = screen.container.querySelector<HTMLElement>('.bk-tab-header-nav')!;
    const items = Array.from(screen.container.querySelectorAll<HTMLElement>('.bk-tab-header-item'));
    const firstTop = items[0].getBoundingClientRect().top;

    expect(nav.scrollWidth).toBeLessThanOrEqual(nav.clientWidth + 1);
    items.forEach((item, index) => {
      expect(Math.abs(item.getBoundingClientRect().top - firstTop)).toBeLessThanOrEqual(1);
      expect(item.textContent?.trim()).toBe(CONFIG_TABS[index].display_name);
      expect(item.querySelector('[title]')?.getAttribute('title')).toBe(CONFIG_TABS[index].display_name);
      expect(item.scrollWidth).toBeLessThanOrEqual(item.clientWidth + 1);
    });
  });

  it('极窄面板下页签保持完整可横向滚动，不截断文字', async () => {
    const { screen } = await mountInPanel(320);

    await vi.waitFor(() => {
      expect(screen.container.querySelectorAll('.bk-tab-header-item')).toHaveLength(CONFIG_TABS.length);
    });
    const nav = screen.container.querySelector<HTMLElement>('.bk-tab-header-nav')!;
    const style = getComputedStyle(nav);

    expect(nav.scrollWidth).toBeGreaterThan(nav.clientWidth);
    expect(['auto', 'scroll']).toContain(style.overflowX);
    screen.container.querySelectorAll<HTMLElement>('.bk-tab-header-item').forEach((item) => {
      expect(item.scrollWidth).toBeLessThanOrEqual(item.clientWidth + 1);
      expect(getComputedStyle(item).textOverflow).not.toBe('ellipsis');
    });
  });
});
