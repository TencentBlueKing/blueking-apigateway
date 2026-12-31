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
import { createGatewayMembers } from '@/services/source/gateway/member';
import type { IGatewayMemberBatchCreateOutput } from '@/services/types/gateway/member';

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
  createGatewayMembers: vi.fn(),
}));

vi.mock('@/components/user/user-selector/Index.vue', () => ({
  default: {
    name: 'UserSelectorStub',
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template: '<div />',
  },
}));

vi.mock('../PermissionModel.vue', () => ({
  default: { template: '<div />' },
}));

import AddMember from '../AddMember.vue';

enableAutoUnmount(afterEach);

const reportErrorMock = vi.fn<(err: unknown) => void>();

const SlotStub = defineComponent({
  setup(_, { slots }) {
    return () => h('div', [slots.default?.(), slots.footer?.()]);
  },
});

const RadioGroupStub = defineComponent({
  emits: ['update:modelValue'],

  setup(_, { emit }) {
    return () => h('button', {
      'type': 'button',
      'data-test': 'select-administrator',
      'onClick': () => emit('update:modelValue', 'administrator'),
    });
  },
});

const openSlider = async () => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const wrapper = mount(AddMember, {
    props: { isShow: false },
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
  return wrapper;
};

type SliderWrapper = Awaited<ReturnType<typeof openSlider>>;

const getSelector = (wrapper: SliderWrapper) => wrapper.findComponent({ name: 'UserSelectorStub' });

const selectUsers = async (wrapper: SliderWrapper, usernames: string[]) => {
  getSelector(wrapper).vm.$emit('update:modelValue', usernames);
  await flushPromises();
};

const confirm = async (wrapper: SliderWrapper) => {
  await wrapper.findAll('button').find(button => button.text() === '确定')!.trigger('click');
  await flushPromises();
};

const createResult = (created: string[], skipped: string[] = []): IGatewayMemberBatchCreateOutput => {
  const toMembers = (usernames: string[]) => usernames.map((username, index) => ({
    id: index + 1,
    username,
    role: 'operator' as const,
  }));
  return {
    created: toMembers(created),
    skipped: toMembers(skipped),
  };
};

describe('member-management/AddMember 新增成员', () => {
  beforeEach(() => {
    vi.mocked(createGatewayMembers).mockReset();
    vi.stubGlobal('reportError', reportErrorMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('未选择人员时提示且不提交', async () => {
    const wrapper = await openSlider();

    await confirm(wrapper);
    expect(createGatewayMembers).not.toHaveBeenCalled();
    expect(Message).toHaveBeenCalledExactlyOnceWith({
      theme: 'error',
      message: '请选择人员',
    });
  });

  it('按所选角色提交去重后的人员，成功后提示、关闭侧栏并派发 done', async () => {
    vi.mocked(createGatewayMembers).mockResolvedValue(createResult(['alice', 'bob']));
    const wrapper = await openSlider();
    await selectUsers(wrapper, ['alice', 'bob', 'alice']);
    await wrapper.get('[data-test="select-administrator"]').trigger('click');

    await confirm(wrapper);
    expect(createGatewayMembers).toHaveBeenCalledExactlyOnceWith(12, [
      {
        username: 'alice',
        role: 'administrator',
      },
      {
        username: 'bob',
        role: 'administrator',
      },
    ]);
    expect(Message).toHaveBeenCalledExactlyOnceWith({
      theme: 'success',
      message: '添加成功',
    });
    expect(wrapper.emitted('update:isShow')).toEqual([[false]]);
    expect(wrapper.emitted('done')).toHaveLength(1);
  });

  it('部分成员已存在时，警告提示新增人数与被跳过的成员', async () => {
    vi.mocked(createGatewayMembers).mockResolvedValue(createResult(['alice'], ['bob', 'carol']));
    const wrapper = await openSlider();
    await selectUsers(wrapper, ['alice', 'bob', 'carol']);

    await confirm(wrapper);
    expect(Message).toHaveBeenCalledExactlyOnceWith({
      theme: 'warning',
      message: '已添加 1 名成员，以下成员已存在，已跳过并保留原角色：bob, carol',
    });
    expect(wrapper.emitted('done')).toHaveLength(1);
  });

  it('提交在途时重复点击只提交一次', async () => {
    const response = Promise.withResolvers<IGatewayMemberBatchCreateOutput>();
    vi.mocked(createGatewayMembers).mockReturnValue(response.promise);
    const wrapper = await openSlider();
    await selectUsers(wrapper, ['alice']);

    await confirm(wrapper);
    await confirm(wrapper);
    expect(createGatewayMembers).toHaveBeenCalledTimes(1);

    response.resolve(createResult(['alice']));
    await flushPromises();
    expect(wrapper.emitted('done')).toHaveLength(1);
  });

  it('提交失败时保留侧栏与已选人员，可直接重试', async () => {
    const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    vi.mocked(createGatewayMembers)
      .mockRejectedValueOnce(new RequestError(500, '服务异常'))
      .mockResolvedValueOnce(createResult(['alice']));
    const wrapper = await openSlider();
    await selectUsers(wrapper, ['alice']);

    await confirm(wrapper);
    expect(wrapper.emitted('update:isShow')).toBeUndefined();
    expect(wrapper.emitted('done')).toBeUndefined();
    expect(getSelector(wrapper).props('modelValue')).toEqual(['alice']);

    // 接口错误没有 onError 处理，由 hook 记录到 console.error（不触发全局 reportError）；重试成功后不再记录
    expect(consoleErrorSpy).toHaveBeenCalledTimes(1);
    expect(reportErrorMock).not.toHaveBeenCalled();

    await confirm(wrapper);
    expect(createGatewayMembers).toHaveBeenCalledTimes(2);
    expect(wrapper.emitted('done')).toHaveLength(1);
    expect(consoleErrorSpy).toHaveBeenCalledTimes(1);
    expect(reportErrorMock).not.toHaveBeenCalled();
  });
});
