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

import { defineComponent, h, nextTick, ref } from 'vue';
import { mount } from '@vue/test-utils';
import { afterEach, describe, expect, it } from 'vitest';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';
import { hideMarkdownTableTooltip } from '@/utils/markdown-table';

const createComponent = () => defineComponent({
  props: {
    html: {
      type: String,
      default: '',
    },
  },

  setup(props) {
    const rootRef = ref<HTMLElement | null>(null);
    useMarkdownTables(rootRef);
    return () => (props.html
      ? h('div', {
        ref: rootRef,
        class: 'ag-markdown-view',
        innerHTML: props.html,
      })
      : null);
  },
});

const flushRefresh = async () => {
  await nextTick();
  await nextTick();
};

const getTooltip = () => document.body.querySelector<HTMLElement>('.ag-markdown-table-tooltip');

afterEach(() => {
  hideMarkdownTableTooltip();
  document.body.innerHTML = '';
});

describe('hooks/use-markdown-tables', () => {
  it('挂载后增强表格，根节点清空时隐藏 tooltip 并销毁增强器', async () => {
    const wrapper = mount(createComponent(), {
      props: {
        html: '<table><tbody><tr><td><div class="ag-markdown-table-cell">long content</div></td></tr></tbody></table>',
      },
    });
    await flushRefresh();

    const cell = wrapper.find('.ag-markdown-table-cell').element as HTMLElement;
    Object.defineProperty(cell, 'scrollHeight', {
      configurable: true,
      value: 120,
    });
    Object.defineProperty(cell, 'clientHeight', {
      configurable: true,
      value: 40,
    });
    cell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    expect(getTooltip()?.style.display).toBe('block');

    await wrapper.setProps({ html: '' });
    await flushRefresh();
    expect(getTooltip()?.style.display).toBe('none');

    wrapper.unmount();
  });

  it('组件卸载时清理 tooltip 与事件监听', async () => {
    const wrapper = mount(createComponent(), {
      props: {
        html: '<table><tbody><tr><td><div class="ag-markdown-table-cell">long content</div></td></tr></tbody></table>',
      },
    });
    await flushRefresh();

    const cell = wrapper.find('.ag-markdown-table-cell').element as HTMLElement;
    Object.defineProperty(cell, 'scrollHeight', {
      configurable: true,
      value: 120,
    });
    Object.defineProperty(cell, 'clientHeight', {
      configurable: true,
      value: 40,
    });
    cell.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    expect(getTooltip()?.style.display).toBe('block');

    wrapper.unmount();
    expect(getTooltip()?.style.display).toBe('none');
  });
});
