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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const { checkCreateMock, checkUpdateMock } = vi.hoisted(() => ({
  checkCreateMock: vi.fn(),
  checkUpdateMock: vi.fn(),
}));

vi.mock('@/services/source/gateway/gateway', () => ({
  checkDisplayNameAvailable: checkCreateMock,
  checkDisplayNameAvailableForUpdate: checkUpdateMock,
}));

import { useGatewayDisplayNameCheck } from '@/hooks/use-gateway-display-name-check';

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return {
    promise,
    resolve,
    reject,
  };
};

describe('hooks/use-gateway-display-name-check', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-11-24T00:00:00.000Z'));
    checkCreateMock.mockReset();
    checkUpdateMock.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('展示名为空时回退使用网关名称，全为空时不发起请求直接返回 true', async () => {
    let displayName = '   ';
    let gatewayName = '';

    const { checkDisplayName } = useGatewayDisplayNameCheck({
      gatewayName: () => gatewayName,
      displayName: () => displayName,
    });

    expect(await checkDisplayName()).toBe(true);
    expect(checkCreateMock).not.toHaveBeenCalled();

    gatewayName = 'demo-gw';
    checkCreateMock.mockResolvedValueOnce({ is_available: true });
    expect(await checkDisplayName()).toBe(true);
    expect(checkCreateMock).toHaveBeenCalledWith('demo-gw');

    displayName = '演示网关';
    checkCreateMock.mockResolvedValueOnce({ is_available: false });
    expect(await checkDisplayName()).toBe(false);
    expect(checkCreateMock).toHaveBeenLastCalledWith('演示网关');
  });

  it('同目标并发复用在途请求并缓存 3 秒，请求失败不写入缓存', async () => {
    const deferred = createDeferred<{ is_available: boolean }>();
    checkCreateMock.mockReturnValueOnce(deferred.promise);

    const { checkDisplayName } = useGatewayDisplayNameCheck({
      gatewayName: () => 'gw-a',
      displayName: () => '网关 A',
    });

    const p1 = checkDisplayName();
    const p2 = checkDisplayName();
    expect(p1).toBe(p2);
    expect(checkCreateMock).toHaveBeenCalledTimes(1);

    deferred.resolve({ is_available: true });
    expect(await Promise.all([p1, p2])).toEqual([true, true]);

    // 3 秒 TTL 内直接命中缓存
    vi.advanceTimersByTime(2_999);
    expect(await checkDisplayName()).toBe(true);
    expect(checkCreateMock).toHaveBeenCalledTimes(1);

    // 过期后重新请求；接口异常返回 true 兜底但不缓存结果
    vi.advanceTimersByTime(1);
    checkCreateMock.mockRejectedValueOnce(new Error('network error'));
    expect(await checkDisplayName()).toBe(true);
    expect(checkCreateMock).toHaveBeenCalledTimes(2);

    // 下次调用因上次失败未缓存，仍会重新请求
    checkCreateMock.mockResolvedValueOnce({ is_available: false });
    expect(await checkDisplayName()).toBe(false);
    expect(checkCreateMock).toHaveBeenCalledTimes(3);
  });

  it('异步竞态保护：先发慢返回的旧请求不会覆盖后发的新结论，且支持编辑态按 gatewayId 排除自身', async () => {
    let currentName = '名称1';
    const first = createDeferred<{ is_available: boolean }>();
    const second = createDeferred<{ is_available: boolean }>();
    checkUpdateMock
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise);

    const { checkDisplayName } = useGatewayDisplayNameCheck({
      gatewayId: () => 88,
      gatewayName: () => 'gw-88',
      displayName: () => currentName,
    });

    const oldPromise = checkDisplayName();
    currentName = '名称2';
    const newPromise = checkDisplayName();

    expect(checkUpdateMock).toHaveBeenNthCalledWith(1, 88, '名称1');
    expect(checkUpdateMock).toHaveBeenNthCalledWith(2, 88, '名称2');

    // 新请求先返回“不可用”，旧请求后返回“可用”，两者均应收敛到最新结论 false
    second.resolve({ is_available: false });
    first.resolve({ is_available: true });

    expect(await newPromise).toBe(false);
    expect(await oldPromise).toBe(false);
  });
});
