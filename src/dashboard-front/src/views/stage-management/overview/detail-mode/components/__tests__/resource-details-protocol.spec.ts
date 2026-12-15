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

import { nextTick } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { createI18n } from 'vue-i18n';
import { describe, expect, it, vi } from 'vitest';
import type { IResourceVersionRetrieveOutput } from '@/services/types/gateway/resource-version';
import type { ResourceProtocolSchema } from '@/components/resource-protocol';

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '42' } }),
}));

vi.mock('@/stores/useGateway', () => ({
  useGateway: () => ({
    isAIGateway: false,
    isResourceAuthV2: false,
  }),
}));

vi.mock('@/services/source/gateway/label', () => ({
  getLabelList: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/components/plugin/plugin-manage/config-display/Index.vue', () => ({
  default: {
    name: 'ConfigDisplayTable',
    template: '<div class="config-display-stub" />',
  },
}));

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

import ResourceDetails from '../ResourceDetails.vue';

type IVersionResourceItem = IResourceVersionRetrieveOutput['resources'][number];

const createBaseResourceInfo = (
  openapiSchema?: ResourceProtocolSchema,
): Partial<IVersionResourceItem> => ({
  id: 101,
  name: 'get_orders',
  kind: 'standard',
  method: 'POST',
  path: '/api/v1/orders/',
  description: '查询订单',
  is_public: true,
  allow_apply_permission: true,
  enable_websocket: false,
  gateway_label_ids: [],
  plugins: [],
  proxy: {
    config: JSON.stringify({
      method: 'POST',
      path: '/orders/',
      timeout: 30,
    }),
    backend: {
      id: 1,
      name: 'default',
      config: {
        type: 'node',
        timeout: 30,
        loadbalance: 'roundrobin',
        hosts: [],
        checks: {
          passive: {
            type: 'http',
            healthy: {
              http_statuses: [200],
              successes: 1,
            },
            unhealthy: {
              http_statuses: [500],
              http_failures: 1,
              timeouts: 1,
            },
          },
        },
      },
    },
  },
  openapi_schema: openapiSchema as unknown as IVersionResourceItem['openapi_schema'],
});

const mountResourceDetails = (info: Partial<IVersionResourceItem>) => mount(ResourceDetails, {
  props: { info },
  global: {
    plugins: [createI18n({
      legacy: false,
      locale: 'zh-cn',
      missingWarn: false,
      fallbackWarn: false,
    })],
    stubs: {
      BkSideslider: {
        name: 'BkSideslider',
        template: '<div class="bk-sideslider-stub"><slot /></div>',
      },
      BkContainer: {
        name: 'BkContainer',
        template: '<div class="bk-container-stub"><slot /></div>',
      },
      BkRow: {
        name: 'BkRow',
        template: '<div class="bk-row-stub"><slot /></div>',
      },
      BkCol: {
        name: 'BkCol',
        template: '<div class="bk-col-stub"><slot /></div>',
      },
      BkTag: {
        name: 'BkTag',
        template: '<span class="bk-tag-stub"><slot /></span>',
      },
      AgDropdown: true,
      AgIcon: true,
      AgIconButton: true,
      BkButton: true,
      BkCheckbox: true,
      BkInput: true,
      BkOption: true,
      BkOverflowTitle: {
        name: 'BkOverflowTitle',
        template: '<span><slot /></span>',
      },
      BkSelect: true,
      BkSwitcher: true,
      BkTab: true,
      BkTabPanel: true,
    },
    directives: { 'bk-tooltips': {} },
  },
});

describe('views/stage-management ResourceDetails 协议只读展示', () => {
  it('只读展示嵌套请求体与嵌套响应协议，不出现编辑操作控件', async () => {
    const nestedSchema: ResourceProtocolSchema = {
      version: '2.0',
      none_schema: false,
      parameters: [
        {
          in: 'query',
          name: 'tenant_id',
          required: true,
          description: '租户标识',
          schema: { type: 'string' },
        },
      ],
      requestBody: {
        required: true,
        content: {
          'application/json': {
            schema: {
              type: 'object',
              properties: {
                customer: {
                  type: 'object',
                  description: '客户信息',
                  properties: {
                    addresses: {
                      type: 'array',
                      items: {
                        type: 'object',
                        properties: {
                          postal_code: {
                            type: 'string',
                            description: '邮编',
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
          description: '订单查询成功',
          content: {
            'application/json': {
              schema: {
                type: 'object',
                properties: {
                  result: {
                    type: 'object',
                    properties: {
                      orders: {
                        type: 'array',
                        items: {
                          type: 'object',
                          properties: {
                            amount: {
                              type: 'integer',
                              description: '订单金额',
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

    const wrapper = mountResourceDetails(createBaseResourceInfo(nestedSchema));
    await flushPromises();

    // 验证请求和响应均处于只读态，无任何编辑表单控件或工具栏
    expect(wrapper.find('.request-params__toolbar').exists()).toBe(false);
    expect(wrapper.find('.add-response-button').exists()).toBe(false);
    expect(wrapper.find('.response-card__toolbar').exists()).toBe(false);
    expect(wrapper.find('.request-params input, .response-params input').exists()).toBe(false);
    expect(wrapper.find('.scalar-parameter-table.is-readonly').exists()).toBe(true);
    expect(wrapper.find('.body-parameter-table.is-readonly').exists()).toBe(true);
    expect(wrapper.find('.response-parameter-table.is-readonly').exists()).toBe(true);

    const text = wrapper.text();
    expect(text).toContain('tenant_id');
    expect(text).toContain('customer');
    expect(text).toContain('addresses');
    expect(text).toContain('postal_code');
    expect(text).toContain('邮编');
    expect(text).toContain('orders');
    expect(text).toContain('amount');
    expect(text).toContain('订单金额');
  });

  it('切换至各类空协议资源时正确回显空态并清除旧协议内容', async () => {
    const populatedSchema: ResourceProtocolSchema = {
      version: '2.0',
      none_schema: false,
      parameters: [{
        in: 'query',
        name: 'legacy_field',
        schema: { type: 'string' },
      }],
      responses: {
        200: {
          description: 'ok',
          content: {
            'application/json': {
              schema: {
                type: 'object',
                properties: {
                  legacy_resp: { type: 'string' },
                },
              },
            },
          },
        },
      },
    };

    const wrapper = mountResourceDetails(createBaseResourceInfo(populatedSchema));
    await flushPromises();
    expect(wrapper.text()).toContain('legacy_field');
    expect(wrapper.text()).toContain('legacy_resp');

    // 1. none_schema = true
    await wrapper.setProps({
      info: createBaseResourceInfo({ none_schema: true }),
    });
    await nextTick();
    expect(wrapper.text()).toContain('该资源无请求参数');
    expect(wrapper.text()).toContain('该资源无响应参数');
    expect(wrapper.text()).not.toContain('legacy_field');
    expect(wrapper.text()).not.toContain('legacy_resp');

    // 2. 空对象 {}
    await wrapper.setProps({
      info: createBaseResourceInfo({}),
    });
    await nextTick();
    expect(wrapper.text()).toContain('该资源无请求参数');
    expect(wrapper.text()).toContain('该资源无响应参数');

    // 3. openapi_schema 为 undefined
    await wrapper.setProps({
      info: createBaseResourceInfo(undefined),
    });
    await nextTick();
    expect(wrapper.text()).toContain('该资源无请求参数');
    expect(wrapper.text()).toContain('该资源无响应参数');

    // 4. 仅存在响应协议、无请求参数（非 none_schema）时，请求展示空态且响应正常渲染
    await wrapper.setProps({
      info: createBaseResourceInfo({
        version: '2.0',
        responses: {
          200: {
            description: '仅响应',
            content: {
              'application/json': {
                schema: {
                  type: 'object',
                  properties: {
                    only_response_field: { type: 'boolean' },
                  },
                },
              },
            },
          },
        },
      }),
    });
    await nextTick();
    expect(wrapper.find('.request-params__empty').text()).toContain('该资源无请求参数');
    expect(wrapper.text()).toContain('only_response_field');
  });
});
