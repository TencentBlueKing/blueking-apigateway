import { nextTick } from 'vue';
import { shallowMount } from '@vue/test-utils';
import { createI18n } from 'vue-i18n';
import { describe, expect, it } from 'vitest';
import ResponseParams from '../response-params/Index.vue';
import FieldSettingsPopover from '../request-params/components/FieldSettingsPopover.vue';

describe('response Schema JSON editing', () => {
  it.each([false, {}, { type: ['integer', 'null'] }])('replaces the original schema with %j and preserves response metadata', async (schema) => {
    const wrapper = shallowMount(ResponseParams, {
      props: { detail: { schema: { responses: { 200: {
        description: 'success',
        headers: { trace: { schema: { type: 'integer' } } },
        content: { 'application/json': { schema: { type: 'integer',
          description: 'old payload' } } },
      } } } } },
      global: { plugins: [createI18n({ legacy: false,
        locale: 'en',
        missingWarn: false,
        fallbackWarn: false })],
      stubs: { BkInput: true,
        BkButton: true,
        AgIcon: true,
        AgIconButton: { name: 'AgIconButton',
          emits: ['click'],
          template: '<button @click="$emit(\'click\')"><slot /></button>' } },
      directives: { 'bk-tooltips': {} } },
    });
    wrapper.findAllComponents({ name: 'AgIconButton' })[0].vm.$emit('click');
    await nextTick();
    wrapper.findComponent({ name: 'ResponseParamsJsonSlider' }).vm.$emit('confirm', { schema });
    await nextTick();
    const saved = await (wrapper.vm as unknown as { getValue: () => Promise<Record<string, unknown>> }).getValue();
    expect(saved).toEqual({ 200: {
      description: 'success',
      headers: { trace: { schema: { type: 'integer' } } },
      content: { 'application/json': { schema } },
    } });
    wrapper.unmount();
  });
});

describe('integer field settings', () => {
  it('uses an OpenAPI-compatible example and rejects fractional integer values', async () => {
    const wrapper = shallowMount(FieldSettingsPopover, {
      props: { type: 'integer',
        schema: { examples: [2] } },
      global: {
        plugins: [createI18n({ legacy: false,
          locale: 'en',
          missingWarn: false,
          fallbackWarn: false })],
        renderStubDefaultSlot: true,
        stubs: {
          BkPopover: { template: '<div><slot /><slot name="content" /></div>' },
          BkInput: { name: 'BkInput',
            props: ['modelValue', 'placeholder'],
            emits: ['update:modelValue', 'blur'],
            template: '<input />' },
          BkButton: true,
          AgIcon: true,
          BkSwitcher: true,
        },
        directives: { 'bk-tooltips': {} },
      },
    });
    const input = wrapper.findAllComponents({ name: 'BkInput' }).find(component => component.props('placeholder') === '请输入示例值')!;
    expect(input.props('modelValue')).toBe('2');
    input.vm.$emit('update:modelValue', '3');
    await nextTick();
    input.vm.$emit('blur');
    await nextTick();
    expect(wrapper.emitted('update:schema')?.at(-1)?.[0]).toEqual({ example: 3 });
    await wrapper.setProps({ schema: { example: 3 } });
    const count = wrapper.emitted('update:schema')?.length;
    input.vm.$emit('update:modelValue', '3.5');
    await nextTick();
    input.vm.$emit('blur');
    await nextTick();
    expect(wrapper.emitted('update:schema')?.length).toBe(count);
    input.vm.$emit('update:modelValue', '');
    await nextTick();
    input.vm.$emit('blur');
    await nextTick();
    expect(wrapper.emitted('update:schema')?.at(-1)?.[0]).toEqual({});
    wrapper.unmount();
  });
});
