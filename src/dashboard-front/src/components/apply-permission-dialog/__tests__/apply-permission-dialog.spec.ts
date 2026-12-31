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

import { type VNode, defineComponent, h } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { InfoBox } from 'bkui-vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import RequestError from '@/services/http/lib/request-error';
import { getUserApplicationList } from '@/services/source/me/application';
import type { IUserApplicationOutput } from '@/services/types/me/application';
import { openExternalLink } from '@/utils/safe-open';
import ApplyPermissionDialog from '../Index.vue';

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    InfoBox: vi.fn(),
  };
});

vi.mock('@/services/source/me/application', () => ({
  getUserApplicationList: vi.fn(),
}));

vi.mock('@/utils/safe-open', () => ({
  openExternalLink: vi.fn(),
}));

enableAutoUnmount(afterEach);

const createApp = (code: string, name = code): IUserApplicationOutput => ({
  bk_app_code: code,
  name,
  logo_url: '',
});

const submitPermission = vi.fn<(bkAppCode: string) => Promise<string>>();
const validateForm = vi.fn<() => Promise<void>>();

const mountDialog = async (isShow = true) => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const wrapper = mount(ApplyPermissionDialog, {
    props: {
      isShow,
      submitPermission,
      getSuccessMessage: (appName: string) => `${appName} 的申请已提交`,
    },
    global: {
      plugins: [pinia, i18n],
      directives: { 'bk-tooltips': {} },
      stubs: {
        AgIcon: {
          props: ['name'],
          emits: ['click'],
          template: '<i :data-icon="name" @click="$emit(\'click\', $event)" />',
        },
        BkButton: {
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
        },
        BkDialog: { template: '<div><slot /><slot name="footer" /></div>' },
        BkForm: {
          template: '<div><slot /></div>',
          methods: { validate: validateForm },
        },
        BkFormItem: { template: '<div><slot name="label" /><slot /></div>' },
        BkOption: {
          props: ['id', 'name'],
          template: '<span data-test="option">{{ name }}</span>',
        },
        BkSelect: {
          name: 'BkSelectStub',
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<div><slot /></div>',
        },
      },
    },
  });
  await flushPromises();
  return wrapper;
};

type DialogWrapper = Awaited<ReturnType<typeof mountDialog>>;

const getOptions = (wrapper: DialogWrapper) => wrapper.findAll('[data-test="option"]').map(item => item.text());
const getSelect = (wrapper: DialogWrapper) => wrapper.findComponent({ name: 'BkSelectStub' });

const selectApp = async (wrapper: DialogWrapper, code: string) => {
  getSelect(wrapper).vm.$emit('update:modelValue', code);
  await flushPromises();
};

const refreshApps = async (wrapper: DialogWrapper) => {
  await wrapper.get('[data-icon="refresh-line"]').trigger('click');
  await flushPromises();
};

const confirm = async (wrapper: DialogWrapper) => {
  await wrapper.findAll('button').find(button => button.text() === '确定')!.trigger('click');
  await flushPromises();
};

describe('components/apply-permission-dialog', () => {
  beforeEach(() => {
    vi.mocked(getUserApplicationList).mockReset().mockResolvedValue([createApp('demo-app', 'Demo App')]);
    submitPermission.mockReset().mockResolvedValue('');
    validateForm.mockReset().mockResolvedValue(undefined);
  });

  it('打开弹窗时才拉取应用列表，并按 bk_app_code 去重', async () => {
    vi.mocked(getUserApplicationList).mockResolvedValue([
      createApp('app-1', '应用一'),
      createApp('app-1', '应用一副本'),
      createApp('app-2', '应用二'),
    ]);
    const wrapper = await mountDialog(false);
    expect(getUserApplicationList).not.toHaveBeenCalled();

    await wrapper.setProps({ isShow: true });
    await flushPromises();
    expect(getUserApplicationList).toHaveBeenCalledTimes(1);
    expect(getOptions(wrapper)).toEqual(['应用一 (app-1)', '应用二 (app-2)']);
  });

  it('手动刷新可拉取新建的应用，刷新期间重复点击不重复请求，失败时清空选项', async () => {
    const refreshed = Promise.withResolvers<IUserApplicationOutput[]>();
    const wrapper = await mountDialog();

    vi.mocked(getUserApplicationList).mockReturnValueOnce(refreshed.promise);
    await refreshApps(wrapper);
    await refreshApps(wrapper);
    expect(getUserApplicationList).toHaveBeenCalledTimes(2);

    refreshed.resolve([createApp('demo-app'), createApp('new-app')]);
    await flushPromises();
    expect(getOptions(wrapper)).toEqual(['demo-app (demo-app)', 'new-app (new-app)']);

    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    vi.mocked(getUserApplicationList).mockRejectedValueOnce(new RequestError(500, '服务异常'));
    await refreshApps(wrapper);
    expect(getOptions(wrapper)).toEqual([]);
    expect(errorSpy).not.toHaveBeenCalled();
  });

  it('提交成功后关闭弹窗，提示所选应用并可查看审批进度', async () => {
    submitPermission.mockResolvedValue('https://itsm.example.com/ticket/1');
    const wrapper = await mountDialog();
    await selectApp(wrapper, 'demo-app');

    await confirm(wrapper);
    expect(submitPermission).toHaveBeenCalledExactlyOnceWith('demo-app');
    expect(wrapper.emitted('update:isShow')).toEqual([[false]]);
    expect(InfoBox).toHaveBeenCalledTimes(1);

    const { title, content } = vi.mocked(InfoBox).mock.calls[0][0] as unknown as {
      title: string
      content: () => VNode
    };
    expect(title).toBe('权限申请已提交');
    const contentWrapper = mount(defineComponent({ render: () => h(content()) }));
    expect(contentWrapper.text()).toContain('Demo App 的申请已提交');
    await contentWrapper.get('.cursor-pointer').trigger('click');
    expect(openExternalLink).toHaveBeenCalledWith('https://itsm.example.com/ticket/1', '_blank');
  });

  it('未选择应用时禁用确定按钮，表单校验不通过时不提交', async () => {
    validateForm.mockRejectedValue(new Error('校验未通过'));
    const wrapper = await mountDialog();
    const confirmButton = wrapper.findAll('button').find(button => button.text() === '确定')!;
    expect(confirmButton.attributes('disabled')).toBeDefined();

    await selectApp(wrapper, 'demo-app');
    expect(confirmButton.attributes('disabled')).toBeUndefined();
    await confirm(wrapper);
    expect(validateForm).toHaveBeenCalledTimes(1);
    expect(submitPermission).not.toHaveBeenCalled();
  });

  it('提交在途时重复点击只提交一次', async () => {
    const ticket = Promise.withResolvers<string>();
    submitPermission.mockReturnValue(ticket.promise);
    const wrapper = await mountDialog();
    await selectApp(wrapper, 'demo-app');

    await confirm(wrapper);
    await confirm(wrapper);
    expect(submitPermission).toHaveBeenCalledTimes(1);

    ticket.resolve('');
    await flushPromises();
    expect(InfoBox).toHaveBeenCalledTimes(1);
  });

  it('提交失败时保留弹窗与所选应用，可直接重试', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    submitPermission.mockRejectedValueOnce(new RequestError(500, '服务异常'));
    const wrapper = await mountDialog();
    await selectApp(wrapper, 'demo-app');

    await confirm(wrapper);
    expect(wrapper.emitted('update:isShow')).toBeUndefined();
    expect(getSelect(wrapper).props('modelValue')).toBe('demo-app');
    expect(InfoBox).not.toHaveBeenCalled();
    expect(errorSpy).toHaveBeenCalledTimes(1);

    await confirm(wrapper);
    expect(submitPermission).toHaveBeenCalledTimes(2);
    expect(InfoBox).toHaveBeenCalledTimes(1);
  });
});
