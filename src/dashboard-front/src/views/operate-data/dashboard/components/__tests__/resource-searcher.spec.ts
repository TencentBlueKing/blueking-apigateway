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

import { defineComponent, h, nextTick } from 'vue';
import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

vi.mock('vue-i18n', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-i18n')>();
  return {
    ...actual,
    useI18n: () => ({ t: (key: string) => key }),
  };
});

import ResourceSearcher from '../ResourceSearcher.vue';

interface IOptionItem {
  id: number
  name: string
  path: string
}

const BkSelectStub = defineComponent({
  name: 'BkSelect',

  props: {
    list: {
      type: Array,
      default: () => [],
    },

    filterOption: {
      type: Function,
      default: undefined,
    },
  },

  setup(props, { slots }) {
    return () => h(
      'div',
      { class: 'bk-select-stub' },
      (props.list as IOptionItem[]).map(item =>
        h('div', { class: 'option-item' }, slots.optionRender?.({ item })),
      ),
    );
  },
});

describe('operate-data/dashboard/components/ResourceSearcher', () => {
  const resources: IOptionItem[] = [
    {
      id: 1,
      name: 'get_user_[v1]',
      path: '/api/v1/users/{id}(a+b)?.*\\',
    },
    {
      id: 2,
      name: 'list_orders',
      path: '/api/v1/orders',
    },
  ];

  const mountSearcher = () => mount(ResourceSearcher, {
    props: { list: resources },
    global: {
      stubs: {
        BkSelect: BkSelectStub,
      },
      directives: {
        'bk-tooltips': {},
        'bk-xss-html': (el, binding) => {
          // 测试桩直接输出高亮字符串供断言验证，不依赖运行时 XSS 指令插件
          el.textContent = String(binding.value ?? '');
        },
      },
    },
  });

  it('搜索词含正则元字符或未闭合语法字符时不抛出 SyntaxError 且仅按字面量高亮', async () => {
    const wrapper = mountSearcher();
    const filterOption = wrapper.findComponent(BkSelectStub).props('filterOption') as (
      searchValue: string,
      option: { name?: string },
    ) => boolean;

    // 1. 未闭合方括号 [ 不抛 SyntaxError，并精确高亮字面量 [
    expect(filterOption('[v1', resources[0])).toBe(true);
    expect(filterOption('[v1', resources[1])).toBe(false);
    await nextTick();
    expect(wrapper.findAll('.option-item')[0].find('strong').text()).toBe('get_user_<em class="keyword">[v1</em>]');
    expect(wrapper.findAll('.option-item')[1].find('strong').text()).toBe('list_orders');

    // 2. 通配符 .* 与反斜杠 \ 按字面量匹配，不应误高亮普通路径
    expect(filterOption('.*\\', resources[0])).toBe(true);
    expect(filterOption('.*\\', resources[1])).toBe(false);
    await nextTick();
    expect(wrapper.findAll('.option-item')[0].find('.path').text()).toBe(
      '/api/v1/users/{id}(a+b)?<em class="keyword">.*\\</em>',
    );
    expect(wrapper.findAll('.option-item')[1].find('.path').text()).toBe('/api/v1/orders');

    // 3. 含未闭合括号和量词的输入同样安全高亮
    expect(filterOption('(a+b', resources[0])).toBe(true);
    await nextTick();
    expect(wrapper.findAll('.option-item')[0].find('.path').text()).toBe(
      '/api/v1/users/{id}<em class="keyword">(a+b</em>)?.*\\',
    );
  });
});
