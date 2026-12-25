import '@/styles/index.scss';
import { defineComponent, h } from 'vue';
import { describe, expect, it } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import type { IMarketSkillView } from '@/types/skill';
import MarketDetail from '@/views/agent/components/MarketDetail.vue';

const skill = {
  skillId: 'g_demo_demo-skill',
  kind: 'gateway',
  status: 'published',
  title: 'Demo Skill',
  name: 'demo-skill',
  version: '1.0.0',
  englishName: null,
  description: '演示 Skill',
  tags: [],
  gateway: null,
  relatedGateways: [],
  publishedAt: '',
  publishedBy: '',
  changelog: null,
  stage: null,
  apis: [],
  versionCount: 20,
  downloadCount: 0,
  publicDownloadUrl: null,
  createdBy: '',
  createdTime: '',
  updatedBy: '',
  updatedTime: '',
  files: [{
    path: 'SKILL.md',
    content: Array.from({ length: 80 }, (_, i) => `## Section ${i}\n\n${'content '.repeat(20)}`).join('\n\n'),
  }],
} as IMarketSkillView;

const Host = defineComponent({
  props: {
    embedded: {
      type: Boolean,
      default: false,
    },

    initialTab: {
      type: String,
      default: 'files',
    },

    viewHeight: {
      type: String,
      default: '600px',
    },

    setViewVar: {
      type: Boolean,
      default: true,
    },

    versionCount: {
      type: Number,
      default: 3,
    },
  },

  setup(props) {
    return () => h('div', {
      style: {
        height: props.viewHeight,
        overflow: 'auto',
        ...(props.setViewVar ? { '--ag-content-view-height': props.viewHeight } : {}),
      },
    }, h(MarketDetail, {
      skill,
      embedded: props.embedded,
      initialTab: props.initialTab as 'files' | 'versions',
      versions: Array.from({ length: props.versionCount }, (_, i) => ({
        version: `1.0.${i}`,
        is_current: i === 0,
        changelog: null,
        published_by: 'admin',
        published_time: '',
      })),
    }));
  },
});

describe('MarketDetail 滚动与视口回退', () => {
  it('常规视口下分栏各自滚动，不产生页面滚动', async () => {
    const { screen } = await renderWithApp(Host);
    const host = screen.container.firstElementChild as HTMLElement;
    const body = screen.container.querySelector<HTMLElement>('.skill-file-body')!;

    expect(host.scrollHeight).toBeLessThanOrEqual(host.clientHeight + 1);
    expect(body.scrollHeight).toBeGreaterThan(body.clientHeight);
  });

  it('未提供 --ag-content-view-height 时 calc 回退生效', async () => {
    const { screen } = await renderWithApp(Host, {
      props: { setViewVar: false },
    });
    const doc = screen.container.querySelector<HTMLElement>('.skill-doc')!;

    expect(getComputedStyle(doc).height).toMatch(/px$/);
  });

  it('短视口下页签保留最小高度，页面滚动可恢复完整内容', async () => {
    const { screen } = await renderWithApp(Host, {
      props: { viewHeight: '420px' },
    });
    const wrapper = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;
    const body = screen.container.querySelector<HTMLElement>('.card-tab-content')!;
    const host = screen.container.firstElementChild as HTMLElement;
    host.scrollTop = host.scrollHeight;

    expect(wrapper.clientHeight).toBeGreaterThanOrEqual(320);
    expect(body.clientHeight).toBeGreaterThanOrEqual(270);
    expect(host.scrollHeight).toBeGreaterThan(host.clientHeight);
    expect(wrapper.getBoundingClientRect().bottom)
      .toBeLessThanOrEqual(host.getBoundingClientRect().bottom + 1);
  });

  it('embedded 模式不被锁定为视口高度', async () => {
    const { screen } = await renderWithApp(Host, {
      props: {
        embedded: true,
        viewHeight: '600px',
      },
    });
    const doc = screen.container.querySelector<HTMLElement>('.skill-doc')!;
    const wrapper = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;

    expect(getComputedStyle(doc).minHeight).toBe('0px');
    expect(getComputedStyle(wrapper).minHeight).toBe('0px');
    expect(doc.clientHeight).toBeGreaterThan(600);
  });

  it('历史版本长列表不溢出卡片背景', async () => {
    const { screen } = await renderWithApp(Host, {
      props: {
        initialTab: 'versions',
        versionCount: 20,
        viewHeight: '600px',
      },
    });
    const wrapper = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;
    const content = screen.container.querySelector<HTMLElement>('.card-tab-content')!;
    const host = screen.container.firstElementChild as HTMLElement;

    expect(wrapper.getBoundingClientRect().bottom).toBeGreaterThanOrEqual(content.getBoundingClientRect().bottom - 1);
    expect(host.scrollHeight).toBeGreaterThan(host.clientHeight);
  });
});
