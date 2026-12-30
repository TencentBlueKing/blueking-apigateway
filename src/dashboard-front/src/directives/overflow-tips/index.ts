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

import type { DirectiveBinding, ObjectDirective } from 'vue';
import './overflow-tips.scss';
import { isElementTextOverflow, resolveOverflowTipsText } from './overflow-detect';
import {
  type IOverflowTipsPayload,
  cancelPendingOverflowTipsForElement,
  hideOverflowTipsForElement,
  isOverflowTipsActiveForElement,
  isOverflowTipsPendingForElement,
  scheduleOverflowTipsHide,
  scheduleOverflowTipsShow,
  updateActiveOverflowTips,
} from './singleton-popover';
import {
  DEFAULT_OVERFLOW_TIPS_DELAY,
  DEFAULT_OVERFLOW_TIPS_HIDE_DELAY,
  DEFAULT_OVERFLOW_TIPS_MAX_WIDTH,
  type IOverflowTipsOptions,
  type IResolvedOverflowTipsConfig,
  type OverflowTipsBindingValue,
  type OverflowTipsPlacement,
  type OverflowTipsTheme,
} from './types';

interface IEllipsisSyncSnapshot {
  disabled: boolean
  multiline: boolean
  hasTargetSelector: boolean
  className: string
  inlineStyle: string
}

interface IOverflowTipsElementState {
  config: IResolvedOverflowTipsConfig
  ellipsisSnapshot: IEllipsisSyncSnapshot
  handleEnter: () => void
  handleLeave: () => void
}

const ELLIPSIS_ATTR = 'data-overflow-tips-ellipsis';

const MODIFIER_PLACEMENTS: readonly OverflowTipsPlacement[] = [
  'top',
  'bottom',
  'left',
  'right',
];

const elementStateMap = new WeakMap<HTMLElement, IOverflowTipsElementState>();

const isOptionsObject = (value: OverflowTipsBindingValue): value is IOverflowTipsOptions => (
  typeof value === 'object' && value !== null
);

const resolveConfig = (
  binding: DirectiveBinding<OverflowTipsBindingValue>,
): IResolvedOverflowTipsConfig => {
  const { value, modifiers } = binding;
  const modifierPlacement = MODIFIER_PLACEMENTS.find(dir => modifiers[dir]);
  const modifierTheme: OverflowTipsTheme | undefined = modifiers.light ? 'light' : undefined;
  const modifierMultiline = Boolean(modifiers.multiline);

  const base: IResolvedOverflowTipsConfig = {
    content: undefined,
    placement: modifierPlacement ?? 'top-start',
    theme: modifierTheme ?? 'dark',
    disabled: false,
    extCls: '',
    maxWidth: DEFAULT_OVERFLOW_TIPS_MAX_WIDTH,
    delay: DEFAULT_OVERFLOW_TIPS_DELAY,
    hideDelay: DEFAULT_OVERFLOW_TIPS_HIDE_DELAY,
    multiline: modifierMultiline,
    targetSelector: '',
    boundary: undefined,
  };

  if (value === undefined || value === null || value === true) {
    return base;
  }

  if (value === false) {
    return {
      ...base,
      disabled: true,
    };
  }

  if (typeof value === 'string' || typeof value === 'number') {
    return {
      ...base,
      content: value,
    };
  }

  if (isOptionsObject(value)) {
    return {
      content: value.content,
      placement: value.placement ?? base.placement,
      theme: value.theme ?? base.theme,
      disabled: Boolean(value.disabled),
      extCls: value.extCls ?? base.extCls,
      maxWidth: value.maxWidth ?? base.maxWidth,
      delay: typeof value.delay === 'number' && value.delay >= 0 ? value.delay : base.delay,
      hideDelay: typeof value.hideDelay === 'number' && value.hideDelay >= 0 ? value.hideDelay : base.hideDelay,
      multiline: value.multiline ?? base.multiline,
      targetSelector: value.targetSelector ?? base.targetSelector,
      boundary: value.boundary,
    };
  }

  return base;
};

const resolveMeasureTarget = (hostEl: HTMLElement, targetSelector: string): HTMLElement => {
  if (!targetSelector) {
    return hostEl;
  }
  return hostEl.querySelector<HTMLElement>(targetSelector) ?? hostEl;
};

const resolveHostPayload = (hostEl: HTMLElement): IOverflowTipsPayload | null => {
  const state = elementStateMap.get(hostEl);
  if (!state || state.config.disabled) {
    return null;
  }

  const targetEl = resolveMeasureTarget(hostEl, state.config.targetSelector);
  if (!isElementTextOverflow(targetEl)) {
    return null;
  }

  const text = resolveOverflowTipsText(targetEl, state.config.content);
  if (!text) {
    return null;
  }

  return {
    targetEl,
    config: state.config,
    text,
  };
};

const evaluateAndShow = (hostEl: HTMLElement) => {
  const payload = resolveHostPayload(hostEl);
  if (!payload) {
    hideOverflowTipsForElement(hostEl);
    return;
  }

  scheduleOverflowTipsShow(hostEl, payload.config.delay, () => resolveHostPayload(hostEl));
};

const handleElementLeave = (hostEl: HTMLElement) => {
  const state = elementStateMap.get(hostEl);
  scheduleOverflowTipsHide(hostEl, state?.config.hideDelay ?? DEFAULT_OVERFLOW_TIPS_HIDE_DELAY);
};

const createEllipsisSyncSnapshot = (
  el: HTMLElement,
  config: IResolvedOverflowTipsConfig,
): IEllipsisSyncSnapshot => ({
  disabled: config.disabled,
  multiline: config.multiline,
  hasTargetSelector: Boolean(config.targetSelector),
  className: el.getAttribute('class') ?? '',
  inlineStyle: el.getAttribute('style') ?? '',
});

const isSameEllipsisSnapshot = (
  prev: IEllipsisSyncSnapshot,
  next: IEllipsisSyncSnapshot,
): boolean => (
  prev.disabled === next.disabled
  && prev.multiline === next.multiline
  && prev.hasTargetSelector === next.hasTargetSelector
  && prev.className === next.className
  && prev.inlineStyle === next.inlineStyle
);

const hasMultilineClampStyle = (el: HTMLElement): boolean => {
  if (typeof window === 'undefined') return false;
  const style = window.getComputedStyle(el);
  const lineClamp = style.webkitLineClamp;
  return style.display === '-webkit-box' || (Boolean(lineClamp) && lineClamp !== 'none');
};

/**
 * 默认自动为启用的单行场景附加截断标记属性（由 overflow-tips.scss 生效），
 * 遇到 disabled、显式 multiline、targetSelector 或已配置 -webkit-line-clamp 时跳过，
 * 避免禁用态意外改动元素排版或破坏多行/外层容器布局。
 */
const syncEllipsisAttr = (el: HTMLElement, config: IResolvedOverflowTipsConfig) => {
  const shouldApplySingleLine = !config.disabled
    && !config.multiline
    && !config.targetSelector
    && !hasMultilineClampStyle(el);
  const hasAttr = el.hasAttribute(ELLIPSIS_ATTR);
  if (shouldApplySingleLine) {
    if (!hasAttr) {
      el.setAttribute(ELLIPSIS_ATTR, '');
    }
    return;
  }
  if (hasAttr) {
    el.removeAttribute(ELLIPSIS_ATTR);
  }
};

const overflowTips: ObjectDirective<HTMLElement, OverflowTipsBindingValue> = {
  mounted(el, binding) {
    const config = resolveConfig(binding);
    const ellipsisSnapshot = createEllipsisSyncSnapshot(el, config);
    syncEllipsisAttr(el, config);
    const handleEnter = () => evaluateAndShow(el);
    const handleLeave = () => handleElementLeave(el);

    el.addEventListener('mouseenter', handleEnter);
    el.addEventListener('mouseleave', handleLeave);
    el.addEventListener('focusin', handleEnter);
    el.addEventListener('focusout', handleLeave);

    elementStateMap.set(el, {
      config,
      ellipsisSnapshot,
      handleEnter,
      handleLeave,
    });
  },
  updated(el, binding) {
    const state = elementStateMap.get(el);
    if (!state) return;

    const nextConfig = resolveConfig(binding);
    state.config = nextConfig;

    // 仅当影响单行截断判定的配置或元素 class/style 变化时才重新检测并同步属性，避免大表重渲染时重复读 getComputedStyle
    const nextSnapshot = createEllipsisSyncSnapshot(el, nextConfig);
    if (!isSameEllipsisSnapshot(state.ellipsisSnapshot, nextSnapshot)) {
      state.ellipsisSnapshot = nextSnapshot;
      syncEllipsisAttr(el, nextConfig);
    }

    if (isOverflowTipsActiveForElement(el)) {
      const payload = resolveHostPayload(el);
      if (!payload) {
        hideOverflowTipsForElement(el);
        return;
      }
      updateActiveOverflowTips(el, payload);
      return;
    }

    if (isOverflowTipsPendingForElement(el)) {
      const payload = resolveHostPayload(el);
      if (!payload) {
        cancelPendingOverflowTipsForElement(el);
      }
    }
  },
  beforeUnmount(el) {
    const state = elementStateMap.get(el);
    if (state) {
      el.removeEventListener('mouseenter', state.handleEnter);
      el.removeEventListener('mouseleave', state.handleLeave);
      el.removeEventListener('focusin', state.handleEnter);
      el.removeEventListener('focusout', state.handleLeave);
      elementStateMap.delete(el);
    }
    el.removeAttribute(ELLIPSIS_ATTR);
    hideOverflowTipsForElement(el);
  },
};

export type {
  IOverflowTipsOptions,
  OverflowTipsBindingValue,
  OverflowTipsContent,
  OverflowTipsPlacement,
  OverflowTipsTheme,
} from './types';
export { destroyOverflowTipsSingleton } from './singleton-popover';
export default overflowTips;
