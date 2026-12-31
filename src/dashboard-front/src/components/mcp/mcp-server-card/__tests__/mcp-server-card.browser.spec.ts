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

/* eslint-disable vue/one-component-per-file -- Browser tests use isolated component hosts. */

import { defineComponent, h, nextTick, reactive } from 'vue';
import { createMemoryHistory, createRouter } from 'vue-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { userEvent } from 'vitest/browser';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { destroyOverflowTipsSingleton } from '@/directives/overflow-tips';
import type { IMCPServerWithUIState } from '@/types/mcp-server';
import McpServerCard from '../Index.vue';

const createTestRouter = () => createRouter({
  history: createMemoryHistory(),
  routes: [{
    path: '/',
    component: { render: () => null },
  }],
});

const LONG_CATEGORY_DISPLAY_NAME = '超长蓝鲸业务运维自动化分类标签名称截断校验-very-long-category-display-name-for-ellipsis-check';

const createMockServer = (overrides: Partial<IMCPServerWithUIState> = {}): IMCPServerWithUIState => ({
  id: 1,
  name: 'demo-mcp-server',
  title: 'Demo MCP Server',
  description: '演示 MCP Server 描述',
  is_public: true,
  labels: [],
  resource_names: ['res_a'],
  tool_names: ['tool_a'],
  tools_count: 1,
  url: 'https://example.com/mcp/demo',
  status: 1,
  stage: {
    id: 1,
    name: 'very-long-production-stage-environment-name-for-ellipsis-check',
  },
  categories: [{
    id: 11,
    name: 'ops',
    // 同时包含中文与较长 ASCII 片段，确保在无 CJK 字体的 Linux CI 环境中也会稳定超出窄卡片宽度
    display_name: LONG_CATEGORY_DISPLAY_NAME,
  }],
  prompts_count: 0,
  updated_time: '2026-12-28 00:00:00',
  is_checked: false,
  ...overrides,
});

describe('components/mcp/mcp-server-card 浏览器交互与溢出回归', () => {
  afterEach(() => {
    destroyOverflowTipsSingleton();
  });

  it('未选中的启用卡片在真实 hover 时显示复选框与渐变背景，勾选后移开鼠标仍保持选中态', async () => {
    const server = reactive(createMockServer({ is_checked: false }));
    const checkedEvents: boolean[] = [];

    const Host = defineComponent({
      setup() {
        return () => h('div', { style: { padding: '24px' } }, [
          h('div', {
            'data-test': 'outside',
            'style': {
              width: '80px',
              height: '24px',
              marginBottom: '16px',
            },
          }, 'outside'),
          h('div', { style: { width: '320px' } }, [
            h(McpServerCard, {
              server,
              showCheckbox: true,
              onChecked: (value: boolean) => {
                checkedEvents.push(value);
                server.is_checked = value;
              },
            }),
          ]),
        ]);
      },
    });

    const router = createTestRouter();
    const { screen } = await renderWithApp(Host, {
      global: { plugins: [router] },
    });
    await nextTick();

    const outsideEl = screen.container.querySelector<HTMLElement>('[data-test="outside"]')!;
    const cardEl = screen.container.querySelector<HTMLElement>('.ag-mcp-card-wrapper')!;
    const checkboxEl = screen.container.querySelector<HTMLElement>('.ag-mcp-card-checkbox')!;
    const checkboxInput = checkboxEl.querySelector<HTMLInputElement>('input[type="checkbox"]')!;

    // 初始未选中时复选框透明隐藏（等待 0.2s opacity 淡出过渡收敛，避免前序测试指针位置触发瞬时 hover 竞态）
    await userEvent.hover(outsideEl);
    expect(cardEl.classList.contains('is-open')).toBe(true);
    expect(cardEl.classList.contains('is-checked')).toBe(false);
    await vi.waitFor(() => {
      expect(getComputedStyle(checkboxEl).opacity).toBe('0');
    });

    // 真实 hover 卡片后：复选框显形（opacity: 1）且卡片呈现 hover 渐变背景
    await userEvent.hover(cardEl);
    await vi.waitFor(() => {
      expect(getComputedStyle(checkboxEl).opacity).toBe('1');
      expect(getComputedStyle(cardEl).backgroundImage).toContain('linear-gradient');
    });

    // 完成首次勾选，移开鼠标后仍保持 .is-checked 与复选框可见
    await userEvent.click(checkboxEl);
    await nextTick();
    expect(checkedEvents).toEqual([true]);
    expect(checkboxInput.checked).toBe(true);
    expect(cardEl.classList.contains('is-checked')).toBe(true);

    await userEvent.hover(outsideEl);
    expect(getComputedStyle(checkboxEl).opacity).toBe('1');
    expect(getComputedStyle(cardEl).backgroundImage).toContain('linear-gradient');
  });

  it('窄卡片下超长环境与分类标签在 BkTag 内部发生单行省略，hover 时弹出完整溢出气泡', async () => {
    const server = createMockServer();

    const Host = defineComponent({
      setup() {
        // 测试环境未加载 UnoCSS（p-23px 不生效），将容器收窄至 180px 以贴近真实窄卡片内容宽度
        return () => h('div', { style: { width: '180px' } }, [
          h(McpServerCard, {
            server,
            showCheckbox: false,
          }),
        ]);
      },
    });

    const router = createTestRouter();
    const { screen } = await renderWithApp(Host, {
      global: { plugins: [router] },
    });
    await nextTick();

    const tagLabels = [...screen.container.querySelectorAll<HTMLElement>('.tag-label')];
    expect(tagLabels).toHaveLength(2);
    tagLabels.forEach((label) => {
      expect(getComputedStyle(label).display).toBe('block');
      expect(label.clientWidth).toBeLessThan(label.scrollWidth);
    });

    tagLabels[0].dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = [...document.querySelectorAll<HTMLElement>('.bk-popover.bk-pop2-content')]
        .filter(el => el.textContent?.includes(server.stage.name));
      expect(popovers.length).toBeGreaterThan(0);
    }, { timeout: 2500 });

    tagLabels[0].dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    tagLabels[1].dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = [...document.querySelectorAll<HTMLElement>('.bk-popover.bk-pop2-content')]
        .filter(el => el.textContent?.includes(LONG_CATEGORY_DISPLAY_NAME));
      expect(popovers.length).toBeGreaterThan(0);
    }, { timeout: 2500 });
  });
});
