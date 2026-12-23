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

/** 允许在新窗口打开的协议白名单，阻断 javascript:、data: 等危险协议 */
const SAFE_EXTERNAL_PROTOCOLS = new Set(['http:', 'https:']);

/** Cursor 一键安装深链允许的协议与 host，避免任意 cursor 深链被执行 */
const CURSOR_DEEP_LINK_PROTOCOL = 'cursor:';
const CURSOR_DEEP_LINK_HOST = 'anysphere.cursor-deeplink';
const CURSOR_DEEP_LINK_PATH = '/mcp/install';

/**
 * 判断 url 是否可安全地在新窗口打开：仅允许 http/https 协议。
 * 相对路径（如站内路由 href）也视为安全，交由浏览器按当前 origin 解析。
 */
export const isSafeExternalUrl = (url?: string): boolean => {
  if (!url) return false;
  try {
    const parsed = new URL(url, window.location.origin);
    return SAFE_EXTERNAL_PROTOCOLS.has(parsed.protocol);
  }
  catch {
    return false;
  }
};

/**
 * 判断 url 是否为受信任的 Cursor 一键安装深链。
 * 仅放行 cursor://anysphere.cursor-deeplink/mcp/install 固定入口，其余深链一律拒绝。
 */
export const isSafeDeepLinkUrl = (url?: string): boolean => {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === CURSOR_DEEP_LINK_PROTOCOL
      && parsed.hostname === CURSOR_DEEP_LINK_HOST
      && parsed.pathname === CURSOR_DEEP_LINK_PATH;
  }
  catch {
    return false;
  }
};

/**
 * 安全地在新窗口打开外链：
 * - 校验协议仅允许 http/https，避免 javascript: 等危险协议
 * - 强制 noopener,noreferrer，防止新窗口通过 window.opener 反向控制当前页
 */
export const openExternalLink = (url?: string, target = '_blank'): Window | null => {
  if (!isSafeExternalUrl(url)) return null;
  return window.open(url, target, 'noopener,noreferrer');
};

/**
 * 触发客户端深链（如 Cursor 一键安装）：
 * - 仅允许受信任的 Cursor 安装深链，非法或不支持的地址直接忽略
 * - 通过临时 <a> 点击触发，避免 window.open 在自定义协议下留下空白标签页
 * @returns 是否已触发跳转
 */
export const openDeepLink = (url?: string): boolean => {
  if (!isSafeDeepLinkUrl(url)) return false;
  const anchor = document.createElement('a');
  anchor.href = url as string;
  anchor.rel = 'noopener noreferrer';
  anchor.style.display = 'none';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  return true;
};
