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

import { h, shallowRef } from 'vue';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import AgTable, { type IAgTableInstance } from '@/components/base/ag-table';
import { resetTDesignLocaleCache } from '@/components/base/ag-table/tdesign-locale';
import { locale } from '@/locales';
import {
  FIXTURE_ROWS,
  type IFixtureRow,
  type IMountedFixture,
  cleanupFixtures,
  createDefaultColumns,
  findFilterPopup,
  findVisible,
  mountIsolated,
  waitUntil,
} from './helpers';

describe('AgTable 真实浏览器国际化渲染（默认分页、简洁分页、筛选弹层）', () => {
  const fixtures: IMountedFixture[] = [];
  const initialLocale = locale.value;

  const track = (fixture: IMountedFixture) => {
    fixtures.push(fixture);
    return fixture;
  };

  beforeEach(() => {
    localStorage.clear();
    resetTDesignLocaleCache();
    locale.value = 'zh-cn';
  });

  afterEach(() => {
    try {
      cleanupFixtures(fixtures);
    }
    finally {
      locale.value = initialLocale;
      resetTDesignLocaleCache();
      localStorage.clear();
    }
  });

  it('英文环境下真实 DOM 分页文案、每页条数下拉、简洁分页与列筛选按钮均生效，切回中文同步恢复', async () => {
    const tableRef = shallowRef<IAgTableInstance<IFixtureRow> | null>(null);
    const fixture = track(mountIsolated(() => h(AgTable, {
      ref: tableRef,
      tableData: FIXTURE_ROWS,
      localPage: true,
      columns: createDefaultColumns(),
    })));

    const totalEl = () => fixture.container.querySelector<HTMLElement>('.t-pagination__total');
    const pageSizeInput = () => fixture.container.querySelector<HTMLInputElement>('.t-pagination__select input');
    const filterIcon = () => fixture.container.querySelector<HTMLElement>('.t-table__filter-icon');

    // 1. 默认中文界面渲染中文分页与筛选文案
    await waitUntil(() => totalEl()?.textContent?.includes('共 2 条数据'), fixture.errors);
    expect(pageSizeInput()?.value).toContain('条/页');

    // 2. 切换为英文，按需加载 TDesign en_US 语言包后真实 DOM 响应式切换为英文
    locale.value = 'en';
    await waitUntil(() => totalEl()?.textContent?.includes('2 items'), fixture.errors);
    await waitUntil(() => pageSizeInput()?.value.includes('/ page'), fixture.errors);
    expect(totalEl()?.textContent).not.toContain('共');
    expect(pageSizeInput()?.value).not.toContain('条/页');

    // 打开每页条数下拉菜单，确认全部选项文案均为英文
    fixture.container.querySelector<HTMLElement>('.t-pagination__select .t-input')?.click();
    await waitUntil(() => findVisible('.t-select__dropdown'), fixture.errors);
    const dropdownText = findVisible('.t-select__dropdown')?.textContent ?? '';
    expect(dropdownText).toContain('10 / page');
    expect(dropdownText).toContain('20 / page');
    expect(dropdownText).not.toContain('条/页');

    // 3. 校验表头筛选弹层内置按钮文案已切换为英文（Confirm / Reset）
    filterIcon()!.click();
    await waitUntil(() => findFilterPopup()?.textContent?.includes('Confirm'), fixture.errors);
    const filterPopupText = findFilterPopup()?.textContent ?? '';
    expect(filterPopupText).toContain('Confirm');
    expect(filterPopupText).toContain('Reset');
    expect(filterPopupText).not.toContain('确认');
    expect(filterPopupText).not.toContain('重置');
    filterIcon()!.click();
    await waitUntil(() => !findFilterPopup(), fixture.errors);

    // 4. 切换简洁分页（分栏详情态），确认 Jumper 文案切换为 Jump to 且不含中文“跳至/页”
    tableRef.value!.setPaginationTheme({
      theme: 'simple',
      showPageSize: false,
    });
    const jumpEl = () => fixture.container.querySelector<HTMLElement>('.t-pagination__jump');
    await waitUntil(() => jumpEl()?.textContent?.includes('Jump to'), fixture.errors);
    expect(jumpEl()?.textContent).not.toContain('跳至');
    expect(jumpEl()?.textContent).not.toContain('页');

    // 5. 切回中文，分页与筛选按钮文案均同步恢复中文
    tableRef.value!.resetPaginationTheme();
    locale.value = 'zh-cn';
    await waitUntil(() => totalEl()?.textContent?.includes('共 2 条数据'), fixture.errors);
    await waitUntil(() => pageSizeInput()?.value.includes('条/页'), fixture.errors);

    filterIcon()!.click();
    await waitUntil(() => findFilterPopup()?.textContent?.includes('确认'), fixture.errors);
    expect(findFilterPopup()?.textContent).toContain('重置');
    expect(fixture.errors).toEqual([]);
  });

  it('初始即处于英文环境时，表格首次挂载自动懒加载英文包并完成真实分页渲染', async () => {
    locale.value = 'en';

    const fixture = track(mountIsolated(() => h(AgTable, {
      tableData: [FIXTURE_ROWS[0]],
      localPage: true,
      columns: createDefaultColumns(),
    })));

    const totalEl = () => fixture.container.querySelector<HTMLElement>('.t-pagination__total');
    const pageSizeInput = () => fixture.container.querySelector<HTMLInputElement>('.t-pagination__select input');

    await waitUntil(() => totalEl()?.textContent?.includes('1 item'), fixture.errors);
    await waitUntil(() => pageSizeInput()?.value.includes('/ page'), fixture.errors);
    expect(totalEl()?.textContent).not.toContain('共');
    expect(fixture.errors).toEqual([]);
  });
});
