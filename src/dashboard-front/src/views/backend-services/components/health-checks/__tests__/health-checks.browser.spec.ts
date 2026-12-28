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

import { type Component, defineComponent, h, resolveComponent, shallowRef } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { userEvent } from 'vitest/browser';
import { renderWithApp } from '@/components/__tests__/browser-render';
import type { IHealthCheck } from '@/types/backend';
import HealthChecks from '../Index.vue';

interface IHealthChecksExposed {
  validate: () => Promise<boolean>
  getValue: () => Partial<IHealthCheck> | undefined
}

const createHost = (checks?: Record<string, unknown>, disabled = false) => {
  const healthChecksRef = shallowRef<IHealthChecksExposed | null>(null);
  const Host = defineComponent({
    name: 'HealthChecksBrowserHost',

    setup() {
      return () => {
        const BkFormComp = resolveComponent('BkForm') as Component;
        return h('div', { style: 'width: 720px; padding: 16px;' }, [
          h(BkFormComp, {
            model: {},
            formType: 'vertical',
          }, {
            default: () => h(HealthChecks, {
              ref: healthChecksRef,
              disabled,
              checks: checks as IHealthCheck | undefined,
            }),
          }),
        ]);
      };
    },
  });
  return {
    Host,
    healthChecksRef,
  };
};

/**
 * BkTagInput 的失焦回调使用 200ms 定时器且未在卸载时清理，回调中会直接访问输入框 DOM。
 * 当输入框仍处于聚焦态时，回调隐藏输入框会再次触发 focusout 并排入新的 200ms 定时器，
 * 因此卸载前需等待 focus 变化与内部定时器静默，避免卸载后定时器访问已置空的 DOM 引用。
 */
const waitTagInputIdle = async (container: HTMLElement, quietMs = 350) => {
  let lastFocusActivity = performance.now();
  const markFocusActivity = () => {
    lastFocusActivity = performance.now();
  };
  container.addEventListener('focusin', markFocusActivity, true);
  container.addEventListener('focusout', markFocusActivity, true);
  try {
    while (performance.now() - lastFocusActivity < quietMs) {
      await new Promise((resolve) => {
        setTimeout(resolve, 250);
      });
    }
  }
  finally {
    container.removeEventListener('focusin', markFocusActivity, true);
    container.removeEventListener('focusout', markFocusActivity, true);
  }
};

describe('HealthChecks 浏览器表单校验与折叠热区回归', () => {
  it('开启主动检查且状态码留空或超时/并发为负数时阻断校验并自动展开面板，点击右侧展开箭头可切换折叠态', async () => {
    const { Host, healthChecksRef } = createHost({
      active: {
        type: 'http',
        timeout: -6,
        concurrency: -5,
        http_path: '/',
        https_verify_certificate: true,
        healthy: {
          http_statuses: [],
          successes: 2,
          interval: 1,
        },
        unhealthy: {
          http_statuses: [500],
          http_failures: 5,
          tcp_failures: 2,
          timeouts: 3,
          interval: 1,
        },
      },
      passive: {
        type: 'http',
        healthy: {
          http_statuses: [200],
          successes: 0,
        },
        unhealthy: {
          http_statuses: [500],
          http_failures: 5,
          tcp_failures: 2,
          timeouts: 7,
        },
      },
    });

    const { screen } = await renderWithApp(Host);

    try {
      // 初始高级配置与折叠面板均处于收起态，点击 validate() 应拦截并自动展开定位
      const isValid = await healthChecksRef.value!.validate();
      expect(isValid).toBe(false);

      await vi.waitFor(() => {
        expect(screen.container.textContent).toContain('请至少输入一个状态码');
        expect(screen.container.textContent).toContain('请输入大于等于 1 的整数');
        expect(screen.container.textContent).toContain('请输入 1 到 100 之间的整数');
        expect(screen.container.textContent).toContain('请输入 1 到 254 之间的整数');
      });

      // 点击最右侧展开/收起图标可正常收起并再次展开
      const firstSuffix = screen.container.querySelector<HTMLElement>('.checkbox-collapse .suffix')!;
      expect(firstSuffix.classList.contains('-rotate-90')).toBe(false);
      firstSuffix.click();
      await vi.waitFor(() => {
        expect(firstSuffix.classList.contains('-rotate-90')).toBe(true);
      });
      firstSuffix.click();
      await vi.waitFor(() => {
        expect(firstSuffix.classList.contains('-rotate-90')).toBe(false);
      });
    }
    finally {
      await screen.unmount();
    }
  });

  it('状态码输入框提供回车提示，在真实输入框键入状态码失焦后自动转为标签并去重归一化为 number[]', async () => {
    const { Host, healthChecksRef } = createHost({
      active: {
        type: 'http',
        timeout: 5,
        concurrency: 10,
        http_path: '/',
        https_verify_certificate: true,
        healthy: {
          http_statuses: [200],
          successes: 2,
          interval: 1,
        },
        unhealthy: {
          http_statuses: [500],
          http_failures: 5,
          tcp_failures: 2,
          timeouts: 3,
          interval: 1,
        },
      },
    });

    const { screen } = await renderWithApp(Host);

    try {
      // 展开高级配置与主动检查
      screen.container.querySelector<HTMLElement>('.cursor-pointer')?.click();
      await vi.waitFor(() => {
        expect(screen.container.querySelector('.checkbox-collapse .suffix')).not.toBeNull();
      });
      screen.container.querySelector<HTMLElement>('.checkbox-collapse .suffix')!.click();

      await vi.waitFor(() => {
        expect(screen.container.textContent).toContain('请输入 HTTP 状态码（200-599），按回车确认');
      });

      // 在第一个状态码 BkTagInput 中点击触发器后键入 201 并直接失焦（不按回车），应通过 allow-auto-match 自动转为标签
      const firstTagTrigger = screen.container.querySelector<HTMLElement>('.bk-tag-input-trigger')!;
      const firstTagInput = firstTagTrigger.querySelector<HTMLInputElement>('input')!;
      const heading = screen.container.querySelector<HTMLElement>('h3')!;
      await userEvent.click(firstTagTrigger);
      await userEvent.type(firstTagInput, '201');
      await userEvent.click(heading);

      await vi.waitFor(() => {
        expect(firstTagInput.value).toBe('');
        expect(healthChecksRef.value!.getValue()?.active?.healthy.http_statuses).toEqual([200, 201]);
      });

      // 再次输入已存在的 200 并失焦：等待 BkTagInput 内部 200ms 失焦定时器完成后再断言去重
      await userEvent.click(firstTagTrigger);
      await userEvent.type(firstTagInput, '200');
      await userEvent.click(heading);

      await vi.waitFor(() => {
        expect(firstTagInput.value).toBe('');
      });
      expect(healthChecksRef.value!.getValue()?.active?.healthy.http_statuses).toEqual([200, 201]);

      // 输入非法状态码 199 并失焦，等待失焦校验与提示完成后再断言状态码保持不变
      await userEvent.click(firstTagTrigger);
      await userEvent.type(firstTagInput, '199');
      await userEvent.click(heading);

      await vi.waitFor(() => {
        expect(firstTagInput.value).toBe('');
        expect(document.body.textContent).toContain('199 不是合法的 HTTP 状态码');
      });
      expect(healthChecksRef.value!.getValue()?.active?.healthy.http_statuses).toEqual([200, 201]);
      expect(await healthChecksRef.value!.validate()).toBe(true);
    }
    finally {
      // 等待 BkTagInput 内部失焦/重聚焦定时器静默后再卸载，避免卸载后定时器访问已置空的 DOM 引用
      await waitTagInputIdle(screen.container);
      await screen.unmount();
    }
  });

  it('回填省略可选数值字段的存量合法配置时可正常通过校验，且回填含 1xx 存量状态码时显式报错不静默丢弃', async () => {
    // 场景 1：后端省略 timeout/concurrency/unhealthy.timeouts/healthy.successes 等可选数值字段
    const partial = createHost({
      active: {
        type: 'http',
        healthy: {
          http_statuses: [200],
        },
        unhealthy: {
          http_statuses: [500],
        },
      },
      passive: {
        type: 'http',
        healthy: {
          http_statuses: [200],
        },
        unhealthy: {
          http_statuses: [503],
        },
      },
    });
    const partialRender = await renderWithApp(partial.Host);

    try {
      expect(await partial.healthChecksRef.value!.validate()).toBe(true);
      expect(partial.healthChecksRef.value!.getValue()).toEqual({
        active: {
          type: 'http',
          healthy: { http_statuses: [200] },
          unhealthy: { http_statuses: [500] },
        },
        passive: {
          type: 'http',
          healthy: { http_statuses: [200] },
          unhealthy: { http_statuses: [503] },
        },
      });
    }
    finally {
      await partialRender.screen.unmount();
    }

    // 场景 2：存量配置同时包含 1xx 与 200 状态码，提交校验应显式提示非法且不静默删除 100
    const legacy1xx = createHost({
      active: {
        type: 'http',
        healthy: {
          http_statuses: [100, 200],
        },
        unhealthy: {
          http_statuses: [500],
        },
      },
    });
    const legacyRender = await renderWithApp(legacy1xx.Host);

    try {
      expect(await legacy1xx.healthChecksRef.value!.validate()).toBe(false);
      await vi.waitFor(() => {
        expect(legacyRender.screen.container.textContent).toContain('HTTP 状态码须为 200-599 的整数');
      });
      expect(legacy1xx.healthChecksRef.value!.getValue()?.active?.healthy.http_statuses).toEqual([100, 200]);
    }
    finally {
      await legacyRender.screen.unmount();
    }
  });

  it('健康检查不可选时右侧展开按钮使用禁用色并悬停提示禁用原因，可选后恢复正常色与展开交互', async () => {
    const NORMAL_ICON_COLOR = 'rgb(151, 155, 165)';
    const DISABLED_ICON_COLOR = 'rgb(196, 198, 204)';

    // 场景 1：后端服务地址不足 2 个（整体 disabled=true），主动与被动检查右侧按钮均为禁用色且不可展开
    const allDisabled = createHost(undefined, true);
    const allDisabledRender = await renderWithApp(allDisabled.Host);

    try {
      allDisabledRender.screen.container.querySelector<HTMLElement>('.cursor-pointer')?.click();

      await vi.waitFor(() => {
        expect(allDisabledRender.screen.container.querySelectorAll('.checkbox-collapse .suffix').length).toBe(2);
      });

      const [activeSuffix, passiveSuffix] = Array.from(
        allDisabledRender.screen.container.querySelectorAll<HTMLElement>('.checkbox-collapse .suffix'),
      );
      const activeIcon = activeSuffix.querySelector<HTMLElement>('.apigateway-icon')!;
      const passiveIcon = passiveSuffix.querySelector<HTMLElement>('.apigateway-icon')!;

      expect(activeSuffix.classList.contains('is-disabled')).toBe(true);
      expect(passiveSuffix.classList.contains('is-disabled')).toBe(true);
      expect(activeSuffix.getAttribute('aria-disabled')).toBe('true');
      expect(passiveSuffix.getAttribute('aria-disabled')).toBe('true');
      expect(getComputedStyle(activeSuffix).cursor).toBe('not-allowed');
      expect(getComputedStyle(passiveSuffix).cursor).toBe('not-allowed');
      expect(getComputedStyle(activeIcon).color).toBe(DISABLED_ICON_COLOR);
      expect(getComputedStyle(passiveIcon).color).toBe(DISABLED_ICON_COLOR);

      // 禁用态点击展开按钮不生效
      activeSuffix.click();
      passiveSuffix.click();
      await vi.waitFor(() => {
        expect(activeSuffix.classList.contains('-rotate-90')).toBe(true);
        expect(passiveSuffix.classList.contains('-rotate-90')).toBe(true);
      });

      // 悬停右侧禁用按钮展示禁用原因提示
      await userEvent.hover(activeSuffix);
      await vi.waitFor(() => {
        expect(document.body.textContent).toContain('当前只有一个后端服务地址，存在多个后端服务地址才可以配置健康检查');
      });
      await userEvent.unhover(activeSuffix);
    }
    finally {
      await allDisabledRender.screen.unmount();
    }

    // 场景 2：多地址但未开启主动检查时，主动检查按钮为正常色，被动检查按钮为禁用色并提示先开启主动健康检查
    const partialDisabled = createHost(undefined, false);
    const partialDisabledRender = await renderWithApp(partialDisabled.Host);

    try {
      partialDisabledRender.screen.container.querySelector<HTMLElement>('.cursor-pointer')?.click();

      await vi.waitFor(() => {
        expect(partialDisabledRender.screen.container.querySelectorAll('.checkbox-collapse .suffix').length).toBe(2);
      });

      const [activeSuffix, passiveSuffix] = Array.from(
        partialDisabledRender.screen.container.querySelectorAll<HTMLElement>('.checkbox-collapse .suffix'),
      );
      const activeIcon = activeSuffix.querySelector<HTMLElement>('.apigateway-icon')!;
      const passiveIcon = passiveSuffix.querySelector<HTMLElement>('.apigateway-icon')!;

      expect(activeSuffix.classList.contains('is-disabled')).toBe(false);
      expect(getComputedStyle(activeIcon).color).toBe(NORMAL_ICON_COLOR);
      expect(passiveSuffix.classList.contains('is-disabled')).toBe(true);
      expect(getComputedStyle(passiveSuffix).cursor).toBe('not-allowed');
      expect(getComputedStyle(passiveIcon).color).toBe(DISABLED_ICON_COLOR);

      // 悬停被动检查右侧禁用按钮展示对应禁用原因
      await userEvent.hover(passiveSuffix);
      await vi.waitFor(() => {
        expect(document.body.textContent).toContain('请先开启主动健康检查');
      });
      await userEvent.unhover(passiveSuffix);

      // 勾选主动检查后，被动检查右侧按钮恢复正常色并可点击展开
      const activeCheckbox = partialDisabledRender.screen.container.querySelector<HTMLElement>('.checkbox-collapse .bk-checkbox')!;
      await userEvent.click(activeCheckbox);

      await vi.waitFor(() => {
        expect(passiveSuffix.classList.contains('is-disabled')).toBe(false);
        expect(getComputedStyle(passiveIcon).color).toBe(NORMAL_ICON_COLOR);
      });

      passiveSuffix.click();
      await vi.waitFor(() => {
        expect(passiveSuffix.classList.contains('-rotate-90')).toBe(false);
      });
    }
    finally {
      await partialDisabledRender.screen.unmount();
    }
  });
});
