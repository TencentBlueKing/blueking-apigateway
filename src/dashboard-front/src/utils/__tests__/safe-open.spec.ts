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
import { isSafeExternalUrl, openExternalLink } from '@/utils/safe-open';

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
});
