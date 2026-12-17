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
import { describe, expect, it, vi } from 'vitest';
import type { ICountAndResults } from '@/services/types/utils';
import type { ITableQuery, TableApiMethod } from '../types';
import { useTableDataSource } from '../use-table-data-source';

interface IDemoRow {
  id: number
  name: string
}

interface IDeferred<T> {
  promise: Promise<T>
  resolve: (value: T) => void
  reject: (reason?: unknown) => void
}

const createDeferred = <T>(): IDeferred<T> => {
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

const flushMicrotasks = async () => {
  await Promise.resolve();
  await nextTick();
};

describe('useTableDataSource', () => {
  it('并发请求竞态：后发起的请求生效，过期请求的成功或失败响应不会覆盖新数据与 loading 状态', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const sourceRows = ref<IDemoRow[]>([]);
    const onRequestDone = vi.fn();
    const first = createDeferred<ICountAndResults<IDemoRow>>();
    const second = createDeferred<ICountAndResults<IDemoRow>>();
    const third = createDeferred<ICountAndResults<IDemoRow>>();
    const queue = [first, second, third];
    const queries: ITableQuery[] = [];

    const scope = effectScope();
    const ds = scope.run(() => useTableDataSource<IDemoRow>({
      sourceRows,
      apiMethod: () => (query) => {
        queries.push(query);
        return queue.shift()!.promise;
      },
      localPage: () => false,
      immediate: () => false,
      externalLoading: () => undefined,
      tableRowKey: () => 'id',
      isExistUniqueKey: () => true,
      initialPageSize: 10,
      onPageChange: () => undefined,
      onRequestDone,
    }))!;

    ds.fetchData({ search: 'old' });
    expect(ds.tableLoading.value).toBe(true);
    expect(ds.requestParams.value).toEqual([
      {
        search: 'old',
        offset: 0,
        limit: 10,
      },
    ]);

    // 请求 1 尚未返回时发起请求 2
    ds.fetchData({ search: 'new' });
    expect(ds.tableLoading.value).toBe(true);
    expect(ds.requestParams.value).toEqual([
      {
        search: 'new',
        offset: 0,
        limit: 10,
      },
    ]);

    // 请求 1 迟到成功，不应覆盖状态或提前结束 loading
    first.resolve({
      count: 1,
      results: [
        {
          id: 1,
          name: 'stale',
        },
      ],
    });
    await flushMicrotasks();
    expect(ds.tableLoading.value).toBe(true);
    expect(sourceRows.value).toEqual([]);
    expect(onRequestDone).not.toHaveBeenCalled();

    // 请求 2 成功返回后生效
    second.resolve({
      count: 1,
      results: [
        {
          id: 2,
          name: 'fresh',
        },
      ],
    });
    await flushMicrotasks();
    expect(ds.tableLoading.value).toBe(false);
    expect(ds.requestError.value).toBeUndefined();
    expect(sourceRows.value).toEqual([
      {
        id: 2,
        name: 'fresh',
      },
    ]);
    expect(ds.pagination.total).toBe(1);
    expect(onRequestDone).toHaveBeenCalledTimes(1);

    // 发起请求 3 后立即销毁作用域，请求 3 后续 reject 不应污染状态或打印错误
    ds.fetchData({ search: 'disposed' });
    expect(ds.tableLoading.value).toBe(true);
    scope.stop();
    expect(ds.tableLoading.value).toBe(false);

    third.reject(new Error('late failure'));
    await flushMicrotasks();
    expect(ds.requestError.value).toBeUndefined();
    expect(sourceRows.value).toEqual([
      {
        id: 2,
        name: 'fresh',
      },
    ]);
    expect(errorSpy).not.toHaveBeenCalled();
    expect(queries).toHaveLength(3);
  });

  it('请求失败后支持 refresh 沿用筛选条件重试并清除错误态，切换模式时自动取消在途请求与错误态', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const sourceRows = ref<IDemoRow[]>([]);
    const localPage = ref(false);
    const queries: ITableQuery[] = [];
    let attempt = 0;
    const retryDeferred = createDeferred<ICountAndResults<IDemoRow>>();
    const lateInFlight = createDeferred<ICountAndResults<IDemoRow>>();

    const apiMethod: TableApiMethod<IDemoRow> = (query) => {
      queries.push(query);
      attempt += 1;
      if (attempt === 1) {
        return Promise.reject(new Error('network error'));
      }
      if (attempt === 2) {
        return retryDeferred.promise;
      }
      return lateInFlight.promise;
    };

    const scope = effectScope();
    const ds = scope.run(() => useTableDataSource<IDemoRow>({
      sourceRows,
      apiMethod: () => apiMethod,
      localPage: () => localPage.value,
      immediate: () => false,
      externalLoading: () => undefined,
      tableRowKey: () => 'id',
      isExistUniqueKey: () => true,
      initialPageSize: 20,
      onPageChange: () => undefined,
      onRequestDone: () => undefined,
    }))!;

    ds.fetchData({ search: 'gateway' });
    await flushMicrotasks();
    expect(ds.tableLoading.value).toBe(false);
    expect(ds.requestError.value).toBeInstanceOf(Error);
    expect(sourceRows.value).toEqual([]);

    // refresh 发起重试时立即清空陈旧错误态，并沿用上次查询参数
    ds.refresh();
    expect(ds.tableLoading.value).toBe(true);
    expect(ds.requestError.value).toBeUndefined();
    retryDeferred.resolve({
      count: 1,
      results: [
        {
          id: 10,
          name: 'recovered',
        },
      ],
    });
    await flushMicrotasks();
    expect(queries[1]).toEqual(queries[0]);
    expect(ds.requestError.value).toBeUndefined();
    expect(sourceRows.value).toEqual([
      {
        id: 10,
        name: 'recovered',
      },
    ]);

    // 发起新请求后切到本地模式，自动取消在途请求，过期结果不覆盖本地数据
    ds.fetchData({ search: 'pending-before-switch' });
    expect(ds.tableLoading.value).toBe(true);
    localPage.value = true;
    await flushMicrotasks();
    expect(ds.requestParams.value).toEqual([]);
    expect(ds.requestError.value).toBeUndefined();

    lateInFlight.resolve({
      count: 1,
      results: [
        {
          id: 99,
          name: 'should-be-ignored',
        },
      ],
    });
    await flushMicrotasks();
    expect(sourceRows.value).toEqual([
      {
        id: 10,
        name: 'recovered',
      },
    ]);

    scope.stop();
  });

  it('immediate=false 首次调用 refresh 触发初始页大小准备，且在途筛选期间翻页沿用筛选条件', async () => {
    const sourceRows = ref<IDemoRow[]>([]);
    const queries: ITableQuery[] = [];
    const prepareInitialPageSize = vi.fn(() => 25);
    const onPageChange = vi.fn();
    const first = createDeferred<ICountAndResults<IDemoRow>>();
    const filtered = createDeferred<ICountAndResults<IDemoRow>>();
    const paged = createDeferred<ICountAndResults<IDemoRow>>();
    const queue = [first, filtered, paged];

    const scope = effectScope();
    const ds = scope.run(() => useTableDataSource<IDemoRow>({
      sourceRows,
      apiMethod: () => (query) => {
        queries.push(query);
        return queue.shift()!.promise;
      },
      localPage: () => false,
      immediate: () => false,
      externalLoading: () => undefined,
      tableRowKey: () => 'id',
      isExistUniqueKey: () => true,
      initialPageSize: 10,
      prepareInitialPageSize,
      onPageChange,
      onRequestDone: () => undefined,
    }))!;

    // 首次 refresh 走 fetchData 兜底，应用 prepareInitialPageSize 返回的页大小
    ds.refresh();
    expect(prepareInitialPageSize).toHaveBeenCalledTimes(1);
    expect(ds.pagination.pageSize).toBe(25);
    expect(queries[0]).toEqual({
      offset: 0,
      limit: 25,
    });
    first.resolve({
      count: 60,
      results: [
        {
          id: 1,
          name: 'first',
        },
      ],
    });
    await flushMicrotasks();

    // 发起筛选请求且尚未返回时翻页，新请求应保留筛选条件并更新 offset / limit
    ds.fetchData({
      keyword: 'api',
      status: 'active',
    }, { resetPage: true });
    expect(queries[1]).toEqual({
      keyword: 'api',
      status: 'active',
      offset: 0,
      limit: 25,
    });

    ds.setPagination({
      current: 2,
      pageSize: 50,
    });
    expect(onPageChange).toHaveBeenCalledWith({
      current: 2,
      pageSize: 50,
    });
    expect(queries[2]).toEqual({
      keyword: 'api',
      status: 'active',
      offset: 50,
      limit: 50,
    });

    paged.resolve({
      count: 60,
      results: [
        {
          id: 2,
          name: 'page-2',
        },
      ],
    });
    await flushMicrotasks();
    expect(sourceRows.value).toEqual([
      {
        id: 2,
        name: 'page-2',
      },
    ]);

    scope.stop();
  });

  it('onRequestDone 回调抛错不会被误判为请求失败，不清空已拉取的表格数据与分页总数', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const sourceRows = ref<IDemoRow[]>([]);
    const consumerError = new Error('consumer listener error');
    const unhandled: unknown[] = [];
    const nodeProcess = (globalThis as {
      process?: {
        on: (event: string, listener: (reason: unknown) => void) => void
        off: (event: string, listener: (reason: unknown) => void) => void
      }
    }).process;
    const onUnhandled = (reason: unknown) => {
      unhandled.push(reason);
    };
    nodeProcess?.on('unhandledRejection', onUnhandled);

    const scope = effectScope();
    try {
      const ds = scope.run(() => useTableDataSource<IDemoRow>({
        sourceRows,
        apiMethod: () => () => Promise.resolve({
          count: 1,
          results: [
            {
              id: 7,
              name: 'ok',
            },
          ],
        }),
        localPage: () => false,
        immediate: () => false,
        externalLoading: () => undefined,
        tableRowKey: () => 'id',
        isExistUniqueKey: () => true,
        initialPageSize: 10,
        onPageChange: () => undefined,
        onRequestDone: () => {
          throw consumerError;
        },
      }))!;

      ds.fetchData();
      await flushMicrotasks();
      await new Promise(resolve => setTimeout(resolve, 0));

      expect(ds.tableLoading.value).toBe(false);
      expect(ds.requestError.value).toBeUndefined();
      expect(ds.pagination.total).toBe(1);
      expect(sourceRows.value).toEqual([
        {
          id: 7,
          name: 'ok',
        },
      ]);
      expect(errorSpy).not.toHaveBeenCalled();
      expect(unhandled).toEqual([consumerError]);
    }
    finally {
      nodeProcess?.off('unhandledRejection', onUnhandled);
      scope.stop();
    }
  });
});
