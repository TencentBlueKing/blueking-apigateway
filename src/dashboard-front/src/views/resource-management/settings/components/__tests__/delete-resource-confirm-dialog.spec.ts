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

import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { checkDeleteReferences, bkuiStubs } = vi.hoisted(() => ({
  checkDeleteReferences: vi.fn(),
  bkuiStubs: {
    Dialog: {
      props: ['isShow', 'title', 'isLoading', 'width', 'quickClose', 'theme', 'headerAlign', 'footerAlign'],
      template: '<div class="dialog-stub" :data-header-align="headerAlign" :data-footer-align="footerAlign"><slot name="header" /><slot /><slot name="footer" /></div>',
    },
    Button: {
      props: ['disabled', 'loading', 'theme'],
      template: '<button :disabled="disabled"><slot /></button>',
    },
    Input: {
      props: ['modelValue', 'placeholder'],
      emits: ['update:modelValue'],
      template: '<input :value="modelValue" :placeholder="placeholder" @input="$emit(\'update:modelValue\', $event.target.value)" />',
    },
    Table: {
      props: ['columns', 'data'],
      template: '<table><tr v-for="(row, i) in data" :key="i"><td>{{ row.resource_name || row.name || \'\' }}</td></tr></table>',
    },
    Alert: {
      props: ['title'],
      template: '<div class="alert-stub">{{ title }}</div>',
    },
  },
}));

vi.mock('bkui-vue', () => ({
  Message: vi.fn(),
  Table: bkuiStubs.Table,
}));

vi.mock('@/services/source/gateway/resource', () => ({
  checkResourceDeleteMcpReferences: checkDeleteReferences,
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

import DeleteResourceConfirmDialog from '@/views/resource-management/settings/components/DeleteResourceConfirmDialog.vue';

const createReference = (resourceId: number, resourceName: string, serverId = 1) => ({
  resource_id: resourceId,
  resource_name: resourceName,
  tool_name: `${resourceName}_tool`,
  mcp_server: {
    id: serverId,
    name: `mcp-${serverId}`,
    title: `MCP Server ${serverId}`,
  },
  stage: {
    id: serverId,
    name: `stage-${serverId}`,
  },
});

const mountDialog = (props: {
  mode: 'single' | 'batch'
  resources: {
    id: number
    name: string
    path?: string
  }[]
}) => mount(DeleteResourceConfirmDialog, {
  props: {
    isShow: true,
    gatewayId: 10,
    ...props,
  },
  global: {
    stubs: {
      BkDialog: bkuiStubs.Dialog,
      BkButton: bkuiStubs.Button,
      BkInput: bkuiStubs.Input,
      BkAlert: bkuiStubs.Alert,
      BkTable: bkuiStubs.Table,
      AgIcon: {
        props: ['name', 'size', 'svg'],
        template: '<i class="ag-icon-stub" />',
      },
    },
  },
});

const getConfirmButton = (wrapper: ReturnType<typeof mountDialog>) => wrapper.findAll('button')[0];

describe('resource delete confirm dialog', () => {
  beforeEach(() => {
    checkDeleteReferences.mockReset();
    checkDeleteReferences.mockResolvedValue([]);
  });

  it('单删无 MCP 引用：预检后保持简短不可逆提示，可直接确认删除', async () => {
    const wrapper = mountDialog({
      mode: 'single',
      resources: [{
        id: 1,
        name: 'get_user',
        path: '/get_user',
      }],
    });
    await flushPromises();

    expect(checkDeleteReferences).toHaveBeenCalledWith(10, { ids: [1] });
    expect(wrapper.find('.simple-tip').text()).toContain('删除的任务将 无法撤回，请谨慎操作！');
    expect(wrapper.find('.danger-text').text()).toBe('无法撤回');
    expect(wrapper.find('input').exists()).toBe(false);

    const button = getConfirmButton(wrapper);
    expect(button.attributes('disabled')).toBeUndefined();
    await button.trigger('click');
    expect(wrapper.emitted('confirm')).toHaveLength(1);
  });

  it('单删有 MCP 引用：展示明细，输入资源名称后才可确认删除', async () => {
    checkDeleteReferences.mockResolvedValue([
      createReference(1, 'get_user'),
      createReference(1, 'get_user', 2),
    ]);
    const wrapper = mountDialog({
      mode: 'single',
      resources: [{
        id: 1,
        name: 'get_user',
        path: '/get_user',
      }],
    });
    await flushPromises();

    expect(wrapper.text()).toContain('该操作无法撤回，请输入资源名称 get_user 以确认');
    expect(wrapper.findAll('table tr')).toHaveLength(2);
    const button = getConfirmButton(wrapper);
    expect(button.attributes('disabled')).toBeDefined();

    const input = wrapper.find('input');
    await input.setValue('get_user_wrong');
    expect(getConfirmButton(wrapper).attributes('disabled')).toBeDefined();

    await input.setValue('get_user');
    expect(getConfirmButton(wrapper).attributes('disabled')).toBeUndefined();
    await getConfirmButton(wrapper).trigger('click');
    expect(wrapper.emitted('confirm')).toHaveLength(1);
  });

  it('批量删无 MCP 引用：展示资源清单与发布提示，可直接确认删除', async () => {
    const wrapper = mountDialog({
      mode: 'batch',
      resources: [
        {
          id: 1,
          name: 'get_user',
          path: '/get_user',
        },
        {
          id: 2,
          name: 'create_order',
          path: '/create_order',
        },
      ],
    });
    await flushPromises();

    expect(checkDeleteReferences).toHaveBeenCalledWith(10, { ids: [1, 2] });
    expect(wrapper.text()).toContain('确定删除以下 2 个资源？');
    expect(wrapper.findAll('table tr')).toHaveLength(2);
    expect(wrapper.find('table').attributes('border')).toBe('outer');
    expect(wrapper.find('.alert-stub').text()).toContain('删除资源后');
    expect(wrapper.find('input').exists()).toBe(false);

    await getConfirmButton(wrapper).trigger('click');
    expect(wrapper.emitted('confirm')).toHaveLength(1);
  });

  it('批量删涉及 MCP 引用：风险分区明细，输入「确认删除」后才可提交', async () => {
    checkDeleteReferences.mockResolvedValue([
      createReference(1, 'get_user'),
      createReference(1, 'get_user', 2),
    ]);
    const wrapper = mountDialog({
      mode: 'batch',
      resources: [
        {
          id: 1,
          name: 'get_user',
          path: '/get_user',
        },
        {
          id: 2,
          name: 'create_order',
          path: '/create_order',
        },
        {
          id: 3,
          name: 'list_apps',
          path: '/list_apps',
        },
      ],
    });
    await flushPromises();

    expect(wrapper.text()).toContain('未绑定 MCP 的资源（2 个，无关联风险）');
    expect(wrapper.text()).toContain('已绑定 MCP 的资源（1 个，存在关联风险）');
    expect(wrapper.text()).toContain('删除这些资源，会同步移除对应 MCP Server 内绑定的工具');
    expect(wrapper.findAll('table')).toHaveLength(2);
    expect(wrapper.findAll('table').every(table => table.attributes('border') === 'outer')).toBe(true);
    expect(getConfirmButton(wrapper).attributes('disabled')).toBeDefined();

    const input = wrapper.find('input');
    expect(input.attributes('placeholder')).toBe('请输入「确认删除」以继续');
    await input.setValue('确认删除');
    expect(getConfirmButton(wrapper).attributes('disabled')).toBeUndefined();
    await getConfirmButton(wrapper).trigger('click');
    expect(wrapper.emitted('confirm')).toHaveLength(1);
  });

  it('标题与操作按钮居中，危险确认复用统一警告图标', async () => {
    checkDeleteReferences.mockResolvedValue([createReference(1, 'get_user')]);
    const wrapper = mountDialog({
      mode: 'single',
      resources: [{
        id: 1,
        name: 'get_user',
      }],
    });
    await flushPromises();

    const dialog = wrapper.find('.dialog-stub');
    expect(dialog.attributes('data-header-align')).toBe('center');
    expect(dialog.attributes('data-footer-align')).toBe('center');
    expect(dialog.text()).toContain('确定删除资源 get_user ？');
    expect(wrapper.findAll('.ag-icon-stub')).toHaveLength(1);
  });

  it('点击取消关闭弹窗且不触发删除', async () => {
    const wrapper = mountDialog({
      mode: 'single',
      resources: [{
        id: 1,
        name: 'get_user',
      }],
    });
    await flushPromises();

    await wrapper.findAll('button')[1].trigger('click');
    expect(wrapper.emitted('update:isShow')?.[0]).toEqual([false]);
    expect(wrapper.emitted('confirm')).toBeUndefined();
  });
});
