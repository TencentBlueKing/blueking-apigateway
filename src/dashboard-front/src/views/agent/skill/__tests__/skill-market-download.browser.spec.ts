import { defineComponent, h } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { Loading } from 'bkui-vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { vIntersectionObserver } from '@vueuse/components';
import { renderWithApp } from '@/components/__tests__/browser-render';
import SkillMarket from '@/views/agent/skill/Index.vue';
import type { IMarketSkillListItem } from '@/services/types/skill';

const downloadSkill = vi.hoisted(() => vi.fn(async () => undefined));

const skill: IMarketSkillListItem = {
  skill_id: 'p_demo_download',
  type: 'platform',
  name: 'demo-download',
  display_name: 'Demo Download',
  description: 'demo',
  tags: [],
  version: '1.0.0',
  gateway: null,
  related_gateways: [],
  download_count: 2,
  published_time: '2026-01-01 00:00:00',
};

vi.mock('@/services/source/skill', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/source/skill')>();
  return {
    ...original,
    getSkillList: vi.fn(async () => ({
      results: [skill],
      count: 1,
    })),
    getSkillCounts: vi.fn(async () => ({
      platform: 1,
      gateway: 0,
    })),
    getSkillTags: vi.fn(async () => []),
    downloadSkill,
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

  return router;
};

describe('Skill 市场卡片直接下载', () => {
  it('点击下载数直接下载当前 Skill 并同步下载数，不进入详情', async () => {
    const router = await mountSkillMarket();

    await vi.waitFor(() => {
      expect(document.querySelector('.download-trigger')).not.toBeNull();
    });
    const trigger = document.querySelector<HTMLElement>('.download-trigger');
    expect(trigger?.textContent?.trim()).toBe('2');

    trigger?.click();

    await vi.waitFor(() => {
      expect(downloadSkill).toHaveBeenCalledWith('p_demo_download');
      expect(document.querySelector('.download-trigger')?.textContent?.trim()).toBe('3');
    });
    expect(router.currentRoute.value.name).toBe('SkillMarket');
  });
});
