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

import '@unocss/reset/tailwind-compat.css';
import '@/styles/app-doc.scss';
import { defineComponent, h, ref } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';

const {
  createResourceDocMock,
  deleteResourceDocMock,
  getResourceDocsMock,
  updateResourceDocMock,
} = vi.hoisted(() => ({
  createResourceDocMock: vi.fn(),
  deleteResourceDocMock: vi.fn(),
  getResourceDocsMock: vi.fn(),
  updateResourceDocMock: vi.fn(),
}));

vi.mock('@vueuse/router', () => ({
  useRouteParams: () => ref(66),
}));

vi.mock('@/services/source/gateway/resource-doc', () => ({
  createResourceDoc: createResourceDocMock,
  deleteResourceDoc: deleteResourceDocMock,
  getResourceDocs: getResourceDocsMock,
  updateResourceDoc: updateResourceDocMock,
}));

import ResourceDocViewer from '../ResourceDocViewer.vue';

const LONG_DOC_MARKDOWN = Array.from(
  { length: 40 },
  (_, index) => `### 第 ${index + 1} 节\n\n这是用于验证长文档滚动与底栏不遮挡的正文段落 ${index + 1}。`,
).join('\n\n');

const findButtonByText = (root: ParentNode, text: string) => (
  [...root.querySelectorAll<HTMLButtonElement>('button')].find(btn => btn.textContent?.trim() === text)
);

describe('ResourceDocViewer 详情页资源文档样式与布局浏览器回归', () => {
  beforeEach(() => {
    createResourceDocMock.mockReset();
    deleteResourceDocMock.mockReset();
    getResourceDocsMock.mockReset();
    updateResourceDocMock.mockReset();
  });

  it('编辑态「文档类型」标题样式一致、底栏按钮间距与左对齐准确，且编辑器自适应高度不被底栏遮挡', async () => {
    getResourceDocsMock.mockResolvedValue([
      {
        id: 101,
        language: 'zh',
        content: LONG_DOC_MARKDOWN,
      },
    ]);

    const Host = defineComponent({
      name: 'ResourceDocViewerLayoutHost',

      setup() {
        return () => h('div', { style: 'width: 960px; padding: 0; margin: 0;' }, [
          h(ResourceDocViewer, {
            gatewayId: 66,
            resourceId: 300,
            curResource: {
              id: 300,
              name: 'get_users',
              method: 'GET',
              path: '/users/',
            },
            docRootClass: 'doc-tab',
          }),
        ]);
      },
    });

    const { screen } = await renderWithApp(Host);

    try {
      // 1. 查看态：长文档在内容区独立滚动，底栏固定在底部且「修改」「删除」按钮间距正常、不遮挡内容区
      await vi.waitFor(() => {
        expect(findButtonByText(screen.container, '修改')).toBeDefined();
        expect(findButtonByText(screen.container, '删除')).toBeDefined();
      });

      const containerEl = screen.container.querySelector<HTMLElement>('.resources-doc-container')!;
      const contentEl = screen.container.querySelector<HTMLElement>('.resources-doc-container > .content')!;
      const footerEl = screen.container.querySelector<HTMLElement>('.fixed-doc-btn-wrapper')!;
      const editBtn = findButtonByText(footerEl, '修改')!;
      const deleteBtn = findButtonByText(footerEl, '删除')!;

      const viewContentRect = contentEl.getBoundingClientRect();
      const viewFooterRect = footerEl.getBoundingClientRect();
      const editBtnRect = editBtn.getBoundingClientRect();
      const deleteBtnRect = deleteBtn.getBoundingClientRect();

      expect(contentEl.scrollHeight).toBeGreaterThan(contentEl.clientHeight);
      expect(viewContentRect.bottom).toBeLessThanOrEqual(viewFooterRect.top + 1);
      expect(deleteBtnRect.left - editBtnRect.right).toBeGreaterThanOrEqual(7.5);

      // 2. 进入编辑态：验证标题样式、按钮间距、左边缘对齐与编辑器不溢出/不被底栏遮挡
      editBtn.click();

      await vi.waitFor(() => {
        expect(screen.container.querySelector('.ag-md-editor')).not.toBeNull();
        expect(findButtonByText(footerEl, '更新')).toBeDefined();
        expect(findButtonByText(footerEl, '取消')).toBeDefined();
      });

      const headings = [...screen.container.querySelectorAll<HTMLElement>('.ag-markdown-view h3')];
      const docTypeHeading = headings.find(el => el.textContent?.trim() === '文档类型');
      const methodPathHeading = headings.find(el => el.textContent?.trim() === '请求方法/请求路径');
      expect(docTypeHeading).toBeDefined();
      expect(methodPathHeading).toBeDefined();

      const docTypeStyle = getComputedStyle(docTypeHeading!);
      const methodPathStyle = getComputedStyle(methodPathHeading!);
      expect(docTypeStyle.fontSize).toBe(methodPathStyle.fontSize);
      expect(docTypeStyle.fontWeight).toBe(methodPathStyle.fontWeight);
      expect(docTypeStyle.color).toBe(methodPathStyle.color);
      expect(Number(docTypeStyle.fontWeight)).toBeGreaterThanOrEqual(700);

      const updateBtn = findButtonByText(footerEl, '更新')!;
      const cancelBtn = findButtonByText(footerEl, '取消')!;
      const editorWrapperEl = screen.container.querySelector<HTMLElement>('.ag-markdown-editor')!;
      const editorRootEl = screen.container.querySelector<HTMLElement>('.ag-md-editor')!;

      // 既有深色编辑器主题保持不变
      expect(editorRootEl.classList.contains('is-theme-dark')).toBe(true);

      const editFooterRect = footerEl.getBoundingClientRect();
      const updateBtnRect = updateBtn.getBoundingClientRect();
      const cancelBtnRect = cancelBtn.getBoundingClientRect();
      const editorRect = editorWrapperEl.getBoundingClientRect();
      const docTypeRect = docTypeHeading!.getBoundingClientRect();
      const containerRect = containerEl.getBoundingClientRect();

      // 按钮间距恢复 8px（不再 1px 粘连），且与正文/编辑器左边缘对齐
      expect(cancelBtnRect.left - updateBtnRect.right).toBeGreaterThanOrEqual(7.5);
      expect(Math.abs(updateBtnRect.left - docTypeRect.left)).toBeLessThanOrEqual(1);
      expect(Math.abs(updateBtnRect.left - editorRect.left)).toBeLessThanOrEqual(1);

      // 编辑器底边完整位于底栏上方且标准视口下不产生多余外层滚动条
      expect(editorRect.bottom).toBeLessThanOrEqual(editFooterRect.top - 10);
      expect(editFooterRect.bottom).toBeLessThanOrEqual(containerRect.bottom + 1);
      expect(contentEl.scrollHeight).toBeLessThanOrEqual(contentEl.clientHeight + 1);
    }
    finally {
      await screen.unmount();
    }
  });
});
