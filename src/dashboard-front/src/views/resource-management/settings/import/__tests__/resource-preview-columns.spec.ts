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

import { type ComputedRef, defineComponent, h, ref } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { BaseTableCellParams, ITableColumn, TableRow } from '@/components/base/ag-table';
import { useGateway } from '@/stores/useGateway';
import type { ILocalImportedResource } from '@/types/resource';
import { type IResourcePreviewColumnsOptions, useResourcePreviewColumns } from '../use-resource-preview-columns';

vi.mock('vue-i18n', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-i18n')>();
  return {
    ...actual,
    useI18n: () => ({ t: (key: string) => key }),
  };
});

type PreviewColumn = ITableColumn<ILocalImportedResource>;

const createResourceRow = (
  overrides: Partial<ILocalImportedResource> = {},
): TableRow<ILocalImportedResource> => ({
  _localId: 0,
  _unchecked: false,
  id: null,
  name: 'get_users',
  method: 'GET',
  path: '/api/v1/users/',
  is_public: true,
  allow_apply_permission: true,
  auth_config: {
    auth_verified_required: true,
    app_verified_required: true,
    resource_perm_required: true,
    oauth2_personal_client_enabled: true,
    oauth2_public_client_enabled: false,
  },
  backend: {
    name: 'default',
    config: {
      method: 'GET',
      path: '/users/',
      match_subpath: false,
      timeout: 30,
    },
  },
  ...overrides,
});

const createColumnsHost = (
  options: IResourcePreviewColumnsOptions,
  oauth2AppEnabled = true,
) => {
  const pinia = createPinia();
  setActivePinia(pinia);
  useGateway().setCurrentGateway({
    id: 1,
    name: 'demo-gw',
    oauth2_app_enabled: oauth2AppEnabled,
  });

  let columns!: ComputedRef<PreviewColumn[]>;
  const Host = defineComponent({
    setup() {
      columns = useResourcePreviewColumns(options);
      return () => h('div');
    },
  });

  const wrapper = mount(Host, {
    global: {
      plugins: [pinia],
    },
  });

  return {
    columns,
    wrapper,
  };
};

const renderColumnCell = (column: PreviewColumn, row: TableRow<ILocalImportedResource>) => {
  expect(typeof column.cell).toBe('function');
  const cellRenderer = column.cell as (
    createElement: typeof h,
    context: BaseTableCellParams<TableRow<ILocalImportedResource>>,
  ) => unknown;

  return mount({
    setup() {
      return () => cellRenderer(h, {
        col: column,
        colIndex: 0,
        row,
        rowIndex: 0,
      } as BaseTableCellParams<TableRow<ILocalImportedResource>>);
    },
  }, {
    global: {
      directives: {
        'bk-tooltips': {},
      },
    },
  });
};

describe('views/resource-management/settings/import/use-resource-preview-columns', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it('默认输出完整共享列顺序，并随 isAiGateway 响应式切换列集', () => {
    const isAiGateway = ref(false);
    const { columns, wrapper } = createColumnsHost({
      isAiGateway: () => isAiGateway.value,
    });

    expect(columns.value.map(col => col.colKey)).toEqual([
      'name',
      'auth_config',
      'resource_perm_required',
      'is_public',
      'allow_apply_permission',
      'path',
      'method',
      'backend',
      'backend_method',
      'backend_path',
    ]);

    const authCol = columns.value.find(col => col.colKey === 'auth_config')!;
    const publicCol = columns.value.find(col => col.colKey === 'is_public')!;
    const pathCol = columns.value.find(col => col.colKey === 'path')!;

    expect(authCol.title).toBe('认证方式');
    expect(authCol.width).toBeUndefined();
    expect(authCol.ellipsis).toBe(true);
    expect(publicCol.title).toBe('是否公开');
    expect(publicCol.width).toBeUndefined();
    expect(publicCol.ellipsis).toBe(true);
    expect(pathCol.width).toBeUndefined();
    expect(pathCol.minWidth).toBe(160);

    // 切换为 AI 网关后显示资源类型并隐藏普通后端方法/路径列
    isAiGateway.value = true;
    expect(columns.value.map(col => col.colKey)).toEqual([
      'name',
      'kind',
      'auth_config',
      'resource_perm_required',
      'is_public',
      'allow_apply_permission',
      'path',
      'method',
      'backend',
    ]);
    expect(columns.value.find(col => col.colKey === 'backend')?.title).toBe('后端/模型服务');

    wrapper.unmount();
  });

  it('支持通过配置覆盖认证方式与是否公开的表头、宽度、ellipsis 及路径列宽', () => {
    const renderAuthTitle = () => h('span', '自定义认证表头');
    const renderPublicTitle = () => h('span', '自定义公开表头');

    const { columns, wrapper } = createColumnsHost({
      isAiGateway: () => false,
      pathWidth: 160,
      authConfig: {
        title: renderAuthTitle,
        width: 100,
        ellipsis: false,
      },
      isPublic: {
        title: renderPublicTitle,
        width: 100,
      },
    });

    const authCol = columns.value.find(col => col.colKey === 'auth_config')!;
    const publicCol = columns.value.find(col => col.colKey === 'is_public')!;
    const pathCol = columns.value.find(col => col.colKey === 'path')!;
    const backendPathCol = columns.value.find(col => col.colKey === 'backend_path')!;

    expect(authCol.title).toBe(renderAuthTitle);
    expect(authCol.width).toBe(100);
    expect(authCol.ellipsis).toBe(false);
    expect(publicCol.title).toBe(renderPublicTitle);
    expect(publicCol.width).toBe(100);
    expect(publicCol.ellipsis).toBe(true);
    expect(pathCol.width).toBe(160);
    expect(backendPathCol.width).toBe(160);

    wrapper.unmount();
  });

  it('认证与权限四列的单元格文本与高亮样式在正反态下表现准确', () => {
    const { columns, wrapper } = createColumnsHost({
      isAiGateway: () => false,
    }, true);

    const authCol = columns.value.find(col => col.colKey === 'auth_config')!;
    const permCol = columns.value.find(col => col.colKey === 'resource_perm_required')!;
    const publicCol = columns.value.find(col => col.colKey === 'is_public')!;
    const applyCol = columns.value.find(col => col.colKey === 'allow_apply_permission')!;

    const enabledRow = createResourceRow();
    const disabledRow = createResourceRow({
      is_public: false,
      allow_apply_permission: false,
      auth_config: {
        auth_verified_required: false,
        app_verified_required: false,
        resource_perm_required: false,
        oauth2_personal_client_enabled: false,
        oauth2_public_client_enabled: false,
      },
    });

    const authEnabled = renderColumnCell(authCol, enabledRow);
    expect(authEnabled.text()).toBe('用户认证（个人令牌、OAuth2 授权）');
    authEnabled.unmount();

    const permEnabled = renderColumnCell(permCol, enabledRow);
    expect(permEnabled.text()).toBe('是');
    expect(permEnabled.find('span').classes()).toContain('color-#ffb400');
    permEnabled.unmount();

    const publicEnabled = renderColumnCell(publicCol, enabledRow);
    expect(publicEnabled.text()).toBe('是');
    expect(publicEnabled.find('span').classes()).toContain('color-#ffb400');
    publicEnabled.unmount();

    const applyEnabled = renderColumnCell(applyCol, enabledRow);
    expect(applyEnabled.text()).toBe('是');
    expect(applyEnabled.find('span').classes()).toContain('color-#ffb400');
    applyEnabled.unmount();

    const authDisabled = renderColumnCell(authCol, disabledRow);
    expect(authDisabled.text()).toBe('不认证');
    authDisabled.unmount();

    const permDisabled = renderColumnCell(permCol, disabledRow);
    expect(permDisabled.text()).toBe('否');
    expect(permDisabled.find('span').classes()).not.toContain('color-#ffb400');
    permDisabled.unmount();

    const publicDisabled = renderColumnCell(publicCol, disabledRow);
    expect(publicDisabled.text()).toBe('否');
    expect(publicDisabled.find('span').classes()).not.toContain('color-#ffb400');
    publicDisabled.unmount();

    const applyDisabled = renderColumnCell(applyCol, disabledRow);
    expect(applyDisabled.text()).toBe('否');
    expect(applyDisabled.find('span').classes()).not.toContain('color-#ffb400');
    applyDisabled.unmount();

    // 异常 auth_config 与缺省布尔值按存量口径展示（-- 与 是）
    const fallbackRow = createResourceRow({
      is_public: undefined,
      allow_apply_permission: undefined,
      auth_config: '{invalid' as unknown as ILocalImportedResource['auth_config'],
    });
    const authFallback = renderColumnCell(authCol, fallbackRow);
    expect(authFallback.text()).toBe('--');
    authFallback.unmount();

    const permFallback = renderColumnCell(permCol, fallbackRow);
    expect(permFallback.text()).toBe('--');
    permFallback.unmount();

    const publicFallback = renderColumnCell(publicCol, fallbackRow);
    expect(publicFallback.text()).toBe('是');
    publicFallback.unmount();

    const applyFallback = renderColumnCell(applyCol, fallbackRow);
    expect(applyFallback.text()).toBe('是');
    applyFallback.unmount();

    // app_verified_required 为 false 时校验应用权限按「否」展示
    const inactivePermRow = createResourceRow({
      auth_config: {
        auth_verified_required: true,
        app_verified_required: false,
        resource_perm_required: true,
      },
    });
    const permInactive = renderColumnCell(permCol, inactivePermRow);
    expect(permInactive.text()).toBe('否');
    permInactive.unmount();

    wrapper.unmount();
  });

  it('V1 模式下认证列按大类组合展示且不附带 V2 用户子方式括号', () => {
    const { columns, wrapper } = createColumnsHost({
      isAiGateway: () => false,
    }, false);
    const authCol = columns.value.find(col => col.colKey === 'auth_config')!;

    const cell = renderColumnCell(authCol, createResourceRow());
    expect(cell.text()).toBe('用户认证、应用认证');
    cell.unmount();
    wrapper.unmount();
  });
});
