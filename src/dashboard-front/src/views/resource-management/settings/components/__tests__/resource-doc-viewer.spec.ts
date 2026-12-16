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
  getResourceDocsMock,
  infoBoxMock,
  isAIEnabledRef,
  messageMock,
  notUpdatedStagesRef,
  routeGatewayIdRef,
  updateResourceDocMock,
} = vi.hoisted(() => ({
  createResourceDocMock: vi.fn(),
  deleteResourceDocMock: vi.fn(),
  getAICompletionMock: vi.fn(),
  getResourceDocsMock: vi.fn(),
  infoBoxMock: vi.fn(),
  isAIEnabledRef: { value: true },
  messageMock: vi.fn(),
  notUpdatedStagesRef: { value: [] as unknown[] },
  routeGatewayIdRef: { value: 66 },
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

vi.mock('@/stores/useStage', () => ({
  useStage: () => ({
    get getNotUpdatedStages() {
      return notUpdatedStagesRef.value;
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
    emits: ['update:modelValue', 'full-screen'],
    template: '<textarea class="markdown-editor-stub" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
}));

import ResourceDocViewer from '../ResourceDocViewer.vue';

const createStubs = () => ({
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

const mountViewer = (props: Record<string, unknown> = {}) => mount(ResourceDocViewer, {
  props: {
    gatewayId: 66,
    resourceId: 300,
    curResource: {
      id: 300,
      name: 'order_detail',
      method: 'GET',
      path: '/orders/{id}',
    },
    docRootClass: 'doc-tab',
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

const findButtonByText = (wrapper: ReturnType<typeof mountViewer>, label: string) => (
  wrapper.findAll('button').find(btn => btn.text().trim() === label)
);

describe('views/resource-management/settings/components/ResourceDocViewer', () => {
  beforeEach(() => {
    routeGatewayIdRef.value = 66;
    isAIEnabledRef.value = true;
    notUpdatedStagesRef.value = [];
    createResourceDocMock.mockReset();
    deleteResourceDocMock.mockReset();
    getAICompletionMock.mockReset();
    getResourceDocsMock.mockReset();
    infoBoxMock.mockReset();
    messageMock.mockReset();
    updateResourceDocMock.mockReset();
  });

  it('详情面板完整覆盖新建、覆盖更新、删除与 AI 翻译确认流程并同步触发 fetch', async () => {
    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 701,
          language: 'zh',
          content: '# 订单中文说明',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 701,
          language: 'zh',
          content: '# 订单中文说明',
        },
        {
          id: 702,
          language: 'en',
          content: '# Order EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 701,
          language: 'zh',
          content: '# 订单中文更新',
        },
        {
          id: 702,
          language: 'en',
          content: '# Order EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 701,
          language: 'zh',
          content: '# 订单中文更新',
        },
        {
          id: 702,
          language: 'en',
          content: '# AI Order EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 701,
          language: 'zh',
          content: '# 订单中文更新',
        },
      ]);
    createResourceDocMock.mockResolvedValue({ id: 702 });
    updateResourceDocMock.mockResolvedValue(undefined);
    deleteResourceDocMock.mockResolvedValue(undefined);
    getAICompletionMock.mockResolvedValue({ content: '# AI Order EN' });

    const wrapper = mountViewer();
    await flushPromises();

    expect(getResourceDocsMock).toHaveBeenCalledWith(66, 300);
    expect(wrapper.find('.fixed-doc-btn-wrapper').exists()).toBe(true);

    // 1. 切换英文新建文档
    await findButtonByText(wrapper, '英文文档')!.trigger('click');
    await findButtonByText(wrapper, '立即创建')!.trigger('click');
    await wrapper.find('.markdown-editor-stub').setValue('# Order EN');
    await findButtonByText(wrapper, '提交')!.trigger('click');
    await flushPromises();

    expect(createResourceDocMock).toHaveBeenCalledWith(66, 300, {
      language: 'en',
      content: '# Order EN',
    });

    // 2. 切回中文覆盖更新
    await findButtonByText(wrapper, '中文文档')!.trigger('click');
    await findButtonByText(wrapper, '修改')!.trigger('click');
    await wrapper.find('.markdown-editor-stub').setValue('# 订单中文更新');
    await findButtonByText(wrapper, '更新')!.trigger('click');
    await flushPromises();

    expect(updateResourceDocMock).toHaveBeenCalledWith(66, 300, {
      language: 'zh',
      content: '# 订单中文更新',
    }, 701);

    // 3. 中文下点击 AI 翻译覆盖英文，弹确认框后按 docId=702 更新并切换至英文
    await wrapper.find('.ai-btn-stub').element.parentElement!.click();
    expect(infoBoxMock).toHaveBeenCalledTimes(1);
    const { onConfirm } = infoBoxMock.mock.calls[0][0] as { onConfirm: () => Promise<void> };
    await onConfirm();
    await flushPromises();

    expect(updateResourceDocMock).toHaveBeenLastCalledWith(66, 300, {
      language: 'en',
      content: '# AI Order EN',
    }, 702);
    expect(findButtonByText(wrapper, '英文文档')!.attributes('data-selected')).toBe('true');

    // 4. 在英文下确认删除，删英文 docId=702
    await wrapper.find('.popconfirm-stub').trigger('click');
    await flushPromises();

    expect(deleteResourceDocMock).toHaveBeenCalledWith(66, 300, 702);
    expect(wrapper.emitted('fetch')).toHaveLength(4);
  });

  it('保留面板高度、全屏样式切换，并在切换 curResource 时重置编辑态且重新拉取目标资源文档', async () => {
    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 801,
          language: 'zh',
          content: '# 资源 300 文档',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 901,
          language: 'zh',
          content: '# 资源 301 文档',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 901,
          language: 'zh',
          content: '# 资源 301 新内容',
        },
      ]);
    updateResourceDocMock.mockResolvedValue(undefined);

    const wrapper = mountViewer({ source: 'side' });
    await flushPromises();

    // 保留 side 模式容器高度与底部固定栏左侧内边距
    expect(wrapper.find('.resources-doc-container').attributes('style')).toContain('calc(100vh - 57px)');
    expect(wrapper.find('.fixed-doc-btn-wrapper').attributes('style')).toContain('padding-left: 20px');

    // 进入编辑并验证全屏事件控制 content-editor 类
    await findButtonByText(wrapper, '修改')!.trigger('click');
    const editor = wrapper.findComponent({ name: 'AgMarkdownEditor' });
    expect(editor.classes()).toContain('content-editor');
    editor.vm.$emit('full-screen', true);
    await flushPromises();
    expect(editor.classes()).not.toContain('content-editor');

    // 切换到新资源 301：退出旧编辑态并拉取新资源文档，后续更新提交至 301 / 901
    await wrapper.setProps({
      resourceId: 301,
      curResource: {
        id: 301,
        name: 'create_order',
        method: 'POST',
        path: '/orders',
      },
    });
    await flushPromises();

    expect(getResourceDocsMock).toHaveBeenLastCalledWith(66, 301);
    expect(wrapper.find('.markdown-editor-stub').exists()).toBe(false);

    await findButtonByText(wrapper, '修改')!.trigger('click');
    await wrapper.find('.markdown-editor-stub').setValue('# 资源 301 新内容');
    await findButtonByText(wrapper, '更新')!.trigger('click');
    await flushPromises();

    expect(updateResourceDocMock).toHaveBeenCalledWith(66, 301, {
      language: 'zh',
      content: '# 资源 301 新内容',
    }, 901);
    expect(wrapper.text()).toContain('资源 301 新内容');

    // 模拟跨页跳转：resourceId 变为 302 但 curResource 仍为旧资源 301，应以 resourceId=302 拉取并更新
    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 902,
          language: 'zh',
          content: '# 跨页资源 302 文档',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 902,
          language: 'zh',
          content: '# 跨页资源 302 更新',
        },
      ]);

    await wrapper.setProps({ resourceId: 302 });
    await flushPromises();

    expect(getResourceDocsMock).toHaveBeenLastCalledWith(66, 302);
    await findButtonByText(wrapper, '修改')!.trigger('click');
    await wrapper.find('.markdown-editor-stub').setValue('# 跨页资源 302 更新');
    await findButtonByText(wrapper, '更新')!.trigger('click');
    await flushPromises();

    expect(updateResourceDocMock).toHaveBeenLastCalledWith(66, 302, {
      language: 'zh',
      content: '# 跨页资源 302 更新',
    }, 902);
  });
});
