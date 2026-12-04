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
import { getDuplicateKeys } from '@/utils/duplicateKeys';

describe('utils/getDuplicateKeys', () => {
  it('reports each value once in the order its second occurrence is encountered', () => {
    const rows = ['alpha', 'beta', 'beta', 'alpha', 'beta'].map(name => ({ name }));
    const original = [...rows];

    expect(getDuplicateKeys(rows, 'name')).toEqual(['beta', 'alpha']);
    expect(rows).toEqual(original);
  });

  it('ignores empty fields and non-object rows while keeping zero and false', () => {
    const rows = [
      null,
      undefined,
      'invalid',
      0,
      false,
      { value: null },
      { value: null },
      { value: undefined },
      { value: undefined },
      { value: '' },
      { value: '' },
      {},
      {},
      { value: 0 },
      { value: false },
      { value: 0 },
      { value: false },
    ];

    expect(getDuplicateKeys(rows, 'value')).toEqual([0, false]);
  });

  it('keeps number and string values distinct and recognizes repeated NaN', () => {
    const rows = [1, '1', Number.NaN, '1', 1, Number.NaN].map(value => ({ value }));

    expect(getDuplicateKeys(rows, 'value')).toEqual(['1', 1, Number.NaN]);
  });

  it('compares object values by identity', () => {
    const shared = { name: 'demo' };
    const rows = [
      { value: shared },
      { value: { name: 'demo' } },
      { value: shared },
    ];

    const result = getDuplicateKeys(rows, 'value');

    expect(result).toHaveLength(1);
    expect(result[0]).toBe(shared);
  });

  it('supports string keys on array rows', () => {
    const rows: [string][] = [['alpha'], ['beta'], ['alpha']];

    expect(getDuplicateKeys(rows, '0')).toEqual(['alpha']);
  });

  it('returns no duplicates for empty, single and unique rows or an empty key', () => {
    expect(getDuplicateKeys([], 'name')).toEqual([]);
    expect(getDuplicateKeys([{ name: 'only' }], 'name')).toEqual([]);
    expect(getDuplicateKeys([{ name: 'alpha' }, { name: 'beta' }], 'name')).toEqual([]);
    expect(getDuplicateKeys([{ name: 'alpha' }, { name: 'alpha' }], '')).toEqual([]);
  });
});
