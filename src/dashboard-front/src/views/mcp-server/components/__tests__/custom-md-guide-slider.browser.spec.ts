/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 *
 *     http://opensource.org/licenses/MIT
 *
 * Unless required by applicable law or agreed to in writing, software distributed under
 * the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
 * either express or implied. See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * We undertake not to change the open source license (MIT license) applicable
 * to the current version of the project delivered to anyone in the future.
 */

import { defineComponent, h, nextTick, ref } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';

const {
  addCustomServerGuideDocMock,
  updateCustomServerGuideDocMock,
} = vi.hoisted(() => ({
  addCustomServerGuideDocMock: vi.fn(),
  updateCustomServerGuideDocMock: vi.fn(),
}));

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  addCustomServerGuideDoc: addCustomServerGuideDocMock,
  updateCustomServerGuideDoc: updateCustomServerGuideDocMock,
}));

import CustomMdGuideSlider from '../CustomMdGuideSlider.vue';

const createTestRouter = async (serverId = '123') => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/mcp-server/:serverId',
        component: { template: '<div />' },
      },
    ],
  });
  await router.push(`/mcp-server/${serverId}`);
  await router.isReady();
  return router;
};

const createSliderHost = (options: {
  guideType: 'add' | 'edit'
  markdownText: string
}) => {
  const isShow = ref(true);
  const onConfirm = vi.fn();

  // 还原 GuideLine.vue 的真实挂载方式：仅绑定 is-show 与只读 props，不传 v-model:form-data
  const Host = defineComponent({
    name: 'CustomMdGuideSliderTestHost',

    setup() {
      return () => h(CustomMdGuideSlider, {
        'isShow': isShow.value,
        'onUpdate:isShow': (val: boolean) => {
          isShow.value = val;
        },
        'gatewayId': 7,
        'guideType': options.guideType,
        'markdownText': options.markdownText,
        onConfirm,
      });
    },
  });

  return {
    Host,
    isShow,
    onConfirm,
  };
};

describe('CustomMdGuideSlider 自定义使用指引抽屉 Markdown 编辑器浏览器回归', () => {
  beforeEach(() => {
    addCustomServerGuideDocMock.mockReset();
    updateCustomServerGuideDocMock.mockReset();
  });

  it('父组件未传 v-model:form-data 时，工具栏格式化、手工输入与右侧预览实时同步并正确提交保存', async () => {
    addCustomServerGuideDocMock.mockResolvedValue(undefined);
    const router = await createTestRouter();
    const { Host, onConfirm } = createSliderHost({
      guideType: 'add',
      markdownText: 'Hello MCP Server',
    });

    const { screen } = await renderWithApp(Host, {
      global: {
        plugins: [router],
      },
    });

    try {
      let textarea: HTMLTextAreaElement | null = null;
      let preview: HTMLElement | null = null;

      await vi.waitFor(() => {
        textarea = document.body.querySelector<HTMLTextAreaElement>('textarea.ag-md-textarea');
        preview = document.body.querySelector<HTMLElement>('.ag-md-preview-content');
        expect(textarea).not.toBeNull();
        expect(preview).not.toBeNull();
        expect(textarea!.value).toBe('Hello MCP Server');
        expect(preview!.textContent).toContain('Hello MCP Server');
      });

      // 1. 选中 "MCP" 并点击工具栏「加粗」，正文与预览同步更新，选区精确落在加粗后的 "MCP" 上而非偏移
      textarea!.focus();
      textarea!.setSelectionRange(6, 9);
      const boldBtn = document.body.querySelector<HTMLButtonElement>('button[aria-label="加粗"]');
      expect(boldBtn).not.toBeNull();
      boldBtn!.click();
      await nextTick();

      expect(textarea!.value).toBe('Hello **MCP** Server');
      expect(textarea!.selectionStart).toBe(8);
      expect(textarea!.selectionEnd).toBe(11);
      expect(preview!.querySelector('strong')?.textContent).toBe('MCP');

      // 2. 选中 "Server" 并点击工具栏「斜体」，确认连续格式化生效
      textarea!.setSelectionRange(14, 20);
      const italicBtn = document.body.querySelector<HTMLButtonElement>('button[aria-label="斜体"]');
      expect(italicBtn).not.toBeNull();
      italicBtn!.click();
      await nextTick();

      expect(textarea!.value).toBe('Hello **MCP** *Server*');
      expect(preview!.querySelector('em')?.textContent).toBe('Server');

      // 3. 手工输入新内容，确认右侧预览实时渲染
      const updatedMarkdown = 'Hello **MCP** *Server*\n\n## 认证说明';
      textarea!.value = updatedMarkdown;
      textarea!.setSelectionRange(updatedMarkdown.length, updatedMarkdown.length);
      textarea!.dispatchEvent(new InputEvent('input', {
        inputType: 'insertFromPaste',
        bubbles: true,
      }));
      await nextTick();

      expect(preview!.querySelector('h2')?.textContent).toBe('认证说明');

      // 4. 点击「确认」按钮，确认按最新编辑后的正文提交并触发 confirm 事件
      const confirmBtn = [...document.body.querySelectorAll<HTMLButtonElement>('.drawer-footer button')]
        .find(btn => btn.textContent?.trim() === '确认');
      expect(confirmBtn).not.toBeUndefined();
      confirmBtn!.click();

      await vi.waitFor(() => {
        expect(addCustomServerGuideDocMock).toHaveBeenCalledTimes(1);
        expect(addCustomServerGuideDocMock).toHaveBeenCalledWith(7, 123, {
          content: updatedMarkdown,
        });
        expect(updateCustomServerGuideDocMock).not.toHaveBeenCalled();
        expect(onConfirm).toHaveBeenCalledWith(updatedMarkdown);
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('编辑态提交走更新接口并在请求在途期间展示确认按钮 loading 态以防重复提交', async () => {
    let resolveUpdate!: () => void;
    updateCustomServerGuideDocMock.mockImplementation(() => new Promise<void>((resolve) => {
      resolveUpdate = resolve;
    }));

    const router = await createTestRouter();
    const { Host, onConfirm } = createSliderHost({
      guideType: 'edit',
      markdownText: 'Existing Guide',
    });

    const { screen } = await renderWithApp(Host, {
      global: {
        plugins: [router],
      },
    });

    try {
      let textarea: HTMLTextAreaElement | null = null;
      await vi.waitFor(() => {
        textarea = document.body.querySelector<HTMLTextAreaElement>('textarea.ag-md-textarea');
        expect(textarea?.value).toBe('Existing Guide');
      });

      textarea!.focus();
      textarea!.setSelectionRange(0, 8);
      document.body.querySelector<HTMLButtonElement>('button[aria-label="加粗"]')!.click();
      await nextTick();
      expect(textarea!.value).toBe('**Existing** Guide');

      const confirmBtn = [...document.body.querySelectorAll<HTMLButtonElement>('.drawer-footer button')]
        .find(btn => btn.textContent?.trim() === '确认')!;
      confirmBtn.click();

      // 请求在途期间按钮进入 loading 态，再次点击不会重复触发更新接口
      await vi.waitFor(() => {
        expect(updateCustomServerGuideDocMock).toHaveBeenCalledTimes(1);
        expect(confirmBtn.classList.contains('is-loading')).toBe(true);
      });
      confirmBtn.click();
      expect(updateCustomServerGuideDocMock).toHaveBeenCalledTimes(1);

      resolveUpdate();

      await vi.waitFor(() => {
        expect(updateCustomServerGuideDocMock).toHaveBeenCalledWith(7, 123, {
          content: '**Existing** Guide',
        });
        expect(addCustomServerGuideDocMock).not.toHaveBeenCalled();
        expect(onConfirm).toHaveBeenCalledWith('**Existing** Guide');
        expect(confirmBtn.classList.contains('is-loading')).toBe(false);
      });
    }
    finally {
      await screen.unmount();
    }
  });
});
