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

import type { ComputedRef, MaybeRefOrGetter, ShallowRef, WatchOptions, WatchSource } from 'vue';
import RequestError from '@/services/http/lib/request-error';
import { runWithRequestSignal } from '@/services/http/lib/request-signal';
import { getApiErrorInfo } from '@/utils/error';

export type RequestConcurrencyMode = 'latest' | 'drop';

export type RequestService<TData, TParams extends unknown[] = []> = (
  ...args: TParams
) => Promise<TData>;

export type PollingIntervalResolver<TData, TInitial> = (
  data: TData | TInitial,
  error: unknown,
) => number | false;

export interface IUseAgRequestOptionsBase<
  TData,
  TParams extends unknown[] = [],
  TInitial = undefined,
> {
  /** 初始化时是否自动发起首次请求（受 enabled 门控）；默认 true */
  immediate?: boolean
  /** 条件门控：为 false 时阻断自动触发与轮询；从 false 转为 true 时自动拉取（当 immediate=true 或配置了 watch） */
  enabled?: MaybeRefOrGetter<boolean>
  /** 重新发起请求前是否保留上一次的 data；设为 false 时每次重拉前先恢复 initialData（轮询续拉除外），默认 true */
  keepPreviousData?: boolean
  /** 自动触发时监听的响应式依赖源（支持单个或数组） */
  watch?: WatchSource<unknown> | WatchSource<unknown>[]
  /** 透传给内部 watch 的选项（如 deep、flush） */
  watchOptions?: Pick<WatchOptions, 'deep' | 'flush'>
  /** 自动触发（immediate / watch / enabled 激活）或首次 refresh 时使用的默认参数 */
  defaultParams?: Readonly<NoInfer<TParams>> | (() => Readonly<NoInfer<TParams>>)
  /** 并发控制策略：latest（默认，新请求取消并覆盖旧请求）| drop（在途期间忽略重复触发，用于防连点提交） */
  concurrency?: RequestConcurrencyMode
  /** 防抖毫秒数（> 0 时对 run 与 watch 自动触发合并防抖） */
  debounceMs?: number
  /** 延迟展示 loading 的毫秒数（> 0 时快于阈值的请求不闪烁 loading） */
  loadingDelay?: number
  /** 串行轮询间隔（ms）：支持固定数值或按最新 (data, error) 动态返回间隔/false 自动停止 */
  pollingInterval?: number | PollingIntervalResolver<NoInfer<TData>, NoInfer<TInitial>>
  /** 标签页隐藏时是否继续轮询；默认 false（切后台暂停，切回可见自动恢复） */
  pollingWhenHidden?: boolean
  /** 轮询期间允许连续失败的最大次数；默认 0（首次失败即停止），成功后重置计数 */
  pollingMaxErrors?: number
  /** 每次真实发出请求前触发；回调内调用 cancel / reset 可阻止本次请求发出，抛错则按请求失败处理并上报 */
  onBefore?: (params: NoInfer<TParams>) => void
  /** 仅在最新有效请求成功时触发；同步抛错或返回被拒绝的 Promise 均单独上报，请求仍按成功处理 */
  onSuccess?: (data: NoInfer<TData>, params: NoInfer<TParams>) => void
  /**
   * 仅在最新有效请求失败时触发（被取消的过期请求不会触发）。
   * 提供后接口错误视为已处理；未提供且经 run / refresh / 自动触发吞掉拒绝时以 console.error 记录；
   * 代码错误（如 service 内的 TypeError）始终经 reportError 上报
   */
  onError?: (error: unknown, params: NoInfer<TParams>) => void
  /** 仅在最新有效请求结束时触发（被取消的过期请求不会触发） */
  onFinally?: (params: NoInfer<TParams>, data: NoInfer<TData> | NoInfer<TInitial>, error: unknown) => void
}

export interface IUseAgRequestOptionsWithInitial<
  TData,
  TParams extends unknown[] = [],
  TInitial = TData,
> extends IUseAgRequestOptionsBase<TData, TParams, TInitial> {
  /** 初始数据值或工厂函数（数组会浅复制隔离；对象或嵌套结构请传工厂函数 () => ({ ... })，避免原地修改污染 reset 初始值） */
  initialData: TInitial | (() => TInitial)
}

export interface IUseAgRequestOptionsWithoutInitial<
  TData,
  TParams extends unknown[] = [],
> extends IUseAgRequestOptionsBase<TData, TParams, undefined> {
  initialData?: undefined
}

export interface IUseAgRequestReturn<
  TData,
  TParams extends unknown[] = [],
  TInitial = undefined,
> {
  /**
   * 最新一次成功响应的数据。刻意暴露为可写 ShallowRef，便于业务在 onError 中清空或做局部回写
   * （后续新响应或 reset() 会覆盖该值）；其余派生状态均为只读 ComputedRef
   */
  data: ShallowRef<TData | TInitial>
  loading: ComputedRef<boolean>
  error: ComputedRef<unknown>
  polling: ComputedRef<boolean>
  params: ComputedRef<TParams | undefined>
  /** 触发请求（内部兜底异常，适合直接绑定事件或 watch，不产生未捕获拒绝） */
  run: (...args: TParams) => void
  /**
   * 触发请求并返回结果 Promise；被 drop 忽略、被新请求/取消取代或作用域已销毁时返回 undefined，真实错误原样抛出。
   * undefined 不代表写请求失败，请以是否抛错判断提交成败
   */
  runAsync: (...args: TParams) => Promise<TData | undefined>
  /** 复用最近一次参数（或 defaultParams）重新发起请求 */
  refresh: () => void
  /** 复用最近一次参数（或 defaultParams）重新发起请求并返回 Promise */
  refreshAsync: () => Promise<TData | undefined>
  /** 中止当前在途请求，清理防抖与轮询定时器并关闭 loading（保留当前 data） */
  cancel: () => void
  /** 中止请求并重置 data / error / params 为初始状态 */
  reset: () => void
  /** 手动停止后续串行轮询调度（不取消已发出的单次请求） */
  pausePolling: () => void
}

interface IPendingDebouncedCall<TData> {
  resolve: (value: TData | undefined) => void
  reject: (reason?: unknown) => void
}

const isInitialDataFactory = <T>(value: T | (() => T)): value is () => T => typeof value === 'function';

const resolveInitialData = <T>(initialData: T | (() => T) | undefined): T => {
  if (initialData === undefined) {
    return undefined as T;
  }
  if (isInitialDataFactory(initialData)) {
    return initialData();
  }
  // 数组字面量浅复制一份，避免调用方原地变更影响 reset 后的初始值
  if (Array.isArray(initialData)) {
    return [...initialData] as T;
  }
  return initialData;
};

const isDocumentHidden = () => typeof document !== 'undefined' && document.visibilityState === 'hidden';

const isCanceledError = (err: unknown) => (
  (err instanceof RequestError && err.code === 'CANCEL')
  || (err instanceof DOMException && err.name === 'AbortError')
);

/** HTTP 层只会以 RequestError 或后端错误体（普通对象）拒绝，其余 Error 均来自业务代码 */
const isCodeError = (err: unknown) => err instanceof Error && !(err instanceof RequestError);

/** 经浏览器全局 error 通道上报：控制台可见完整堆栈，后续接入前端监控时可直接收到 */
const reportToGlobal = (err: unknown) => {
  if (typeof globalThis.reportError === 'function') {
    globalThis.reportError(err);
    return;
  }
  // happy-dom 等非浏览器环境未实现 reportError
  console.error(err);
};

const isPromiseLike = (value: unknown): value is PromiseLike<unknown> => (
  (typeof value === 'object' || typeof value === 'function')
  && value !== null
  && typeof (value as { then?: unknown }).then === 'function'
);

/** 执行业务回调：同步抛错或返回被拒绝的 Promise 均属于代码错误，单独上报且不改变请求本身的成败 */
const invokeCallback = <T>(callback: () => T): T | undefined => {
  try {
    const result = callback();
    if (isPromiseLike(result)) {
      void Promise.resolve(result).catch(reportToGlobal);
    }
    return result;
  }
  catch (err: unknown) {
    reportToGlobal(err);
    return undefined;
  }
};

/**
 * 请求失败时按错误来源分流上报：
 * - 取消错误（CANCEL / AbortError）静默忽略；
 * - 代码错误始终经 reportError 上报：onError 通常只恢复界面，不代表问题已被发现；
 * - 接口错误仅在未提供 onError 且由 run / refresh / 自动触发吞掉拒绝时通过 console.error 记录，
 *   避免预期 4xx/5xx 响应触发全局 pageerror 或污染 JS 崩溃监控；runAsync 交由调用方自行处理。
 */
const reportRequestFailure = (err: unknown, hasErrorHandler: boolean, isSwallowedByHook: boolean) => {
  if (isCanceledError(err)) {
    return;
  }
  if (isCodeError(err)) {
    reportToGlobal(err);
    return;
  }
  if (hasErrorHandler || !isSwallowedByHook) {
    return;
  }
  // 后端错误体是普通对象，统一包装为 Error 以便在控制台查看堆栈与原始错误
  console.error(new Error(
    `[useAgRequest] 接口请求失败且未提供 onError：${getApiErrorInfo(err).message || '未知错误'}`,
    { cause: err },
  ));
};

export function useAgRequest<TData, TParams extends unknown[] = [], TInitial = TData>(
  service: RequestService<TData, TParams>,
  options: IUseAgRequestOptionsWithInitial<TData, TParams, TInitial>,
): IUseAgRequestReturn<TData, TParams, TInitial>;
export function useAgRequest<TData, TParams extends unknown[] = []>(
  service: RequestService<TData, TParams>,
  options?: IUseAgRequestOptionsWithoutInitial<TData, TParams>,
): IUseAgRequestReturn<TData, TParams, undefined>;

/**
 * 组件级轻量异步请求 Composable（不维护跨组件全局缓存）：
 * - 统一管理 data / loading / error / polling 状态；
 * - 内置序号 + AbortController 双向防竞态，支持 latest / drop 并发策略；
 * - 支持 enabled 门控、watch 自动触发、防抖、延迟 loading、条件串行轮询与作用域销毁自动清理；
 * - 统一上报代码错误与未处理的接口错误，业务侧无需重复打印日志。
 */
export function useAgRequest<TData, TParams extends unknown[] = [], TInitial = undefined>(
  service: RequestService<TData, TParams>,
  options: IUseAgRequestOptionsBase<TData, TParams, TInitial> & {
    initialData?: TInitial | (() => TInitial)
  } = {},
): IUseAgRequestReturn<TData, TParams, TInitial> {
  const {
    immediate = true,
    enabled = true,
    initialData,
    keepPreviousData = true,
    watch: watchSource,
    watchOptions,
    defaultParams,
    concurrency = 'latest',
    debounceMs = 0,
    loadingDelay = 0,
    pollingInterval = 0,
    pollingWhenHidden = false,
    pollingMaxErrors = 0,
    onBefore,
    onSuccess,
    onError,
    onFinally,
  } = options;

  const data = shallowRef<TData | TInitial>(resolveInitialData(initialData));
  const loading = shallowRef(false);
  const error = shallowRef<unknown>(null);
  const polling = shallowRef(false);
  const lastParams = shallowRef<TParams | undefined>(undefined);

  let disposed = false;
  let requestSeq = 0;
  let inFlightCount = 0;
  let hasActiveRequest = false;
  let activeController: AbortController | null = null;
  let debounceTimer: ReturnType<typeof setTimeout> | undefined;
  let loadingTimer: ReturnType<typeof setTimeout> | undefined;
  let pollingTimer: ReturnType<typeof setTimeout> | undefined;
  let pendingDebouncedCalls: IPendingDebouncedCall<TData>[] = [];
  let consecutivePollErrors = 0;
  let isPollingPausedByVisibility = false;
  let isPollingManuallyPaused = false;

  const resolveDefaultParams = (): TParams => {
    if (defaultParams === undefined) {
      return [] as unknown as TParams;
    }
    return (typeof defaultParams === 'function' ? defaultParams() : defaultParams) as TParams;
  };

  const clearLoadingTimer = () => {
    if (loadingTimer !== undefined) {
      clearTimeout(loadingTimer);
      loadingTimer = undefined;
    }
  };

  const setLoadingState = (nextLoading: boolean) => {
    clearLoadingTimer();
    if (!nextLoading) {
      loading.value = false;
      return;
    }
    if (loadingDelay > 0) {
      loadingTimer = setTimeout(() => {
        loadingTimer = undefined;
        if (!disposed && hasActiveRequest) {
          loading.value = true;
        }
      }, loadingDelay);
    }
    else {
      loading.value = true;
    }
  };

  // 取消等待中的防抖调用，对应的 runAsync 以 undefined 结束
  const clearDebounceTimer = () => {
    if (debounceTimer !== undefined) {
      clearTimeout(debounceTimer);
      debounceTimer = undefined;
    }
    const staleCalls = pendingDebouncedCalls;
    pendingDebouncedCalls = [];
    staleCalls.forEach(item => item.resolve(undefined));
  };

  const clearPollingTimer = () => {
    if (pollingTimer !== undefined) {
      clearTimeout(pollingTimer);
      pollingTimer = undefined;
    }
  };

  const pausePolling = () => {
    clearPollingTimer();
    polling.value = false;
    isPollingPausedByVisibility = false;
    isPollingManuallyPaused = true;
    consecutivePollErrors = 0;
  };

  const resolveNextPollingDelay = (
    currentData: TData | TInitial,
    currentError: unknown,
  ): number | false => {
    if (!pollingInterval || disposed || isPollingManuallyPaused || !toValue(enabled)) {
      return false;
    }
    if (currentError !== null && consecutivePollErrors > pollingMaxErrors) {
      return false;
    }
    // 间隔函数抛错时上报并停止轮询，不影响本次请求结果
    const nextInterval = typeof pollingInterval === 'function'
      ? invokeCallback(() => pollingInterval(currentData, currentError)) ?? false
      : pollingInterval;
    if (nextInterval === false || !Number.isFinite(nextInterval) || nextInterval <= 0) {
      return false;
    }
    return nextInterval;
  };

  const scheduleNextPoll = (seq: number, currentData: TData | TInitial, currentError: unknown) => {
    clearPollingTimer();
    const delay = resolveNextPollingDelay(currentData, currentError);
    if (delay === false) {
      polling.value = false;
      isPollingPausedByVisibility = false;
      return;
    }

    polling.value = true;
    if (!pollingWhenHidden && isDocumentHidden()) {
      isPollingPausedByVisibility = true;
      return;
    }

    isPollingPausedByVisibility = false;
    pollingTimer = setTimeout(() => {
      pollingTimer = undefined;
      if (disposed || seq !== requestSeq || !toValue(enabled)) {
        polling.value = false;
        return;
      }
      const nextArgs = lastParams.value ?? resolveDefaultParams();
      void execute(nextArgs, {
        fromPoll: true,
        swallowRejection: true,
      }).catch(() => undefined);
    }, delay);
  };

  const invokeService = (args: TParams, signal: AbortSignal): Promise<TData> => (
    runWithRequestSignal(signal, () => service(...args))
  );

  const execute = async (
    args: TParams,
    execOptions: {
      fromPoll?: boolean
      swallowRejection?: boolean
    } = {},
  ): Promise<TData | undefined> => {
    const { fromPoll = false, swallowRejection = false } = execOptions;
    if (disposed) {
      return undefined;
    }

    if (concurrency === 'drop' && hasActiveRequest) {
      return undefined;
    }

    // 手动或依赖触发的新请求先清空旧轮询定时器，确保同一份数据只保留一个串行轮询链
    clearPollingTimer();
    if (!fromPoll) {
      consecutivePollErrors = 0;
      isPollingPausedByVisibility = false;
      isPollingManuallyPaused = false;
    }

    if (concurrency === 'latest' && activeController) {
      activeController.abort();
      activeController = null;
    }

    const seq = ++requestSeq;
    const controller = new AbortController();
    activeController = controller;
    lastParams.value = args;
    error.value = null;

    hasActiveRequest = true;
    inFlightCount += 1;
    setLoadingState(true);

    let settledError: unknown = null;
    const isCurrent = () => !disposed && seq === requestSeq && !controller.signal.aborted;

    try {
      // 轮询续拉沿用上一轮数据，仅主动触发时按配置恢复初始值，避免每轮闪空
      if (!keepPreviousData && !fromPoll) {
        data.value = resolveInitialData(initialData);
      }
      onBefore?.(args);
      // onBefore 内可能已取消或发起了新请求，此时不再发出本次请求
      if (!isCurrent()) {
        return undefined;
      }
      const result = await invokeService(args, controller.signal);
      if (!isCurrent()) {
        return undefined;
      }
      data.value = result;
      consecutivePollErrors = 0;
      invokeCallback(() => onSuccess?.(result, args));
      return result;
    }
    catch (err: unknown) {
      if (!isCurrent()) {
        return undefined;
      }
      settledError = err;
      error.value = err;
      consecutivePollErrors += 1;
      reportRequestFailure(err, Boolean(onError), swallowRejection);
      invokeCallback(() => onError?.(err, args));
      throw err;
    }
    finally {
      inFlightCount = Math.max(0, inFlightCount - 1);
      if (activeController === controller) {
        activeController = null;
      }
      if (isCurrent()) {
        hasActiveRequest = false;
        setLoadingState(false);
        invokeCallback(() => onFinally?.(args, data.value, settledError));
        scheduleNextPoll(seq, data.value, settledError);
      }
      else if (inFlightCount === 0) {
        hasActiveRequest = false;
        // 所有在途请求已退出时兜底关闭 loading，防止被取消后残留转圈
        setLoadingState(false);
      }
    }
  };

  const invalidateInFlight = (): void => {
    requestSeq += 1;
    hasActiveRequest = false;
    if (activeController) {
      activeController.abort();
      activeController = null;
    }
    setLoadingState(false);
  };

  const runWithMode = (args: TParams, swallowRejection: boolean): Promise<TData | undefined> => {
    if (disposed) {
      return Promise.resolve(undefined);
    }
    // drop 模式下在途期间的重复调用直接忽略，避免配 debounceMs 时变成延迟的第二次提交
    if (concurrency === 'drop' && hasActiveRequest) {
      return Promise.resolve(undefined);
    }
    if (debounceMs > 0) {
      clearDebounceTimer();
      clearPollingTimer();
      // latest 模式下新防抖调用到来即失效并中止上一轮在途请求，避免防抖等待期内旧响应落盘
      if (concurrency === 'latest' && hasActiveRequest) {
        invalidateInFlight();
      }
      return new Promise<TData | undefined>((resolve, reject) => {
        pendingDebouncedCalls.push({
          resolve,
          reject,
        });
        debounceTimer = setTimeout(() => {
          debounceTimer = undefined;
          const calls = pendingDebouncedCalls;
          pendingDebouncedCalls = [];
          execute(args, { swallowRejection }).then(
            (result) => {
              calls.forEach(item => item.resolve(result));
            },
            (err) => {
              calls.forEach(item => item.reject(err));
            },
          );
        }, debounceMs);
      });
    }
    return execute(args, { swallowRejection });
  };

  const runAsync = (...args: TParams): Promise<TData | undefined> => runWithMode(args, false);

  const run = (...args: TParams): void => {
    // 需要上报的错误已在 execute 内处理，此处仅避免未捕获的 Promise 拒绝
    void runWithMode(args, true).catch(() => undefined);
  };

  const refreshAsync = (): Promise<TData | undefined> => {
    const nextArgs = lastParams.value ?? resolveDefaultParams();
    return runWithMode(nextArgs, false);
  };

  const refresh = (): void => {
    const nextArgs = lastParams.value ?? resolveDefaultParams();
    void runWithMode(nextArgs, true).catch(() => undefined);
  };

  const cancel = (): void => {
    invalidateInFlight();
    clearDebounceTimer();
    pausePolling();
  };

  const reset = (): void => {
    cancel();
    data.value = resolveInitialData(initialData);
    error.value = null;
    lastParams.value = undefined;
  };

  // --- 响应式依赖与门控联动开始 ---
  const normalizedWatchSources: WatchSource<unknown>[] = watchSource === undefined
    ? []
    : (Array.isArray(watchSource) ? watchSource : [watchSource]);
  const enabledRef = toRef(enabled);
  const autoTriggerAllowed = immediate || normalizedWatchSources.length > 0;

  if (normalizedWatchSources.length > 0 || typeof enabled === 'function' || isRef(enabled)) {
    // Vue 3 多源 watch 首次回调传入的 previousValues 为空数组 [] 而非 undefined，须以独立标志识别首次触发
    let isFirstWatchCall = true;
    watch(
      [enabledRef, ...normalizedWatchSources],
      ([nextEnabled], previousValues) => {
        const isFirstCall = isFirstWatchCall;
        isFirstWatchCall = false;
        const prevEnabled = isFirstCall ? undefined : previousValues?.[0];
        if (!nextEnabled) {
          // 门控由开变关时自动中止在途请求与轮询，防止旧条件响应晚到回写；已关闭期间的依赖变化不影响手动 run
          if (prevEnabled !== false) {
            cancel();
          }
          return;
        }
        const becameEnabled = prevEnabled === false;
        if (isFirstCall && !immediate) {
          return;
        }
        if (becameEnabled && !autoTriggerAllowed) {
          return;
        }
        const args = resolveDefaultParams();
        // 首次触发或从禁用恢复为启用时立即拉取，后续依赖变动按 debounceMs 防抖
        if (isFirstCall || becameEnabled) {
          clearDebounceTimer();
          void execute(args, { swallowRejection: true }).catch(() => undefined);
        }
        else {
          run(...args);
        }
      },
      {
        ...watchOptions,
        immediate: true,
      },
    );
  }
  else if (immediate && enabledRef.value) {
    void execute(resolveDefaultParams(), { swallowRejection: true }).catch(() => undefined);
  }
  // --- 响应式依赖与门控联动结束 ---

  // --- 后台标签页暂停/恢复串行轮询开始 ---
  const handleVisibilityChange = () => {
    if (disposed || !pollingInterval || pollingWhenHidden) {
      return;
    }
    if (isDocumentHidden()) {
      if (polling.value) {
        clearPollingTimer();
        isPollingPausedByVisibility = true;
      }
      return;
    }
    // 仅看最新请求是否在途：已被取代但不响应中止的旧请求不应阻塞轮询恢复
    if (isPollingPausedByVisibility && toValue(enabled) && !hasActiveRequest) {
      isPollingPausedByVisibility = false;
      const nextArgs = lastParams.value ?? resolveDefaultParams();
      void execute(nextArgs, {
        fromPoll: true,
        swallowRejection: true,
      }).catch(() => undefined);
    }
  };

  if (pollingInterval && !pollingWhenHidden && typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', handleVisibilityChange);
  }
  // --- 后台标签页暂停/恢复串行轮询结束 ---

  onScopeDispose(() => {
    disposed = true;
    cancel();
    if (typeof document !== 'undefined') {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    }
  });

  return {
    data,
    loading: computed(() => loading.value),
    error: computed(() => error.value),
    polling: computed(() => polling.value),
    params: computed(() => lastParams.value),
    run,
    runAsync,
    refresh,
    refreshAsync,
    cancel,
    reset,
    pausePolling,
  };
}
