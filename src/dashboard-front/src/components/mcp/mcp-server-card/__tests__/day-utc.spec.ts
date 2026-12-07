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

import dayjs from 'dayjs';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { getUtcTimeAgo, setupDayjsLocale } from '../day-utc';

describe('components/mcp/mcp-server-card/day-utc', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('setupDayjsLocale 覆盖相对时间的同时保留月份与星期配置，且 getUtcTimeAgo 安全处理无效输入', () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-11-24T12:00:00.000Z'));

    setupDayjsLocale('en');
    expect(dayjs('2026-11-24').format('MMMM')).toBe('November');

    setupDayjsLocale('unsupported-lang');
    expect(dayjs.locale()).toBe('zh-cn');
    expect(dayjs('2026-11-24').format('MMMM')).toBe('十一月');

    expect(getUtcTimeAgo('')).toBe('');
    expect(getUtcTimeAgo('not-a-date')).toBe('');
    expect(getUtcTimeAgo('2026-11-24T11:55:00.000Z')).toContain('5');
  });
});
