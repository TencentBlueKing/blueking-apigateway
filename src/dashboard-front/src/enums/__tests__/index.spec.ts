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
import { getMethodTheme } from '@/enums';

describe('enums/getMethodTheme', () => {
  it('按 HTTP 方法忽略大小写返回对应主题，空值或未知方法返回 undefined', () => {
    expect(getMethodTheme('GET')).toBe('success');
    expect(getMethodTheme('get')).toBe('success');
    expect(getMethodTheme('Post')).toBe('info');
    expect(getMethodTheme('patch')).toBe('info');
    expect(getMethodTheme('PUT')).toBe('warning');
    expect(getMethodTheme('delete')).toBe('danger');
    expect(getMethodTheme('any')).toBe('success');
    expect(getMethodTheme('HEAD')).toBeUndefined();
    expect(getMethodTheme('')).toBeUndefined();
    expect(getMethodTheme(undefined)).toBeUndefined();
  });
});
