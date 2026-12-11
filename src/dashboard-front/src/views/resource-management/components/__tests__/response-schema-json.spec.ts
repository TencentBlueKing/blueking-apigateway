import { nextTick } from 'vue';
import { shallowMount } from '@vue/test-utils';
import { createI18n } from 'vue-i18n';
import { describe, expect, it } from 'vitest';
import RequestParams from '../request-params/Index.vue';
import ResponseParams from '../response-params/Index.vue';
import FieldSettingsPopover from '../request-params/components/FieldSettingsPopover.vue';

const createResponseMountOptions = () => ({
  plugins: [createI18n({
    legacy: false,
    locale: 'en',
    missingWarn: false,
    fallbackWarn: false,
  })],
  stubs: {
    BkInput: true,
    BkButton: {
      name: 'BkButton',
      emits: ['click'],
      template: '<button @click="$emit(\'click\')"><slot /></button>',
    },
    AgIcon: true,
    AgIconButton: {
      name: 'AgIconButton',
      emits: ['click'],
      template: '<button @click="$emit(\'click\')"><slot /></button>',
    },
  },
  directives: { 'bk-tooltips': {} },
});

describe('response Schema JSON editing', () => {
  it.each([false, {}, { type: ['integer', 'null'] }])('replaces the original schema with %j and preserves response metadata', async (schema) => {
    const wrapper = shallowMount(ResponseParams, {
      props: {
        detail: {
          schema: {
            responses: {
              200: {
                description: 'success',
                headers: { trace: { schema: { type: 'integer' } } },
                content: {
                  'application/json': {
                    schema: {
                      type: 'integer',
                      description: 'old payload',
                    },
                  },
                },
              },
            },
          },
        },
      },
      global: {
        plugins: [createI18n({
          legacy: false,
          locale: 'en',
          missingWarn: false,
          fallbackWarn: false,
        })],
        stubs: {
          BkInput: true,
          BkButton: true,
          AgIcon: true,
          AgIconButton: {
            name: 'AgIconButton',
            emits: ['click'],
            template: '<button @click="$emit(\'click\')"><slot /></button>',
          },
        },
        directives: { 'bk-tooltips': {} },
      },
    });
    wrapper.findAllComponents({ name: 'AgIconButton' })[0].vm.$emit('click');
    await nextTick();
    wrapper.findComponent({ name: 'ResponseParamsJsonSlider' }).vm.$emit('confirm', { schema });
    await nextTick();
    const saved = await (wrapper.vm as unknown as { getValue: () => Promise<Record<string, unknown>> }).getValue();
    expect(saved).toEqual({
      200: {
        description: 'success',
        headers: { trace: { schema: { type: 'integer' } } },
        content: { 'application/json': { schema } },
      },
    });
    wrapper.unmount();
  });

  it('keeps a contentless 204 response unchanged when confirming the JSON editor without edits', async () => {
    const wrapper = shallowMount(ResponseParams, {
      props: {
        detail: {
          schema: {
            responses: {
              204: { description: 'no content' },
            },
          },
        },
      },
      global: createResponseMountOptions(),
    });

    wrapper.findAllComponents({ name: 'AgIconButton' })[0].vm.$emit('click');
    await nextTick();

    const slider = wrapper.findComponent({ name: 'ResponseParamsJsonSlider' });
    const initialJson = JSON.parse(slider.props('source') as string);
    // 无 content 响应回显对象骨架而非空 {}，未改动直接确认不生成 content 且保持根节点为 object。
    expect(initialJson).toEqual({ schema: { type: 'object' } });

    slider.vm.$emit('confirm', initialJson);
    await nextTick();

    const table = wrapper.findComponent({ name: 'ResponseParameterTable' });
    expect((table.props('modelValue') as { type: string }).type).toBe('object');
    const saved = await (wrapper.vm as unknown as { getValue: () => Promise<Record<string, unknown>> }).getValue();
    expect(saved).toEqual({ 204: { description: 'no content' } });

    // 主动在 JSON 侧栏为 204 补充字段定义后确认，应正常写入 content。
    wrapper.findAllComponents({ name: 'AgIconButton' })[0].vm.$emit('click');
    await nextTick();
    slider.vm.$emit('confirm', {
      schema: {
        type: 'object',
        properties: { ok: { type: 'boolean' } },
      },
    });
    await nextTick();
    const updated = await (wrapper.vm as unknown as { getValue: () => Promise<Record<string, unknown>> }).getValue();
    expect(updated).toEqual({
      204: {
        description: 'no content',
        content: {
          'application/json': {
            schema: {
              type: 'object',
              properties: { ok: { type: 'boolean' } },
            },
          },
        },
      },
    });
    wrapper.unmount();
  });

  it('preserves independent schema description after JSON editing on a newly created response', async () => {
    const wrapper = shallowMount(ResponseParams, {
      props: { detail: {} },
      global: createResponseMountOptions(),
    });

    // 新增一个默认 200 响应并将根行说明设为 success。
    wrapper.find('.add-response-button').trigger('click');
    await nextTick();
    const table = wrapper.findComponent({ name: 'ResponseParameterTable' });
    const root = table.props('modelValue') as { description: string };
    root.description = 'success';
    await nextTick();

    wrapper.findAllComponents({ name: 'AgIconButton' })[0].vm.$emit('click');
    await nextTick();
    const slider = wrapper.findComponent({ name: 'ResponseParamsJsonSlider' });
    slider.vm.$emit('confirm', {
      schema: {
        type: 'integer',
        description: 'payload',
      },
    });
    await nextTick();

    const saved = await (wrapper.vm as unknown as { getValue: () => Promise<Record<string, unknown>> }).getValue();
    expect(saved).toEqual({
      200: {
        description: 'success',
        content: {
          'application/json': {
            schema: {
              type: 'integer',
              description: 'payload',
            },
          },
        },
      },
    });

    // JSON 未提供 schema.description 时，也不应将响应说明回填覆盖到 schema 中。
    wrapper.findAllComponents({ name: 'AgIconButton' })[0].vm.$emit('click');
    await nextTick();
    slider.vm.$emit('confirm', { schema: { type: 'integer' } });
    await nextTick();
    const withoutSchemaDesc = await (
      wrapper.vm as unknown as { getValue: () => Promise<Record<string, unknown>> }
    ).getValue();
    expect(withoutSchemaDesc).toEqual({
      200: {
        description: 'success',
        content: {
          'application/json': {
            schema: { type: 'integer' },
          },
        },
      },
    });
    wrapper.unmount();
  });

  it.each([
    {
      description: 'updated response',
      schema: {
        type: 'integer',
        description: 'payload',
      },
    },
    {
      description: 'updated response',
      content: {
        'application/json': {
          schema: {
            type: 'integer',
            description: 'payload',
          },
        },
      },
    },
  ])('applies response-level description from JSON without polluting schema description: %j', async (payload) => {
    const wrapper = shallowMount(ResponseParams, {
      props: {
        detail: {
          schema: {
            responses: {
              200: {
                description: 'old response',
                content: {
                  'application/json': {
                    schema: { type: 'string' },
                  },
                },
              },
            },
          },
        },
      },
      global: createResponseMountOptions(),
    });

    wrapper.findAllComponents({ name: 'AgIconButton' })[0].vm.$emit('click');
    await nextTick();
    wrapper.findComponent({ name: 'ResponseParamsJsonSlider' }).vm.$emit('confirm', payload);
    await nextTick();

    const saved = await (
      wrapper.vm as unknown as { getValue: () => Promise<Record<string, unknown>> }
    ).getValue();
    expect(saved).toEqual({
      200: {
        description: 'updated response',
        content: {
          'application/json': {
            schema: {
              type: 'integer',
              description: 'payload',
            },
          },
        },
      },
    });
    wrapper.unmount();
  });
});

describe('request Schema JSON import with backend version format', () => {
  it('accepts OpenAPI 3.1 syntax when detail.schema.version is OpenAPIV3.1', async () => {
    const wrapper = shallowMount(RequestParams, {
      props: {
        detail: {
          schema: {
            version: 'OpenAPIV3.1',
          },
        },
      },
      global: {
        plugins: [createI18n({
          legacy: false,
          locale: 'en',
          missingWarn: false,
          fallbackWarn: false,
        })],
        stubs: {
          BkCheckbox: true,
          BkTab: true,
          BkTabPanel: true,
          BkButton: true,
          AgDropdown: true,
        },
      },
    });

    const slider = wrapper.findComponent({ name: 'RequestParamsJsonSlider' });
    slider.vm.$emit('confirm', {
      requestBody: {
        content: {
          'application/json': {
            schema: {
              type: ['integer', 'null'],
              minimum: 0,
            },
          },
        },
      },
    });
    await nextTick();

    expect(slider.props('error')).toBe('');
    const saved = await (wrapper.vm as unknown as { getValue: () => Promise<{ requestBody?: unknown }> }).getValue();
    expect(saved.requestBody).toMatchObject({
      content: {
        'application/json': {
          schema: {
            type: ['integer', 'null'],
            minimum: 0,
          },
        },
      },
    });
    wrapper.unmount();
  });
});

describe('integer field settings', () => {
  it('uses an OpenAPI-compatible example and rejects fractional integer values', async () => {
    const wrapper = shallowMount(FieldSettingsPopover, {
      props: {
        type: 'integer',
        schema: { examples: [2] },
      },
      global: {
        plugins: [createI18n({
          legacy: false,
          locale: 'en',
          missingWarn: false,
          fallbackWarn: false,
        })],
        renderStubDefaultSlot: true,
        stubs: {
          BkPopover: { template: '<div><slot /><slot name="content" /></div>' },
          BkInput: {
            name: 'BkInput',
            props: ['modelValue', 'placeholder'],
            emits: ['update:modelValue', 'blur'],
            template: '<input />',
          },
          BkButton: true,
          BkSelect: true,
          BkOption: true,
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
