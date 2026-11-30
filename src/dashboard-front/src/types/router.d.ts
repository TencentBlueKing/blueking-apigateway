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

import 'vue-router';
import type { GatewayPermissionKey } from '@/constants/gateway-permission';

// 由功能开关控制访问的路由；菜单 enabled 依赖这些开关，关闭时路由不可访问
type FeatureFlagKey = 'ENABLE_SKILL'
  | 'ENABLE_BK_CLI'
  | 'ENABLE_RUN_DATA'
  | 'ENABLE_RUN_DATA_METRICS'
  | 'ENABLE_MONITOR'
  | 'ENABLE_MCP_SERVER_OBSERVABILITY';

declare module 'vue-router' {
  interface RouteMeta {
    // 网关成员权限矩阵 key，用于网关内路由的角色校验
    permission?: GatewayPermissionKey
    // 跳过角色校验，用于 404 等异常页，避免重定向死循环
    skipRoleCheck?: boolean
    // 功能开关列表，包含父级链路上的全部开关；任一关闭时按 featureFlagFallback 降级
    featureFlags?: FeatureFlagKey[]
    // 开关关闭时的降级目标路由名：
    // - 未声明且属于网关内路由时回落到 GatewayNotFound（保留左侧菜单，不丢失网关上下文）
    // - 未声明且属于网关外路由时回落到 MCP 市场
    // 降级目标自身若也受开关控制，会继续按该目标自己的声明降级
    featureFlagFallback?: string
    // 仅 AI 网关（kind === 2）可访问，非 AI 网关按不存在处理
    requireAIGateway?: boolean
  }
}
