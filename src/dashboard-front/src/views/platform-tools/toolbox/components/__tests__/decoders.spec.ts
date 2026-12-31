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

import { enableAutoUnmount, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import Base64Decoder from '../Base64Decoder.vue';
import UrlDecoder from '../UrlDecoder.vue';

vi.mock('@/utils/highlight', () => ({
  highlightCode: (value: string) => value,
}));

vi.mock('@/utils/copy', () => ({
  copy: vi.fn(),
}));

enableAutoUnmount(afterEach);

const mountDecoder = (component: typeof Base64Decoder | typeof UrlDecoder) => mount(component, {
  global: {
    plugins: [i18n],
    directives: {
      'bk-xss-html': (el: HTMLElement, binding: { value?: string }) => {
        el.textContent = binding.value ?? '';
      },
    },
    stubs: {
      AgIcon: true,
      BkButton: {
        emits: ['click'],
        template: '<button type="button" @click="$emit(\'click\')"><slot /></button>',
      },
      BkInput: {
        props: ['modelValue'],
        emits: ['update:modelValue'],
        template: '<textarea :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
      },
    },
  },
});

const clickButton = async (wrapper: ReturnType<typeof mountDecoder>, label: string) => {
  const button = wrapper.findAll('button').find(item => item.text().trim() === label);
  if (!button) {
    throw new Error(`未找到按钮: ${label}`);
  }
  await button.trigger('click');
};

describe('工具箱编解码组件', () => {
  it('Base64Decoder 支持 URL 安全编解码，非法编码在界面提示转化失败且不输出 console.error', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const wrapper = mountDecoder(Base64Decoder);

    await wrapper.get('textarea').setValue('蓝鲸 API');
    await clickButton(wrapper, '编码');
    const encoded = wrapper.get('.decode-result').text().trim();
    expect(encoded).toBe('6JOd6bK4IEFQSQ');

    await wrapper.get('textarea').setValue(encoded);
    await clickButton(wrapper, '解码');
    expect(wrapper.get('.decode-result').text().trim()).toBe('蓝鲸 API');

    await wrapper.get('textarea').setValue('!!!');
    await clickButton(wrapper, '解码');
    expect(wrapper.get('.decode-result').text()).toContain('转化失败');
    expect(errorSpy).not.toHaveBeenCalled();
  });

  it('UrlDecoder 支持 URL 编解码，非法编码在界面提示转化失败且不输出 console.error', async () => {
    const errorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const wrapper = mountDecoder(UrlDecoder);

    await wrapper.get('textarea').setValue('hello 蓝鲸!');
    await clickButton(wrapper, '编码');
    const encoded = wrapper.get('.decode-result').text().trim();
    expect(encoded).toBe('hello%20%E8%93%9D%E9%B2%B8%21');

    await wrapper.get('textarea').setValue(encoded);
    await clickButton(wrapper, '解码');
    expect(wrapper.get('.decode-result').text().trim()).toBe('hello 蓝鲸!');

    await wrapper.get('textarea').setValue('%E0%A4%A');
    await clickButton(wrapper, '解码');
    expect(wrapper.get('.decode-result').text()).toContain('转化失败');
    expect(errorSpy).not.toHaveBeenCalled();
  });
});
