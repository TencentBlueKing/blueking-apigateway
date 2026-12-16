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

import { type VNodeChild, defineComponent, h } from 'vue';
import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import type { IBaseTableRow, ValueRenderType } from '../types';

vi.mock('../components/GenericTable.vue', () => ({
  default: defineComponent({
    name: 'GenericTableStub',

    props: {
      valueRender: {
        type: Function,
        required: true,
      },
    },

    setup(props) {
      const render = props.valueRender as ValueRenderType;
      const sampleRow: IBaseTableRow = {
        key: 'payload',
        value: '<img src="x" onerror="window.__xss=1">\n<script>window.__xss=2</script>',
      };
      return () => h('div', { class: 'cell-host' }, [render({ row: sampleRow }) as VNodeChild]);
    },
  }),
}));

import ConfigDisplay from '../Index.vue';

describe('components/plugin/plugin-manage/config-display', () => {
  it('多行字符串配置值通过安全文本节点渲染在 <pre> 中，不解析恶意 HTML 标签', () => {
    const wrapper = mount(ConfigDisplay, {
      props: {
        plugin: {
          code: 'custom-generic-plugin',
          config_id: 1,
          name: 'custom-generic-plugin',
          config: {},
        },
      },
    });

    const pre = wrapper.find('pre.multi-line-table-cell-pre');
    expect(pre.exists()).toBe(true);
    expect(pre.find('img').exists()).toBe(false);
    expect(pre.find('script').exists()).toBe(false);
    expect(pre.text()).toBe('<img src="x" onerror="window.__xss=1">\n<script>window.__xss=2</script>');
  });
});
