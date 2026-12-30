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

/// <reference lib="es2024.promise" />

/* eslint-disable vue/one-component-per-file */
import { defineComponent, h } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { Message } from 'bkui-vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import RequestError from '@/services/http/lib/request-error';
import { useUserInfo } from '@/stores/useUserInfo';
import type { IPopInfoBoxProps } from '@/utils/pop-info-box';
import type { IMember } from '../../types';

const { patchGatewayMemberMock, popInfoBoxMock, reportErrorMock } = vi.hoisted(() => ({
  patchGatewayMemberMock: vi.fn(),
  popInfoBoxMock: vi.fn(),
  reportErrorMock: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '12' } }),
}));

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    Message: vi.fn(),
  };
});

vi.mock('@/services/source/gateway/member', () => ({
  patchGatewayMember: patchGatewayMemberMock,
}));

vi.mock('@/utils/pop-info-box', () => ({ popInfoBox: popInfoBoxMock }));

vi.mock('../PermissionModel.vue', () => ({
  default: { template: '<div />' },
}));

import EditMember from '../EditMember.vue';

enableAutoUnmount(afterEach);

const currentAdmin: IMember = {
  id: 1,
  username: 'admin',
  role: 'administrator',
};

const downgradedMember: IMember = {
  ...currentAdmin,
  role: 'operator',
};

const SlotStub = defineComponent({
  setup(_, { slots }) {
    return () => h('div', [slots.header?.(), slots.default?.(), slots.footer?.()]);
  },
});

const RadioGroupStub = defineComponent({
  emits: ['update:modelValue'],

  setup(_, { emit }) {
    return () => h('button', {
      'type': 'button',
      'data-test': 'select-operator',
      'onClick': () => emit('update:modelValue', 'operator'),
    });
  },
});

// 打开侧栏并把当前用户从管理员降级为运营者，停在二次确认弹窗
const openSelfDowngradeConfirm = async () => {
  const pinia = createPinia();
  setActivePinia(pinia);
  useUserInfo().info.username = currentAdmin.username;

  const wrapper = mount(EditMember, {
    props: {
      isShow: false,
      adminCount: 2,
      member: currentAdmin,
    },
    global: {
      plugins: [pinia, i18n],
      stubs: {
        BkSideslider: SlotStub,
        BkForm: SlotStub,
        BkFormItem: SlotStub,
        BkRadioGroup: RadioGroupStub,
        BkRadio: SlotStub,
        BkButton: {
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
        },
      },
    },
  });

  await wrapper.setProps({ isShow: true });
  await wrapper.get('[data-test="select-operator"]').trigger('click');
  await wrapper.findAll('button').find(button => button.text() === '确定')!.trigger('click');
  await flushPromises();

  expect(popInfoBoxMock).toHaveBeenCalledTimes(1);
  const { beforeClose } = popInfoBoxMock.mock.calls[0][0] as Required<IPopInfoBoxProps>;

  return {
    wrapper,
    confirm: () => beforeClose('confirm'),
  };
};

describe('member-management/EditMember 降级自己的二次确认', () => {
  beforeEach(() => {
    patchGatewayMemberMock.mockReset();
    popInfoBoxMock.mockReset();
    vi.stubGlobal('reportError', reportErrorMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('提交成功后关闭确认弹窗与侧栏，提示成功并派发 done', async () => {
    patchGatewayMemberMock.mockResolvedValue(downgradedMember);
    const { wrapper, confirm } = await openSelfDowngradeConfirm();

    expect(await confirm()).toBe(true);

    expect(patchGatewayMemberMock).toHaveBeenCalledExactlyOnceWith(12, 1, { role: 'operator' });
    expect(wrapper.emitted('update:isShow')).toEqual([[false]]);
    expect(wrapper.emitted('done')).toEqual([[downgradedMember]]);
    expect(Message).toHaveBeenCalledExactlyOnceWith({
      theme: 'success',
      message: '角色变更成功',
    });
  });

  it('请求在途时离开页面，变更成功后确认弹窗仍能关闭且不再弹出原页面提示', async () => {
    const response = Promise.withResolvers<IMember>();
    patchGatewayMemberMock.mockReturnValue(response.promise);
    const { wrapper, confirm } = await openSelfDowngradeConfirm();

    const closing = confirm();
    wrapper.unmount();
    response.resolve(downgradedMember);

    // InfoBox 为全局单例，返回 false 会让弹窗残留在离开后的页面上
    expect(await closing).toBe(true);
    expect(Message).not.toHaveBeenCalled();
  });

  it('变更成功但后续提示抛错时，不误判为提交失败，错误单独上报', async () => {
    const messageFailure = new TypeError('message failed');
    vi.mocked(Message).mockImplementationOnce(() => {
      throw messageFailure;
    });
    patchGatewayMemberMock.mockResolvedValue(downgradedMember);
    const { confirm } = await openSelfDowngradeConfirm();

    expect(await confirm()).toBe(true);
    expect(reportErrorMock).toHaveBeenCalledTimes(1);
    expect(reportErrorMock.mock.calls[0][0]).toBe(messageFailure);
  });

  it('提交失败时保留确认弹窗与侧栏，可再次确认重试', async () => {
    const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    patchGatewayMemberMock
      .mockRejectedValueOnce(new RequestError(500, '服务异常'))
      .mockResolvedValueOnce(downgradedMember);
    const { wrapper, confirm } = await openSelfDowngradeConfirm();

    expect(await confirm()).toBe(false);
    expect(wrapper.emitted('update:isShow')).toBeUndefined();
    expect(wrapper.emitted('done')).toBeUndefined();
    // EditMember 通过 runAsync + try/catch 接管接口错误，不触发全局 reportError 也不重复打控制台错误
    expect(reportErrorMock).not.toHaveBeenCalled();
    expect(consoleErrorSpy).not.toHaveBeenCalled();

    expect(await confirm()).toBe(true);
    expect(wrapper.emitted('done')).toEqual([[downgradedMember]]);
  });

  it('请求在途时重复确认不重复提交，也不提前关闭弹窗', async () => {
    const response = Promise.withResolvers<IMember>();
    patchGatewayMemberMock.mockReturnValue(response.promise);
    const { confirm } = await openSelfDowngradeConfirm();

    const firstConfirm = confirm();
    expect(await confirm()).toBe(false);
    expect(patchGatewayMemberMock).toHaveBeenCalledTimes(1);

    response.resolve(downgradedMember);
    expect(await firstConfirm).toBe(true);
  });
});
