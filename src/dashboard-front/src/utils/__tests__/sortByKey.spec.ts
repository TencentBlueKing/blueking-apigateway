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

import { describe, expect, it } from 'vitest';
import { sortByKey } from '@/utils/sortByKey';

describe('utils/sortByKey', () => {
  it('sorts without case sensitivity, keeps equal keys stable and preserves row references', () => {
    const rows = [
      {
        name: 'Beta',
        id: 1,
      },
      {
        name: 'alpha',
        id: 2,
      },
      {
        name: 'ALPHA',
        id: 3,
      },
      {
        name: 'beta',
        id: 4,
      },
    ];
    const original = [...rows];

    const result = sortByKey(rows, 'name');

    expect(result.map(row => row.id)).toEqual([2, 3, 1, 4]);
    expect(result[0]).toBe(rows[1]);
    expect(result[1]).toBe(rows[2]);
    expect(result[2]).toBe(rows[0]);
    expect(result[3]).toBe(rows[3]);
    expect(rows).toEqual(original);
    expect(result).not.toBe(rows);
  });

  it('uses lexical ordering for strings containing numbers and empty strings', () => {
    const rows = [{ path: '2' }, { path: '' }, { path: '10' }, { path: '1' }];

    expect(sortByKey(rows, 'path').map(row => row.path)).toEqual(['', '1', '10', '2']);
  });

  it('supports numeric keys on tuple rows', () => {
    const rows: [string, number][] = [['Beta', 1], ['alpha', 2]];

    expect(sortByKey(rows, 0)).toEqual([rows[1], rows[0]]);
  });

  it('returns empty results for empty and omitted lists', () => {
    const rows: { name: string }[] = [];

    expect(sortByKey(rows, 'name')).toEqual([]);
    expect(sortByKey<{ name: string }, 'name'>(undefined, 'name')).toEqual([]);
  });
});
