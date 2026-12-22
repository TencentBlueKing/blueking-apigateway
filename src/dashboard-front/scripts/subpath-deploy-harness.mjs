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
import http from 'node:http';
import path from 'node:path';

const MIME_TYPES = {
  '.css': 'text/css; charset=utf-8',
  '.eot': 'application/vnd.ms-fontobject',
  '.gif': 'image/gif',
  '.html': 'text/html; charset=utf-8',
  '.ico': 'image/x-icon',
  '.jpeg': 'image/jpeg',
  '.jpg': 'image/jpeg',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.map': 'application/json; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.ttf': 'font/ttf',
  '.txt': 'text/plain; charset=utf-8',
  '.wasm': 'application/wasm',
  '.webp': 'image/webp',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.xml': 'application/xml; charset=utf-8',
};

// 静态资源后缀集合：找不到文件时直接返回 404，避免误回退 index.html 掩盖缺失资源或触发 MIME 误判
const STATIC_ASSET_EXTENSIONS = new Set(Object.keys(MIME_TYPES).filter(ext => ext !== '.html'));

/**
 * 将部署子路径规范化为反向代理挂载前缀：
 * - "/" -> ""
 * - "/apigw/" 或 "/apigw" -> "/apigw"
 * - "/bk/apigw/" -> "/bk/apigw"
 */
export function normalizeMountPrefix(subpath) {
  if (typeof subpath !== 'string') {
    throw new Error('subpath 必须为字符串');
  }
  const trimmed = subpath.trim();
  if (!trimmed || trimmed === '/') {
    return '';
  }
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(trimmed)) {
    throw new Error(`subpath 不能包含协议前缀: ${subpath}`);
  }
  if (trimmed.includes('..') || trimmed.includes('//')) {
    throw new Error(`subpath 包含非法路径片段: ${subpath}`);
  }
  const withLeadingSlash = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
  return withLeadingSlash.replace(/\/+$/, '');
}

/**
 * 解析 bin/entrypoint.sh 中对 /var/www/index.html 执行 sed 替换的占位符清单，
 * 用于在单测中守护脚本替换逻辑与真实容器启动脚本保持同步。
 */
export function parseEntrypointPlaceholders(entrypointScript) {
  const placeholders = [];
  const pattern = /sed\s+-i\s+"s#([^#]+)#([^#]*)#g"\s+\/var\/www\/index\.html/g;
  for (const match of entrypointScript.matchAll(pattern)) {
    placeholders.push({
      placeholder: match[1],
      replacementExpr: match[2],
    });
  }
  return placeholders;
}

/**
 * 按 bin/entrypoint.sh 相同的变量契约，将构建产物 index.html 中的占位符替换为部署态配置：
 * - 使用函数替换避免 String.prototype.replaceAll 将替换值中的 "$&" / "$$" 解释为特殊模式；
 * - 刻意保留调用方传入的原始 subpath（不做 normalizeMountPrefix 规范化），
 *   以与容器启动脚本直接替换 $BK_DASHBOARD_SUBPATH 的真实行为保持一致。
 */
export function renderDeployedIndexHtml(rawHtml, { dashboardUrl, subpath }) {
  return rawHtml
    .replaceAll('_BK_DASHBOARD_URL_', () => dashboardUrl)
    .replaceAll('_BK_SITE_PATH_', () => subpath)
    .replaceAll('_BK_STATIC_URL_', () => subpath);
}

/**
 * 启动模拟 Nginx + 反向代理子路径挂载的本地静态服务：
 * - 仅允许在目标子路径前缀下提供 dist 静态文件与 SPA index.html 回退；
 * - 任何逃逸到挂载前缀之外的请求（如部署在 /apigw/ 却请求 /assets/...）直接返回 404 并标记 escaped；
 * - 对无尾斜杠入口（如 GET /apigw）直接按 200 返回 index.html（不自动 301 补尾斜杠），
 *   以验证在无重定向反代场景下静态资源路径仍不会逃逸；
 * - 缺失的静态资产直接返回 404（较默认 Nginx 规则更严格，尽早暴露缺失资产），
 *   响应统一携带 X-Content-Type-Options: nosniff，非静态文件路由按 try_files 语义回退到渲染后的 index.html。
 */
export async function startSubpathStaticServer({
  distDir,
  dashboardUrl,
  subpath,
  host = '127.0.0.1',
}) {
  const resolvedDistDir = path.resolve(distDir);
  const indexHtmlPath = path.join(resolvedDistDir, 'index.html');
  if (!fs.existsSync(indexHtmlPath)) {
    throw new Error(`未找到构建产物入口文件 ${indexHtmlPath}，请先执行 pnpm build-only`);
  }

  const mountPrefix = normalizeMountPrefix(subpath);
  const rawIndexHtml = fs.readFileSync(indexHtmlPath, 'utf8');
  const renderedIndexHtml = renderDeployedIndexHtml(rawIndexHtml, {
    dashboardUrl,
    subpath,
  });

  const requests = [];

  const sendText = (res, method, statusCode, body) => {
    res.writeHead(statusCode, {
      'Content-Type': 'text/plain; charset=utf-8',
      'X-Content-Type-Options': 'nosniff',
    });
    if (method === 'HEAD') {
      res.end();
      return;
    }
    res.end(body);
  };

  const sendHtml = (res, method, statusCode) => {
    res.writeHead(statusCode, {
      'Cache-Control': 'no-store',
      'Content-Type': 'text/html; charset=utf-8',
      'X-Content-Type-Options': 'nosniff',
    });
    if (method === 'HEAD') {
      res.end();
      return;
    }
    res.end(renderedIndexHtml);
  };

  const server = http.createServer((req, res) => {
    const method = req.method || 'GET';
    const rawUrl = req.url || '/';
    const rawPathPart = rawUrl.split('?')[0] || '/';
    const hasDoubleSlash = rawPathPart.includes('//');

    let pathname;
    try {
      pathname = decodeURIComponent(rawPathPart);
    }
    catch {
      requests.push({
        method,
        rawUrl,
        pathname: rawPathPart,
        status: 400,
        escaped: false,
        hasDoubleSlash,
        servedFile: null,
        fallbackToIndex: false,
      });
      sendText(res, method, 400, 'Bad Request');
      return;
    }

    // 校验请求是否位于子路径挂载前缀之内，防止静态资源泄漏到站点根路径
    const withinMountPrefix = mountPrefix === ''
      || pathname === mountPrefix
      || pathname.startsWith(`${mountPrefix}/`);

    if (!withinMountPrefix) {
      requests.push({
        method,
        rawUrl,
        pathname,
        status: 404,
        escaped: true,
        hasDoubleSlash,
        servedFile: null,
        fallbackToIndex: false,
      });
      sendText(res, method, 404, `Escaped subpath mount "${mountPrefix}": ${pathname}`);
      return;
    }

    const innerPath = mountPrefix === ''
      ? pathname
      : (pathname.slice(mountPrefix.length) || '/');

    if (innerPath === '/' || innerPath === '/index.html') {
      requests.push({
        method,
        rawUrl,
        pathname,
        status: 200,
        escaped: false,
        hasDoubleSlash,
        servedFile: 'index.html',
        fallbackToIndex: false,
      });
      sendHtml(res, method, 200);
      return;
    }

    const relativeFilePath = innerPath.replace(/^\/+/, '');
    const candidatePath = path.resolve(resolvedDistDir, relativeFilePath);
    const relativeToDist = path.relative(resolvedDistDir, candidatePath);

    // 拒绝目录穿越请求
    const isPathTraversal = relativeToDist === '..'
      || relativeToDist.startsWith(`..${path.sep}`)
      || path.isAbsolute(relativeToDist);
    if (isPathTraversal) {
      requests.push({
        method,
        rawUrl,
        pathname,
        status: 403,
        escaped: false,
        hasDoubleSlash,
        servedFile: null,
        fallbackToIndex: false,
      });
      sendText(res, method, 403, 'Forbidden');
      return;
    }

    if (fs.existsSync(candidatePath) && fs.statSync(candidatePath).isFile()) {
      const ext = path.extname(candidatePath).toLowerCase();
      const contentType = MIME_TYPES[ext] || 'application/octet-stream';
      const normalizedRel = relativeToDist.replace(/\\/g, '/');
      requests.push({
        method,
        rawUrl,
        pathname,
        status: 200,
        escaped: false,
        hasDoubleSlash,
        servedFile: normalizedRel,
        fallbackToIndex: false,
      });
      res.writeHead(200, {
        'Content-Type': contentType,
        'X-Content-Type-Options': 'nosniff',
      });
      if (method === 'HEAD') {
        res.end();
        return;
      }
      const stream = fs.createReadStream(candidatePath);
      stream.on('error', () => {
        if (!res.headersSent) {
          res.writeHead(500, {
            'Content-Type': 'text/plain; charset=utf-8',
            'X-Content-Type-Options': 'nosniff',
          });
        }
        res.end('Internal Server Error');
      });
      stream.pipe(res);
      return;
    }

    // 缺失的静态资产明确返回 404，非静态文件路由路径按 Nginx try_files 回退到 index.html
    const ext = path.extname(innerPath).toLowerCase();
    if (STATIC_ASSET_EXTENSIONS.has(ext)) {
      requests.push({
        method,
        rawUrl,
        pathname,
        status: 404,
        escaped: false,
        hasDoubleSlash,
        servedFile: null,
        fallbackToIndex: false,
      });
      sendText(res, method, 404, `Static asset not found: ${innerPath}`);
      return;
    }

    requests.push({
      method,
      rawUrl,
      pathname,
      status: 200,
      escaped: false,
      hasDoubleSlash,
      servedFile: 'index.html',
      fallbackToIndex: true,
    });
    sendHtml(res, method, 200);
  });

  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, host, () => {
      server.off('error', reject);
      resolve();
    });
  });

  const address = server.address();
  if (!address || typeof address === 'string') {
    server.close();
    throw new Error('无法获取本地子路径静态服务监听端口');
  }

  const origin = `http://${host}:${address.port}`;
  const baseUrl = `${origin}${mountPrefix}/`;

  return {
    origin,
    port: address.port,
    mountPrefix,
    baseUrl,
    renderedIndexHtml,
    requests,
    clearRequests() {
      requests.length = 0;
    },
    async close() {
      await new Promise((resolve, reject) => {
        server.close((err) => {
          if (err) {
            reject(err);
            return;
          }
          resolve();
        });
        // 主动断开 HTTP/1.1 Keep-Alive 空闲连接，避免 Node 24 下 teardown 等待超时
        server.closeAllConnections?.();
      });
    },
  };
}
