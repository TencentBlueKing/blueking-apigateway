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

import { describe, expect, it, vi } from 'vitest';
import {
  loadLocaleMessages,
  normalizeLocale,
} from '../index';

describe('src/locales 语言归一化与按需加载兜底', () => {
  it('normalizeLocale 正确归一化蓝鲸语言 Cookie 各种变体', () => {
    expect(normalizeLocale(undefined)).toBe('zh-cn');
    expect(normalizeLocale('')).toBe('zh-cn');
    expect(normalizeLocale('zh-cn')).toBe('zh-cn');
    expect(normalizeLocale('zh-CN')).toBe('zh-cn');
    expect(normalizeLocale('en')).toBe('en');
    expect(normalizeLocale('EN')).toBe('en');
    expect(normalizeLocale('en-US')).toBe('en');
    expect(normalizeLocale('  en-GB  ')).toBe('en');
  });

  it('loadLocaleMessages 支持瞬时失败单次重试，连续失败时记录日志并安全回退空字典不中断启动', async () => {
    const okLoader = vi.fn().mockResolvedValue({ 确定: 'OK' });
    await expect(loadLocaleMessages('en', okLoader)).resolves.toEqual({ 确定: 'OK' });
    expect(okLoader).toHaveBeenCalledTimes(1);

    // 首次失败、重试成功
    const transientLoader = vi.fn()
      .mockRejectedValueOnce(new Error('network blip'))
      .mockResolvedValueOnce({ 取消: 'Cancel' });
    await expect(loadLocaleMessages('en', transientLoader)).resolves.toEqual({ 取消: 'Cancel' });
    expect(transientLoader).toHaveBeenCalledTimes(2);

    // 重试仍失败时回退 {} 并输出错误日志，避免模块顶层 await 抛错导致整站白屏
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const brokenLoader = vi.fn().mockRejectedValue(new Error('chunk 404'));
    await expect(loadLocaleMessages('zh-cn', brokenLoader)).resolves.toEqual({});
    expect(brokenLoader).toHaveBeenCalledTimes(2);
    expect(errorSpy).toHaveBeenCalledTimes(1);
    errorSpy.mockRestore();
  });
});
