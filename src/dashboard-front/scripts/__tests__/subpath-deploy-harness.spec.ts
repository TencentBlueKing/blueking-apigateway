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
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterEach, describe, expect, it } from 'vitest';
import {
  normalizeMountPrefix,
  parseEntrypointPlaceholders,
  renderDeployedIndexHtml,
  startSubpathStaticServer,
} from '../subpath-deploy-harness.mjs';

const ROOT_DIR = fileURLToPath(new URL('../../', import.meta.url));
const ENTRYPOINT_PATH = path.join(ROOT_DIR, 'bin/entrypoint.sh');

const tempDirs: string[] = [];

const createTempDist = () => {
  const distDir = fs.mkdtempSync(path.join(os.tmpdir(), 'subpath-harness-dist-'));
  tempDirs.push(distDir);
  fs.mkdirSync(path.join(distDir, 'assets'), { recursive: true });
  fs.writeFileSync(
    path.join(distDir, 'index.html'),
    [
      '<!doctype html>',
      '<html>',
      '<body>',
      '<script>',
      'var BK_DASHBOARD_URL = "_BK_DASHBOARD_URL_";',
      'window.BK_SITE_PATH = "_BK_SITE_PATH_";',
      'window.BK_STATIC_URL = "_BK_STATIC_URL_";',
      '</script>',
      '</body>',
      '</html>',
    ].join('\n'),
    'utf8',
  );
  fs.writeFileSync(path.join(distDir, 'assets/app.js'), 'export const ok = true;\n', 'utf8');
  fs.writeFileSync(path.join(distDir, 'favicon.png'), 'PNG', 'utf8');
  return distDir;
};

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop();
    if (dir) {
      fs.rmSync(dir, {
        recursive: true,
        force: true,
      });
    }
  }
});

describe('scripts/subpath-deploy-harness 子路径部署模拟工具', () => {
  it('normalizeMountPrefix 正确规范化根路径、单级及多级子路径并拦截非法路径', () => {
    expect(normalizeMountPrefix('/')).toBe('');
    expect(normalizeMountPrefix('')).toBe('');
    expect(normalizeMountPrefix('/apigw/')).toBe('/apigw');
    expect(normalizeMountPrefix('/apigw')).toBe('/apigw');
    expect(normalizeMountPrefix('apigw/')).toBe('/apigw');
    expect(normalizeMountPrefix('/bk/apigw/')).toBe('/bk/apigw');

    expect(() => normalizeMountPrefix('https://example.com/apigw')).toThrow('协议前缀');
    expect(() => normalizeMountPrefix('/apigw/../secret')).toThrow('非法路径片段');
    expect(() => normalizeMountPrefix('//apigw')).toThrow('非法路径片段');
  });

  it('renderDeployedIndexHtml 占位符替换契约与真实 bin/entrypoint.sh 保持一致', () => {
    const entrypointScript = fs.readFileSync(ENTRYPOINT_PATH, 'utf8');
    const parsed = parseEntrypointPlaceholders(entrypointScript);

    expect(parsed).toEqual([
      {
        placeholder: '_BK_DASHBOARD_URL_',
        replacementExpr: '$BK_DASHBOARD_URL',
      },
      {
        placeholder: '_BK_SITE_PATH_',
        replacementExpr: '$BK_DASHBOARD_SUBPATH',
      },
      {
        placeholder: '_BK_STATIC_URL_',
        replacementExpr: '$BK_DASHBOARD_SUBPATH',
      },
    ]);

    const rendered = renderDeployedIndexHtml(
      'u="_BK_DASHBOARD_URL_";p="_BK_SITE_PATH_";s="_BK_STATIC_URL_";',
      {
        dashboardUrl: 'https://mock-backend.invalid/api?k=$&$$',
        subpath: '/apigw/',
      },
    );
    expect(rendered).toBe(
      'u="https://mock-backend.invalid/api?k=$&$$";p="/apigw/";s="/apigw/";',
    );
  });

  it('缺少 dist/index.html 时启动本地静态服立即抛出明确提示', async () => {
    const emptyDir = fs.mkdtempSync(path.join(os.tmpdir(), 'subpath-harness-empty-'));
    tempDirs.push(emptyDir);

    await expect(startSubpathStaticServer({
      distDir: emptyDir,
      dashboardUrl: 'https://mock-backend.invalid/api',
      subpath: '/apigw/',
    })).rejects.toThrow('pnpm build-only');
  });

  it('本地子路径静态服正确处理静态资源、SPA 回退、逃逸路径 404 与缺失资产 404', async () => {
    const distDir = createTempDist();
    const server = await startSubpathStaticServer({
      distDir,
      dashboardUrl: 'https://mock-backend.invalid/api',
      subpath: '/apigw/',
    });

    try {
      expect(server.mountPrefix).toBe('/apigw');
      expect(server.baseUrl).toBe(`${server.origin}/apigw/`);

      // 1. 挂载根路径（含带尾斜杠与无尾斜杠）返回已替换占位符的 HTML，并附带 nosniff 响应头
      const rootRes = await fetch(`${server.origin}/apigw/`);
      expect(rootRes.status).toBe(200);
      expect(rootRes.headers.get('content-type')).toContain('text/html');
      expect(rootRes.headers.get('x-content-type-options')).toBe('nosniff');
      const rootHtml = await rootRes.text();
      expect(rootHtml).toContain('https://mock-backend.invalid/api');
      expect(rootHtml).toContain('window.BK_SITE_PATH = "/apigw/"');
      expect(rootHtml).not.toContain('_BK_STATIC_URL_');

      const bareMountRes = await fetch(`${server.origin}/apigw`);
      expect(bareMountRes.status).toBe(200);
      expect(bareMountRes.headers.get('content-type')).toContain('text/html');
      expect(await bareMountRes.text()).toContain('window.BK_SITE_PATH = "/apigw/"');

      // 2. 子路径下真实静态文件正常返回且带正确 MIME，HEAD 请求不返回响应体
      const jsRes = await fetch(`${server.origin}/apigw/assets/app.js`);
      expect(jsRes.status).toBe(200);
      expect(jsRes.headers.get('content-type')).toContain('text/javascript');
      expect(jsRes.headers.get('x-content-type-options')).toBe('nosniff');
      expect(await jsRes.text()).toContain('export const ok = true;');

      const headJsRes = await fetch(`${server.origin}/apigw/assets/app.js`, { method: 'HEAD' });
      expect(headJsRes.status).toBe(200);
      expect(headJsRes.headers.get('content-type')).toContain('text/javascript');
      expect(await headJsRes.text()).toBe('');

      // 3. 子路径下 SPA 深层路由回退到 index.html
      const spaRes = await fetch(`${server.origin}/apigw/1/resource/import`);
      expect(spaRes.status).toBe(200);
      expect(await spaRes.text()).toContain('window.BK_SITE_PATH = "/apigw/"');

      // 4. 子路径下缺失静态资源直接返回 404，不误回退 HTML
      const missingJsRes = await fetch(`${server.origin}/apigw/assets/missing.js`);
      expect(missingJsRes.status).toBe(404);

      // 5. 畸形 URL 百分号编码返回 400
      const malformedRes = await fetch(`${server.origin}/apigw/%E0%A4%A`);
      expect(malformedRes.status).toBe(400);

      // 6. 编码后的目录穿越请求返回 403
      const traversalRes = await fetch(`${server.origin}/apigw/..%2Fsecret.txt`);
      expect(traversalRes.status).toBe(403);

      // 7. 逃逸到根路径的请求直接返回 404 并记录 escaped = true
      const escapedRes = await fetch(`${server.origin}/assets/app.js`);
      expect(escapedRes.status).toBe(404);

      const escapedRecords = server.requests.filter(item => item.escaped);
      expect(escapedRecords).toHaveLength(1);
      expect(escapedRecords[0].pathname).toBe('/assets/app.js');

      const fallbackRecords = server.requests.filter(item => item.fallbackToIndex);
      expect(fallbackRecords).toHaveLength(1);
      expect(fallbackRecords[0].pathname).toBe('/apigw/1/resource/import');
    }
    finally {
      await server.close();
    }
  });
});
