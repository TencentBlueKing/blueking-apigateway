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

/* eslint-disable vue/one-component-per-file -- Browser tests use isolated component hosts. */

import { defineComponent, h, nextTick, resolveDirective, shallowRef, withDirectives } from 'vue';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { destroyOverflowTipsSingleton } from '../singleton-popover';

const getVisiblePopovers = () => (
  [...document.querySelectorAll<HTMLElement>('.bk-popover.bk-pop2-content')]
    .filter((el) => {
      if (!el.isConnected) return false;
      const style = getComputedStyle(el);
      return style.display !== 'none' && style.visibility !== 'hidden';
    })
);

describe('directives/v-overflow-tips 浏览器端到端行为', () => {
  afterEach(() => {
    destroyOverflowTipsSingleton();
  });

  it('无需手写截断样式即可默认单行省略，溢出时弹出唯一单例气泡，未溢出不弹窗', async () => {
    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', { style: { width: '140px' } }, [
            withDirectives(
              h('div', { 'data-test': 'overflow-item' }, '这是一段非常长的蓝鲸 API 网关溢出提示单行测试文案'),
              [[overflowTips, {
                delay: 20,
                hideDelay: 30,
              }]],
            ),
            withDirectives(
              h('div', { 'data-test': 'short-item' }, '短文案'),
              [[overflowTips, {
                delay: 20,
                hideDelay: 30,
              }]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const overflowEl = screen.container.querySelector<HTMLElement>('[data-test="overflow-item"]')!;
    const shortEl = screen.container.querySelector<HTMLElement>('[data-test="short-item"]')!;

    // 指令默认自动注入单行省略样式
    expect(getComputedStyle(overflowEl).whiteSpace).toBe('nowrap');
    expect(getComputedStyle(overflowEl).textOverflow).toBe('ellipsis');
    expect(overflowEl.clientWidth).toBeLessThan(overflowEl.scrollWidth);

    // 未溢出元素 hover 不触发浮层
    shortEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 60));
    expect(getVisiblePopovers()).toHaveLength(0);

    // 溢出元素 hover 后展示气泡，且全局只创建一个宿主
    overflowEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].textContent?.trim()).toBe('这是一段非常长的蓝鲸 API 网关溢出提示单行测试文案');
      expect(popovers[0].querySelector('[role="tooltip"]')).not.toBeNull();
    });
    expect(document.querySelectorAll('[data-overflow-tips-host]')).toHaveLength(1);

    // 移出后隐藏
    overflowEl.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    });
  });

  it('支持多行 line-clamp 截断检测且不强行覆盖为单行', async () => {
    const multilineStyle = {
      display: '-webkit-box',
      overflow: 'hidden',
      WebkitBoxOrient: 'vertical',
      WebkitLineClamp: '2',
      lineHeight: '20px',
    };

    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', { style: { width: '160px' } }, [
            withDirectives(
              h(
                'div',
                {
                  'data-test': 'multiline-overflow',
                  'style': multilineStyle,
                },
                '多行溢出测试文案第一段多行溢出测试文案第二段多行溢出测试文案第三段多行溢出测试文案第四段',
              ),
              [[overflowTips, {
                delay: 20,
                hideDelay: 30,
              }]],
            ),
            withDirectives(
              h(
                'div',
                {
                  'data-test': 'multiline-short',
                  'style': multilineStyle,
                },
                '两行内文案',
              ),
              [[overflowTips, {
                delay: 20,
                hideDelay: 30,
              }]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const shortEl = screen.container.querySelector<HTMLElement>('[data-test="multiline-short"]')!;
    const overflowEl = screen.container.querySelector<HTMLElement>('[data-test="multiline-overflow"]')!;

    expect(overflowEl.hasAttribute('data-overflow-tips-ellipsis')).toBe(false);

    shortEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 60));
    expect(getVisiblePopovers()).toHaveLength(0);

    overflowEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].textContent).toContain('多行溢出测试文案第四段');
    });
  });

  it('无需 :key 即可响应文案与容器宽度动态变化', async () => {
    const text = shallowRef('短');
    const width = shallowRef('120px');

    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', { style: { width: width.value } }, [
            withDirectives(
              h('div', { 'data-test': 'dynamic-item' }, text.value),
              [[overflowTips, {
                delay: 10,
                hideDelay: 20,
              }]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const targetEl = screen.container.querySelector<HTMLElement>('[data-test="dynamic-item"]')!;

    // 初始短文案不弹窗
    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 40));
    expect(getVisiblePopovers()).toHaveLength(0);

    // 异步更新为长文案后无需重建元素即可弹出最新内容
    text.value = '异步加载完成后变长的网关资源描述文本内容';
    await nextTick();
    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].textContent?.trim()).toBe('异步加载完成后变长的网关资源描述文本内容');
    });

    // 容器变宽不再溢出后不再弹窗
    width.value = '600px';
    await nextTick();
    targetEl.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    });
    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 40));
    expect(getVisiblePopovers()).toHaveLength(0);
  });

  it('支持鼠标移入气泡保持显示、Escape 键关闭与键盘聚焦触发', async () => {
    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', { style: { width: '120px' } }, [
            withDirectives(
              h(
                'div',
                {
                  'tabindex': 0,
                  'data-test': 'interactive-item',
                },
                '这是一段可以通过鼠标移入气泡复制并且支持键盘操作的长文案',
              ),
              [[overflowTips, {
                delay: 10,
                hideDelay: 60,
              }]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const targetEl = screen.container.querySelector<HTMLElement>('[data-test="interactive-item"]')!;

    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(1);
    });

    // 离开触发元素后快速移入气泡内容区，气泡保持可见
    const popoverEl = getVisiblePopovers()[0];
    targetEl.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    popoverEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 100));
    expect(getVisiblePopovers()).toHaveLength(1);

    // 按 Escape 立即关闭
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    });

    // 键盘 focusin 触发，focusout 关闭
    targetEl.dispatchEvent(new FocusEvent('focusin', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(1);
    });
    targetEl.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    });
  });

  it('按纯文本原样展示尖括号内容，并支持 extCls/theme/disabled/targetSelector 配置', async () => {
    const rawText = '<b class="raw-tag">tag</b>超长尖括号文本按纯文本展示校验内容';

    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', { style: { width: '140px' } }, [
            withDirectives(
              h('div', { 'data-test': 'plain-text-item' }, rawText),
              [[overflowTips, {
                content: rawText,
                extCls: 'break-all',
                delay: 10,
                hideDelay: 20,
              }, undefined, { light: true }]],
            ),
            withDirectives(
              h('div', { 'data-test': 'disabled-item' }, '禁用状态下的超长文本内容不应该弹出提示气泡'),
              [[overflowTips, false]],
            ),
            withDirectives(
              h(
                'div',
                {
                  'data-test': 'nested-host',
                  'style': {
                    display: 'flex',
                    width: '100%',
                  },
                },
                [
                  h(
                    'span',
                    {
                      class: 'nested-text',
                      style: {
                        flex: '1',
                        minWidth: '0',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      },
                    },
                    '嵌套子元素截断场景下的超长提示文本内容',
                  ),
                ],
              ),
              [[overflowTips, {
                targetSelector: '.nested-text',
                delay: 10,
                hideDelay: 20,
              }]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const plainTextEl = screen.container.querySelector<HTMLElement>('[data-test="plain-text-item"]')!;
    const disabledEl = screen.container.querySelector<HTMLElement>('[data-test="disabled-item"]')!;
    const nestedHost = screen.container.querySelector<HTMLElement>('[data-test="nested-host"]')!;

    plainTextEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].classList.contains('break-all')).toBe(true);
      expect(popovers[0].getAttribute('data-theme')).toContain('light');
      expect(popovers[0].querySelector('.raw-tag')).toBeNull();
      expect(popovers[0].textContent?.trim()).toBe(rawText);
    });

    plainTextEl.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    });

    // disabled=false 不弹
    disabledEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 40));
    expect(getVisiblePopovers()).toHaveLength(0);

    // targetSelector 精准检测内部子节点溢出
    nestedHost.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].textContent?.trim()).toBe('嵌套子元素截断场景下的超长提示文本内容');
    });
  });

  it('正在展示气泡的宿主元素被卸载时立即关闭浮层，不残留脏 DOM', async () => {
    const visible = shallowRef(true);

    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          const children = visible.value
            ? [
              withDirectives(
                h('div', { 'data-test': 'unmount-item' }, '宿主卸载前保持展示的超长文本溢出提示内容'),
                [[overflowTips, {
                  delay: 10,
                  hideDelay: 500,
                }]],
              ),
            ]
            : [];
          return h('div', { style: { width: '120px' } }, children);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const targetEl = screen.container.querySelector<HTMLElement>('[data-test="unmount-item"]')!;

    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(1);
    });

    visible.value = false;
    await nextTick();

    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    });
  });

  it('显示延迟等待期内文案更新、改短或切换为禁用时，不再弹出旧快照或无效气泡', async () => {
    const text = shallowRef('这是一段等待期内会被动态替换的初始超长文本内容');
    const disabled = shallowRef(false);

    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', { style: { width: '120px' } }, [
            withDirectives(
              h('div', { 'data-test': 'pending-item' }, text.value),
              [[overflowTips, {
                disabled: disabled.value,
                delay: 120,
                hideDelay: 20,
              }]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const targetEl = screen.container.querySelector<HTMLElement>('[data-test="pending-item"]')!;

    // 场景 1：等待期内更新文案为新的超长文本，到期应展示最新文案而非旧快照
    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 30));
    text.value = '这是等待期内更新后的最新超长文案内容';
    await nextTick();

    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].textContent?.trim()).toBe('这是等待期内更新后的最新超长文案内容');
    });

    targetEl.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    });

    // 场景 2：等待期内文案变短至不再溢出，到期不应弹窗
    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 30));
    text.value = '短';
    await nextTick();
    await new Promise(resolve => setTimeout(resolve, 140));
    expect(getVisiblePopovers()).toHaveLength(0);

    // 场景 3：等待期内切换为 disabled，到期不应弹窗
    text.value = '再次恢复超长文本用于验证等待期内切换禁用状态';
    await nextTick();
    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 30));
    disabled.value = true;
    await nextTick();
    await new Promise(resolve => setTimeout(resolve, 140));
    expect(getVisiblePopovers()).toHaveLength(0);
  });

  it('从已展示的宿主 A 离开后快速划过宿主 B 并离开，A 的气泡按期关闭不滞留', async () => {
    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', { style: { width: '120px' } }, [
            withDirectives(
              h('div', { 'data-test': 'host-a' }, '宿主 A 的超长文本内容用于验证双宿主切换不滞留'),
              [[overflowTips, {
                delay: 20,
                hideDelay: 80,
              }]],
            ),
            withDirectives(
              h('div', { 'data-test': 'host-b' }, '宿主 B 的超长文本内容用于验证快速划过不滞留'),
              [[overflowTips, {
                delay: 140,
                hideDelay: 80,
              }]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const hostA = screen.container.querySelector<HTMLElement>('[data-test="host-a"]')!;
    const hostB = screen.container.querySelector<HTMLElement>('[data-test="host-b"]')!;

    // 先完整展示 A 的气泡
    hostA.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].textContent).toContain('宿主 A');
    });

    // 离开 A → 在 A 的 hideDelay(80ms) 内进入 B → 在 B 的 showDelay(140ms) 内离开 B
    hostA.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 25));
    hostB.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 35));
    hostB.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));

    // 等待所有定时器到期后，屏幕上不应滞留任何可见气泡
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    }, { timeout: 1000 });
    await new Promise(resolve => setTimeout(resolve, 160));
    expect(getVisiblePopovers()).toHaveLength(0);

    // 从已展示的 A 移到 B 并停留（A 的 hideDelay < B 的 showDelay）时，A 关闭后 B 应正常弹出
    hostA.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()[0]?.textContent).toContain('宿主 A');
    });
    hostA.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    hostB.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].textContent).toContain('宿主 B');
    }, { timeout: 1000 });
  });

  it('禁用态（false / disabled: true）不附加单行截断样式，且动态切换启用/禁用时同步更新', async () => {
    const enabled = shallowRef(false);

    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', { style: { width: '120px' } }, [
            withDirectives(
              h('div', { 'data-test': 'toggle-item' }, '这是一段动态开关测试用的较长文案内容'),
              [[overflowTips, enabled.value]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const targetEl = screen.container.querySelector<HTMLElement>('[data-test="toggle-item"]')!;

    // 初始禁用：不注入 data-overflow-tips-ellipsis，文本保持正常换行
    expect(targetEl.hasAttribute('data-overflow-tips-ellipsis')).toBe(false);
    expect(getComputedStyle(targetEl).whiteSpace).toBe('normal');

    // 切换启用：自动注入单行省略样式
    enabled.value = true;
    await nextTick();
    expect(targetEl.hasAttribute('data-overflow-tips-ellipsis')).toBe(true);
    expect(getComputedStyle(targetEl).whiteSpace).toBe('nowrap');

    // 再次禁用：同步移除单行省略样式
    enabled.value = false;
    await nextTick();
    expect(targetEl.hasAttribute('data-overflow-tips-ellipsis')).toBe(false);
    expect(getComputedStyle(targetEl).whiteSpace).toBe('normal');
  });

  it('关闭倒计时窗口内宿主重渲染不抹掉 hideTimer，移入气泡后重渲染仍保持显示并同步最新内容', async () => {
    const text = shallowRef('关闭倒计时窗口内宿主重渲染回归测试的初始超长文本内容');
    const unrelatedTick = shallowRef(0);

    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', {
            'data-tick': String(unrelatedTick.value),
            'style': { width: '120px' },
          }, [
            withDirectives(
              h('div', { 'data-test': 'rerender-host' }, text.value),
              [[overflowTips, {
                delay: 20,
                hideDelay: 120,
              }]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const targetEl = screen.container.querySelector<HTMLElement>('[data-test="rerender-host"]')!;

    // 1. 展示气泡 → 离开宿主启动 hideDelay → 在倒计时窗口内触发宿主重渲染 → 到期仍正常关闭
    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(1);
    });

    targetEl.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 35));
    unrelatedTick.value += 1;
    text.value = '关闭倒计时期间更新的超长文本内容但气泡仍应按期关闭';
    await nextTick();

    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    }, { timeout: 1000 });

    // 2. 移入气泡保活期间宿主重渲染：气泡保持可见并同步展示最新内容，移出气泡后再关闭
    targetEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(1);
    });
    const popoverEl = getVisiblePopovers()[0];
    targetEl.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    popoverEl.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }));
    await new Promise(resolve => setTimeout(resolve, 40));

    text.value = '鼠标停留在气泡内部期间更新后的最新超长文案内容';
    await nextTick();
    await vi.waitFor(() => {
      const popovers = getVisiblePopovers();
      expect(popovers).toHaveLength(1);
      expect(popovers[0].textContent?.trim()).toBe('鼠标停留在气泡内部期间更新后的最新超长文案内容');
    });

    await new Promise(resolve => setTimeout(resolve, 140));
    expect(getVisiblePopovers()).toHaveLength(1);

    popoverEl.dispatchEvent(new MouseEvent('mouseleave', { bubbles: true }));
    await vi.waitFor(() => {
      expect(getVisiblePopovers()).toHaveLength(0);
    }, { timeout: 1000 });
  });

  it('配置与样式未变化时的无关重渲染不重复调用 getComputedStyle，动态切换多行截断样式时及时同步', async () => {
    const tick = shallowRef(0);
    const multilineStyleActive = shallowRef(false);

    const Host = defineComponent({
      setup() {
        return () => {
          const overflowTips = resolveDirective('overflow-tips')!;
          return h('div', {
            'data-tick': String(tick.value),
            'style': { width: '140px' },
          }, [
            withDirectives(
              h(
                'div',
                {
                  'data-test': 'perf-host',
                  'style': multilineStyleActive.value
                    ? {
                      display: '-webkit-box',
                      overflow: 'hidden',
                      WebkitBoxOrient: 'vertical',
                      WebkitLineClamp: '2',
                    }
                    : undefined,
                },
                `表格无关重渲染计数 ${tick.value} 的超长测试文本`,
              ),
              [[overflowTips]],
            ),
          ]);
        };
      },
    });

    const { screen } = await renderWithApp(Host);
    const targetEl = screen.container.querySelector<HTMLElement>('[data-test="perf-host"]')!;
    expect(targetEl.hasAttribute('data-overflow-tips-ellipsis')).toBe(true);

    const computedStyleSpy = vi.spyOn(window, 'getComputedStyle');
    tick.value += 1;
    await nextTick();
    tick.value += 1;
    await nextTick();
    expect(computedStyleSpy).not.toHaveBeenCalled();

    // 动态切到多行 line-clamp 行内样式时，快照变化会触发重检并移除单行属性
    multilineStyleActive.value = true;
    await nextTick();
    expect(computedStyleSpy).toHaveBeenCalled();
    expect(targetEl.hasAttribute('data-overflow-tips-ellipsis')).toBe(false);
  });
});
