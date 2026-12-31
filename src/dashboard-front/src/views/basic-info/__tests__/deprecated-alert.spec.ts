/* eslint-disable vue/one-component-per-file -- 测试中定义多个局部组件存根。 */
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

import { defineComponent, h, nextTick } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import { useGatewayRoleStore } from '@/stores/useGatewayRole';

const {
  deleteGatewayMock,
  getGatewayDetailMock,
  getGuideDocsMock,
  getReleasingStatusMock,
  messageMock,
  patchGatewayMock,
  popInfoBoxMock,
  updateGatewayStatusMock,
  routeState,
  routerPushMock,
  routerReplaceMock,
} = vi.hoisted(() => ({
  deleteGatewayMock: vi.fn(),
  getGatewayDetailMock: vi.fn(),
  getGuideDocsMock: vi.fn(),
  getReleasingStatusMock: vi.fn(),
  messageMock: vi.fn(),
  patchGatewayMock: vi.fn(),
  popInfoBoxMock: vi.fn(),
  updateGatewayStatusMock: vi.fn(),
  routeState: {
    params: { id: '1' },
    query: {},
    fullPath: '/gateway/1/basic-info',
  },
  routerPushMock: vi.fn(),
  routerReplaceMock: vi.fn(),
}));

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>();
  return {
    ...actual,
    useRoute: () => routeState,
    useRouter: () => ({
      currentRoute: { value: routeState },
      push: routerPushMock,
      replace: routerReplaceMock,
    }),
  };
});

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    InfoBox: vi.fn(),
    Message: messageMock,
  };
});

vi.mock('@/services/source/gateway/gateway', () => ({
  deleteGateway: deleteGatewayMock,
  getGatewayDetail: getGatewayDetailMock,
  getGuideDocs: getGuideDocsMock,
  getReleasingStatus: getReleasingStatusMock,
  patchGateway: patchGatewayMock,
  updateGatewayStatus: updateGatewayStatusMock,
}));

vi.mock('@/utils/pop-info-box', () => ({
  popInfoBox: popInfoBoxMock,
}));

vi.mock('@/router/gateway-role-guard', () => ({
  isGatewayNavigationPending: () => false,
}));

import BasicInfo from '../Index.vue';

const BkAlertStub = defineComponent({
  name: 'BkAlertStub',
  inheritAttrs: false,

  props: {
    theme: {
      type: String,
      default: '',
    },

    title: {
      type: String,
      default: '',
    },
  },

  setup(props, { slots, attrs }) {
    return () => h('div', {
      ...attrs,
      'class': ['bk-alert-stub', attrs.class],
      'data-theme': props.theme,
    }, [
      props.title ? h('div', { class: 'bk-alert-title' }, props.title) : slots.title?.(),
      h('div', { class: 'bk-alert-description' }, slots.default?.()),
    ]);
  },
});

const BkButtonStub = defineComponent({
  name: 'BkButtonStub',

  props: {
    disabled: Boolean,
    loading: Boolean,
    text: Boolean,

    theme: {
      type: String,
      default: '',
    },
  },

  emits: ['click'],

  setup(props, { slots, emit }) {
    return () => h('button', {
      type: 'button',
      disabled: props.disabled,
      onClick: (event: MouseEvent) => emit('click', event),
    }, slots.default?.());
  },
});

const BkDialogStub = defineComponent({
  name: 'BkDialogStub',

  props: {
    isShow: Boolean,

    title: {
      type: String,
      default: '',
    },

    width: {
      type: [String, Number],
      default: '',
    },
  },

  setup(props, { slots }) {
    return () => props.isShow
      ? h('div', { class: 'bk-dialog-stub' }, [
        h('div', { class: 'bk-dialog-title' }, props.title),
        h('div', { class: 'bk-dialog-content' }, slots.default?.()),
        h('div', { class: 'bk-dialog-footer' }, slots.footer?.()),
      ])
      : null;
  },
});

const BkFormStub = defineComponent({
  name: 'BkFormStub',
  inheritAttrs: false,

  setup(_, { slots, expose }) {
    expose({
      validate: () => Promise.resolve(true),
      clearValidate: () => undefined,
    });
    return () => h('form', slots.default?.());
  },
});

const BkInputStub = defineComponent({
  name: 'BkInputStub',

  props: {
    modelValue: {
      type: String,
      default: '',
    },

    type: {
      type: String,
      default: 'text',
    },
  },

  emits: ['update:modelValue'],

  setup(props, { emit }) {
    return () => h(props.type === 'textarea' ? 'textarea' : 'input', {
      class: 'bk-input-stub',
      value: props.modelValue ?? '',
      onInput: (event: Event) => emit('update:modelValue', (event.target as HTMLInputElement).value),
    });
  },
});

const BkTagStub = defineComponent({
  name: 'BkTagStub',

  props: {
    theme: {
      type: String,
      default: '',
    },
  },

  setup(props, { slots }) {
    return () => h('span', {
      'class': 'bk-tag',
      'data-theme': props.theme,
    }, slots.default?.());
  },
});

const EmptyStub = defineComponent({
  name: 'EmptyStub',

  setup(_, { slots }) {
    return () => h('div', slots.default?.());
  },
});

const BkDropdownStub = defineComponent({
  name: 'BkDropdownStub',

  setup(_, { slots }) {
    return () => h('div', { class: 'bk-dropdown-stub' }, [
      slots.default?.(),
      slots.content?.(),
    ]);
  },
});

const BkDropdownItemStub = defineComponent({
  name: 'BkDropdownItemStub',

  props: {
    extCls: {
      type: String,
      default: '',
    },
  },

  emits: ['click'],

  setup(props, { slots, emit }) {
    return () => h('li', {
      'class': ['bk-dropdown-item-stub', props.extCls],
      'data-ext-cls': props.extCls,
      'onClick': (event: MouseEvent) => emit('click', event),
    }, slots.default?.());
  },
});

const createDetail = (overrides: Record<string, unknown> = {}) => ({
  id: 1,
  name: 'demo',
  display_name: '订单中心',
  description: '旧版订单网关',
  description_en: '',
  public_key_fingerprint: 'fingerprint',
  public_key: 'public-key',
  bk_app_codes: [],
  related_app_codes: ['app-1'],
  docs_url: '',
  api_domain: 'demo.example.com',
  created_by: 'admin',
  created_time: '2026-01-01 00:00:00',
  updated_time: '2026-01-01 00:00:00',
  maintainers: ['admin'],
  developers: ['dev'],
  is_public: true,
  is_official: false,
  kind: 0,
  status: 1,
  api_type: null,
  user_auth_type: '',
  allow_update_gateway_auth: false,
  gateways_of_accessed_by_user: [],
  gateways_of_accessed_by_gateway: [],
  related_applications: null,
  links: '{}',
  is_deprecated: true,
  deprecated_note: '订单接口已迁移至 order-v2，请在 2027 年 3 月 31 日前完成切换。',
  tenant_mode: '',
  tenant_id: '',
  doc_maintainers: {
    type: 'user',
    contacts: ['admin'],
    service_account: {
      name: '',
      link: '',
    },
  },
  extra_info: {
    language: 'python',
    repository: '',
  },
  oauth2_app_enabled: false,
  ...overrides,
});

const mountBasicInfo = async (options: {
  detail?: ReturnType<typeof createDetail>
  role?: string
} = {}) => {
  const detail = options.detail ?? createDetail();
  routeState.params.id = String(detail.id);

  const pinia = createPinia();
  setActivePinia(pinia);
  const roleStore = useGatewayRoleStore();
  roleStore.roles = {
    [detail.id]: {
      role: options.role ?? 'administrator',
      status: 'ready',
    },
  } as typeof roleStore.roles;

  getGatewayDetailMock.mockResolvedValue(detail);

  const wrapper = mount(BasicInfo, {
    global: {
      plugins: [pinia, i18n],
      directives: {
        'bk-tooltips': {},
        'bk-xss-html': {},
      },
      stubs: {
        AgCopyButton: true,
        AgIcon: { template: '<i />' },
        AgMarkdownViewer: true,
        AgSideslider: true,
        AngleUpFill: { template: '<i />' },
        BkAlert: BkAlertStub,
        BkButton: BkButtonStub,
        BkCollapse: EmptyStub,
        BkCollapsePanel: {
          template: '<div><slot name="header" /><slot name="content" /></div>',
        },
        BkDialog: BkDialogStub,
        BkDropdown: BkDropdownStub,
        BkDropdownItem: BkDropdownItemStub,
        BkDropdownMenu: EmptyStub,
        BkForm: BkFormStub,
        BkFormItem: {
          props: ['label', 'property', 'required'],
          template: '<div class="bk-form-item-stub"><slot /></div>',
        },
        BkInput: BkInputStub,
        BkLoading: EmptyStub,
        BkTag: BkTagStub,
        EditAPIDoc: true,
        EditBasicInfoDialog: true,
        EditMember: true,
        TenantUserEditor: true,
      },
    },
  });

  await flushPromises();

  return {
    wrapper,
    detail,
  };
};

const findButton = (wrapper: ReturnType<typeof mount>, text: string) => {
  const button = wrapper.findAll('button').find(btn => btn.text().trim() === text);
  if (!button) {
    throw new Error(`Button "${text}" not found`);
  }
  return button;
};

beforeEach(() => {
  deleteGatewayMock.mockReset();
  getGatewayDetailMock.mockReset();
  getGuideDocsMock.mockReset();
  getReleasingStatusMock.mockReset().mockResolvedValue({ is_releasing: false });
  messageMock.mockReset();
  patchGatewayMock.mockReset().mockResolvedValue({});
  popInfoBoxMock.mockReset();
  updateGatewayStatusMock.mockReset();
  routerPushMock.mockReset();
  routerReplaceMock.mockReset();
  routeState.params.id = '1';
});

describe('basic-info/Index 弃用说明', () => {
  it('弃用网关展示 warning 提示的弃用说明与操作按钮，说明仅展示弃用文案', async () => {
    const detail = createDetail();
    const { wrapper } = await mountBasicInfo({ detail });

    const alert = wrapper.get('.deprecated-alert');
    expect(alert.attributes('data-theme')).toBe('warning');
    expect(alert.get('.deprecated-alert-label').text()).toBe('弃用说明');
    expect(alert.get('.deprecated-alert-note').text()).toBe(detail.deprecated_note);
    expect(alert.findAll('.deprecated-alert-actions button').map(btn => btn.text().trim()))
      .toEqual(['编辑说明', '取消弃用标记']);

    const headerTags = wrapper.get('.header-info-tag');
    expect(headerTags.find('.bk-tag[data-theme="danger"]').text()).toBe('deprecated');
  });

  it('未弃用网关不展示弃用说明', async () => {
    const { wrapper } = await mountBasicInfo({
      detail: createDetail({
        is_deprecated: false,
        deprecated_note: '',
      }),
    });

    expect(wrapper.find('.deprecated-alert').exists()).toBe(false);
    expect(wrapper.get('.header-info-tag').find('.bk-tag[data-theme="danger"]').exists()).toBe(false);
  });

  it('弃用说明为空时展示 --', async () => {
    const { wrapper } = await mountBasicInfo({
      detail: createDetail({
        is_deprecated: true,
        deprecated_note: '',
      }),
    });

    expect(wrapper.get('.deprecated-alert-note').text()).toBe('--');
  });

  it('点击编辑说明打开弹窗并回填弃用说明，确认后保存新的说明', async () => {
    const detail = createDetail();
    const { wrapper } = await mountBasicInfo({ detail });

    await findButton(wrapper, '编辑说明').trigger('click');
    await nextTick();

    const dialog = wrapper.get('.bk-dialog-stub');
    expect(dialog.get('.bk-dialog-title').text()).toBe('编辑弃用说明');
    const textarea = dialog.get('textarea');
    expect((textarea.element as HTMLTextAreaElement).value).toBe(detail.deprecated_note);

    const updatedNote = '订单接口已迁移至 order-v2，请尽快切换。';
    await textarea.setValue(updatedNote);
    await nextTick();

    const confirmBtn = dialog.findAll('.bk-dialog-footer button')
      .find(btn => btn.text().trim() === '确定')!;
    await confirmBtn.trigger('click');
    await flushPromises();

    expect(patchGatewayMock).toHaveBeenCalledTimes(1);
    const [gatewayId, payload] = patchGatewayMock.mock.calls[0];
    expect(gatewayId).toBe(detail.id);
    expect(payload.is_deprecated).toBe(true);
    expect(payload.deprecated_note).toBe(updatedNote);
    expect(wrapper.get('.deprecated-alert-note').text()).toBe(updatedNote);
    expect(wrapper.find('.bk-dialog-stub').exists()).toBe(false);
  });

  it('点击取消弃用标记弹出确认框，确认后移除弃用标记与说明', async () => {
    const detail = createDetail();
    const { wrapper } = await mountBasicInfo({ detail });

    await findButton(wrapper, '取消弃用标记').trigger('click');

    expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
    const options = popInfoBoxMock.mock.calls[0][0];
    expect(options.title).toBe('确认取消弃用标记？');

    await options.onConfirm();
    await flushPromises();

    expect(patchGatewayMock).toHaveBeenCalledTimes(1);
    const [gatewayId, payload] = patchGatewayMock.mock.calls[0];
    expect(gatewayId).toBe(detail.id);
    expect(payload.is_deprecated).toBe(false);
    expect(payload.deprecated_note).toBe('');
    expect(wrapper.find('.deprecated-alert').exists()).toBe(false);
    expect(messageMock).toHaveBeenCalledWith(expect.objectContaining({
      theme: 'success',
    }));
  });

  it('无编辑权限时仅展示弃用说明，不展示操作按钮', async () => {
    const { wrapper } = await mountBasicInfo({
      detail: createDetail(),
      role: '',
    });

    expect(wrapper.find('.deprecated-alert').exists()).toBe(true);
    expect(wrapper.find('.deprecated-alert-actions').exists()).toBe(false);
    expect(getReleasingStatusMock).not.toHaveBeenCalled();
  });

  it('网关停用时仅展示弃用说明，不展示操作按钮', async () => {
    const detail = createDetail({ status: 0 });
    const { wrapper } = await mountBasicInfo({ detail });

    expect(wrapper.find('.deprecated-alert').exists()).toBe(true);
    expect(wrapper.find('.deprecated-alert-actions').exists()).toBe(false);
  });

  it('更多菜单项向 BkDropdownItem 传入字符串类型的 extCls，启用与停用态均不触发 prop 类型告警', async () => {
    const warnSpy = vi.spyOn(console, 'warn');

    const { wrapper: activeWrapper } = await mountBasicInfo({
      detail: createDetail({
        status: 1,
        is_deprecated: false,
      }),
    });
    const activeItems = activeWrapper.findAll('.bk-dropdown-item-stub');
    expect(activeItems.map(item => item.attributes('data-ext-cls'))).toEqual(['', 'is-disabled']);

    const { wrapper: inactiveWrapper } = await mountBasicInfo({
      detail: createDetail({
        status: 0,
        is_deprecated: false,
      }),
    });
    const inactiveItems = inactiveWrapper.findAll('.bk-dropdown-item-stub');
    expect(inactiveItems.map(item => item.attributes('data-ext-cls'))).toEqual(['is-disabled', '']);

    expect(
      warnSpy.mock.calls.filter(args => args.some(arg => String(arg).includes('extCls'))),
    ).toHaveLength(0);
  });
});
