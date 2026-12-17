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

import { defineComponent } from 'vue';
import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import type { IMCPSelections, IMCPTabType } from '@/types/mcp-server';

vi.mock('@/locales', () => ({
  t: (key: string, params?: Record<string, string | number>) => {
    if (!params) return key;
    return key.replace(/\{(\w+)\}/g, (_match, name) => String(params[name] ?? ''));
  },
}));

vi.mock('bkui-vue', () => ({
  Tag: {
    name: 'BkTag',
    props: ['theme'],
    template: '<span class="tag-stub" :data-theme="theme"><slot /></span>',
  },
}));

vi.mock('@/components/base/ag-table-empty/Index.vue', () => ({
  default: {
    name: 'AgTableEmpty',
    template: '<div class="empty-stub" />',
  },
}));

import McpSelectionPreview from '../McpSelectionPreview.vue';

const AgIconStub = defineComponent({
  name: 'AgIcon',

  props: {
    name: {
      type: String,
      default: '',
    },

    size: {
      type: [String, Number],
      default: '',
    },
  },

  template: '<i class="icon-stub" :data-name="name" @click="$emit(\'click\')"><slot /></i>',
});

const mountPreview = (props: {
  activeTab?: IMCPTabType
  selections?: IMCPSelections[]
  isEnabledOAuth?: boolean
  previewWidth?: string
  previewListStyle?: Record<string, string>
} = {}) => mount(McpSelectionPreview, {
  props: {
    activeTab: 'tool',
    selections: [],
    isEnabledOAuth: false,
    previewWidth: '300px',
    previewListStyle: {
      maxHeight: '200px',
    },
    ...props,
  },
  global: {
    directives: {
      'bk-tooltips': {},
    },
    components: {
      AgIcon: AgIconStub,
    },
    stubs: {
      BkButton: {
        name: 'BkButton',
        props: ['disabled', 'text', 'theme'],
        emits: ['click'],
        template: '<button type="button" :disabled="disabled" @click="$emit(\'click\')"><slot /></button>',
      },
    },
  },
});

describe('views/mcp-server/components/McpSelectionPreview', () => {
  it('工具预览展示别名、OAuth 鉴权标签以及宽高样式', () => {
    const selection = {
      id: 1,
      name: 'get_user',
      tool_name: 'getUser',
      contexts: {
        resource_auth: {
          config: JSON.stringify({
            auth_verified_required: true,
            app_verified_required: true,
          }),
        },
      },
    } as unknown as IMCPSelections;
    const wrapper = mountPreview({
      selections: [selection],
      isEnabledOAuth: true,
    });

    expect(wrapper.element.style.width).toBe('300px');
    expect((wrapper.get('.result-preview-list').element as HTMLElement).style.maxHeight).toBe('200px');
    expect(wrapper.get('.list-item .name').text()).toBe('getUser');
    expect(wrapper.findAll('.tag-stub').map(tag => tag.text())).toEqual([
      '用户态',
      '应用态',
      '风险',
    ]);
    expect(wrapper.findAll('.tag-stub').map(tag => tag.attributes('data-theme'))).toEqual([
      'info',
      'warning',
      'danger',
    ]);

    const deleteIcon = wrapper.get('.icon-stub[data-name="icon-close"]');
    return deleteIcon.trigger('click').then(() => {
      expect(wrapper.emitted('remove')?.[0]).toEqual([selection]);
    });
  });

  it('Prompt 预览展示公开/私有标签，点击清空触发 clear', async () => {
    const privatePrompt = {
      id: 2,
      name: 'private_prompt',
      is_public: false,
    } as IMCPSelections;
    const publicPrompt = {
      id: 3,
      name: 'public_prompt',
      is_public: true,
    } as IMCPSelections;
    const wrapper = mountPreview({
      activeTab: 'prompt',
      selections: [privatePrompt, publicPrompt],
      isEnabledOAuth: true,
    });

    expect(wrapper.findAll('.list-item')).toHaveLength(2);
    expect(wrapper.findAll('.tag-stub').map(tag => tag.text())).toEqual(['私有', '公开']);

    await wrapper.get('button').trigger('click');
    expect(wrapper.emitted('clear')).toHaveLength(1);
  });

  it('未选择任何项时展示空态且禁用清空按钮', () => {
    const wrapper = mountPreview();

    expect(wrapper.find('.empty-stub').exists()).toBe(true);
    expect(wrapper.find('.result-preview-list').exists()).toBe(false);
    expect((wrapper.get('button').element as HTMLButtonElement).disabled).toBe(true);
  });
});
