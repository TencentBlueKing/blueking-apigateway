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

import { afterEach, describe, expect, it, vi } from 'vitest';
import AgOverflowTags from '@/components/base/ag-overflow-tags/Index.vue';
import { renderWithApp } from '@/components/__tests__/browser-render';

describe('AgOverflowTags 标签溢出折叠与多租户展示名切换', () => {
  afterEach(() => {
    document.querySelectorAll('.bk-popover').forEach(node => node.remove());
  });

  it('空数组或单个标签时不展示 +N 溢出标记', async () => {
    const empty = await renderWithApp(AgOverflowTags, { props: { data: [] } });
    expect(empty.screen.container.querySelector('.overflow-tag')).toBeNull();

    const single = await renderWithApp(AgOverflowTags, { props: { data: ['tag-only'] } });
    expect(single.screen.container.textContent).toContain('tag-only');
    expect(single.screen.container.querySelector('.overflow-tag')).toBeNull();
  });

  it('默认不开启展示名时，首标签与溢出弹层均展示纯文本且不渲染 bk-user-display-name', async () => {
    const { screen } = await renderWithApp(AgOverflowTags, {
      props: {
        data: ['alpha', 'beta', 'gamma'],
        popoverProps: { extCls: 'ag-overflow-plain-popover' },
      },
    });

    expect(screen.container.textContent).toContain('alpha');
    const overflowTag = screen.container.querySelector<HTMLElement>('.overflow-tag');
    expect(overflowTag?.textContent?.trim()).toBe('+2');
    expect(screen.container.querySelector('bk-user-display-name')).toBeNull();

    overflowTag!.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popover = document.body.querySelector('.ag-overflow-plain-popover');
      expect(popover).not.toBeNull();
      expect(popover?.textContent).toContain('beta');
      expect(popover?.textContent).toContain('gamma');
      expect(popover?.querySelector('bk-user-display-name')).toBeNull();
    });
  });

  it('开启 isEnableDisplayName 时，首标签与溢出弹层一致渲染 bk-user-display-name 且空项回退 --', async () => {
    const { screen } = await renderWithApp(AgOverflowTags, {
      props: {
        data: ['alice', 'bob', ''],
        isEnableDisplayName: true,
        popoverProps: { extCls: 'ag-overflow-display-name-popover' },
      },
    });

    const firstDisplayEl = screen.container.querySelector('bk-user-display-name');
    expect(firstDisplayEl).not.toBeNull();
    expect(firstDisplayEl?.getAttribute('user-id')).toBe('alice');

    const overflowTag = screen.container.querySelector<HTMLElement>('.overflow-tag');
    expect(overflowTag?.textContent?.trim()).toBe('+2');

    overflowTag!.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popover = document.body.querySelector('.ag-overflow-display-name-popover');
      expect(popover).not.toBeNull();
      const overflowDisplayEls = popover?.querySelectorAll('bk-user-display-name') ?? [];
      expect(overflowDisplayEls).toHaveLength(1);
      expect(overflowDisplayEls[0]?.getAttribute('user-id')).toBe('bob');
      expect(popover?.textContent).toContain('--');
    });
  });
});
