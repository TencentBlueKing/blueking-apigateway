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

/// <reference lib="es2024.promise" />

import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { Message } from 'bkui-vue';
import { createPinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { type PropType, defineComponent, h, nextTick } from 'vue';
import i18n from '@/locales';
import { createBackendService, getBackendServiceDetail, updateBackendService } from '@/services/source/gateway/backend';
import { getStageList } from '@/services/source/gateway/stage';
import type { IBackendRetrieveOutput, IBackendUpdateOutput } from '@/services/types/gateway/backend';
import type { IStageListOutput } from '@/services/types/gateway/stage';
import { useGateway } from '@/stores/useGateway';
import ServicePublishDialog from '@/views/backend-services/components/ServicePublishDialog.vue';
import { type IAIBackendConfigFormData, buildAIBackendInstanceSnapshot } from '../../utils/ai-backend-config';
import AddModelService from '../AddModelService.vue';

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    Message: vi.fn(),
  };
});

vi.mock('@/services/source/gateway/backend', () => ({
  createBackendService: vi.fn(),
  getBackendServiceDetail: vi.fn(),
  updateBackendService: vi.fn(),
}));
vi.mock('@/services/source/gateway/stage', () => ({ getStageList: vi.fn() }));

const getStageListMock = vi.mocked(getStageList);
const getDetailMock = vi.mocked(getBackendServiceDetail);
const createMock = vi.mocked(createBackendService);
const updateMock = vi.mocked(updateBackendService);
const validateBaseInfo = vi.fn<() => Promise<void>>();

const prodStage = {
  id: 101,
  name: 'prod',
} as IStageListOutput;

const currentStage = {
  id: 202,
  name: 'test',
} as IStageListOutput;

const createDetail = (id: number, name: string, stage = prodStage): IBackendRetrieveOutput => ({
  id,
  name,
  description: `${name} description`,
  kind: 'ai',
  type: 'http',
  configs: [{
    stage,
    timeout: id,
    instances: [{
      name: `${name}-instance`,
      priority: 10,
      provider: 'openai-compatible',
      endpoint: 'https://model.example.test/v1/chat/completions',
      model_endpoint: null,
      api_key: 'test-key',
      auth_header: null,
      model: `${name}-model`,
      model_options: {},
    }],
  }],
});

const instancesFormStub = defineComponent({
  props: {
    apigwId: {
      type: Number,
      required: true,
    },

    backendId: {
      type: Number,
      required: true,
    },

    modelValue: {
      type: Object as PropType<IAIBackendConfigFormData>,
      required: true,
    },
  },

  setup(props, { expose }) {
    expose({ validate: () => Promise.resolve(true) });
    const passConnectivityCheck = () => {
      const instance = props.modelValue.instances[0];
      instance.name ||= 'new-instance';
      instance.endpoint ||= 'model.example.test/v1/chat/completions';
      instance.apiKey ||= 'test-key';
      instance.model ||= 'new-model';
      instance.testStatus = 'success';
      instance.testConfigSnapshot = buildAIBackendInstanceSnapshot(instance);
    };

    return () => h('button', {
      'type': 'button',
      'data-gateway-id': props.apigwId,
      'data-backend-id': props.backendId,
      'onClick': passConnectivityCheck,
    }, '连通测试');
  },
});

const mountEditor = () => {
  const pinia = createPinia();
  const gateway = useGateway(pinia);
  gateway.setApigwId(1);

  const wrapper = mount(AddModelService, {
    global: {
      plugins: [pinia, i18n],
      stubs: {
        AgIcon: true,
        AgSideslider: {
          props: { modelValue: Boolean },
          template: '<section v-if="modelValue"><slot name="header" /><slot /><slot name="footer" /></section>',
        },
        BkCollapse: { template: '<div><slot /></div>' },
        BkCollapsePanel: { template: '<div><slot name="header" /><slot name="content" /></div>' },
        BkForm: {
          methods: {
            validate: () => validateBaseInfo(),
            clearValidate: () => {
            },
          },
          template: '<form><slot /></form>',
        },
        BkFormItem: { template: '<div><slot /></div>' },
        BkInput: {
          props: { modelValue: String },
          emits: ['update:modelValue'],
          template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
        BkButton: {
          template: '<button type="button"><slot /></button>',
        },
        BkAlert: true,
        BkTag: true,
        AIBackendInstancesForm: instancesFormStub,
        ServicePublishDialog: true,
      },
    },
  });

  const click = async (label: string) => {
    const button = wrapper.findAll('button').find(node => node.text() === label);
    expect(button).toBeDefined();
    await button!.trigger('click');
    await flushPromises();
  };

  return {
    wrapper,
    gateway,
    nameInput: () => wrapper.get<HTMLInputElement>('input[placeholder^="请输入 1-20"]'),
    descriptionInput: () => wrapper.get<HTMLInputElement>('input[placeholder="请输入描述"]'),
    connectivityButton: () => wrapper.get('button[data-gateway-id]'),
    click,
  };
};

enableAutoUnmount(afterEach);

beforeEach(() => {
  getStageListMock.mockReset().mockResolvedValue([prodStage]);
  getDetailMock.mockReset();
  validateBaseInfo.mockReset().mockResolvedValue(undefined);
  updateMock.mockResolvedValue({
    bound_stages: [],
    updated_stages: [],
  });
});

describe('model-services/components/AddModelService', () => {
  it.each(['旧请求先返回', '新请求先返回'])('连续编辑时只应用最新目标的数据（%s）', async (order) => {
    const { wrapper, nameInput, descriptionInput, connectivityButton, click } = mountEditor();
    const oldDetail = Promise.withResolvers<IBackendRetrieveOutput>();
    const newDetail = Promise.withResolvers<IBackendRetrieveOutput>();
    getDetailMock.mockReturnValueOnce(oldDetail.promise).mockReturnValueOnce(newDetail.promise);

    const oldOpen = wrapper.vm.show(11);
    await flushPromises();
    const newOpen = wrapper.vm.show(22);
    await flushPromises();

    if (order === '旧请求先返回') {
      oldDetail.resolve(createDetail(11, 'old'));
      await oldOpen;
      expect(wrapper.find('input').exists()).toBe(false);
    }

    newDetail.resolve(createDetail(22, 'current'));
    await newOpen;
    if (order === '新请求先返回') {
      oldDetail.resolve(createDetail(11, 'old'));
      await oldOpen;
    }
    await nextTick();

    expect(nameInput().element.value).toBe('current');
    expect(connectivityButton().attributes('data-backend-id')).toBe('22');
    await descriptionInput().setValue('updated current');
    await click('保存');

    expect(updateMock).toHaveBeenCalledExactlyOnceWith(1, 22, expect.objectContaining({
      name: 'current',
      description: 'updated current',
      configs: [expect.objectContaining({
        stage_id: prodStage.id,
        timeout: 22,
        instances: [expect.objectContaining({ model: 'current-model' })],
      })],
    }));
    expect(createMock).not.toHaveBeenCalled();
  });

  it.each(['新建', '克隆'])('切换到%s后，迟到的编辑详情不会变更新表单', async (mode) => {
    const { wrapper, nameInput, connectivityButton, click } = mountEditor();
    const oldDetail = Promise.withResolvers<IBackendRetrieveOutput>();
    getDetailMock.mockReturnValueOnce(oldDetail.promise).mockResolvedValueOnce(createDetail(22, 'source'));

    const oldOpen = wrapper.vm.show(11);
    await flushPromises();
    await (mode === '克隆' ? wrapper.vm.showClone(22) : wrapper.vm.show());
    oldDetail.resolve(createDetail(11, 'old'));
    await oldOpen;
    await nextTick();

    expect(nameInput().element.disabled).toBe(false);
    expect(nameInput().element.value).toBe(mode === '克隆' ? 'source-clone' : '');
    expect(connectivityButton().attributes('data-backend-id')).toBe('0');
    if (mode === '新建') {
      await nameInput().setValue('new-service');
    }
    await click('连通测试');
    await click('保存');

    expect(createMock).toHaveBeenCalledExactlyOnceWith(1, expect.objectContaining({
      name: mode === '克隆' ? 'source-clone' : 'new-service',
      configs: [expect.objectContaining({
        stage_id: prodStage.id,
        instances: [expect.objectContaining({ model: mode === '克隆' ? 'source-model' : 'new-model' })],
      })],
    }));
    expect(updateMock).not.toHaveBeenCalled();
  });

  it('切换网关后，旧网关的环境响应不会用于拉取详情或提交', async () => {
    const { wrapper, gateway, nameInput, descriptionInput, connectivityButton, click } = mountEditor();
    const oldStages = Promise.withResolvers<IStageListOutput[]>();
    getStageListMock.mockReturnValueOnce(oldStages.promise).mockResolvedValueOnce([currentStage]);
    getDetailMock.mockResolvedValue(createDetail(22, 'current', currentStage));

    const oldOpen = wrapper.vm.show(11);
    gateway.setApigwId(2);
    await wrapper.vm.show(22);
    oldStages.resolve([prodStage]);
    await oldOpen;
    await nextTick();

    expect(getDetailMock).toHaveBeenCalledExactlyOnceWith(2, 22);
    expect(nameInput().element.value).toBe('current');
    expect(connectivityButton().attributes('data-gateway-id')).toBe('2');
    await descriptionInput().setValue('updated in gateway 2');
    await click('保存');

    expect(updateMock).toHaveBeenCalledExactlyOnceWith(2, 22, expect.objectContaining({
      configs: [expect.objectContaining({ stage_id: currentStage.id })],
    }));
  });

  it('保存校验期间切换编辑目标会作废之前的提交，并保留新表单的初始快照', async () => {
    const { wrapper, nameInput, descriptionInput, click } = mountEditor();
    const validation = Promise.withResolvers<void>();
    getDetailMock.mockResolvedValueOnce(createDetail(11, 'old')).mockResolvedValueOnce(createDetail(22, 'current'));

    await wrapper.vm.show(11);
    await nextTick();
    await descriptionInput().setValue('updated old');
    validateBaseInfo.mockReturnValueOnce(validation.promise);
    await click('保存');

    await wrapper.vm.show(22);
    validation.resolve();
    await flushPromises();

    expect(updateMock).not.toHaveBeenCalled();
    expect(nameInput().element.value).toBe('current');
    await click('保存');
    expect(updateMock).not.toHaveBeenCalled();
    expect(wrapper.find('input').exists()).toBe(false);
  });

  describe('已发出保存请求的结果反馈', () => {
    const startUpdate = async () => {
      const editor = mountEditor();
      const { wrapper, descriptionInput, click } = editor;
      const response = Promise.withResolvers<IBackendUpdateOutput>();
      getDetailMock.mockResolvedValueOnce(createDetail(11, 'old'));
      updateMock.mockReturnValueOnce(response.promise);

      await wrapper.vm.show(11);
      await nextTick();
      await descriptionInput().setValue('updated old');
      await click('保存');
      expect(updateMock).toHaveBeenCalledExactlyOnceWith(1, 11, expect.objectContaining({
        name: 'old',
        description: 'updated old',
      }));

      return {
        ...editor,
        response,
      };
    };

    it.each([
      ['关闭抽屉', '显示发布弹窗', false, true],
      ['关闭抽屉', '提示更新成功', false, false],
      ['切换服务', '显示发布弹窗', true, true],
      ['切换服务', '提示更新成功', true, false],
    ])('保存请求发出后%s，响应成功时仍%s', async (_, _feedback, reopen, publication) => {
      const { wrapper, nameInput, descriptionInput, click, response } = await startUpdate();
      await click('取消');
      expect(wrapper.find('input').exists()).toBe(false);

      if (reopen) {
        getDetailMock.mockResolvedValueOnce(createDetail(22, 'current'));
        await wrapper.vm.show(22);
        await nextTick();
        await descriptionInput().setValue('draft for current service');
      }

      response.resolve({
        bound_stages: [prodStage],
        updated_stages: publication ? [prodStage] : [],
      });
      await flushPromises();

      const dialog = wrapper.getComponent(ServicePublishDialog);
      if (publication) {
        expect(dialog.props()).toMatchObject({
          isShow: true,
          serviceName: 'old',
          stageNames: ['prod'],
        });
        expect(Message).not.toHaveBeenCalled();
      }
      else {
        expect(dialog.props('isShow')).toBe(false);
        expect(Message).toHaveBeenCalledExactlyOnceWith({
          message: '更新成功',
          theme: 'success',
        });
      }
      expect(wrapper.emitted('done')).toHaveLength(1);
      if (reopen) {
        expect(nameInput().element.value).toBe('current');
        expect(descriptionInput().element.value).toBe('draft for current service');
      }
      else {
        expect(wrapper.find('input').exists()).toBe(false);
      }
    });

    it('关闭抽屉后，新建请求成功仍显示新建成功提示', async () => {
      const { wrapper, nameInput, click } = mountEditor();
      const response = Promise.withResolvers<void>();
      createMock.mockReturnValueOnce(response.promise);

      await wrapper.vm.show();
      await nextTick();
      await nameInput().setValue('new-service');
      await click('连通测试');
      await click('保存');
      expect(createMock).toHaveBeenCalledExactlyOnceWith(1, expect.objectContaining({ name: 'new-service' }));
      await click('取消');

      response.resolve();
      await flushPromises();

      expect(Message).toHaveBeenCalledExactlyOnceWith({
        message: '新建成功',
        theme: 'success',
      });
      expect(wrapper.emitted('done')).toHaveLength(1);
      expect(wrapper.find('input').exists()).toBe(false);
    });

    it.each(['切换网关', '离开页面'])('保存请求发出后%s，成功响应不再弹出原页面提示', async (action) => {
      const { wrapper, gateway, response } = await startUpdate();
      if (action === '切换网关') {
        gateway.setApigwId(2);
      }
      else {
        wrapper.unmount();
      }

      response.resolve({
        bound_stages: [prodStage],
        updated_stages: [],
      });
      await flushPromises();

      expect(Message).not.toHaveBeenCalled();
      expect(wrapper.emitted('done')).toBeUndefined();
    });
  });
});
