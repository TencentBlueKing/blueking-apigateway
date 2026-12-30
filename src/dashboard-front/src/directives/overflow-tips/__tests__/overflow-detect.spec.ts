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

import { afterEach, describe, expect, it, vi } from 'vitest';
import { isElementTextOverflow, resolveOverflowTipsText } from '../overflow-detect';

const createBoxElement = (options: {
  text?: string
  clientWidth?: number
  scrollWidth?: number
  clientHeight?: number
  scrollHeight?: number
  rectWidth?: number
  rectHeight?: number
  style?: Partial<CSSStyleDeclaration>
} = {}) => {
  const el = document.createElement('div');
  el.textContent = options.text ?? 'demo';
  if (options.style) {
    Object.assign(el.style, options.style);
  }
  Object.defineProperty(el, 'clientWidth', {
    configurable: true,
    value: options.clientWidth ?? 100,
  });
  Object.defineProperty(el, 'scrollWidth', {
    configurable: true,
    value: options.scrollWidth ?? 100,
  });
  Object.defineProperty(el, 'clientHeight', {
    configurable: true,
    value: options.clientHeight ?? 20,
  });
  Object.defineProperty(el, 'scrollHeight', {
    configurable: true,
    value: options.scrollHeight ?? 20,
  });
  vi.spyOn(el, 'getBoundingClientRect').mockReturnValue({
    width: options.rectWidth ?? options.clientWidth ?? 100,
    height: options.rectHeight ?? options.clientHeight ?? 20,
    top: 0,
    left: 0,
    right: options.rectWidth ?? options.clientWidth ?? 100,
    bottom: options.rectHeight ?? options.clientHeight ?? 20,
    x: 0,
    y: 0,
    toJSON: () => ({}),
  });
  document.body.appendChild(el);
  return el;
};

describe('directives/overflow-tips 溢出判定与文本解析', () => {
  afterEach(() => {
    document.body.innerHTML = '';
    vi.restoreAllMocks();
  });

  it('未挂载、隐藏或 overflow 为 visible 的元素不判定为溢出', () => {
    expect(isElementTextOverflow(null)).toBe(false);

    const detached = document.createElement('div');
    expect(isElementTextOverflow(detached)).toBe(false);

    const hidden = createBoxElement({
      clientWidth: 100,
      scrollWidth: 200,
      style: {
        display: 'none',
        overflow: 'hidden',
      },
    });
    expect(isElementTextOverflow(hidden)).toBe(false);

    const visibleOverflow = createBoxElement({
      clientWidth: 100,
      scrollWidth: 200,
      style: {
        overflowX: 'visible',
        overflowY: 'visible',
      },
    });
    expect(isElementTextOverflow(visibleOverflow)).toBe(false);
  });

  it('正确识别单行横向溢出与多行纵向溢出', () => {
    const horizontal = createBoxElement({
      clientWidth: 100,
      scrollWidth: 160,
      style: {
        overflowX: 'hidden',
        whiteSpace: 'nowrap',
        textOverflow: 'ellipsis',
      },
    });
    expect(isElementTextOverflow(horizontal)).toBe(true);

    const vertical = createBoxElement({
      clientHeight: 40,
      scrollHeight: 80,
      style: {
        overflowY: 'hidden',
      },
    });
    expect(isElementTextOverflow(vertical)).toBe(true);

    // 单行 nowrap 宿主因固定高度导致行盒略高于 clientHeight 时，不应误判为纵向溢出
    const singleLineTightHeight = createBoxElement({
      clientWidth: 120,
      scrollWidth: 120,
      clientHeight: 18,
      scrollHeight: 22,
      style: {
        overflowX: 'hidden',
        overflowY: 'hidden',
        whiteSpace: 'nowrap',
        textOverflow: 'ellipsis',
      },
    });
    expect(isElementTextOverflow(singleLineTightHeight)).toBe(false);
  });

  it('借助 Range 真实内容宽度消除高 DPI 亚像素 1px 舍入误报', () => {
    const el = createBoxElement({
      clientWidth: 100,
      scrollWidth: 101,
      rectWidth: 100.4,
      style: {
        overflowX: 'hidden',
        whiteSpace: 'nowrap',
        textOverflow: 'ellipsis',
        paddingLeft: '0px',
        paddingRight: '0px',
        borderLeftWidth: '0px',
        borderRightWidth: '0px',
      },
    });

    vi.spyOn(document, 'createRange').mockReturnValue({
      selectNodeContents: vi.fn(),
      getBoundingClientRect: () => ({
        width: 100.2,
        height: 20,
        top: 0,
        left: 0,
        right: 100.2,
        bottom: 20,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      }),
    } as unknown as Range);
    expect(isElementTextOverflow(el)).toBe(false);

    vi.spyOn(document, 'createRange').mockReturnValue({
      selectNodeContents: vi.fn(),
      getBoundingClientRect: () => ({
        width: 101.2,
        height: 20,
        top: 0,
        left: 0,
        right: 101.2,
        bottom: 20,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      }),
    } as unknown as Range);
    expect(isElementTextOverflow(el)).toBe(true);
  });

  it('优先解析显式 content（含函数与数字），缺省时压缩 DOM 模板空白', () => {
    const el = createBoxElement({
      text: '\n    环境:\n      prod-stage   \n  ',
    });

    expect(resolveOverflowTipsText(el)).toBe('环境: prod-stage');
    expect(resolveOverflowTipsText(el, '  自定义文案  ')).toBe('自定义文案');
    expect(resolveOverflowTipsText(el, 200)).toBe('200');
    expect(resolveOverflowTipsText(el, () => '动态返回值')).toBe('动态返回值');
    expect(resolveOverflowTipsText(el, () => undefined)).toBe('');
  });
});
