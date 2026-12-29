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

import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  isSafeDeepLinkUrl,
  isSafeExternalUrl,
  openDeepLink,
  openExternalLink,
} from '@/utils/safe-open';

const CURSOR_INSTALL_URL = 'cursor://anysphere.cursor-deeplink/mcp/install?name=demo&config=Zm9v';

describe('safe-open', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('isSafeExternalUrl 仅放行 http/https 协议', () => {
    expect(isSafeExternalUrl('https://example.com/doc')).toBe(true);
    expect(isSafeExternalUrl('http://example.com/doc')).toBe(true);
    // 站内相对路径视为安全
    expect(isSafeExternalUrl('/gateway/create')).toBe(true);
    expect(isSafeExternalUrl('javascript:alert(1)')).toBe(false);
    expect(isSafeExternalUrl('data:text/html,<script>alert(1)</script>')).toBe(false);
    expect(isSafeExternalUrl('vbscript:msgbox(1)')).toBe(false);
    expect(isSafeExternalUrl(CURSOR_INSTALL_URL)).toBe(false);
    expect(isSafeExternalUrl('wxwork://message?uin=00000')).toBe(false);
    expect(isSafeExternalUrl('')).toBe(false);
  });

  it('isSafeExternalUrl 对畸形 URL 返回 false 而非抛异常', () => {
    expect(isSafeExternalUrl('https://')).toBe(false);
    expect(isSafeExternalUrl('http://[::1')).toBe(false);
    expect(isSafeExternalUrl('http://a b')).toBe(false);
    expect(isSafeExternalUrl('http://')).toBe(false);
  });

  it('openExternalLink 对危险协议不调用 window.open', () => {
    const openSpy = vi.spyOn(window, 'open').mockReturnValue(null);
    openExternalLink('javascript:alert(1)');
    expect(openSpy).not.toHaveBeenCalled();
  });

  it('openExternalLink 对畸形 URL 不调用 window.open', () => {
    const openSpy = vi.spyOn(window, 'open').mockReturnValue(null);
    openExternalLink('http://a b');
    expect(openSpy).not.toHaveBeenCalled();
  });

  it('openExternalLink 对安全协议强制 noopener,noreferrer', () => {
    const openSpy = vi.spyOn(window, 'open').mockReturnValue(null);
    openExternalLink('https://example.com/doc');
    expect(openSpy).toHaveBeenCalledWith('https://example.com/doc', '_blank', 'noopener,noreferrer');
  });

  it('isSafeDeepLinkUrl 仅放行 Cursor 安装深链，拒绝其他协议与伪造深链', () => {
    expect(isSafeDeepLinkUrl(CURSOR_INSTALL_URL)).toBe(true);
    expect(isSafeDeepLinkUrl('cursor://anysphere.cursor-deeplink/mcp/install')).toBe(true);
    // 协议、host、路径任一不匹配均应拒绝
    expect(isSafeDeepLinkUrl('cursor://evil.example.com/mcp/install')).toBe(false);
    expect(isSafeDeepLinkUrl('cursor://anysphere.cursor-deeplink/other')).toBe(false);
    expect(isSafeDeepLinkUrl('cursor://anysphere.cursor-deeplink/mcp/install/../../other')).toBe(false);
    expect(isSafeDeepLinkUrl('wxwork://message?uin=00000')).toBe(false);
    expect(isSafeDeepLinkUrl('https://example.com/doc')).toBe(false);
    expect(isSafeDeepLinkUrl('javascript:alert(1)')).toBe(false);
    expect(isSafeDeepLinkUrl('/mcp/install')).toBe(false);
    expect(isSafeDeepLinkUrl('cursor://')).toBe(false);
    expect(isSafeDeepLinkUrl('')).toBe(false);
  });

  it('openDeepLink 对合法 Cursor 深链通过临时 a 标签触发，不调用 window.open', () => {
    const openSpy = vi.spyOn(window, 'open').mockReturnValue(null);
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {
      // 阻止 jsdom 触发真实导航
    });

    expect(openDeepLink(CURSOR_INSTALL_URL)).toBe(true);
    expect(openSpy).not.toHaveBeenCalled();
    expect(clickSpy).toHaveBeenCalledTimes(1);
    const anchor = clickSpy.mock.contexts[0] as HTMLAnchorElement;
    expect(anchor.href).toBe(CURSOR_INSTALL_URL);
    expect(anchor.rel).toBe('noopener noreferrer');
    expect(document.body.contains(anchor)).toBe(false);
  });

  it('openDeepLink 对非法或不受信任的深链不触发跳转', () => {
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {
      // 阻止 jsdom 触发真实导航
    });

    expect(openDeepLink('cursor://evil.example.com/mcp/install')).toBe(false);
    expect(openDeepLink('cursor://anysphere.cursor-deeplink/other')).toBe(false);
    expect(openDeepLink('javascript:alert(1)')).toBe(false);
    expect(openDeepLink('https://example.com/doc')).toBe(false);
    expect(openDeepLink('')).toBe(false);
    expect(clickSpy).not.toHaveBeenCalled();
  });
});
