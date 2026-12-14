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

describe('services/http/lib/env-provider', () => {
  it('未注册环境读取器时在开发模式下仅告警一次并回退为空对象，注册后返回最新配置', async () => {
    vi.resetModules();
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);

    const { getHttpEnv, registerHttpEnvProvider } = await import('@/services/http/lib/env-provider');

    expect(getHttpEnv()).toEqual({});
    expect(getHttpEnv()).toEqual({});
    expect(warnSpy).toHaveBeenCalledTimes(1);
    expect(warnSpy.mock.calls[0][0]).toContain('registerHttpEnvProvider');

    registerHttpEnvProvider(() => ({
      BK_DASHBOARD_CSRF_COOKIE_NAME: 'custom_csrf',
      BK_DASHBOARD_FE_URL: 'https://fe.example.com',
    }));

    expect(getHttpEnv()).toEqual({
      BK_DASHBOARD_CSRF_COOKIE_NAME: 'custom_csrf',
      BK_DASHBOARD_FE_URL: 'https://fe.example.com',
    });
    expect(warnSpy).toHaveBeenCalledTimes(1);
  });
});
