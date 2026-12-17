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

const TABLE_WRAPPER_CLASS = 'ag-markdown-table-wrapper';
const TABLE_CELL_CLASS = 'ag-markdown-table-cell';
const TABLE_TOOLTIP_CLASS = 'ag-markdown-table-tooltip';

// 与 app-doc.scss 中 $markdown-table-tooltip-edge 保持一致
const VIEWPORT_MARGIN = 8;
const TOOLTIP_GAP = 6;
const TOOLTIP_HIDE_DELAY = 150;

const BLOCK_TAGS = new Set(['P', 'DIV', 'LI', 'PRE', 'BLOCKQUOTE']);

export interface IMarkdownTableEnhancer {
  refresh: () => void
  destroy: () => void
}

const noopEnhancer: IMarkdownTableEnhancer = {
  refresh: () => {
  },
  destroy: () => {
  },
};

const enhancers = new WeakMap<HTMLElement, IMarkdownTableEnhancer>();

let tooltipElement: HTMLDivElement | null = null;
let activeCell: HTMLElement | null = null;
let activeRoot: HTMLElement | null = null;
let hideTimer: ReturnType<typeof setTimeout> | null = null;

const isCellTruncated = (cell: HTMLElement) => cell.scrollHeight > cell.clientHeight + 1;

/**
 * 提取单元格纯文本，保留 <br> 与块级元素换行
 */
const getCellText = (cell: HTMLElement) => {
  const parts: string[] = [];
  const walk = (node: Node) => {
    if (node.nodeType === Node.TEXT_NODE) {
      parts.push(node.textContent ?? '');
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    const element = node as HTMLElement;
    if (element.tagName === 'BR') {
      parts.push('\n');
      return;
    }
    if (BLOCK_TAGS.has(element.tagName)) {
      parts.push('\n');
      element.childNodes.forEach(walk);
      parts.push('\n');
      return;
    }
    element.childNodes.forEach(walk);
  };
  cell.childNodes.forEach(walk);
  return parts.join('')
    .replace(/\u00a0/g, ' ')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
};

const cancelHideMarkdownTableTooltip = () => {
  if (hideTimer !== null) {
    clearTimeout(hideTimer);
    hideTimer = null;
  }
};

export const hideMarkdownTableTooltip = () => {
  cancelHideMarkdownTableTooltip();
  activeCell = null;
  activeRoot = null;
  if (tooltipElement) {
    tooltipElement.style.display = 'none';
  }
  if (typeof window !== 'undefined') {
    window.removeEventListener('scroll', handleGlobalScroll, true);
    window.removeEventListener('resize', handleGlobalScroll);
  }
};

const scheduleHideMarkdownTableTooltip = () => {
  cancelHideMarkdownTableTooltip();
  hideTimer = setTimeout(() => {
    hideTimer = null;
    hideMarkdownTableTooltip();
  }, TOOLTIP_HIDE_DELAY);
};

const getTooltipElement = () => {
  if (!tooltipElement || !tooltipElement.isConnected) {
    tooltipElement = document.createElement('div');
    tooltipElement.className = TABLE_TOOLTIP_CLASS;
    tooltipElement.style.display = 'none';
    tooltipElement.addEventListener('mouseenter', cancelHideMarkdownTableTooltip);
    tooltipElement.addEventListener('mouseleave', scheduleHideMarkdownTableTooltip);
    document.body.appendChild(tooltipElement);
  }
  return tooltipElement;
};

const handleGlobalScroll = (event?: Event) => {
  const target = event?.target;
  // 提示内容自身滚动（长内容查看）时不隐藏
  if (tooltipElement && target instanceof Node && tooltipElement.contains(target)) return;
  hideMarkdownTableTooltip();
};

const showMarkdownTableTooltip = (cell: HTMLElement, root: HTMLElement) => {
  const content = getCellText(cell);
  if (!content || !isCellTruncated(cell)) {
    if (activeRoot === root) {
      hideMarkdownTableTooltip();
    }
    return;
  }
  cancelHideMarkdownTableTooltip();
  activeCell = cell;
  activeRoot = root;

  const tooltipEl = getTooltipElement();
  // 使用 textContent 写入，避免把单元格内容当 HTML 注入
  tooltipEl.textContent = content;
  tooltipEl.style.display = 'block';
  tooltipEl.style.left = '0';
  tooltipEl.style.top = '0';

  const cellRect = cell.getBoundingClientRect();
  const tooltipRect = tooltipEl.getBoundingClientRect();
  const maxLeft = Math.max(VIEWPORT_MARGIN, window.innerWidth - tooltipRect.width - VIEWPORT_MARGIN);
  const left = Math.max(VIEWPORT_MARGIN, Math.min(cellRect.left, maxLeft));
  let top = cellRect.bottom + TOOLTIP_GAP;
  // 下方空间不足时展示在单元格上方，并限制在视口内，超长内容由 max-height 滚动展示
  if (top + tooltipRect.height > window.innerHeight - VIEWPORT_MARGIN) {
    top = cellRect.top - tooltipRect.height - TOOLTIP_GAP;
  }
  top = Math.max(VIEWPORT_MARGIN, top);
  tooltipEl.style.left = `${left}px`;
  tooltipEl.style.top = `${top}px`;

  window.addEventListener('scroll', handleGlobalScroll, true);
  window.addEventListener('resize', handleGlobalScroll);
};

/**
 * 为未经统一渲染器处理的表格补齐横向滚动容器与单元格折叠容器
 */
const wrapMarkdownTables = (root: HTMLElement) => {
  root.querySelectorAll<HTMLTableElement>('table').forEach((table) => {
    if (!table.parentElement?.classList.contains(TABLE_WRAPPER_CLASS)) {
      const wrapper = document.createElement('div');
      wrapper.className = TABLE_WRAPPER_CLASS;
      table.parentNode?.insertBefore(wrapper, table);
      wrapper.appendChild(table);
    }

    table.querySelectorAll<HTMLTableCellElement>('td').forEach((td) => {
      if (td.querySelector(`:scope > .${TABLE_CELL_CLASS}`)) return;
      const cell = document.createElement('div');
      cell.className = TABLE_CELL_CLASS;
      while (td.firstChild) {
        cell.appendChild(td.firstChild);
      }
      td.appendChild(cell);
    });
  });
};

/**
 * 统一增强 Markdown 表格：
 * - 补齐横向滚动容器与单元格折叠容器
 * - 单元格内容折叠时，悬停展示完整内容的 tooltip（超长内容在提示内滚动查看）
 * 返回可销毁的增强器，调用方应在组件卸载或根节点替换时调用 destroy
 */
export const enhanceMarkdownTables = (root: HTMLElement | null | undefined): IMarkdownTableEnhancer => {
  if (!root) {
    hideMarkdownTableTooltip();
    return noopEnhancer;
  }

  const existing = enhancers.get(root);
  if (existing) {
    existing.refresh();
    return existing;
  }

  const handleMouseOver = (event: MouseEvent) => {
    const target = event.target as HTMLElement | null;
    const cell = target?.closest<HTMLElement>(`.${TABLE_CELL_CLASS}`);
    if (!cell || !root.contains(cell)) {
      if (activeCell && root.contains(activeCell)) {
        scheduleHideMarkdownTableTooltip();
      }
      return;
    }
    cancelHideMarkdownTableTooltip();
    if (cell === activeCell) return;
    showMarkdownTableTooltip(cell, root);
  };

  const handleMouseLeave = () => {
    if (activeCell && root.contains(activeCell)) {
      scheduleHideMarkdownTableTooltip();
    }
  };

  root.addEventListener('mouseover', handleMouseOver);
  root.addEventListener('mouseleave', handleMouseLeave);

  const enhancer: IMarkdownTableEnhancer = {
    refresh: () => {
      if (activeRoot === root) {
        hideMarkdownTableTooltip();
      }
      wrapMarkdownTables(root);
    },
    destroy: () => {
      root.removeEventListener('mouseover', handleMouseOver);
      root.removeEventListener('mouseleave', handleMouseLeave);
      enhancers.delete(root);
      if (activeRoot === root) {
        hideMarkdownTableTooltip();
      }
    },
  };
  enhancers.set(root, enhancer);
  enhancer.refresh();
  return enhancer;
};
