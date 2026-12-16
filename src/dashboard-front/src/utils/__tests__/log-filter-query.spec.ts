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
import { withExtraQuery } from '@/services/http/lib/utils';
import { serializeLogFilterQuery } from '@/utils/log-filter-query';

describe('utils/log-filter-query', () => {
  it('保留全部包含与排除条件，同名参数按 include / exclude 重复出现', () => {
    expect(serializeLogFilterQuery(
      ['request_id:abc', 'app_code:test'],
      ['status:500'],
    )).toBe('include=request_id%3Aabc&include=app_code%3Atest&exclude=status%3A500');
  });

  it('字段值中的特殊字符被编码，不会截断检索条件', () => {
    expect(serializeLogFilterQuery(['path:/a&b=c d'], ['error:x=y']))
      .toBe('include=path%3A%2Fa%26b%3Dc%20d&exclude=error%3Ax%3Dy');
  });

  it('无有效条件时返回空串，与 withExtraQuery 拼接后地址不带多余查询串', () => {
    expect(serializeLogFilterQuery()).toBe('');
    expect(serializeLogFilterQuery([], [''])).toBe('');
    expect(withExtraQuery('/gateways/1/mcp-servers/-/logs/', serializeLogFilterQuery([], [])))
      .toBe('/gateways/1/mcp-servers/-/logs/');
  });
});
