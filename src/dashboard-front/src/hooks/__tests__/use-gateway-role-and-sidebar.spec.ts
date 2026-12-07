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

import { ref } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { popInfoBoxMock } = vi.hoisted(() => ({ popInfoBoxMock: vi.fn() }));

const reactiveRouteGatewayId = ref('10');

vi.mock('vue-router', () => ({
  useRoute: () => ({
    params: {
      get id() {
        return reactiveRouteGatewayId.value;
      },
    },
  }),
}));
vi.mock('vue-i18n', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-i18n')>();
  return {
    ...actual,
    useI18n: () => ({ t: (key: string) => key }),
  };
});
vi.mock('@/utils/pop-info-box', () => ({ popInfoBox: popInfoBoxMock }));
vi.mock('@/services/source/gateway/member', () => ({ getMyGatewayRole: vi.fn() }));

import { useGatewayRole } from '@/hooks/use-gateway-role';
import { useSidebar } from '@/hooks/use-sidebar';
import { useGatewayRoleStore } from '@/stores/useGatewayRole';

describe('hooks/use-gateway-role', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    reactiveRouteGatewayId.value = '10';
  });

  it('根据当前路由网关 ID 读取角色状态与权限，并在切换网关时响应式联动', () => {
    const roleStore = useGatewayRoleStore();

    const roleView = useGatewayRole();
    expect(roleView.roleStatus.value).toBe('idle');
    expect(roleView.currentRole.value).toBe('');
    expect(roleView.canEditBasicInfo.value).toBe(false);
    expect(roleView.canAccess('basic-view')).toBe(false);

    roleStore.roles[10] = {
      role: 'operator',
      status: 'ready',
      expiresAt: Date.now() + 60_000,
    };
    roleStore.roles[20] = {
      role: 'administrator',
      status: 'ready',
      expiresAt: Date.now() + 60_000,
    };
    expect(roleView.roleStatus.value).toBe('ready');
    expect(roleView.currentRole.value).toBe('operator');
    expect(roleView.canEditBasicInfo.value).toBe(false);
    expect(roleView.canAccess('basic-view')).toBe(true);
    expect(roleView.canAccess('stage')).toBe(false);

    // 切换路由网关 ID 后响应式切换到网关 20 的管理员角色
    reactiveRouteGatewayId.value = '20';
    expect(roleView.currentRole.value).toBe('administrator');
    expect(roleView.canEditBasicInfo.value).toBe(true);
    expect(roleView.canAccess('stage')).toBe(true);

    const loadErr = new Error('boom');
    roleStore.roles[20] = {
      role: '',
      status: 'error',
      error: loadErr,
    };
    expect(roleView.roleStatus.value).toBe('error');
    expect(roleView.roleError.value).toBe(loadErr);
    expect(roleView.canAccess('basic-view')).toBe(false);
  });
});

describe('hooks/use-sidebar', () => {
  beforeEach(() => {
    popInfoBoxMock.mockReset();
  });

  it('表单未改动时直接允许关闭；改动后通过确认弹窗决定是否关闭', async () => {
    const { initSidebarFormData, isSidebarClosed } = useSidebar();

    initSidebarFormData({ name: 'demo' });
    expect(await isSidebarClosed(JSON.stringify({ name: 'demo' }))).toBe(true);
    expect(popInfoBoxMock).not.toHaveBeenCalled();

    // 数组长度一致也视为未修改
    initSidebarFormData([1, 2]);
    expect(await isSidebarClosed([3, 4])).toBe(true);

    // 发生变更后触发弹窗，点击确认返回 true
    popInfoBoxMock.mockImplementationOnce((opts: { onConfirm: () => void }) => opts.onConfirm());
    expect(await isSidebarClosed([1])).toBe(true);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);

    // 点击取消返回 false
    popInfoBoxMock.mockImplementationOnce((opts: { onCancel: () => void }) => opts.onCancel());
    expect(await isSidebarClosed(JSON.stringify({ name: 'changed' }))).toBe(false);
  });
});
