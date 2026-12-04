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

import { afterEach, describe, expect, it, vi } from 'vitest';
import { is24HoursAgo } from '@/utils/getStrFromFile';
import { isAfter24h } from '@/utils/isAfter24h';

describe.each([
  ['isAfter24h', isAfter24h],
  ['is24HoursAgo', is24HoursAgo],
])('utils/%s', (_name, isExpired) => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it.each([
    ['one millisecond before 24 hours', '2026-12-03T12:00:00.001Z', false],
    ['exactly 24 hours', '2026-12-03T12:00:00.000Z', true],
    ['one millisecond after 24 hours', '2026-12-03T11:59:59.999Z', true],
    ['older than 24 hours', '2026-12-01T12:00:00.000Z', true],
    ['an equivalent timestamp with an offset', '2026-12-03T20:00:00.000+08:00', true],
    ['the current time', '2026-12-04T12:00:00.000Z', false],
    ['a future timestamp', '2026-12-05T12:00:00.000Z', false],
    ['an invalid timestamp', 'not-a-date', false],
    ['an empty timestamp', '', false],
  ])('handles %s', (_description, timestamp, expected) => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-04T12:00:00.000Z'));

    expect(isExpired(timestamp)).toBe(expected);
  });
});
