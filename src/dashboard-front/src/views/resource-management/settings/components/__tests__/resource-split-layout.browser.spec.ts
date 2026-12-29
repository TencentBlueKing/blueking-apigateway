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

import '@/styles/index.scss';
import '@unocss/reset/tailwind-compat.css';
import { computed, defineComponent, h, shallowRef, useTemplateRef, watch } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import AgTable, { type IAgTableInstance, type ITableColumn } from '@/components/base/ag-table';
import { AG_TABLE_CONTEXT_KEY } from '@/components/base/ag-table/context';
import ResourceSplitLayout from '../ResourceSplitLayout.vue';

const createSplitHost = (initialWidth = 1200, initiallyCollapsed = false) => {
  const hostWidth = shallowRef(initialWidth);
  const isCollapsed = shallowRef(initiallyCollapsed);

  const Host = defineComponent({
    name: 'ResourceSplitLayoutBrowserHost',

    setup() {
      return () => h('div', {
        'data-test': 'split-host',
        'style': `width: ${hostWidth.value}px; height: 600px; box-sizing: border-box;`,
      }, [
        h(ResourceSplitLayout, {
          'isCollapsed': isCollapsed.value,
          'initialLeftWidth': 420,
          'minLeftWidth': 420,
          'minRightWidth': 360,
          'onCollapse-change': (collapsed: boolean) => {
            isCollapsed.value = collapsed;
          },
        }, {
          left: () => h('div', { 'data-test': 'left-content' }, '左侧列表'),
          right: () => h('div', {
            'data-test': 'right-scroller',
            'style': 'height: 100%; overflow: auto;',
          }, [
            h('div', {
              'data-test': 'right-wide-grid',
              'style': 'min-width: 600px; height: 120px;',
            }, '右侧宽内容'),
          ]),
        }),
      ]);
    },
  });

  return {
    Host,
    hostWidth,
    isCollapsed,
  };
};

const dragDivider = (divider: HTMLElement, deltaX: number) => {
  const rect = divider.getBoundingClientRect();
  const startX = rect.left + rect.width / 2;
  const startY = rect.top + rect.height / 2;

  divider.dispatchEvent(new PointerEvent('pointerdown', {
    bubbles: true,
    cancelable: true,
    button: 0,
    clientX: startX,
    clientY: startY,
    pointerId: 1,
  }));
  window.dispatchEvent(new PointerEvent('pointermove', {
    bubbles: true,
    clientX: startX + deltaX,
    clientY: startY,
    pointerId: 1,
  }));
  window.dispatchEvent(new PointerEvent('pointerup', {
    bubbles: true,
    clientX: startX + deltaX,
    clientY: startY,
    pointerId: 1,
  }));
};

describe('ResourceSplitLayout 分栏拖拽、最小宽度与缩放比例浏览器回归', () => {
  it('初始左栏 420px，支持按自然方向拖拽且严格遵守左 420px / 右 360px 限制并触发右栏内部横向滚动', async () => {
    const { Host } = createSplitHost(1200, false);
    const { screen } = await renderWithApp(Host);

    try {
      const leftPane = screen.container.querySelector<HTMLElement>('.split-left-pane')!;
      const rightPane = screen.container.querySelector<HTMLElement>('.split-right-pane')!;
      const divider = screen.container.querySelector<HTMLElement>('.split-divider')!;

      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 420)).toBeLessThanOrEqual(1);
        expect(Math.abs(rightPane.getBoundingClientRect().width - 779)).toBeLessThanOrEqual(1);
      });

      // 向右拖分割线：左栏变宽，右栏同步收窄
      dragDivider(divider, 80);
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 500)).toBeLessThanOrEqual(1);
        expect(Math.abs(rightPane.getBoundingClientRect().width - 699)).toBeLessThanOrEqual(1);
      });

      // 继续向右拖超限：右栏保持最小 360px，左栏停在 1200 - 1 - 360 = 839px，且右栏宽内容内部出现横向滚动
      dragDivider(divider, 1000);
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 839)).toBeLessThanOrEqual(1);
        expect(Math.abs(rightPane.getBoundingClientRect().width - 360)).toBeLessThanOrEqual(1);
      });

      const rightScroller = screen.container.querySelector<HTMLElement>('[data-test="right-scroller"]')!;
      expect(rightScroller.scrollWidth).toBeGreaterThan(rightScroller.clientWidth);

      // 向左拖分割线超限：左栏停在最小 420px，无法继续缩小，右栏拓宽至 779px
      dragDivider(divider, -1000);
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 420)).toBeLessThanOrEqual(1);
        expect(Math.abs(rightPane.getBoundingClientRect().width - 779)).toBeLessThanOrEqual(1);
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('容器尺寸变化时保持分栏相对比例且不突破 420px 下限，支持折叠与重新展开', async () => {
    const { Host, hostWidth, isCollapsed } = createSplitHost(1200, false);
    const { screen } = await renderWithApp(Host);

    try {
      const leftPane = screen.container.querySelector<HTMLElement>('.split-left-pane')!;
      const divider = screen.container.querySelector<HTMLElement>('.split-divider')!;

      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 420)).toBeLessThanOrEqual(1);
      });

      // 拖到约 50%（600 / 1199）
      dragDivider(divider, 180);
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 600)).toBeLessThanOrEqual(1);
      });

      // 容器缩小到 1000px，保持约 50% 分栏比例（~500px）
      hostWidth.value = 1000;
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 500)).toBeLessThanOrEqual(2);
      });

      // 容器大幅缩小到 600px（小于 420 + 360），左栏依然严格守住 420px 最小宽度
      hostWidth.value = 600;
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 420)).toBeLessThanOrEqual(1);
      });

      // 容器恢复到 1200px，恢复原先约 50% 分栏比例（~600px）
      hostWidth.value = 1200;
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 600)).toBeLessThanOrEqual(2);
      });

      // 点击折叠按钮：右栏收起，左栏占满 1200px
      screen.container.querySelector<HTMLButtonElement>('.split-collapse-btn')!.click();
      await vi.waitFor(() => {
        expect(isCollapsed.value).toBe(true);
        expect(screen.container.querySelector('.split-right-pane')).toBeNull();
        expect(Math.abs(leftPane.getBoundingClientRect().width - 1200)).toBeLessThanOrEqual(1);
      });

      // 再次点击边缘展开按钮：恢复分栏并保持比例
      screen.container.querySelector<HTMLButtonElement>('.split-collapse-btn.is-edge-collapsed')!.click();
      await vi.waitFor(() => {
        expect(isCollapsed.value).toBe(false);
        expect(screen.container.querySelector('.split-right-pane')).not.toBeNull();
        expect(Math.abs(leftPane.getBoundingClientRect().width - 600)).toBeLessThanOrEqual(2);
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('拖拽期间忽略其他 pointerId 干扰、容器在途缩小时仍守护右栏 360px 下限，且支持键盘方向键与 Home/End 调节', async () => {
    const { Host, hostWidth } = createSplitHost(1200, false);
    const { screen } = await renderWithApp(Host);

    try {
      const leftPane = screen.container.querySelector<HTMLElement>('.split-left-pane')!;
      const rightPane = screen.container.querySelector<HTMLElement>('.split-right-pane')!;
      const divider = screen.container.querySelector<HTMLElement>('.split-divider')!;

      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 420)).toBeLessThanOrEqual(1);
      });

      const rect = divider.getBoundingClientRect();
      const startX = rect.left + rect.width / 2;
      const startY = rect.top + rect.height / 2;

      // 指针 1 开始拖拽并移动 +100px -> 520px
      divider.dispatchEvent(new PointerEvent('pointerdown', {
        bubbles: true,
        cancelable: true,
        button: 0,
        clientX: startX,
        clientY: startY,
        pointerId: 1,
      }));
      window.dispatchEvent(new PointerEvent('pointermove', {
        bubbles: true,
        clientX: startX + 100,
        clientY: startY,
        pointerId: 1,
      }));

      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 520)).toBeLessThanOrEqual(1);
      });

      // 并发指针 2 的按下、移动、抬起与取消均不得干扰或中断指针 1 的拖拽
      divider.dispatchEvent(new PointerEvent('pointerdown', {
        bubbles: true,
        cancelable: true,
        button: 0,
        clientX: startX + 300,
        clientY: startY,
        pointerId: 2,
      }));
      window.dispatchEvent(new PointerEvent('pointermove', {
        bubbles: true,
        clientX: startX + 450,
        clientY: startY,
        pointerId: 2,
      }));
      window.dispatchEvent(new PointerEvent('pointerup', {
        bubbles: true,
        clientX: startX + 450,
        clientY: startY,
        pointerId: 2,
      }));
      window.dispatchEvent(new PointerEvent('pointercancel', {
        bubbles: true,
        clientX: startX + 450,
        clientY: startY,
        pointerId: 2,
      }));

      expect(Math.abs(leftPane.getBoundingClientRect().width - 520)).toBeLessThanOrEqual(1);

      // 指针 1 仍在拖拽中，继续推到上限 839px 后保持按住状态
      window.dispatchEvent(new PointerEvent('pointermove', {
        bubbles: true,
        clientX: startX + 1000,
        clientY: startY,
        pointerId: 1,
      }));

      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 839)).toBeLessThanOrEqual(1);
        expect(Math.abs(rightPane.getBoundingClientRect().width - 360)).toBeLessThanOrEqual(1);
      });

      // 在途拖拽尚未发生新 move/up 时容器缩至 1000px，右栏依然立即被守护在 360px（左栏收敛至 639px）
      hostWidth.value = 1000;
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 639)).toBeLessThanOrEqual(1);
        expect(Math.abs(rightPane.getBoundingClientRect().width - 360)).toBeLessThanOrEqual(1);
      });

      // 指针 1 抬起结束拖拽
      window.dispatchEvent(new PointerEvent('pointerup', {
        bubbles: true,
        clientX: startX + 1000,
        clientY: startY,
        pointerId: 1,
      }));

      // 键盘路径回归：Home -> 420px，ArrowRight -> 436px，ArrowLeft -> 420px，放大容器后立刻 End -> 839px
      divider.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'Home',
        bubbles: true,
        cancelable: true,
      }));
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 420)).toBeLessThanOrEqual(1);
      });

      divider.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'ArrowRight',
        bubbles: true,
        cancelable: true,
      }));
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 436)).toBeLessThanOrEqual(1);
      });

      divider.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'ArrowLeft',
        bubbles: true,
        cancelable: true,
      }));
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 420)).toBeLessThanOrEqual(1);
      });

      hostWidth.value = 1200;
      await vi.waitFor(() => {
        expect(screen.container.querySelector<HTMLElement>('[data-test="split-host"]')!.getBoundingClientRect().width).toBe(1200);
      });
      divider.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'End',
        bubbles: true,
        cancelable: true,
      }));
      await vi.waitFor(() => {
        expect(Math.abs(leftPane.getBoundingClientRect().width - 839)).toBeLessThanOrEqual(1);
        expect(Math.abs(rightPane.getBoundingClientRect().width - 360)).toBeLessThanOrEqual(1);
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('从全宽态切换至 420px 分栏态时，操作列与设置列保持原宽、name 列完整可见，且多页条数与简洁分页不截断不溢出', async () => {
    const isCollapsed = shallowRef(true);
    // 构造 999 条数据（100 页），验证三位数总条数与三位数页码在 420px 左栏下同样不截断不溢出
    const rows = Array.from({ length: 999 }, (_, index) => ({
      id: index + 1,
      name: `get_users_${index + 1}`,
      backend: { name: 'default' },
      method: 'GET',
      path: `/users/${index + 1}/`,
      plugin_count: 1,
      updated_time: '2026-12-28 12:00:00',
    }));

    const TableSplitHost = defineComponent({
      name: 'ResourceTableSplitRegressionHost',

      setup() {
        const tableRef = useTemplateRef<IAgTableInstance>('tableRef');

        watch(isCollapsed, (collapsed) => {
          if (collapsed) {
            tableRef.value?.resetPaginationTheme();
          }
          else {
            tableRef.value?.setPaginationTheme({
              theme: 'simple',
              showPageSize: false,
            });
          }
        });

        const columns = computed<ITableColumn[]>(() => [
          {
            colKey: 'name',
            title: '资源名称',
            width: isCollapsed.value ? undefined : 150,
            minWidth: 150,
            fixed: 'left',
          },
          {
            colKey: 'backend.name',
            title: '后端服务',
            width: 120,
          },
          {
            colKey: 'method',
            title: '前端请求方法',
            width: 130,
          },
          {
            colKey: 'path',
            title: '前端请求路径',
            minWidth: 170,
          },
          {
            colKey: 'plugin_count',
            title: '插件数',
            width: 70,
          },
          {
            colKey: 'updated_time',
            title: '更新时间',
            width: 160,
          },
          {
            colKey: 'act',
            title: '操作',
            width: 90,
            fixed: 'right',
          },
        ]);

        return () => h('div', {
          style: 'width: 1200px; height: 600px; box-sizing: border-box;',
        }, [
          h(ResourceSplitLayout, {
            'isCollapsed': isCollapsed.value,
            'initialLeftWidth': 420,
            'minLeftWidth': 420,
            'minRightWidth': 360,
            'onCollapse-change': (collapsed: boolean) => {
              isCollapsed.value = collapsed;
            },
          }, {
            left: () => h('div', {
              style: 'padding: 24px; height: 100%; box-sizing: border-box; min-width: 0;',
            }, [
              h(AgTable, {
                ref: 'tableRef',
                tableData: rows,
                columns: columns.value,
                localPage: true,
                initialPageSize: 10,
                showSettings: true,
                cacheSettingsInLocalStorage: false,
                resizable: isCollapsed.value,
                autoHeight: false,
                maxHeight: 240,
              }),
            ]),
            right: () => h('div', '右侧详情'),
          }),
        ]);
      },
    });

    const { screen } = await renderWithApp(TableSplitHost, {
      global: {
        provide: {
          [AG_TABLE_CONTEXT_KEY as symbol]: {
            getNoticeHeight: () => 0,
          },
        },
      },
    });

    try {
      // 等待全宽态表格渲染完成
      await vi.waitFor(() => {
        const table = screen.container.querySelector<HTMLElement>('.primary-table-wrapper');
        expect(table).not.toBeNull();
        expect(table!.getBoundingClientRect().width).toBeGreaterThan(1000);
      });

      // 切换到 420px 分栏态
      isCollapsed.value = false;

      await vi.waitFor(() => {
        const leftPane = screen.container.querySelector<HTMLElement>('.split-left-pane')!;
        expect(Math.abs(leftPane.getBoundingClientRect().width - 420)).toBeLessThanOrEqual(1);
      });

      await vi.waitFor(() => {
        const tableEl = screen.container.querySelector<HTMLElement>('.primary-table-wrapper')!;
        const nameTh = screen.container.querySelector<HTMLElement>('th[data-colkey="name"]')!;
        const actTh = screen.container.querySelector<HTMLElement>('th[data-colkey="act"]')!;
        const settingTh = screen.container.querySelector<HTMLElement>('th[data-colkey="__col_setting__"]')!;
        const firstRowCells = [...screen.container.querySelectorAll<HTMLElement>('tbody tr:first-child td')];
        const nameTd = firstRowCells[0]!;
        const actTd = firstRowCells.at(-2)!;
        const paginationEl = screen.container.querySelector<HTMLElement>('.t-pagination')!;
        const totalEl = screen.container.querySelector<HTMLElement>('.t-pagination__total')!;
        const nextBtnEl = screen.container.querySelector<HTMLElement>('.t-pagination__btn-next')!;

        const tableRect = tableEl.getBoundingClientRect();
        const nameRect = nameTh.getBoundingClientRect();
        const actRect = actTh.getBoundingClientRect();
        const settingRect = settingTh.getBoundingClientRect();
        const nameTdRect = nameTd.getBoundingClientRect();
        const actTdRect = actTd.getBoundingClientRect();
        const nextBtnRect = nextBtnEl.getBoundingClientRect();

        // 操作列（90px）与设置列（40px）不再被旧全屏表宽按比例拉伸至 160px / 71px
        expect(actRect.width).toBeLessThanOrEqual(95);
        expect(settingRect.width).toBeLessThanOrEqual(45);

        // name 列保持 150px 且不被右侧固定操作列遮挡
        expect(nameRect.width).toBeGreaterThanOrEqual(148);
        expect(actRect.left).toBeGreaterThanOrEqual(nameRect.right - 1);
        expect(nameTdRect.width).toBeGreaterThanOrEqual(148);
        expect(actTdRect.left).toBeGreaterThanOrEqual(nameTdRect.right - 1);

        // 999 条数据 / 100 页在 400px 最小左栏下完整展示：总条数不省略、分页条不溢出
        expect(totalEl.textContent).toContain('999');
        expect(totalEl.scrollWidth).toBeLessThanOrEqual(totalEl.clientWidth + 1);
        expect(paginationEl.scrollWidth).toBeLessThanOrEqual(paginationEl.clientWidth + 1);
        expect(nextBtnRect.right).toBeLessThanOrEqual(tableRect.right + 1);
      });
    }
    finally {
      await screen.unmount();
    }
  });
});
