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

import { defineStore } from 'pinia';
import {
  type IToggleStatus,
  handleToggleCollapse,
  handleTraceTreeGroup,
  transformTraceTree,
} from '@/utils/trace';
import type { DirectionType, ISpan, ITraceTree } from '@/types/trace';
import type { ITraceLog } from '@/types/observability';

export const useTrace = defineStore('useTrace', () => {
  const traceLoading = ref(false); // trace 详情 loading
  const traceTree = shallowRef<ITraceTree>({ spans: [] }); // 当前展示的 trace 数据
  const spanGroupTree = shallowRef<ISpan[]>([]); // 基于 traceTree 折叠展示的 span tree
  const ellipsisDirection = ref<DirectionType>('ltr'); // 省略号头部/尾部显示
  const traceViewFilters = ref<string[]>(['duration']); // 工具栏过滤 span 条件
  const activeSpan = ref(''); // 全局唯一的 activeSpan
  const logActiveTab = ref('gateway_upstream');

  /** 更新 trace detail loading */
  function setTraceLoading(v: boolean) {
    traceLoading.value = v;
  }

  /** 更新 trace 调用链日志 tab 选项 */
  function setTraceLogTab(tab: string) {
    logActiveTab.value = tab;
  }

  /** 跨应用信息设置 */
  function setMcpTraceInfo(data: ITraceLog) {
    traceTree.value = transformTraceTree(data) as unknown as ITraceTree;
    spanGroupTree.value = handleTraceTreeGroup(traceTree.value?.spans ?? []);
  }

  const setActiveSpan = (spanKey: string) => {
    activeSpan.value = spanKey;
  };

  /** 切换瀑布图节点折叠状态 */
  function updateSpanGroupCollapse(groupID: string, status: IToggleStatus) {
    const nextSpans = handleToggleCollapse(traceTree.value.spans, groupID, status);
    traceTree.value = {
      ...traceTree.value,
      spans: nextSpans,
    };
    spanGroupTree.value = handleTraceTreeGroup(nextSpans);
  }

  function $reset() {
    traceLoading.value = false;
    traceTree.value = { spans: [] };
    spanGroupTree.value = [];
    ellipsisDirection.value = 'ltr';
    traceViewFilters.value = ['duration'];
    activeSpan.value = '';
    logActiveTab.value = 'gateway_upstream';
  }

  return {
    traceLoading,
    traceTree,
    spanGroupTree,
    ellipsisDirection,
    traceViewFilters,
    activeSpan,
    logActiveTab,
    setTraceLoading,
    setMcpTraceInfo,
    updateSpanGroupCollapse,
    setActiveSpan,
    setTraceLogTab,
    $reset,
  };
});
