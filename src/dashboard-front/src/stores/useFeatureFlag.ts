/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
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

import { getFeatureFlags } from '@/services/source/platform/setting';

const DEFAULT_FLAGS = {
  ALLOW_CREATE_APPCHAT: false,
  ALLOW_UPLOAD_SDK_TO_REPOSITORY: false,
  ENABLE_AI_COMPLETION: false,
  ENABLE_BK_CLI: false,
  ENABLE_BK_NOTICE: false,
  ENABLE_DISPLAY_NAME_RENDER: false,
  ENABLE_GATEWAY_OPERATION_STATUS: false,
  ENABLE_GATEWAY_SDK: false,
  ENABLE_HEALTH_CHECK: false,
  ENABLE_MCP_SERVER_PROMPT: false,
  ENABLE_MONITOR: false,
  ENABLE_MULTI_TENANT_MODE: false,
  ENABLE_RESOURCE_PATH_CONFLICT_CHECK: false,
  ENABLE_RUN_DATA: false,
  ENABLE_RUN_DATA_METRICS: false,
  ENABLE_SDK: false,
  ENABLE_MCP_SERVER_OAUTH2_PUBLIC_CLIENT: false,
  ENABLE_ITSM4_PERMISSION_APPLY: false,
  ENABLE_MCP_SERVER_OBSERVABILITY: false,
  ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT: false,
  ENABLE_SKILL: false,
  GATEWAY_APP_BINDING_ENABLED: false,
  MENU_ITEM_ESB_API_DOC: false,
};

type FlagType = typeof DEFAULT_FLAGS;

interface IState {
  flags: FlagType
  showNoticeAlert: boolean
  flagsLoaded: boolean
}

// 进行中的请求：路由守卫与 App 首屏会并发调用，合并为同一次请求
let pendingFetch: Promise<void> | null = null;

export const useFeatureFlag = defineStore('useFeatureFlag', {
  state: (): IState => ({
    flags: { ...DEFAULT_FLAGS },
    showNoticeAlert: false,
    flagsLoaded: false,
  }),
  getters: {
    // 是否开启了多租户模式
    isTenantMode: state => !!state.flags?.ENABLE_MULTI_TENANT_MODE,
    // 是否需要展示display_name
    isEnableDisplayName: state => !!state.flags?.ENABLE_DISPLAY_NAME_RENDER,
    // 是否启用了 AI 问答和翻译功能
    isAIEnabled: state => state.flags?.ENABLE_AI_COMPLETION,
    // 是否开启了通知组件展示
    isEnabledNotice: state => state.showNoticeAlert,
    // 是否开启资源路由冲突检测
    isEnablePathConflictCheck: state => !!state.flags?.ENABLE_RESOURCE_PATH_CONFLICT_CHECK,
    // 是否展示网关 SDK 相关功能
    isEnableGatewaySdk: state => !!state.flags?.ENABLE_GATEWAY_SDK,
    // 是否展示组件 API 文档
    isEnableEsbApiDoc: state => !!state.flags?.MENU_ITEM_ESB_API_DOC && !state.flags?.ENABLE_MULTI_TENANT_MODE,
  },
  actions: {
    // 拉取最新开关并复用进行中的请求，避免路由守卫 ensureLoaded 与应用启动初始化并发重复请求
    async fetchFlags() {
      if (pendingFetch) {
        return pendingFetch;
      }
      pendingFetch = (async () => {
        const res = await getFeatureFlags({
          limit: 10000,
          offset: 0,
        });
        // 合并而非整体替换：后端未下发的字段保留前端默认值（默认均为关闭）
        this.flags = {
          ...DEFAULT_FLAGS,
          ...res,
        };
        this.flagsLoaded = true;
      })();
      try {
        await pendingFetch;
      }
      finally {
        pendingFetch = null;
      }
    },
    // 路由守卫可能早于页面初始化执行，保证判断前开关已加载
    async ensureLoaded() {
      if (this.flagsLoaded) {
        return;
      }
      try {
        await this.fetchFlags();
      }
      catch {
        // 获取失败时沿用默认值，并标记为已加载：避免每次导航都重试并阻塞路由
        this.flagsLoaded = true;
      }
    },
    setNoticeAlert(isShow: boolean) {
      this.showNoticeAlert = isShow;
    },
  },
});
