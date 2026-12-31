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

import { effectScope, nextTick, shallowRef } from 'vue';
import { flushPromises } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useAgRequest } from '@/hooks/use-ag-request';
import RequestError from '@/services/http/lib/request-error';
import { getActiveRequestSignal } from '@/services/http/lib/request-signal';

const createDeferred = <T>() => {
  let resolve!: (value: T | PromiseLike<T>) => void;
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

const setVisibilityState = (state: 'visible' | 'hidden') => {
  Object.defineProperty(document, 'visibilityState', {
    configurable: true,
    value: state,
  });
  document.dispatchEvent(new Event('visibilitychange'));
};

const reportErrorMock = vi.fn<(err: unknown) => void>();

describe('hooks/use-ag-request', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    // happy-dom 未实现 reportError，统一替换以断言上报内容
    vi.stubGlobal('reportError', reportErrorMock);
    setVisibilityState('visible');
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    setVisibilityState('visible');
  });

  it('默认 immediate=true 自动执行，正确维护 data/loading/error 与生命周期回调', async () => {
    const deferred = createDeferred<string[]>();
    const onBefore = vi.fn();
    const onSuccess = vi.fn();
    const onError = vi.fn();
    const onFinally = vi.fn();

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(
      () => deferred.promise,
      {
        initialData: () => [] as string[],
        onBefore,
        onSuccess,
        onError,
        onFinally,
      },
    ))!;

    expect(state.loading.value).toBe(true);
    expect(state.data.value).toEqual([]);
    expect(state.error.value).toBeNull();
    expect(onBefore).toHaveBeenCalledWith([]);

    deferred.resolve(['prod', 'stag']);
    await flushPromises();

    expect(state.loading.value).toBe(false);
    expect(state.data.value).toEqual(['prod', 'stag']);
    expect(state.error.value).toBeNull();
    expect(onSuccess).toHaveBeenCalledWith(['prod', 'stag'], []);
    expect(onError).not.toHaveBeenCalled();
    expect(onFinally).toHaveBeenCalledWith([], ['prod', 'stag'], null);

    scope.stop();
  });

  it('精确透传业务参数且不污染可选参数，并通过 request-signal 上下文自动绑定当前请求 AbortSignal', async () => {
    const receivedSignals: (AbortSignal | undefined)[] = [];
    const optionalArgSpy = vi.fn((id: number, query?: { page: number }) => Promise.resolve({
      id,
      query: query ?? { page: 1 },
    }));
    const mockImplService = vi.fn().mockImplementation((id: number) => {
      receivedSignals.push(getActiveRequestSignal());
      return Promise.resolve(`item-${id}`);
    });

    const scope = effectScope();
    const withSignal = scope.run(() => useAgRequest(mockImplService, { immediate: false }))!;
    const withOptionalParam = scope.run(() => useAgRequest(optionalArgSpy, { immediate: false }))!;

    const res1 = await withSignal.runAsync(42);
    expect(res1).toBe('item-42');
    expect(receivedSignals).toHaveLength(1);
    expect(receivedSignals[0]).toBeInstanceOf(AbortSignal);
    expect(getActiveRequestSignal()).toBeUndefined();
    expect(withSignal.params.value).toEqual([42]);

    const res2 = await withOptionalParam.runAsync(99);
    expect(res2).toEqual({
      id: 99,
      query: { page: 1 },
    });
    expect(optionalArgSpy).toHaveBeenCalledWith(99);

    scope.stop();
  });

  it('immediate=false 支持 run/runAsync、refresh/refreshAsync 与错误语义隔离', async () => {
    const service = vi.fn((id: number) => {
      if (id < 0) {
        return Promise.reject(new Error('invalid id'));
      }
      return Promise.resolve(id * 2);
    });
    const onError = vi.fn();

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      defaultParams: [5],
      onError,
    }))!;

    expect(service).not.toHaveBeenCalled();

    // 首次无历史参数时 refresh 使用 defaultParams
    expect(await state.refreshAsync()).toBe(10);
    expect(service).toHaveBeenLastCalledWith(5);

    // runAsync 成功并更新最近参数，后续 refresh 复用该参数
    expect(await state.runAsync(8)).toBe(16);
    expect(await state.refreshAsync()).toBe(16);
    expect(service).toHaveBeenLastCalledWith(8);

    // runAsync 失败原样抛出；run 失败不产生未捕获异常并触发 onError
    await expect(state.runAsync(-1)).rejects.toThrow('invalid id');
    expect(state.error.value).toBeInstanceOf(Error);
    expect(onError).toHaveBeenCalledTimes(1);

    state.run(-2);
    await flushPromises();
    expect(onError).toHaveBeenCalledTimes(2);

    scope.stop();
  });

  it('latest 并发模式自动中止旧请求，且旧请求晚到成功或失败都不覆盖最新状态', async () => {
    const first = createDeferred<string>();
    const second = createDeferred<string>();
    const signals: (AbortSignal | undefined)[] = [];

    const service = vi.fn((tag: string) => {
      signals.push(getActiveRequestSignal());
      return tag === 'first' ? first.promise : second.promise;
    });
    const onSuccess = vi.fn();
    const onError = vi.fn();

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      onSuccess,
      onError,
    }))!;

    const p1 = state.runAsync('first');
    const p2 = state.runAsync('second');

    expect(signals[0]?.aborted).toBe(true);
    expect(signals[1]?.aborted).toBe(false);

    second.resolve('latest-result');
    expect(await p2).toBe('latest-result');
    expect(state.data.value).toBe('latest-result');
    expect(state.loading.value).toBe(false);

    // 旧请求晚到（即便失败）也静默丢弃
    first.reject(new Error('stale failure'));
    expect(await p1).toBeUndefined();
    expect(state.data.value).toBe('latest-result');
    expect(state.error.value).toBeNull();
    expect(onSuccess).toHaveBeenCalledTimes(1);
    expect(onError).not.toHaveBeenCalled();

    scope.stop();
  });

  it('drop 并发模式在途期间忽略重复触发，完成后恢复可调用', async () => {
    const deferred = createDeferred<string>();
    const service = vi.fn()
      .mockReturnValueOnce(deferred.promise)
      .mockResolvedValueOnce('second-ok');

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      concurrency: 'drop',
    }))!;

    const p1 = state.runAsync();
    const p2 = state.runAsync();
    state.run();

    expect(service).toHaveBeenCalledTimes(1);
    expect(await p2).toBeUndefined();

    deferred.resolve('first-ok');
    expect(await p1).toBe('first-ok');
    expect(await state.runAsync()).toBe('second-ok');
    expect(service).toHaveBeenCalledTimes(2);

    scope.stop();
  });

  it('keepPreviousData=false 在每次重拉前重置为初始值，cancel/reset/scope.stop 彻底清理状态', async () => {
    const first = createDeferred<string[]>();
    const second = createDeferred<string[]>();
    let lastSignal: AbortSignal | undefined;

    const service = vi.fn(() => {
      lastSignal = getActiveRequestSignal();
      return service.mock.calls.length === 1 ? first.promise : second.promise;
    });

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      initialData: [] as string[],
      keepPreviousData: false,
    }))!;

    first.resolve(['a', 'b']);
    await flushPromises();
    expect(state.data.value).toEqual(['a', 'b']);

    // 原地修改 data 不会污染 initialData 模板
    state.data.value.push('mutated');

    const p2 = state.runAsync();
    expect(state.data.value).toEqual([]);
    expect(state.loading.value).toBe(true);

    // cancel 中止在途请求并关闭 loading，但保留当前 data
    state.cancel();
    expect(lastSignal?.aborted).toBe(true);
    expect(state.loading.value).toBe(false);
    second.resolve(['late']);
    expect(await p2).toBeUndefined();
    expect(state.data.value).toEqual([]);

    // reset 恢复初始状态；scope.stop 后不再接受新调用
    state.data.value = ['temp'];
    state.reset();
    expect(state.data.value).toEqual([]);
    expect(state.error.value).toBeNull();
    expect(state.params.value).toBeUndefined();

    scope.stop();
    expect(await state.runAsync()).toBeUndefined();
    expect(service).toHaveBeenCalledTimes(2);
  });

  it('enabled 门控与 watch 同轮变更合并为一次请求，防抖与禁用中止均生效', async () => {
    const isOpen = shallowRef(false);
    const keyword = shallowRef('init');
    const service = vi.fn(() => Promise.resolve(`result:${keyword.value}`));

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      enabled: () => isOpen.value,
      watch: keyword,
      debounceMs: 200,
    }))!;

    // 初始 enabled=false 不请求
    await flushPromises();
    expect(service).not.toHaveBeenCalled();

    // 同轮同时修改 enabled 与 keyword，合并为 1 次立即请求
    isOpen.value = true;
    keyword.value = 'first';
    await nextTick();
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(1);
    expect(state.data.value).toBe('result:first');

    // 连续变更 keyword 走 200ms 防抖，仅发最后一次
    keyword.value = 'k1';
    await nextTick();
    vi.advanceTimersByTime(100);
    keyword.value = 'k2';
    await nextTick();
    vi.advanceTimersByTime(199);
    expect(service).toHaveBeenCalledTimes(1);

    vi.advanceTimersByTime(1);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(2);
    expect(state.data.value).toBe('result:k2');

    // 防抖等待期间关闭 enabled 会取消待触发请求
    keyword.value = 'cancelled';
    await nextTick();
    isOpen.value = false;
    await nextTick();
    vi.advanceTimersByTime(500);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(2);

    scope.stop();
  });

  it('loadingDelay 避免快接口闪烁 loading，慢接口超过阈值后正常展示并在结束后关闭', async () => {
    const fastDeferred = createDeferred<string>();
    const slowDeferred = createDeferred<string>();
    const service = vi.fn()
      .mockReturnValueOnce(fastDeferred.promise)
      .mockReturnValueOnce(slowDeferred.promise);

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      loadingDelay: 150,
    }))!;

    // 50ms 内返回：全程不展示 loading
    const pFast = state.runAsync();
    vi.advanceTimersByTime(50);
    expect(state.loading.value).toBe(false);
    fastDeferred.resolve('fast');
    await pFast;
    vi.advanceTimersByTime(200);
    expect(state.loading.value).toBe(false);

    // 超过 150ms：展示 loading，完成后关闭
    const pSlow = state.runAsync();
    vi.advanceTimersByTime(149);
    expect(state.loading.value).toBe(false);
    vi.advanceTimersByTime(1);
    expect(state.loading.value).toBe(true);
    slowDeferred.resolve('slow');
    await pSlow;
    expect(state.loading.value).toBe(false);

    scope.stop();
  });

  it('支持串行条件轮询、后台标签页自动暂停/恢复与连续失败上限停轮询', async () => {
    const responses = [
      { releasing: true },
      { releasing: true },
      { releasing: false },
    ];
    let index = 0;
    const service = vi.fn(() => Promise.resolve(responses[index++]));

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      pollingInterval: data => (data?.releasing ? 5_000 : false),
    }))!;

    await flushPromises();
    expect(service).toHaveBeenCalledTimes(1);
    expect(state.polling.value).toBe(true);

    // 切到后台标签页时暂停轮询，时间推进不发请求
    setVisibilityState('hidden');
    vi.advanceTimersByTime(20_000);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(1);

    // 切回可见立即恢复拉取一次并继续调度
    setVisibilityState('visible');
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(2);
    expect(state.polling.value).toBe(true);

    // 下一次轮询拿到 releasing=false 后自动停止
    vi.advanceTimersByTime(5_000);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(3);
    expect(state.polling.value).toBe(false);

    vi.advanceTimersByTime(20_000);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(3);

    scope.stop();

    // 验证 pollingMaxErrors：允许连续失败 2 次，第 3 次失败后停止轮询
    const failingService = vi.fn()
      .mockRejectedValueOnce(new Error('err-1'))
      .mockRejectedValueOnce(new Error('err-2'))
      .mockRejectedValueOnce(new Error('err-3'));
    const failScope = effectScope();
    const failState = failScope.run(() => useAgRequest(failingService, {
      pollingInterval: 1_000,
      pollingMaxErrors: 2,
    }))!;

    await flushPromises();
    expect(failingService).toHaveBeenCalledTimes(1);
    expect(failState.polling.value).toBe(true);

    vi.advanceTimersByTime(1_000);
    await flushPromises();
    expect(failingService).toHaveBeenCalledTimes(2);
    expect(failState.polling.value).toBe(true);

    vi.advanceTimersByTime(1_000);
    await flushPromises();
    expect(failingService).toHaveBeenCalledTimes(3);
    expect(failState.polling.value).toBe(false);

    vi.advanceTimersByTime(5_000);
    await flushPromises();
    expect(failingService).toHaveBeenCalledTimes(3);

    failScope.stop();
  });

  it('debounceMs 下被取代的 runAsync 返回 undefined，watch 配合 immediate=false 仅在变更后触发', async () => {
    const keyword = shallowRef('initial');
    const service = vi.fn((q: string) => Promise.resolve(`res:${q}`));

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      watch: keyword,
      defaultParams: () => [keyword.value] as const,
      debounceMs: 100,
    }))!;

    await flushPromises();
    expect(service).not.toHaveBeenCalled();

    // 连续手动调用 runAsync：被覆盖的调用返回 undefined，最后一次返回真实结果
    const p1 = state.runAsync('a');
    vi.advanceTimersByTime(50);
    const p2 = state.runAsync('b');
    expect(await p1).toBeUndefined();

    vi.advanceTimersByTime(100);
    expect(await p2).toBe('res:b');
    expect(service).toHaveBeenCalledTimes(1);

    // watch 依赖变更后触发防抖请求
    keyword.value = 'changed';
    await nextTick();
    vi.advanceTimersByTime(100);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(2);
    expect(state.data.value).toBe('res:changed');

    scope.stop();
  });

  it('pausePolling 仅停止后续串行调度（含在途期间调用），不中止已发出的在途请求', async () => {
    const first = createDeferred<string>();
    const second = createDeferred<string>();
    const service = vi.fn()
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise);

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      pollingInterval: 1_000,
    }))!;

    expect(service).toHaveBeenCalledTimes(1);

    // 在途期间调用 pausePolling：不中止当前请求，且完成后不再调度下一次轮询
    state.pausePolling();
    first.resolve('ok-1');
    await flushPromises();
    expect(state.data.value).toBe('ok-1');
    expect(state.polling.value).toBe(false);

    vi.advanceTimersByTime(5_000);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(1);

    // 重新主动 refresh 后恢复轮询，并在等待期调用 pausePolling 再次停止
    state.refresh();
    second.resolve('ok-2');
    await flushPromises();
    expect(state.data.value).toBe('ok-2');
    expect(state.polling.value).toBe(true);

    state.pausePolling();
    expect(state.polling.value).toBe(false);
    vi.advanceTimersByTime(5_000);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(2);

    scope.stop();
  });

  it('无防抖的 immediate=false 配合 watch / 响应式 enabled 初始化不发请求，且 immediate=true 配合 debounceMs 首次立即执行', async () => {
    const keyword = shallowRef('init');
    const isEnabled = shallowRef(true);
    const lazyService = vi.fn(() => Promise.resolve(`lazy:${keyword.value}`));
    const enabledOnlyService = vi.fn(() => Promise.resolve('enabled-only'));
    const immediateDebouncedService = vi.fn(() => Promise.resolve(`debounced:${keyword.value}`));

    const scope = effectScope();
    const lazyState = scope.run(() => useAgRequest(lazyService, {
      immediate: false,
      watch: keyword,
    }))!;
    scope.run(() => useAgRequest(enabledOnlyService, {
      immediate: false,
      enabled: isEnabled,
    }));
    const debouncedState = scope.run(() => useAgRequest(immediateDebouncedService, {
      immediate: true,
      watch: keyword,
      debounceMs: 200,
    }))!;

    // 首次回调：immediate=false 均不触发；immediate=true + debounceMs 应立即执行而非等待 200ms
    await flushPromises();
    expect(lazyService).not.toHaveBeenCalled();
    expect(enabledOnlyService).not.toHaveBeenCalled();
    expect(immediateDebouncedService).toHaveBeenCalledTimes(1);
    expect(debouncedState.data.value).toBe('debounced:init');

    // 推进足够时间后 immediate=false 仍不会意外触发
    vi.advanceTimersByTime(500);
    await flushPromises();
    expect(lazyService).not.toHaveBeenCalled();
    expect(enabledOnlyService).not.toHaveBeenCalled();

    // 依赖变更后：无防抖的 lazy 立即触发，有防抖的 debounced 走 200ms 防抖
    keyword.value = 'next';
    await nextTick();
    await flushPromises();
    expect(lazyService).toHaveBeenCalledTimes(1);
    expect(lazyState.data.value).toBe('lazy:next');
    expect(immediateDebouncedService).toHaveBeenCalledTimes(1);

    vi.advanceTimersByTime(200);
    await flushPromises();
    expect(immediateDebouncedService).toHaveBeenCalledTimes(2);
    expect(debouncedState.data.value).toBe('debounced:next');

    scope.stop();
  });

  it('onBefore 抛异常时按请求失败处理并上报，正常回收 loading 与活跃状态，drop 模式不会永久锁死', async () => {
    let shouldThrow = true;
    const service = vi.fn(() => Promise.resolve('recovered'));
    const onError = vi.fn();
    const onFinally = vi.fn();

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      concurrency: 'drop',
      onBefore: () => {
        if (shouldThrow) {
          throw new Error('before failed');
        }
      },
      onError,
      onFinally,
    }))!;

    await expect(state.runAsync()).rejects.toThrow('before failed');
    expect(service).not.toHaveBeenCalled();
    expect(state.loading.value).toBe(false);
    expect(state.error.value).toBeInstanceOf(Error);
    expect(onError).toHaveBeenCalledTimes(1);
    expect(onFinally).toHaveBeenCalledTimes(1);
    expect(reportErrorMock).toHaveBeenCalledTimes(1);
    expect(reportErrorMock.mock.calls[0][0]).toBe(state.error.value);

    // 异常回收后 drop 模式可正常恢复调用
    shouldThrow = false;
    expect(await state.runAsync()).toBe('recovered');
    expect(service).toHaveBeenCalledTimes(1);
    expect(state.loading.value).toBe(false);

    scope.stop();
  });

  it('drop 模式下支持 loadingDelay 防连点，且 cancel/reset 后即便旧 Promise 未结束也允许立即重新提交', async () => {
    const first = createDeferred<string>();
    const second = createDeferred<string>();
    const service = vi.fn()
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise);

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      concurrency: 'drop',
      loadingDelay: 200,
    }))!;

    // loadingDelay 窗口期内 loading 仍为 false，但 drop 仍拦截重复点击
    const p1 = state.runAsync();
    vi.advanceTimersByTime(50);
    expect(state.loading.value).toBe(false);
    expect(await state.runAsync()).toBeUndefined();
    expect(service).toHaveBeenCalledTimes(1);

    // 手动 cancel 后旧 Promise 虽未 settle，但允许重新发起新请求且不会误关新请求状态
    state.cancel();
    expect(state.loading.value).toBe(false);

    const p2 = state.runAsync();
    expect(service).toHaveBeenCalledTimes(2);

    // 旧请求晚到完成被静默丢弃，不影响当前在途请求
    first.resolve('stale');
    expect(await p1).toBeUndefined();

    vi.advanceTimersByTime(200);
    expect(state.loading.value).toBe(true);

    second.resolve('fresh');
    expect(await p2).toBe('fresh');
    expect(state.data.value).toBe('fresh');
    expect(state.loading.value).toBe(false);

    scope.stop();
  });

  it('切回可见时仅以最新请求是否在途决定续轮，不响应中止的旧请求未结束也能恢复轮询', async () => {
    const stale = createDeferred<string>();
    const latest = createDeferred<string>();
    const service = vi.fn()
      .mockReturnValueOnce(stale.promise)
      .mockResolvedValue('ok');

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, { pollingInterval: 1_000 }))!;

    // 旧请求不响应 AbortSignal（如 POST 查询），被取代后仍未结束
    state.refresh();
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(2);
    expect(state.polling.value).toBe(true);

    // 切后台再切回：立即续拉一次，并继续按间隔调度
    setVisibilityState('hidden');
    setVisibilityState('visible');
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(3);

    // 最新请求在途时切换可见性：不重复发起，待其完成后再续轮
    service.mockReturnValueOnce(latest.promise);
    vi.advanceTimersByTime(1_000);
    expect(service).toHaveBeenCalledTimes(4);
    setVisibilityState('hidden');
    setVisibilityState('visible');
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(4);

    latest.resolve('ok');
    await flushPromises();
    vi.advanceTimersByTime(1_000);
    expect(service).toHaveBeenCalledTimes(5);

    scope.stop();
  });

  it('keepPreviousData=false 仅在主动重拉时恢复初始值，串行轮询续拉期间保留上一轮数据', async () => {
    const pollResult = createDeferred<string[]>();
    const service = vi.fn()
      .mockResolvedValueOnce(['round-1'])
      .mockReturnValueOnce(pollResult.promise)
      .mockReturnValueOnce(new Promise(() => undefined));

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      initialData: () => [] as string[],
      keepPreviousData: false,
      pollingInterval: 1_000,
    }))!;

    await flushPromises();
    expect(state.data.value).toEqual(['round-1']);

    // 轮询续拉在途：不清空，避免每轮闪空
    vi.advanceTimersByTime(1_000);
    expect(service).toHaveBeenCalledTimes(2);
    expect(state.data.value).toEqual(['round-1']);

    pollResult.resolve(['round-2']);
    await flushPromises();
    expect(state.data.value).toEqual(['round-2']);

    // 主动刷新：仍先恢复初始值
    state.refresh();
    expect(service).toHaveBeenCalledTimes(3);
    expect(state.data.value).toEqual([]);

    scope.stop();
  });

  it('onBefore 内调用 cancel 可阻止本次请求发出，且不残留 loading 与 drop 占用', async () => {
    let shouldBlock = true;
    const service = vi.fn(() => Promise.resolve('sent'));
    const onFinally = vi.fn();

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      concurrency: 'drop',
      onBefore: () => {
        if (shouldBlock) {
          state.cancel();
        }
      },
      onFinally,
    }))!;

    expect(await state.runAsync()).toBeUndefined();
    expect(service).not.toHaveBeenCalled();
    expect(onFinally).not.toHaveBeenCalled();
    expect(state.loading.value).toBe(false);

    shouldBlock = false;
    expect(await state.runAsync()).toBe('sent');
    expect(service).toHaveBeenCalledTimes(1);
    expect(state.loading.value).toBe(false);

    scope.stop();
  });

  it('enabled 已关闭时依赖变化不中止手动 run，门控由开变关时仍中止在途请求', async () => {
    const isEnabled = shallowRef(false);
    const keyword = shallowRef('a');
    const manual = createDeferred<string>();
    const auto = createDeferred<string>();
    const service = vi.fn()
      .mockReturnValueOnce(manual.promise)
      .mockReturnValueOnce(auto.promise);

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      enabled: isEnabled,
      watch: keyword,
    }))!;

    // 门控关闭期间：依赖变化既不自动请求，也不影响用户主动触发的请求
    const manualResult = state.runAsync();
    keyword.value = 'b';
    await nextTick();
    expect(service).toHaveBeenCalledTimes(1);
    manual.resolve('manual-result');
    expect(await manualResult).toBe('manual-result');
    expect(state.data.value).toBe('manual-result');

    // 门控开启后自动拉取，再次关闭时中止在途请求且晚到响应不回写
    isEnabled.value = true;
    await nextTick();
    expect(service).toHaveBeenCalledTimes(2);
    expect(state.loading.value).toBe(true);

    isEnabled.value = false;
    await nextTick();
    expect(state.loading.value).toBe(false);
    auto.resolve('late-result');
    await flushPromises();
    expect(state.data.value).toBe('manual-result');

    scope.stop();
  });

  it('latest + debounceMs 收到新调用时立即失效并中止上一轮在途请求，防抖窗口内旧响应不得落盘', async () => {
    const stale = createDeferred<string>();
    const signals: (AbortSignal | undefined)[] = [];
    const onSuccess = vi.fn();
    const onFinally = vi.fn();
    const service = vi.fn((keyword: string) => {
      signals.push(getActiveRequestSignal());
      return keyword === 'a' ? stale.promise : Promise.resolve(`res:${keyword}`);
    });

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      debounceMs: 200,
      onSuccess,
      onFinally,
    }))!;

    // 发出第 1 轮请求并保持在途
    const firstPromise = state.runAsync('a');
    vi.advanceTimersByTime(200);
    expect(service).toHaveBeenCalledTimes(1);
    expect(signals[0]?.aborted).toBe(false);
    expect(state.loading.value).toBe(true);

    // 收到第 2 轮防抖调用：立即中止并失效第 1 轮在途请求，第 2 轮延后发出
    const secondPromise = state.runAsync('b');
    expect(signals[0]?.aborted).toBe(true);
    expect(state.loading.value).toBe(false);

    // 防抖等待窗口内第 1 轮响应返回：不得落盘或触发回调
    vi.advanceTimersByTime(100);
    stale.resolve('res:a');
    await flushPromises();
    expect(await firstPromise).toBeUndefined();
    expect(state.data.value).toBeUndefined();
    expect(onSuccess).not.toHaveBeenCalled();
    expect(onFinally).not.toHaveBeenCalled();

    // 防抖到期后发出第 2 轮请求并正常落盘
    vi.advanceTimersByTime(100);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(2);
    expect(await secondPromise).toBe('res:b');
    expect(state.data.value).toBe('res:b');
    expect(onSuccess).toHaveBeenCalledTimes(1);
    expect(onFinally).toHaveBeenCalledTimes(1);

    scope.stop();
  });

  it('drop + debounceMs 组合下，在途期间的重复调用立即丢弃，不会延迟触发第二次提交', async () => {
    const first = createDeferred<string>();
    const service = vi.fn()
      .mockReturnValueOnce(first.promise)
      .mockResolvedValueOnce('after-settled');

    const scope = effectScope();
    const state = scope.run(() => useAgRequest(service, {
      immediate: false,
      concurrency: 'drop',
      debounceMs: 200,
    }))!;

    // 第 1 次经防抖发出并保持在途
    const firstPromise = state.runAsync();
    vi.advanceTimersByTime(200);
    expect(service).toHaveBeenCalledTimes(1);
    expect(state.loading.value).toBe(true);

    // 在途期间重复调用：立即返回 undefined，不注册延后防抖定时器
    const droppedPromise = state.runAsync();
    expect(await droppedPromise).toBeUndefined();

    // 第 1 次在 50ms 后完成，继续推进超过防抖时长也不得触发第二次提交
    vi.advanceTimersByTime(50);
    first.resolve('first-ok');
    expect(await firstPromise).toBe('first-ok');
    vi.advanceTimersByTime(500);
    await flushPromises();
    expect(service).toHaveBeenCalledTimes(1);

    // 完成后再次调用可正常经防抖提交
    const nextPromise = state.runAsync();
    vi.advanceTimersByTime(200);
    expect(await nextPromise).toBe('after-settled');
    expect(service).toHaveBeenCalledTimes(2);

    scope.stop();
  });

  describe('错误上报', () => {
    it('回调抛错每次都单独上报，请求仍按成功处理且不中断轮询', async () => {
      const onSuccessFailure = new TypeError('onSuccess failed');
      const onFinallyFailure = new TypeError('onFinally failed');
      const onError = vi.fn();

      const scope = effectScope();
      const state = scope.run(() => useAgRequest(() => Promise.resolve('ok'), {
        immediate: false,
        pollingInterval: 1_000,
        onSuccess: () => {
          throw onSuccessFailure;
        },
        onError,
        onFinally: () => {
          throw onFinallyFailure;
        },
      }))!;

      expect(await state.runAsync()).toBe('ok');
      expect(state.data.value).toBe('ok');
      expect(state.error.value).toBeNull();
      expect(state.loading.value).toBe(false);
      expect(onError).not.toHaveBeenCalled();
      expect(reportErrorMock).toHaveBeenCalledTimes(2);
      expect(reportErrorMock.mock.calls[0][0]).toBe(onSuccessFailure);
      expect(reportErrorMock.mock.calls[1][0]).toBe(onFinallyFailure);

      // 下一轮轮询照常发起，同样的错误再次上报
      expect(state.polling.value).toBe(true);
      vi.advanceTimersByTime(1_000);
      await flushPromises();
      expect(reportErrorMock).toHaveBeenCalledTimes(4);

      scope.stop();
    });

    it('onError 抛错不掩盖原始接口错误，pollingInterval 抛错时停止轮询，均单独上报', async () => {
      const requestError = new RequestError(500, '服务异常');
      const onErrorFailure = new TypeError('onError failed');
      const pollingIntervalFailure = new TypeError('pollingInterval failed');

      const scope = effectScope();
      const failingState = scope.run(() => useAgRequest(() => Promise.reject(requestError), {
        immediate: false,
        onError: () => {
          throw onErrorFailure;
        },
      }))!;
      await expect(failingState.runAsync()).rejects.toBe(requestError);
      expect(failingState.error.value).toBe(requestError);
      expect(failingState.loading.value).toBe(false);
      expect(reportErrorMock).toHaveBeenCalledTimes(1);
      expect(reportErrorMock.mock.calls[0][0]).toBe(onErrorFailure);

      const pollingState = scope.run(() => useAgRequest(() => Promise.resolve('ok'), {
        immediate: false,
        pollingInterval: () => {
          throw pollingIntervalFailure;
        },
      }))!;
      expect(await pollingState.runAsync()).toBe('ok');
      expect(pollingState.polling.value).toBe(false);
      expect(reportErrorMock).toHaveBeenCalledTimes(2);
      expect(reportErrorMock.mock.calls[1][0]).toBe(pollingIntervalFailure);

      scope.stop();
    });

    it('service 内的代码错误按请求失败处理，提供 onError 或调用方自行 catch 也会上报', async () => {
      const codeError = new TypeError('transform failed');
      const service = () => Promise.reject(codeError);
      const onError = vi.fn();

      const scope = effectScope();
      const withOnError = scope.run(() => useAgRequest(service, {
        immediate: false,
        onError,
      }))!;
      withOnError.run();
      await flushPromises();
      expect(withOnError.error.value).toBe(codeError);
      expect(onError).toHaveBeenCalledTimes(1);
      expect(reportErrorMock).toHaveBeenCalledTimes(1);
      expect(reportErrorMock.mock.calls[0][0]).toBe(codeError);

      const withoutOnError = scope.run(() => useAgRequest(service, { immediate: false }))!;
      await withoutOnError.runAsync().catch(() => undefined);
      expect(reportErrorMock).toHaveBeenCalledTimes(2);
      expect(reportErrorMock.mock.calls[1][0]).toBe(codeError);

      scope.stop();
    });

    it('async 回调抛错（await 前后）同样经 reportError 上报，不改变请求成败', async () => {
      const syncInAsyncFailure = new TypeError('async before await failed');
      const afterAwaitFailure = new TypeError('async after await failed');
      const requestError = new RequestError(500, '服务异常');

      const scope = effectScope();
      const successState = scope.run(() => useAgRequest(() => Promise.resolve('ok'), {
        immediate: false,
        onSuccess: async () => {
          throw syncInAsyncFailure;
        },
        onFinally: async () => {
          await Promise.resolve();
          throw afterAwaitFailure;
        },
      }))!;

      expect(await successState.runAsync()).toBe('ok');
      await flushPromises();
      expect(successState.error.value).toBeNull();
      expect(reportErrorMock).toHaveBeenCalledTimes(2);
      expect(reportErrorMock.mock.calls[0][0]).toBe(syncInAsyncFailure);
      expect(reportErrorMock.mock.calls[1][0]).toBe(afterAwaitFailure);

      const errorState = scope.run(() => useAgRequest(() => Promise.reject(requestError), {
        immediate: false,
        onError: async () => {
          await Promise.resolve();
          throw afterAwaitFailure;
        },
      }))!;
      await expect(errorState.runAsync()).rejects.toBe(requestError);
      await flushPromises();
      expect(reportErrorMock).toHaveBeenCalledTimes(3);
      expect(reportErrorMock.mock.calls[2][0]).toBe(afterAwaitFailure);

      scope.stop();
    });

    it('接口错误提供 onError 或由 runAsync 自行处理时不额外记录；经 run 吞掉拒绝且未提供 onError 时记录到 console.error 且不触发 reportError', async () => {
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
      const requestError = new RequestError(500, '服务异常');
      const responseBody = {
        error: {
          code: 'INVALID_ARGUMENT',
          message: '参数错误',
        },
      };
      const service = (reason: unknown) => Promise.reject(reason);
      const onError = vi.fn();

      const scope = effectScope();
      const handled = scope.run(() => useAgRequest(service, {
        immediate: false,
        onError,
      }))!;
      handled.run(requestError);
      await flushPromises();
      handled.run(responseBody);
      await flushPromises();
      expect(onError).toHaveBeenCalledTimes(2);
      expect(reportErrorMock).not.toHaveBeenCalled();
      expect(consoleErrorSpy).not.toHaveBeenCalled();

      const unhandled = scope.run(() => useAgRequest(service, { immediate: false }))!;
      // runAsync / refreshAsync 由调用方自行 try/catch 处理，不重复输出控制台日志也不触发 reportError
      await expect(unhandled.runAsync(requestError)).rejects.toBe(requestError);
      await expect(unhandled.refreshAsync()).rejects.toBe(requestError);
      expect(reportErrorMock).not.toHaveBeenCalled();
      expect(consoleErrorSpy).not.toHaveBeenCalled();

      // run 吞掉拒绝且未提供 onError 时，以 console.error 记录来源与原始错误，避免触发全局 pageerror
      for (const [reason, message] of [[requestError, '服务异常'], [responseBody, '参数错误']] as const) {
        consoleErrorSpy.mockClear();
        unhandled.run(reason);
        await flushPromises();

        expect(reportErrorMock).not.toHaveBeenCalled();
        expect(consoleErrorSpy).toHaveBeenCalledTimes(1);
        const logged = consoleErrorSpy.mock.calls[0][0] as Error;
        expect(logged).toBeInstanceOf(Error);
        expect(logged.message).toContain(message);
        expect(logged.cause).toBe(reason);
      }

      scope.stop();
    });

    it('取消（含 AbortError）、被取代或作用域销毁后的错误不上报也不打日志', async () => {
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
      const rejectors: ((reason: unknown) => void)[] = [];
      const service = () => new Promise<string>((_, reject) => {
        rejectors.push(reject);
      });

      const scope = effectScope();
      const state = scope.run(() => useAgRequest(service, { immediate: false }))!;

      // 被新请求取代、主动取消
      state.run();
      state.run();
      rejectors[0](new RequestError('CANCEL', '请求已取消'));
      state.cancel();
      rejectors[1](new RequestError(500, '迟到的失败'));

      // 仍是最新请求，但被 service 自带的 signal 取消（axios RequestError 或原生 AbortError）
      state.run();
      rejectors[2](new RequestError('CANCEL', '请求已取消'));
      await flushPromises();

      state.run();
      rejectors[3](new DOMException('The operation was aborted.', 'AbortError'));
      await flushPromises();

      // 作用域销毁后才失败
      state.run();
      scope.stop();
      rejectors[4](new RequestError(500, '迟到的失败'));
      await flushPromises();

      expect(rejectors).toHaveLength(5);
      expect(reportErrorMock).not.toHaveBeenCalled();
      expect(consoleErrorSpy).not.toHaveBeenCalled();
    });

    it('initialData 工厂在重拉时抛错按请求失败处理并上报，且不再发出请求', async () => {
      const initialDataFailure = new TypeError('initialData failed');
      let shouldThrow = false;
      const service = vi.fn(() => Promise.resolve(['ok']));

      const scope = effectScope();
      const state = scope.run(() => useAgRequest(service, {
        immediate: false,
        keepPreviousData: false,
        initialData: () => {
          if (shouldThrow) {
            throw initialDataFailure;
          }
          return [] as string[];
        },
      }))!;

      shouldThrow = true;
      state.run();
      await flushPromises();
      expect(service).not.toHaveBeenCalled();
      expect(state.error.value).toBe(initialDataFailure);
      expect(state.loading.value).toBe(false);
      expect(reportErrorMock).toHaveBeenCalledTimes(1);
      expect(reportErrorMock.mock.calls[0][0]).toBe(initialDataFailure);

      scope.stop();
    });

    it('运行环境不支持 reportError 时回退到 console.error', async () => {
      vi.stubGlobal('reportError', undefined);
      const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
      const codeError = new TypeError('transform failed');

      const scope = effectScope();
      const state = scope.run(() => useAgRequest(() => Promise.reject(codeError), { immediate: false }))!;
      state.run();
      await flushPromises();
      expect(consoleErrorSpy).toHaveBeenCalledTimes(1);
      expect(consoleErrorSpy.mock.calls[0][0]).toBe(codeError);

      scope.stop();
    });
  });
});
