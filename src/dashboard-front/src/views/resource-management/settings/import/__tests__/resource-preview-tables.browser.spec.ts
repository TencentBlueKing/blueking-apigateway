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

import { type VNodeChild, defineComponent, h, nextTick, ref } from 'vue';
import { Alert, Checkbox, PopConfirm, Switcher } from 'bkui-vue';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { AG_TABLE_CONTEXT_KEY } from '@/components/base/ag-table/context';
import { useGateway } from '@/stores/useGateway';
import type { ILocalImportedResource, IPublicConfig } from '@/types/resource';
import ExcludedResourceTable from '../components/ExcludedResourceTable.vue';
import PendingResourceTable from '../components/PendingResourceTable.vue';

const createRow = (index: number, overrides: Partial<ILocalImportedResource> = {}): ILocalImportedResource => ({
  _localId: index,
  _unchecked: false,
  id: null,
  name: `res_${index}`,
  method: 'GET',
  path: `/api/v1/res_${index}/`,
  is_public: true,
  allow_apply_permission: true,
  auth_config: {
    auth_verified_required: true,
    app_verified_required: true,
    resource_perm_required: true,
    oauth2_personal_client_enabled: true,
    oauth2_public_client_enabled: false,
  },
  plugin_configs: [],
  backend: {
    name: 'default',
    config: {
      method: 'GET',
      path: `/res_${index}/`,
      match_subpath: false,
      timeout: 30,
    },
  },
  ...overrides,
});

const mountPreviewHost = async (renderContent: () => VNodeChild) => {
  const Host = defineComponent({
    setup() {
      useGateway().setCurrentGateway({
        id: 1,
        name: 'demo-gw',
        oauth2_app_enabled: true,
        allow_update_gateway_auth: true,
      });

      return () => h('div', [renderContent()]);
    },
  });

  return renderWithApp(Host, {
    global: {
      provide: {
        [AG_TABLE_CONTEXT_KEY as symbol]: { getNoticeHeight: () => 0 },
      },
      components: {
        BkAlert: Alert,
        BkCheckbox: Checkbox,
        BkCheckboxGroup: Checkbox.Group,
        BkPopConfirm: PopConfirm,
        BkSwitcher: Switcher,
      },
    },
  });
};

const getColumnIndexMap = (container: Element) => {
  const headers = [...container.querySelectorAll<HTMLTableCellElement>('thead th[data-colkey]')];
  return new Map(headers.map((th, index) => [th.dataset.colkey ?? '', index]));
};

const getRowAuthCells = (container: Element, rowName: string) => {
  const colIndex = getColumnIndexMap(container);
  const nameIdx = colIndex.get('name');
  const authIdx = colIndex.get('auth_config');
  const permIdx = colIndex.get('resource_perm_required');
  const publicIdx = colIndex.get('is_public');
  const applyIdx = colIndex.get('allow_apply_permission');

  expect(nameIdx).toBeDefined();
  expect(authIdx).toBeDefined();
  expect(permIdx).toBeDefined();
  expect(publicIdx).toBeDefined();
  expect(applyIdx).toBeDefined();

  // TDesign 表格 tr 不输出行键属性，按名称列单元格精确比对避免子串误命中
  const rowEl = [...container.querySelectorAll<HTMLTableRowElement>('tbody tr')].find((tr) => {
    const cells = tr.querySelectorAll<HTMLTableCellElement>('td');
    return cells[nameIdx!]?.textContent?.trim() === rowName;
  });
  expect(rowEl).not.toBeUndefined();
  const cells = [...rowEl!.querySelectorAll<HTMLTableCellElement>('td')];

  return {
    auth: cells[authIdx!]?.textContent?.trim(),
    perm: {
      text: cells[permIdx!]?.textContent?.trim(),
      highlighted: Boolean(cells[permIdx!]?.querySelector('.color-\\#ffb400')),
    },
    isPublic: {
      text: cells[publicIdx!]?.textContent?.trim(),
      highlighted: Boolean(cells[publicIdx!]?.querySelector('.color-\\#ffb400')),
    },
    allowApply: {
      text: cells[applyIdx!]?.textContent?.trim(),
      highlighted: Boolean(cells[applyIdx!]?.querySelector('.color-\\#ffb400')),
    },
  };
};

describe('ResourceImport / 待导入表与已排除表共享列与分页浏览器测试', () => {
  afterEach(() => {
    document.querySelectorAll('.bk-popover').forEach(node => node.remove());
  });

  it('同一批资源在待导入表与已排除表中的认证与权限四列展示一致，且两表保留各自操作与只读状态', async () => {
    const sharedRows = [
      createRow(1),
      createRow(2, {
        is_public: false,
        allow_apply_permission: false,
        auth_config: {
          auth_verified_required: false,
          app_verified_required: true,
          resource_perm_required: false,
          oauth2_personal_client_enabled: false,
          oauth2_public_client_enabled: false,
        },
      }),
    ];

    const tempPublicConfig = ref<IPublicConfig>({
      is_public: true,
      allow_apply_permission: true,
    });
    const pendingEdits: string[] = [];
    const pendingExcludes: string[] = [];
    const restoredNames: string[] = [];

    const { screen } = await mountPreviewHost(() => [
      h('section', { class: 'pending-wrap' }, [
        h(PendingResourceTable, {
          'action': 'add',
          'tableData': sharedRows,
          'tempPublicConfig': tempPublicConfig.value,
          'onUpdate:tempPublicConfig': (val: IPublicConfig) => {
            tempPublicConfig.value = val;
          },
          'onShowRowEdit': (row: ILocalImportedResource) => pendingEdits.push(row.name ?? ''),
          'onToggleRowUnchecked': (row: ILocalImportedResource) => pendingExcludes.push(row.name ?? ''),
        }),
      ]),
      h('section', { class: 'excluded-wrap' }, [
        h(ExcludedResourceTable, {
          tableData: sharedRows,
          onToggleRowUnchecked: (row: ILocalImportedResource) => restoredNames.push(row.name ?? ''),
        }),
      ]),
      h('section', { class: 'readonly-wrap' }, [
        h(ExcludedResourceTable, {
          tableData: sharedRows,
          readonly: true,
        }),
      ]),
    ]);

    const pendingSection = screen.container.querySelector('.pending-wrap')!;
    const excludedSection = screen.container.querySelector('.excluded-wrap')!;
    const readonlySection = screen.container.querySelector('.readonly-wrap')!;

    await vi.waitFor(() => {
      expect(pendingSection.textContent).toContain('res_1');
      expect(excludedSection.textContent).toContain('res_1');
      expect(readonlySection.textContent).toContain('res_1');
    });

    // 两张表对同一资源的四列文案与高亮状态完全一致
    expect(getRowAuthCells(pendingSection, 'res_1')).toEqual(getRowAuthCells(excludedSection, 'res_1'));
    expect(getRowAuthCells(pendingSection, 'res_2')).toEqual(getRowAuthCells(excludedSection, 'res_2'));
    expect(getRowAuthCells(pendingSection, 'res_1')).toEqual({
      auth: '用户认证（个人令牌、OAuth2 授权）',
      perm: {
        text: '是',
        highlighted: true,
      },
      isPublic: {
        text: '是',
        highlighted: true,
      },
      allowApply: {
        text: '是',
        highlighted: true,
      },
    });
    expect(getRowAuthCells(pendingSection, 'res_2')).toEqual({
      auth: '应用认证',
      perm: {
        text: '否',
        highlighted: false,
      },
      isPublic: {
        text: '否',
        highlighted: false,
      },
      allowApply: {
        text: '否',
        highlighted: false,
      },
    });

    // 待导入表保留批量修改表头与「修改配置」「不导入」操作
    expect(pendingSection.querySelector('.auth-config-col-label .edit-action')).not.toBeNull();
    expect(pendingSection.querySelector('.public-config-col-label .edit-action')).not.toBeNull();
    const editBtn = [...pendingSection.querySelectorAll<HTMLButtonElement>('button')]
      .find(btn => btn.textContent?.trim() === '修改配置')!;
    const excludeBtn = [...pendingSection.querySelectorAll<HTMLButtonElement>('button')]
      .find(btn => btn.textContent?.trim() === '不导入')!;
    editBtn.click();
    excludeBtn.click();
    expect(pendingEdits).toEqual(['res_1']);
    expect(pendingExcludes).toEqual(['res_1']);

    // 已排除表保留「恢复导入」，且只读态隐藏操作列并禁用文档与插件按钮
    const restoreBtn = [...excludedSection.querySelectorAll<HTMLButtonElement>('button')]
      .find(btn => btn.textContent?.trim() === '恢复导入')!;
    restoreBtn.click();
    expect(restoredNames).toEqual(['res_1']);

    expect(readonlySection.textContent).not.toContain('恢复导入');
    const readonlyDocBtn = [...readonlySection.querySelectorAll<HTMLButtonElement>('button')]
      .find(btn => btn.textContent?.includes('详情'))!;
    expect(readonlyDocBtn.disabled).toBe(true);
  });

  it('两张表在数据缩减导致当前页越界时，通过 AgTable 原生本地分页收敛至最后有效页', async () => {
    const pendingRows = ref(Array.from({ length: 25 }, (_, idx) => createRow(idx + 1)));
    const excludedRows = ref(Array.from({ length: 25 }, (_, idx) => createRow(idx + 101)));
    const tempPublicConfig = ref<IPublicConfig>({
      is_public: true,
      allow_apply_permission: true,
    });

    const { screen } = await mountPreviewHost(() => [
      h('section', { class: 'pending-page-wrap' }, [
        h(PendingResourceTable, {
          'action': 'add',
          'tableData': pendingRows.value,
          'tempPublicConfig': tempPublicConfig.value,
          'onUpdate:tempPublicConfig': (val: IPublicConfig) => {
            tempPublicConfig.value = val;
          },
        }),
      ]),
      h('section', { class: 'excluded-page-wrap' }, [
        h(ExcludedResourceTable, {
          tableData: excludedRows.value,
        }),
      ]),
    ]);

    const pendingWrap = screen.container.querySelector('.pending-page-wrap')!;
    const excludedWrap = screen.container.querySelector('.excluded-page-wrap')!;

    await vi.waitFor(() => {
      expect(pendingWrap.querySelector('tbody')?.textContent).toContain('res_1');
      expect(excludedWrap.querySelector('tbody')?.textContent).toContain('res_101');
    });

    // 分别翻到第 3 页（默认每页 10 条，第 3 页包含 res_21~res_25 / res_121~res_125）
    const clickPageNumber = (section: Element, pageNum: string) => {
      const pageBtn = [...section.querySelectorAll<HTMLElement>('.t-pagination__number')]
        .find(el => el.textContent?.trim() === pageNum)!;
      expect(pageBtn).not.toBeUndefined();
      pageBtn.click();
    };

    clickPageNumber(pendingWrap, '3');
    clickPageNumber(excludedWrap, '3');

    await vi.waitFor(() => {
      expect(pendingWrap.querySelector('tbody')?.textContent).toContain('res_21');
      expect(pendingWrap.querySelector('tbody')?.textContent).not.toContain('res_11');
      expect(excludedWrap.querySelector('tbody')?.textContent).toContain('res_121');
      expect(excludedWrap.querySelector('tbody')?.textContent).not.toContain('res_111');
    });

    // 缩减到 15 条（共 2 页）时，越界页码收敛到最后有效页第 2 页而非回到第 1 页
    pendingRows.value = pendingRows.value.slice(0, 15);
    excludedRows.value = excludedRows.value.slice(0, 15);
    await nextTick();

    await vi.waitFor(() => {
      expect(pendingWrap.querySelector('.t-pagination__number.t-is-current')?.textContent?.trim()).toBe('2');
      expect(pendingWrap.querySelector('tbody')?.textContent).toContain('res_11');
      expect(pendingWrap.querySelector('tbody')?.textContent).not.toContain('res_2');
      expect(excludedWrap.querySelector('.t-pagination__number.t-is-current')?.textContent?.trim()).toBe('2');
      expect(excludedWrap.querySelector('tbody')?.textContent).toContain('res_111');
      expect(excludedWrap.querySelector('tbody')?.textContent).not.toContain('res_102');
    });

    // 继续缩减到仅剩 1 页时，回到第 1 页并正常渲染数据
    pendingRows.value = pendingRows.value.slice(0, 3);
    excludedRows.value = excludedRows.value.slice(0, 3);
    await nextTick();

    await vi.waitFor(() => {
      expect(pendingWrap.querySelector('.t-pagination__number.t-is-current')?.textContent?.trim()).toBe('1');
      expect(pendingWrap.querySelector('tbody')?.textContent).toContain('res_1');
      expect(excludedWrap.querySelector('.t-pagination__number.t-is-current')?.textContent?.trim()).toBe('1');
      expect(excludedWrap.querySelector('tbody')?.textContent).toContain('res_101');
    });
  });
});
