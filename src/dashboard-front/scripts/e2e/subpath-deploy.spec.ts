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

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { type Browser, type BrowserContext, type Page, chromium } from 'playwright';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { resolveBrowserExecutable } from '../browser-executable.mjs';
import {
  type ISubpathStaticServer,
  startSubpathStaticServer,
} from '../subpath-deploy-harness.mjs';

const ROOT_DIR = fileURLToPath(new URL('../../', import.meta.url));
const DIST_DIR = path.join(ROOT_DIR, 'dist');
const MOCK_BACKEND_URL = 'https://mock-apigw-backend.invalid/backend';

interface ISubpathMatrixCase {
  label: string
  subpath: string
  expectedPrefix: string
}

const SUBPATH_MATRIX: ISubpathMatrixCase[] = [
  {
    label: '根路径 /',
    subpath: '/',
    expectedPrefix: '',
  },
  {
    label: '单级子路径（带尾斜杠）/apigw/',
    subpath: '/apigw/',
    expectedPrefix: '/apigw',
  },
  {
    label: '单级子路径（无尾斜杠）/apigw',
    subpath: '/apigw',
    expectedPrefix: '/apigw',
  },
  {
    label: '多级嵌套子路径 /bk/apigw/',
    subpath: '/bk/apigw/',
    expectedPrefix: '/bk/apigw',
  },
];

interface IPageDiagnostics {
  pageErrors: string[]
  consoleErrors: string[]
  requestFailures: string[]
  httpErrors: string[]
  unexpectedExternalRequests: string[]
  backendPaths: string[]
  workerUrls: string[]
}

const MOCK_GATEWAY_LIST_ITEM = {
  id: 1,
  name: 'demo-gateway',
  display_name: 'Demo Gateway',
  description: 'Subpath deployment baseline gateway',
  status: 1,
  kind: 0,
  is_official: false,
  is_public: false,
  maintainers: ['admin'],
  created_by: 'admin',
  updated_time: '2026-01-01 00:00:00',
  resource_count: 1,
  stages: [
    {
      id: 1,
      name: 'prod',
      released: true,
    },
  ],
};

const MOCK_GATEWAY_DETAIL = {
  ...MOCK_GATEWAY_LIST_ITEM,
  developers: [],
  viewers: [],
  api_domain: 'https://demo-gateway.invalid',
  docs_url: '',
  public_key: '',
  allow_update_gateway_auth: true,
  bk_app_codes: [],
  related_app_codes: [],
  extra_info: {},
  programmable_gateway_git_info: null,
};

/**
 * 根据后端路径返回离线冒烟所需的最小模拟响应体（统一包裹在 { data } 内以匹配响应拦截器契约）
 */
const buildMockBackendPayload = (apiPath: string, frontendBaseUrl: string): unknown => {
  if (apiPath === '/accounts/userinfo/') {
    return {
      data: {
        avatar_url: '',
        chinese_name: '管理员',
        display_name: '管理员',
        tenant_id: null,
        time_zone: 'Asia/Shanghai',
        username: 'admin',
      },
    };
  }
  if (apiPath === '/settings/env-vars/') {
    return {
      data: {
        BK_ANALYSIS_SCRIPT_SRC: '',
        BK_APIGATEWAY_VERSION: '1.25.0',
        BK_APISIX_DOC_URL: '',
        BK_APISIX_URL: '',
        BK_API_RESOURCE_URL_TMPL: '',
        BK_APP_CODE: 'bk_apigateway',
        BK_COMPONENT_API_URL: '',
        BK_DASHBOARD_COOKIE_DOMAIN: '',
        BK_DASHBOARD_CSRF_COOKIE_DOMAIN: '',
        BK_DASHBOARD_CSRF_COOKIE_NAME: 'bk_apigw_dashboard_csrftoken',
        BK_DASHBOARD_FE_URL: frontendBaseUrl.replace(/\/+$/, ''),
        BK_DASHBOARD_URL: MOCK_BACKEND_URL,
        BK_DEFAULT_TEST_APP_CODE: 'bk_apigateway',
        BK_DOCS_URL_PREFIX: '',
        BK_LOGIN_URL: '',
        BK_PAAS_APP_REPO_URL_TMPL: '',
        BK_SDK_LANGUAGES: ['python'],
        BK_SHARED_RES_URL: '',
        BK_USER_PERSONAL_CENTER_LINK: '',
        BK_USER_WEB_API_URL: '',
        CLI: {
          ACCESS_TOKEN_EXPIRE_DAYS: 0,
          BK_API_URL_TMPL: '',
          DETAIL_URL: '',
          GIT_REPO_URL: '',
          NPM_INSTALL_CMD: '',
          OVERVIEW: [],
          SKILL_NPM_INSTALL_CMD: '',
          USER_KEY: '',
          USER_KEY_EXPIRE_DAYS: 0,
        },
        CREATE_CHAT_API: '',
        DOC_LINKS: {},
        EDITION: 'ee',
        FRONTEND_ENCRYPT: {
          enabled: false,
        },
        HELPER: {
          href: '',
          name: '',
        },
        PAAS_APP_CREATE_LINK: '',
        PAAS_DEVELOPER_CENTER_LINK: '',
        SEND_CHAT_API: '',
        USE_BK_USER_WEB: false,
      },
    };
  }
  if (apiPath === '/settings/feature-flags/') {
    return {
      data: {
        ALLOW_CREATE_APPCHAT: false,
        ALLOW_UPLOAD_SDK_TO_REPOSITORY: false,
        ENABLE_AI_COMPLETION: false,
        ENABLE_BK_CLI: false,
        ENABLE_BK_NOTICE: false,
        ENABLE_DISPLAY_NAME_RENDER: false,
        ENABLE_GATEWAY_OPERATION_STATUS: false,
        ENABLE_GATEWAY_SDK: false,
        ENABLE_HEALTH_CHECK: false,
        ENABLE_ITSM4_PERMISSION_APPLY: false,
        ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT: false,
        ENABLE_MCP_SERVER_OAUTH2_PUBLIC_CLIENT: false,
        ENABLE_MCP_SERVER_OBSERVABILITY: false,
        ENABLE_MCP_SERVER_PROMPT: false,
        ENABLE_MONITOR: true,
        ENABLE_MULTI_TENANT_MODE: false,
        ENABLE_RESOURCE_PATH_CONFLICT_CHECK: false,
        ENABLE_RUN_DATA: true,
        ENABLE_RUN_DATA_METRICS: true,
        ENABLE_SDK: true,
        ENABLE_SKILL: false,
        GATEWAY_APP_BINDING_ENABLED: false,
      },
    };
  }
  if (apiPath === '/version-log/') {
    return {
      data: [
        {
          content: 'Subpath deployment baseline',
          date: '2026-01-01',
          version: 'V1.25.0',
        },
      ],
    };
  }
  if (apiPath === '/me/workbench/permissions/pending-count/') {
    return {
      data: {
        gateways: 0,
        mcp_servers: 0,
        total: 0,
      },
    };
  }
  if (apiPath === '/gateways/') {
    return {
      data: {
        count: 1,
        results: [MOCK_GATEWAY_LIST_ITEM],
      },
    };
  }
  if (apiPath === '/gateways/1/me/role/') {
    return {
      data: {
        role: 'administrator',
      },
    };
  }
  if (apiPath === '/gateways/1/') {
    return {
      data: MOCK_GATEWAY_DETAIL,
    };
  }
  if (apiPath === '/gateways/1/stages/') {
    return {
      data: [
        {
          id: 1,
          name: 'prod',
          description: '生产环境',
          status: 1,
          publish_id: 1,
          publish_validate_msg: '',
          publish_version: '1.0.0',
          new_resource_version: '',
          release: {
            created_by: 'admin',
            created_time: '2026-01-01 00:00:00',
            status: 'success',
          },
          resource_version: {
            id: 1,
            schema_version: '2.0',
            version: '1.0.0',
          },
        },
      ],
    };
  }
  if (apiPath.endsWith('/pending-count/') || apiPath.endsWith('/count/')) {
    return {
      data: {
        count: 0,
      },
    };
  }
  return {
    data: {
      count: 0,
      results: [],
    },
  };
};

/**
 * 为独立浏览器上下文装配离线后端 Mock 与错误观测器
 */
const setupInstrumentedContext = async (
  browser: Browser,
  server: ISubpathStaticServer,
  cookieLanguage?: string,
): Promise<{
  context: BrowserContext
  page: Page
  diagnostics: IPageDiagnostics
}> => {
  const context = await browser.newContext({
    viewport: {
      width: 1280,
      height: 920,
    },
  });

  try {
    await context.addInitScript(() => {
      const storage = (globalThis as unknown as {
        localStorage?: { setItem: (key: string, value: string) => void }
      }).localStorage;
      storage?.setItem('latest-version', 'V1.25.0');
    });

    if (cookieLanguage) {
      await context.addCookies([
        {
          name: 'blueking_language',
          value: cookieLanguage,
          url: server.origin,
        },
      ]);
    }

    const diagnostics: IPageDiagnostics = {
      pageErrors: [],
      consoleErrors: [],
      requestFailures: [],
      httpErrors: [],
      unexpectedExternalRequests: [],
      backendPaths: [],
      workerUrls: [],
    };

    const mockBackendOrigin = new URL(MOCK_BACKEND_URL).origin;
    const backendPrefix = new URL(MOCK_BACKEND_URL).pathname.replace(/\/+$/, '');

    // 统一接管所有 HTTP(S) 请求：放行本地静态服、模拟后端 API、显式阻断并记录任何非预期外网请求
    await context.route(/^https?:\/\//i, async (route) => {
      const request = route.request();
      const requestUrl = new URL(request.url());

      if (requestUrl.origin === server.origin) {
        await route.continue();
        return;
      }

      const matchesMockBackend = requestUrl.origin === mockBackendOrigin
        && (requestUrl.pathname === backendPrefix || requestUrl.pathname.startsWith(`${backendPrefix}/`));

      if (!matchesMockBackend) {
        diagnostics.unexpectedExternalRequests.push(`${request.method()} ${request.url()}`);
        await route.abort('blockedbyclient');
        return;
      }

      const apiPath = requestUrl.pathname.slice(backendPrefix.length) || '/';

      const corsHeaders = {
        'access-control-allow-credentials': 'true',
        'access-control-allow-headers': 'Content-Type, X-CSRFToken, X-Requested-With',
        'access-control-allow-methods': 'GET, POST, PUT, PATCH, DELETE, OPTIONS',
        'access-control-allow-origin': server.origin,
      };

      if (request.method() === 'OPTIONS') {
        await route.fulfill({
          status: 204,
          headers: corsHeaders,
        });
        return;
      }

      diagnostics.backendPaths.push(apiPath);
      const payload = buildMockBackendPayload(apiPath, server.baseUrl);
      await route.fulfill({
        status: 200,
        contentType: 'application/json; charset=utf-8',
        headers: corsHeaders,
        body: JSON.stringify(payload),
      });
    });

    const page = await context.newPage();

    page.on('pageerror', (err) => {
      diagnostics.pageErrors.push(err.message);
    });
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        diagnostics.consoleErrors.push(msg.text());
      }
    });
    page.on('requestfailed', (req) => {
      const failureText = req.failure()?.errorText || 'unknown';
      // 路由切换或页面刷新时浏览器主动取消在途请求不视为部署异常；被上方路由阻断的外链已在 unexpectedExternalRequests 记录
      if (failureText.includes('ERR_ABORTED') || failureText.includes('ERR_BLOCKED_BY_CLIENT')) {
        return;
      }
      diagnostics.requestFailures.push(`${req.method()} ${req.url()} (${failureText})`);
    });
    page.on('response', (res) => {
      if (res.status() >= 400) {
        diagnostics.httpErrors.push(`${res.status()} ${res.url()}`);
      }
    });
    page.on('worker', (worker) => {
      diagnostics.workerUrls.push(worker.url());
    });

    return {
      context,
      page,
      diagnostics,
    };
  }
  catch (err) {
    // 装配中途失败时确保关闭已创建的 context，防止浏览器上下文泄漏
    await context.close().catch(() => undefined);
    throw err;
  }
};

interface IRuntimeWorker {
  addEventListener: (event: string, listener: (ev: {
    data?: unknown
    message?: string
  }) => void) => void
  postMessage: (message: unknown) => void
  terminate: () => void
}

interface IRuntimeGlobals {
  BK_DASHBOARD_URL?: string
  BK_SITE_PATH?: string
  BK_STATIC_URL?: string
  MonacoEnvironment?: {
    getWorker: (moduleId: string, label: string) => IRuntimeWorker
  }
  document?: {
    fonts?: {
      ready: Promise<unknown>
    }
    querySelector: (selector: string) => unknown
    querySelectorAll: (selector: string) => ArrayLike<{
      href?: string
      getAttribute: (name: string) => string | null
    }>
  }
}

/**
 * 读取浏览器按当前 document.baseURI 解析后的 modulepreload 绝对地址，
 * 兼容根绝对路径、相对路径（./assets/...）以及 <base href="..."> 方案。
 */
const readModulePreloadUrls = (page: Page) => page.evaluate(() => {
  const doc = (globalThis as unknown as IRuntimeGlobals).document;
  if (!doc) {
    return [];
  }
  return Array.from(doc.querySelectorAll('link[rel="modulepreload"]'))
    .map(el => el.href || el.getAttribute('href') || '')
    .filter(Boolean);
});

/**
 * 通过页面注册的 MonacoEnvironment.getWorker 拉起指定 Worker 并完成真实的 Monaco SimpleWorkerProtocol
 * 双向握手校验（确保脚本非空、注册了 onmessage 且能处理 $initialize 请求并回传 ReplyMessage），
 * 任何加载错误/协议错误均在宿主侧即时 reject，finally 中无条件清理监听与 terminate Worker。
 */
const verifyMonacoWorkerInSubpath = async (
  page: Page,
  label: string,
  expectedPrefixUrl: string,
) => {
  const handleKey = `__subpathBaselineWorker_${label}`;
  const workerPromise = page.waitForEvent('worker', { timeout: 10_000 });
  // 防止外层提前失败时 workerPromise 超时触发未处理 rejection
  workerPromise.catch(() => undefined);

  let cleanupListeners = () => undefined as void;
  const failFastPromise = new Promise<never>((_resolve, reject) => {
    const onPageError = (err: Error) => {
      cleanupListeners();
      reject(new Error(`Monaco ${label} worker 触发页面异常: ${err.message}`));
    };
    const onResponse = (res: {
      status: () => number
      url: () => string
    }) => {
      if (res.status() >= 400 && /\.worker/i.test(res.url())) {
        cleanupListeners();
        reject(new Error(`Monaco ${label} worker 脚本响应异常 (${res.status()}): ${res.url()}`));
      }
    };
    cleanupListeners = () => {
      page.off('pageerror', onPageError);
      page.off('response', onResponse);
    };
    page.on('pageerror', onPageError);
    page.on('response', onResponse);
  });
  failFastPromise.catch(() => undefined);

  try {
    // 1. 通过页面真实工厂创建 Worker，并将 error/messageerror 绑定到页面内状态供后续握手直接回传
    await page.evaluate(({ workerLabel, workerHandleKey }) => {
      const g = globalThis as unknown as IRuntimeGlobals & Record<string, unknown>;
      const env = g.MonacoEnvironment;
      if (!env) {
        throw new Error('MonacoEnvironment 未注册');
      }
      const worker = env.getWorker('', workerLabel);
      const state: {
        worker: IRuntimeWorker
        error: string | null
        onError: (msg: string) => void
      } = {
        worker,
        error: null,
        onError: () => undefined,
      };
      worker.addEventListener('error', (ev) => {
        const msg = ev?.message || 'worker error';
        state.error = msg;
        state.onError(msg);
      });
      worker.addEventListener('messageerror', () => {
        const msg = 'worker messageerror';
        state.error = msg;
        state.onError(msg);
      });
      g[workerHandleKey] = state;
    }, {
      workerLabel: label,
      workerHandleKey: handleKey,
    });

    const worker = await Promise.race([workerPromise, failFastPromise]);
    expect(worker.url().startsWith(expectedPrefixUrl)).toBe(true);

    // 2. 校验 Worker 顶层脚本已真实执行并注册 onmessage（空脚本为 null，无法通过）
    const hasMessageHandler = await worker.evaluate(
      () => typeof (globalThis as unknown as { onmessage?: unknown }).onmessage === 'function',
    );
    expect(hasMessageHandler, `Monaco ${label} worker 应完成脚本初始化并注册 onmessage`).toBe(true);

    // 3. 发送 Monaco SimpleWorkerProtocol 唤醒消息 + $initialize 请求，验证 Worker 真实处理并返回 ReplyMessage
    const handshakeReply = await page.evaluate(({ workerLabel, workerHandleKey }) => new Promise<{
      vsWorker?: number
      seq?: string
      type?: number
      err?: unknown
    }>((resolve, reject) => {
      const g = globalThis as unknown as Record<string, {
        worker: IRuntimeWorker
        error: string | null
        onError: (msg: string) => void
      } | undefined>;
      const state = g[workerHandleKey];
      if (!state) {
        reject(new Error(`Monaco ${workerLabel} worker 状态丢失`));
        return;
      }
      if (state.error) {
        reject(new Error(`Monaco ${workerLabel} worker 加载失败: ${state.error}`));
        return;
      }

      const timer = globalThis.setTimeout(() => {
        reject(new Error(`Monaco ${workerLabel} worker $initialize 握手超时`));
      }, 8_000);

      const finish = (cb: () => void) => {
        globalThis.clearTimeout(timer);
        cb();
      };

      state.onError = (msg: string) => {
        finish(() => reject(new Error(`Monaco ${workerLabel} worker 运行异常: ${msg}`)));
      };

      state.worker.addEventListener('message', (ev) => {
        const data = ev?.data as {
          vsWorker?: number
          seq?: string
          type?: number
          err?: unknown
        } | undefined;
        if (data && data.vsWorker === 1 && data.seq === '1') {
          finish(() => resolve(data));
        }
      });

      // 首条消息触发 Monaco worker 顶层 initialize()，次条消息发送标准 $initialize RequestMessage (type=0)
      state.worker.postMessage('ignore');
      state.worker.postMessage({
        vsWorker: 1,
        req: '1',
        channel: 'default',
        method: '$initialize',
        args: [1, {}, ''],
        type: 0,
      });
    }), {
      workerLabel: label,
      workerHandleKey: handleKey,
    });

    expect(handshakeReply.type, `Monaco ${label} worker 应返回 ReplyMessage (type=1)`).toBe(1);
    expect(handshakeReply.err, `Monaco ${label} worker $initialize 不应返回错误`).toBeUndefined();
  }
  finally {
    cleanupListeners();
    await page.evaluate((workerHandleKey) => {
      const g = globalThis as unknown as Record<string, { worker?: IRuntimeWorker } | undefined>;
      g[workerHandleKey]?.worker?.terminate?.();
      delete g[workerHandleKey];
    }, handleKey).catch(() => undefined);
  }
};

const assertCleanSubpathSession = (
  server: ISubpathStaticServer,
  diagnostics: IPageDiagnostics,
) => {
  expect(diagnostics.pageErrors, '页面不应出现未捕获 JS 异常').toEqual([]);
  expect(diagnostics.consoleErrors, '控制台不应出现 error 日志').toEqual([]);
  expect(diagnostics.requestFailures, '不应出现网络层加载失败').toEqual([]);
  expect(diagnostics.httpErrors, '不应出现 >=400 的 HTTP 响应').toEqual([]);
  expect(diagnostics.unexpectedExternalRequests, '不应发起非预期的第三方外网请求').toEqual([]);

  const malformedBackendPaths = diagnostics.backendPaths.filter(apiPath => apiPath.includes('//'));
  expect(malformedBackendPaths, '后端 API 请求路径不应出现连续双斜杠 //').toEqual([]);

  if (server.mountPrefix) {
    const pollutedBackendPaths = diagnostics.backendPaths.filter(
      apiPath => apiPath === server.mountPrefix || apiPath.startsWith(`${server.mountPrefix}/`),
    );
    expect(pollutedBackendPaths, '后端 API 请求路径不应混入前端子路径挂载前缀').toEqual([]);
  }

  const escaped = server.requests.filter(req => req.escaped);
  expect(escaped, '不应出现逃逸出子路径挂载前缀的静态资源请求').toEqual([]);

  const doubleSlash = server.requests.filter(req => req.hasDoubleSlash);
  expect(doubleSlash, '静态资源路径不应出现连续双斜杠 //').toEqual([]);

  const failedStatic = server.requests.filter(req => req.status >= 400);
  expect(failedStatic, '静态服务不应返回 4xx/5xx 响应').toEqual([]);
};

describe('生产构建产物（dist/）子路径部署端到端基线', () => {
  let browser: Browser;

  beforeAll(async () => {
    const distIndexPath = path.join(DIST_DIR, 'index.html');
    if (!fs.existsSync(distIndexPath)) {
      throw new Error(`未找到 ${distIndexPath}，请先执行 pnpm build-only 生成生产构建产物`);
    }

    const executablePath = resolveBrowserExecutable();
    browser = await chromium.launch({
      headless: true,
      ...(executablePath ? { executablePath } : {}),
    });
  });

  afterAll(async () => {
    if (browser) {
      await browser.close();
    }
  });

  for (const item of SUBPATH_MATRIX) {
    it(`[${item.label}] 首屏挂载、静态资源、深层路由刷新与 Monaco Worker 均正常`, async () => {
      const server = await startSubpathStaticServer({
        distDir: DIST_DIR,
        dashboardUrl: MOCK_BACKEND_URL,
        subpath: item.subpath,
      });

      try {
        const { context, page, diagnostics } = await setupInstrumentedContext(browser, server);
        try {
          // 1. 打开部署根入口并等待顶栏和首屏网关内容就绪（顶栏与工具箱文案与 src/locales/{cn,en}.json 保持同步）：
          //    当 subpath 本身无尾斜杠（如 /apigw）时，直接访问裸路径 /apigw 以验证无 301 重定向反代下的资源解析
          const entryUrl = item.expectedPrefix && !item.subpath.endsWith('/')
            ? `${server.origin}${item.expectedPrefix}`
            : server.baseUrl;
          await page.goto(entryUrl, { waitUntil: 'networkidle' });
          await page.getByText('我的网关', { exact: true }).first().waitFor({ state: 'visible' });
          await page.getByText('Demo Gateway').first().waitFor({ state: 'visible' });

          // 校验运行时全局变量准确注入
          const runtimeVars = await page.evaluate(() => {
            const g = globalThis as unknown as IRuntimeGlobals;
            return {
              dashboardUrl: g.BK_DASHBOARD_URL,
              sitePath: g.BK_SITE_PATH,
              staticUrl: g.BK_STATIC_URL,
            };
          });
          expect(runtimeVars.dashboardUrl).toBe(MOCK_BACKEND_URL);
          expect(runtimeVars.sitePath).toBe(item.subpath);
          expect(runtimeVars.staticUrl).toBe(item.subpath);

          // 等待空闲异步加载的 iconcool SVG 雪碧图与图标字体就绪
          await page.waitForFunction(
            () => Boolean((globalThis as unknown as IRuntimeGlobals).document?.querySelector('svg[data-name="apigateway"]')),
            null,
            { timeout: 10_000 },
          );
          await page.evaluate(async () => {
            await (globalThis as unknown as IRuntimeGlobals).document?.fonts?.ready;
          });

          // 校验关键静态资产均经目标子路径前缀成功加载
          const servedFiles = server.requests
            .filter(req => req.status === 200 && req.servedFile)
            .map(req => req.servedFile as string);

          expect(servedFiles).toContain('index.html');
          expect(servedFiles).toContain('favicon.png');
          expect(servedFiles.some(file => file.endsWith('.js'))).toBe(true);
          expect(servedFiles.some(file => file.endsWith('.css'))).toBe(true);
          expect(servedFiles.some(file => /\.(woff2?|ttf)$/i.test(file))).toBe(true);
          expect(servedFiles.some(file => /iconcool.*\.js$/i.test(file))).toBe(true);

          // 校验所有业务接口请求严格发往注入的 BK_DASHBOARD_URL
          expect(diagnostics.backendPaths).toContain('/accounts/userinfo/');
          expect(diagnostics.backendPaths).toContain('/settings/env-vars/');
          expect(diagnostics.backendPaths).toContain('/settings/feature-flags/');
          expect(diagnostics.backendPaths).toContain('/gateways/');

          // 2. SPA 导航到异步路由「平台工具 -> 工具箱」并在深层路由直接刷新
          await page.getByText('平台工具', { exact: true }).first().click();
          await page.waitForURL(url => url.pathname === `${item.expectedPrefix}/platform-tools/toolbox`);
          await page.getByText('JWT 解析').first().waitFor({ state: 'visible' });

          await page.reload({ waitUntil: 'networkidle' });
          await page.getByText('JWT 解析').first().waitFor({ state: 'visible' });
          expect(new URL(page.url()).pathname).toBe(`${item.expectedPrefix}/platform-tools/toolbox`);

          // 3. 直达三级网关路由（含角色守卫 + Monaco Editor + Web Worker）并再次刷新验证
          const importUrl = `${server.origin}${item.expectedPrefix}/1/resource/import`;
          await page.goto(importUrl, { waitUntil: 'networkidle' });
          await page.locator('.monaco-editor').first().waitFor({
            state: 'visible',
            timeout: 15_000,
          });

          await page.reload({ waitUntil: 'networkidle' });
          await page.locator('.monaco-editor').first().waitFor({
            state: 'visible',
            timeout: 15_000,
          });
          expect(new URL(page.url()).pathname).toBe(`${item.expectedPrefix}/1/resource/import`);

          // 通过页面真实注册的 MonacoEnvironment.getWorker 拉起 editor / json Worker，验证 Worker 脚本在子路径下可加载且完成协议握手
          const expectedPrefixUrl = `${server.origin}${item.expectedPrefix}/`;
          for (const workerLabel of ['editor', 'json']) {
            await verifyMonacoWorkerInSubpath(page, workerLabel, expectedPrefixUrl);
          }

          // 校验 Monaco 异步 chunk（对应 vite.config.ts codeSplitting.groups 中的 vendor-monaco）与 Worker 脚本在子路径下正常加载
          const allServedFiles = server.requests
            .filter(req => req.status === 200 && req.servedFile)
            .map(req => req.servedFile as string);
          expect(allServedFiles.some(file => /vendor-monaco.*\.js$/i.test(file))).toBe(true);
          expect(allServedFiles.some(file => /editor\.worker.*\.js$/i.test(file))).toBe(true);
          expect(allServedFiles.some(file => /json\.worker.*\.js$/i.test(file))).toBe(true);
          expect(diagnostics.workerUrls.length, '应捕获到 Monaco Web Worker 实例').toBeGreaterThan(0);
          expect(
            diagnostics.workerUrls.every(url => url.startsWith(expectedPrefixUrl)),
            '所有 Monaco Web Worker 均应从目标子路径加载',
          ).toBe(true);

          assertCleanSubpathSession(server, diagnostics);
        }
        finally {
          await context.close();
        }
      }
      finally {
        await server.close();
      }
    });
  }

  it('在子路径 /apigw/ 下按 blueking_language Cookie 精准加载对应语言词条并正确渲染', async () => {
    const server = await startSubpathStaticServer({
      distDir: DIST_DIR,
      dashboardUrl: MOCK_BACKEND_URL,
      subpath: '/apigw/',
    });

    try {
      // 中文默认态
      const zhSession = await setupInstrumentedContext(browser, server, 'zh-cn');
      try {
        await zhSession.page.goto(server.baseUrl, { waitUntil: 'networkidle' });
        await zhSession.page.getByText('我的网关', { exact: true }).first().waitFor({ state: 'visible' });
        await zhSession.page.getByText('平台工具', { exact: true }).first().waitFor({ state: 'visible' });

        // 校验实际网络请求仅下载中文词条 chunk（对应 src/locales/cn.json 的动态分包），不请求英文词条 chunk
        const zhServedFiles = server.requests
          .filter(req => req.status === 200 && req.servedFile)
          .map(req => req.servedFile as string);
        expect(zhServedFiles.some(file => /(?:^|\/)cn-[^/]+\.js$/i.test(file))).toBe(true);
        expect(zhServedFiles.some(file => /(?:^|\/)en-[^/]+\.js$/i.test(file))).toBe(false);

        // 若页面注入了 modulepreload，所有链接均须位于 /apigw/ 前缀内且不得预加载对立语言包
        const zhPreloads = await readModulePreloadUrls(zhSession.page);
        const zhParsed = zhPreloads.map(href => new URL(href, zhSession.page.url()));
        expect(zhParsed.every(u => u.origin === server.origin && u.pathname.startsWith('/apigw/'))).toBe(true);
        expect(zhParsed.some(u => /\/en-[^/]+\.js$/i.test(u.pathname))).toBe(false);

        assertCleanSubpathSession(server, zhSession.diagnostics);
      }
      finally {
        await zhSession.context.close();
      }

      server.clearRequests();

      // 英文态（含大小写与区域后缀变体 en-US）
      const enSession = await setupInstrumentedContext(browser, server, 'en-US');
      try {
        await enSession.page.goto(server.baseUrl, { waitUntil: 'networkidle' });
        await enSession.page.getByText('My Gateway', { exact: true }).first().waitFor({ state: 'visible' });
        await enSession.page.getByText('Platform Tools', { exact: true }).first().waitFor({ state: 'visible' });

        const enServedFiles = server.requests
          .filter(req => req.status === 200 && req.servedFile)
          .map(req => req.servedFile as string);
        expect(enServedFiles.some(file => /(?:^|\/)en-[^/]+\.js$/i.test(file))).toBe(true);
        expect(enServedFiles.some(file => /(?:^|\/)cn-[^/]+\.js$/i.test(file))).toBe(false);

        const enPreloads = await readModulePreloadUrls(enSession.page);
        const enParsed = enPreloads.map(href => new URL(href, enSession.page.url()));
        expect(enParsed.every(u => u.origin === server.origin && u.pathname.startsWith('/apigw/'))).toBe(true);
        expect(enParsed.some(u => /\/cn-[^/]+\.js$/i.test(u.pathname))).toBe(false);

        assertCleanSubpathSession(server, enSession.diagnostics);
      }
      finally {
        await enSession.context.close();
      }
    }
    finally {
      await server.close();
    }
  });

  it('输出当前构建产物的首屏加载链路观测基线（便于 HTML 架构改造前后对比）', async () => {
    const server = await startSubpathStaticServer({
      distDir: DIST_DIR,
      dashboardUrl: MOCK_BACKEND_URL,
      subpath: '/apigw/',
    });

    try {
      const { context, page, diagnostics } = await setupInstrumentedContext(browser, server);
      try {
        await page.goto(server.baseUrl, { waitUntil: 'networkidle' });
        await page.getByText('我的网关', { exact: true }).first().waitFor({ state: 'visible' });

        // 属性顺序无关匹配：兼容 type="module" 与 src="..." 任意排列顺序（如 default.html 中 src 在前）
        const hasStaticEntryScript = /<script\b(?=[^>]*\btype=["']module["'])(?=[^>]*\bsrc=)[^>]*>/i.test(
          server.renderedIndexHtml,
        );
        const hasStaticStylesheet = /<link\b(?=[^>]*\brel=["']stylesheet["'])(?=[^>]*\bhref=)[^>]*>/i.test(
          server.renderedIndexHtml,
        );
        const fetchedRuntimeManifest = server.requests.some(
          req => req.servedFile === '.vite/manifest.json',
        );
        const initialAssetCount = server.requests.filter(
          req => req.status === 200 && req.servedFile && req.servedFile !== 'index.html',
        ).length;

        console.info(
          `[subpath-baseline] subpath=/apigw/ staticScript=${hasStaticEntryScript} `
          + `staticCss=${hasStaticStylesheet} runtimeManifestFetch=${fetchedRuntimeManifest} `
          + `initialAssetRequests=${initialAssetCount}`,
        );

        expect(initialAssetCount).toBeGreaterThan(0);
        assertCleanSubpathSession(server, diagnostics);
      }
      finally {
        await context.close();
      }
    }
    finally {
      await server.close();
    }
  });
});
