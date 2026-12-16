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

import type { RouteLocationNormalized, RouteLocationRaw, Router } from 'vue-router';
// 直接导入具体 Store，避免桶文件引入路由循环依赖。
import { useFeatureFlag } from '@/stores/useFeatureFlag';

// 网关外路由关闭开关时的缺省降级目标
const DEFAULT_DISABLED_FALLBACK = 'McpMarket';

/**
 * 功能开关守卫：按路由 meta.featureFlags 声明控制访问，任一开关关闭时按降级目标跳转。
 * - 降级目标优先使用 meta.featureFlagFallback（如 Skill 关闭且开了 BK-CLI 时跳到 AgentCli）
 * - 网关内路由回落到网关内 404，保留左侧菜单，避免被带到 MCP 市场丢失网关上下文
 * - 其余路由回落到 MCP 市场
 * 覆盖点击菜单进入、直接输入 URL 两种入口；开关的菜单 enabled 与路由访问保持一致。
 * 遍历 matched 收集父链上的全部开关，支持「分组 + 子项」各自受不同开关控制的场景。
 * 开关可能晚于页面初始化加载，判断前先确保已加载完成。
 */
export function setupFeatureFlagGuard(router: Router) {
  router.beforeEach(async (to) => {
    const flagKeys = to.matched.flatMap(record => record.meta.featureFlags ?? []);
    if (!flagKeys.length) {
      return true;
    }

    const featureFlagStore = useFeatureFlag();
    await featureFlagStore.ensureLoaded();
    const flags = featureFlagStore.flags;
    if (flagKeys.every(key => flags[key])) {
      return true;
    }

    return resolveDisabledFallback(router, to);
  });
}

/** 计算开关关闭时的降级目标：meta 声明 → 网关内 404 → MCP 市场 */
function resolveDisabledFallback(router: Router, to: RouteLocationNormalized): RouteLocationRaw {
  // 就近取子路由的声明，允许子项覆盖父级的降级目标
  const declaredFallback = [...to.matched]
    .reverse()
    .find(record => record.meta.featureFlagFallback)
    ?.meta.featureFlagFallback;
  if (declaredFallback && router.hasRoute(declaredFallback)) {
    return {
      name: declaredFallback,
      replace: true,
    };
  }

  const isGatewayRoute = to.matched.some(record => record.name === 'Resources');
  if (isGatewayRoute && to.params.id) {
    return {
      name: 'GatewayNotFound',
      params: {
        id: to.params.id,
      },
      replace: true,
    };
  }

  return {
    name: DEFAULT_DISABLED_FALLBACK,
    replace: true,
  };
}
