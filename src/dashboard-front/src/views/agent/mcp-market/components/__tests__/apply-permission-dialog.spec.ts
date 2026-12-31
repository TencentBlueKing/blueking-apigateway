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
import { defineComponent, h } from 'vue';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getUserApplicationList } from '@/services/source/me/application';
import { marketplacePermissionApply } from '@/services/source/mcp-marketplace';
import { openExternalLink } from '@/utils/safe-open';
import ApplyPermissionDialog from '../ApplyPermissionDialog.vue';

const { infoBoxMock } = vi.hoisted(() => ({
  infoBoxMock: vi.fn(),
}));

vi.mock('bkui-vue', () => ({
  Form: {
    name: 'BkForm',
    template: '<div><slot /></div>',
    methods: {
      validate: () => Promise.resolve(),
    },
  },
  InfoBox: infoBoxMock,
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string, params?: Record<string, string>) =>
      key.replace(/\{(\w+)\}/g, (_, name: string) => params?.[name] ?? ''),
  }),
}));

vi.mock('@/stores/useEnv', () => ({
  useEnv: () => ({
    env: {
      PAAS_APP_CREATE_LINK: '',
    },
  }),
}));

vi.mock('@/utils/safe-open', () => ({
  openExternalLink: vi.fn(),
}));

vi.mock('@/services/source/mcp-marketplace', () => ({
  marketplacePermissionApply: vi.fn(),
}));

vi.mock('@/services/source/me/application', () => ({
  getUserApplicationList: vi.fn(),
}));

enableAutoUnmount(afterEach);

const SelectStub = defineComponent({
  name: 'BkSelectStub',
  emits: ['update:modelValue'],

  setup(_props, { emit }) {
    return () => h('div', {
      class: 'select-stub',
      onClick: () => emit('update:modelValue', 'demo-app'),
    });
  },
});

const ButtonStub = {
  name: 'BkButtonStub',
  template: '<button><slot /></button>',
};

interface IMountOptions {
  permissionAutoApproveEnabled?: boolean
  itsmTicketUrl?: string
}

const mountDialog = async (options: IMountOptions = {}) => {
  const {
    permissionAutoApproveEnabled = false,
    itsmTicketUrl = '',
  } = options;

  vi.mocked(getUserApplicationList).mockResolvedValue([
    {
      bk_app_code: 'demo-app',
      name: 'Demo App',
    },
  ] as never);
  vi.mocked(marketplacePermissionApply).mockResolvedValue([
    {
      record_id: 1,
      bk_app_code: 'demo-app',
      mcp_server_id: 1,
      itsm_ticket_id: '1',
      itsm_ticket_url: itsmTicketUrl,
    },
  ] as never);

  const wrapper = mount(ApplyPermissionDialog, {
    props: {
      isShow: true,
      mcpId: 1,
      mcpName: 'demo-mcp',
      permissionAutoApproveEnabled,
    },
    global: {
      stubs: {
        BkDialog: { template: '<div><slot /><slot name="footer" /></div>' },
        BkForm: {
          template: '<div><slot /></div>',
          methods: {
            validate: () => Promise.resolve(),
          },
        },
        BkFormItem: { template: '<div><slot name="label" /><slot /></div>' },
        BkSelect: SelectStub,
        BkOption: true,
        BkButton: ButtonStub,
        PermissionApplyAlert: true,
        AgIcon: true,
      },
    },
  });

  // 触发 isShow watch 加载可选应用列表
  await wrapper.setProps({ isShow: false });
  await wrapper.setProps({ isShow: true });
  await flushPromises();

  await wrapper.get('.select-stub').trigger('click');
  const confirmButton = wrapper.findAll('button')
    .find(button => button.text() === '确定')!;
  await confirmButton.trigger('click');
  await flushPromises();

  const dialogOptions = infoBoxMock.mock.calls.at(-1)?.[0] as {
    title: string
    content: () => unknown
  };
  const contentText = mount(defineComponent({
    render: () => h(dialogOptions.content() as never),
  })).text();

  return {
    wrapper,
    title: dialogOptions.title,
    contentText,
  };
};

describe('ApplyPermissionDialog 申请结果文案', () => {
  beforeEach(() => {
    infoBoxMock.mockReset();
  });

  it('免审批且 ITSM 待回调时，标题为已提交并提示将自动审批通过', async () => {
    const { wrapper, title, contentText } = await mountDialog({
      permissionAutoApproveEnabled: true,
      itsmTicketUrl: 'https://itsm.example.com/ticket/1',
    });

    expect(wrapper.text()).toContain('将自动审批通过');
    expect(title).toBe('权限申请已提交');
    expect(contentText).toContain('Demo App');
    expect(contentText).toContain('demo-mcp');
    expect(contentText).toContain('将自动审批通过');
    expect(contentText).toContain('查看审批进度');
    expect(contentText).not.toContain('已自动通过');
    expect(contentText).not.toContain('申请将自动通过');
  });

  it('免审批但 ITSM 未就绪无工单链接时，不展示审批进度且不断言已通过', async () => {
    const { title, contentText } = await mountDialog({
      permissionAutoApproveEnabled: true,
      itsmTicketUrl: '',
    });

    expect(title).toBe('权限申请已提交');
    expect(contentText).toContain('将自动审批通过');
    expect(contentText).not.toContain('查看审批进度');
    expect(contentText).not.toContain('已自动通过');
  });

  it('详情页快照过期的非免审批场景保持人工审批文案', async () => {
    const { title, contentText } = await mountDialog({
      permissionAutoApproveEnabled: false,
      itsmTicketUrl: '',
    });

    expect(title).toBe('权限申请已提交');
    expect(contentText).toContain('权限审批通过后即可正常使用');
    expect(contentText).not.toContain('已自动通过');
  });

  it('工单链接存在时通过 openExternalLink 打开', async () => {
    const { contentText } = await mountDialog({
      itsmTicketUrl: 'https://itsm.example.com/ticket/2',
    });
    const contentWrapper = mount(defineComponent({
      render: () => h(infoBoxMock.mock.calls.at(-1)?.[0].content() as never),
    }));

    expect(contentText).toContain('查看审批进度');
    await contentWrapper.get('div.cursor-pointer').trigger('click');
    expect(openExternalLink).toHaveBeenCalledWith('https://itsm.example.com/ticket/2', '_blank');
  });

  it('表单校验不通过时不提交且不输出 console.error', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    vi.mocked(getUserApplicationList).mockResolvedValue([]);
    vi.mocked(marketplacePermissionApply).mockClear();

    const wrapper = mount(ApplyPermissionDialog, {
      props: {
        isShow: true,
        mcpId: 1,
        mcpName: 'demo-mcp',
      },
      global: {
        stubs: {
          BkDialog: { template: '<div><slot /><slot name="footer" /></div>' },
          BkForm: {
            template: '<div><slot /></div>',
            methods: {
              validate: () => Promise.reject(new Error('校验未通过')),
            },
          },
          BkFormItem: { template: '<div><slot name="label" /><slot /></div>' },
          BkSelect: SelectStub,
          BkOption: true,
          BkButton: ButtonStub,
          PermissionApplyAlert: true,
          AgIcon: true,
        },
      },
    });

    const confirmButton = wrapper.findAll('button')
      .find(button => button.text() === '确定')!;
    await confirmButton.trigger('click');
    await flushPromises();

    expect(marketplacePermissionApply).not.toHaveBeenCalled();
    expect(errorSpy).not.toHaveBeenCalled();
  });
});
