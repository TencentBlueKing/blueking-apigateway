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

import { defineComponent, h } from 'vue';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import { savePresetHeaders } from '@/views/online-debugging/preset-headers';
import PayloadHeaders from '../PayloadHeaders.vue';

const { messageMock, validateFormMock } = vi.hoisted(() => ({
  messageMock: vi.fn(),
  validateFormMock: vi.fn(),
}));

vi.mock('bkui-vue', () => ({
  Message: messageMock,
  Table: {
    name: 'BkTableStub',
    template: '<div />',
  },
}));

enableAutoUnmount(afterEach);

const EditTableStub = defineComponent({
  name: 'EditTableStub',
  emits: ['change'],

  setup(_props, { emit }) {
    return () => h('button', {
      'data-test': 'emit-headers',
      'onClick': () => emit('change', [{
        id: 1,
        name: 'Authorization',
        value: 'Bearer super-secret-token',
        instructions: '',
        isEdit: false,
      }]),
    });
  },
});

const mountPayloadHeaders = () => mount(PayloadHeaders, {
  global: {
    plugins: [i18n],
    stubs: {
      AgIcon: {
        props: ['name'],
        emits: ['click'],
        template: '<button :data-icon="name" @click="$emit(\'click\', $event)" />',
      },
      EditTable: EditTableStub,
      BkCollapse: { template: '<div><slot /></div>' },
      BkCollapsePanel: { template: '<div><slot name="header" /><slot name="content" /></div>' },
      BkSelect: { template: '<div data-test="preset-select"><slot /></div>' },
      BkOption: {
        props: ['id', 'name'],
        template: '<div data-test="preset-option" :data-id="id" :data-name="name"><slot /></div>',
      },
      BkPopConfirm: {
        emits: ['confirm'],
        template: '<div data-test="popconfirm"><slot /><button data-test="confirm-delete" @click="$emit(\'confirm\')" /></div>',
      },
      BkButton: {
        emits: ['click'],
        template: '<button type="button" @click="$emit(\'click\', $event)"><slot /></button>',
      },
      BkDialog: {
        props: ['isShow'],
        template: '<div data-test="save-dialog" :data-open="String(isShow)"><slot /><slot name="footer" /></div>',
      },
      BkForm: {
        template: '<form><slot /></form>',
        methods: {
          validate: () => validateFormMock(),
        },
      },
      BkFormItem: { template: '<div><slot /></div>' },
      BkInput: {
        props: ['modelValue', 'value'],
        emits: ['update:modelValue', 'change', 'enter'],
        template: '<input :value="modelValue ?? value" @input="$emit(\'update:modelValue\', $event.target.value)" @change="$emit(\'change\', $event.target.value, $event)" @keydown.enter="$emit(\'enter\')" />',
      },
    },
  },
});

const getOptionNames = (wrapper: ReturnType<typeof mountPayloadHeaders>) =>
  wrapper.findAll('[data-test="preset-option"]').map(el => el.attributes('data-name'));

describe('PayloadHeaders 预设请求头持久化错误处理', () => {
  beforeEach(() => {
    localStorage.clear();
    messageMock.mockReset();
    validateFormMock.mockReset();
    validateFormMock.mockResolvedValue(true);
    savePresetHeaders([{
      id: 'preset-1',
      name: '初始预设',
      list: [{
        id: 1,
        name: 'Content-Type',
        value: 'application/json',
        instructions: '',
        isEdit: false,
      }],
    }]);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    vi.useRealTimers();
  });

  it('保存预设表单校验不通过时静默返回，不输出 console.warn/error', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const setItemSpy = vi.spyOn(localStorage, 'setItem');
    validateFormMock.mockRejectedValueOnce(new Error('请输入名称'));

    const wrapper = mountPayloadHeaders();
    await wrapper.get('[data-test="emit-headers"]').trigger('click');
    await wrapper.findAll('button').find(btn => btn.text().trim() === '保存为预设')!.trigger('click');
    await wrapper.findAll('button').find(btn => btn.text().trim() === '确定')!.trigger('click');
    await flushPromises();

    expect(setItemSpy).not.toHaveBeenCalled();
    expect(warnSpy).not.toHaveBeenCalled();
    expect(errorSpy).not.toHaveBeenCalled();
    expect(getOptionNames(wrapper)).toEqual(['初始预设']);
  });

  it('保存预设写入 localStorage 失败时不改写内存列表，并记录不含请求头内容的 console.warn', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const quotaError = new DOMException('quota exceeded', 'QuotaExceededError');
    vi.spyOn(localStorage, 'setItem').mockImplementationOnce(() => {
      throw quotaError;
    });

    const wrapper = mountPayloadHeaders();
    await wrapper.get('[data-test="emit-headers"]').trigger('click');
    await wrapper.findAll('button').find(btn => btn.text().trim() === '保存为预设')!.trigger('click');
    await wrapper.get('[data-test="save-dialog"] input').setValue('新预设');
    await wrapper.findAll('button').find(btn => btn.text().trim() === '确定')!.trigger('click');
    await flushPromises();

    expect(getOptionNames(wrapper)).toEqual(['初始预设']);
    expect(wrapper.get('[data-test="save-dialog"]').attributes('data-open')).toBe('true');
    expect(messageMock).not.toHaveBeenCalled();
    expect(warnSpy).toHaveBeenCalledTimes(1);
    expect(warnSpy.mock.calls[0][0]).toContain('[online-debugging]');
    expect(JSON.stringify(warnSpy.mock.calls[0])).not.toContain('super-secret-token');
  });

  it('删除预设写入 localStorage 失败时保留原预设并输出 console.warn', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    vi.spyOn(localStorage, 'setItem').mockImplementationOnce(() => {
      throw new DOMException('storage disabled', 'SecurityError');
    });

    const wrapper = mountPayloadHeaders();
    await wrapper.get('.select-option-row').trigger('mouseenter');
    await wrapper.get('[data-test="confirm-delete"]').trigger('click');
    await flushPromises();

    expect(getOptionNames(wrapper)).toEqual(['初始预设']);
    expect(messageMock).not.toHaveBeenCalled();
    expect(warnSpy).toHaveBeenCalledTimes(1);
    expect(warnSpy.mock.calls[0][0]).toContain('[online-debugging]');
  });

  it('修改预设名称写入 localStorage 失败时恢复原名称并输出 console.warn', async () => {
    vi.useFakeTimers();
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    vi.spyOn(localStorage, 'setItem').mockImplementationOnce(() => {
      throw new DOMException('quota exceeded', 'QuotaExceededError');
    });

    const wrapper = mountPayloadHeaders();
    await wrapper.get('.select-option-row').trigger('mouseenter');
    await wrapper.get('[data-icon="edit-line"]').trigger('click');

    const editInput = wrapper.get('[data-test="preset-option"] input');
    await editInput.setValue('修改后名称');
    await editInput.trigger('change');
    await vi.advanceTimersByTimeAsync(100);
    await flushPromises();

    expect(getOptionNames(wrapper)).toEqual(['初始预设']);
    expect(messageMock).not.toHaveBeenCalled();
    expect(warnSpy).toHaveBeenCalledTimes(1);
    expect(warnSpy.mock.calls[0][0]).toContain('[online-debugging]');
  });
});
