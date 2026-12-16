import { defineComponent, h } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { Loading } from 'bkui-vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import SkillMarket from '@/views/agent/skill/Index.vue';

vi.mock('@/services/source/skill', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/source/skill')>();
  return {
    ...original,
    getSkillList: vi.fn(async () => ({
      results: [],
      count: 5,
    })),
    // 5 个 Skill 挂了 7 个标签，标签数量求和不能作为「全部」的数量
    getSkillCounts: vi.fn(async () => ({
      platform: 3,
      gateway: 2,
    })),
    getSkillTags: vi.fn(async () => [
      {
        name: 'tag-a',
        skill_count: 4,
      },
      {
        name: 'tag-b',
        skill_count: 3,
      },
    ]),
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

const allCountText = () => document.querySelector('.categorize-all .categorize-count')?.textContent?.trim();

describe('Skill 市场左侧「全部」数量', () => {
  it('展示去重后的 Skill 数，而不是各标签 skill_count 之和', async () => {
    await mountSkillMarket();

    await vi.waitFor(() => {
      expect(allCountText()).toBe('5');
    });
  });
});
