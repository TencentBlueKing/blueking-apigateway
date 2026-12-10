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

import { h } from 'vue';
import { afterEach, describe, expect, it, vi } from 'vitest';
import BkScrollbar from 'bkui-vue/lib/scrollbar';
import AgTable from '@/components/base/ag-table';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { mountIsolated } from '@/components/base/ag-table/__tests__/helpers';
import '@/styles/index.scss';
import '@/styles/scrollbar.scss';
import './fixtures.scss';

const cleanup: Array<() => void> = [];

afterEach(() => {
  cleanup.splice(0).reverse().forEach(fn => fn());
});

describe('滚动条基础与公共组件兼容', () => {
  it('AgTable 真实滚动层保持横纵内容可达和固定表头', async () => {
    const fixture = mountIsolated(() => h(AgTable, {
      tableData: Array.from({ length: 30 }, (_, id) => ({
        id,
        name: `Row ${id}`,
      })),
      columns: [{
        colKey: 'name',
        title: 'Name',
        width: 600,
        fixed: 'left',
      }],
      maxHeight: 180,
      autoHeight: false,
      showPagination: false,
      showSettings: false,
    }));
    cleanup.push(fixture.unmount);
    fixture.container.id = 'app';
    fixture.container.className = 'scrollbar-fixture-table';
    await vi.waitFor(() => {
      expect(fixture.container.querySelectorAll('tbody tr').length).toBe(30);
    });
    const content = fixture.container.querySelector<HTMLElement>('.t-table__content')!;
    expect(content.scrollWidth).toBeGreaterThan(content.clientWidth);
    expect(content.scrollHeight).toBeGreaterThan(content.clientHeight);
    content.scrollTo(content.scrollWidth, content.scrollHeight);
    expect(content.scrollLeft).toBe(content.scrollWidth - content.clientWidth);
    expect(content.scrollTop).toBe(content.scrollHeight - content.clientHeight);
    await vi.waitFor(() => {
      const header = fixture.container.querySelector<HTMLElement>('thead')!;
      expect(header).not.toBeNull();
      expect(header.textContent).toContain('Name');
      expect(getComputedStyle(header).position).toBe('sticky');
    });
    expect(fixture.errors).toEqual([]);
  });

  it('BKUI 模拟条保留轨道/滑块操作几何，没有新增可见原生条', () => {
    const root = document.body.appendChild(document.createElement('div'));
    cleanup.push(() => root.remove());
    root.id = 'app';
    const content = root.appendChild(document.createElement('div'));
    content.className = 'scrollbar-fixture bk-scrollbar';
    const longContent = content.appendChild(document.createElement('div'));
    longContent.className = 'scrollbar-fixture-content';
    const scrollbar = new BkScrollbar(content);
    cleanup.push(() => scrollbar.destroy());
    expect(scrollbar.scrollbarXActive).toBe(true);
    expect(scrollbar.scrollbarYActive).toBe(true);
    expect(getComputedStyle(scrollbar.scrollbarY).width).toBe('8px');
    expect(getComputedStyle(scrollbar.scrollbarYRail).width).toBe('10px');
    expect(getComputedStyle(content, '::-webkit-scrollbar').width).toBe('auto');
    expect(getComputedStyle(content).overflow).toBe('hidden');
    content.scrollTo(content.scrollWidth, content.scrollHeight);
    scrollbar.update();
    expect(scrollbar.scrollbarYTop).toBeGreaterThan(0);
    expect(scrollbar.scrollbarXLeft).toBeGreaterThan(0);
  });

  it('Teleport 侧滑中的标记内容接管滚动，footer 保持独立', async () => {
    await renderWithApp(AgSideslider, {
      props: {
        modelValue: true,
        title: 'Scrollbar fixture',
        scrollbar: false,
      },
      slots: {
        default: () => h('div', {
          'data-ag-scrollbar-scope': '',
          'class': 'scrollbar-fixture',
        }, [h('div', { class: 'scrollbar-fixture-content' }, 'Long content')]),
        footer: () => h('div', 'Footer'),
      },
    });
    await vi.waitFor(() => {
      expect(document.querySelector('.bk-sideslider')).not.toBeNull();
    });
    const content = document.querySelector<HTMLElement>('.bk-sideslider [data-ag-scrollbar-scope]')!;
    expect(content).not.toBeNull();
    expect(content.closest('#app')).toBeNull();
    expect(getComputedStyle(content, '::-webkit-scrollbar').height).toBe('4px');
    content.scrollTo(content.scrollWidth, content.scrollHeight);
    expect(content.scrollTop).toBe(content.scrollHeight - content.clientHeight);
    expect(content.scrollLeft).toBe(content.scrollWidth - content.clientWidth);
    expect(document.querySelector('.drawer-footer')?.textContent).toBe('Footer');
    expect(document.querySelector('.drawer-content')).toBeNull();
  });
});
