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

import { defineComponent, h } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import {
  areAllHealthCheckStatusCodesValid,
  isValidHealthCheckStatusCode,
  isValidIntegerInRange,
  isValidOptionalIntegerInRange,
  normalizeHealthCheckStatuses,
  sanitizeOptionalNumericField,
} from '../utils';
import CheckboxCollapse from '../components/CheckboxCollapse.vue';

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

describe('views/backend-services/components/health-checks', () => {
  describe('utils 校验与归一化', () => {
    it('状态码校验仅放行 200-599，归一化保留存量整数去重而不静默丢弃 1xx', () => {
      expect(isValidHealthCheckStatusCode('200')).toBe(true);
      expect(isValidHealthCheckStatusCode(599)).toBe(true);
      expect(isValidHealthCheckStatusCode('199')).toBe(false);
      expect(isValidHealthCheckStatusCode('100')).toBe(false);
      expect(isValidHealthCheckStatusCode('600')).toBe(false);
      expect(isValidHealthCheckStatusCode('abc')).toBe(false);

      // 保留 1xx 存量整数，交由表单规则显式报错，同时去重混合字符串/数字
      expect(normalizeHealthCheckStatuses([200, '200', '302', 199, '500', 'invalid'])).toEqual([200, 302, 199, 500]);
      expect(normalizeHealthCheckStatuses([])).toEqual([]);
      expect(normalizeHealthCheckStatuses(undefined)).toEqual([]);

      expect(areAllHealthCheckStatusCodesValid([200, 302])).toBe(true);
      expect(areAllHealthCheckStatusCodesValid([100, 200])).toBe(false);
      expect(areAllHealthCheckStatusCodesValid([100])).toBe(false);
    });

    it('整数校验拒绝负数、0、小数、布尔值、空白串、科学计数法与超限数值，可选数值允许留空', () => {
      expect(isValidIntegerInRange(1, 1)).toBe(true);
      expect(isValidIntegerInRange('10', 1, 100)).toBe(true);
      expect(isValidIntegerInRange(0, 1)).toBe(false);
      expect(isValidIntegerInRange(-6, 1)).toBe(false);
      expect(isValidIntegerInRange(-5, 1, 100)).toBe(false);
      expect(isValidIntegerInRange(101, 1, 100)).toBe(false);
      expect(isValidIntegerInRange(1.5, 1, 100)).toBe(false);
      expect(isValidIntegerInRange(' 1 ', 1, 100)).toBe(false);
      expect(isValidIntegerInRange('1e2', 1, 100)).toBe(false);
      expect(isValidIntegerInRange(true, 1, 100)).toBe(false);
      expect(isValidIntegerInRange('', 1, 100)).toBe(false);
      expect(isValidIntegerInRange(null, 1, 100)).toBe(false);

      expect(isValidOptionalIntegerInRange(undefined, 1, 254)).toBe(true);
      expect(isValidOptionalIntegerInRange(null, 1, 254)).toBe(true);
      expect(isValidOptionalIntegerInRange('', 1, 254)).toBe(true);
      expect(isValidOptionalIntegerInRange(0, 1, 254)).toBe(false);
      expect(isValidOptionalIntegerInRange(-1, 1, 254)).toBe(false);
      expect(isValidOptionalIntegerInRange(10, 1, 254)).toBe(true);

      const payload: Record<string, unknown> = {
        a: '',
        b: undefined,
        c: '15',
      };
      sanitizeOptionalNumericField(payload, 'a');
      sanitizeOptionalNumericField(payload, 'b');
      sanitizeOptionalNumericField(payload, 'c');
      expect(payload).toEqual({ c: 15 });
    });
  });

  describe('CheckboxCollapse 图标方向与点击热区', () => {
    const BkCheckboxStub = defineComponent({
      name: 'BkCheckbox',

      props: {
        modelValue: Boolean,
        disabled: Boolean,
      },

      setup() {
        return () => h('input', { type: 'checkbox' });
      },
    });

    it('默认收起态图标旋转 -90 度（向右），点击右侧图标区域可正常展开与收起', async () => {
      const wrapper = mount(CheckboxCollapse, {
        props: {
          name: '主动检查',
          desc: '探活说明',
        },
        slots: {
          default: '<div data-test="panel-body">内容</div>',
        },
        global: {
          directives: {
            'bk-tooltips': {},
          },
          stubs: {
            AgIcon: true,
            BkCheckbox: BkCheckboxStub,
            BkOverflowTitle: { template: '<span><slot /></span>' },
          },
        },
      });

      const suffixEl = wrapper.get('.suffix');
      const contentEl = wrapper.get('.content');

      // 默认收起态：箭头带 -rotate-90，内容隐藏
      expect(suffixEl.classes()).toContain('-rotate-90');
      expect(contentEl.attributes('style')).toContain('display: none');

      // 点击最右侧展开图标（冒泡到 .header-trigger），应展开且移除 -rotate-90
      await suffixEl.trigger('click');
      await flushPromises();
      expect(suffixEl.classes()).not.toContain('-rotate-90');
      expect(contentEl.attributes('style') || '').not.toContain('display: none');

      // 再次点击图标应重新收起
      await suffixEl.trigger('click');
      await flushPromises();
      expect(suffixEl.classes()).toContain('-rotate-90');
    });

    it('禁用态下右侧展开按钮呈禁用状态并绑定禁用提示，点击不展开且切换禁用态时自动收起', async () => {
      interface ITooltipBinding {
        content: string
        disabled: boolean
      }
      const tooltipMap = new WeakMap<HTMLElement, ITooltipBinding>();

      const wrapper = mount(CheckboxCollapse, {
        props: {
          name: '被动检查',
          desc: '探活说明',
          disabled: true,
          disabledTips: '请先开启主动健康检查',
        },
        slots: {
          default: '<div data-test="panel-body">内容</div>',
        },
        global: {
          directives: {
            'bk-tooltips': {
              mounted(el: HTMLElement, binding: { value: ITooltipBinding }) {
                tooltipMap.set(el, binding.value);
              },
              updated(el: HTMLElement, binding: { value: ITooltipBinding }) {
                tooltipMap.set(el, binding.value);
              },
            },
          },
          stubs: {
            AgIcon: true,
            BkCheckbox: BkCheckboxStub,
            BkOverflowTitle: { template: '<span><slot /></span>' },
          },
        },
      });

      const prefixEl = wrapper.get('.prefix');
      const triggerEl = wrapper.get('.header-trigger');
      const suffixEl = wrapper.get('.suffix');
      const contentEl = wrapper.get('.content');
      const iconStub = wrapper.get('ag-icon-stub');

      // 禁用态下右侧按钮携带禁用类与语义属性，图标不硬编码正常色，并复用禁用原因提示
      expect(triggerEl.classes()).toContain('is-disabled');
      expect(suffixEl.classes()).toContain('is-disabled');
      expect(suffixEl.attributes('aria-disabled')).toBe('true');
      expect(iconStub.attributes('color')).toBeUndefined();
      expect(tooltipMap.get(prefixEl.element as HTMLElement)).toEqual({
        content: '请先开启主动健康检查',
        disabled: false,
      });
      expect(tooltipMap.get(suffixEl.element as HTMLElement)).toEqual({
        content: '请先开启主动健康检查',
        disabled: false,
      });

      // 禁用态点击右侧按钮保持收起
      await suffixEl.trigger('click');
      await flushPromises();
      expect(suffixEl.classes()).toContain('-rotate-90');
      expect(contentEl.attributes('style')).toContain('display: none');

      // 解除禁用后恢复正常态、关闭禁用提示并可展开
      await wrapper.setProps({
        disabled: false,
        disabledTips: undefined,
      });
      await flushPromises();
      expect(suffixEl.classes()).not.toContain('is-disabled');
      expect(suffixEl.attributes('aria-disabled')).toBe('false');
      expect(tooltipMap.get(suffixEl.element as HTMLElement)).toEqual({
        content: '当前只有一个后端服务地址，存在多个后端服务地址才可以配置健康检查',
        disabled: true,
      });

      await suffixEl.trigger('click');
      await flushPromises();
      expect(suffixEl.classes()).not.toContain('-rotate-90');
      expect(contentEl.attributes('style') || '').not.toContain('display: none');

      // 再次切换为禁用态时应自动收起并重新启用默认禁用提示
      await wrapper.setProps({ disabled: true });
      await flushPromises();
      expect(suffixEl.classes()).toContain('-rotate-90');
      expect(suffixEl.classes()).toContain('is-disabled');
      expect(contentEl.attributes('style')).toContain('display: none');
      expect(tooltipMap.get(suffixEl.element as HTMLElement)).toEqual({
        content: '当前只有一个后端服务地址，存在多个后端服务地址才可以配置健康检查',
        disabled: false,
      });
    });
  });
});
