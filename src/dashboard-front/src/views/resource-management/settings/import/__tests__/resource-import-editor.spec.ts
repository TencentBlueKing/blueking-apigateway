/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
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
import BkUpload from 'bkui-vue/lib/upload';
import type { IImportDocConfig } from '../types';

const {
  messageMock,
  setValueMock,
} = vi.hoisted(() => ({
  messageMock: vi.fn(),
  setValueMock: vi.fn(),
}));

vi.mock('vue-i18n', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-i18n')>();
  return {
    ...actual,
    useI18n: () => ({ t: (key: string) => key }),
  };
});

vi.mock('bkui-vue', async () => ({
  Message: messageMock,
  Upload: (await import('bkui-vue/lib/upload')).default,
}));

vi.mock('@/components/base/ag-code-editor/Index.vue', () => ({
  default: defineComponent({
    name: 'AgCodeEditorStub',

    props: {
      modelValue: {
        type: String,
        default: '',
      },
    },

    setup(_props, { expose }) {
      expose({
        setValue: setValueMock,
        setTheme: vi.fn(),
        updateOptions: vi.fn(),
        setLineDecorations: vi.fn(),
        setMarkers: vi.fn(),
        getValue: () => '',
        getVersionId: () => 1,
        getPositionAt: () => null,
        setCursorPos: vi.fn(),
        showFindPanel: vi.fn(),
        closeFindPanel: vi.fn(),
        switchFontSize: vi.fn(),
      });
      return () => h('div', { class: 'ag-code-editor-stub' });
    },
  }),
}));

vi.mock('../../components/TmplExampleSideslider.vue', () => ({
  default: {
    name: 'TmplExampleSidesliderStub',
    template: '<div />',
  },
}));

import ResourceImportEditor from '../components/ResourceImportEditor.vue';

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return {
    promise,
    resolve,
    reject,
  };
};

const selectFileInUpload = async (wrapper: ReturnType<typeof mount>, file: File) => {
  const input = wrapper.find('input[type="file"]');
  Object.defineProperty(input.element, 'files', {
    configurable: true,
    value: [file],
  });
  await input.trigger('change');
  await flushPromises();
  await nextTick();
};

const mountEditor = (initialText = 'swagger: "2.0"\ninfo:\n  title: existing') => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const editorText = ref(initialText);
  const docConfig = ref<IImportDocConfig>({
    showDoc: true,
    language: 'zh',
  });

  const wrapper = mount(ResourceImportEditor, {
    props: {
      'modelValue': editorText.value,
      'onUpdate:modelValue': (value: string) => {
        editorText.value = value;
        wrapper.setProps({ modelValue: value });
      },
      'docConfig': docConfig.value,
      'onUpdate:docConfig': (value: IImportDocConfig) => {
        docConfig.value = value;
        wrapper.setProps({ docConfig: value });
      },
      'isCodeValid': false,
      'isDataLoading': false,
    },
    global: {
      plugins: [pinia],
      components: {
        BkUpload,
      },
      directives: {
        'bk-tooltips': {},
      },
      stubs: {
        AgIcon: { template: '<i />' },
        BkLink: { template: '<a><slot /></a>' },
        BkForm: { template: '<form><slot /></form>' },
        BkFormItem: { template: '<div><slot /></div>' },
        BkCheckbox: { template: '<input type="checkbox" />' },
        BkRadioGroup: { template: '<div><slot /></div>' },
        BkRadio: { template: '<label><slot /></label>' },
        BkButton: {
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
        },
        BkResizeLayout: {
          template: '<div><slot name="main" /><slot name="aside" /></div>',
        },
      },
    },
  });

  return {
    wrapper,
    editorText,
  };
};

describe('views/resource-management/settings/import/components/ResourceImportEditor 文件上传与读取', () => {
  beforeEach(() => {
    messageMock.mockReset();
    setValueMock.mockReset();
  });

  it('文件选择器配置统一的 accept 列表且仅允许单选', () => {
    const { wrapper } = mountEditor();
    const input = wrapper.find('input[type="file"]');

    expect(input.attributes('accept')).toBe('.json,.yaml,.yml');
    expect(input.attributes('multiple')).toBeUndefined();

    wrapper.unmount();
  });

  it('扩展名不合法（含伪后缀）时给出统一错误提示，不读取文件也不覆盖已有编辑内容', async () => {
    const existingText = 'openapi: 3.0.0\ninfo:\n  title: keep-me';
    const { wrapper, editorText } = mountEditor(existingText);

    const invalidFile = new File(['bad'], 'openapi.json.txt', { type: 'text/plain' });
    const textSpy = vi.spyOn(invalidFile, 'text');

    await selectFileInUpload(wrapper, invalidFile);

    expect(textSpy).not.toHaveBeenCalled();
    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(messageMock).toHaveBeenCalledWith({
      theme: 'error',
      message: '仅支持 .json、.yaml、.yml 格式的文件',
    });
    expect(editorText.value).toBe(existingText);
    expect(setValueMock).not.toHaveBeenCalled();
    expect(wrapper.emitted('validate')).toBeUndefined();

    wrapper.unmount();
  });

  it('文本文件读取失败时给出明确提示并保留已有内容，重新选择文件后可继续导入并校验', async () => {
    const existingText = 'openapi: 3.0.0\ninfo:\n  title: keep-me';
    const { wrapper, editorText } = mountEditor(existingText);

    const unreadableFile = new File(['broken'], 'spec.yaml', { type: 'text/yaml' });
    vi.spyOn(unreadableFile, 'text').mockRejectedValue(new DOMException('Read failed', 'NotReadableError'));

    await selectFileInUpload(wrapper, unreadableFile);

    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(messageMock).toHaveBeenCalledWith({
      theme: 'error',
      message: '文件读取失败，请检查文件后重新选择',
    });
    expect(editorText.value).toBe(existingText);
    expect(setValueMock).not.toHaveBeenCalled();
    expect(wrapper.emitted('validate')).toBeUndefined();

    // 模拟上次选完文件后输入框残留非空路径，验证点击触发器会在打开选择器前主动清空旧值
    const inputEl = wrapper.find('input[type="file"]').element as HTMLInputElement;
    let mockInputValue = 'C:\\fakepath\\spec.yaml';
    const triggerActions: string[] = [];
    Object.defineProperty(inputEl, 'value', {
      configurable: true,
      get: () => mockInputValue,
      set: (nextValue: string | null) => {
        mockInputValue = nextValue ?? '';
        triggerActions.push(`set:${mockInputValue}`);
      },
    });
    const inputClickSpy = vi.spyOn(inputEl, 'click').mockImplementation(() => {
      triggerActions.push(`click:${mockInputValue}`);
    });
    await wrapper.find('.bk-upload-trigger').trigger('click');
    expect(inputClickSpy).toHaveBeenCalledTimes(1);
    expect(mockInputValue).toBe('');
    expect(triggerActions).toEqual(['set:', 'click:']);

    const retrySameNameFile = new File(['openapi: 3.0.0\ninfo:\n  title: retry-spec'], 'spec.yaml', { type: 'text/yaml' });
    await selectFileInUpload(wrapper, retrySameNameFile);

    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(editorText.value).toBe('openapi: 3.0.0\ninfo:\n  title: retry-spec');
    expect(setValueMock).toHaveBeenCalledWith('openapi: 3.0.0\ninfo:\n  title: retry-spec');
    expect(wrapper.emitted('validate')).toHaveLength(1);

    // 继续选择大写扩展名 .YML 文件同样支持
    const upperExtFile = new File(['openapi: 3.0.0\ninfo:\n  title: next-spec'], 'SPEC.YML', { type: 'text/yaml' });
    await selectFileInUpload(wrapper, upperExtFile);

    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(editorText.value).toBe('openapi: 3.0.0\ninfo:\n  title: next-spec');
    expect(setValueMock).toHaveBeenLastCalledWith('openapi: 3.0.0\ninfo:\n  title: next-spec');
    expect(wrapper.emitted('validate')).toHaveLength(2);

    wrapper.unmount();
  });

  it('连续选择文件时丢弃较晚结束的旧文件读取结果与报错', async () => {
    const { wrapper, editorText } = mountEditor('initial');

    const firstDeferred = createDeferred<string>();
    const firstFile = new File(['old'], 'first.yaml', { type: 'text/yaml' });
    vi.spyOn(firstFile, 'text').mockReturnValue(firstDeferred.promise);

    const secondFile = new File(['latest-content'], 'second.JSON', { type: 'application/json' });

    const input = wrapper.find('input[type="file"]');
    Object.defineProperty(input.element, 'files', {
      configurable: true,
      value: [firstFile],
    });
    await input.trigger('change');

    await selectFileInUpload(wrapper, secondFile);
    expect(editorText.value).toBe('latest-content');
    expect(setValueMock).toHaveBeenCalledWith('latest-content');
    expect(wrapper.emitted('validate')).toHaveLength(1);

    // 第一次慢读取随后失败，不应覆盖新内容也不应误弹错误提示
    firstDeferred.reject(new Error('late failure'));
    await flushPromises();
    await nextTick();

    expect(editorText.value).toBe('latest-content');
    expect(messageMock).not.toHaveBeenCalled();
    expect(wrapper.emitted('validate')).toHaveLength(1);

    wrapper.unmount();
  });

  it('文件大小超限时沿用大小超限错误提示且不覆盖已有内容', async () => {
    const existingText = 'openapi: 3.0.0\ninfo:\n  title: keep-me';
    const { wrapper, editorText } = mountEditor(existingText);

    const oversizeFile = new File(['x'], 'large.json', { type: 'application/json' });
    Object.defineProperty(oversizeFile, 'size', {
      configurable: true,
      value: 11 * 1024 * 1024,
    });

    await selectFileInUpload(wrapper, oversizeFile);

    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(messageMock).toHaveBeenCalledWith({
      theme: 'error',
      message: '文件大小超过{size}MB',
    });
    expect(editorText.value).toBe(existingText);
    expect(wrapper.emitted('validate')).toBeUndefined();

    wrapper.unmount();
  });

  it('组件卸载后结束的异步文件读取不会弹出提示或触发校验', async () => {
    const { wrapper, editorText } = mountEditor('initial');
    const deferred = createDeferred<string>();
    const slowFile = new File(['broken'], 'slow.yaml', { type: 'text/yaml' });
    vi.spyOn(slowFile, 'text').mockReturnValue(deferred.promise);

    const input = wrapper.find('input[type="file"]');
    Object.defineProperty(input.element, 'files', {
      configurable: true,
      value: [slowFile],
    });
    await input.trigger('change');

    wrapper.unmount();
    deferred.reject(new Error('read after unmount'));
    await flushPromises();
    await nextTick();

    expect(messageMock).not.toHaveBeenCalled();
    expect(editorText.value).toBe('initial');
    expect(wrapper.emitted('validate')).toBeUndefined();
  });
});
