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

/* eslint-disable vue/one-component-per-file */
import { type ComputedRef, type InjectionKey, computed, defineComponent, h, inject, provide, reactive } from 'vue';
import { enableAutoUnmount, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { IMCPFormData } from '@/types/mcp-server';
import { DEFAULT_MCP_FORM_DATA } from '../mcp-server-form-defaults';

vi.mock('@/locales', () => ({
  t: (key: string) => key,
}));

vi.mock('@/stores/useEnv', () => ({
  useEnv: () => ({
    env: {
      BK_API_RESOURCE_URL_TMPL: 'https://example.com/{api_name}/{stage_name}/{resource_path}',
    },
  }),
}));

vi.mock('@/stores/useGateway', () => ({
  useGateway: () => ({
    currentGateway: { name: 'demo-gw' },
  }),
}));

vi.mock('bkui-vue', () => ({
  Input: {
    name: 'BkInput',
    template: '<input />',
  },
  TagInput: {
    name: 'TagInput',
    template: '<div class="bk-tag-input" />',
  },
}));

vi.mock('bkui-vue/lib/icon', () => ({
  InfoLine: {
    name: 'InfoLine',
    template: '<i class="info-line" />',
  },
}));

import ServerBasicForm from '../ServerBasicForm.vue';

enableAutoUnmount(afterEach);

interface IRadioGroupContext {
  value: ComputedRef<string>
  select: (value: string) => void
}

const radioGroupKey: InjectionKey<IRadioGroupContext> = Symbol('radioGroup');

const RadioGroupStub = defineComponent({
  name: 'BkRadioGroup',

  props: {
    modelValue: {
      type: String,
      default: '',
    },
  },

  emits: ['update:modelValue'],

  setup(props, { slots, emit }) {
    provide(radioGroupKey, {
      value: computed(() => props.modelValue),
      select: (value: string) => emit('update:modelValue', value),
    });
    return () => h('div', { class: 'bk-radio-group' }, slots.default?.());
  },
});

const RadioStub = defineComponent({
  name: 'BkRadio',

  props: {
    label: {
      type: String,
      default: '',
    },

    disabled: {
      type: Boolean,
      default: false,
    },
  },

  setup(props, { slots }) {
    const group = inject(radioGroupKey);
    const checked = computed(() => (group ? group.value.value === props.label : false));
    const handleChange = () => {
      if (!props.disabled) group?.select(props.label);
    };
    return () => h('label', {
      class: [
        'bk-radio',
        {
          'is-checked': checked.value,
          'is-disabled': props.disabled,
        },
      ],
    }, [
      h('input', {
        type: 'radio',
        value: props.label,
        checked: checked.value,
        disabled: props.disabled,
        onChange: handleChange,
      }),
      slots.default?.(),
    ]);
  },
});

const FormItemStub = {
  name: 'BkFormItem',
  template: '<div class="form-item"><slot name="label" /><slot /></div>',
};

const SelectStub = {
  name: 'BkSelect',
  template: '<div class="bk-select"><slot /></div>',
};

const OptionStub = {
  name: 'BkOption',
  template: '<div class="bk-option" />',
};

const InputStub = {
  name: 'BkInput',
  inheritAttrs: false,
  props: {
    modelValue: {
      type: String,
      default: '',
    },
  },
  emits: ['update:modelValue'],
  template: '<input class="bk-input" :value="modelValue" />',
};

const SwitcherStub = {
  name: 'BkSwitcher',
  props: {
    modelValue: {
      type: Boolean,
      default: false,
    },
  },
  template: '<button class="bk-switcher" type="button" :data-checked="String(Boolean(modelValue))" />',
};

const AgIconStub = {
  name: 'AgIcon',
  template: '<i class="ag-icon" />',
};

interface ITooltipBindingValue {
  disabled?: boolean
  content?: string
}

const tooltipsDirective = {
  mounted(el: HTMLElement, binding: { value?: ITooltipBindingValue }) {
    applyTooltip(el, binding.value);
  },
  updated(el: HTMLElement, binding: { value?: ITooltipBindingValue }) {
    applyTooltip(el, binding.value);
  },
};

function applyTooltip(el: HTMLElement, value?: ITooltipBindingValue) {
  el.dataset.tooltipDisabled = String(Boolean(value?.disabled));
  el.dataset.tooltipContent = value?.content ?? '';
}

const createFormData = (overrides: Partial<IMCPFormData> = {}): IMCPFormData => ({
  ...DEFAULT_MCP_FORM_DATA,
  name: 'weather',
  title: '天气服务',
  description: '查询天气信息的 MCP 服务',
  ...overrides,
});

const mountForm = (options: {
  formData?: IMCPFormData
  isEditMode?: boolean
} = {}) => {
  const formData = reactive(createFormData(options.formData));
  const wrapper = mount(ServerBasicForm, {
    props: {
      formData,
      isEditMode: options.isEditMode ?? false,
      stageList: [],
      categoriesList: [],
    },
    global: {
      directives: {
        'bk-tooltips': tooltipsDirective,
      },
      stubs: {
        AgIcon: AgIconStub,
        BkFormItem: FormItemStub,
        BkSelect: SelectStub,
        BkOption: OptionStub,
        BkInput: InputStub,
        BkSwitcher: SwitcherStub,
        BkRadioGroup: RadioGroupStub,
        BkRadio: RadioStub,
      },
    },
  });
  return {
    formData,
    wrapper,
  };
};

const findRadio = (wrapper: ReturnType<typeof mountForm>['wrapper'], value: string) => wrapper
  .findAll('.bk-radio')
  .find(radio => radio.get('input').attributes('value') === value)!;

describe('views/mcp-server/components/ServerBasicForm', () => {
  it('新建态默认选中 Streamable HTTP，SSE 选项禁用并说明不支持新建', () => {
    const { wrapper } = mountForm();

    const streamableRadio = findRadio(wrapper, 'streamable_http');
    const sseRadio = findRadio(wrapper, 'sse');
    const streamableInput = streamableRadio.get('input').element as HTMLInputElement;
    const sseInput = sseRadio.get('input').element as HTMLInputElement;

    expect(streamableInput.checked).toBe(true);
    expect(streamableInput.disabled).toBe(false);
    expect(sseInput.checked).toBe(false);
    expect(sseInput.disabled).toBe(true);
    expect(sseRadio.classes()).toContain('is-disabled');
    expect(wrapper.text()).toContain('SSE即将下线，不支持新建，仅历史存量可选');
    expect(sseRadio.attributes('data-tooltip-disabled')).toBe('false');
    expect(sseRadio.attributes('data-tooltip-content')).toBe('SSE即将下线，建议使用Streamable HTTP');
  });

  it('新建态无法选中 SSE 选项', async () => {
    const { formData, wrapper } = mountForm();

    const sseRadio = findRadio(wrapper, 'sse');
    await sseRadio.get('input').trigger('change');

    expect(formData.protocol_type).toBe('streamable_http');
    expect((findRadio(wrapper, 'sse').get('input').element as HTMLInputElement).checked).toBe(false);
  });

  it('编辑既有 SSE 服务时保持选中，SSE 与 Streamable HTTP 均可切换', async () => {
    const { formData, wrapper } = mountForm({
      isEditMode: true,
      formData: createFormData({
        protocol_type: 'sse',
      }),
    });

    const streamableRadio = findRadio(wrapper, 'streamable_http');
    const sseRadio = findRadio(wrapper, 'sse');
    const sseInput = sseRadio.get('input').element as HTMLInputElement;

    expect(sseInput.checked).toBe(true);
    expect(sseInput.disabled).toBe(false);
    expect((streamableRadio.get('input').element as HTMLInputElement).disabled).toBe(false);
    expect(sseRadio.attributes('data-tooltip-disabled')).toBe('true');

    await streamableRadio.get('input').trigger('change');
    expect(formData.protocol_type).toBe('streamable_http');
    expect((findRadio(wrapper, 'streamable_http').get('input').element as HTMLInputElement).checked).toBe(true);
  });

  it('编辑 Streamable HTTP 服务时禁止切换为 SSE 并展示下线提示', () => {
    const { wrapper } = mountForm({
      isEditMode: true,
      formData: createFormData({
        protocol_type: 'streamable_http',
      }),
    });

    const streamableRadio = findRadio(wrapper, 'streamable_http');
    const sseRadio = findRadio(wrapper, 'sse');

    expect((streamableRadio.get('input').element as HTMLInputElement).checked).toBe(true);
    expect((sseRadio.get('input').element as HTMLInputElement).disabled).toBe(true);
    expect(sseRadio.attributes('data-tooltip-disabled')).toBe('false');
    expect(sseRadio.attributes('data-tooltip-content')).toBe('SSE即将下线，建议使用Streamable HTTP');
    expect(wrapper.text()).toContain('不推荐，建议使用Streamable HTTP');
  });

  it('编辑 SSE 服务后关闭再新建，恢复默认 Streamable HTTP 且 SSE 重新禁用', async () => {
    const { wrapper } = mountForm({
      isEditMode: true,
      formData: createFormData({
        protocol_type: 'sse',
      }),
    });

    await wrapper.setProps({
      isEditMode: false,
      formData: reactive(createFormData()),
    });

    const streamableInput = findRadio(wrapper, 'streamable_http').get('input').element as HTMLInputElement;
    const sseInput = findRadio(wrapper, 'sse').get('input').element as HTMLInputElement;

    expect(streamableInput.checked).toBe(true);
    expect(sseInput.disabled).toBe(true);
    expect(wrapper.text()).toContain('SSE即将下线，不支持新建，仅历史存量可选');
  });
});
