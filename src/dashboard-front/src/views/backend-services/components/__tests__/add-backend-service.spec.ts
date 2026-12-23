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

/* eslint-disable vue/one-component-per-file -- Unit tests use inline stub and host components. */
import { defineComponent, h, ref } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const {
  createBackendServiceMock,
  getBackendServiceDetailMock,
  getStageListMock,
  updateBackendServiceMock,
} = vi.hoisted(() => ({
  createBackendServiceMock: vi.fn(),
  getBackendServiceDetailMock: vi.fn(),
  getStageListMock: vi.fn(),
  updateBackendServiceMock: vi.fn(),
}));

vi.mock('bkui-vue', () => ({
  Message: vi.fn(),
  Form: defineComponent({
    name: 'BkForm',

    setup(_props, { slots }) {
      return () => h('form', slots.default?.());
    },
  }),
  Input: defineComponent({
    name: 'BkInput',

    setup() {
      return () => h('input');
    },
  }),
}));

vi.mock('bkui-vue/lib/icon', () => ({
  AngleUpFill: defineComponent({
    name: 'AngleUpFill',

    setup() {
      return () => h('i');
    },
  }),
}));

vi.mock('@/stores/useGateway', () => ({
  useGateway: () => ({
    apigwId: 1,
    isProgrammableGateway: false,
  }),
}));

vi.mock('@/stores/useFeatureFlag', () => ({
  useFeatureFlag: () => ({
    flags: {
      ENABLE_HEALTH_CHECK: false,
    },
  }),
}));

vi.mock('@/services/source/gateway/stage', () => ({
  getStageList: getStageListMock,
}));

vi.mock('@/services/source/gateway/backend', () => ({
  createBackendService: createBackendServiceMock,
  getBackendServiceDetail: getBackendServiceDetailMock,
  updateBackendService: updateBackendServiceMock,
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

import AddBackendService from '../AddBackendService.vue';

interface IStageStub {
  id: number
  name: string
  description: string
  publish_id: number
}

interface IDeferred<T> {
  promise: Promise<T>
  resolve: (value: T) => void
}

const createDeferred = <T>(): IDeferred<T> => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return {
    promise,
    resolve,
  };
};

describe('views/backend-services/components/AddBackendService', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    getStageListMock.mockReset();
    getBackendServiceDetailMock.mockReset();
    createBackendServiceMock.mockReset();
    updateBackendServiceMock.mockReset();
  });

  it('首次点击编辑同步传入 targetId 时，即使 editId prop 尚未刷新也一次请求详情并打开抽屉', async () => {
    const stageDeferred = createDeferred<IStageStub[]>();
    getStageListMock.mockReturnValue(stageDeferred.promise);
    getBackendServiceDetailMock.mockResolvedValue({
      id: 42,
      name: 'svc-a',
      description: 'desc',
      kind: 'standard',
      configs: [
        {
          stage: {
            id: 1,
            name: 'prod',
          },
          timeout: 30,
          loadbalance: 'roundrobin',
          hosts: [
            {
              scheme: 'http',
              host: 'example.com',
              weight: 100,
            },
          ],
        },
      ],
    });

    const editId = ref<number | undefined>(undefined);
    const sliderRef = ref<{ show: (targetId?: number) => Promise<void> } | null>(null);

    const Host = defineComponent({
      name: 'BackendServiceHost',

      setup() {
        return () => h(AddBackendService, {
          ref: sliderRef,
          editId: editId.value,
          base: {
            name: 'svc-a',
            description: 'desc',
          },
        });
      },
    });

    const wrapper = mount(Host, {
      global: {
        plugins: [createPinia()],
        stubs: {
          AgIcon: true,
          AgSideslider: {
            props: ['modelValue'],
            template: '<div data-test="ag-sideslider" :data-show="String(modelValue)"><slot name="header" /><slot /></div>',
          },
          BkAlert: true,
          BkButton: true,
          BkCollapse: true,
          BkCollapsePanel: true,
          BkDialog: true,
          BkForm: true,
          BkFormItem: true,
          BkInput: true,
          BkLink: true,
          BkOption: true,
          BkSelect: true,
          HealthChecks: true,
          ServicePublishDialog: true,
        },
      },
    });

    // 模拟父组件：先改 ref，再同步立即调用 show(42)（此时子组件 prop editId 仍为默认 0）
    editId.value = 42;
    const showPromise = sliderRef.value!.show(42);
    stageDeferred.resolve([
      {
        id: 1,
        name: 'prod',
        description: '',
        publish_id: 0,
      },
    ]);
    await showPromise;
    await flushPromises();

    expect(getBackendServiceDetailMock).toHaveBeenCalledTimes(1);
    expect(getBackendServiceDetailMock).toHaveBeenCalledWith(1, 42);
    expect(wrapper.get('[data-test="ag-sideslider"]').attributes('data-show')).toBe('true');
    expect(wrapper.text()).toContain('编辑后端服务');
  });
});
