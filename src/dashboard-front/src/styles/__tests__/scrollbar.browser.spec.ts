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

import { afterEach, describe, expect, it } from 'vitest';
import { cdp, userEvent } from 'vitest/browser';
import type {} from '@vitest/browser-playwright';
import '@/styles/index.scss';
import '@/styles/scrollbar.scss';
import './fixtures.scss';

const roots: HTMLElement[] = [];

function createRoot(attributes: Record<string, string> = {}) {
  const root = document.createElement('div');
  for (const [name, value] of Object.entries(attributes)) {
    root.setAttribute(name, value);
  }
  document.body.append(root);
  roots.push(root);
  return root;
}

function createScroller(root: HTMLElement, attributes: Record<string, string> = {}) {
  const scroller = document.createElement('div');
  scroller.className = 'scrollbar-fixture';
  for (const [name, value] of Object.entries(attributes)) {
    scroller.setAttribute(name, value);
  }
  const content = document.createElement('div');
  content.className = 'scrollbar-fixture-content';
  content.textContent = 'Long content';
  scroller.append(content);
  root.append(scroller);
  return scroller;
}

function expectReachable(scroller: HTMLElement) {
  expect(scroller.scrollWidth).toBeGreaterThan(scroller.clientWidth);
  expect(scroller.scrollHeight).toBeGreaterThan(scroller.clientHeight);
  scroller.scrollTo(scroller.scrollWidth, scroller.scrollHeight);
  expect(scroller.scrollLeft).toBe(scroller.scrollWidth - scroller.clientWidth);
  expect(scroller.scrollTop).toBe(scroller.scrollHeight - scroller.clientHeight);
}

afterEach(() => {
  roots.splice(0).forEach(root => root.remove());
});

describe('受控原生滚动条基础', () => {
  it('forced-colors 下恢复浏览器样式，同时保留滚动内容可达', async () => {
    const session = cdp();
    await session.send('Emulation.setEmulatedMedia', {
      features: [{
        name: 'forced-colors',
        value: 'active',
      }],
    });
    try {
      const scroller = createScroller(createRoot({ id: 'app' }));
      expect(matchMedia('(forced-colors: active)').matches).toBe(true);
      expect(getComputedStyle(scroller, '::-webkit-scrollbar').width).toBe('auto');
      expect(getComputedStyle(scroller).scrollbarColor).toBe('auto');
      expectReachable(scroller);
    }
    finally {
      await session.send('Emulation.setEmulatedMedia', { features: [] });
    }
  });

  it('键盘和滚轮仍驱动原有滚动拥有者', async () => {
    const scroller = createScroller(createRoot({ id: 'app' }));
    scroller.tabIndex = 0;
    scroller.focus();
    await userEvent.keyboard('{ArrowDown}');
    await expect.poll(() => scroller.scrollTop).toBeGreaterThan(0);
    const position = scroller.scrollTop;
    // 直接对夹具派发真实浏览器输入，避免通用 div 定位器随测试宿主变化
    const bounds = scroller.getBoundingClientRect();
    await cdp().send('Input.dispatchMouseEvent', {
      type: 'mouseWheel',
      x: bounds.left + 40,
      y: bounds.top + 40,
      deltaX: 0,
      deltaY: 100,
    });
    await expect.poll(() => scroller.scrollTop).toBeGreaterThan(position);
  });

  it('应用内横纵双轴均为 4px，默认色/圆角一致且右端和底部可达', () => {
    const scroller = createScroller(createRoot({ id: 'app' }));
    const bar = getComputedStyle(scroller, '::-webkit-scrollbar');
    const thumb = getComputedStyle(scroller, '::-webkit-scrollbar-thumb');
    expect(bar.width).toBe('4px');
    expect(bar.height).toBe('4px');
    expect(bar.backgroundColor).toBe('rgb(243, 244, 245)');
    expect(thumb.backgroundColor).toBe('rgb(196, 198, 204)');
    expect(thumb.borderRadius).toBe('2px');
    expect(getComputedStyle(scroller).scrollbarWidth).toBe('auto');
    expect(getComputedStyle(scroller).scrollbarColor).toBe('auto');
    expect(getComputedStyle(scroller).scrollbarGutter).toBe('auto');
    expectReachable(scroller);
  });

  it('透明变体同时控制本体、轨道和双轴交界，深色变体使用集中颜色', () => {
    const root = createRoot({ id: 'app' });
    const transparent = createScroller(root, { 'data-ag-scrollbar': 'transparent' });
    for (const pseudo of ['::-webkit-scrollbar', '::-webkit-scrollbar-track', '::-webkit-scrollbar-corner']) {
      expect(getComputedStyle(transparent, pseudo).backgroundColor).toBe('rgba(0, 0, 0, 0)');
    }
    const dark = createScroller(root, { 'data-ag-scrollbar': 'dark' });
    expect(getComputedStyle(dark, '::-webkit-scrollbar').backgroundColor).toBe('rgb(30, 30, 30)');
    expect(getComputedStyle(dark, '::-webkit-scrollbar-thumb').backgroundColor).toBe('rgb(94, 94, 94)');
    expectReachable(transparent);
    expectReachable(dark);
  });

  it('仅标记的 Teleport 范围启用默认样式，页面范围外保持原生', () => {
    const outside = createScroller(createRoot());
    const teleported = createScroller(createRoot({ 'data-ag-scrollbar-scope': '' }));
    expect(getComputedStyle(outside, '::-webkit-scrollbar').width).toBe('auto');
    expect(getComputedStyle(teleported, '::-webkit-scrollbar').width).toBe('4px');
    expectReachable(teleported);
  });

  it.each(['native', 'external'])('%s 边界排除整个子树，嵌套 scope 无法重新启用', (variant) => {
    const root = createRoot({ id: 'app' });
    const boundary = createScroller(root, { 'data-ag-scrollbar': variant });
    const child = createScroller(boundary, { 'data-ag-scrollbar-scope': '' });
    expect(getComputedStyle(boundary, '::-webkit-scrollbar').width).toBe('auto');
    expect(getComputedStyle(child, '::-webkit-scrollbar').width).toBe('auto');
    expect(getComputedStyle(child).scrollbarColor).toBe('auto');
    expectReachable(child);
  });

  it.each(['monaco-editor', 'bk-scrollbar', 'is-bk-scrollbar'])('保留 %s 的内部滚动机制', (className) => {
    const root = createRoot({ id: 'app' });
    const boundary = document.createElement('div');
    boundary.className = className;
    root.append(boundary);
    const scroller = createScroller(boundary);
    expect(getComputedStyle(scroller, '::-webkit-scrollbar').width).toBe('auto');
    expect(getComputedStyle(scroller).scrollbarColor).toBe('auto');
    expectReachable(scroller);
  });

  it('低优先级默认允许存量局部规则覆盖，既有 mixin 在范围外仍可复用', () => {
    const override = createScroller(createRoot({ id: 'app' }));
    override.classList.add('scrollbar-fixture-override');
    expect(getComputedStyle(override, '::-webkit-scrollbar').width).toBe('6px');
    const local = createScroller(createRoot());
    local.classList.add('scrollbar-fixture-local');
    expect(getComputedStyle(local, '::-webkit-scrollbar').height).toBe('4px');
    expectReachable(local);
  });
});
