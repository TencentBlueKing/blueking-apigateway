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
import { getPendingCount } from '@/services/source/me/workbench';
import type { ITabKey } from '@/types/personal-workbench.ts';

interface IPersonalWorkbenchState {
  personalWorkbenchTab: ITabKey
  pendingCount: number
  isExistPending: boolean
  isWorkbenchDataReady: boolean
}

export const usePersonalWorkbench = defineStore('usePersonalWorkbench', {
  state: (): IPersonalWorkbenchState => ({
    // tab 切换选项
    personalWorkbenchTab: 'gateway',
    // 我的待办待审批总数（API 网关 + MCP Server）
    pendingCount: 0,
    // 我的待办是否存在需要审批数据
    isExistPending: true,
    // 初始待办数据是否已确定（getMyPendingData 完成后置 true，表格首次请求应在其后发出，避免用未定的 tab 调错接口）
    isWorkbenchDataReady: false,
  }),
  actions: {
    // 获取我的待办数量（网关、MCP 及合计）
    async getMyPendingData() {
      try {
        const res = await getPendingCount();
        const { mcp_servers = 0, gateways = 0, total = 0 } = res ?? {};
        this.pendingCount = total || gateways + mcp_servers;
        this.isExistPending = this.pendingCount > 0;
        // 网关没有待办而 MCP 有时，默认切到 MCP 选项
        if (gateways < 1 && mcp_servers > 0) {
          this.personalWorkbenchTab = 'mcp';
        }
      }
      catch {
        this.pendingCount = 0;
        this.isExistPending = false;
      }
      finally {
        // 初始数据已确定，页面据此发起首次列表请求（此时 tab 为最终值）
        this.isWorkbenchDataReady = true;
      }
    },
    // 重置到网关选项
    resetPersonalWorkbenchTab() {
      this.personalWorkbenchTab = 'gateway';
    },
  },
});
