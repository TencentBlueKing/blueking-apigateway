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

import { cloneDeep } from 'lodash-es';
import type { TableRowData } from '@blueking/tdesign-ui';
import { filterSimpleEmpty } from '@/utils/filter-empty-values';
import type { ITablePagination, ITableQuery, TableApiMethod, TablePage, TableRow } from './types';

const INITIAL_LOCAL_LOADING_TIMEOUT_MS = 1000;
const LOCAL_PAGE_CHANGE_LOADING_MS = 150;

const buildPageSizeOptions = (pageSize: number) =>
  [...new Set([10, 20, 50, 100, pageSize])].sort((left, right) => left - right);

interface ITableDataSourceOptions<TRow extends TableRowData = TableRowData> {
  sourceRows: Ref<TRow[]>
  apiMethod: () => TableApiMethod<TRow> | undefined
  localPage: () => boolean
  immediate: () => boolean
  externalLoading: () => boolean | undefined
  tableRowKey: () => string
  isExistUniqueKey: () => boolean
  initialPageSize: number
  prepareInitialPageSize?: () => number | undefined
  onPageChange: (page: TablePage) => void
  onRequestDone: () => void
}

// 展开、溢出提示等交互可以修改渲染行。嵌套字段在首次读取时复制，父页面修改原字段后再重新取值。
const createRenderRow = <TRow extends TableRowData>(sourceRow: TRow): TableRow<TRow> => {
  const renderRow: Record<string, unknown> = { ...sourceRow };
  for (const [field, sourceValue] of Object.entries(renderRow)) {
    if (!sourceValue || typeof sourceValue !== 'object') continue;
    const fieldSnapshot = computed(() => cloneDeep(sourceValue));
    Object.defineProperty(renderRow, field, {
      enumerable: true,
      configurable: true,
      get: () => fieldSnapshot.value,
      set: (localValue) => {
        // 插槽显式替换字段（例如展开行的资源列表）后，这份渲染行使用它自己的值。
        Object.defineProperty(renderRow, field, {
          value: localValue,
          enumerable: true,
          writable: true,
          configurable: true,
        });
      },
    });
  }
  return reactive(renderRow) as TableRow<TRow>;
};

export const useTableDataSource = <TRow extends TableRowData = TableRowData>(
  options: ITableDataSourceOptions<TRow>,
) => {
  const { sourceRows, initialPageSize } = options;
  const dataMode = computed(() => {
    if (options.localPage()) return 'local';
    return options.apiMethod() ? 'remote' : 'static';
  });
  const rowKeyField = computed(() => options.isExistUniqueKey() ? options.tableRowKey() : 'tempUniqueId');
  const sourceRowList = computed(() => Array.isArray(sourceRows.value) ? sourceRows.value : []);
  // 列表排序或过滤后复用同一输入行的渲染状态。输入行的顶层字段变化时只重建对应的渲染行。
  const renderRowBySource = new WeakMap<TRow, ComputedRef<TableRow<TRow>>>();
  const renderRows = computed<TableRow<TRow>[]>(() => sourceRowList.value.map((sourceRow) => {
    if (!sourceRow || typeof sourceRow !== 'object') return sourceRow as TableRow<TRow>;
    let cachedRow = renderRowBySource.get(sourceRow);
    if (!cachedRow) {
      cachedRow = computed(() => createRenderRow(sourceRow));
      renderRowBySource.set(sourceRow, cachedRow);
    }
    return cachedRow.value;
  }));
  const pagination = reactive<ITablePagination>({
    current: 1,
    pageSize: initialPageSize,
    total: 0,
    theme: 'default',
    pageSizeOptions: buildPageSizeOptions(initialPageSize),
  });
  let isPageSizeLocked = false;
  let hasRemoteFetched = false;
  const applyInitialPageSize = (nextPageSize: number) => {
    if (isPageSizeLocked || !Number.isFinite(nextPageSize) || nextPageSize < 1) return;
    const normalized = Math.floor(nextPageSize);
    if (pagination.pageSize === normalized) return;
    pagination.pageSize = normalized;
    pagination.pageSizeOptions = buildPageSizeOptions(normalized);
    if (dataMode.value === 'local') {
      const lastPage = Math.max(1, Math.ceil(sourceRowList.value.length / pagination.pageSize));
      pagination.current = Math.min(pagination.current, lastPage);
    }
  };
  const getPageQuery = () => ({
    offset: (pagination.current - 1) * pagination.pageSize,
    limit: pagination.pageSize,
  });

  const remoteLoading = ref(false);
  const remoteError = shallowRef<Error | Record<string, unknown> | undefined>(undefined);
  const remoteParams = shallowRef<ITableQuery[]>([]);
  let remoteRequestSeq = 0;

  const cancelRemoteRequest = () => {
    remoteRequestSeq += 1;
    remoteLoading.value = false;
  };

  const runRemoteRequest = async (query: ITableQuery) => {
    remoteRequestSeq += 1;
    const requestSeq = remoteRequestSeq;
    remoteLoading.value = true;
    remoteError.value = undefined;
    // 在请求发起前同步记录查询参数，确保在途筛选期间翻页仍能沿用当前筛选条件。
    remoteParams.value = [query];

    let result: Awaited<ReturnType<TableApiMethod<TRow>>> | undefined;
    try {
      result = await options.apiMethod()?.(query);
    }
    catch (error: unknown) {
      if (requestSeq !== remoteRequestSeq) return;
      remoteLoading.value = false;
      remoteError.value = error instanceof Error || (typeof error === 'object' && error !== null)
        ? error as Error | Record<string, unknown>
        : new Error(String(error));
      if (dataMode.value !== 'remote') return;
      sourceRows.value = [];
      pagination.total = 0;
      console.error(error);
      return;
    }

    if (requestSeq !== remoteRequestSeq) return;
    remoteLoading.value = false;
    if (!result || dataMode.value !== 'remote') return;
    // 业务页面通过 v-model 补充行字段，先复制一次以保护请求层缓存的响应。
    const fetchedRows = cloneDeep(result.results ?? []) as TableRow<TRow>[];
    if (!options.isExistUniqueKey()) {
      fetchedRows.forEach((row, index) => {
        row.tempUniqueId = `row_${row[options.tableRowKey()]}_${index}_${Math.random().toString(36).slice(2)}`;
      });
    }
    pagination.total = result.count ?? 0;
    sourceRows.value = fetchedRows;
    options.onRequestDone();
  };

  const fetchData = (filters: object = {}, { resetPage = false } = {}) => {
    if (dataMode.value !== 'remote') return;
    if (!isPageSizeLocked) {
      const prepared = options.prepareInitialPageSize?.();
      if (prepared !== undefined) applyInitialPageSize(prepared);
      isPageSizeLocked = true;
    }
    hasRemoteFetched = true;
    if (resetPage) pagination.current = 1;
    void runRemoteRequest({
      ...filterSimpleEmpty(filters),
      ...getPageQuery(),
    });
  };
  const refresh = () => {
    if (dataMode.value !== 'remote') return;
    if (!hasRemoteFetched) {
      fetchData();
      return;
    }
    const [lastQuery] = remoteParams.value;
    void runRemoteRequest(lastQuery ?? getPageQuery());
  };

  const localLoading = ref(false);
  let localLoadingTimer: ReturnType<typeof setTimeout>;
  const stopLocalLoading = () => {
    clearTimeout(localLoadingTimer);
    localLoading.value = false;
  };
  const showLocalLoading = (durationMs: number) => {
    clearTimeout(localLoadingTimer);
    localLoading.value = true;
    localLoadingTimer = setTimeout(stopLocalLoading, durationMs);
  };

  // PrimaryTable 负责本地分页。删除末页最后一条数据时，这里把页码拉回最后一个有效页。
  watch([sourceRowList, () => sourceRowList.value.length, dataMode], ([, rowCount, currentMode], previous) => {
    stopLocalLoading();
    if (currentMode === 'local') {
      pagination.total = rowCount;
      const lastPage = Math.max(1, Math.ceil(rowCount / pagination.pageSize));
      pagination.current = Math.min(pagination.current, lastPage);
      // 外部重新注入数据时，遮罩只覆盖本轮渲染。immediate 的首次回调没有旧值。
      if (previous.length) showLocalLoading(0);
    }
    else if (currentMode === 'static') {
      pagination.total = 0;
    }
  }, { immediate: true });

  const setPagination = ({ current, pageSize }: TablePage) => {
    isPageSizeLocked = true;
    pagination.current = current;
    pagination.pageSize = pageSize;
    // 外部恢复自定义条数（如从详情页返回原分页）时，重建为「标准选项 + 当前值」，避免下拉选项缺失或堆积多个非标准条数。
    if (!pagination.pageSizeOptions.includes(pageSize)) {
      pagination.pageSizeOptions = buildPageSizeOptions(pageSize);
    }
    if (dataMode.value === 'remote') {
      // 请求开始时已同步记录参数，因此在筛选请求尚未返回时翻页也能沿用该筛选；
      // immediate=false 首次请求前 remoteParams 为空数组，解构结果为 undefined。
      const [lastQuery] = remoteParams.value;
      fetchData(lastQuery);
    }
    if (dataMode.value === 'local') showLocalLoading(LOCAL_PAGE_CHANGE_LOADING_MS);
    options.onPageChange({
      current,
      pageSize,
    });
  };

  const setPaginationTheme = ({ theme, showPageSize = true }: {
    theme: 'default' | 'simple'
    showPageSize?: boolean
  }) => {
    pagination.theme = theme;
    pagination.showPageSize = showPageSize;
  };

  if (dataMode.value === 'local' && !sourceRowList.value.length) {
    showLocalLoading(INITIAL_LOCAL_LOADING_TIMEOUT_MS);
  }

  onScopeDispose(() => {
    stopLocalLoading();
    cancelRemoteRequest();
  });

  watch(dataMode, () => {
    cancelRemoteRequest();
    remoteError.value = undefined;
  });

  onMounted(() => {
    if (options.immediate()) fetchData();
  });

  const tableLoading = computed(() => {
    if (options.externalLoading()) return true;
    if (dataMode.value === 'local') return localLoading.value;
    return dataMode.value === 'remote' && remoteLoading.value;
  });

  return {
    renderRows,
    rowKeyField,
    pagination,
    tableLoading,
    // AgTableEmpty 按请求参数区分“暂无数据”和“搜索结果为空”。切走远程模式时使用当前数据源的空态。
    requestParams: computed(() => dataMode.value === 'remote' ? remoteParams.value : []),
    requestError: computed(() => dataMode.value === 'remote' ? remoteError.value : undefined),
    fetchData,
    refresh,
    setPagination,
    setPaginationTheme,
    resetPaginationTheme: () => setPaginationTheme({ theme: 'default' }),
    applyInitialPageSize,
  };
};
