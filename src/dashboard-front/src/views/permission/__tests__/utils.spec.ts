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
import { sortByKey } from '../utils';

describe('views/permission/utils', () => {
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
});
