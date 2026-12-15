/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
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

import { defineComponent, h, nextTick, ref } from 'vue';
import { mount } from '@vue/test-utils';
import { createI18n } from 'vue-i18n';
import { describe, expect, it, vi } from 'vitest';
import {
  type IResourceProtocolDetail,
  RequestParams,
  type RequestParamsInstance,
  type ResourceProtocolSchema,
  ResponseParams,
  type ResponseParamsInstance,
} from '@/components/resource-protocol';

vi.mock('@/components/resource-protocol/request-params/components/RequestParamsJsonSlider.vue', () => ({
  default: {
    name: 'RequestParamsJsonSlider',
    template: '<div class="request-json-slider-stub" />',
  },
}));

vi.mock('@/components/resource-protocol/response-params/components/ResponseParamsJsonSlider.vue', () => ({
  default: {
    name: 'ResponseParamsJsonSlider',
    template: '<div class="response-json-slider-stub" />',
  },
}));

vi.mock('@/components/resource-protocol/request-params/components/FieldSettingsPopover.vue', () => ({
  default: {
    name: 'FieldSettingsPopover',
    template: '<div class="field-settings-popover-stub" />',
  },
}));

const createMountGlobal = () => ({
  plugins: [createI18n({
    legacy: false,
    locale: 'zh-cn',
    missingWarn: false,
    fallbackWarn: false,
  })],
  stubs: {
    AgDropdown: {
      name: 'AgDropdown',
      template: '<div class="ag-dropdown-stub" />',
    },
    AgIcon: {
      name: 'AgIcon',
      template: '<i class="ag-icon-stub" />',
    },
    AgIconButton: {
      name: 'AgIconButton',
      emits: ['click'],
      template: '<button class="ag-icon-button-stub" @click="$emit(\'click\')"><slot /></button>',
    },
    BkButton: {
      name: 'BkButton',
      emits: ['click'],
      template: '<button class="bk-button-stub" @click="$emit(\'click\')"><slot /></button>',
    },
    BkCheckbox: {
      name: 'BkCheckbox',
      props: { modelValue: Boolean },
      emits: ['update:modelValue'],
      template: '<label><input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" /><slot /></label>',
    },
    BkInput: {
      name: 'BkInput',
      props: { modelValue: [String, Number] },
      emits: ['update:modelValue', 'input', 'enter', 'blur'],
      template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value); $emit(\'input\', $event.target.value)" />',
    },
    BkOption: {
      name: 'BkOption',
      props: {
        id: String,
        name: String,
      },
      template: '<option :value="id">{{ name }}</option>',
    },
    BkOverflowTitle: {
      name: 'BkOverflowTitle',
      template: '<span><slot /></span>',
    },
    BkSelect: {
      name: 'BkSelect',
      props: { modelValue: String },
      emits: ['update:modelValue', 'change'],
      template: '<select :value="modelValue" @change="$emit(\'update:modelValue\', $event.target.value); $emit(\'change\', $event.target.value)"><slot /></select>',
    },
    BkSwitcher: {
      name: 'BkSwitcher',
      props: { modelValue: Boolean },
      emits: ['update:modelValue'],
      template: '<input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" />',
    },
    BkTab: {
      name: 'BkTab',
      template: '<div class="bk-tab-stub"><slot /></div>',
    },
    BkTabPanel: {
      name: 'BkTabPanel',
      props: { label: String },
      template: '<div class="bk-tab-panel-stub"><slot /></div>',
    },
  },
  directives: { 'bk-tooltips': {} },
});

const NESTED_PROTOCOL_SCHEMA: ResourceProtocolSchema = {
  version: '2.0',
  none_schema: false,
  parameters: [
    {
      in: 'header',
      name: 'X-Request-Id',
      required: true,
      description: '链路追踪 ID',
      schema: { type: 'string' },
    },
    {
      in: 'query',
      name: 'page',
      required: false,
      description: '页码',
      schema: {
        type: 'integer',
        default: 1,
      },
    },
  ],
  requestBody: {
    required: true,
    description: '订单请求体',
    content: {
      'application/json': {
        schema: {
          type: 'object',
          required: ['order'],
          properties: {
            order: {
              type: 'object',
              description: '订单信息',
              required: ['items'],
              properties: {
                items: {
                  type: 'array',
                  description: '商品列表',
                  items: {
                    type: 'object',
                    properties: {
                      sku_id: {
                        type: 'integer',
                        description: '商品 SKU',
                      },
                    },
                  },
                },
              },
            },
          },
        },
      },
    },
  },
  responses: {
    200: {
      description: '成功返回',
      content: {
        'application/json': {
          schema: {
            type: 'object',
            properties: {
              data: {
                type: 'object',
                description: '响应主体',
                properties: {
                  records: {
                    type: 'array',
                    description: '结果集合',
                    items: {
                      type: 'object',
                      properties: {
                        trace_no: {
                          type: 'string',
                          description: '追踪编号',
                        },
                      },
                    },
                  },
                },
              },
            },
          },
        },
      },
    },
  },
};

describe('components/resource-protocol 共享入口与读写契约', () => {
  it('只读模式下正确展示嵌套请求与响应协议且隐藏编辑控件', () => {
    const detail: IResourceProtocolDetail = {
      openapi_schema: NESTED_PROTOCOL_SCHEMA,
    };

    const requestWrapper = mount(RequestParams, {
      props: {
        detail,
        readonly: true,
      },
      global: createMountGlobal(),
    });

    expect(requestWrapper.find('.request-params__toolbar').exists()).toBe(false);
    expect(requestWrapper.find('.request-params__editor').exists()).toBe(false);
    expect(requestWrapper.find('input').exists()).toBe(false);
    expect(requestWrapper.find('select').exists()).toBe(false);
    expect(requestWrapper.find('.scalar-parameter-table.is-readonly').exists()).toBe(true);
    expect(requestWrapper.find('.body-parameter-table.is-readonly').exists()).toBe(true);

    const requestText = requestWrapper.text();
    expect(requestText).toContain('X-Request-Id');
    expect(requestText).toContain('page');
    expect(requestText).toContain('order');
    expect(requestText).toContain('items');
    expect(requestText).toContain('sku_id');
    expect(requestText).toContain('商品 SKU');

    const responseWrapper = mount(ResponseParams, {
      props: {
        detail,
        readonly: true,
      },
      global: createMountGlobal(),
    });

    expect(responseWrapper.find('.add-response-button').exists()).toBe(false);
    expect(responseWrapper.find('.response-card__toolbar').exists()).toBe(false);
    expect(responseWrapper.find('.response-card__actions').exists()).toBe(false);
    expect(responseWrapper.find('input').exists()).toBe(false);
    expect(responseWrapper.find('select').exists()).toBe(false);
    expect(responseWrapper.find('.response-parameter-table.is-readonly').exists()).toBe(true);

    const responseText = responseWrapper.text();
    expect(responseText).toContain('200');
    expect(responseText).toContain('data');
    expect(responseText).toContain('records');
    expect(responseText).toContain('trace_no');
    expect(responseText).toContain('追踪编号');
  });

  it.each<[string, IResourceProtocolDetail]>([
    ['空对象 detail', {}],
    ['openapi_schema 为 null', { openapi_schema: null }],
    ['openapi_schema 为空对象', { openapi_schema: {} }],
    [
      '显式 none_schema=true（即使携带残留参数）',
      {
        schema: {
          none_schema: true,
          parameters: [{
            in: 'query',
            name: 'stale',
            schema: { type: 'string' },
          }],
        },
      },
    ],
  ])('只读模式下对空协议场景（%s）正确回显空态', (_label, detail) => {
    const requestWrapper = mount(RequestParams, {
      props: {
        detail,
        readonly: true,
      },
      global: createMountGlobal(),
    });
    expect(requestWrapper.find('.request-params__empty').text()).toContain('该资源无请求参数');
    expect(requestWrapper.find('.scalar-parameter-table').exists()).toBe(false);
    expect(requestWrapper.find('.body-parameter-table').exists()).toBe(false);

    const responseWrapper = mount(ResponseParams, {
      props: {
        detail,
        readonly: true,
      },
      global: createMountGlobal(),
    });
    expect(responseWrapper.find('.response-params__empty').text()).toContain('暂无数据');
    expect(responseWrapper.find('.response-card').exists()).toBe(false);
  });

  it('只读模式下 none_schema=true 仅隐藏请求参数，不影响响应参数展示', () => {
    const detail: IResourceProtocolDetail = {
      schema: {
        ...NESTED_PROTOCOL_SCHEMA,
        none_schema: true,
      },
    };

    const requestWrapper = mount(RequestParams, {
      props: {
        detail,
        readonly: true,
      },
      global: createMountGlobal(),
    });
    expect(requestWrapper.find('.request-params__empty').text()).toContain('该资源无请求参数');
    expect(requestWrapper.text()).not.toContain('X-Request-Id');

    const responseWrapper = mount(ResponseParams, {
      props: {
        detail,
        readonly: true,
      },
      global: createMountGlobal(),
    });
    expect(responseWrapper.find('.response-params__empty').exists()).toBe(false);
    expect(responseWrapper.text()).toContain('200');
    expect(responseWrapper.text()).toContain('trace_no');
  });

  it('编辑模式下支持通过共享入口双向绑定与导出嵌套协议数据', async () => {
    const isNoParams = ref(false);
    const requestRef = ref<RequestParamsInstance | null>(null);
    const responseRef = ref<ResponseParamsInstance | null>(null);

    const Host = defineComponent({
      setup() {
        return () => h('div', [
          h(RequestParams, {
            'ref': requestRef,
            'detail': { schema: NESTED_PROTOCOL_SCHEMA },
            'is-no-params': isNoParams.value,
            'onUpdate:is-no-params': (val: boolean) => {
              isNoParams.value = val;
            },
          }),
          h(ResponseParams, {
            ref: responseRef,
            detail: { schema: NESTED_PROTOCOL_SCHEMA },
          }),
        ]);
      },
    });

    const wrapper = mount(Host, {
      global: createMountGlobal(),
    });

    expect(wrapper.find('.request-params__toolbar').exists()).toBe(true);
    expect(wrapper.find('.add-response-button').exists()).toBe(true);

    const requestValue = await requestRef.value!.getValue();
    expect(requestValue.parameters.map(item => item.name)).toEqual(['X-Request-Id', 'page']);
    expect(requestValue.requestBody).toMatchObject(NESTED_PROTOCOL_SCHEMA.requestBody!);

    const responseValue = await responseRef.value!.getValue();
    expect(responseValue).toEqual(NESTED_PROTOCOL_SCHEMA.responses);

    // 勾选“无请求参数”后应切换为禁用空态并导出空请求协议
    const noParamsCheckbox = wrapper.find('.request-params__toolbar input[type="checkbox"]');
    await noParamsCheckbox.setValue(true);
    await nextTick();
    expect(isNoParams.value).toBe(true);
    expect(wrapper.find('.request-params__disabled').text()).toContain('该资源无请求参数');
    expect(await requestRef.value!.getValue()).toEqual({
      parameters: [],
      requestBody: null,
    });
  });
});
