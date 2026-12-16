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
import { nextTick, ref } from 'vue';
import i18n from '@/locales';
import { deleteStage, getStageDetail, getStageList, updateStageStatus } from '@/services/source/gateway/stage';
import type { IStageRetrieveOutput } from '@/services/types/gateway/stage';
import { useEnv } from '@/stores/useEnv';
import { useGateway } from '@/stores/useGateway';
import { type IPopInfoBoxProps, popInfoBox } from '@/utils/pop-info-box';
import DetailMode from '../Index.vue';

const { createStub, resourceReloadMock, routerPushMock } = vi.hoisted(() => ({
  createStub: (exposed: Record<string, unknown> = {}, template = '<div />') => ({
    template,
    setup(_props: Record<string, never>, { expose }: { expose: (exposed: Record<string, unknown>) => void }) {
      expose(exposed);
      return {};
    },
  }),
  resourceReloadMock: vi.fn(),
  routerPushMock: vi.fn(),
}));

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    Message: vi.fn(),
  };
});

const reactiveRouteGatewayId = ref('1');

vi.mock('vue-router', () => ({
  useRoute: () => ({
    params: {
      get id() {
        return reactiveRouteGatewayId.value;
      },
    },
    query: {},
  }),
  useRouter: () => ({ push: routerPushMock }),
}));

vi.mock('@/utils/pop-info-box', () => ({ popInfoBox: vi.fn() }));

vi.mock('@/services/source/gateway/stage', () => ({
  deleteStage: vi.fn(),
  getStageDetail: vi.fn(),
  getStageList: vi.fn(),
  updateStageStatus: vi.fn(),
}));

vi.mock('@/services/source/gateway/programmable', () => ({ getProgrammableStageDetail: vi.fn() }));

vi.mock('../../components/CreateStage.vue', () => ({
  default: createStub({ handleShowSideslider: vi.fn() }, '<div data-test="create-stage" />'),
}));

vi.mock('../../components/ReleaseProgrammable.vue', () => ({
  default: createStub({ showReleaseSideslider: vi.fn() }, '<div data-test="release-programmable" />'),
}));

vi.mock('@/components/release/release-stage-slider/Index.vue', () => ({
  default: createStub({ showReleaseSideslider: vi.fn() }, '<div data-test="release-stage-slider" />'),
}));

vi.mock('../components/ResourceInfo.vue', () => ({
  default: createStub({ reload: resourceReloadMock }, '<div data-test="resource-info" />'),
}));

vi.mock('../components/PluginManagement.vue', () => ({
  default: createStub({}, '<div data-test="plugin-management" />'),
}));

vi.mock('../components/VarManagement.vue', () => ({
  default: createStub({}, '<div data-test="var-management" />'),
}));

const deleteStageMock = vi.mocked(deleteStage);
const getStageDetailMock = vi.mocked(getStageDetail);
const getStageListMock = vi.mocked(getStageList);
const updateStageStatusMock = vi.mocked(updateStageStatus);
const popInfoBoxMock = vi.mocked(popInfoBox);
const messageMock = vi.mocked(Message);

const createStageDetail = (overrides: Partial<IStageRetrieveOutput> = {}): IStageRetrieveOutput => ({
  id: 10,
  name: 'prod',
  description: '线上环境',
  description_en: 'prod stage',
  status: 1,
  created_time: '2026-12-10 10:00:00',
  release: {
    status: 'success',
    created_time: '2026-12-10 10:30:00',
    created_by: 'admin',
  },
  resource_version: {
    id: 101,
    version: '1.0.0',
    schema_version: '2.0',
  },
  publish_id: 1,
  publish_version: '1.0.0',
  publish_validate_msg: '',
  new_resource_version: '',
  ...overrides,
});

const mountDetailMode = async (
  stageId = 10,
  extraProps: {
    stageList?: IStageRetrieveOutput[]
    stageListVersion?: number
  } = {},
) => {
  const pinia = createPinia();
  const gatewayStore = useGateway(pinia);
  gatewayStore.setApigwId(1);
  gatewayStore.setCurrentGateway({
    id: 1,
    name: 'demo-gateway',
    status: 1,
    kind: 0,
  });

  const envStore = useEnv(pinia);
  envStore.env.BK_API_RESOURCE_URL_TMPL = 'https://example.test/{api_name}/{stage_name}/{resource_path}';

  const wrapper = mount(DetailMode, {
    props: {
      stageId,
      ...extraProps,
    },
    global: {
      plugins: [pinia, i18n],
      directives: { 'bk-tooltips': {} },
      stubs: {
        AgIcon: true,
        AgCopyButton: true,
        BkAlert: {
          props: ['title', 'theme'],
          template: '<div data-test="bk-alert" :data-theme="theme">{{ title }}<slot name="title" /></div>',
        },
        BkButton: {
          props: ['disabled'],
          template: '<button type="button" :disabled="disabled"><slot /></button>',
        },
        BkDropdown: {
          props: ['isShow'],
          emits: ['update:isShow'],
          template: '<div data-test="dropdown"><slot /><slot name="content" /></div>',
        },
        BkDropdownMenu: { template: '<div><slot /></div>' },
        BkDropdownItem: {
          props: ['extCls'],
          template: '<button type="button" data-test="dropdown-item" :data-ext-cls="extCls"><slot /></button>',
        },
        BkLoading: { template: '<div><slot /></div>' },
        BkTab: { template: '<div><slot /></div>' },
        BkTabPanel: {
          props: ['name'],
          template: '<div v-if="name === \'resourceInfo\'"><slot /></div>',
        },
        BkTag: { template: '<span><slot /></span>' },
      },
    },
  });

  await flushPromises();

  const findMenuItem = (label: string) => {
    const item = wrapper.findAll('[data-test="dropdown-item"]').find(node => node.text().trim() === label);
    expect(item).toBeDefined();
    return item!;
  };

  const openUnlistConfirm = async () => {
    await findMenuItem('下架').trigger('click');
    const lastCall = popInfoBoxMock.mock.calls.at(-1)?.[0] as Partial<IPopInfoBoxProps> | undefined;
    expect(lastCall?.onConfirm).toBeTypeOf('function');
    return lastCall!.onConfirm as () => Promise<void>;
  };

  return {
    wrapper,
    findMenuItem,
    openUnlistConfirm,
  };
};

enableAutoUnmount(afterEach);

beforeEach(() => {
  reactiveRouteGatewayId.value = '1';
  deleteStageMock.mockReset();
  getStageDetailMock.mockReset();
  getStageListMock.mockReset().mockResolvedValue([]);
  updateStageStatusMock.mockReset();
  popInfoBoxMock.mockReset();
  messageMock.mockReset();
  resourceReloadMock.mockReset();
  routerPushMock.mockReset();
});

describe('stage-management/overview/detail-mode 下架重试与并发锁', () => {
  it('下架请求在途时重复确认只触发一次更新，请求成功后释放操作锁', async () => {
    const onlineStage = createStageDetail({
      id: 10,
      name: 'prod',
      status: 1,
    });
    const unlistedStage = createStageDetail({
      id: 10,
      name: 'prod',
      status: 0,
    });
    const nextOnlineStage = createStageDetail({
      id: 20,
      name: 'test',
      status: 1,
    });
    const nextUnlistedStage = createStageDetail({
      id: 20,
      name: 'test',
      status: 0,
    });

    getStageDetailMock
      .mockResolvedValueOnce(onlineStage)
      .mockResolvedValueOnce(unlistedStage)
      .mockResolvedValueOnce(nextOnlineStage)
      .mockResolvedValueOnce(nextUnlistedStage);

    const firstUnlistDeferred = Promise.withResolvers<void>();
    updateStageStatusMock
      .mockReturnValueOnce(firstUnlistDeferred.promise)
      .mockResolvedValueOnce(undefined);

    const { wrapper, findMenuItem, openUnlistConfirm } = await mountDetailMode(10);
    const initialUpdatedCount = wrapper.emitted('updated')?.length ?? 0;

    // 首次确认下架后，请求在途时重复确认只触发一次接口调用
    const firstConfirm = await openUnlistConfirm();
    const firstRequest = firstConfirm();
    const duplicateRequest = firstConfirm();

    expect(updateStageStatusMock).toHaveBeenCalledTimes(1);
    expect(updateStageStatusMock).toHaveBeenCalledWith(1, 10, { status: 0 });

    await duplicateRequest;
    expect(updateStageStatusMock).toHaveBeenCalledTimes(1);

    // 首次下架成功后刷新详情、状态与子页签，并释放操作锁
    firstUnlistDeferred.resolve();
    await firstRequest;
    await flushPromises();

    expect(messageMock).toHaveBeenCalledWith({
      message: '下架成功',
      theme: 'success',
    });
    expect(wrapper.emitted('updated')?.length ?? 0).toBe(initialUpdatedCount + 1);
    expect(getStageDetailMock).toHaveBeenCalledTimes(2);
    expect(getStageDetailMock).toHaveBeenLastCalledWith(1, 10);
    expect(resourceReloadMock).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');
    expect(findMenuItem('下架').attributes('data-ext-cls')).toBe('disabled');
    expect(findMenuItem('删除').attributes('data-ext-cls')).toBe('');

    // 切换到另一个已上线环境再次下架，验证上一次成功后操作锁已释放
    await wrapper.setProps({ stageId: 20 });
    await flushPromises();

    const secondConfirm = await openUnlistConfirm();
    await secondConfirm();
    await flushPromises();

    expect(updateStageStatusMock).toHaveBeenCalledTimes(2);
    expect(updateStageStatusMock).toHaveBeenLastCalledWith(1, 20, { status: 0 });
    expect(getStageDetailMock).toHaveBeenLastCalledWith(1, 20);
  });

  it('首次下架失败后释放操作锁，可在原页面重新发起并成功刷新环境详情和状态', async () => {
    const onlineStage = createStageDetail({
      id: 10,
      name: 'prod',
      description: '下架前描述',
      status: 1,
    });
    const unlistedStage = createStageDetail({
      id: 10,
      name: 'prod',
      description: '下架后最新描述',
      status: 0,
    });

    getStageDetailMock
      .mockResolvedValueOnce(onlineStage)
      .mockResolvedValueOnce(unlistedStage);
    updateStageStatusMock
      .mockRejectedValueOnce(new Error('network error'))
      .mockResolvedValueOnce(undefined);

    const { wrapper, findMenuItem, openUnlistConfirm } = await mountDetailMode(10);
    const initialUpdatedCount = wrapper.emitted('updated')?.length ?? 0;

    // 首次确认下架失败：不提示成功、不刷新状态，且释放操作锁
    const firstConfirm = await openUnlistConfirm();
    await expect(firstConfirm()).rejects.toThrow('network error');
    await flushPromises();

    expect(updateStageStatusMock).toHaveBeenCalledTimes(1);
    expect(messageMock).not.toHaveBeenCalled();
    expect(wrapper.emitted('updated')?.length ?? 0).toBe(initialUpdatedCount);
    expect(getStageDetailMock).toHaveBeenCalledTimes(1);
    expect(resourceReloadMock).not.toHaveBeenCalled();
    expect(wrapper.text()).not.toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');
    expect(findMenuItem('下架').attributes('data-ext-cls')).toBe('');

    // 在原页面重新点击下架并确认，第二次成功时刷新详情和状态
    const retryConfirm = await openUnlistConfirm();
    await retryConfirm();
    await flushPromises();

    expect(updateStageStatusMock).toHaveBeenCalledTimes(2);
    expect(updateStageStatusMock).toHaveBeenNthCalledWith(2, 1, 10, { status: 0 });
    expect(messageMock).toHaveBeenCalledExactlyOnceWith({
      message: '下架成功',
      theme: 'success',
    });
    expect(wrapper.emitted('updated')?.length ?? 0).toBe(initialUpdatedCount + 1);
    expect(getStageDetailMock).toHaveBeenCalledTimes(2);
    expect(getStageDetailMock).toHaveBeenLastCalledWith(1, 10);
    expect(resourceReloadMock).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain('下架后最新描述');
    expect(wrapper.text()).toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');
    expect(findMenuItem('下架').attributes('data-ext-cls')).toBe('disabled');
    expect(findMenuItem('删除').attributes('data-ext-cls')).toBe('');
  });

  it('首次下架失败后，在同一个确认弹窗内直接再次确认也能成功重试', async () => {
    const onlineStage = createStageDetail({
      id: 10,
      status: 1,
    });
    const unlistedStage = createStageDetail({
      id: 10,
      status: 0,
    });

    getStageDetailMock
      .mockResolvedValueOnce(onlineStage)
      .mockResolvedValueOnce(unlistedStage);
    updateStageStatusMock
      .mockRejectedValueOnce(new Error('temporary error'))
      .mockResolvedValueOnce(undefined);

    const { wrapper, findMenuItem, openUnlistConfirm } = await mountDetailMode(10);

    const confirm = await openUnlistConfirm();
    await expect(confirm()).rejects.toThrow('temporary error');
    await flushPromises();

    // 复用同一确认弹窗的 onConfirm 直接重试
    await confirm();
    await flushPromises();

    expect(updateStageStatusMock).toHaveBeenCalledTimes(2);
    expect(getStageDetailMock).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');
    expect(findMenuItem('下架').attributes('data-ext-cls')).toBe('disabled');
  });

  it('下架在途期间切换环境后，原环境下架结果不会覆盖新环境详情', async () => {
    const stage10 = createStageDetail({
      id: 10,
      name: 'prod',
      description: '环境 10',
      status: 1,
    });
    const stage20 = createStageDetail({
      id: 20,
      name: 'test',
      description: '环境 20',
      status: 1,
    });

    getStageDetailMock
      .mockResolvedValueOnce(stage10)
      .mockResolvedValueOnce(stage20);

    const unlistDeferred = Promise.withResolvers<void>();
    updateStageStatusMock.mockReturnValueOnce(unlistDeferred.promise);

    const { wrapper } = await mountDetailMode(10);

    const dropdownItems = wrapper.findAll('[data-test="dropdown-item"]');
    const unlistItem = dropdownItems.find(node => node.text().trim() === '下架');
    await unlistItem!.trigger('click');
    const confirm = popInfoBoxMock.mock.calls.at(-1)?.[0]?.onConfirm as () => Promise<void>;

    const pendingUnlist = confirm();
    await wrapper.setProps({ stageId: 20 });
    await flushPromises();
    await nextTick();

    unlistDeferred.resolve();
    await pendingUnlist;
    await flushPromises();

    expect(wrapper.text()).toContain('test');
    expect(wrapper.text()).toContain('环境 20');
    expect(wrapper.text()).not.toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');
    expect(getStageDetailMock).toHaveBeenCalledTimes(2);
    expect(resourceReloadMock).not.toHaveBeenCalled();
  });

  it('环境 A 下架在途时切换到环境 B，环境 B 仍可独立下架且操作锁互不误释放', async () => {
    const stage10Online = createStageDetail({
      id: 10,
      name: 'prod',
      description: '环境 10 在线',
      status: 1,
    });
    const stage20Online = createStageDetail({
      id: 20,
      name: 'test',
      description: '环境 20 在线',
      status: 1,
    });
    const stage20Unlisted = createStageDetail({
      id: 20,
      name: 'test',
      description: '环境 20 已下架',
      status: 0,
    });

    getStageDetailMock
      .mockResolvedValueOnce(stage10Online)
      .mockResolvedValueOnce(stage20Online)
      .mockResolvedValueOnce(stage20Unlisted);

    const stage10UnlistDeferred = Promise.withResolvers<void>();
    const stage20UnlistDeferred = Promise.withResolvers<void>();
    updateStageStatusMock
      .mockReturnValueOnce(stage10UnlistDeferred.promise)
      .mockReturnValueOnce(stage20UnlistDeferred.promise);

    const { wrapper, findMenuItem, openUnlistConfirm } = await mountDetailMode(10);

    // 发起环境 10 下架并保持在途
    const confirmStage10 = await openUnlistConfirm();
    const pendingStage10 = confirmStage10();
    expect(updateStageStatusMock).toHaveBeenCalledTimes(1);
    expect(updateStageStatusMock).toHaveBeenLastCalledWith(1, 10, { status: 0 });

    // 切换到环境 20 后确认下架，不应被环境 10 的锁静默拦截
    await wrapper.setProps({ stageId: 20 });
    await flushPromises();
    const confirmStage20 = await openUnlistConfirm();
    const pendingStage20 = confirmStage20();

    expect(updateStageStatusMock).toHaveBeenCalledTimes(2);
    expect(updateStageStatusMock).toHaveBeenLastCalledWith(1, 20, { status: 0 });

    // 环境 10 先完成并释放自身锁后，仍在途的环境 20 锁不应被误释放
    stage10UnlistDeferred.resolve();
    await pendingStage10;
    await flushPromises();

    await confirmStage20();
    expect(updateStageStatusMock).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain('环境 20 在线');
    expect(resourceReloadMock).not.toHaveBeenCalled();

    // 环境 20 完成后正常刷新详情与下架状态
    stage20UnlistDeferred.resolve();
    await pendingStage20;
    await flushPromises();

    expect(getStageDetailMock).toHaveBeenLastCalledWith(1, 20);
    expect(wrapper.text()).toContain('环境 20 已下架');
    expect(wrapper.text()).toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');
    expect(findMenuItem('下架').attributes('data-ext-cls')).toBe('disabled');
    expect(resourceReloadMock).toHaveBeenCalledTimes(1);
  });

  it('下架更新成功后详情请求在途时切换环境，迟到的旧环境详情不会覆盖新环境', async () => {
    const stage10Online = createStageDetail({
      id: 10,
      name: 'prod',
      description: '环境 10 在线',
      status: 1,
    });
    const stage10Unlisted = createStageDetail({
      id: 10,
      name: 'prod',
      description: '环境 10 已下架',
      status: 0,
    });
    const stage20Online = createStageDetail({
      id: 20,
      name: 'test',
      description: '环境 20 在线',
      status: 1,
    });

    const staleStage10DetailDeferred = Promise.withResolvers<IStageRetrieveOutput>();
    getStageDetailMock
      .mockResolvedValueOnce(stage10Online)
      .mockReturnValueOnce(staleStage10DetailDeferred.promise)
      .mockResolvedValueOnce(stage20Online);
    updateStageStatusMock.mockResolvedValueOnce(undefined);

    const { wrapper, openUnlistConfirm } = await mountDetailMode(10);

    const confirmStage10 = await openUnlistConfirm();
    const pendingUnlist = confirmStage10();
    await flushPromises();

    // 确认已通过外层守卫并发起旧环境详情请求，停留在内层 await 处
    expect(getStageDetailMock).toHaveBeenCalledTimes(2);
    expect(getStageDetailMock).toHaveBeenLastCalledWith(1, 10);

    // 详情在途期间切换到环境 20
    await wrapper.setProps({ stageId: 20 });
    await flushPromises();
    expect(wrapper.text()).toContain('环境 20 在线');

    // 旧环境详情晚返回时被内层守卫拦截，不覆盖环境 20 也不刷新子页签
    staleStage10DetailDeferred.resolve(stage10Unlisted);
    await pendingUnlist;
    await flushPromises();

    expect(wrapper.text()).toContain('test');
    expect(wrapper.text()).toContain('环境 20 在线');
    expect(wrapper.text()).not.toContain('环境 10 已下架');
    expect(wrapper.text()).not.toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');
    expect(resourceReloadMock).not.toHaveBeenCalled();
  });

  it('下架更新或详情在途期间切换网关，旧网关响应不会刷新当前视图或向新网关抛出更新事件', async () => {
    const gateway1StageOnline = createStageDetail({
      id: 10,
      name: 'prod',
      description: '网关 1 环境在线',
      status: 1,
    });
    const gateway1StageUnlisted = createStageDetail({
      id: 10,
      name: 'prod',
      description: '网关 1 环境已下架',
      status: 0,
    });

    // 场景 1：更新请求在途时切换网关，不向新网关 emit updated，也不拉取旧环境详情
    const unlistDeferred = Promise.withResolvers<void>();
    getStageDetailMock.mockResolvedValueOnce(gateway1StageOnline);
    updateStageStatusMock.mockReturnValueOnce(unlistDeferred.promise);

    const firstMount = await mountDetailMode(10);
    const updatedCountBeforeSwitch = firstMount.wrapper.emitted('updated')?.length ?? 0;

    const confirmFirst = await firstMount.openUnlistConfirm();
    const pendingFirst = confirmFirst();
    reactiveRouteGatewayId.value = '2';
    await nextTick();

    unlistDeferred.resolve();
    await pendingFirst;
    await flushPromises();

    expect(firstMount.wrapper.emitted('updated')?.length ?? 0).toBe(updatedCountBeforeSwitch);
    expect(getStageDetailMock).toHaveBeenCalledTimes(1);
    expect(resourceReloadMock).not.toHaveBeenCalled();

    // 场景 2：详情请求在途时切换网关，内层网关校验拦截迟到的详情回写
    reactiveRouteGatewayId.value = '1';
    getStageDetailMock.mockReset();
    updateStageStatusMock.mockReset();
    resourceReloadMock.mockReset();

    const staleDetailDeferred = Promise.withResolvers<IStageRetrieveOutput>();
    getStageDetailMock
      .mockResolvedValueOnce(gateway1StageOnline)
      .mockReturnValueOnce(staleDetailDeferred.promise);
    updateStageStatusMock.mockResolvedValueOnce(undefined);

    const secondMount = await mountDetailMode(10);
    const confirmSecond = await secondMount.openUnlistConfirm();
    const pendingSecond = confirmSecond();
    await flushPromises();

    expect(getStageDetailMock).toHaveBeenCalledTimes(2);
    reactiveRouteGatewayId.value = '2';
    await nextTick();

    staleDetailDeferred.resolve(gateway1StageUnlisted);
    await pendingSecond;
    await flushPromises();

    expect(secondMount.wrapper.text()).toContain('网关 1 环境在线');
    expect(secondMount.wrapper.text()).not.toContain('网关 1 环境已下架');
    expect(secondMount.wrapper.text()).not.toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');
    expect(resourceReloadMock).not.toHaveBeenCalled();
  });

  it('从环境 A 切换到环境 B 且 B 详情未返回时，下架/删除严格作用于当前展示的 B 而非旧环境 A', async () => {
    const stageA = createStageDetail({
      id: 10,
      name: 'prod',
      status: 1,
    });
    const stageB = createStageDetail({
      id: 20,
      name: 'test',
      status: 1,
    });
    const stageBUnlisted = createStageDetail({
      id: 20,
      name: 'test',
      status: 0,
    });

    const stageBDetailDeferred = Promise.withResolvers<IStageRetrieveOutput>();
    getStageDetailMock
      .mockResolvedValueOnce(stageA)
      .mockReturnValueOnce(stageBDetailDeferred.promise)
      .mockResolvedValueOnce(stageBUnlisted);
    updateStageStatusMock.mockResolvedValueOnce(undefined);
    deleteStageMock.mockResolvedValueOnce(undefined);

    const { wrapper, findMenuItem, openUnlistConfirm } = await mountDetailMode(10, {
      stageList: [stageA, stageB],
      stageListVersion: 1,
    });

    // 切换到 B，此时 B 详情仍未返回，界面通过共享列表展示 B
    await wrapper.setProps({ stageId: 20 });
    await nextTick();
    expect(wrapper.text()).toContain('test');

    // 点击下架必须作用于 B(id=20)，绝不作用于 A(id=10)
    const confirmBUnlist = await openUnlistConfirm();
    await confirmBUnlist();
    await flushPromises();

    expect(updateStageStatusMock).toHaveBeenCalledTimes(1);
    expect(updateStageStatusMock).toHaveBeenCalledWith(1, 20, { status: 0 });
    expect(wrapper.text()).toContain('当前环境已下架，所有内容的更新均不会生效，如需重新启用，需要重新发布');

    // 下架后共享列表仍为旧版本(stageListVersion=1)，展示态以刚取回的新详情为主不闪回在线态
    expect(findMenuItem('下架').attributes('data-ext-cls')).toBe('disabled');
    expect(findMenuItem('删除').attributes('data-ext-cls')).toBe('');

    // 在 B 上触发删除，作用于 B(id=20) 而不会误判为 A('prod') 或误删 A
    await findMenuItem('删除').trigger('click');
    const deleteConfirm = popInfoBoxMock.mock.calls.at(-1)?.[0]?.onConfirm as () => Promise<void>;
    await deleteConfirm();
    await flushPromises();

    expect(deleteStageMock).toHaveBeenCalledTimes(1);
    expect(deleteStageMock).toHaveBeenCalledWith(1, 20);
  });

  it('无共享列表且切换后新环境详情失败，以及弹窗停留期间切换环境，均不会误操作旧环境 A', async () => {
    const stageA = createStageDetail({
      id: 10,
      name: 'staging',
      status: 0,
    });
    const stageBOnline = createStageDetail({
      id: 20,
      name: 'test',
      status: 1,
    });

    // 场景 1：无共享列表且 B 详情失败，旧 A 详情已被清空，点击下架/删除不发请求且不报错
    getStageDetailMock
      .mockResolvedValueOnce(stageA)
      .mockRejectedValueOnce(new Error('detail load failed'));

    const first = await mountDetailMode(10);
    await first.wrapper.setProps({ stageId: 20 });
    await flushPromises();

    expect(first.findMenuItem('删除').attributes('data-ext-cls')).toBe('disabled');
    await first.findMenuItem('删除').trigger('click');
    expect(popInfoBoxMock).not.toHaveBeenCalled();
    expect(deleteStageMock).not.toHaveBeenCalled();

    // 场景 2：在 B 打开下架确认弹窗，确认前切回 A，onConfirm 拦截旧目标操作
    getStageDetailMock.mockReset();
    popInfoBoxMock.mockReset();
    updateStageStatusMock.mockReset();
    getStageDetailMock
      .mockResolvedValueOnce(stageBOnline)
      .mockResolvedValueOnce(stageA);

    const second = await mountDetailMode(20);
    const staleConfirm = await second.openUnlistConfirm();
    await second.wrapper.setProps({ stageId: 10 });
    await flushPromises();

    await staleConfirm();
    expect(updateStageStatusMock).not.toHaveBeenCalled();
  });
});
