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

// @vitest-environment node
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import { describe, expect, it, vi } from 'vitest';

const ROOT_DIR = fileURLToPath(new URL('../../', import.meta.url));
const PROD_HTML_PATH = path.join(ROOT_DIR, 'index.prod.html');

interface IMockElement {
  tag: string
  rel?: string
  href?: string
  src?: string
  type?: string
  onerror?: () => void
}

const extractLoaderScript = (html: string): string => {
  const matches = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
  const loaderMatch = matches.find(item => item[1].includes('getPreferredLocaleManifestKey'));
  if (!loaderMatch) {
    throw new Error('Failed to locate loader script in index.prod.html');
  }
  return loaderMatch[1];
};

const runProdLoader = async (cookie: string, manifest: Record<string, unknown>) => {
  const html = fs.readFileSync(PROD_HTML_PATH, 'utf8');
  const script = extractLoaderScript(html);

  const headChildren: IMockElement[] = [];
  const bodyChildren: IMockElement[] = [];
  const warnSpy = vi.fn();

  const contextWindow = {
    BK_STATIC_URL: '/static/',
  };

  const sandbox = {
    window: contextWindow,
    console: { warn: warnSpy },
    document: {
      cookie,
      createElement: (tag: string): IMockElement => ({ tag }),
      head: {
        appendChild: (el: IMockElement) => {
          headChildren.push(el);
          return el;
        },
      },
      body: {
        appendChild: (el: IMockElement) => {
          bodyChildren.push(el);
          return el;
        },
      },
    },
    fetch: vi.fn().mockResolvedValue({
      json: vi.fn().mockResolvedValue(manifest),
    }),
  };

  vm.runInNewContext(script, sandbox);
  // 刷新完整微任务队列，等待 fetch().then(res => res.json()).then(...) 链路执行完毕
  await new Promise<void>(resolve => setImmediate(resolve));

  return {
    headChildren,
    bodyChildren,
    warnSpy,
  };
};

describe('index.prod.html 入口资源与词条预加载契约', () => {
  it('预加载词条 manifest key 与仓库内真实词条文件路径一致', () => {
    const html = fs.readFileSync(PROD_HTML_PATH, 'utf8');
    expect(html).toContain('"src/locales/en.json"');
    expect(html).toContain('"src/locales/cn.json"');
    expect(fs.existsSync(path.join(ROOT_DIR, 'src/locales/en.json'))).toBe(true);
    expect(fs.existsSync(path.join(ROOT_DIR, 'src/locales/cn.json'))).toBe(true);
  });

  it('多入口场景下 modulepreload 与 CSS 均去重，不重复注入且具备 onerror 告警日志', async () => {
    const manifest = {
      'src/main.ts': {
        file: 'assets/main.js',
        isEntry: true,
        imports: ['_vendor-vue.js', '_vendor-bkui.js'],
        css: ['assets/main.css'],
      },
      'src/default.ts': {
        file: 'assets/default.js',
        isEntry: true,
        imports: ['_vendor-vue.js'],
        css: ['assets/main.css', 'assets/default.css'],
      },
      '_vendor-vue.js': {
        file: 'assets/vendor-vue.js',
        css: ['assets/vendor.css'],
      },
      '_vendor-bkui.js': {
        file: 'assets/vendor-bkui.js',
      },
      'src/locales/cn.json': {
        file: 'assets/cn.js',
      },
      'src/locales/en.json': {
        file: 'assets/en.js',
      },
    };

    const { headChildren, bodyChildren, warnSpy } = await runProdLoader('blueking_language=zh-cn', manifest);

    const preloadLinks = headChildren.filter(el => el.rel === 'modulepreload');
    const stylesheetLinks = headChildren.filter(el => el.rel === 'stylesheet');

    expect(preloadLinks.map(el => el.href)).toEqual([
      '/static/assets/vendor-vue.js',
      '/static/assets/vendor-bkui.js',
      '/static/assets/cn.js',
    ]);
    // 依赖 CSS 先于入口 CSS 注入且不重复
    expect(stylesheetLinks.map(el => el.href)).toEqual([
      '/static/assets/vendor.css',
      '/static/assets/main.css',
      '/static/assets/default.css',
    ]);
    expect(bodyChildren.map(el => el.src)).toEqual([
      '/static/assets/main.js',
      '/static/assets/default.js',
    ]);

    // 校验 preload 失败时触发 onerror 告警而不抛异常
    expect(typeof preloadLinks[0].onerror).toBe('function');
    preloadLinks[0].onerror?.();
    expect(warnSpy).toHaveBeenCalledWith(
      '[preload] Failed to preload module:',
      '/static/assets/vendor-vue.js',
    );
  });

  it('根据 blueking_language Cookie 变体（含大小写、区域后缀与首尾空白）选择对应词条预加载', async () => {
    const manifest = {
      'src/main.ts': {
        file: 'assets/main.js',
        isEntry: true,
        imports: [],
      },
      'src/locales/cn.json': { file: 'assets/cn.js' },
      'src/locales/en.json': { file: 'assets/en.js' },
    };

    const enCookies = [
      'blueking_language=en',
      'blueking_language=EN',
      'blueking_language=en-US',
      'foo=1; blueking_language=%20en-GB%20; bar=2',
    ];
    for (const cookie of enCookies) {
      const { headChildren } = await runProdLoader(cookie, manifest);
      const preloads = headChildren.filter(el => el.rel === 'modulepreload').map(el => el.href);
      expect(preloads).toEqual(['/static/assets/en.js']);
    }

    const cnCookies = [
      '',
      'blueking_language=zh-cn',
      'blueking_language=%E0%A4%A',
    ];
    for (const cookie of cnCookies) {
      const { headChildren } = await runProdLoader(cookie, manifest);
      const preloads = headChildren.filter(el => el.rel === 'modulepreload').map(el => el.href);
      expect(preloads).toEqual(['/static/assets/cn.js']);
    }
  });
});
