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

import { h, nextTick, ref, watch } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useGateway } from '@/stores/useGateway';
import { DEFAULT_AUTH_CONFIG } from '@/utils/auth-config';

const {
  backMock,
  createResourcesMock,
  getResourceDetailMock,
  messageMock,
  popInfoBoxMock,
  pushMock,
  routeState,
  triggerAsyncServiceInit,
  updateResourcesMock,
} = vi.hoisted(() => ({
  backMock: vi.fn(),
  createResourcesMock: vi.fn(),
  getResourceDetailMock: vi.fn(),
  messageMock: vi.fn(),
  popInfoBoxMock: vi.fn(),
  pushMock: vi.fn(),
  routeState: {
    name: 'ResourceCreate',
    params: {
      id: '42',
      resourceId: undefined as string | undefined,
    },
    query: {} as Record<string, string>,
  },
  triggerAsyncServiceInit: { current: null as (() => void) | null },
  updateResourcesMock: vi.fn(),
}));

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>();
  return {
    ...actual,
    useRoute: () => routeState,
    useRouter: () => ({
      back: backMock,
      push: pushMock,
    }),
  };
});

vi.mock('@vueuse/router', () => ({
  useRouteParams: () => ref(42),
}));

vi.mock('vue-i18n', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-i18n')>();
  return {
    ...actual,
    useI18n: () => ({ t: (key: string) => key }),
  };
});

vi.mock('@/locales', () => ({
  t: (key: string) => key,
}));

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    Message: messageMock,
  };
});

vi.mock('@/utils/pop-info-box', () => ({
  popInfoBox: popInfoBoxMock,
}));

vi.mock('@/services/source/gateway/resource', () => ({
  createResources: createResourcesMock,
  getResourceDetail: getResourceDetailMock,
  updateResources: updateResourcesMock,
}));

// 仅存根基础/认证/前端/后端四组表单，让 Standard -> RequestParams / ResponseParams 走真实组件链路
vi.mock('@/views/resource-management/components/BaseInfo.vue', () => ({
  default: {
    name: 'BaseInfoStub',
    props: {
      detail: {
        type: Object,
        default: () => ({}),
      },
      isClone: {
        type: Boolean,
        default: false,
      },
    },
    setup(
      props: {
        detail: Record<string, unknown>
        isClone: boolean
      },
      { expose }: { expose: (exposed: Record<string, unknown>) => void },
    ) {
      const formData = ref({
        name: '',
        description: '',
        label_ids: [] as number[],
      });
      watch(
        () => props.detail,
        (detail) => {
          if (detail && Object.keys(detail).length) {
            const name = typeof detail.name === 'string' ? detail.name : '';
            formData.value = {
              name: props.isClone ? `${name}_clone` : name,
              description: typeof detail.description === 'string' ? detail.description : '',
              label_ids: [],
            };
          }
        },
        { immediate: true },
      );
      expose({
        formData,
        invalidFormElementIds: ref<string[]>([]),
        validate: async () => {
          // 存根校验默认通过
        },
      });
      return () => h('div', { class: 'base-info-stub' });
    },
  },
}));

vi.mock('@/views/resource-management/components/AuthConfig.vue', () => ({
  default: {
    name: 'AuthConfigStub',
    props: {
      detail: {
        type: Object,
        default: () => ({}),
      },
    },
    setup(
      props: { detail: Record<string, unknown> },
      { expose }: { expose: (exposed: Record<string, unknown>) => void },
    ) {
      const formData = ref({
        auth_config: { ...DEFAULT_AUTH_CONFIG },
        is_public: true,
        allow_apply_permission: true,
      });
      watch(
        () => props.detail,
        (detail) => {
          if (detail && Object.keys(detail).length) {
            formData.value = {
              auth_config: {
                ...DEFAULT_AUTH_CONFIG,
                ...(detail.auth_config as Record<string, boolean> | undefined),
              },
              is_public: typeof detail.is_public === 'boolean' ? detail.is_public : true,
              allow_apply_permission: Boolean(detail.allow_apply_permission),
            };
          }
        },
        { immediate: true },
      );
      expose({ formData });
      return () => h('div', { class: 'auth-config-stub' });
    },
  },
}));

vi.mock('@/views/resource-management/components/FrontConfig.vue', () => ({
  default: {
    name: 'FrontConfigStub',
    props: {
      detail: {
        type: Object,
        default: () => ({}),
      },
    },
    setup(
      props: { detail: Record<string, unknown> },
      { expose }: { expose: (exposed: Record<string, unknown>) => void },
    ) {
      const frontConfigData = ref({
        path: '',
        method: 'GET',
        match_subpath: false,
        enable_websocket: false,
      });
      watch(
        () => props.detail,
        (detail) => {
          if (detail && Object.keys(detail).length) {
            frontConfigData.value = {
              path: typeof detail.path === 'string' ? detail.path : '',
              method: typeof detail.method === 'string' ? detail.method : 'GET',
              match_subpath: Boolean(detail.match_subpath),
              enable_websocket: Boolean(detail.enable_websocket),
            };
          }
        },
        { immediate: true },
      );
      expose({
        frontConfigData,
        invalidFormElementIds: ref<string[]>([]),
        validate: async () => {
          // 存根校验默认通过
        },
      });
      return () => h('div', { class: 'front-config-stub' });
    },
  },
}));

vi.mock('@/views/resource-management/components/BackConfig.vue', () => ({
  default: {
    name: 'BackConfigStub',
    props: {
      detail: {
        type: Object,
        default: () => ({}),
      },
    },
    emits: ['service-init'],
    setup(
      props: { detail: Record<string, unknown> },
      {
        emit,
        expose,
      }: {
        emit: (event: 'service-init') => void
        expose: (exposed: Record<string, unknown>) => void
      },
    ) {
      const backConfigData = ref({
        id: 0,
        name: '',
        config: {
          path: '',
          method: 'GET',
          match_subpath: false,
          timeout: 0,
        },
      });
      watch(
        () => props.detail,
        (detail) => {
          if (detail && Object.keys(detail).length) {
            const backend = detail.backend as {
              id?: number
              config?: {
                path?: string
                method?: string
                timeout?: number
              }
            } | undefined;
            backConfigData.value = {
              id: backend?.id ?? 0,
              name: '',
              config: {
                path: backend?.config?.path ?? '',
                method: backend?.config?.method ?? 'GET',
                match_subpath: false,
                timeout: backend?.config?.timeout ?? 0,
              },
            };
            // 模拟 BackConfig 异步拉取服务详情回填 name 后触发 service-init
            triggerAsyncServiceInit.current = () => {
              backConfigData.value.name = 'default-backend';
              emit('service-init');
            };
          }
        },
        { immediate: true },
      );
      expose({
        backConfigData,
        invalidFormElementIds: ref<string[]>([]),
        validate: async () => {
          // 存根校验默认通过
        },
      });
      return () => h('div', { class: 'back-config-stub' });
    },
  },
}));

// 避免加载 Monaco 重型依赖，保留 source 透传以复现 JSON 导入与编辑往返
vi.mock('@/views/resource-management/components/request-params/components/RequestParamsJsonSlider.vue', () => ({
  default: {
    name: 'RequestParamsJsonSlider',
    props: {
      source: {
        type: String,
        default: '{}',
      },
    },
    template: '<div class="request-json-slider-stub" />',
  },
}));

vi.mock('@/views/resource-management/components/response-params/components/ResponseParamsJsonSlider.vue', () => ({
  default: {
    name: 'ResponseParamsJsonSlider',
    props: {
      source: {
        type: String,
        default: '{}',
      },
    },
    template: '<div class="response-json-slider-stub" />',
  },
}));

vi.mock('@/views/resource-management/components/request-params/components/FieldSettingsPopover.vue', () => ({
  default: {
    name: 'FieldSettingsPopover',
    template: '<div class="field-settings-popover-stub" />',
  },
}));

import ResourceEditPage from '../Index.vue';

const DETAIL_WITH_SCHEMA = {
  id: 101,
  name: 'create_order',
  description: '创建订单',
  method: 'POST',
  path: '/api/v1/orders/',
  match_subpath: false,
  enable_websocket: false,
  is_public: true,
  allow_apply_permission: true,
  auth_config: { ...DEFAULT_AUTH_CONFIG },
  backend: {
    id: 7,
    config: {
      method: 'POST',
      path: '/orders/',
      match_subpath: false,
      timeout: 30,
    },
  },
  schema: {
    version: '3.0.3',
    none_schema: false,
    parameters: [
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
      description: '订单体',
      content: {
        'application/json': {
          schema: {
            type: 'object',
            required: ['order_no'],
            properties: {
              order_no: {
                type: 'string',
                description: '订单号',
              },
            },
          },
        },
      },
    },
    responses: {
      200: {
        description: '成功',
        content: {
          'application/json': {
            schema: {
              type: 'object',
              properties: {
                id: {
                  type: 'string',
                  description: '订单 ID',
                },
              },
            },
          },
        },
      },
    },
  },
};

const createBkCheckboxStub = () => ({
  name: 'BkCheckbox',
  props: {
    modelValue: {
      type: Boolean,
      default: false,
    },
  },
  emits: ['update:modelValue'],
  template: '<label><input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)"><slot /></label>',
});

const createBkInputStub = () => ({
  name: 'BkInput',
  props: {
    modelValue: {
      type: [String, Number],
      default: '',
    },
    placeholder: {
      type: String,
      default: '',
    },
  },
  emits: ['update:modelValue', 'input', 'enter', 'blur'],
  template: '<input :value="modelValue ?? \'\'" :placeholder="placeholder" @input="$emit(\'update:modelValue\', $event.target.value); $emit(\'input\', $event.target.value)" @keydown.enter="$emit(\'enter\')" @blur="$emit(\'blur\')">',
});

const createBkSelectStub = () => ({
  name: 'BkSelect',
  props: {
    modelValue: {
      type: [String, Number, Boolean],
      default: '',
    },
  },
  template: '<div class="bk-select-stub" :data-value="String(modelValue ?? \'\')"><slot /></div>',
});

const createBkSwitcherStub = () => ({
  name: 'BkSwitcher',
  props: {
    modelValue: {
      type: Boolean,
      default: false,
    },
    disabled: {
      type: Boolean,
      default: false,
    },
  },
  emits: ['update:modelValue'],
  template: '<button type="button" class="bk-switcher-stub" :disabled="disabled" :aria-checked="String(modelValue)" @click="$emit(\'update:modelValue\', !modelValue)" />',
});

const mountEditPage = async (options: { isAIGateway?: boolean } = {}) => {
  const pinia = createPinia();
  setActivePinia(pinia);
  useGateway().setCurrentGateway({
    id: 42,
    name: 'demo-gw',
    kind: options.isAIGateway ? 2 : 0,
    oauth2_app_enabled: true,
  });

  const wrapper = mount(ResourceEditPage, {
    global: {
      plugins: [pinia],
      directives: { 'bk-tooltips': {} },
      stubs: {
        AgDropdown: {
          name: 'AgDropdown',
          template: '<div class="ag-dropdown-stub" />',
        },
        AgIcon: { template: '<i class="ag-icon-stub" />' },
        AgIconButton: {
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
        },
        AngleUpFill: { template: '<i class="angle-up-stub" />' },
        BkButton: {
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
        },
        BkCheckbox: createBkCheckboxStub(),
        BkCollapse: { template: '<div><slot /></div>' },
        BkCollapsePanel: { template: '<div><slot name="header" /><slot name="content" /></div>' },
        BkInput: createBkInputStub(),
        BkLoading: { template: '<div><slot /></div>' },
        BkOption: { template: '<div />' },
        BkOverflowTitle: { template: '<span><slot /></span>' },
        BkSelect: createBkSelectStub(),
        BkSwitcher: createBkSwitcherStub(),
        BkTab: { template: '<div class="bk-tab-stub"><slot /></div>' },
        BkTabPanel: {
          props: {
            label: {
              type: String,
              default: '',
            },
            name: {
              type: String,
              default: '',
            },
          },
          template: '<div class="bk-tab-panel-stub" :data-tab="name"><slot /></div>',
        },
      },
    },
  });

  await flushPromises();
  await nextTick();
  return wrapper;
};

const clickCancelButton = async (wrapper: ReturnType<typeof mount>) => {
  const cancelBtn = wrapper.findAll('.edit-footer button').find(btn => btn.text().trim() === '取消')!;
  await cancelBtn.trigger('click');
  await flushPromises();
};

const confirmLeaveOnce = () => {
  popInfoBoxMock.mockImplementationOnce((opts: { onConfirm?: () => void }) => {
    opts.onConfirm?.();
  });
};

const cancelLeaveOnce = () => {
  popInfoBoxMock.mockImplementationOnce((opts: { onCancel?: () => void }) => {
    opts.onCancel?.();
  });
};

describe('views/resource-management/settings/edit 协议改动离开确认', () => {
  beforeEach(() => {
    backMock.mockReset();
    createResourcesMock.mockReset();
    updateResourcesMock.mockReset();
    getResourceDetailMock.mockReset();
    messageMock.mockReset();
    popInfoBoxMock.mockReset();
    pushMock.mockReset();
    triggerAsyncServiceInit.current = null;
    routeState.name = 'ResourceCreate';
    routeState.params = {
      id: '42',
      resourceId: undefined,
    };
    routeState.query = {};
  });

  it('编辑与克隆模式：加载协议与异步 service-init 回填后未改动直接取消不误弹窗，折叠响应卡片也不触发误报', async () => {
    routeState.name = 'ResourceEdit';
    routeState.params.resourceId = '101';
    getResourceDetailMock.mockResolvedValueOnce(DETAIL_WITH_SCHEMA);

    const wrapper = await mountEditPage();
    expect(triggerAsyncServiceInit.current).not.toBeNull();
    triggerAsyncServiceInit.current!();
    await nextTick();
    await nextTick();

    // 未改动直接取消 → 不弹窗直接返回
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(messageMock).not.toHaveBeenCalled();
    expect(backMock).toHaveBeenCalledTimes(1);

    // 仅折叠/展开响应卡片属于纯视图操作，不应误判为数据改动
    backMock.mockClear();
    await wrapper.find('.response-card__header').trigger('click');
    await nextTick();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(backMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();

    // 同样验证 none_schema=true 的资源在异步回填后直接取消不误弹窗
    backMock.mockClear();
    routeState.name = 'ResourceClone';
    getResourceDetailMock.mockResolvedValueOnce({
      ...DETAIL_WITH_SCHEMA,
      schema: {
        version: '3.0.3',
        none_schema: true,
      },
    });
    const cloneWrapper = await mountEditPage();
    triggerAsyncServiceInit.current!();
    await nextTick();
    await nextTick();

    await clickCancelButton(cloneWrapper);
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(backMock).toHaveBeenCalledTimes(1);

    cloneWrapper.unmount();
  });

  it('只修改「该资源无请求参数」开关时取消弹出离开确认，恢复原值后不再弹窗', async () => {
    routeState.name = 'ResourceEdit';
    routeState.params.resourceId = '101';
    getResourceDetailMock.mockResolvedValueOnce(DETAIL_WITH_SCHEMA);

    const wrapper = await mountEditPage();
    triggerAsyncServiceInit.current!();
    await nextTick();
    await nextTick();

    const checkbox = wrapper.find('.request-params__toolbar input[type="checkbox"]');
    await checkbox.setValue(true);
    await nextTick();

    cancelLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
    expect(backMock).not.toHaveBeenCalled();

    confirmLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(2);
    expect(backMock).toHaveBeenCalledTimes(1);
    expect(messageMock).not.toHaveBeenCalled();

    // 取消勾选恢复原状后不再弹窗
    backMock.mockClear();
    popInfoBoxMock.mockClear();
    await checkbox.setValue(false);
    await nextTick();

    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(backMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('只修改请求参数（含未填名称的空草稿行）时取消弹出确认，且不触发保存校验提示或标红', async () => {
    const wrapper = await mountEditPage();

    // 在 Query 页签点击「新增参数」，保留参数名为空（未填完整字段）
    const queryPanel = wrapper.find('.bk-tab-panel-stub[data-tab="query"]');
    const addParamBtn = queryPanel.findAll('button').find(btn => btn.text().includes('新增参数'))!;
    await addParamBtn.trigger('click');
    await nextTick();

    cancelLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
    expect(backMock).not.toHaveBeenCalled();
    // 取消流程绝不能触发保存校验提示或错误高亮
    expect(messageMock).not.toHaveBeenCalled();
    expect(wrapper.findAll('.is-error')).toHaveLength(0);

    confirmLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(2);
    expect(backMock).toHaveBeenCalledTimes(1);
    expect(messageMock).not.toHaveBeenCalled();

    wrapper.unmount();
  });

  it('只修改请求体（含新增 Body 与未填字段名的空字段草稿）时取消弹出确认，且不触发保存校验', async () => {
    routeState.name = 'ResourceEdit';
    routeState.params.resourceId = '101';
    getResourceDetailMock.mockResolvedValueOnce(DETAIL_WITH_SCHEMA);

    const wrapper = await mountEditPage();
    triggerAsyncServiceInit.current!();
    await nextTick();
    await nextTick();

    // 在已有 Body 根节点下点击「新增字段」，不填写字段名直接取消
    const bodyPanel = wrapper.find('.bk-tab-panel-stub[data-tab="body"]');
    const addFieldBtn = bodyPanel.findAll('button').find(btn => btn.text().includes('新增字段'))!;
    await addFieldBtn.trigger('click');
    await nextTick();

    confirmLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
    expect(backMock).toHaveBeenCalledTimes(1);
    expect(messageMock).not.toHaveBeenCalled();
    expect(wrapper.findAll('.is-error')).toHaveLength(0);

    wrapper.unmount();
  });

  it('新建模式：新增请求体后取消弹出确认，删除请求体恢复空态后取消不再弹窗', async () => {
    const wrapper = await mountEditPage();

    const bodyPanel = wrapper.find('.bk-tab-panel-stub[data-tab="body"]');
    const addBodyBtn = bodyPanel.findAll('button').find(btn => btn.text().includes('新增参数'))!;
    await addBodyBtn.trigger('click');
    await nextTick();

    cancelLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
    expect(backMock).not.toHaveBeenCalled();
    expect(messageMock).not.toHaveBeenCalled();

    // 删除新建的请求体回到初始空态，取消应直接返回不弹窗
    popInfoBoxMock.mockClear();
    const removeBodyBtn = bodyPanel.findAll('button').find(btn => btn.text().includes('删除参数'))!;
    await removeBodyBtn.trigger('click');
    await nextTick();

    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(backMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('只修改响应参数（含空字段草稿与重复状态码）时取消弹出确认，且不触发保存校验或强行展开折叠卡片', async () => {
    routeState.name = 'ResourceEdit';
    routeState.params.resourceId = '101';
    getResourceDetailMock.mockResolvedValueOnce(DETAIL_WITH_SCHEMA);

    const wrapper = await mountEditPage();
    triggerAsyncServiceInit.current!();
    await nextTick();
    await nextTick();

    // 在 200 响应下新增一个空字段名的草稿字段，然后折叠该卡片
    const addFieldBtn = wrapper.find('.response-params .add-row button');
    await addFieldBtn.trigger('click');
    await nextTick();
    await wrapper.find('.response-card__header').trigger('click');
    await nextTick();
    expect(wrapper.find('.response-card').classes()).toContain('is-collapsed');

    // 点击取消：应确认离开，且不会因为校验把卡片重新展开或弹出 warning Toast
    cancelLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
    expect(backMock).not.toHaveBeenCalled();
    expect(messageMock).not.toHaveBeenCalled();
    expect(wrapper.findAll('.is-error')).toHaveLength(0);
    expect(wrapper.find('.response-card').classes()).toContain('is-collapsed');

    // 再新增第二个状态码并将状态码改为重复的 200，取消同样确认离开且不触发保存校验
    await wrapper.find('.add-response-button').trigger('click');
    await nextTick();
    const cards = wrapper.findAll('.response-card');
    expect(cards).toHaveLength(2);
    const secondCardEditBtn = cards[1].find('.response-card__code-actions button');
    await secondCardEditBtn.trigger('click');
    await nextTick();
    const codeInput = cards[1].find('.response-card__code-editor input');
    await codeInput.setValue('200');
    await codeInput.trigger('keydown', { key: 'Enter' });
    await nextTick();

    confirmLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(2);
    expect(backMock).toHaveBeenCalledTimes(1);
    expect(messageMock).not.toHaveBeenCalled();
    expect(wrapper.findAll('.is-error')).toHaveLength(0);

    wrapper.unmount();
  });

  it('AI 网关模型代理资源取消时仅比对四组基础表单，不因无协议编辑器而报错', async () => {
    routeState.name = 'ResourceCreate';
    routeState.query = { kind: 'ai' };

    const wrapper = await mountEditPage({ isAIGateway: true });

    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(backMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('打开「导入 OpenAPI 请求参数」未修改直接确认时，取消不会因缺省 description/required 补全而误弹窗', async () => {
    routeState.name = 'ResourceEdit';
    routeState.params.resourceId = '101';
    getResourceDetailMock.mockResolvedValueOnce({
      ...DETAIL_WITH_SCHEMA,
      schema: {
        version: '3.0.3',
        none_schema: false,
        parameters: [
          {
            in: 'query',
            name: 'page',
            schema: { type: 'integer' },
          },
        ],
      },
    });

    const wrapper = await mountEditPage();
    triggerAsyncServiceInit.current!();
    await nextTick();
    await nextTick();

    // 触发打开 OpenAPI 导入侧栏并原样确认其回填 JSON
    wrapper.findComponent({ name: 'AgDropdown' }).vm.$emit('on-change', { value: 'openapi' });
    await nextTick();
    const requestSlider = wrapper.findComponent({ name: 'RequestParamsJsonSlider' });
    const rawJson = JSON.parse(requestSlider.props('source') as string) as unknown;
    requestSlider.vm.$emit('confirm', rawJson);
    await nextTick();

    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(backMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('响应通过 JSON 改类型后再在表格改回原类型，取消不再误报未保存', async () => {
    routeState.name = 'ResourceEdit';
    routeState.params.resourceId = '101';
    getResourceDetailMock.mockResolvedValueOnce(DETAIL_WITH_SCHEMA);

    const wrapper = await mountEditPage();
    triggerAsyncServiceInit.current!();
    await nextTick();
    await nextTick();

    // 打开响应 JSON 侧栏，将 id 类型由 string 改为 integer 并确认
    const generateBtn = wrapper.findAll('.response-card__toolbar button')
      .find(btn => btn.text().includes('通过 JSON 生成'))!;
    await generateBtn.trigger('click');
    await nextTick();
    const responseSlider = wrapper.findComponent({ name: 'ResponseParamsJsonSlider' });
    responseSlider.vm.$emit('confirm', {
      schema: {
        type: 'object',
        properties: {
          id: {
            type: 'integer',
            description: '订单 ID',
          },
        },
      },
    });
    await nextTick();

    // 确认修改态取消会弹离开提示
    cancelLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
    expect(backMock).not.toHaveBeenCalled();

    // 在响应表格中把 id 的类型恢复为 string
    popInfoBoxMock.mockClear();
    const responseSelects = wrapper.find('.response-params').findAllComponents({ name: 'BkSelect' });
    // 第 0 个是根节点类型（object），第 1 个是 id 字段类型
    responseSelects[1].vm.$emit('update:modelValue', 'string');
    await nextTick();

    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(backMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('响应示例包含自有 __proto__ 键且通过 JSON 修改其内部值后，取消能正常确认离开', async () => {
    routeState.name = 'ResourceEdit';
    routeState.params.resourceId = '101';
    getResourceDetailMock.mockResolvedValueOnce({
      ...DETAIL_WITH_SCHEMA,
      schema: {
        version: '3.0.3',
        none_schema: false,
        responses: {
          200: {
            description: '成功',
            content: {
              'application/json': {
                schema: JSON.parse('{"type":"object","properties":{},"example":{"__proto__":{"value":1}}}'),
              },
            },
          },
        },
      },
    });

    const wrapper = await mountEditPage();
    triggerAsyncServiceInit.current!();
    await nextTick();
    await nextTick();

    const generateBtn = wrapper.findAll('.response-card__toolbar button')
      .find(btn => btn.text().includes('通过 JSON 生成'))!;
    await generateBtn.trigger('click');
    await nextTick();
    const responseSlider = wrapper.findComponent({ name: 'ResponseParamsJsonSlider' });
    responseSlider.vm.$emit(
      'confirm',
      JSON.parse('{"schema":{"type":"object","properties":{},"example":{"__proto__":{"value":2}}}}'),
    );
    await nextTick();

    confirmLeaveOnce();
    await clickCancelButton(wrapper);
    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
    expect(backMock).toHaveBeenCalledTimes(1);
    expect(messageMock).not.toHaveBeenCalled();

    wrapper.unmount();
  });
});
