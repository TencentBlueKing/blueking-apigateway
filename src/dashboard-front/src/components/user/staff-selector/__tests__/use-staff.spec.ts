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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useEnv } from '@/stores/useEnv';
import { STAFF_JSONP_TIMEOUT, useStaff } from '../use-staff';

describe('components/user/staff-selector/use-staff', () => {
  const appendedScripts: HTMLScriptElement[] = [];

  beforeEach(() => {
    vi.useFakeTimers();
    setActivePinia(createPinia());
    appendedScripts.length = 0;
    const envStore = useEnv();
    envStore.env.BK_COMPONENT_API_URL = 'https://api.example.com';

    // 拦截 script 挂载，避免 happy-dom 在禁用脚本加载时立即触发 onerror
    vi.spyOn(document.head, 'appendChild').mockImplementation((node: Node) => {
      appendedScripts.push(node as HTMLScriptElement);
      return node;
    });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    delete (window as unknown as Record<string, unknown>).callbackStaff;
  });

  it('JSONP 返回 result=false、onerror、onload 未回调或超时均能复位 fetching，避免后续搜索卡死', async () => {
    const store = useStaff();

    // 1. 返回 result=false
    await store.fetchStaffs('alice');
    expect(store.fetching).toBe(true);
    const cb1 = (window as unknown as Record<string, (payload: unknown) => void>).callbackStaff;
    cb1({
      result: false,
      data: { results: [] },
    });
    expect(store.fetching).toBe(false);
    expect((window as unknown as Record<string, unknown>).callbackStaff).toBeUndefined();

    // 2. script 加载失败触发 onerror
    await store.fetchStaffs('bob');
    expect(store.fetching).toBe(true);
    appendedScripts.at(-1)!.onerror?.(new Event('error'));
    expect(store.fetching).toBe(false);
    expect((window as unknown as Record<string, unknown>).callbackStaff).toBeUndefined();

    // 3. script 加载成功触发 onload，但返回体未调用 JSONP 回调
    await store.fetchStaffs('dave');
    expect(store.fetching).toBe(true);
    const staleCallback = (window as unknown as Record<string, (payload: unknown) => void>).callbackStaff;
    appendedScripts.at(-1)!.onload?.(new Event('load'));
    expect(store.fetching).toBe(false);
    expect((window as unknown as Record<string, unknown>).callbackStaff).toBeUndefined();
    // 已收口后即便过期回调被晚到调用也不污染列表
    staleCallback({
      result: true,
      data: {
        results: [{
          id: 99,
          username: 'stale',
          english_name: 'stale',
          chinese_name: '过期',
          display_name: '过期',
        }],
      },
    });
    expect(store.list).toHaveLength(0);

    // 4. 请求长期无响应时触发超时兜底
    await store.fetchStaffs('eve');
    expect(store.fetching).toBe(true);
    vi.advanceTimersByTime(STAFF_JSONP_TIMEOUT);
    expect(store.fetching).toBe(false);
    expect((window as unknown as Record<string, unknown>).callbackStaff).toBeUndefined();

    // 5. 各类异常恢复后仍可正常查询并按 id 去重合并
    await store.fetchStaffs('charlie');
    const cb5 = (window as unknown as Record<string, (payload: unknown) => void>).callbackStaff;
    cb5({
      result: true,
      data: {
        results: [{
          id: 1,
          username: 'charlie',
          english_name: 'charlie',
          chinese_name: '查理',
          display_name: '查理',
        }],
      },
    });
    expect(store.fetching).toBe(false);
    expect(store.list).toHaveLength(1);
    expect(store.list[0].username).toBe('charlie');
  });

  it('启用 USE_BK_USER_WEB 或 BK_COMPONENT_API_URL 为空时直接短路，不发起 ESB JSONP 请求', async () => {
    const envStore = useEnv();
    const store = useStaff();

    // 1. BK_COMPONENT_API_URL 为空或仅空白字符
    envStore.env.BK_COMPONENT_API_URL = '   ';
    await store.fetchStaffs('alice');
    expect(store.fetching).toBe(false);
    expect(appendedScripts).toHaveLength(0);

    // 2. 已启用 bk-user-web
    envStore.env.BK_COMPONENT_API_URL = 'https://api.example.com';
    envStore.env.USE_BK_USER_WEB = true;
    await store.fetchStaffs('bob');
    expect(store.fetching).toBe(false);
    expect(appendedScripts).toHaveLength(0);
  });
});
