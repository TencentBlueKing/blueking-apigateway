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

import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import mainSource from '@/main.ts?raw';
import projectCss from '@/styles/index.scss?inline';
import scrollbarCss from '@/styles/scrollbar.scss?inline';
import bkuiCss from 'bkui-vue/dist/style.css?inline';
import noticeCss from '@blueking/notice-component/dist/style.css?inline';
import unoCss from 'virtual:uno.css?inline';
import resetCss from '@unocss/reset/tailwind-compat.css?inline';
import highlightCss from 'highlight.js/styles/github.css?inline';
import userSelectorCss from '@blueking/bk-user-selector/vue3/vue3.css?inline';

const styles: Record<string, string> = {
  './styles/index.scss': projectCss,
  './styles/scrollbar.scss': scrollbarCss,
  'bkui-vue/dist/style.css': bkuiCss,
  '@blueking/notice-component/dist/style.css': noticeCss,
  'virtual:uno.css': unoCss,
  '@unocss/reset/tailwind-compat.css': resetCss,
  'highlight.js/styles/github.css': highlightCss,
  '@blueking/bk-user-selector/vue3/vue3.css': userSelectorCss,
};
const mounted: HTMLElement[] = [];
let root: HTMLDivElement;

beforeEach(() => {
  expect(unoCss).toContain('w-4px');
  expect(unoCss).toContain('daf6e5');
  // 以真实入口的顺序加载编译后的项目、库、reset 与 UnoCSS，避免测试自定顺序掩盖回归。
  for (const [, path] of mainSource.matchAll(/import '([^']+)';/g)) {
    if (path in styles) {
      const style = document.createElement('style');
      style.textContent = styles[path];
      document.head.append(style);
      mounted.push(style);
    }
  }
  root = document.createElement('div');
  root.id = 'app';
  document.body.append(root);
  mounted.push(root);
});

afterEach(() => {
  mounted.splice(0).forEach(element => element.remove());
});

describe('入口样式级联兼容', () => {
  it('Skill 网关圆点保留 UnoCSS 指定的 4px 尺寸和间距', () => {
    const dot = root.appendChild(document.createElement('span'));
    dot.className = 'ag-dot w-4px h-4px mr-4px';
    const style = getComputedStyle(dot);
    expect(style.width).toBe('4px');
    expect(style.height).toBe('4px');
    expect(style.marginRight).toBe('4px');
  });

  it.each([
    ['bg-#daf6e5', [218, 246, 229, 255]],
    ['bg-#f5f7fa', [245, 247, 250, 255]],
  ])('MCP 状态圆点保留 %s 的背景色', (background, expected) => {
    const dot = root.appendChild(document.createElement('span'));
    dot.className = `mr-6px ag-dot ${background}`;
    // presetWind4 使用 oklab 序列化颜色；比较实际 sRGB 像素而非计算样式的字符串格式。
    const context = document.createElement('canvas').getContext('2d')!;
    context.fillStyle = getComputedStyle(dot).backgroundColor;
    context.fillRect(0, 0, 1, 1);
    expect(Array.from(context.getImageData(0, 0, 1, 1).data)).toEqual(expected);
  });

  it('库与 reset 加载后原生滚动条基础仍生效', () => {
    const scroller = root.appendChild(document.createElement('div'));
    expect(getComputedStyle(scroller, '::-webkit-scrollbar').width).toBe('4px');
    expect(getComputedStyle(scroller, '::-webkit-scrollbar').height).toBe('4px');
  });
});
