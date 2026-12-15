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

import { ref } from 'vue';
import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const {
  createResourceDocMock,
  deleteResourceDocMock,
  getAICompletionMock,
  getResourceDocPreviewMock,
  getResourceDocsMock,
  infoBoxMock,
  isAIEnabledRef,
  messageMock,
  routeGatewayIdRef,
  updateResourceDocMock,
} = vi.hoisted(() => ({
  createResourceDocMock: vi.fn(),
  deleteResourceDocMock: vi.fn(),
  getAICompletionMock: vi.fn(),
  getResourceDocPreviewMock: vi.fn(),
  getResourceDocsMock: vi.fn(),
  infoBoxMock: vi.fn(),
  isAIEnabledRef: { value: true },
  messageMock: vi.fn(),
  routeGatewayIdRef: { value: 42 },
  updateResourceDocMock: vi.fn(),
}));

vi.mock('bkui-vue', () => ({
  InfoBox: infoBoxMock,
  Message: messageMock,
}));

vi.mock('@vueuse/router', () => ({
  useRouteParams: () => ref(routeGatewayIdRef.value),
}));

vi.mock('@/stores/useFeatureFlag', () => ({
  useFeatureFlag: () => ({
    get isAIEnabled() {
      return isAIEnabledRef.value;
    },
  }),
}));

vi.mock('@/locales', () => ({
  t: (key: string, params?: Record<string, string | number>) => {
    if (!params) {
      return key;
    }
    return key.replace(/\{(\w+)\}/g, (_match, name) => String(params[name] ?? ''));
  },
}));

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string, params?: Record<string, string | number>) => {
      if (!params) {
        return key;
      }
      return key.replace(/\{(\w+)\}/g, (_match, name) => String(params[name] ?? ''));
    },
  }),
}));

vi.mock('@/services/source/gateway/resource-doc', () => ({
  createResourceDoc: createResourceDocMock,
  deleteResourceDoc: deleteResourceDocMock,
  getResourceDocs: getResourceDocsMock,
  updateResourceDoc: updateResourceDocMock,
}));

vi.mock('@/services/source/gateway/resource', () => ({
  getResourceDocPreview: getResourceDocPreviewMock,
}));

vi.mock('@/services/source/gateway/ai', () => ({
  getAICompletion: getAICompletionMock,
}));

vi.mock('@/utils/highlight', () => ({
  highlightCode: (str: string) => str,
}));

vi.mock('@/components/base/ag-markdown-editor', () => ({
  default: {
    name: 'AgMarkdownEditor',
    props: ['modelValue', 'language'],
    emits: ['update:modelValue'],
    template: '<textarea class="markdown-editor-stub" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
}));

import ResourceDocSlider from '../ResourceDocSlider.vue';

const createStubs = () => ({
  BkSideslider: {
    name: 'BkSideslider',
    props: ['isShow', 'title'],
    emits: ['update:isShow', 'shown', 'hidden'],
    template: '<div class="sideslider-stub" :data-title="title"><slot /><div class="sideslider-footer"><slot name="footer" /></div></div>',
  },
  BkLoading: {
    props: ['loading'],
    template: '<div class="loading-stub" :data-loading="String(loading)"><slot /></div>',
  },
  BkButtonGroup: {
    template: '<div class="button-group-stub"><slot /></div>',
  },
  BkButton: {
    props: ['disabled', 'loading', 'selected', 'theme'],
    template: '<button type="button" :disabled="disabled" :data-selected="String(selected)"><slot /></button>',
  },
  BkException: {
    props: ['description'],
    template: '<div class="exception-stub">{{ description }}</div>',
  },
  BkPopConfirm: {
    name: 'BkPopConfirm',
    emits: ['confirm'],
    template: '<div class="popconfirm-stub" @click="$emit(\'confirm\')"><slot /></div>',
  },
  AiBluekingButton: {
    props: ['disabled'],
    template: '<span class="ai-btn-stub" :data-disabled="String(disabled)" />',
  },
});

const mountSlider = (props: Record<string, unknown> = {}) => mount(ResourceDocSlider, {
  props: {
    modelValue: true,
    resource: {
      id: 99,
      name: 'get_user',
      method: 'GET',
      path: '/users/{id}',
    },
    ...props,
  },
  global: {
    stubs: createStubs(),
    directives: {
      'bk-tooltips': {},
      'bk-xss-html': (el: HTMLElement, binding: { value: string }) => {
        el.innerHTML = binding.value;
      },
    },
  },
});

const findButtonByText = (wrapper: ReturnType<typeof mountSlider>, label: string) => (
  wrapper.findAll('button').find(btn => btn.text().trim() === label)
);

describe('views/resource-management/components/ResourceDocSlider', () => {
  beforeEach(() => {
    routeGatewayIdRef.value = 42;
    isAIEnabledRef.value = true;
    createResourceDocMock.mockReset();
    deleteResourceDocMock.mockReset();
    getAICompletionMock.mockReset();
    getResourceDocPreviewMock.mockReset();
    getResourceDocsMock.mockReset();
    infoBoxMock.mockReset();
    messageMock.mockReset();
    updateResourceDocMock.mockReset();
  });

  it('抽屉完整覆盖新建、覆盖更新、删除、AI 翻译确认及代码块复制按钮与关闭重置', async () => {
    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 501,
          language: 'zh',
          content: '```js\nconsole.log(1)\n```',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 501,
          language: 'zh',
          content: '```js\nconsole.log(1)\n```',
        },
        {
          id: 502,
          language: 'en',
          content: '# Created EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 501,
          language: 'zh',
          content: '# Updated ZH',
        },
        {
          id: 502,
          language: 'en',
          content: '# Created EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 501,
          language: 'zh',
          content: '# Updated ZH',
        },
        {
          id: 502,
          language: 'en',
          content: '# Translated EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 501,
          language: 'zh',
          content: '# Updated ZH',
        },
      ]);
    createResourceDocMock.mockResolvedValue({ id: 502 });
    updateResourceDocMock.mockResolvedValue(undefined);
    deleteResourceDocMock.mockResolvedValue(undefined);
    getAICompletionMock.mockResolvedValue({ content: '# Translated EN' });

    const wrapper = mountSlider();
    wrapper.findComponent({ name: 'BkSideslider' }).vm.$emit('shown');
    await flushPromises();

    // 抽屉保留代码块复制按钮注入
    expect(getResourceDocsMock).toHaveBeenCalledWith(42, 99);
    expect(wrapper.findAll('#resource-doc-markdown .pre-wrapper')).toHaveLength(1);
    expect(wrapper.findAll('#resource-doc-markdown .ag-copy-btn')).toHaveLength(1);

    // 1. 切换英文并新建文档
    await findButtonByText(wrapper, '英文文档')!.trigger('click');
    await findButtonByText(wrapper, '立即创建')!.trigger('click');
    expect(wrapper.emitted('on-update')?.[0]).toEqual(['update', false]);

    await wrapper.find('.markdown-editor-stub').setValue('# Created EN');
    await findButtonByText(wrapper, '提交')!.trigger('click');
    await flushPromises();

    expect(createResourceDocMock).toHaveBeenCalledWith(42, 99, {
      language: 'en',
      content: '# Created EN',
    });
    expect(wrapper.emitted('fetch')).toHaveLength(1);

    // 2. 切回中文并覆盖更新
    await findButtonByText(wrapper, '中文文档')!.trigger('click');
    await findButtonByText(wrapper, '修改')!.trigger('click');
    expect(wrapper.emitted('on-update')?.[1]).toEqual(['update', true]);

    await wrapper.find('.markdown-editor-stub').setValue('# Updated ZH');
    await findButtonByText(wrapper, '更新')!.trigger('click');
    await flushPromises();

    expect(updateResourceDocMock).toHaveBeenCalledWith(42, 99, {
      language: 'zh',
      content: '# Updated ZH',
    }, 501);

    // 3. 中文下点击一键翻译英文：英文已存在（docId=502），弹确认框后覆盖并切换到英文
    await wrapper.find('.ai-btn-stub').element.parentElement!.click();
    expect(infoBoxMock).toHaveBeenCalledTimes(1);
    const { onConfirm } = infoBoxMock.mock.calls[0][0] as { onConfirm: () => Promise<void> };
    await onConfirm();
    await flushPromises();

    expect(updateResourceDocMock).toHaveBeenLastCalledWith(42, 99, {
      language: 'en',
      content: '# Translated EN',
    }, 502);
    expect(findButtonByText(wrapper, '英文文档')!.attributes('data-selected')).toBe('true');

    // 4. 在英文语种下确认删除，应删英文 docId=502
    await wrapper.find('.popconfirm-stub').trigger('click');
    await flushPromises();
    expect(deleteResourceDocMock).toHaveBeenCalledWith(42, 99, 502);

    // 5. 进入编辑后关闭抽屉，应重置编辑态与预览内容
    await findButtonByText(wrapper, '立即创建')!.trigger('click');
    expect(wrapper.find('.markdown-editor-stub').exists()).toBe(true);
    wrapper.findComponent({ name: 'BkSideslider' }).vm.$emit('hidden');
    await flushPromises();
    expect(wrapper.find('.markdown-editor-stub').exists()).toBe(false);
    expect(wrapper.find('#resource-doc-markdown').html()).not.toContain('Translated EN');
  });

  it('导入预览模式保留 previewLang、隐藏底部与创建按钮且调用预览接口', async () => {
    getResourceDocPreviewMock.mockResolvedValue({
      doc: '# Preview EN Doc',
    });

    const wrapper = mountSlider({
      resource: {
        name: 'import_api',
        method: 'POST',
        path: '/import',
        backend: {
          name: 'default',
          config: { path: '/upstream' },
        },
        _localId: 7,
      },
      showFooter: false,
      showCreateBtn: false,
      isPreview: true,
      previewLang: 'en',
    });

    wrapper.findComponent({ name: 'BkSideslider' }).vm.$emit('shown');
    await flushPromises();

    expect(getResourceDocsMock).not.toHaveBeenCalled();
    expect(getResourceDocPreviewMock).toHaveBeenCalledWith(42, {
      review_resource: {
        name: 'import_api',
        method: 'POST',
        path: '/import',
        backend_name: 'default',
        backend_config: { path: '/upstream' },
      },
      doc_language: 'en',
    });
    expect(findButtonByText(wrapper, '英文文档')!.attributes('data-selected')).toBe('true');
    expect(wrapper.find('#resource-doc-markdown').text()).toContain('Preview EN Doc');
    expect(wrapper.find('.sideslider-footer').text().trim()).toBe('');
    expect(findButtonByText(wrapper, '立即创建')).toBeUndefined();
    expect(wrapper.find('.ai-btn-stub').exists()).toBe(false);
  });

  it('抽屉初次打开与重新打开在 @shown 触发前保持加载态，不闪空态、旧语言或底部操作按钮', async () => {
    getResourceDocsMock.mockResolvedValue([
      {
        id: 601,
        language: 'zh',
        content: '# 中文内容',
      },
    ]);

    const wrapper = mountSlider({ modelValue: true });

    const getEmptySectionDisplay = () => (
      wrapper.find('.exception-stub').element.parentElement?.parentElement?.style.display
    );

    // @shown 尚未触发前：应处于 loading 态，不闪空态且不渲染 footer
    expect(wrapper.find('.loading-stub').attributes('data-loading')).toBe('true');
    expect(getEmptySectionDisplay()).toBe('none');
    expect(wrapper.find('.sideslider-footer').text().trim()).toBe('');

    wrapper.findComponent({ name: 'BkSideslider' }).vm.$emit('shown');
    await flushPromises();

    // 切换到英文（暂无文档）后展示空态；关闭抽屉应复位语言为默认中文
    await findButtonByText(wrapper, '英文文档')!.trigger('click');
    expect(findButtonByText(wrapper, '英文文档')!.attributes('data-selected')).toBe('true');
    expect(getEmptySectionDisplay()).toBe('');

    await wrapper.setProps({ modelValue: false });
    wrapper.findComponent({ name: 'BkSideslider' }).vm.$emit('hidden');
    await flushPromises();

    // 重新打开抽屉（@shown 尚未触发）：首帧即复位中文并进入 loading，不闪英文空态
    await wrapper.setProps({ modelValue: true });
    expect(wrapper.find('.loading-stub').attributes('data-loading')).toBe('true');
    expect(findButtonByText(wrapper, '中文文档')!.attributes('data-selected')).toBe('true');
    expect(getEmptySectionDisplay()).toBe('none');
    expect(wrapper.find('.sideslider-footer').text().trim()).toBe('');
  });
});
