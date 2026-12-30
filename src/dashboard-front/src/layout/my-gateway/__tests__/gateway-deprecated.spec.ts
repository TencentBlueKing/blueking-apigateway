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

import {
  Fragment,
  type VNode,
  defineComponent,
  h,
  nextTick,
} from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import { useGateway } from '@/stores/useGateway';
import { useGatewayRoleStore } from '@/stores/useGatewayRole';
import MyGatewayLayout from '../Index.vue';

const {
  getGatewayListMock,
  routeState,
  routerPushMock,
  routerReplaceMock,
} = vi.hoisted(() => ({
  getGatewayListMock: vi.fn(),
  routeState: {
    meta: {},
    params: { id: '1' },
    query: {},
    name: 'BasicInfo',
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
      resolve: () => ({ href: '/create' }),
    }),
  };
});

vi.mock('@/services/source/gateway/gateway', () => ({
  getGatewayDetail: vi.fn(),
  getGatewayList: getGatewayListMock,
}));

vi.mock('@/services/source/gateway/stage', () => ({
  getStageList: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/services/source/gateway/permission', () => ({
  getPermissionApplyList: vi.fn().mockResolvedValue({
    count: 0,
    results: [],
  }),
}));

vi.mock('@/services/source/gateway/mcp-server/permission', () => ({
  getMcpAppPermissionApplyPendingCount: vi.fn().mockResolvedValue({ count: 0 }),
}));

vi.mock('@/router/gateway-role-guard', () => ({
  isGatewayNavigationPending: () => false,
}));

interface ITooltipBinding {
  content?: string
  disabled?: boolean
}

const tooltipDirective = {
  mounted(el: HTMLElement, binding: { value?: ITooltipBinding }) {
    if (binding.value && typeof binding.value === 'object') {
      el.dataset.tooltipContent = binding.value.content ?? '';
      el.dataset.tooltipDisabled = String(Boolean(binding.value.disabled));
    }
  },
  updated(el: HTMLElement, binding: { value?: ITooltipBinding }) {
    if (binding.value && typeof binding.value === 'object') {
      el.dataset.tooltipContent = binding.value.content ?? '';
      el.dataset.tooltipDisabled = String(Boolean(binding.value.disabled));
    }
  },
};

interface IOptionNode {
  id: unknown
  name: string
}

const collectOptions = (nodes: VNode[]): IOptionNode[] => {
  const options: IOptionNode[] = [];
  nodes.forEach((node) => {
    if (node.type === Fragment) {
      if (Array.isArray(node.children)) {
        options.push(...collectOptions(node.children as VNode[]));
      }
      return;
    }
    if (node.props && 'id' in node.props) {
      options.push({
        id: node.props.id,
        name: String(node.props.name ?? ''),
      });
    }
  });
  return options;
};

const BkSelectStub = defineComponent({
  name: 'BkSelectStub',
  inheritAttrs: false,

  props: {
    modelValue: {
      type: [Number, String],
      default: '',
    },
  },

  setup(props, { slots }) {
    return () => {
      const optionNodes = slots.default?.() ?? [];
      const options = collectOptions(optionNodes);
      const selectedOption = options.find(option => option.id === props.modelValue);
      const selected = selectedOption
        ? [{
          value: selectedOption.id,
          label: selectedOption.name,
        }]
        : [];
      return h('div', { class: 'bk-select-stub' }, [
        h('div', { class: 'bk-select-trigger' }, slots.trigger?.({ selected })),
        h('div', { class: 'bk-select-options' }, optionNodes),
      ]);
    };
  },
});

const BkOptionStub = defineComponent({
  name: 'BkOptionStub',
  inheritAttrs: false,

  props: {
    id: {
      type: [Number, String],
      default: '',
    },

    name: {
      type: String,
      default: '',
    },
  },

  setup(_, { slots }) {
    return () => h('div', { class: 'select-option' }, slots.default?.());
  },
});

const BkNavigationStub = defineComponent({
  name: 'BkNavigationStub',
  inheritAttrs: false,

  setup(_, { slots }) {
    return () => h('div', { class: 'bk-navigation-stub' }, [
      h('div', { class: 'side-header' }, slots['side-header']?.()),
      h('div', { class: 'navigation-menu' }, slots.menu?.()),
      h('div', { class: 'content-view' }, slots.default?.()),
    ]);
  },
});

const createGateway = (overrides: Record<string, unknown> = {}) => ({
  id: 1,
  name: 'demo',
  display_name: '订单中心（旧版）',
  kind: 0,
  status: 1,
  is_deprecated: true,
  deprecated_note: '订单接口已迁移至 order-v2，请在 2027 年 3 月 31 日前完成切换。',
  is_official: false,
  resource_count: 0,
  stages: [],
  tenant_mode: '',
  tenant_id: '',
  ...overrides,
});

const mountLayout = async (options: {
  gatewayId?: number
  gateways?: ReturnType<typeof createGateway>[]
  currentGateway?: Record<string, unknown>
  listPromise?: Promise<{
    count: number
    results: ReturnType<typeof createGateway>[]
  }>
} = {}) => {
  const gatewayId = options.gatewayId ?? 1;
  routeState.params.id = String(gatewayId);

  const pinia = createPinia();
  setActivePinia(pinia);
  const gatewayStore = useGateway();
  gatewayStore.setCurrentGateway({
    id: gatewayId,
    kind: 0,
    status: 1,
    is_deprecated: gatewayId === 1,
    deprecated_note: gatewayId === 1 ? '订单接口已迁移至 order-v2，请在 2027 年 3 月 31 日前完成切换。' : '',
    ...options.currentGateway,
  });
  const roleStore = useGatewayRoleStore();
  roleStore.roles = {
    [gatewayId]: {
      role: 'administrator',
      status: 'ready',
    },
  };

  if (options.listPromise) {
    getGatewayListMock.mockReturnValue(options.listPromise);
  }
  else {
    getGatewayListMock.mockResolvedValue({
      count: (options.gateways ?? []).length,
      results: options.gateways ?? [],
    });
  }

  const wrapper = mount(MyGatewayLayout, {
    global: {
      plugins: [pinia, i18n],
      directives: {
        'bk-tooltips': tooltipDirective,
        'bk-xss-html': {},
      },
      stubs: {
        AgIcon: {
          props: ['name', 'size'],
          template: '<i class="ag-icon" :data-name="name" />',
        },
        BkBadge: true,
        BkMenu: { template: '<div><slot /></div>' },
        BkMenuItem: { template: '<div><slot /></div>' },
        BkNavigation: BkNavigationStub,
        BkOption: BkOptionStub,
        BkPopover: { template: '<span><slot /></span>' },
        BkSelect: BkSelectStub,
        BkSubmenu: { template: '<div><slot name="title" /><slot /></div>' },
        BkTag: {
          props: ['theme'],
          template: '<span class="bk-tag" :data-theme="theme"><slot /></span>',
        },
        ContentHeader: true,
        RouterView: true,
        V113ReleaseNoteDialog: true,
      },
    },
  });

  await flushPromises();

  return {
    wrapper,
    gatewayStore,
  };
};

beforeEach(() => {
  getGatewayListMock.mockReset();
  routerPushMock.mockReset();
  routerReplaceMock.mockReset();
  routeState.params.id = '1';
});

describe('layout/my-gateway 网关切换器弃用标记', () => {
  it('选中网关与下拉选项的网关名称后展示 deprecated 标记，hover 提示展示弃用说明', async () => {
    const gateways = [
      createGateway(),
      createGateway({
        id: 2,
        name: 'order-v2',
        display_name: '订单中心 V2',
        is_deprecated: false,
        deprecated_note: null,
      }),
    ];
    const { wrapper } = await mountLayout({ gateways });

    const trigger = wrapper.get('.gateway-select-trigger');
    expect(trigger.get('.gateway-select-name').text()).toBe('订单中心（旧版） (demo)');
    const triggerTag = trigger.get('.gateway-deprecated-tag');
    expect(triggerTag.text()).toBe('deprecated');
    expect(triggerTag.attributes('data-theme')).toBe('danger');
    expect(triggerTag.attributes('data-tooltip-content')).toBe(gateways[0].deprecated_note);
    expect(triggerTag.attributes('data-tooltip-disabled')).toBe('false');

    const options = wrapper.findAll('.select-option');
    expect(options).toHaveLength(2);
    const deprecatedOptionTag = options[0].get('.bk-tag[data-theme="danger"]');
    expect(deprecatedOptionTag.text()).toBe('deprecated');
    expect(deprecatedOptionTag.attributes('data-tooltip-content')).toBe(gateways[0].deprecated_note);
    expect(deprecatedOptionTag.attributes('data-tooltip-disabled')).toBe('false');
    expect(options[1].find('.bk-tag[data-theme="danger"]').exists()).toBe(false);
  });

  it('当前选中网关未弃用时不展示 deprecated 标记', async () => {
    const gateways = [
      createGateway(),
      createGateway({
        id: 2,
        name: 'order-v2',
        display_name: '订单中心 V2',
        is_deprecated: false,
        deprecated_note: null,
      }),
    ];
    const { wrapper } = await mountLayout({
      gatewayId: 2,
      gateways,
    });

    const trigger = wrapper.get('.gateway-select-trigger');
    expect(trigger.get('.gateway-select-name').text()).toBe('订单中心 V2 (order-v2)');
    expect(trigger.find('.gateway-deprecated-tag').exists()).toBe(false);

    const options = wrapper.findAll('.select-option');
    expect(options[0].get('.bk-tag[data-theme="danger"]').text()).toBe('deprecated');
    expect(options[1].find('.bk-tag[data-theme="danger"]').exists()).toBe(false);
  });

  it('网关列表异步返回前，使用网关详情展示当前网关名称与弃用标记，列表返回后保持一致', async () => {
    let resolveList!: (value: {
      count: number
      results: ReturnType<typeof createGateway>[]
    }) => void;
    const listPromise = new Promise<{
      count: number
      results: ReturnType<typeof createGateway>[]
    }>((resolve) => {
      resolveList = resolve;
    });
    const detail = createGateway();
    const { wrapper } = await mountLayout({
      gatewayId: 1,
      currentGateway: {
        name: detail.name,
        display_name: detail.display_name,
      },
      listPromise,
    });

    const trigger = wrapper.get('.gateway-select-trigger');
    expect(trigger.get('.gateway-select-name').text()).toBe('订单中心（旧版） (demo)');
    expect(trigger.find('.gateway-deprecated-tag').exists()).toBe(true);
    expect(wrapper.findAll('.select-option')).toHaveLength(0);

    resolveList({
      count: 1,
      results: [detail],
    });
    await nextTick();
    await flushPromises();

    expect(wrapper.get('.gateway-select-trigger .gateway-select-name').text()).toBe('订单中心（旧版） (demo)');
    expect(wrapper.findAll('.select-option')).toHaveLength(1);
  });

  it('网关列表不包含当前网关时，回退到网关详情展示名称与弃用标记', async () => {
    const { wrapper } = await mountLayout({
      gatewayId: 1,
      gateways: [
        createGateway({
          id: 2,
          name: 'order-v2',
          display_name: '订单中心 V2',
          is_deprecated: false,
          deprecated_note: null,
        }),
      ],
      currentGateway: {
        name: 'demo',
        display_name: '订单中心（旧版）',
        is_deprecated: true,
        deprecated_note: '订单接口已迁移至 order-v2，请在 2027 年 3 月 31 日前完成切换。',
      },
    });

    const trigger = wrapper.get('.gateway-select-trigger');
    expect(trigger.get('.gateway-select-name').text()).toBe('订单中心（旧版） (demo)');
    expect(trigger.get('.gateway-deprecated-tag').text()).toBe('deprecated');
  });

  it('基本信息页修改弃用说明或取消弃用后，选择器与下拉选项同步更新', async () => {
    const gateways = [createGateway()];
    const { wrapper, gatewayStore } = await mountLayout({ gateways });

    gatewayStore.setCurrentGateway({
      id: 1,
      kind: 0,
      status: 1,
      is_deprecated: true,
      deprecated_note: '新弃用说明',
    });
    await nextTick();
    await flushPromises();

    expect(wrapper.get('.gateway-select-trigger .gateway-deprecated-tag').attributes('data-tooltip-content'))
      .toBe('新弃用说明');
    expect(wrapper.get('.select-option .bk-tag[data-theme="danger"]').attributes('data-tooltip-content'))
      .toBe('新弃用说明');

    gatewayStore.setCurrentGateway({
      id: 1,
      kind: 0,
      status: 1,
      is_deprecated: false,
      deprecated_note: '',
    });
    await nextTick();
    await flushPromises();

    expect(wrapper.find('.gateway-select-trigger .gateway-deprecated-tag').exists()).toBe(false);
    expect(wrapper.find('.select-option .bk-tag[data-theme="danger"]').exists()).toBe(false);
  });

  it('网关选择器展开与收起时箭头 is-open 类随 toggle 事件切换', async () => {
    const { wrapper } = await mountLayout({ gateways: [createGateway()] });
    const select = wrapper.getComponent(BkSelectStub);

    expect(wrapper.get('.gateway-select-arrow').classes()).not.toContain('is-open');

    select.vm.$emit('toggle', true);
    await nextTick();
    expect(wrapper.get('.gateway-select-arrow').classes()).toContain('is-open');

    select.vm.$emit('toggle', false);
    await nextTick();
    expect(wrapper.get('.gateway-select-arrow').classes()).not.toContain('is-open');
  });

  it('网关信息变更重建选择器时复位展开态，避免箭头保持旋转', async () => {
    const { wrapper, gatewayStore } = await mountLayout({ gateways: [createGateway()] });
    wrapper.getComponent(BkSelectStub).vm.$emit('toggle', true);
    await nextTick();
    expect(wrapper.get('.gateway-select-arrow').classes()).toContain('is-open');

    gatewayStore.setCurrentGateway({
      id: 1,
      kind: 0,
      status: 1,
      display_name: '订单中心（新）',
    });
    await nextTick();
    await flushPromises();

    expect(wrapper.get('.gateway-select-trigger .gateway-select-name').text()).toBe('订单中心（新） (demo)');
    expect(wrapper.get('.gateway-select-arrow').classes()).not.toContain('is-open');
  });
});
