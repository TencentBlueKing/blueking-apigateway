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

import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { axiosMock, cancelTokenSourceMock, cookieGetMock } = vi.hoisted(() => {
  const sourceMock = vi.fn(() => ({
    token: { reason: undefined },
    cancel: vi.fn(),
  }));
  const mockFn = vi.fn();
  Object.assign(mockFn, {
    defaults: { headers: { common: {} as Record<string, string> } },
    interceptors: {
      request: {
        handlers: [],
        use: vi.fn(),
      },
      response: {
        handlers: [{}],
        use: vi.fn(),
      },
    },
    CancelToken: {
      source: sourceMock,
    },
  });

  return {
    axiosMock: mockFn,
    cancelTokenSourceMock: sourceMock,
    cookieGetMock: vi.fn(),
  };
});

vi.mock('axios', () => ({ default: axiosMock }));
vi.mock('js-cookie', () => ({
  default: {
    get: cookieGetMock,
  },
}));
vi.mock('@/services/http/middleware/response', () => ({ default: vi.fn() }));

import * as httpModule from '@/services/http';
import { registerHttpEnvProvider } from '@/services/http/lib/env-provider';
import Request from '@/services/http/lib/request';
import { useEnv } from '@/stores/useEnv';

describe('services/http/lib/request', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    registerHttpEnvProvider(() => useEnv().env);
    window.BK_DASHBOARD_URL = 'https://apigw.example.com/api';
    axiosMock.mockReset();
    cancelTokenSourceMock.mockClear();
    cookieGetMock.mockReset();
    vi.spyOn(console, 'warn').mockImplementation(() => undefined);
  });

  it('按方法类型区分 query 参数与 body 数据，注入 CSRF 请求头，且普通请求不创建无用途的 CancelToken', async () => {
    const envStore = useEnv();
    envStore.env.BK_DASHBOARD_CSRF_COOKIE_NAME = 'custom_csrf_cookie';
    cookieGetMock.mockReturnValue('token-xyz');
    axiosMock.mockResolvedValue({ data: { items: [1] } });

    const getReq = new Request({
      url: '/gateways/',
      method: 'get',
      params: { limit: 10 },
      payload: { timeout: 5000 },
    });
    const getResult = await getReq.run();

    expect(getResult).toEqual({ items: [1] });
    expect(cookieGetMock).toHaveBeenCalledWith('custom_csrf_cookie');
    expect(cancelTokenSourceMock).not.toHaveBeenCalled();

    const firstCallConfig = axiosMock.mock.calls[0]?.[0] as Record<string, unknown>;
    expect(firstCallConfig).toMatchObject({
      baseURL: 'https://apigw.example.com/api',
      url: '/gateways/',
      method: 'get',
      params: { limit: 10 },
      timeout: 5000,
      headers: expect.objectContaining({ 'X-CSRFToken': 'token-xyz' }),
    });
    expect(firstCallConfig).not.toHaveProperty('cancelToken');

    // POST 请求应将 params 放入 data 字段
    axiosMock.mockResolvedValue({ data: { id: 99 } });
    const postReq = new Request({
      url: '/gateways/',
      method: 'post',
      params: { name: 'demo' },
    });
    const postResult = await postReq.run();

    expect(postResult).toEqual({ id: 99 });
    expect(axiosMock).toHaveBeenLastCalledWith(expect.objectContaining({
      method: 'post',
      data: { name: 'demo' },
    }));
    expect(cancelTokenSourceMock).not.toHaveBeenCalled();
  });

  it('响应 body 为空（null / 空串）时解包得到 undefined，不抛 TypeError', async () => {
    axiosMock.mockResolvedValueOnce(null);
    const nullReq = new Request({
      url: '/gateways/',
      method: 'get',
    });
    await expect(nullReq.run()).resolves.toBeUndefined();

    axiosMock.mockResolvedValueOnce('');
    const emptyReq = new Request({
      url: '/gateways/',
      method: 'get',
    });
    await expect(emptyReq.run()).resolves.toBeUndefined();
  });

  it('重复 GET 请求每次都会实际发起请求，且按需透传 signal、responseType、headers 与 catchError', async () => {
    const http = httpModule.default;
    const controller = new AbortController();

    axiosMock.mockResolvedValueOnce({ data: 'first-response' });
    axiosMock.mockResolvedValueOnce({ data: 'second-response' });

    const first = await http.get<string>('/gateways/1/items/', { page: 1 }, {
      signal: controller.signal,
      responseType: 'blob',
      headers: { 'X-Bk-Tenant-Id': 'tenant-a' },
      catchError: true,
    });
    const second = await http.get<string>('/gateways/1/items/', { page: 1 });

    expect(first).toBe('first-response');
    expect(second).toBe('second-response');
    expect(axiosMock).toHaveBeenCalledTimes(2);
    expect(cancelTokenSourceMock).not.toHaveBeenCalled();
    expect(axiosMock).toHaveBeenNthCalledWith(1, expect.objectContaining({
      url: '/gateways/1/items/',
      method: 'get',
      params: { page: 1 },
      signal: controller.signal,
      responseType: 'blob',
      headers: expect.objectContaining({ 'X-Bk-Tenant-Id': 'tenant-a' }),
      catchError: true,
      payload: expect.objectContaining({
        signal: controller.signal,
        responseType: 'blob',
        catchError: true,
      }),
    }));
  });

  it('公共入口已移除全局取消令牌导出并保留 withExtraQuery', () => {
    expect('getCancelTokenSource' in httpModule).toBe(false);
    expect('setCancelTokenSource' in httpModule).toBe(false);
    expect(typeof httpModule.withExtraQuery).toBe('function');
  });

  it('缺失 CSRF Cookie 时仅写方法输出 console.warn，只读 GET/download 请求不产生首屏控制台噪音', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    cookieGetMock.mockReturnValue(undefined);
    axiosMock.mockResolvedValue({ data: {} });

    // 首屏 env-vars/ 返回前 BK_DASHBOARD_CSRF_COOKIE_NAME 为空，只读请求不应触发告警
    await new Request({
      url: '/accounts/userinfo/',
      method: 'get',
    }).run();
    await new Request({
      url: '/gateways/1/export/',
      method: 'download',
    }).run();
    expect(warnSpy).not.toHaveBeenCalled();

    // 需要携带 X-CSRFToken 的写方法在缺失 Cookie 时仍输出提示
    for (const method of ['post', 'put', 'patch', 'delete'] as const) {
      warnSpy.mockClear();
      await new Request({
        url: '/gateways/',
        method,
      }).run();
      expect(warnSpy).toHaveBeenCalledTimes(1);
      expect(warnSpy).toHaveBeenCalledWith('Can not find csrftoken in document.cookie');
    }

    // 命中 Cookie 后写方法不再触发告警
    warnSpy.mockClear();
    cookieGetMock.mockReturnValue('token-ready');
    await new Request({
      url: '/gateways/',
      method: 'post',
    }).run();
    expect(warnSpy).not.toHaveBeenCalled();
  });
});
