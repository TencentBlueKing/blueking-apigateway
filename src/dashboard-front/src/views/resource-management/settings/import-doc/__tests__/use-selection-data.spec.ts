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

import { describe, expect, it, vi } from 'vitest';
import { useSelection } from '../use-selection-data';

describe('views/resource-management/settings/import-doc/use-selection-data', () => {
  it('支持单选增删、按规则过滤全选并深拷贝，以及重置清空表格选择', () => {
    const rows = [
      {
        id: 1,
        name: 'r1',
        disabled: false,
      },
      {
        id: 2,
        name: 'r2',
        disabled: true,
      },
      {
        id: 3,
        name: 'r3',
        disabled: false,
      },
    ];
    const {
      selections,
      handleSelectionChange,
      handleSelectAllChange,
      resetSelections,
    } = useSelection({ isRowSelectEnable: row => !row.disabled });

    handleSelectionChange({
      checked: true,
      data: rows,
      row: rows[0],
    });
    handleSelectionChange({
      checked: true,
      data: rows,
      row: rows[2],
    });
    expect(selections.value.map(item => item.id)).toEqual([1, 3]);

    handleSelectionChange({
      checked: false,
      data: rows,
      row: rows[0],
    });
    expect(selections.value.map(item => item.id)).toEqual([3]);

    // 全选过滤掉不可选行，且深拷贝隔离原行对象
    handleSelectAllChange({
      checked: true,
      data: rows,
    });
    expect(selections.value.map(item => item.id)).toEqual([1, 3]);
    selections.value[0].name = 'mutated';
    expect(rows[0].name).toBe('r1');

    // 取消全选
    handleSelectAllChange({
      checked: false,
      data: rows,
    });
    expect(selections.value).toEqual([]);

    // 重置并联动表格实例 clearSelection
    handleSelectAllChange({
      checked: true,
      data: rows,
    });
    const clearSelection = vi.fn();
    resetSelections({ clearSelection });
    expect(selections.value).toEqual([]);
    expect(clearSelection).toHaveBeenCalledTimes(1);
  });
});
