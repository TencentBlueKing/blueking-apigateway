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

import { type App, createApp, defineComponent, h, nextTick, shallowRef } from 'vue';
import { Popover } from 'bkui-vue';
import {
  DEFAULT_OVERFLOW_TIPS_HIDE_DELAY,
  DEFAULT_OVERFLOW_TIPS_MAX_WIDTH,
  type IResolvedOverflowTipsConfig,
  type OverflowTipsPlacement,
  type OverflowTipsTheme,
} from './types';

interface IBkPopoverExposed {
  updatePopover?: () => void
}

export interface IOverflowTipsPayload {
  targetEl: HTMLElement
  config: IResolvedOverflowTipsConfig
  text: string
}

const isShow = shallowRef(false);
const referenceEl = shallowRef<HTMLElement | null>(null);
const contentText = shallowRef('');
const placement = shallowRef<OverflowTipsPlacement>('top-start');
const theme = shallowRef<OverflowTipsTheme>('dark');
const extCls = shallowRef('');
const maxWidth = shallowRef<string | number>(DEFAULT_OVERFLOW_TIPS_MAX_WIDTH);
const boundary = shallowRef<string | HTMLElement>('body');
const popoverRef = shallowRef<IBkPopoverExposed | null>(null);

let singletonApp: App | null = null;
let hostContainer: HTMLDivElement | null = null;
let activeHostEl: HTMLElement | null = null;
let pendingHostEl: HTMLElement | null = null;
let activeHideDelay = DEFAULT_OVERFLOW_TIPS_HIDE_DELAY;
let showTimer: ReturnType<typeof setTimeout> | null = null;
let hideTimer: ReturnType<typeof setTimeout> | null = null;
let isPointerInsidePopover = false;
let isEscapeListening = false;

const resolveDefaultBoundary = (): string | HTMLElement => (
  typeof document !== 'undefined' && document.body ? document.body : 'body'
);

const clearShowTimer = () => {
  if (showTimer !== null) {
    clearTimeout(showTimer);
    showTimer = null;
  }
  pendingHostEl = null;
};

const clearHideTimer = () => {
  if (hideTimer !== null) {
    clearTimeout(hideTimer);
    hideTimer = null;
  }
};

const handleDocumentKeydown = (event: KeyboardEvent) => {
  if (event.key === 'Escape' && isShow.value) {
    hideAllImmediately();
  }
};

const attachEscapeListener = () => {
  if (isEscapeListening || typeof document === 'undefined') return;
  document.addEventListener('keydown', handleDocumentKeydown, true);
  isEscapeListening = true;
};

const detachEscapeListener = () => {
  if (!isEscapeListening || typeof document === 'undefined') return;
  document.removeEventListener('keydown', handleDocumentKeydown, true);
  isEscapeListening = false;
};

/**
 * 仅关闭当前正在展示的 active 浮层，不清理其他宿主的 pending showTimer，
 * 避免旧宿主 hideTimer 到期时误取消新宿主正在排队的展示任务。
 */
const closeActivePopover = () => {
  clearHideTimer();
  isPointerInsidePopover = false;
  activeHostEl = null;
  isShow.value = false;
  referenceEl.value = null;
  contentText.value = '';
  detachEscapeListener();
};

const hideAllImmediately = () => {
  clearShowTimer();
  closeActivePopover();
};

const startActiveHideTimer = (closingHost: HTMLElement, hideDelay: number) => {
  clearHideTimer();
  activeHideDelay = hideDelay;
  hideTimer = setTimeout(() => {
    hideTimer = null;
    if (!isPointerInsidePopover && activeHostEl === closingHost) {
      closeActivePopover();
    }
  }, hideDelay);
};

const handleContentMouseenter = () => {
  isPointerInsidePopover = true;
  clearHideTimer();
};

const handleContentMouseleave = () => {
  isPointerInsidePopover = false;
  if (!activeHostEl) return;
  startActiveHideTimer(activeHostEl, activeHideDelay);
};

const OverflowTipsPopoverHost = defineComponent({
  name: 'OverflowTipsPopoverHost',

  setup() {
    return () => h(
      Popover,
      {
        ref: (instance: unknown) => {
          popoverRef.value = (instance as IBkPopoverExposed | null) ?? null;
        },
        isShow: isShow.value,
        reference: referenceEl.value,
        trigger: 'manual',
        allowHtml: false,
        renderDirective: 'if',
        renderType: 'shown',
        popoverDelay: 0,
        placement: placement.value,
        theme: theme.value,
        extCls: extCls.value,
        maxWidth: maxWidth.value,
        boundary: boundary.value,
        onContentMouseenter: handleContentMouseenter,
        onContentMouseleave: handleContentMouseleave,
      },
      {
        content: () => h(
          'span',
          {
            role: 'tooltip',
            style: {
              display: 'block',
              whiteSpace: 'normal',
              overflowWrap: 'break-word',
            },
          },
          contentText.value,
        ),
      },
    );
  },
});

const ensureSingletonMounted = () => {
  if (typeof document === 'undefined' || !document.body) return;
  if (singletonApp && hostContainer?.isConnected) return;

  if (singletonApp) {
    singletonApp.unmount();
    singletonApp = null;
  }
  hostContainer?.remove();

  hostContainer = document.createElement('div');
  hostContainer.dataset.overflowTipsHost = '';
  document.body.appendChild(hostContainer);
  singletonApp = createApp(OverflowTipsPopoverHost);
  singletonApp.mount(hostContainer);
};

/**
 * 仅同步当前浮层的展示内容、配置与定位，不修改既有 hideTimer，
 * 避免宿主在关闭倒计时窗口内重渲染时意外清掉正在进行的关闭任务。
 */
const syncPopoverDisplay = (hostEl: HTMLElement, payload: IOverflowTipsPayload) => {
  activeHideDelay = payload.config.hideDelay;
  referenceEl.value = payload.targetEl;
  contentText.value = payload.text;
  placement.value = payload.config.placement;
  theme.value = payload.config.theme;
  extCls.value = payload.config.extCls;
  maxWidth.value = payload.config.maxWidth;
  boundary.value = payload.config.boundary ?? resolveDefaultBoundary();
  void nextTick(() => {
    if (isShow.value && activeHostEl === hostEl) {
      popoverRef.value?.updatePopover?.();
    }
  });
};

const applyDisplayState = (hostEl: HTMLElement, payload: IOverflowTipsPayload) => {
  // 浮层所有权正式切换至当前宿主，此时再取消旧的关闭倒计时
  clearHideTimer();
  ensureSingletonMounted();
  activeHostEl = hostEl;
  syncPopoverDisplay(hostEl, payload);
  isShow.value = true;
  attachEscapeListener();
};

const commitPendingShow = (
  hostEl: HTMLElement,
  resolvePayload: () => IOverflowTipsPayload | null,
) => {
  showTimer = null;
  if (pendingHostEl !== hostEl || !hostEl.isConnected) {
    pendingHostEl = null;
    return;
  }
  pendingHostEl = null;

  // 到期时重新读取最新配置、溢出状态与文案，避免提交等待期前的陈旧快照
  const latestPayload = resolvePayload();
  if (!latestPayload || !latestPayload.targetEl.isConnected) {
    return;
  }
  applyDisplayState(hostEl, latestPayload);
};

export const scheduleOverflowTipsShow = (
  hostEl: HTMLElement,
  delay: number,
  resolvePayload: () => IOverflowTipsPayload | null,
) => {
  // 回到当前已展示气泡的同一宿主时，立即取消其隐藏倒计时并同步最新状态
  if (isShow.value && activeHostEl === hostEl) {
    clearHideTimer();
    clearShowTimer();
    const latestPayload = resolvePayload();
    if (!latestPayload || !latestPayload.targetEl.isConnected) {
      closeActivePopover();
      return;
    }
    applyDisplayState(hostEl, latestPayload);
    return;
  }

  // 进入新宿主等待展示期间，不提前清除旧宿主的 hideTimer，避免快速划过新宿主后旧气泡滞留
  clearShowTimer();
  pendingHostEl = hostEl;

  if (delay <= 0) {
    commitPendingShow(hostEl, resolvePayload);
    return;
  }

  showTimer = setTimeout(() => {
    commitPendingShow(hostEl, resolvePayload);
  }, delay);
};

export const scheduleOverflowTipsHide = (
  hostEl: HTMLElement,
  hideDelay = DEFAULT_OVERFLOW_TIPS_HIDE_DELAY,
) => {
  if (pendingHostEl === hostEl) {
    clearShowTimer();
    // 兜底：若取消当前待显示任务时旧气泡仍处于显示且未在关闭倒计时中，确保其按期关闭
    if (isShow.value && activeHostEl && activeHostEl !== hostEl && !isPointerInsidePopover && hideTimer === null) {
      startActiveHideTimer(activeHostEl, activeHideDelay);
    }
  }

  if (activeHostEl !== hostEl) {
    return;
  }

  startActiveHideTimer(hostEl, hideDelay);
};

export const hideOverflowTipsForElement = (hostEl: HTMLElement) => {
  if (pendingHostEl === hostEl) {
    clearShowTimer();
  }
  if (activeHostEl === hostEl) {
    closeActivePopover();
  }
};

export const isOverflowTipsActiveForElement = (hostEl: HTMLElement): boolean => (
  isShow.value && activeHostEl === hostEl
);

export const isOverflowTipsPendingForElement = (hostEl: HTMLElement): boolean => (
  pendingHostEl === hostEl
);

export const cancelPendingOverflowTipsForElement = (hostEl: HTMLElement) => {
  if (pendingHostEl === hostEl) {
    clearShowTimer();
  }
};

export const updateActiveOverflowTips = (hostEl: HTMLElement, payload: IOverflowTipsPayload) => {
  if (!isShow.value || activeHostEl !== hostEl) return;
  syncPopoverDisplay(hostEl, payload);
};

/**
 * 销毁全局单例浮层（供自动化测试清理使用）。
 */
export const destroyOverflowTipsSingleton = () => {
  hideAllImmediately();
  if (singletonApp) {
    singletonApp.unmount();
    singletonApp = null;
  }
  if (hostContainer) {
    hostContainer.remove();
    hostContainer = null;
  }
  popoverRef.value = null;
};
