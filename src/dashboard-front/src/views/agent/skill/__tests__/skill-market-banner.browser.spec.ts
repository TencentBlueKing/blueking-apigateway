import { defineComponent, h } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { Loading } from 'bkui-vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import SkillMarket from '@/views/agent/skill/Index.vue';
import type { IMarketSkillListItem } from '@/services/types/skill';

const listCalls = vi.hoisted(() => [] as Array<{
  offset: number
  limit: number
}>);

const createSkill = (index: number): IMarketSkillListItem => ({
  skill_id: `skill_${index}`,
  type: 'platform',
  name: `skill-${index}`,
  display_name: `Skill ${index}`,
  description: 'demo',
  tags: [],
  version: '1.0.0',
  gateway: null,
  related_gateways: [],
  download_count: 0,
  published_time: '2026-01-01 00:00:00',
});

vi.mock('@/services/source/skill', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/source/skill')>();
  return {
    ...original,
    getSkillList: vi.fn(async ({ offset = 0, limit = 0 }) => {
      listCalls.push({
        offset,
        limit,
      });
      return {
        results: Array.from({ length: limit }, (_, index) => createSkill(offset + index)),
        count: 500,
      };
    }),
    getSkillCounts: vi.fn(async () => ({
      platform: 500,
      gateway: 0,
    })),
    getSkillTags: vi.fn(async () => []),
  };
});

const mountSkillMarket = async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/skill',
        name: 'SkillMarket',
        component: SkillMarket,
      },
      {
        path: '/skill/:skillId',
        name: 'SkillMarketDetails',
        component: { render: () => null },
      },
    ],
  });
  await router.push('/skill');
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
      }, h(SkillMarket));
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

describe('Skill 市场 banner 交互', () => {
  it('关闭 banner 后只重载一次第一页', async () => {
    await mountSkillMarket();

    const firstPageCalls = () => listCalls.filter(call => call.offset === 0);
    await vi.waitFor(() => {
      expect(firstPageCalls().length).toBeGreaterThan(0);
    });
    const firstLimit = firstPageCalls()[0].limit;
    const beforeClose = listCalls.length;

    const closeButton = document.querySelector<HTMLElement>('.agent-market-banner .banner-close');
    expect(closeButton).not.toBeNull();
    closeButton?.click();
    await new Promise(resolve => setTimeout(resolve, 600));

    // 关闭 banner 属于用户主动操作：按新视口重载第一页，且只能发一条列表请求
    const callsAfterClose = listCalls.slice(beforeClose);
    expect(callsAfterClose).toHaveLength(1);
    expect(callsAfterClose[0].offset).toBe(0);
    // 视口腾出 banner 高度后可见卡片数不会变少
    expect(callsAfterClose[0].limit).toBeGreaterThanOrEqual(firstLimit);
  });
});
