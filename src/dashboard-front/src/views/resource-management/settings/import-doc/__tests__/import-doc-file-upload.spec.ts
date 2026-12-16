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

const {
  messageMock,
  setValueMock,
  parseDocArchiveMock,
  checkResourceImportMock,
  pushMock,
} = vi.hoisted(() => ({
  messageMock: vi.fn(),
  setValueMock: vi.fn(),
  parseDocArchiveMock: vi.fn(),
  checkResourceImportMock: vi.fn(),
  pushMock: vi.fn(),
}));

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>();
  return {
    ...actual,
    useRouter: () => ({
      push: pushMock,
    }),
  };
});

vi.mock('vue-i18n', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-i18n')>();
  return {
    ...actual,
    useI18n: () => ({ t: (key: string) => key }),
  };
});

vi.mock('bkui-vue', async () => ({
  Message: messageMock,
  Table: Object.assign(
    {
      name: 'BkTable',
      template: '<table><slot /></table>',
    },
    {
      Column: {
        name: 'BkTableColumn',
        template: '<td />',
      },
    },
  ),
  Upload: (await import('bkui-vue/lib/upload')).default,
}));

vi.mock('@/services/source/gateway/resource', () => ({
  checkResourceImport: checkResourceImportMock,
}));

vi.mock('@/services/source/gateway/resource-doc', () => ({
  importDocsByArchive: vi.fn(),
  importDocsBySwagger: vi.fn(),
  parseDocArchive: parseDocArchiveMock,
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

    emits: ['update:modelValue'],

    setup(props, { emit, expose }) {
      expose({
        setValue: setValueMock,
        updateContent: (value: string) => emit('update:modelValue', value),
      });
      return () => h('div', {
        'class': 'ag-code-editor-stub',
        'data-content': props.modelValue,
      });
    },
  }),
}));

vi.mock('../../components/TmplExampleSideslider.vue', () => ({
  default: {
    name: 'TmplExampleSidesliderStub',
    template: '<div />',
  },
}));

import ImportDocPage from '../Index.vue';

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

const mountImportDocPage = () => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const wrapper = mount(ImportDocPage, {
    props: {
      gatewayId: 42,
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
        BkForm: { template: '<form><slot /></form>' },
        BkFormItem: { template: '<div><slot /></div>' },
        BkButtonGroup: { template: '<div><slot /></div>' },
        BkButton: {
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
        },
        BkRadioGroup: {
          name: 'BkRadioGroupStub',
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: '<div class="bk-radio-group-stub"><slot /></div>',
        },
        BkRadio: { template: '<label><slot /></label>' },
        BkLink: { template: '<a><slot /></a>' },
        BkTable: { template: '<div class="bk-table-stub"><slot /></div>' },
        BkTableColumn: { template: '<div />' },
      },
    },
  });

  const switchDocType = async (type: 'archive' | 'swagger') => {
    const docTypeRadioGroup = wrapper.findAllComponents({ name: 'BkRadioGroupStub' })[0];
    docTypeRadioGroup.vm.$emit('update:modelValue', type);
    await nextTick();
  };

  return {
    wrapper,
    switchDocType,
  };
};

describe('views/resource-management/settings/import-doc 文件导入与校验', () => {
  beforeEach(() => {
    messageMock.mockReset();
    setValueMock.mockReset();
    parseDocArchiveMock.mockReset();
    checkResourceImportMock.mockReset();
    pushMock.mockReset();
  });

  it('Swagger 模式下拒绝非法扩展名（含伪后缀），提示明确且不覆盖已有编辑内容', async () => {
    const { wrapper, switchDocType } = mountImportDocPage();
    await switchDocType('swagger');

    const input = wrapper.find('input[type="file"]');
    expect(input.attributes('accept')).toBe('.json,.yaml,.yml');
    expect(input.attributes('multiple')).toBeUndefined();

    // 模拟用户在编辑器中已有自定义内容
    const editorStub = wrapper.findComponent({ name: 'AgCodeEditorStub' });
    (editorStub.vm as unknown as { updateContent: (value: string) => void }).updateContent('custom-swagger-draft');
    await nextTick();

    const invalidFile = new File(['bad'], 'docs.yaml.bak', { type: 'text/plain' });
    const textSpy = vi.spyOn(invalidFile, 'text');

    await selectFileInUpload(wrapper, invalidFile);

    expect(textSpy).not.toHaveBeenCalled();
    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(messageMock).toHaveBeenCalledWith({
      theme: 'error',
      message: '仅支持 .json、.yaml、.yml 格式的文件',
    });
    expect(wrapper.find('.ag-code-editor-stub').attributes('data-content')).toBe('custom-swagger-draft');
    expect(setValueMock).not.toHaveBeenCalled();

    wrapper.unmount();
  });

  it('Swagger 模式下文本读取失败时给出明确提示并保留已有编辑内容，重新选择文件后可继续导入', async () => {
    const { wrapper, switchDocType } = mountImportDocPage();
    await switchDocType('swagger');

    const editorStub = wrapper.findComponent({ name: 'AgCodeEditorStub' });
    (editorStub.vm as unknown as { updateContent: (value: string) => void }).updateContent('existing-doc-content');
    await nextTick();

    const brokenFile = new File(['broken'], 'api.json', { type: 'application/json' });
    vi.spyOn(brokenFile, 'text').mockRejectedValue(new DOMException('Unreadable file', 'NotReadableError'));

    await selectFileInUpload(wrapper, brokenFile);

    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(messageMock).toHaveBeenCalledWith({
      theme: 'error',
      message: '文件读取失败，请检查文件后重新选择',
    });
    expect(wrapper.find('.ag-code-editor-stub').attributes('data-content')).toBe('existing-doc-content');
    expect(setValueMock).not.toHaveBeenCalled();

    // 模拟上次选完文件后输入框残留非空路径，验证点击触发器会在打开选择器前主动清空旧值
    const inputEl = wrapper.find('input[type="file"]').element as HTMLInputElement;
    let mockInputValue = 'C:\\fakepath\\api.json';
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

    const retrySameNameFile = new File(['{"swagger":"2.0"}'], 'api.json', { type: 'application/json' });
    await selectFileInUpload(wrapper, retrySameNameFile);

    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(wrapper.find('.ag-code-editor-stub').attributes('data-content')).toBe('{"swagger":"2.0"}');
    expect(setValueMock).toHaveBeenCalledWith('{"swagger":"2.0"}');

    // 继续选择大写后缀 .YAML 文件同样支持
    const validFile = new File(['swagger: "2.0"\ninfo:\n  title: imported-doc'], 'DOC.YAML', { type: 'text/yaml' });
    await selectFileInUpload(wrapper, validFile);

    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(wrapper.find('.ag-code-editor-stub').attributes('data-content')).toBe('swagger: "2.0"\ninfo:\n  title: imported-doc');
    expect(setValueMock).toHaveBeenLastCalledWith('swagger: "2.0"\ninfo:\n  title: imported-doc');

    wrapper.unmount();
  });

  it('Swagger 模式下切回压缩包模式后，在途读取失败不会误弹提示或改写编辑内容', async () => {
    const { wrapper, switchDocType } = mountImportDocPage();
    await switchDocType('swagger');

    const editorStub = wrapper.findComponent({ name: 'AgCodeEditorStub' });
    (editorStub.vm as unknown as { updateContent: (value: string) => void }).updateContent('keep-draft');
    await nextTick();

    const deferred = createDeferred<string>();
    const slowFile = new File(['slow'], 'slow.yml', { type: 'text/yaml' });
    vi.spyOn(slowFile, 'text').mockReturnValue(deferred.promise);

    const input = wrapper.find('input[type="file"]');
    Object.defineProperty(input.element, 'files', {
      configurable: true,
      value: [slowFile],
    });
    await input.trigger('change');

    // 读取未完成时切换到压缩包模式
    await switchDocType('archive');
    deferred.reject(new Error('late error'));
    await flushPromises();
    await nextTick();

    expect(messageMock).not.toHaveBeenCalled();

    // 再切回 swagger 模式，原草稿完好无损
    await switchDocType('swagger');
    expect(wrapper.find('.ag-code-editor-stub').attributes('data-content')).toBe('keep-draft');

    wrapper.unmount();
  });

  it('文档归档包导入仍使用专用解析流程，不受文本扩展名校验影响', async () => {
    parseDocArchiveMock.mockResolvedValue([
      {
        filename: 'get_user.md',
        language: 'zh',
        resource: {
          id: 1,
          name: 'get_user',
          method: 'GET',
          path: '/users/',
          description: '获取用户',
        },
        resource_doc: null,
      },
    ]);

    const { wrapper } = mountImportDocPage();
    const archiveFile = new File(['zip-bytes'], 'docs.zip', { type: 'application/zip' });

    await selectFileInUpload(wrapper, archiveFile);

    expect(parseDocArchiveMock).toHaveBeenCalledTimes(1);
    expect(parseDocArchiveMock).toHaveBeenCalledWith(42, { file: archiveFile });
    expect(messageMock).not.toHaveBeenCalled();
    expect(wrapper.find('.bk-table-stub').exists()).toBe(true);

    wrapper.unmount();
  });
});
