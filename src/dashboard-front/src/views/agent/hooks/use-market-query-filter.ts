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

import { debounce } from 'lodash-es';
import type { LocationQueryRaw, LocationQueryValue } from 'vue-router';

export interface IMarketQueryFilterField<T extends string = string> {
  /** 筛选值；ref 上的初始值即默认值，默认值不写入 URL */
  value: Ref<T>
  /** URL 允许的取值；集合外的值（手改地址、过期分享链接）回退默认值并从地址栏移除 */
  allowed?: readonly T[]
  /** 高频输入（关键词等）写入 URL 时走防抖；离散条件（来源、排序、分类）立即写入 */
  debounce?: boolean
}

export interface IUseMarketQueryFilterOptions {
  /** 防抖间隔，仅作用于 debounce 为 true 的字段 */
  debounceDelay?: number
}

export interface IUseMarketQueryFilterResult {
  /** 立即落盘待写入的筛选条件（同时取消防抖），跳转详情前调用可避免状态丢失 */
  flushQuery: () => Promise<void>
}

/**
 * 市场页（当前为 Skill 市场，MCP 市场如后续接入同样适用）筛选条件与 URL query 的双向同步。
 * 列表与详情是两条独立路由，从详情返回时列表页会重新挂载，
 * 只有把筛选条件写进 URL，返回后才能恢复关键词、分类与来源 tab（同时让地址可复制、可刷新还原）。
 * @param fields query 字段名到筛选字段描述（值、允许取值、是否防抖）的映射
 */
export const useMarketQueryFilter = (
  fields: Record<string, IMarketQueryFilterField>,
  options: IUseMarketQueryFilterOptions = {},
): IUseMarketQueryFilterResult => {
  const { debounceDelay = 300 } = options;
  const route = useRoute();
  const router = useRouter();
  // 记下挂载时的路由名：防抖窗口内跳走（如点了卡片进详情）后不能再把条件写到目标页的 URL 上
  const routeName = route.name;

  const entries = Object.entries(fields);
  const defaults = Object.fromEntries(
    entries.map(([key, field]) => [key, field.value.value]),
  );

  // URL 是外部输入：只有非空字符串且命中允许取值才算合法，其余一律视为未携带
  const isUrlValueAccepted = (
    field: IMarketQueryFilterField,
    value: LocationQueryValue | LocationQueryValue[],
  ): value is string => (
    typeof value === 'string'
    && Boolean(value)
    && (!field.allowed || field.allowed.includes(value))
  );

  // 首屏（含从详情返回）按 URL 回填；URL 未携带或携带非法值的字段保留 ref 上的默认值
  entries.forEach(([key, field]) => {
    const value = route.query[key];
    if (isUrlValueAccepted(field, value)) {
      field.value.value = value;
    }
  });

  const syncQuery = async () => {
    // 已经跳到别的页面：禁止把本页条件写到目标页的 URL 上
    if (route.name !== routeName) return;
    const nextQuery: LocationQueryRaw = { ...route.query };
    let changed = false;
    entries.forEach(([key, field]) => {
      const value = field.value.value;
      if (value === defaults[key]) {
        // 默认条件不写入 URL，地址栏才会保持干净；回退默认值的非法参数也在这里被清掉
        if (nextQuery[key] !== undefined) {
          delete nextQuery[key];
          changed = true;
        }
        return;
      }
      if (nextQuery[key] !== value) {
        nextQuery[key] = value;
        changed = true;
      }
    });
    if (changed) {
      await router.replace({ query: nextQuery });
    }
  };

  const valuesOf = (keys: string[]) => keys.map(key => fields[key].value.value).join('\u0001');

  const debouncedKeys = entries.filter(([, field]) => field.debounce).map(([key]) => key);
  const immediateKeys = entries.filter(([, field]) => !field.debounce).map(([key]) => key);

  const syncQueryLater = debounce(() => void syncQuery(), debounceDelay);
  // 离散条件立即写入：改完马上点进详情时，取消挂载前的防抖也不会丢状态
  const syncQueryNow = () => void syncQuery();

  if (debouncedKeys.length) {
    watch(() => valuesOf(debouncedKeys), syncQueryLater);
  }

  if (immediateKeys.length) {
    watch(() => valuesOf(immediateKeys), syncQueryNow);
  }

  // 挂载后统一写一次：清掉地址里的默认值与非法参数，保证复制出去的地址是干净的
  onMounted(() => void syncQuery());

  const flushQuery = async () => {
    syncQueryLater.cancel();
    await syncQuery();
  };

  onUnmounted(() => {
    syncQueryLater.cancel();
  });

  return { flushQuery };
};
