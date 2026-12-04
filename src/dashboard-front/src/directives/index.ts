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

import type { App, Directive } from 'vue';
import { bkEllipsis, bkTooltips } from 'bkui-vue';
import { stopClickOutside } from '@/utils/stopClickOutside';

interface IClickOutSideElement extends HTMLElement {
  _clickOutSideHandler?: (e: MouseEvent) => void
}

const clickOutSide: Directive<IClickOutSideElement, (e: MouseEvent) => void> = {
  mounted(el, binding) {
    const handler = (e: MouseEvent) => {
      // 先判断元素是否可见，不可见则直接返回
      if (el?.style?.display === 'none' || el?.hidden || stopClickOutside(e)) return;
      // 仅判断点击是否在当前元素外部，避免冗余逻辑
      if (e.target instanceof Node && !el.contains(e.target)) {
        binding.value(e);
      }
    };
    document.addEventListener('click', handler, { passive: true });
    el._clickOutSideHandler = handler;
  },
  unmounted(el) {
    if (el._clickOutSideHandler) {
      document.removeEventListener('click', el._clickOutSideHandler);
    }
  },
  updated(el, binding) {
    if (el._clickOutSideHandler) {
      document.removeEventListener('click', el._clickOutSideHandler);
    }
    const handler = (e: MouseEvent) => {
      if (el?.style?.display === 'none' || el?.hidden || stopClickOutside(e)) return;
      if (e.target instanceof Node && !el.contains(e.target)) {
        binding.value(e);
      }
    };
    document.addEventListener('click', handler, { passive: true });
    el._clickOutSideHandler = handler;
  },
};

const directives: Record<string, Directive> = {
  // 指令对象
  bkTooltips,
  clickOutSide,
  // 文本溢出
  bkEllipsis,
};

export default {
  install(app: App) {
    Object.keys(directives).forEach((key) => {
      app.directive(key, directives[key]);
    });
  },
};
