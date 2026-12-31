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

import { defineComponent, h, ref } from 'vue';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import { getESBSDKDoc } from '@/services/source/docs/esb';
import { getGatewaySDKDoc } from '@/services/source/docs/gateway';
import RequestError from '@/services/http/lib/request-error';
import { type DocTab, docTabKey } from '../../utils/doc-context';
import DocSdkSection, { type ISdkItem } from '../DocSdkSection.vue';

vi.mock('@/services/source/docs/gateway', () => ({
  getGatewaySDKDoc: vi.fn(),
}));

vi.mock('@/services/source/docs/esb', () => ({
  getESBSDKDoc: vi.fn(),
}));

enableAutoUnmount(afterEach);

const sdks: ISdkItem[] = [
  {
    language: 'python',
    name: 'demo-python-sdk',
    version: '1.0.0',
  },
  {
    language: 'java',
    name: 'demo-java-sdk',
    version: '1.0.0',
  },
];

const CollapseStub = defineComponent({
  name: 'CollapseStub',

  setup(_, { slots }) {
    return () => h('div', slots.default?.());
  },
});

const mountSection = (options: {
  tab?: DocTab
  defaultExpandDoc?: boolean
} = {}) => {
  const { tab = 'gateway', defaultExpandDoc = true } = options;

  return mount(DocSdkSection, {
    props: {
      sdks,
      board: 'demo-board',
      language: 'python',
      defaultExpandDoc,
    },
    global: {
      plugins: [i18n],
      provide: { [docTabKey as symbol]: ref<DocTab>(tab) },
      directives: {
        'bk-tooltips': {},
        'bkloading': (el: HTMLElement, { value }: { value: { loading: boolean } }) => {
          el.dataset.loading = String(value.loading);
        },
        'bk-xss-html': (el: HTMLElement, { value }: { value?: string }) => {
          el.innerHTML = value ?? '';
        },
      },
      stubs: {
        AgCopyButton: true,
        AgIcon: true,
        BkCollapse: CollapseStub,
        BkCollapsePanel: { template: '<div><slot name="header" /><slot name="content" /></div>' },
        BkException: { template: '<div data-test="empty" />' },
      },
    },
  });
};

type SectionWrapper = ReturnType<typeof mountSection>;

const togglePanel = async (wrapper: SectionWrapper, expanded: boolean) => {
  wrapper.findComponent(CollapseStub).vm.$emit('update:modelValue', expanded ? ['sdk-doc'] : []);
  await flushPromises();
};

const isLoading = (wrapper: SectionWrapper) => wrapper.get('[data-loading]').attributes('data-loading') === 'true';
const hasEmptyTip = (wrapper: SectionWrapper) => wrapper.find('[data-test="empty"]').exists();

describe('views/api-docs/components/DocSdkSection SDK 文档', () => {
  beforeEach(() => {
    vi.mocked(getGatewaySDKDoc).mockReset();
    vi.mocked(getESBSDKDoc).mockReset();
  });

  it('面板折叠时不请求，展开后按当前语言拉取并渲染文档', async () => {
    vi.mocked(getGatewaySDKDoc).mockResolvedValue({ content: '# Python 指引' });
    const wrapper = mountSection({ defaultExpandDoc: false });
    await flushPromises();
    expect(getGatewaySDKDoc).not.toHaveBeenCalled();

    await togglePanel(wrapper, true);
    expect(getGatewaySDKDoc).toHaveBeenCalledExactlyOnceWith({ language: 'python' });
    expect(wrapper.get('.ag-markdown-view').text()).toContain('Python 指引');
    expect(hasEmptyTip(wrapper)).toBe(false);
  });

  it('组件 API 页签改用看板接口获取文档', async () => {
    vi.mocked(getESBSDKDoc).mockResolvedValue({ content: '# 组件指引' });
    const wrapper = mountSection({ tab: 'component' });
    await flushPromises();

    expect(getESBSDKDoc).toHaveBeenCalledExactlyOnceWith('demo-board', { language: 'python' });
    expect(getGatewaySDKDoc).not.toHaveBeenCalled();
    expect(wrapper.get('.ag-markdown-view').text()).toContain('组件指引');
  });

  it('切换语言后重新拉取，旧语言的迟到响应不覆盖当前文档', async () => {
    const pythonDoc = Promise.withResolvers<{ content: string }>();
    vi.mocked(getGatewaySDKDoc)
      .mockReturnValueOnce(pythonDoc.promise)
      .mockResolvedValueOnce({ content: '# Java 指引' });
    const wrapper = mountSection();

    await wrapper.setProps({ language: 'java' });
    await flushPromises();
    expect(getGatewaySDKDoc).toHaveBeenLastCalledWith({ language: 'java' });

    pythonDoc.resolve({ content: '# Python 指引' });
    await flushPromises();
    expect(wrapper.get('.ag-markdown-view').text()).toContain('Java 指引');
    expect(wrapper.text()).not.toContain('Python 指引');
  });

  it('加载中折叠面板会取消请求，且不闪现“没有对应文档”', async () => {
    const pendingDoc = Promise.withResolvers<{ content: string }>();
    vi.mocked(getGatewaySDKDoc).mockReturnValue(pendingDoc.promise);
    const wrapper = mountSection();
    await flushPromises();
    expect(isLoading(wrapper)).toBe(true);
    expect(hasEmptyTip(wrapper)).toBe(false);

    // 折叠动画期间内容仍可见，此时尚未确认有无文档
    await togglePanel(wrapper, false);
    expect(isLoading(wrapper)).toBe(false);
    expect(hasEmptyTip(wrapper)).toBe(false);

    pendingDoc.resolve({ content: '# 迟到的指引' });
    await flushPromises();
    expect(wrapper.text()).not.toContain('迟到的指引');
  });

  it('文档为空或获取失败时展示空态', async () => {
    vi.mocked(getGatewaySDKDoc)
      .mockResolvedValueOnce({ content: '' })
      .mockResolvedValueOnce({ content: '# Java 指引' })
      .mockRejectedValueOnce(new RequestError(500, '服务异常'));
    const wrapper = mountSection();
    await flushPromises();
    expect(hasEmptyTip(wrapper)).toBe(true);

    await wrapper.setProps({ language: 'java' });
    await flushPromises();
    expect(hasEmptyTip(wrapper)).toBe(false);

    // 失败后清空上一个语言的文档，避免误当成当前语言的内容
    await wrapper.setProps({ language: 'python' });
    await flushPromises();
    expect(hasEmptyTip(wrapper)).toBe(true);
    expect(wrapper.text()).not.toContain('Java 指引');
  });
});
