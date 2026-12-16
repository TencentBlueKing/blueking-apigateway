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

import { effectScope, nextTick, ref } from 'vue';
import { flushPromises } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import enConfig from 'tdesign-vue-next/es/locale/en_US';
import {
  loadTDesignEnLocale,
  resetTDesignLocaleCache,
  useTDesignLocale,
} from '../tdesign-locale';

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return {
    promise,
    resolve,
    reject,
  };
};

describe('ag-table/tdesign-locale 按需懒加载', () => {
  afterEach(() => {
    resetTDesignLocaleCache();
  });

  it('默认中文界面同步返回中文语言包且不触发英文包动态加载', () => {
    const loader = vi.fn(async () => ({ default: enConfig }));
    resetTDesignLocaleCache(loader);

    const localeRef = ref('zh-cn');
    const scope = effectScope();

    const { localeConfig } = scope.run(() => useTDesignLocale(localeRef))!;

    expect(loader).not.toHaveBeenCalled();
    expect(localeConfig.value.pagination?.jumpTo).toBe('跳至');
    scope.stop();
  });

  it('切换英文时按需加载英文语言包并缓存去重，切回中文立即恢复中文配置', async () => {
    const deferred = createDeferred<{ default: typeof enConfig }>();
    const loader = vi.fn(() => deferred.promise);
    resetTDesignLocaleCache(loader);

    const localeRef = ref('zh-cn');
    const scope = effectScope();

    const { localeConfig } = scope.run(() => useTDesignLocale(localeRef))!;

    localeRef.value = 'en';
    await nextTick();
    // 并发再次调用应复用同一在途 Promise
    const concurrentLoad = loadTDesignEnLocale();
    expect(loader).toHaveBeenCalledTimes(1);

    deferred.resolve({ default: enConfig });
    await concurrentLoad;
    await flushPromises();

    expect(localeConfig.value.pagination?.jumpTo).toBe('Jump to');
    expect(localeConfig.value.table?.empty).toBe('Empty Data');

    // 切回中文立即同步恢复，再切回英文直接命中缓存不重复加载
    localeRef.value = 'zh-cn';
    await nextTick();
    expect(localeConfig.value.pagination?.jumpTo).toBe('跳至');

    localeRef.value = 'en';
    await nextTick();
    expect(loader).toHaveBeenCalledTimes(1);
    expect(localeConfig.value.pagination?.jumpTo).toBe('Jump to');

    scope.stop();
  });

  it('在途英文加载尚未完成时切回中文，迟到成功响应不覆盖中文配置且结果写入缓存', async () => {
    const deferred = createDeferred<{ default: typeof enConfig }>();
    const loader = vi.fn(() => deferred.promise);
    resetTDesignLocaleCache(loader);

    const localeRef = ref('en');
    const scope = effectScope();
    const { localeConfig } = scope.run(() => useTDesignLocale(localeRef))!;

    expect(loader).toHaveBeenCalledTimes(1);
    // 英文包尚未返回前短暂回退默认中文包
    expect(localeConfig.value.pagination?.jumpTo).toBe('跳至');

    // 在途请求未完成时先切回中文，再让迟到的英文响应成功返回
    localeRef.value = 'zh-cn';
    await nextTick();
    deferred.resolve({ default: enConfig });
    await flushPromises();

    // 当前仍稳定展示中文，不被迟到英文响应覆盖
    expect(localeConfig.value.pagination?.jumpTo).toBe('跳至');

    // 再次切回英文直接命中已写入的模块级缓存，不重复触发加载
    localeRef.value = 'en';
    await nextTick();
    expect(loader).toHaveBeenCalledTimes(1);
    expect(localeConfig.value.pagination?.jumpTo).toBe('Jump to');

    scope.stop();
  });

  it('英文语言包加载失败时记录告警并回退中文，释放缓存锁后再次切换英文可重试成功', async () => {
    const firstAttempt = createDeferred<{ default: typeof enConfig }>();
    const loader = vi.fn()
      .mockReturnValueOnce(firstAttempt.promise)
      .mockResolvedValueOnce({ default: enConfig });
    resetTDesignLocaleCache(loader);

    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const localeRef = ref('en');
    const scope = effectScope();
    const { localeConfig } = scope.run(() => useTDesignLocale(localeRef))!;

    expect(loader).toHaveBeenCalledTimes(1);

    // 加载失败应输出告警、回退中文并释放缓存锁，不抛出未捕获 rejection
    const networkError = new Error('network error');
    firstAttempt.reject(networkError);
    await flushPromises();
    expect(warnSpy).toHaveBeenCalledTimes(1);
    expect(warnSpy).toHaveBeenCalledWith(
      expect.stringContaining('en_US'),
      networkError,
    );
    expect(localeConfig.value.pagination?.jumpTo).toBe('跳至');

    // 切回中文再切回英文可正常重试并生效
    localeRef.value = 'zh-cn';
    await nextTick();
    localeRef.value = 'en';
    await flushPromises();

    expect(loader).toHaveBeenCalledTimes(2);
    expect(localeConfig.value.pagination?.jumpTo).toBe('Jump to');

    warnSpy.mockRestore();
    scope.stop();
  });
});
