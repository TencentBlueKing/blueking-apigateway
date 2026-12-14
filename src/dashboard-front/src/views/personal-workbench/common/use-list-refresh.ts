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

import type { Ref } from 'vue';
import { usePersonalWorkbench } from '@/stores/usePersonalWorkbench';

// 表格刷新联动：初始数据就绪（getMyPendingData 完成）后才发首次列表请求，确保使用最终 tab 对应的接口；
// 手动/自动切换 tab 时同样统一触发刷新。三个列表页共用，避免重复书写 watch
export function usePersonalWorkbenchListRefresh(
  tableCom: Ref<{ handleClearFilter: () => void } | null>,
) {
  const workbenchStore = usePersonalWorkbench();

  watch(
    () => workbenchStore.isWorkbenchDataReady && workbenchStore.personalWorkbenchTab,
    (readyTab) => {
      if (!readyTab) {
        return;
      }
      nextTick(() => {
        tableCom.value?.handleClearFilter();
      });
    },
    { immediate: true },
  );
}
