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

import { defineComponent, nextTick } from 'vue';
import { mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useMcpConfigDivideRatio } from '@/hooks/use-mcp-config-divide-ratio';

const setWindowWidth = (width: number) => {
  Object.defineProperty(window, 'innerWidth', {
    configurable: true,
    writable: true,
    value: width,
  });
};

describe('hooks/use-mcp-config-divide-ratio', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    setWindowWidth(1920);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('按窗口宽度计算初始分割比例、响应 resize 防抖更新，并在组件卸载时清理监听器与防抖任务', async () => {
    const addSpy = vi.spyOn(window, 'addEventListener');
    const removeSpy = vi.spyOn(window, 'removeEventListener');

    setWindowWidth(1366);
    const Host = defineComponent({
      setup() {
        return useMcpConfigDivideRatio(undefined, 150);
      },

      template: '<div>{{ divideRatio }}</div>',
    });

    const wrapper = mount(Host);
    await nextTick();
    expect(wrapper.text()).toBe('46%');
    expect(addSpy).toHaveBeenCalledWith('resize', expect.any(Function));

    // 切换至 1600px 并触发 resize，防抖期内不立即变更，到点更新为 40%
    setWindowWidth(1600);
    window.dispatchEvent(new Event('resize'));
    vi.advanceTimersByTime(100);
    await nextTick();
    expect(wrapper.text()).toBe('46%');
    vi.advanceTimersByTime(50);
    await nextTick();
    expect(wrapper.text()).toBe('40%');

    // 再次触发 resize 但在防抖完成前卸载组件：监听器应被移除且残留防抖被取消
    setWindowWidth(2560);
    window.dispatchEvent(new Event('resize'));
    wrapper.unmount();

    expect(removeSpy).toHaveBeenCalledWith('resize', expect.any(Function));
    vi.advanceTimersByTime(200);
    expect(wrapper.vm.divideRatio).toBe('40%');
  });
});
