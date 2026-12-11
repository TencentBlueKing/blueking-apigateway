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

/* eslint-disable vue/one-component-per-file -- 测试宿主和组件存根共用同一组接口模拟。 */
import { type PropType, defineComponent, h, ref, watch } from 'vue';
import { createPinia } from 'pinia';
import { createMemoryHistory, createRouter, useRoute } from 'vue-router';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Message } from 'bkui-vue';
import { createApiTest } from '@/services/source/gateway/api-test';
import { getReleasedResourceSchema, getReleasedStageResources } from '@/services/source/gateway/release';
import { getStageList } from '@/services/source/gateway/stage';
import type { IAPITestOutput } from '@/services/types/gateway/api-test';
import type { IReleaseResourceSchemaOutput, IResourceListOutput } from '@/services/types/gateway/release';
import type { IStageListOutput } from '@/services/types/gateway/stage';
import type { IPayloadRowInput, IRequestRecordRow } from '../types';
import OnlineDebugging from '../Index.vue';

const { validateRows } = vi.hoisted(() => ({ validateRows: vi.fn<() => Promise<boolean>>() }));

vi.mock('@/services/source/gateway/api-test', () => ({ createApiTest: vi.fn() }));
vi.mock('@/services/source/gateway/stage', () => ({ getStageList: vi.fn() }));
vi.mock('@/services/source/gateway/release', () => ({
  getReleasedResourceSchema: vi.fn(),
  getReleasedStageResources: vi.fn(),
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({ t: (key: string) => key }),
}));

vi.mock('bkui-vue', async importOriginal => ({
  ...await importOriginal<typeof import('bkui-vue')>(),
  Message: vi.fn(),
}));

vi.mock('@/views/online-debugging/components/Top.vue', () => ({
  default: defineComponent({
    name: 'Top',
    template: '<div />',
  }),
}));

vi.mock('@/views/online-debugging/components/Doc.vue', () => ({
  default: { template: '<div />' },
}));

vi.mock('@/views/online-debugging/components/ResponseContent.vue', () => ({
  default: defineComponent({
    props: {
      res: {
        type: Object as PropType<IAPITestOutput>,
        default: undefined,
      },
    },

    setup: (props, { expose }) => {
      expose({ setInit: vi.fn() });
      return () => h('output', { 'data-test': 'response' }, props.res?.body);
    },
  }),
}));

vi.mock('@/components/base/ag-code-editor/Index.vue', () => ({
  default: defineComponent({
    props: {
      modelValue: {
        type: String,
        default: '',
      },
    },

    emits: ['update:modelValue'],

    setup: (props, { emit, expose }) => {
      expose({ setValue: vi.fn() });
      return () => h('textarea', {
        'data-test': 'body',
        'value': props.modelValue,
        'onInput': (event: Event) => emit('update:modelValue', (event.target as HTMLTextAreaElement).value),
      });
    },
  }),
}));

vi.mock('@/views/online-debugging/components/EditTable.vue', () => ({
  default: defineComponent({
    inheritAttrs: false,

    props: {
      list: {
        type: Array as PropType<IPayloadRowInput[]>,
        default: () => [],
      },
    },

    setup: (props, { expose }) => {
      const rows = ref<{
        name: string
        value: string
      }[]>([]);
      watch(
        () => props.list,
        (list) => {
          rows.value = list.map(row => ({
            name: row.name,
            value: row.value ?? '',
          }));
        },
        { immediate: true },
      );
      expose({
        getTableData: () => rows.value,
        validate: validateRows,
      });
      return () => rows.value.map(row => h('input', {
        'key': row.name,
        'data-field': row.name,
        'value': row.value,
        'onInput': (event: Event) => {
          row.value = (event.target as HTMLInputElement).value;
        },
      }));
    },
  }),
}));

const stageOption = (id: number, name: string): IStageListOutput => ({
  id,
  name,
  description: null,
  description_en: null,
  status: 1,
  created_time: null,
  release: {
    status: 'success',
    created_time: '',
    created_by: '',
  },
  resource_version: {
    id: 1,
    version: '1.0.0',
    schema_version: '',
  },
  publish_id: 1,
  publish_version: '',
  publish_validate_msg: '',
  new_resource_version: '',
});

const resource = (id: number, name: string, method = 'POST'): IResourceListOutput => ({
  id,
  name,
  method,
  description: '',
  path: '/example',
  verified_user_required: false,
  verified_app_required: false,
  resource_perm_required: false,
  is_public: true,
  labels: [],
});

const schema = (id: number, body: object = {}): IReleaseResourceSchemaOutput => ({
  resource_id: id,
  body_example: body,
  parameter_schema: [
    {
      name: 'X-Test',
      in: 'header',
    },
    {
      name: 'tag',
      in: 'query',
    },
  ],
  response_schema: {},
});

const response = (body: string): IAPITestOutput => ({
  status_code: 200,
  proxy_time: 1,
  size: body.length,
  body,
  headers: {},
});

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((resolvePromise) => {
    resolve = resolvePromise;
  });
  return {
    promise,
    resolve,
  };
};

const mountDebugging = async (path = '/1/online-debugging') => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{
      path: '/:id/online-debugging',
      name: 'OnlineDebugging',
      component: OnlineDebugging,
    }],
  });
  const Host = defineComponent({
    setup() {
      const route = useRoute();
      return () => h(OnlineDebugging, {
        key: String(route.params.id),
        gatewayId: Number(route.params.id),
      });
    },
  });
  await router.push(path);
  const wrapper = mount(Host, {
    global: {
      plugins: [createPinia(), router],
      directives: {
        'bk-xss-html': (el: HTMLElement, { value }) => {
          el.textContent = value;
        },
        'bk-tooltips': {},
      },
      stubs: {
        AgIcon: { template: '<span><slot /></span>' },
        AgSideslider: true,
        BkAlert: true,
        BkButton: { template: '<button type="button"><slot /></button>' },
        BkCollapse: { template: '<div><slot /></div>' },
        BkCollapsePanel: { template: '<div><slot /><slot name="content" /></div>' },
        BkDialog: true,
        BkDropdown: { template: '<div><slot /><slot name="content" /></div>' },
        BkDropdownMenu: { template: '<div><slot /></div>' },
        BkDropdownItem: { template: '<button type="button"><slot /></button>' },
        BkException: true,
        BkForm: true,
        BkFormItem: true,
        BkInput: true,
        BkOption: {
          props: ['id', 'name'],
          template: '<option :value="id">{{ name }}</option>',
        },
        BkOptionGroup: { template: '<optgroup><slot /></optgroup>' },
        BkPopConfirm: { template: '<div><slot name="trigger" /><slot /></div>' },
        BkRadioGroup: true,
        BkRadioButton: true,
        BkResizeLayout: { template: '<div><div class="bk-resize-layout-aside"><slot name="aside" /></div><slot name="main" /></div>' },
        BkSelect: {
          props: ['modelValue', 'prefix'],
          emits: ['update:modelValue'],
          template: '<select :value="modelValue" @change="$emit(\'update:modelValue\', Number($event.target.value))"><slot /></select>',
        },
        BkTab: { template: '<div><slot /></div>' },
        BkTable: true,
        BkTabPanel: { template: '<div><slot /></div>' },
        BkTag: { template: '<span><slot /></span>' },
      },
    },
  });

  await flushPromises();
  return {
    wrapper,
    router,
    body: () => wrapper.get<HTMLTextAreaElement>('[data-test="body"]'),
    header: () => wrapper.get<HTMLInputElement>('[data-field="X-Test"]'),
    query: () => wrapper.get<HTMLInputElement>('[data-field="tag"]'),
    shownResponse: () => wrapper.get('[data-test="response"]').text(),
    sendButton: () => wrapper.get<HTMLButtonElement>('.request-source-path button'),
    retryHistory: (gatewayId: number, resourceName: string, body: string) => {
      const row: IRequestRecordRow = {
        id: 1,
        created_time: null,
        gateway_id: gatewayId,
        resource_name: resourceName,
        request: { body },
        response: {},
      };
      wrapper.getComponent({ name: 'Top' }).vm.$emit('retry', row);
      return flushPromises();
    },
    selectStage: (id: number) => wrapper.get('select.stage-select').setValue(String(id)),
    selectResource: async (name: string) => {
      const entry = wrapper.findAll('.component-list li').find(item => item.text().includes(name));
      if (!entry) throw new Error(name);
      await entry.trigger('click');
      await flushPromises();
    },
  };
};

enableAutoUnmount(afterEach);

describe('在线调试草稿与响应范围', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(getStageList).mockImplementation(async gatewayId => (
      gatewayId === 1
        ? [stageOption(11, 'test'), stageOption(12, 'prod')]
        : [stageOption(21, 'test')]
    ));
    vi.mocked(getReleasedStageResources).mockImplementation(async (gatewayId, stageId) => (
      gatewayId === 1
        ? [resource(101, 'shared', stageId === 12 ? 'PUT' : 'POST'), ...(stageId === 11 ? [resource(102, 'secondary')] : [])]
        : [resource(201, 'shared')]
    ));
    vi.mocked(getReleasedResourceSchema).mockImplementation(async (_gatewayId, _stageId, id) => schema(id));
    vi.mocked(createApiTest).mockResolvedValue(response('done'));
    validateRows.mockResolvedValue(true);
  });

  it('切换网关时保存当前草稿，迟到响应只在原网关恢复', async () => {
    const original = createDeferred<IAPITestOutput>();
    const other = createDeferred<IAPITestOutput>();
    vi.mocked(createApiTest).mockReturnValueOnce(original.promise).mockReturnValueOnce(other.promise);
    const page = await mountDebugging();
    const draft = '  {"gateway": 1}\n';
    await page.body().setValue(draft);
    await page.header().setValue('original header');
    await page.query().setValue('original query');
    await page.sendButton().trigger('click');
    await flushPromises();
    expect(createApiTest).toHaveBeenNthCalledWith(1, 1, expect.objectContaining({
      stage_id: 11,
      resource_id: 101,
      body: draft,
    }));

    await page.router.push('/2/online-debugging');
    await flushPromises();
    expect(page.body().element.value).toBe('{}');
    expect(page.header().element.value).toBe('');
    expect(page.query().element.value).toBe('');
    await page.sendButton().trigger('click');
    await flushPromises();
    expect(createApiTest).toHaveBeenNthCalledWith(2, 2, expect.objectContaining({
      stage_id: 21,
      resource_id: 201,
      body: '{}',
      headers: { 'X-Test': '' },
      query_params: { tag: '' },
    }));

    original.resolve(response('gateway 1 response'));
    await flushPromises();
    expect(page.shownResponse()).toBe('');
    expect(page.sendButton().element.disabled).toBe(true);
    other.resolve(response('gateway 2 response'));
    await flushPromises();
    expect(page.shownResponse()).toBe('gateway 2 response');

    await page.router.push('/1/online-debugging');
    await flushPromises();
    expect(page.body().element.value).toBe(draft);
    expect(page.header().element.value).toBe('original header');
    expect(page.query().element.value).toBe('original query');
    expect(page.shownResponse()).toBe('gateway 1 response');
  });

  it('同网关跨环境时以已发布资源和新环境为准，返回可恢复原草稿', async () => {
    const page = await mountDebugging();
    await page.selectResource('secondary');
    await page.selectResource('shared');
    await page.body().setValue('test draft');
    await page.sendButton().trigger('click');
    await flushPromises();
    expect(page.shownResponse()).toBe('done');

    await page.selectStage(12);
    await flushPromises();
    expect(page.wrapper.get('.resource-list').text()).toBe('shared');
    expect(page.body().element.value).toBe('{}');
    expect(page.shownResponse()).toBe('');
    await page.body().setValue('prod draft');
    await page.sendButton().trigger('click');
    await flushPromises();
    expect(createApiTest).toHaveBeenLastCalledWith(1, expect.objectContaining({
      stage_id: 12,
      resource_id: 101,
      method: 'PUT',
      body: 'prod draft',
    }));

    await page.wrapper.get('.resource-list .icon-close').trigger('click');
    await page.selectStage(11);
    await flushPromises();
    expect(page.body().element.value).toBe('test draft');
    expect(page.shownResponse()).toBe('done');
  });

  it('同环境切换标签时只恢复对应草稿和响应', async () => {
    const pending = createDeferred<IAPITestOutput>();
    vi.mocked(createApiTest).mockReturnValueOnce(pending.promise);
    const page = await mountDebugging();
    await page.body().setValue('first draft');
    await page.sendButton().trigger('click');
    await flushPromises();

    await page.selectResource('secondary');
    expect(page.body().element.value).toBe('{}');
    await page.body().setValue('second draft');
    pending.resolve(response('first response'));
    await flushPromises();
    expect(page.shownResponse()).toBe('');

    const tabs = () => page.wrapper.findAll('.resource-list .name');
    await tabs()[0].trigger('click');
    expect(page.body().element.value).toBe('first draft');
    expect(page.shownResponse()).toBe('first response');
    await tabs()[1].trigger('click');
    expect(page.body().element.value).toBe('second draft');
    expect(page.shownResponse()).toBe('');
  });

  it('关闭并重开同一标签后不接收该标签关闭前的响应', async () => {
    const pending = createDeferred<IAPITestOutput>();
    vi.mocked(createApiTest).mockReturnValueOnce(pending.promise);
    const page = await mountDebugging();
    await page.body().setValue('discarded draft');
    await page.sendButton().trigger('click');
    await flushPromises();
    await page.wrapper.get('.resource-list .icon-close').trigger('click');

    await page.selectResource('shared');
    expect(page.body().element.value).toBe('{}');
    await page.sendButton().trigger('click');
    await flushPromises();
    pending.resolve(response('obsolete response'));
    await flushPromises();
    expect(page.shownResponse()).toBe('done');
  });

  it.each([
    {
      scenario: '当前环境缺少资源',
      gatewayId: 1,
      resourceName: 'missing',
    },
    {
      scenario: '记录属于另一网关',
      gatewayId: 2,
      resourceName: 'shared',
    },
  ])('无法重试历史记录时给出提示并保留当前草稿（$scenario）', async ({ gatewayId, resourceName }) => {
    const page = await mountDebugging();
    await page.body().setValue('current draft');

    await page.retryHistory(gatewayId, resourceName, 'history payload');

    expect(Message).toHaveBeenCalledExactlyOnceWith({
      theme: 'warning',
      message: '当前环境找不到该资源，无法重试',
    });
    expect(page.body().element.value).toBe('current draft');
    expect(createApiTest).not.toHaveBeenCalled();
  });

  it('回填同一资源的历史草稿后，旧响应不会影响新请求', async () => {
    const original = createDeferred<IAPITestOutput>();
    const retry = createDeferred<IAPITestOutput>();
    vi.mocked(createApiTest).mockReturnValueOnce(original.promise).mockReturnValueOnce(retry.promise);
    const page = await mountDebugging();
    await page.sendButton().trigger('click');
    await flushPromises();
    expect(page.sendButton().element.disabled).toBe(true);

    const draft = '{"source":"history"}';
    await page.retryHistory(1, 'shared', draft);
    expect(page.body().element.value).toBe(draft);
    expect(page.sendButton().element.disabled).toBe(false);
    await page.sendButton().trigger('click');
    await flushPromises();
    expect(createApiTest).toHaveBeenNthCalledWith(2, 1, expect.objectContaining({
      stage_id: 11,
      resource_id: 101,
      body: draft,
    }));

    original.resolve(response('old response'));
    await flushPromises();
    expect(page.shownResponse()).toBe('');
    expect(page.sendButton().element.disabled).toBe(true);
    retry.resolve(response('retry response'));
    await flushPromises();
    expect(page.shownResponse()).toBe('retry response');
    expect(page.sendButton().element.disabled).toBe(false);
  });

  it('切换环境后丢弃迟到的资源列表与参数示例', async () => {
    const originalSchema = createDeferred<IReleaseResourceSchemaOutput>();
    const prodResources = createDeferred<IResourceListOutput[]>();
    vi.mocked(getReleasedResourceSchema).mockReturnValueOnce(originalSchema.promise);
    const page = await mountDebugging();
    expect(page.sendButton().element.disabled).toBe(true);

    vi.mocked(getReleasedStageResources).mockReturnValueOnce(prodResources.promise);
    await page.selectStage(12);
    expect(page.sendButton().element.disabled).toBe(true);
    expect(page.wrapper.findAll('.resource-list .name')).toHaveLength(0);
    await page.selectStage(11);
    await flushPromises();
    await page.body().setValue('current draft');

    prodResources.resolve([resource(103, 'obsolete')]);
    originalSchema.resolve(schema(101, { obsolete: true }));
    await flushPromises();
    expect(page.wrapper.get('.resource-list').text()).toBe('shared');
    expect(page.body().element.value).toBe('current draft');
  });

  it('另一环境的资源列表还在加载时切回原环境，恢复已打开的标签和选中资源', async () => {
    const prodResources = createDeferred<IResourceListOutput[]>();
    const page = await mountDebugging();
    const tabNames = () => page.wrapper.findAll('.resource-list .name').map(tab => tab.text());
    const selectedTab = () => page.wrapper.get('.resource-list .name.active').text();
    const draft = '{"resource":"secondary"}';

    await page.selectResource('secondary');
    expect(tabNames()).toEqual(['shared', 'secondary']);
    expect(selectedTab()).toBe('secondary');
    await page.body().setValue(draft);
    await page.sendButton().trigger('click');
    await flushPromises();
    expect(page.shownResponse()).toBe('done');

    vi.mocked(getReleasedStageResources).mockReturnValueOnce(prodResources.promise);
    await page.selectStage(12);
    expect(getReleasedStageResources).toHaveBeenLastCalledWith(1, 12, expect.any(Object));
    expect(tabNames()).toEqual([]);

    await page.selectStage(11);
    await flushPromises();
    expect(tabNames()).toEqual(['shared', 'secondary']);
    expect(selectedTab()).toBe('secondary');
    expect(page.body().element.value).toBe(draft);
    expect(page.shownResponse()).toBe('done');

    prodResources.resolve([resource(103, 'prod-only')]);
    await flushPromises();
    expect(tabNames()).toEqual(['shared', 'secondary']);
    expect(selectedTab()).toBe('secondary');
    expect(page.wrapper.find('.component-list [title="prod-only"]').exists()).toBe(false);
  });

  it('表单校验完成时已切换资源，不发送原点击对应的请求', async () => {
    const validation = createDeferred<boolean>();
    validateRows.mockReturnValueOnce(validation.promise);
    const page = await mountDebugging();
    await page.sendButton().trigger('click');
    await flushPromises();
    await page.selectResource('secondary');

    validation.resolve(true);
    await flushPromises();
    expect(createApiTest).not.toHaveBeenCalled();
    await page.sendButton().trigger('click');
    await flushPromises();
    expect(createApiTest).toHaveBeenCalledWith(1, expect.objectContaining({
      stage_id: 11,
      resource_id: 102,
    }));
  });

  it('从带环境参数的地址进入时直接读取指定环境', async () => {
    const page = await mountDebugging('/1/online-debugging?stage_id=12');
    expect(getReleasedStageResources).toHaveBeenCalledExactlyOnceWith(1, 12, expect.any(Object));
    expect(page.router.currentRoute.value.query.stage_id).toBeUndefined();
  });
});
