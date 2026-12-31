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

// 按 src/main.ts 的生产级联顺序引入全局样式与重置表，真实还原 AgTable 固定列与 hover 优先级
import '@/styles/index.scss';
import '@unocss/reset/tailwind-compat.css';
import { defineComponent, h, reactive } from 'vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { userEvent } from 'vitest/browser';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { AG_TABLE_CONTEXT_KEY } from '@/components/base/ag-table/context';
import { useGateway } from '@/stores/useGateway';
import { useResourceSetting } from '../use-resource-setting';

const SELECTED_BG_RGB = 'rgb(225, 236, 255)';

const {
  checkNeedNewVersionMock,
  getLabelListMock,
  getResourceListMock,
  getVersionListMock,
  routerPushMock,
  routerReplaceMock,
} = vi.hoisted(() => ({
  checkNeedNewVersionMock: vi.fn(),
  getLabelListMock: vi.fn(),
  getResourceListMock: vi.fn(),
  getVersionListMock: vi.fn(),
  routerPushMock: vi.fn(),
  routerReplaceMock: vi.fn(),
}));

const routeState = reactive<{
  meta: Record<string, unknown>
  params: Record<string, string>
  path: string
  query: Record<string, string>
}>({
  meta: {},
  params: { id: '1' },
  path: '/1/resource/setting',
  query: {},
});

vi.mock('vue-router', () => ({
  onBeforeRouteLeave: vi.fn(),
  useRoute: () => routeState,
  useRouter: () => ({
    push: routerPushMock,
    replace: routerReplaceMock,
  }),
}));

vi.mock('@/services/source/gateway/resource', () => ({
  batchDeleteResources: vi.fn(),
  batchEditResources: vi.fn(),
  deleteResources: vi.fn(),
  exportResources: vi.fn(),
  getResourceList: getResourceListMock,
  updateResourceDeprecation: vi.fn(),
}));

vi.mock('@/services/source/gateway/resource-version', () => ({
  checkNeedNewVersion: checkNeedNewVersionMock,
  getVersionList: getVersionListMock,
}));

vi.mock('@/services/source/gateway/label', () => ({
  getLabelList: getLabelListMock,
}));

vi.mock('@/services/source/gateway/resource-doc', () => ({
  exportDocs: vi.fn(),
}));

// 右侧详情面板与非关注弹窗用轻替身，保留真实的 ResourceSplitLayout 与 AgTable
vi.mock('@/views/resource-management/settings/components/ResourceDetail.vue', async () => {
  const { defineComponent: defineStub, h: renderStub } = await import('vue');
  return {
    default: defineStub({
      name: 'ResourceDetailStub',
      props: {
        resourceId: {
          type: Number,
          default: 0,
        },
      },
      emits: ['updated', 'on-jump', 'done'],
      setup: (props, { emit }) => () => renderStub('div', { 'data-test': 'resource-detail-stub' }, [
        renderStub('span', { 'data-test': 'detail-resource-id' }, String(props.resourceId)),
        renderStub('button', {
          'type': 'button',
          'data-test': 'trigger-updated',
          'onClick': () => emit('updated'),
        }, 'refresh'),
        renderStub('button', {
          'type': 'button',
          'data-test': 'trigger-jump',
          'onClick': () => emit('on-jump', 103),
        }, 'jump'),
      ]),
    }),
  };
});

vi.mock('@/components/plugin/plugin-manage/Index.vue', async () => {
  const { defineComponent: defineStub, h: renderStub } = await import('vue');
  return {
    default: defineStub({
      name: 'PluginManageStub',
      props: {
        resourceId: {
          type: Number,
          default: 0,
        },
      },
      setup: props => () => renderStub('div', { 'data-test': 'plugin-manage-stub' }, String(props.resourceId)),
    }),
  };
});

vi.mock('@/views/resource-management/settings/components/ResourceDocViewer.vue', async () => {
  const { defineComponent: defineStub, h: renderStub } = await import('vue');
  return {
    default: defineStub({
      name: 'ResourceDocViewerStub',
      setup: () => () => renderStub('div', { 'data-test': 'doc-viewer-stub' }),
    }),
  };
});

vi.mock('@/views/resource-management/components/TopBar.vue', async () => {
  const { defineComponent: defineStub } = await import('vue');
  return {
    default: defineStub({
      name: 'TopBarStub',
      setup: () => () => null,
    }),
  };
});

vi.mock('@/views/resource-management/components/ResourcePathConflictTips.vue', async () => {
  const { defineComponent: defineStub } = await import('vue');
  return {
    default: defineStub({
      name: 'ResourcePathConflictTipsStub',
      setup: (_props, { expose }) => {
        expose({ refresh: vi.fn() });
        return () => null;
      },
    }),
  };
});

vi.mock('@/views/resource-management/components/ExportResourceDialog.vue', async () => {
  const { defineComponent: defineStub } = await import('vue');
  return {
    default: defineStub({
      name: 'ExportResourceDialogStub',
      setup: () => () => null,
    }),
  };
});

vi.mock('@/views/resource-management/components/ResourceDocSlider.vue', async () => {
  const { defineComponent: defineStub } = await import('vue');
  return {
    default: defineStub({
      name: 'ResourceDocSliderStub',
      setup: () => () => null,
    }),
  };
});

vi.mock('@/views/resource-management/settings/components/DeleteResourceConfirmDialog.vue', async () => {
  const { defineComponent: defineStub } = await import('vue');
  return {
    default: defineStub({
      name: 'DeleteResourceConfirmDialogStub',
      setup: () => () => null,
    }),
  };
});

vi.mock('@/views/resource-management/settings/components/SelectCheckBox.vue', async () => {
  const { defineComponent: defineStub } = await import('vue');
  return {
    default: defineStub({
      name: 'SelectCheckBoxStub',
      setup: () => () => null,
    }),
  };
});

vi.mock('@/components/release/create-resource-version-slider/Index.vue', async () => {
  const { defineComponent: defineStub } = await import('vue');
  return {
    default: defineStub({
      name: 'CreateResourceVersionSliderStub',
      setup: (_props, { expose }) => {
        expose({ showReleaseSideslider: vi.fn() });
        return () => null;
      },
    }),
  };
});

vi.mock('@/components/release/version-diff/Index.vue', async () => {
  const { defineComponent: defineStub } = await import('vue');
  return {
    default: defineStub({
      name: 'VersionDiffStub',
      setup: () => () => null,
    }),
  };
});

import ResourceSetting from '../Index.vue';

const createMockResources = () => ([
  {
    id: 101,
    name: 'v2_open_list_skills',
    description: '获取 Skill 列表',
    method: 'GET',
    path: '/api/v2/open/skills/',
    backend: {
      id: 1,
      name: 'default',
    },
    auth_config: {
      app_verified_required: true,
      auth_verified_required: false,
      resource_perm_required: true,
    },
    plugin_count: 1,
    docs: [],
    labels: [],
    has_updated: false,
    is_deprecated: false,
    kind: 'standard',
    created_time: '2026-12-20 10:00:00',
    updated_time: '2026-12-28 10:00:00',
  },
  {
    id: 102,
    name: 'v2_inner_delete_gateway_maintainers',
    description: '批量移除网关维护人',
    method: 'DELETE',
    path: '/api/v2/inner/gateways/{gateway_name}/maintainers/',
    backend: {
      id: 1,
      name: 'default',
    },
    auth_config: {
      app_verified_required: true,
      auth_verified_required: false,
      resource_perm_required: true,
    },
    plugin_count: 2,
    docs: [],
    labels: [],
    has_updated: false,
    is_deprecated: false,
    kind: 'standard',
    created_time: '2026-12-20 10:00:00',
    updated_time: '2026-12-28 11:00:00',
  },
  {
    id: 103,
    name: 'v2_sync_revoke_permissions',
    description: '回收权限',
    method: 'POST',
    path: '/api/v2/sync/revoke/',
    backend: {
      id: 1,
      name: 'default',
    },
    auth_config: {
      app_verified_required: true,
      auth_verified_required: false,
      resource_perm_required: true,
    },
    plugin_count: 0,
    docs: [],
    labels: [],
    has_updated: false,
    is_deprecated: false,
    kind: 'standard',
    created_time: '2026-12-20 10:00:00',
    updated_time: '2026-12-28 12:00:00',
  },
]);

const mountResourceSetting = async () => {
  const Host = defineComponent({
    name: 'ResourceSettingSelectedRowHost',

    setup() {
      const gatewayStore = useGateway();
      const resourceSettingStore = useResourceSetting();
      gatewayStore.setCurrentGateway({
        id: 1,
        name: 'bk-apigateway',
        kind: 0,
      } as Parameters<typeof gatewayStore.setCurrentGateway>[0]);
      resourceSettingStore.setPageStatus({ isCollapsed: true });
      resourceSettingStore.setPagination(null);

      return () => h('div', {
        style: 'width: 1200px; height: 700px; box-sizing: border-box;',
      }, [
        h(ResourceSetting, { gatewayId: 1 }),
      ]);
    },
  });

  return renderWithApp(Host, {
    global: {
      provide: {
        [AG_TABLE_CONTEXT_KEY as symbol]: {
          getNoticeHeight: () => 0,
        },
      },
    },
  });
};

const getBodyRows = (container: HTMLElement) => (
  [...container.querySelectorAll<HTMLTableRowElement>('.primary-table-wrapper .t-table__body tr')]
);

const expectRowSelectedVisual = (row: HTMLTableRowElement) => {
  expect(row.classList.contains('resource-row-selected')).toBe(true);
  expect(getComputedStyle(row).backgroundColor).toBe(SELECTED_BG_RGB);
  const cells = [...row.querySelectorAll<HTMLTableCellElement>('td')];
  expect(cells.length).toBeGreaterThan(0);
  // 校验整行单元格（含左右固定列 td）均呈现 #e1ecff 背景色
  cells.forEach((cell) => {
    expect(getComputedStyle(cell).backgroundColor).toBe(SELECTED_BG_RGB);
  });
};

describe('资源配置页左右分栏行选中态浏览器回归', () => {
  beforeEach(() => {
    localStorage.clear();
    routeState.meta = {};
    routeState.query = {};
    getResourceListMock.mockImplementation(async () => ({
      count: 3,
      results: createMockResources(),
    }));
    getLabelListMock.mockResolvedValue([]);
    checkNeedNewVersionMock.mockResolvedValue({
      need_new_version: false,
      msg: '',
    });
    getVersionListMock.mockResolvedValue({
      count: 0,
      results: [],
    });
  });

  afterEach(() => {
    localStorage.clear();
  });

  it('展开右侧详情后选中行（含固定列与 hover 态）保持 #e1ecff，切换、刷新与收起/重开同步更新', async () => {
    const { screen } = await mountResourceSetting();

    try {
      await vi.waitFor(() => {
        expect(getBodyRows(screen.container)).toHaveLength(3);
      });

      // 1. 初始收起态：无任何行处于选中态
      getBodyRows(screen.container).forEach((row) => {
        expect(row.classList.contains('resource-row-selected')).toBe(false);
      });

      // 2. 点击第 2 行资源名称打开右侧分栏：仅第 2 行高亮为 #e1ecff（含固定列）
      const secondRowNameTrigger = getBodyRows(screen.container)[1]!.querySelector<HTMLElement>('td:first-child .cursor-pointer')!;
      secondRowNameTrigger.click();

      await vi.waitFor(() => {
        const rows = getBodyRows(screen.container);
        expect(rows[0]!.classList.contains('resource-row-selected')).toBe(false);
        expectRowSelectedVisual(rows[1]!);
        expect(rows[2]!.classList.contains('resource-row-selected')).toBe(false);
      });

      // 3. 鼠标悬浮到已选行与左侧固定列时，保持 #e1ecff，不被表格默认 hover 灰底覆盖
      const selectedRow = getBodyRows(screen.container)[1]!;
      const selectedNameCell = selectedRow.querySelector<HTMLElement>('td:first-child')!;
      await userEvent.hover(selectedNameCell);
      await vi.waitFor(() => {
        expectRowSelectedVisual(getBodyRows(screen.container)[1]!);
      });
      await userEvent.unhover(selectedNameCell);

      // 4. 切换到第 1 行：选中态从第 2 行切到第 1 行
      const firstRowNameTrigger = getBodyRows(screen.container)[0]!.querySelector<HTMLElement>('td:first-child .cursor-pointer')!;
      firstRowNameTrigger.click();

      await vi.waitFor(() => {
        const rows = getBodyRows(screen.container);
        expectRowSelectedVisual(rows[0]!);
        expect(rows[1]!.classList.contains('resource-row-selected')).toBe(false);
        expect(rows[2]!.classList.contains('resource-row-selected')).toBe(false);
      });

      // 5. 右侧详情触发列表刷新返回新对象数组后，第 1 行仍保持选中态
      const fetchCountBefore = getResourceListMock.mock.calls.length;
      const triggerUpdatedBtn = screen.container.querySelector<HTMLButtonElement>('[data-test="trigger-updated"]');
      expect(triggerUpdatedBtn).not.toBeNull();
      triggerUpdatedBtn!.click();

      await vi.waitFor(() => {
        expect(getResourceListMock.mock.calls.length).toBeGreaterThan(fetchCountBefore);
      });
      await vi.waitFor(() => {
        expectRowSelectedVisual(getBodyRows(screen.container)[0]!);
      });

      // 6. 右侧详情触发 @on-jump 跳转到第 3 行：左侧同步高亮第 3 行
      const triggerJumpBtn = screen.container.querySelector<HTMLButtonElement>('[data-test="trigger-jump"]');
      expect(triggerJumpBtn).not.toBeNull();
      triggerJumpBtn!.click();

      await vi.waitFor(() => {
        const rows = getBodyRows(screen.container);
        expect(rows[0]!.classList.contains('resource-row-selected')).toBe(false);
        expectRowSelectedVisual(rows[2]!);
      });

      // 7. 收起右侧分栏：选中态自动清除；再次点击边缘展开：恢复第 3 行选中态
      const collapseBtn = screen.container.querySelector<HTMLButtonElement>('.split-collapse-btn')!;
      collapseBtn.click();

      await vi.waitFor(() => {
        expect(screen.container.querySelector('.split-right-pane')).toBeNull();
        getBodyRows(screen.container).forEach((row) => {
          expect(row.classList.contains('resource-row-selected')).toBe(false);
        });
      });

      const edgeExpandBtn = screen.container.querySelector<HTMLButtonElement>('.split-collapse-btn.is-edge-collapsed')!;
      edgeExpandBtn.click();

      await vi.waitFor(() => {
        expect(screen.container.querySelector('.split-right-pane')).not.toBeNull();
        expectRowSelectedVisual(getBodyRows(screen.container)[2]!);
      });

      // 8. 再次收起分栏后，点击第 2 行「插件数」入口打开插件管理 Tab，第 2 行同步高亮 #e1ecff
      screen.container.querySelector<HTMLButtonElement>('.split-collapse-btn')!.click();
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.split-right-pane')).toBeNull();
      });

      const pluginCountTrigger = [...getBodyRows(screen.container)[1]!.querySelectorAll<HTMLButtonElement>('button')]
        .find(button => button.textContent?.trim() === '2');
      expect(pluginCountTrigger).toBeDefined();
      pluginCountTrigger!.click();

      await vi.waitFor(() => {
        expect(screen.container.querySelector('[data-test="plugin-manage-stub"]')).not.toBeNull();
        expectRowSelectedVisual(getBodyRows(screen.container)[1]!);
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('未点击任何行直接通过右侧边缘按钮展开分栏时，默认展示的首行自动高亮 #e1ecff', async () => {
    const { screen } = await mountResourceSetting();

    try {
      await vi.waitFor(() => {
        expect(getBodyRows(screen.container)).toHaveLength(3);
      });

      const edgeExpandBtn = screen.container.querySelector<HTMLButtonElement>('.split-collapse-btn.is-edge-collapsed')!;
      edgeExpandBtn.click();

      await vi.waitFor(() => {
        expect(screen.container.querySelector('.split-right-pane')).not.toBeNull();
        const rows = getBodyRows(screen.container);
        expectRowSelectedVisual(rows[0]!);
        expect(rows[1]!.classList.contains('resource-row-selected')).toBe(false);
        expect(rows[2]!.classList.contains('resource-row-selected')).toBe(false);
      });
    }
    finally {
      await screen.unmount();
    }
  });
});
