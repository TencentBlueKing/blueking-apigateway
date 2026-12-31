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

import { effectScope } from 'vue';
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
import { useAgRequest } from '@/hooks/use-ag-request';
import { registerHttpEnvProvider } from '@/services/http/lib/env-provider';
import Request from '@/services/http/lib/request';
import { getActiveRequestSignal, runWithRequestSignal } from '@/services/http/lib/request-signal';
import { useEnv } from '@/stores/useEnv';

describe('services/http/lib/request', () => {
  let warnSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    setActivePinia(createPinia());
    registerHttpEnvProvider(() => useEnv().env);
    window.BK_DASHBOARD_URL = 'https://apigw.example.com/api';
    axiosMock.mockReset();
    cancelTokenSourceMock.mockClear();
    cookieGetMock.mockReset();
    warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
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

  it('缺失 CSRF Cookie 时仅写方法输出 console.warn，非写方法（GET/download）不产生控制台噪音', async () => {
    cookieGetMock.mockReturnValue(undefined);
    axiosMock.mockResolvedValue({ data: {} });

    // 首屏 env-vars/ 返回前 BK_DASHBOARD_CSRF_COOKIE_NAME 为空，非写方法不应触发告警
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

  it('在 runWithRequestSignal 上下文内自动为 GET 注入 AbortSignal，不覆盖显式配置且不自动中止写请求与文件下载', async () => {
    const http = httpModule.default;
    const outerController = new AbortController();
    const innerController = new AbortController();
    const explicitController = new AbortController();
    axiosMock.mockResolvedValue({ data: 'ok' });

    // 1. GET 请求未显式传 signal 时，自动挂载当前上下文 signal，并支持嵌套恢复
    await runWithRequestSignal(outerController.signal, async () => {
      const p1 = http.get<string>('/gateways/1/members/');
      const p2 = runWithRequestSignal(innerController.signal, () => http.get<string>('/gateways/2/members/'));
      const p3 = http.get<string>('/gateways/3/members/', undefined, { signal: explicitController.signal });
      // 写方法与文件下载（GET + responseType: 'blob'）不自动挂载上下文 signal
      const pPost = http.post<string>('/gateways/1/members/', { username: 'alice' });
      const pDownload = http.get<void>('/gateways/1/logs/export/', {}, { responseType: 'blob' });
      await Promise.all([p1, p2, p3, pPost, pDownload]);
    });

    // 退出上下文后自动清空
    expect(getActiveRequestSignal()).toBeUndefined();

    expect(axiosMock).toHaveBeenNthCalledWith(1, expect.objectContaining({
      url: '/gateways/1/members/',
      method: 'get',
      signal: outerController.signal,
    }));
    expect(axiosMock).toHaveBeenNthCalledWith(2, expect.objectContaining({
      url: '/gateways/2/members/',
      method: 'get',
      signal: innerController.signal,
    }));
    expect(axiosMock).toHaveBeenNthCalledWith(3, expect.objectContaining({
      url: '/gateways/3/members/',
      method: 'get',
      signal: explicitController.signal,
    }));
    expect(axiosMock.mock.calls[3]?.[0]).not.toHaveProperty('signal');
    expect(axiosMock.mock.calls[4]?.[0]).not.toHaveProperty('signal');

    // 上下文外发起的普通 GET 不携带 signal
    await http.get<string>('/gateways/4/members/');
    expect(axiosMock.mock.calls[5]?.[0]).not.toHaveProperty('signal');
  });

  it('与 useAgRequest 联动时，新 GET 请求顶替或 cancel/作用域销毁自动中止底层 axios signal', async () => {
    const http = httpModule.default;
    const signals: AbortSignal[] = [];

    axiosMock.mockImplementation((config: { signal?: AbortSignal }) => {
      if (config.signal) {
        signals.push(config.signal);
      }
      return new Promise(() => undefined);
    });

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(
      (page: number) => http.get<string>('/gateways/1/members/', { page }),
      { immediate: false },
    ))!;

    state.run(1);
    state.run(2);

    expect(signals).toHaveLength(2);
    expect(signals[0].aborted).toBe(true);
    expect(signals[1].aborted).toBe(false);

    scope.stop();
    expect(signals[1].aborted).toBe(true);
  });
});
