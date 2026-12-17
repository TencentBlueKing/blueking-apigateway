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
import { enhanceMarkdownTables, hideMarkdownTableTooltip } from '@/utils/markdown-table';

const createRoot = (html: string) => {
  const root = document.createElement('div');
  root.className = 'ag-markdown-view';
  root.innerHTML = html;
  document.body.appendChild(root);
  return root;
};

const setTruncated = (cell: HTMLElement, truncated: boolean) => {
  Object.defineProperty(cell, 'scrollHeight', {
    configurable: true,
    value: truncated ? 120 : 40,
  });
  Object.defineProperty(cell, 'clientHeight', {
    configurable: true,
    value: 40,
  });
};

const getTooltip = () => document.body.querySelector<HTMLElement>('.ag-markdown-table-tooltip');

afterEach(() => {
  hideMarkdownTableTooltip();
  document.body.innerHTML = '';
});

describe('utils/markdown-table', () => {
  it('补齐未处理表格的滚动容器与单元格容器，重复刷新保持幂等', () => {
    const root = createRoot('<table><tbody><tr><td>a</td><td>b</td></tr></tbody></table>');
    const enhancer = enhanceMarkdownTables(root);

    expect(root.querySelectorAll('.ag-markdown-table-wrapper')).toHaveLength(1);
    expect(root.querySelector('table')?.parentElement?.classList.contains('ag-markdown-table-wrapper')).toBe(true);
    expect(root.querySelectorAll('.ag-markdown-table-cell')).toHaveLength(2);

    enhancer.refresh();
    enhanceMarkdownTables(root);

    expect(root.querySelectorAll('.ag-markdown-table-wrapper')).toHaveLength(1);
    expect(root.querySelectorAll('.ag-markdown-table-cell')).toHaveLength(2);
    enhancer.destroy();
  });

  it('已由渲染器包裹的表格不会重复包裹', () => {
    const root = createRoot(`
      <div class="ag-markdown-table-wrapper">
        <table><tbody><tr><td><div class="ag-markdown-table-cell">a</div></td></tr></tbody></table>
      </div>
    `);
    const enhancer = enhanceMarkdownTables(root);

    expect(root.querySelectorAll('.ag-markdown-table-wrapper')).toHaveLength(1);
    expect(root.querySelectorAll('.ag-markdown-table-cell')).toHaveLength(1);
    enhancer.destroy();
  });

  it('截断单元格悬停展示完整内容并保留 <br> 换行，未截断不展示', () => {
    const root = createRoot(`
      <table><tbody>
        <tr><td><div class="ag-markdown-table-cell">line1<br>line2</div></td></tr>
        <tr><td><div class="ag-markdown-table-cell">short</div></td></tr>
      </tbody></table>
    `);
    const enhancer = enhanceMarkdownTables(root);
    const [truncatedCell, normalCell] = Array.from(root.querySelectorAll<HTMLElement>('.ag-markdown-table-cell'));
    setTruncated(truncatedCell, true);
    setTruncated(normalCell, false);

    normalCell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    expect(getTooltip()?.style.display ?? 'none').toBe('none');

    truncatedCell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    const tooltip = getTooltip();
    expect(tooltip).not.toBeNull();
    expect(tooltip?.style.display).toBe('block');
    expect(tooltip?.textContent).toBe('line1\nline2');
    enhancer.destroy();
  });

  it('tooltip 文本按纯文本写入，不解析单元格中的 HTML', () => {
    const root = createRoot('<table><tbody><tr><td><div class="ag-markdown-table-cell"></div></td></tr></tbody></table>');
    const enhancer = enhanceMarkdownTables(root);
    const cell = root.querySelector<HTMLElement>('.ag-markdown-table-cell')!;
    cell.textContent = '<img src=x onerror=alert(1)>';
    setTruncated(cell, true);

    cell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));

    const tooltip = getTooltip();
    expect(tooltip?.textContent).toBe('<img src=x onerror=alert(1)>');
    expect(tooltip?.children).toHaveLength(0);
    expect(tooltip?.querySelector('img')).toBeNull();
    enhancer.destroy();
  });

  it('内容高于视口时 tooltip 仍限制在视口内展示', () => {
    const root = createRoot('<table><tbody><tr><td><div class="ag-markdown-table-cell">long</div></td></tr></tbody></table>');
    const enhancer = enhanceMarkdownTables(root);
    const cell = root.querySelector<HTMLElement>('.ag-markdown-table-cell')!;
    setTruncated(cell, true);
    vi.spyOn(window, 'innerHeight', 'get').mockReturnValue(200);
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
      if (this.classList.contains('ag-markdown-table-tooltip')) {
        return {
          width: 420,
          height: 300,
          top: 0,
          left: 0,
          right: 420,
          bottom: 300,
          x: 0,
          y: 0,
          toJSON: () => ({}),
        } as DOMRect;
      }
      if (this.classList.contains('ag-markdown-table-cell')) {
        return {
          width: 80,
          height: 40,
          top: 100,
          left: 20,
          right: 100,
          bottom: 140,
          x: 20,
          y: 100,
          toJSON: () => ({}),
        } as DOMRect;
      }
      return {
        width: 0,
        height: 0,
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      } as DOMRect;
    });

    cell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));

    expect(getTooltip()?.style.top).toBe('8px');
    enhancer.destroy();
  });

  it('悬停 tooltip 时保持展示，离开后再延迟隐藏', () => {
    vi.useFakeTimers();
    const root = createRoot('<table><tbody><tr><td><div class="ag-markdown-table-cell">long</div></td></tr></tbody></table>');
    const enhancer = enhanceMarkdownTables(root);
    const cell = root.querySelector<HTMLElement>('.ag-markdown-table-cell')!;
    setTruncated(cell, true);

    cell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    const tooltip = getTooltip()!;
    expect(tooltip.style.display).toBe('block');

    root.dispatchEvent(new MouseEvent('mouseleave'));
    expect(tooltip.style.display).toBe('block');

    tooltip.dispatchEvent(new MouseEvent('mouseenter'));
    vi.advanceTimersByTime(300);
    expect(tooltip.style.display).toBe('block');

    tooltip.dispatchEvent(new Event('scroll'));
    expect(tooltip.style.display).toBe('block');

    tooltip.dispatchEvent(new MouseEvent('mouseleave'));
    vi.advanceTimersByTime(300);
    expect(tooltip.style.display).toBe('none');
    enhancer.destroy();
    vi.useRealTimers();
  });

  it('销毁增强器或根节点清空后隐藏 tooltip 并解除监听，root 为空安全返回', () => {
    const root = createRoot('<table><tbody><tr><td><div class="ag-markdown-table-cell">long</div></td></tr></tbody></table>');
    const enhancer = enhanceMarkdownTables(root);
    const cell = root.querySelector<HTMLElement>('.ag-markdown-table-cell')!;
    setTruncated(cell, true);

    cell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    const tooltip = getTooltip()!;
    expect(tooltip.style.display).toBe('block');

    enhancer.destroy();
    expect(tooltip.style.display).toBe('none');

    cell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    expect(tooltip.style.display).toBe('none');

    const root2 = createRoot('<table><tbody><tr><td><div class="ag-markdown-table-cell">long</div></td></tr></tbody></table>');
    const enhancer2 = enhanceMarkdownTables(root2);
    const cell2 = root2.querySelector<HTMLElement>('.ag-markdown-table-cell')!;
    setTruncated(cell2, true);
    cell2.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    expect(getTooltip()?.style.display).toBe('block');

    expect(enhanceMarkdownTables(null)).toBeDefined();
    expect(getTooltip()?.style.display).toBe('none');
    enhancer2.destroy();
  });

  it('不同根节点的刷新与销毁互不影响对方 tooltip', () => {
    const rootA = createRoot('<table><tbody><tr><td><div class="ag-markdown-table-cell">A</div></td></tr></tbody></table>');
    const rootB = createRoot('<table><tbody><tr><td><div class="ag-markdown-table-cell">B</div></td></tr></tbody></table>');
    const enhancerA = enhanceMarkdownTables(rootA);
    const enhancerB = enhanceMarkdownTables(rootB);
    const cellA = rootA.querySelector<HTMLElement>('.ag-markdown-table-cell')!;
    setTruncated(cellA, true);

    cellA.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    expect(getTooltip()?.style.display).toBe('block');

    enhancerB.refresh();
    expect(getTooltip()?.style.display).toBe('block');

    enhancerB.destroy();
    expect(getTooltip()?.style.display).toBe('block');

    enhancerA.destroy();
    expect(getTooltip()?.style.display).toBe('none');
  });
});
