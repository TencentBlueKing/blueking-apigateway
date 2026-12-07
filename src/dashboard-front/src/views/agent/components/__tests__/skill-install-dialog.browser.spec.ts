import { defineComponent, h, ref } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { Dialog, Loading } from 'bkui-vue';
import { renderWithApp } from '@/components/__tests__/browser-render';
import SkillInstallDialog from '@/views/agent/components/SkillInstallDialog.vue';

vi.mock('@/services/source/skill', () => ({
  getSkillDetail: vi.fn(async () => ({
    skill_id: 'g_demo_release-check',
    type: 'gateway',
    name: 'release-check',
    display_name: '发布前核对',
    description: 'demo',
    tags: [],
    gateway: {
      name: 'demo',
      display_name: 'demo',
    },
    stage: 'prod',
    apis: [],
    current_version: {
      version: '1.0.0',
      is_current: true,
      changelog: null,
      published_by: 'admin',
      published_time: '2026-01-01 00:00:00',
    },
    version_count: 1,
    download_url: 'https://example.com/download/',
    public_download_url: 'https://example.com/public-download/',
    download_count: 0,
  })),
  downloadSkill: vi.fn(),
}));

describe('SkillInstallDialog 标题', () => {
  it('弹窗标题展示 安装「Skill 名」', async () => {
    let dialogRef: { show: (id: string) => void } | undefined;
    const Parent = defineComponent({
      setup() {
        const childRef = ref<{ show: (id: string) => void }>();
        dialogRef = childRef as unknown as { show: (id: string) => void };
        return () => h(SkillInstallDialog, {
          ref: (el: unknown) => {
            childRef.value = el as { show: (id: string) => void };
            dialogRef = el as { show: (id: string) => void };
          },
        });
      },
    });

    const { screen } = await renderWithApp(Parent, {
      global: {
        components: {
          BkDialog: Dialog,
          BkLoading: Loading,
        },
      },
    });

    dialogRef?.show('g_demo_release-check');

    await vi.waitFor(() => {
      const title = document.querySelector('.bk-dialog-title');
      expect(title?.textContent).toContain('安装「发布前核对」');
    });
    expect(screen.container.textContent).toBeDefined();
  });
});
