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

import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/locales', () => ({
  t: (key: string, params?: Record<string, unknown>) =>
    (params ? key.replace(/\{(\w+)\}/g, (_, k) => String(params[k] ?? '')) : key),
}));
vi.mock('@/services/source/platform/setting', () => ({ getFeatureFlags: vi.fn() }));

import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useMcpAuthRisk } from '../use-mcp-auth-risk';

describe('views/mcp-server/hooks/use-mcp-auth-risk', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it('结合功能开关与 Server 客户端模式组合，准确计算风险标识与提示文案', () => {
    const flagStore = useFeatureFlag();
    const { hasAppPermissionRisk, getAppPermissionRiskTips } = useMcpAuthRisk();

    const serverBoth = {
      oauth2_public_client_enabled: true,
      oauth2_personal_client_enabled: true,
      app_permission_risk: {
        has_risk: true,
        risk_tools: ['get_user', 'list_orders'],
      },
    };

    // 两个功能开关均关闭时，不提示风险
    expect(hasAppPermissionRisk(serverBoth)).toBe(false);
    expect(getAppPermissionRiskTips(serverBoth)).toEqual([]);

    // 仅开启 public 开关
    flagStore.flags.ENABLE_MCP_SERVER_OAUTH2_PUBLIC_CLIENT = true;
    expect(hasAppPermissionRisk(serverBoth)).toBe(true);
    const publicTips = getAppPermissionRiskTips(serverBoth);
    expect(publicTips).toHaveLength(2);
    expect(publicTips[0]).toContain('OAuth2公开客户端模式');
    expect(publicTips[0]).toContain('2个应用态鉴权工具(get_user、list_orders)');
    expect(publicTips[1]).toContain('public 应用身份');

    // 同时开启 personal 开关，触发 both 组合文案与两条身份说明
    flagStore.flags.ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT = true;
    const bothTips = getAppPermissionRiskTips(serverBoth);
    expect(bothTips).toHaveLength(3);
    expect(bothTips[0]).toContain('OAuth2公开客户端与个人令牌模式');
    expect(bothTips[1]).toContain('public 应用身份');
    expect(bothTips[2]).toContain('个人令牌调用');

    // 仅 Server 开启 personal 模式
    const serverPersonalOnly = {
      oauth2_public_client_enabled: false,
      oauth2_personal_client_enabled: true,
      app_permission_risk: {
        has_risk: true,
        risk_tools: ['tool_a'],
      },
    };
    const personalTips = getAppPermissionRiskTips(serverPersonalOnly);
    expect(personalTips).toHaveLength(2);
    expect(personalTips[0]).toContain('个人令牌模式');

    // has_risk 为 false 时不展示
    expect(hasAppPermissionRisk({
      ...serverBoth,
      app_permission_risk: { has_risk: false },
    })).toBe(false);
  });
});
