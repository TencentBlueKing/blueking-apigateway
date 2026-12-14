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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  getDurationAfterRenew,
  getDurationText,
  getDurationTextColor,
  sortByKey,
} from '../utils';

vi.mock('@/locales', () => ({ t: (key: string) => key }));

describe('views/permission/utils', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-07T00:00:00Z'));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('sortByKey 按指定字符串键忽略大小写升序排序并保留同键项', () => {
    const items = [
      { name: 'Charlie' },
      { name: 'alpha' },
      { name: 'Beta' },
      { name: 'Alpha' },
    ];
    expect(sortByKey(items, 'name')).toEqual([
      { name: 'alpha' },
      { name: 'Alpha' },
      { name: 'Beta' },
      { name: 'Charlie' },
    ]);
  });

  it('getDurationText 正确区分永久、已过期、不足 1 小时、按小时与按天展示', () => {
    expect(getDurationText(null)).toBe('永久');
    expect(getDurationText('2026-12-06T23:59:59Z')).toBe('已过期');
    expect(getDurationText('2026-12-07T00:30:00Z')).toBe('不足 1 小时');
    expect(getDurationText('2026-12-07T05:00:00Z')).toBe('5小时');
    expect(getDurationText('2026-12-10T00:00:00Z')).toBe('3天');
  });

  it('getDurationTextColor 按永久/已过期/正常有效返回对应色值', () => {
    expect(getDurationTextColor(null)).toBe('#2caf5e');
    expect(getDurationTextColor('2026-12-06T00:00:00Z')).toBe('#f59500');
    expect(getDurationTextColor('2026-12-10T00:00:00Z')).toBe('#63656e');
  });

  it('getDurationAfterRenew 按未过期顺延、已过期自今日起算、0 天转永久规则计算', () => {
    expect(getDurationAfterRenew(null, 180)).toBe('永久');
    expect(getDurationAfterRenew('2026-12-10T00:00:00Z', 0)).toBe('永久');
    expect(getDurationAfterRenew('2026-12-10T00:00:00Z', 30)).toBe('33天');
    expect(getDurationAfterRenew('2026-12-01T00:00:00Z', 30)).toBe('30天');
  });
});
