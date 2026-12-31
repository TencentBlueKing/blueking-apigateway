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

import { type PropType, type VNode, defineComponent, h, reactive } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { Message } from 'bkui-vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import RequestError from '@/services/http/lib/request-error';
import { getGatewayDetail } from '@/services/source/gateway/gateway';
import { deleteGatewayMember, getGatewayMemberList, getMyGatewayRole } from '@/services/source/gateway/member';
import { useUserInfo } from '@/stores/useUserInfo';
import type { IPopInfoBoxProps } from '@/utils/pop-info-box';
import type { IMember } from '../types';

interface IStubColumn { cell: (createElement: typeof h, context: { row: IMember }) => VNode | string }

const { popInfoBoxMock, routerReplaceMock } = vi.hoisted(() => ({
  popInfoBoxMock: vi.fn(),
  routerReplaceMock: vi.fn(),
}));

const routeState = reactive({ params: { id: '12' } });
const currentRoute = { value: { fullPath: '/12/member' } };

vi.mock('vue-router', () => ({
  useRoute: () => routeState,
  useRouter: () => ({
    currentRoute,
    replace: routerReplaceMock,
  }),
}));

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    Message: vi.fn(),
  };
});

vi.mock('@/services/source/gateway/gateway', () => ({
  getGatewayDetail: vi.fn(),
}));

vi.mock('@/services/source/gateway/member', () => ({
  deleteGatewayMember: vi.fn(),
  getGatewayMemberList: vi.fn(),
  getMyGatewayRole: vi.fn(),
}));

vi.mock('@/utils/pop-info-box', () => ({ popInfoBox: popInfoBoxMock }));

vi.mock('@/components/base/ag-table', () => ({
  default: defineComponent({
    name: 'AgTableStub',

    props: {
      columns: {
        type: Array as PropType<IStubColumn[]>,
        default: () => [],
      },

      tableData: {
        type: Array as PropType<IMember[]>,
        default: () => [],
      },
    },

    setup(props) {
      return () => h('table', props.tableData.map(row => h(
        'tr',
        { 'data-username': row.username },
        props.columns.map(column => h('td', [column.cell(h, { row })])),
      )));
    },
  }),
}));

vi.mock('../components/AddMember.vue', () => ({
  default: {
    name: 'AddMemberStub',
    props: ['isShow'],
    emits: ['done', 'update:isShow'],
    template: '<div />',
  },
}));

vi.mock('../components/EditMember.vue', () => ({
  default: {
    name: 'EditMemberStub',
    props: ['adminCount', 'isShow', 'member'],
    emits: ['done', 'update:isShow'],
    template: '<div />',
  },
}));

vi.mock('../components/CheckPermissionModel.vue', () => ({
  default: { template: '<div />' },
}));

import MemberManagement from '../Index.vue';

enableAutoUnmount(afterEach);

const admin: IMember = {
  id: 1,
  username: 'admin',
  role: 'administrator',
};
const alice: IMember = {
  id: 2,
  username: 'alice',
  role: 'operator',
};
const bob: IMember = {
  id: 3,
  username: 'bob',
  role: 'operator',
};

const mountPage = async () => {
  const pinia = createPinia();
  setActivePinia(pinia);
  useUserInfo().info.username = admin.username;

  const wrapper = mount(MemberManagement, {
    global: {
      plugins: [pinia, i18n],
      stubs: {
        BkButton: {
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
        },
        BkInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        BkLoading: {
          props: ['loading'],
          template: '<div data-test="loading" :data-loading="String(loading)"><slot /></div>',
        },
        BkTag: { template: '<span><slot /></span>' },
      },
    },
  });
  await flushPromises();
  return wrapper;
};

type PageWrapper = Awaited<ReturnType<typeof mountPage>>;

const getUsernames = (wrapper: PageWrapper) =>
  wrapper.findAll('[data-username]').map(row => row.attributes('data-username'));

const clickRowAction = async (wrapper: PageWrapper, username: string, action: string) => {
  await wrapper.get(`[data-username="${username}"]`).findAll('button')
    .find(button => button.text() === action)!
    .trigger('click');
};

const emitDone = async (wrapper: PageWrapper, component: 'AddMemberStub' | 'EditMemberStub', member?: IMember) => {
  wrapper.findComponent({ name: component }).vm.$emit('done', member);
  await flushPromises();
};

describe('member-management 成员列表页', () => {
  beforeEach(() => {
    routeState.params.id = '12';
    popInfoBoxMock.mockReset();
    routerReplaceMock.mockReset();
    vi.mocked(deleteGatewayMember).mockReset();
    vi.mocked(getGatewayMemberList).mockReset().mockResolvedValue([admin, alice, bob]);
    vi.mocked(getMyGatewayRole).mockReset().mockResolvedValue({ role: 'administrator' });
    vi.mocked(getGatewayDetail).mockReset()
      .mockResolvedValue({ id: 12 } as Awaited<ReturnType<typeof getGatewayDetail>>);
  });

  it('加载成员并统计各角色人数，支持按角色与关键词组合筛选', async () => {
    const wrapper = await mountPage();
    expect(getGatewayMemberList).toHaveBeenCalledExactlyOnceWith(12);
    expect(getUsernames(wrapper)).toEqual(['admin', 'alice', 'bob']);
    expect(wrapper.findAll('.role-tab').map(tab => tab.text())).toEqual(['全部成员 (3)', '管理员 (1)', '运营者 (2)']);

    await wrapper.findAll('.role-tab')[2].trigger('click');
    expect(getUsernames(wrapper)).toEqual(['alice', 'bob']);

    await wrapper.get('input').setValue('ALI');
    expect(getUsernames(wrapper)).toEqual(['alice']);
  });

  it('切换网关时立即清空旧成员，旧网关的迟到响应不覆盖新列表', async () => {
    const staleMembers = Promise.withResolvers<IMember[]>();
    const wrapper = await mountPage();

    vi.mocked(getGatewayMemberList)
      .mockReturnValueOnce(staleMembers.promise)
      .mockResolvedValueOnce([bob]);
    routeState.params.id = '13';
    await flushPromises();
    expect(getGatewayMemberList).toHaveBeenLastCalledWith(13);
    expect(getUsernames(wrapper)).toEqual([]);

    routeState.params.id = '14';
    await flushPromises();
    expect(getGatewayMemberList).toHaveBeenLastCalledWith(14);
    expect(getUsernames(wrapper)).toEqual(['bob']);

    staleMembers.resolve([admin, alice]);
    await flushPromises();
    expect(getUsernames(wrapper)).toEqual(['bob']);
  });

  it('新增成员后重新校验当前角色，并刷新成员列表与网关详情', async () => {
    const wrapper = await mountPage();
    vi.mocked(getGatewayMemberList).mockResolvedValueOnce([admin]);

    await emitDone(wrapper, 'AddMemberStub');
    expect(getMyGatewayRole).toHaveBeenCalledExactlyOnceWith(12);
    expect(getGatewayMemberList).toHaveBeenCalledTimes(2);
    expect(getGatewayDetail).toHaveBeenCalledExactlyOnceWith(12);
    expect(getUsernames(wrapper)).toEqual(['admin']);
    expect(routerReplaceMock).not.toHaveBeenCalled();
  });

  it('刷新列表失败时清空可能过期的成员，但不离开当前页', async () => {
    const wrapper = await mountPage();
    vi.mocked(getGatewayMemberList).mockRejectedValueOnce(new RequestError(500, '服务异常'));

    await emitDone(wrapper, 'AddMemberStub');
    expect(getUsernames(wrapper)).toEqual([]);
    expect(wrapper.get('[data-test="loading"]').attributes('data-loading')).toBe('false');
    expect(routerReplaceMock).not.toHaveBeenCalled();
  });

  it('变更自己的角色后回到首页，不再请求已无权访问的成员接口', async () => {
    const wrapper = await mountPage();

    await emitDone(wrapper, 'EditMemberStub', {
      ...admin,
      role: 'operator',
    });
    expect(routerReplaceMock).toHaveBeenCalledExactlyOnceWith({ name: 'Home' });
    expect(getMyGatewayRole).not.toHaveBeenCalled();
    expect(getGatewayMemberList).toHaveBeenCalledTimes(1);
  });

  it('重新校验发现已不是管理员时跳转无权限页，角色查询失败时跳转可重试的错误页', async () => {
    const wrapper = await mountPage();

    vi.mocked(getMyGatewayRole).mockResolvedValueOnce({ role: 'operator' });
    await emitDone(wrapper, 'EditMemberStub', alice);
    expect(routerReplaceMock).toHaveBeenLastCalledWith({
      name: 'GatewayNotFound',
      params: { id: 12 },
    });

    vi.mocked(getMyGatewayRole).mockRejectedValueOnce(new RequestError(500, '服务异常'));
    await emitDone(wrapper, 'EditMemberStub', alice);
    expect(routerReplaceMock).toHaveBeenLastCalledWith(expect.objectContaining({
      name: 'GatewayLoadError',
      query: { retry: '/12/member' },
    }));
    expect(getGatewayMemberList).toHaveBeenCalledTimes(1);
  });

  it('仅剩一名管理员时禁止删除该管理员', async () => {
    const wrapper = await mountPage();

    await clickRowAction(wrapper, 'admin', '删除成员');
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(Message).toHaveBeenCalledExactlyOnceWith({
      theme: 'error',
      message: '至少保留一名管理员',
    });
  });

  it('删除失败时保留确认框且不刷新，重试成功后提示并刷新列表', async () => {
    const wrapper = await mountPage();
    await clickRowAction(wrapper, 'alice', '删除成员');
    const { beforeClose } = popInfoBoxMock.mock.calls[0][0] as Required<IPopInfoBoxProps>;

    vi.mocked(deleteGatewayMember).mockRejectedValueOnce(new RequestError(500, '服务异常'));
    expect(await beforeClose('confirm')).toBe(false);
    expect(Message).not.toHaveBeenCalled();
    expect(getGatewayMemberList).toHaveBeenCalledTimes(1);

    vi.mocked(deleteGatewayMember).mockResolvedValueOnce(undefined);
    vi.mocked(getGatewayMemberList).mockResolvedValueOnce([admin, bob]);
    expect(await beforeClose('confirm')).toBe(true);
    await flushPromises();
    expect(deleteGatewayMember).toHaveBeenLastCalledWith(12, 2);
    expect(Message).toHaveBeenCalledExactlyOnceWith({
      theme: 'success',
      message: '删除成功',
    });
    expect(getUsernames(wrapper)).toEqual(['admin', 'bob']);
  });
});
