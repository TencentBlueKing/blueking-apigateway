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
import { createMemoryHistory, createRouter } from 'vue-router';
import { buildToolboxLink } from '@/utils/toolbox-link';

const createTestRouter = (base: string) => createRouter({
  history: createMemoryHistory(base),
  routes: [
    {
      path: '/platform-tools/toolbox',
      name: 'PlatformToolsToolbox',
      component: {},
    },
  ],
});

describe('buildToolboxLink', () => {
  it('keeps the site base path and only sets request_id by default', () => {
    const url = new URL(buildToolboxLink(createTestRouter('/apigateway/'), 'req-1'));

    expect(url.origin).toBe(window.location.origin);
    expect(url.pathname).toBe('/apigateway/platform-tools/toolbox');
    expect([...url.searchParams]).toEqual([['request_id', 'req-1']]);
  });

  it('selects the given tool and encodes the request id', () => {
    const url = new URL(buildToolboxLink(createTestRouter('/'), 'a&b=c', 2));

    expect(url.pathname).toBe('/platform-tools/toolbox');
    expect(url.searchParams.get('request_id')).toBe('a&b=c');
    expect(url.searchParams.get('toolbox_id')).toBe('2');
  });
});
