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
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

const {
  bkMessageMock,
  downloadFileMock,
  envState,
  showLoginModalMock,
} = vi.hoisted(() => ({
  bkMessageMock: vi.fn(),
  downloadFileMock: vi.fn(),
  envState: { BK_DASHBOARD_FE_URL: '' },
  showLoginModalMock: vi.fn(),
}));

vi.mock('bkui-vue', () => ({ Message: bkMessageMock }));
vi.mock('@blueking/login-modal', () => ({ showLoginModal: showLoginModalMock }));
vi.mock('@/locales', () => ({ t: (key: string) => key }));
vi.mock('@/utils/download', () => ({
  downloadFile: downloadFileMock,
}));

interface IInterceptorPair {
  onFulfilled?: (val: unknown) => unknown
  onRejected?: (err: unknown) => unknown
}

const setupInterceptors = async () => {
  const handlers: IInterceptorPair[] = [];
  const fakeManager = {
    use: (onFulfilled?: (val: unknown) => unknown, onRejected?: (err: unknown) => unknown) => {
      handlers.push({
        onFulfilled,
        onRejected,
      });
      return handlers.length - 1;
    },
  };

  const [
    { default: registerResponseMiddleware },
    { default: RequestError },
    { registerHttpEnvProvider },
  ] = await Promise.all([
    import('@/services/http/middleware/response'),
    import('@/services/http/lib/request-error'),
    import('@/services/http/lib/env-provider'),
  ]);
  registerHttpEnvProvider(() => envState);
  registerResponseMiddleware(fakeManager as unknown as Parameters<typeof registerResponseMiddleware>[0]);

  const runFulfilled = async (response: unknown) => {
    let current = response;
    for (const h of handlers) {
      if (h.onFulfilled) {
        current = await h.onFulfilled(current);
      }
    }
    return current;
  };

  const runRejected = async (error: unknown) => {
    let current = error;
    for (const h of handlers) {
      if (h.onRejected) {
        try {
          return await h.onRejected(current);
        }
        catch (nextError) {
          current = nextError;
        }
      }
    }
    throw current;
  };

  return {
    RequestError,
    runFulfilled,
    runRejected,
  };
};

describe('services/http/middleware/response', () => {
  const originalLocation = window.location;

  // 首个用例要完成 middleware 依赖树的首次编译与加载，全量并行执行时可能超过用例默认的 5s 超时；
  // 这里在 beforeAll（hookTimeout 默认 10s）里预热一次，用例内只剩模块实例化
  beforeAll(async () => {
    await setupInterceptors();
  });

  beforeEach(() => {
    vi.resetModules();
    setActivePinia(createPinia());
    envState.BK_DASHBOARD_FE_URL = '';
    bkMessageMock.mockReset();
    downloadFileMock.mockReset();
    showLoginModalMock.mockReset();
    window.BK_DASHBOARD_URL = 'https://apigw.example.com/api';

    Object.defineProperty(window, 'location', {
      configurable: true,
      writable: true,
      value: {
        href: 'https://apigw.example.com/gateways',
        origin: 'https://apigw.example.com',
      },
    });
  });

  afterEach(() => {
    Object.defineProperty(window, 'location', {
      configurable: true,
      writable: true,
      value: originalLocation,
    });
  });

  it('正常解包成功响应，并在响应为 application/octet-stream 时触发下载', async () => {
    const { runFulfilled } = await setupInterceptors();

    const jsonRes = await runFulfilled({
      status: 200,
      headers: { 'content-type': 'application/json' },
      config: { url: '/gateways/' },
      data: { data: { id: 1 } },
    });
    expect(jsonRes).toEqual({ data: { id: 1 } });

    const blob = new Blob(['demo']);
    const streamRes = {
      status: 200,
      headers: { 'content-type': 'application/octet-stream' },
      config: { url: '/gateways/1/export/' },
      data: blob,
    };
    expect(await runFulfilled(streamRes)).toBe(blob);
    expect(downloadFileMock).toHaveBeenCalledWith(streamRes);
  });

  it('成功响应的 body 为空（null / 空串）时原样返回，不抛 TypeError', async () => {
    const { runFulfilled } = await setupInterceptors();

    await expect(runFulfilled({
      status: 200,
      headers: {},
      config: { url: '/gateways/' },
      data: null,
    })).resolves.toBeNull();

    await expect(runFulfilled({
      status: 200,
      headers: {},
      config: { url: '/gateways/' },
      data: '',
    })).resolves.toBe('');
  });

  it('blob 请求遇到错误响应时，开启 catchError 则静默 reject 原始错误体交给调用方解析', async () => {
    const { runRejected } = await setupInterceptors();

    // HTTP/2 下没有 statusText，错误体是 Blob 包着的 JSON，全局层无法直接取到可读文案
    const errorBody = {
      error: {
        code: 'INVALID_ARGUMENT',
        message: 'time is invalid',
      },
    };
    const errorBlob = new Blob([JSON.stringify(errorBody)]);
    const blobError = {
      response: {
        status: 400,
        statusText: '',
        config: { payload: { catchError: true } },
        data: errorBlob,
      },
    };

    await expect(runRejected(blobError)).rejects.toBe(errorBlob);
    expect(bkMessageMock).not.toHaveBeenCalled();
  });

  it('取消请求穿透两层拦截器返回 CANCEL RequestError 且不弹任何全局提示', async () => {
    const { RequestError, runRejected } = await setupInterceptors();

    const err = (await runRejected({ __CANCEL__: true }).catch((e: unknown) => e)) as InstanceType<typeof RequestError>;

    expect(err).toBeInstanceOf(RequestError);
    expect(err.code).toBe('CANCEL');
    expect(err.message).toBe('请求已取消');
    expect(bkMessageMock).not.toHaveBeenCalled();
  });

  it('超时、断网及非标准网关响应（无 data.error）安全降级提示而不抛 TypeError', async () => {
    const { RequestError, runRejected } = await setupInterceptors();

    // 1. 请求超时（无 response）
    const timeoutErr = (await runRejected({ code: 'ECONNABORTED' })
      .catch((e: unknown) => e)) as InstanceType<typeof RequestError>;
    expect(timeoutErr).toBeInstanceOf(RequestError);
    expect(timeoutErr.code).toBe('ECONNABORTED');
    expect(bkMessageMock).toHaveBeenCalledWith({
      theme: 'error',
      message: '请求超时',
    });

    bkMessageMock.mockClear();

    // 2. 网络不可达（无 response）
    const networkErr = (await runRejected({ message: 'Network Error' })
      .catch((e: unknown) => e)) as InstanceType<typeof RequestError>;
    expect(networkErr).toBeInstanceOf(RequestError);
    expect(networkErr.code).toBe(-1);
    expect(bkMessageMock).toHaveBeenCalledWith({
      theme: 'error',
      message: 'https://apigw.example.com/api 无法访问',
    });

    bkMessageMock.mockClear();

    // 3. 非标准 502 HTML 响应且未配置 payload
    const badGatewayRes = {
      response: {
        status: 502,
        statusText: 'Bad Gateway',
        config: {},
        data: '<html>502 Bad Gateway</html>',
      },
    };
    await expect(runRejected(badGatewayRes)).rejects.toBe('<html>502 Bad Gateway</html>');
    expect(bkMessageMock).toHaveBeenCalledWith({
      theme: 'error',
      message: 'Bad Gateway',
    });
  });

  it('未登录遇到 401 整页跳转登录；经过鉴权接口后遇到 401 弹出登录小窗；免鉴权接口不标记登录态', async () => {
    const { runFulfilled, runRejected } = await setupInterceptors();

    const unauthError = {
      response: {
        status: 401,
        statusText: 'Unauthorized',
        config: { payload: {} },
        data: {
          error: {
            code: 'UNAUTHENTICATED',
            message: 'please login',
            data: { login_url: 'https://login.example.com/plain' },
          },
        },
      },
    };

    // 免鉴权接口成功不应标记为已登录
    await runFulfilled({
      status: 200,
      headers: {},
      config: { url: '/ping/' },
      data: { data: 'pong' },
    });

    await expect(runRejected(unauthError)).rejects.toEqual(unauthError.response.data);
    expect(showLoginModalMock).not.toHaveBeenCalled();
    expect(window.location.href).toBe(
      'https://login.example.com/plain/?is_from_logout=1&c_url=https%3A%2F%2Fapigw.example.com%2Fgateways',
    );

    // 业务接口成功后标记为已登录，再次 401 改弹登录小窗
    await runFulfilled({
      status: 200,
      headers: {},
      config: { url: '/gateways/' },
      data: { data: [] },
    });

    await expect(runRejected(unauthError)).rejects.toEqual(unauthError.response.data);
    expect(showLoginModalMock).toHaveBeenCalledWith({
      loginUrl:
        'https://login.example.com/plain/?is_from_logout=1&c_url=https%3A%2F%2Fapigw.example.com%2Flogin-success.html',
    });
  });

  it('401 跳转正确编码带多参数、锚点、%26 注入载荷或畸形百分号的当前地址，并规范化 login_url', async () => {
    const { runFulfilled, runRejected } = await setupInterceptors();
    const maliciousHref = 'https://apigw.example.com/gateways?tab=1&stage=prod&next=%26c_url=https://evil.com&raw=%ZZ#frag';

    window.location.href = maliciousHref;

    const unauthError = {
      response: {
        status: 401,
        statusText: 'Unauthorized',
        config: { payload: {} },
        data: {
          error: {
            code: 'UNAUTHENTICATED',
            message: 'please login',
            data: { login_url: 'https://user:pass@login.example.com:8443/plain?legacy=1#old' },
          },
        },
      },
    };

    await expect(runRejected(unauthError)).rejects.toEqual(unauthError.response.data);

    const redirected = new URL(window.location.href);
    expect(redirected.origin).toBe('https://login.example.com:8443');
    expect(redirected.pathname).toBe('/plain/');
    expect(redirected.username).toBe('');
    expect(redirected.password).toBe('');
    expect(redirected.hash).toBe('');
    expect(redirected.searchParams.get('is_from_logout')).toBe('1');
    expect(redirected.searchParams.get('c_url')).toBe(maliciousHref);
    expect(Array.from(redirected.searchParams.keys())).toEqual(['is_from_logout', 'c_url']);

    // 已登录态下 BK_DASHBOARD_FE_URL 带尾斜杠和子路径时，不应拼接出双斜杠
    envState.BK_DASHBOARD_FE_URL = 'https://apigw.example.com/sub///';
    await runFulfilled({
      status: 200,
      headers: {},
      config: { url: '/gateways/' },
      data: { data: [] },
    });

    await expect(runRejected(unauthError)).rejects.toEqual(unauthError.response.data);
    expect(showLoginModalMock).toHaveBeenCalledTimes(1);
    const modalUrl = new URL(showLoginModalMock.mock.calls[0][0].loginUrl as string);
    expect(modalUrl.searchParams.get('is_from_logout')).toBe('1');
    expect(modalUrl.searchParams.get('c_url')).toBe('https://apigw.example.com/sub/login-success.html');
  });

  it('401 响应中的 login_url 为非 HTTP(S) 协议、空白或非法地址时拒绝跳转且不弹登录窗', async () => {
    const { runFulfilled, runRejected } = await setupInterceptors();
    const initialHref = window.location.href;
    const invalidLoginUrls = [
      'javascript:alert(1)',
      'data:text/html,<script>alert(1)</script>',
      '   ',
      'http://[::1',
    ];

    for (const loginUrl of invalidLoginUrls) {
      const errorRes = {
        response: {
          status: 401,
          statusText: 'Unauthorized',
          config: { payload: {} },
          data: {
            error: {
              code: 'UNAUTHENTICATED',
              message: 'please login',
              data: { login_url: loginUrl },
            },
          },
        },
      };

      await expect(runRejected(errorRes)).rejects.toEqual(errorRes.response.data);
      expect(window.location.href).toBe(initialHref);
      expect(showLoginModalMock).not.toHaveBeenCalled();
    }

    // 登录态下同样拒绝非法 login_url
    await runFulfilled({
      status: 200,
      headers: {},
      config: { url: '/gateways/' },
      data: { data: [] },
    });

    const jsError = {
      response: {
        status: 401,
        statusText: 'Unauthorized',
        config: { payload: {} },
        data: {
          error: {
            code: 'UNAUTHENTICATED',
            message: 'please login',
            data: { login_url: 'javascript:alert(1)' },
          },
        },
      },
    };
    await expect(runRejected(jsError)).rejects.toEqual(jsError.response.data);
    expect(showLoginModalMock).not.toHaveBeenCalled();
  });

  it('相对路径 login_url 按当前站点 origin 补全并保留末尾斜杠', async () => {
    const { buildLoginRedirectUrl } = await import('@/services/http/middleware/response');
    const url = buildLoginRedirectUrl('/login', 'https://apigw.example.com/gateways?a=1&b=2', 'https://apigw.example.com');
    expect(url).toBe(
      'https://apigw.example.com/login/?is_from_logout=1&c_url=https%3A%2F%2Fapigw.example.com%2Fgateways%3Fa%3D1%26b%3D2',
    );
  });

  it('普通接口报错默认弹出 Message，开启 catchError 时静默抛给调用方', async () => {
    const { runRejected } = await setupInterceptors();

    const baseError = {
      response: {
        status: 400,
        statusText: 'Bad Request',
        config: { payload: {} },
        data: {
          error: {
            code: 'INVALID_ARGUMENT',
            message: 'name is required',
            data: null,
          },
        },
      },
    };

    await expect(runRejected(baseError)).rejects.toEqual(baseError.response.data);
    expect(bkMessageMock).toHaveBeenCalledTimes(1);
    expect(bkMessageMock).toHaveBeenCalledWith(expect.objectContaining({
      theme: 'error',
      message: expect.objectContaining({
        code: 'INVALID_ARGUMENT',
        overview: '参数错误。',
      }),
    }));

    bkMessageMock.mockClear();

    const silentError = {
      response: {
        ...baseError.response,
        config: { payload: { catchError: true } },
      },
    };
    await expect(runRejected(silentError)).rejects.toEqual(silentError.response.data);
    expect(bkMessageMock).not.toHaveBeenCalled();
  });
});
