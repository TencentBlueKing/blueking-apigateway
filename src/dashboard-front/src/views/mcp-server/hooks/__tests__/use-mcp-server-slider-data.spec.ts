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

import { cloneDeep } from 'lodash-es';
import { computed, defineComponent, h, ref } from 'vue';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getVersionDetail } from '@/services/source/gateway/resource-version';
import { getStageList } from '@/services/source/gateway/stage';
import {
  getMcpCategoryList,
  getServer,
  getServerPrompts,
  getServerPromptsDetail,
} from '@/services/source/gateway/mcp-server/server';
import type { IMCPFormData, IMCPSelections, IMCPServerPrompt } from '@/types/mcp-server';
import { DEFAULT_MCP_FORM_DATA } from '@/views/mcp-server/components/mcp-server-form-defaults';
import { useMcpServerSliderData } from '../use-mcp-server-slider-data';

vi.mock('bkui-vue', () => ({
  Message: vi.fn(),
}));

vi.mock('@/locales', () => ({
  t: (key: string) => key,
}));

vi.mock('@/services/source/gateway/mcp-server/server', () => ({
  getMcpCategoryList: vi.fn(),
  getServer: vi.fn(),
  getServerPrompts: vi.fn(),
  getServerPromptsDetail: vi.fn(),
}));

vi.mock('@/services/source/gateway/stage', () => ({
  getStageList: vi.fn(),
}));

vi.mock('@/services/source/gateway/resource-version', () => ({
  getVersionDetail: vi.fn(),
}));

enableAutoUnmount(afterEach);

type IServerData = Awaited<ReturnType<typeof getServer>>;
type IStageListData = Awaited<ReturnType<typeof getStageList>>;
type IVersionDetailData = Awaited<ReturnType<typeof getVersionDetail>>;
type ICategoryListData = Awaited<ReturnType<typeof getMcpCategoryList>>;
type IPromptListData = Awaited<ReturnType<typeof getServerPrompts>>;
type IPromptDetailData = Awaited<ReturnType<typeof getServerPromptsDetail>>;

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return {
    promise,
    resolve,
  };
};

const createServerData = (): IServerData => ({
  id: 77,
  name: 'demo',
  title: 'Demo',
  description: 'desc',
  url: 'https://example.com/mcp/',
  protocol_type: 'streamable_http',
  labels: ['weather'],
  is_public: true,
  oauth2_public_client_enabled: true,
  oauth2_personal_client_enabled: false,
  raw_response_enabled: false,
  stage: {
    id: 2,
  },
  resource_names: ['get_user'],
  tool_names: ['getUser'],
  prompts: [
    {
      id: 1,
      name: 'prompt1',
      code: 'p1',
      content: 'detail-initial',
      is_public: true,
    },
  ],
  categories: [
    {
      id: 101,
      name: 'official',
      display_name: '官方',
    },
    {
      id: 201,
      name: 'hidden',
      display_name: '隐藏',
    },
  ],
}) as unknown as IServerData;

const createStageList = (): IStageListData => [
  {
    id: 2,
    name: 'prod',
    status: 1,
    resource_version: {
      id: 99,
    },
  },
] as unknown as IStageListData;

const createVersionDetail = (): IVersionDetailData => ({
  resources: [
    {
      id: 11,
      name: 'get_user',
      method: 'GET',
      path: '/users',
      has_openapi_schema: true,
      isOverflow: false,
    },
  ],
}) as unknown as IVersionDetailData;

const createCategoryList = (): ICategoryListData => [
  {
    id: 101,
    name: 'official',
    display_name: '官方',
    description: '官方分类',
  },
] as unknown as ICategoryListData;

const createPromptList = (): IPromptListData => ({
  prompts: [
    {
      id: 1,
      name: 'prompt1',
      code: 'p1',
      content: 'list-content',
      is_public: true,
      labels: ['label1'],
      updated_by: 'alice',
    },
  ],
}) as unknown as IPromptListData;

const createPromptDetail = (): IPromptDetailData => ({
  prompts: [
    {
      id: 1,
      content: 'detail-content',
    },
  ],
}) as unknown as IPromptDetailData;

interface IMountOptions {
  serverId?: number
  isEnablePrompt?: boolean
}

const mountSliderData = (options: IMountOptions = {}) => {
  const gatewayId = computed(() => 42);
  const serverIdRef = ref<number | undefined>(options.serverId);
  const isEnablePrompt = computed(() => options.isEnablePrompt ?? true);
  const formData = ref<IMCPFormData>(cloneDeep(DEFAULT_MCP_FORM_DATA));
  const toolSelections = ref<IMCPSelections[]>([]);
  const promptSelections = ref<IMCPServerPrompt[]>([]);
  const clearValidate = vi.fn();
  const initSidebarFormData = vi.fn();
  const syncToolTableSelection = vi.fn();
  const syncPromptTableSelection = vi.fn();

  let sliderData!: ReturnType<typeof useMcpServerSliderData>;
  const Harness = defineComponent({
    setup() {
      sliderData = useMcpServerSliderData({
        gatewayId,
        getServerId: () => serverIdRef.value ?? 0,
        isEditMode: computed(() => !!serverIdRef.value),
        isEnablePrompt,
        formData,
        toolSelections,
        promptSelections,
        clearValidate,
        initSidebarFormData,
        syncToolTableSelection,
        syncPromptTableSelection,
      });
      return () => h('div');
    },
  });
  const wrapper = mount(Harness);

  return {
    wrapper,
    sliderData,
    serverIdRef,
    formData,
    toolSelections,
    promptSelections,
    clearValidate,
    initSidebarFormData,
    syncToolTableSelection,
    syncPromptTableSelection,
  };
};

const waitForAsyncRender = async () => {
  await flushPromises();
  await new Promise(resolve => setTimeout(resolve, 0));
  await flushPromises();
};

describe('views/mcp-server/hooks/use-mcp-server-slider-data', () => {
  beforeEach(() => {
    vi.mocked(getServer).mockReset();
    vi.mocked(getMcpCategoryList).mockReset();
    vi.mocked(getStageList).mockReset();
    vi.mocked(getVersionDetail).mockReset();
    vi.mocked(getServerPrompts).mockReset();
    vi.mocked(getServerPromptsDetail).mockReset();

    vi.mocked(getServer).mockResolvedValue(createServerData());
    vi.mocked(getMcpCategoryList).mockResolvedValue(createCategoryList());
    vi.mocked(getStageList).mockResolvedValue(createStageList());
    vi.mocked(getVersionDetail).mockResolvedValue(createVersionDetail());
    vi.mocked(getServerPrompts).mockResolvedValue(createPromptList());
    vi.mocked(getServerPromptsDetail).mockResolvedValue(createPromptDetail());
  });

  it('编辑态打开抽屉时使用最新的编辑对象 ID，而不是 setup 时捕获的 0', async () => {
    // 模拟列表页初始挂载时 serverId 尚未设置，点击编辑后才更新 prop
    const ctx = mountSliderData({
      serverId: undefined,
      isEnablePrompt: true,
    });
    ctx.serverIdRef.value = 77;

    await ctx.sliderData.handleIsShowChange(true);
    await waitForAsyncRender();

    expect(ctx.clearValidate).toHaveBeenCalledTimes(1);
    expect(getMcpCategoryList).toHaveBeenCalledWith(42);
    expect(getServer).toHaveBeenCalledWith(42, 77);
    expect(getVersionDetail).toHaveBeenCalledWith(
      42,
      99,
      expect.objectContaining({
        stage_id: 2,
        source: 'mcp_server',
      }),
    );
    expect(getServerPrompts).toHaveBeenCalledWith(42);
    expect(getServerPromptsDetail).toHaveBeenCalledWith(42, { ids: [1] });

    expect(ctx.formData.value).toMatchObject({
      name: 'demo',
      title: 'Demo',
      description: 'desc',
      stage_id: 2,
      protocol_type: 'streamable_http',
      oauth2_public_client_enabled: true,
      oauth2_personal_client_enabled: false,
      categories: ['official', 'hidden'],
    });
    expect(ctx.sliderData.categoriesList.value.map(item => item.name)).toEqual(['official']);
    expect(ctx.sliderData.hiddenCategoriesList.value.map(item => item.name)).toEqual(['hidden']);
    expect(ctx.sliderData.resourceList.value[0].tool_name).toBe('getUser');
    expect(ctx.toolSelections.value).toEqual([
      expect.objectContaining({
        id: 11,
        name: 'get_user',
        tool_name: 'getUser',
      }),
    ]);
    expect(ctx.syncToolTableSelection).toHaveBeenCalled();
    expect(ctx.sliderData.promptTableData.value).toHaveLength(1);
    expect(ctx.promptSelections.value).toEqual([
      expect.objectContaining({
        id: 1,
        is_no_perm: false,
      }),
    ]);
    expect(ctx.sliderData.promptLabels.value).toEqual([
      {
        id: 'label1',
        name: 'label1',
      },
    ]);
    expect(ctx.sliderData.curPromptData.value.content).toBe('detail-content');
    expect(ctx.initSidebarFormData).toHaveBeenCalled();
    expect(ctx.sliderData.searchLoading.value).toBe(false);
    expect(ctx.sliderData.promptDetailLoading.value).toBe(false);
  });

  it('创建态打开抽屉时加载环境、分类、资源和 Prompt 列表', async () => {
    const ctx = mountSliderData({
      serverId: undefined,
      isEnablePrompt: true,
    });

    await ctx.sliderData.handleIsShowChange(true);
    await waitForAsyncRender();

    expect(getServer).not.toHaveBeenCalled();
    expect(getStageList).toHaveBeenCalledWith(42);
    expect(getMcpCategoryList).toHaveBeenCalledWith(42);
    expect(getServerPrompts).toHaveBeenCalledWith(42);
    expect(ctx.formData.value.stage_id).toBe(2);
    expect(ctx.sliderData.stageList.value).toHaveLength(1);
    expect(ctx.sliderData.categoriesList.value).toHaveLength(1);
    expect(ctx.sliderData.resourceList.value).toHaveLength(1);
    expect(ctx.sliderData.promptTableData.value).toHaveLength(1);
    expect(ctx.sliderData.curPromptData.value.content).toBe('detail-content');
    expect(ctx.toolSelections.value).toEqual([]);
  });

  it('关闭重置后，编辑详情旧响应不会污染新一轮会话', async () => {
    const deferred = createDeferred<IServerData>();
    vi.mocked(getServer).mockReturnValue(deferred.promise);

    const ctx = mountSliderData({
      serverId: 9,
      isEnablePrompt: false,
    });
    const loading = ctx.sliderData.handleIsShowChange(true);
    await flushPromises();

    expect(getMcpCategoryList).toHaveBeenCalledWith(42);
    expect(getServer).toHaveBeenCalledWith(42, 9);

    // 模拟关闭抽屉或重新打开，使当前会话失效
    ctx.sliderData.resetServerData();
    deferred.resolve(createServerData());
    await loading;
    await flushPromises();

    expect(ctx.formData.value).toEqual(DEFAULT_MCP_FORM_DATA);
    expect(ctx.sliderData.categoriesList.value).toEqual([]);
    expect(ctx.sliderData.hiddenCategoriesList.value).toEqual([]);
    expect(ctx.sliderData.stageList.value).toEqual([]);
    expect(ctx.sliderData.resourceList.value).toEqual([]);
    expect(ctx.sliderData.promptTableData.value).toEqual([]);
    expect(getStageList).not.toHaveBeenCalled();
    expect(ctx.sliderData.searchLoading.value).toBe(false);
  });

  it('分片回显期间的用户修改不会被离开确认基线采纳', async () => {
    const ctx = mountSliderData({
      serverId: 77,
      isEnablePrompt: true,
    });

    await ctx.sliderData.handleIsShowChange(true);
    // 此时分片渲染的 setTimeout 尚未执行，模拟用户在窗口期内修改基础字段
    ctx.formData.value.title = 'user-edited';
    await waitForAsyncRender();

    const baseline = ctx.initSidebarFormData.mock.calls.at(-1)?.[0] as {
      formData: IMCPFormData
      toolSelections: IMCPSelections[]
      promptSelections: IMCPServerPrompt[]
    };
    expect(baseline.formData.title).toBe('Demo');
    expect(baseline.toolSelections).toHaveLength(1);
    expect(baseline.promptSelections).toHaveLength(1);
    expect(JSON.parse(JSON.stringify(baseline))).not.toEqual(
      JSON.parse(JSON.stringify(ctx.sliderData.getDiffFormData())),
    );
  });

  it('Prompt 预览详情慢请求不阻塞编辑态服务与工具回填', async () => {
    const detail = createDeferred<IPromptDetailData>();
    vi.mocked(getServerPromptsDetail).mockReturnValue(detail.promise);

    const ctx = mountSliderData({
      serverId: 77,
      isEnablePrompt: true,
    });
    await ctx.sliderData.handleIsShowChange(true);
    await waitForAsyncRender();

    expect(getServer).toHaveBeenCalledWith(42, 77);
    expect(getServerPromptsDetail).toHaveBeenCalledWith(42, { ids: [1] });
    expect(ctx.formData.value.name).toBe('demo');
    expect(ctx.sliderData.resourceList.value).toHaveLength(1);
    expect(ctx.toolSelections.value).toHaveLength(1);
    expect(ctx.sliderData.promptDetailLoading.value).toBe(true);

    detail.resolve(createPromptDetail());
    await flushPromises();

    expect(ctx.sliderData.curPromptData.value.content).toBe('detail-content');
    expect(ctx.sliderData.promptDetailLoading.value).toBe(false);
  });

  it('切换环境时旧资源响应不会覆盖新的候选列表', async () => {
    const firstResources = createDeferred<IVersionDetailData>();
    const secondResources = createDeferred<IVersionDetailData>();
    vi.mocked(getVersionDetail).mockReturnValueOnce(firstResources.promise)
      .mockReturnValueOnce(secondResources.promise);

    const ctx = mountSliderData({
      serverId: undefined,
      isEnablePrompt: false,
    });
    const openPromise = ctx.sliderData.handleIsShowChange(true);
    await flushPromises();
    expect(getVersionDetail).toHaveBeenCalledTimes(1);

    const refreshPromise = ctx.sliderData.fetchStageResources();
    secondResources.resolve({
      resources: [
        {
          id: 22,
          name: 'new_resource',
          method: 'GET',
          path: '/new',
          has_openapi_schema: true,
          isOverflow: false,
        },
      ],
    } as unknown as IVersionDetailData);
    await refreshPromise;
    expect(ctx.sliderData.resourceList.value.map(item => item.name)).toEqual(['new_resource']);

    firstResources.resolve(createVersionDetail());
    await openPromise;
    await flushPromises();
    expect(ctx.sliderData.resourceList.value.map(item => item.name)).toEqual(['new_resource']);
  });

  it('快速切换 Prompt 时只应用最后一次详情请求', async () => {
    const ctx = mountSliderData({
      serverId: 9,
      isEnablePrompt: false,
    });
    const firstDetail = createDeferred<IPromptDetailData>();
    const secondDetail = createDeferred<IPromptDetailData>();
    vi.mocked(getServerPromptsDetail)
      .mockReturnValueOnce(firstDetail.promise)
      .mockReturnValueOnce(secondDetail.promise);

    ctx.sliderData.curPromptData.value = {
      id: 1,
      name: 'p1',
      code: 'p1',
      is_public: true,
    };
    const firstRequest = ctx.sliderData.fetchPromptResourcesDetail();

    ctx.sliderData.curPromptData.value = {
      id: 2,
      name: 'p2',
      code: 'p2',
      is_public: true,
    };
    const secondRequest = ctx.sliderData.fetchPromptResourcesDetail();

    expect(ctx.sliderData.promptDetailLoading.value).toBe(true);

    secondDetail.resolve({
      prompts: [
        {
          id: 2,
          content: 'new-content',
        },
      ],
    } as unknown as IPromptDetailData);
    await secondRequest;

    firstDetail.resolve({
      prompts: [
        {
          id: 1,
          content: 'old-content',
        },
      ],
    } as unknown as IPromptDetailData);
    await firstRequest;

    expect(getServerPromptsDetail).toHaveBeenNthCalledWith(1, 42, { ids: [1] });
    expect(getServerPromptsDetail).toHaveBeenNthCalledWith(2, 42, { ids: [2] });
    expect(ctx.sliderData.curPromptData.value.id).toBe(2);
    expect(ctx.sliderData.curPromptData.value.content).toBe('new-content');
    expect(ctx.sliderData.promptDetailLoading.value).toBe(false);
  });
});
