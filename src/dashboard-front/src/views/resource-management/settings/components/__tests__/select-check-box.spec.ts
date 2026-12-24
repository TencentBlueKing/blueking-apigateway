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

/* eslint-disable vue/one-component-per-file -- Unit tests use inline stub components. */
import { defineComponent, h, ref } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const {
  createLabelMock,
  deleteLabelMock,
  messageMock,
  updateLabelMock,
  updateResourceLabelsMock,
} = vi.hoisted(() => ({
  createLabelMock: vi.fn(),
  deleteLabelMock: vi.fn(),
  messageMock: vi.fn(),
  updateLabelMock: vi.fn(),
  updateResourceLabelsMock: vi.fn(),
}));

vi.mock('bkui-vue', () => ({
  Message: messageMock,
}));

vi.mock('@vueuse/router', () => ({
  useRouteParams: () => ref(10),
}));

vi.mock('@/services/source/gateway/label', () => ({
  createLabel: createLabelMock,
  deleteLabel: deleteLabelMock,
  updateLabel: updateLabelMock,
}));

vi.mock('@/services/source/gateway/resource', () => ({
  updateResourceLabels: updateResourceLabelsMock,
}));

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

import SelectCheckBox from '../SelectCheckBox.vue';

const BkSelectStub = defineComponent({
  name: 'BkSelect',

  props: {
    modelValue: {
      type: Array,
      default: () => [],
    },
  },

  setup(props, { slots }) {
    return () => h('div', {
      'data-test': 'bk-select',
      'data-selected': JSON.stringify(props.modelValue),
    }, [
      slots.default?.(),
      slots.extension?.(),
    ]);
  },
});

const BkInputStub = defineComponent({
  name: 'BkInput',

  props: {
    modelValue: {
      type: String,
      default: '',
    },
  },

  emits: ['update:modelValue', 'enter', 'keydown'],

  setup(props, { emit }) {
    return () => h('input', {
      'data-test': 'add-label-input',
      'value': props.modelValue,
      'onInput': (e: Event) => emit('update:modelValue', (e.target as HTMLInputElement).value),
      'onKeydown': (e: KeyboardEvent) => {
        const val = (e.target as HTMLInputElement).value;
        if (e.code === 'Enter') {
          emit('enter', val, e);
        }
        else {
          emit('keydown', val, e);
        }
      },
    });
  },
});

const mountSelectCheckBox = (props: Record<string, unknown> = {}) => mount(SelectCheckBox, {
  props: {
    isAdd: true,
    labelsData: [
      {
        id: 1,
        name: 'label',
      },
      {
        id: 2,
        name: 'demo',
      },
    ],
    ...props,
  },
  global: {
    directives: {
      'bk-tooltips': {},
    },
    stubs: {
      AgIcon: true,
      BkInput: BkInputStub,
      BkOption: { template: '<div><slot /></div>' },
      BkPopConfirm: { template: '<div><slot /></div>' },
      BkSelect: BkSelectStub,
    },
  },
});

describe('views/resource-management/settings/components/SelectCheckBox', () => {
  beforeEach(() => {
    createLabelMock.mockReset();
    deleteLabelMock.mockReset();
    messageMock.mockReset();
    updateLabelMock.mockReset();
    updateResourceLabelsMock.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('延迟挂载时通过 modelValue 立即回显已有标签，且支持外部清空同步', async () => {
    const wrapper = mountSelectCheckBox({
      modelValue: [1, 2],
    });

    expect(wrapper.get('[data-test="bk-select"]').attributes('data-selected')).toBe('[1,2]');

    await wrapper.setProps({ modelValue: [] });
    expect(wrapper.get('[data-test="bk-select"]').attributes('data-selected')).toBe('[]');
  });

  it('内联编辑仅传 curSelectLabelIds 时应回显选中标签，未修改失焦不清空，修改后才提交', async () => {
    vi.useFakeTimers();
    updateResourceLabelsMock.mockResolvedValue(undefined);

    const wrapper = mountSelectCheckBox({
      isAdd: false,
      resourceId: 42,
      curSelectLabelIds: [1, 2],
    });

    const selectComp = wrapper.findComponent(BkSelectStub);
    expect(wrapper.get('[data-test="bk-select"]').attributes('data-selected')).toBe('[1,2]');

    // 未修改直接收起下拉：不应触发更新接口，仅触发 close 回调
    selectComp.vm.$emit('toggle', false);
    vi.advanceTimersByTime(500);
    await flushPromises();

    expect(updateResourceLabelsMock).not.toHaveBeenCalled();
    expect(wrapper.emitted('close')).toHaveLength(1);
    expect(wrapper.emitted('close')?.[0]?.[0]).toEqual([
      {
        id: 1,
        name: 'label',
        isEdited: false,
      },
      {
        id: 2,
        name: 'demo',
        isEdited: false,
      },
    ]);

    // 外部更新 curSelectLabelIds 时同步选中态与基线，未改动关闭仍不提交
    await wrapper.setProps({ curSelectLabelIds: [2] });
    expect(wrapper.get('[data-test="bk-select"]').attributes('data-selected')).toBe('[2]');
    selectComp.vm.$emit('toggle', false);
    vi.advanceTimersByTime(500);
    await flushPromises();
    expect(updateResourceLabelsMock).not.toHaveBeenCalled();

    // 用户实际变更选中标签后收起下拉：提交变更并触发 updated
    selectComp.vm.$emit('update:modelValue', [1]);
    await flushPromises();
    selectComp.vm.$emit('toggle', false);
    vi.advanceTimersByTime(500);
    await flushPromises();

    expect(updateResourceLabelsMock).toHaveBeenCalledWith(10, 42, { label_ids: [1] });
    expect(wrapper.emitted('updated')).toHaveLength(1);
  });

  it('回车事件优先使用事件值新建标签（兼容 BkInput enter 先于 update:modelValue 的时序），并兼容小键盘 NumpadEnter', async () => {
    createLabelMock.mockResolvedValueOnce({ id: 99 }).mockResolvedValueOnce({ id: 100 });

    const wrapper = mountSelectCheckBox({
      modelValue: [1],
    });

    // 打开新建标签输入框
    await wrapper.find('.custom-extension .cursor-pointer > div').trigger('click');
    const inputComp = wrapper.findComponent(BkInputStub);
    expect(inputComp.exists()).toBe(true);

    // 模拟 IME 合成中按 Enter：应忽略不触发创建
    inputComp.vm.$emit('enter', 'aaa', { isComposing: true } as KeyboardEvent);
    await flushPromises();
    expect(createLabelMock).not.toHaveBeenCalled();

    // 模拟 BkInput 在 update:modelValue 前先触发 enter（此时 optionName 仍为空字符串）
    inputComp.vm.$emit('enter', 'aaa', {
      code: 'Enter',
      isComposing: false,
    } as KeyboardEvent);
    await flushPromises();

    expect(createLabelMock).toHaveBeenCalledWith(10, { name: 'aaa' });
    expect(wrapper.emitted('added')).toEqual([[99]]);
    expect(wrapper.get('[data-test="bk-select"]').attributes('data-selected')).toBe('[1,99]');

    // 重新打开输入框并模拟小键盘 NumpadEnter
    await wrapper.find('.custom-extension .cursor-pointer > div').trigger('click');
    const inputComp2 = wrapper.findComponent(BkInputStub);
    const preventDefault = vi.fn();
    inputComp2.vm.$emit('keydown', 'bbb', {
      code: 'NumpadEnter',
      isComposing: false,
      preventDefault,
    } as unknown as KeyboardEvent);
    await flushPromises();

    expect(preventDefault).toHaveBeenCalledOnce();
    expect(createLabelMock).toHaveBeenLastCalledWith(10, { name: 'bbb' });
    expect(wrapper.emitted('added')).toEqual([[99], [100]]);
  });

  it('新建完成退出编辑态后卸载回写 update:modelValue 不应污染下次新建输入，且新建失败时保留已输入文本', async () => {
    createLabelMock
      .mockResolvedValueOnce({ id: 101 })
      .mockRejectedValueOnce(new Error('duplicate'));

    const wrapper = mountSelectCheckBox({
      modelValue: [1],
    });

    // 1. 打开输入框并输入 bbb，模拟新建成功后旧输入框卸载前同步回写 update:modelValue('bbb')
    await wrapper.find('.custom-extension .cursor-pointer > div').trigger('click');
    const inputComp1 = wrapper.findComponent(BkInputStub);
    inputComp1.vm.$emit('update:modelValue', 'bbb');
    await flushPromises();
    expect(inputComp1.props('modelValue')).toBe('bbb');

    inputComp1.vm.$emit('keydown', 'bbb', {
      code: 'NumpadEnter',
      isComposing: false,
      preventDefault: vi.fn(),
    } as unknown as KeyboardEvent);
    await flushPromises();

    // 模拟卸载聚焦输入框时原生 change 触发的迟到 update:modelValue 回写
    inputComp1.vm.$emit('update:modelValue', 'bbb');
    await flushPromises();

    // 再次点击“新建标签”时输入框应为空
    await wrapper.find('.custom-extension .cursor-pointer > div').trigger('click');
    const inputComp2 = wrapper.findComponent(BkInputStub);
    expect(inputComp2.props('modelValue')).toBe('');

    // 2. 新建失败时保持编辑态与已输入内容，方便用户修改重试
    inputComp2.vm.$emit('update:modelValue', 'dup');
    await flushPromises();
    inputComp2.vm.$emit('enter', 'dup', {
      code: 'Enter',
      isComposing: false,
    } as KeyboardEvent);
    await flushPromises();

    const stillOpenInput = wrapper.findComponent(BkInputStub);
    expect(stillOpenInput.exists()).toBe(true);
    expect(stillOpenInput.props('modelValue')).toBe('dup');

    // 3. 关闭下拉面板后若卸载触发回写，再次打开仍应为空
    const selectComp = wrapper.findComponent(BkSelectStub);
    selectComp.vm.$emit('toggle', false);
    stillOpenInput.vm.$emit('update:modelValue', 'dup');
    await flushPromises();

    await wrapper.find('.custom-extension .cursor-pointer > div').trigger('click');
    expect(wrapper.findComponent(BkInputStub).props('modelValue')).toBe('');
  });

  it('内联编辑模式下资源关联请求未完成前禁用新建入口，完成后恢复并可继续新建；关联失败不污染选中态且仍通知刷新标签列表', async () => {
    let resolveFirstUpdate!: () => void;
    const firstUpdateDeferred = new Promise<void>((resolve) => {
      resolveFirstUpdate = resolve;
    });

    createLabelMock
      .mockResolvedValueOnce({ id: 201 })
      .mockResolvedValueOnce({ id: 202 })
      .mockResolvedValueOnce({ id: 203 });
    updateResourceLabelsMock
      .mockReturnValueOnce(firstUpdateDeferred)
      .mockResolvedValueOnce(undefined)
      .mockRejectedValueOnce(new Error('bind failed'));

    const wrapper = mountSelectCheckBox({
      isAdd: false,
      resourceId: 42,
      curSelectLabelIds: [1],
    });

    // 1. 新建第一个标签：createLabel 返回后立即退出编辑态，但 updateResourceLabels 仍在等待
    await wrapper.find('.custom-extension [aria-disabled]').trigger('click');
    const firstInput = wrapper.findComponent(BkInputStub);
    firstInput.vm.$emit('enter', 'first-tag', {
      code: 'Enter',
      isComposing: false,
    } as KeyboardEvent);
    await flushPromises();

    expect(createLabelMock).toHaveBeenCalledTimes(1);
    expect(updateResourceLabelsMock).toHaveBeenCalledWith(10, 42, { label_ids: [1, 201] });
    expect(wrapper.findComponent(BkInputStub).exists()).toBe(false);
    // 提交锁释放前，“新建标签”入口处于禁用等待态，点击不会打开下一轮输入框
    const pendingTrigger = wrapper.get('.custom-extension [aria-disabled]');
    expect(pendingTrigger.attributes('aria-disabled')).toBe('true');
    await pendingTrigger.trigger('click');
    expect(wrapper.findComponent(BkInputStub).exists()).toBe(false);

    // 2. 放行资源关联请求后，选中态更新、触发 added、入口恢复可点且第二轮新建正常成功
    resolveFirstUpdate();
    await flushPromises();

    expect(wrapper.get('[data-test="bk-select"]').attributes('data-selected')).toBe('[1,201]');
    expect(wrapper.emitted('added')).toEqual([[201]]);
    expect(wrapper.get('.custom-extension [aria-disabled]').attributes('aria-disabled')).toBe('false');

    await wrapper.get('.custom-extension [aria-disabled]').trigger('click');
    const secondInput = wrapper.findComponent(BkInputStub);
    expect(secondInput.exists()).toBe(true);
    expect(secondInput.props('modelValue')).toBe('');

    secondInput.vm.$emit('enter', 'second-tag', {
      code: 'Enter',
      isComposing: false,
    } as KeyboardEvent);
    await flushPromises();

    expect(createLabelMock).toHaveBeenCalledTimes(2);
    expect(createLabelMock).toHaveBeenLastCalledWith(10, { name: 'second-tag' });
    expect(updateResourceLabelsMock).toHaveBeenLastCalledWith(10, 42, { label_ids: [1, 201, 202] });
    expect(wrapper.get('[data-test="bk-select"]').attributes('data-selected')).toBe('[1,201,202]');
    expect(wrapper.emitted('added')).toEqual([[201], [202]]);

    // 3. 第三次新建时 createLabel 成功但 updateResourceLabels 失败：输入框已关闭、不写入本地选中态，但仍触发 added 刷新列表且释放提交锁
    await wrapper.get('.custom-extension [aria-disabled]').trigger('click');
    const thirdInput = wrapper.findComponent(BkInputStub);
    thirdInput.vm.$emit('enter', 'third-tag', {
      code: 'Enter',
      isComposing: false,
    } as KeyboardEvent);
    await flushPromises();

    expect(createLabelMock).toHaveBeenCalledTimes(3);
    expect(wrapper.findComponent(BkInputStub).exists()).toBe(false);
    expect(wrapper.get('[data-test="bk-select"]').attributes('data-selected')).toBe('[1,201,202]');
    expect(wrapper.emitted('added')).toEqual([[201], [202], [203]]);
    expect(wrapper.get('.custom-extension [aria-disabled]').attributes('aria-disabled')).toBe('false');
  });
});
