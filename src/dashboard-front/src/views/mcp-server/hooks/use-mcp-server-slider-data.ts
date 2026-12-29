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

import { Message } from 'bkui-vue';
import type { ISearchItem } from 'bkui-vue/lib/search-select/utils.d';
import { cloneDeep, uniq } from 'lodash-es';
import type { ComputedRef, Ref } from 'vue';
import { getVersionDetail } from '@/services/source/gateway/resource-version';
import { getStageList } from '@/services/source/gateway/stage';
import {
  getMcpCategoryList,
  getServer,
  getServerPrompts,
  getServerPromptsDetail,
} from '@/services/source/gateway/mcp-server/server';
import type {
  IMCPServerRemotePromptsOutput,
  IMCPServerRetrieveOutput,
} from '@/services/types/gateway/mcp-server/server.ts';
import type { IStageListOutput } from '@/services/types/gateway/stage.ts';
import { t } from '@/locales';
import type {
  IMCPFormData,
  IMCPSelections,
  IMCPServerCategory,
  IMCPServerPrompt,
  IMCPServerTool,
  IMCPTabType,
} from '@/types/mcp-server';
import { DEFAULT_MCP_FORM_DATA } from '@/views/mcp-server/components/mcp-server-form-defaults';
import { MCP_PROTOCOL_STREAMABLE_HTTP } from '@/constants';

type IResourceTabItem = {
  label: string
  value: IMCPTabType
  required: boolean
};

export interface IUseMcpServerSliderDataOptions {
  gatewayId: ComputedRef<number | undefined>
  // 使用 getter 读取最新的编辑对象 ID，避免组件 setup 时捕获初始值 0
  getServerId: () => number
  isEditMode: ComputedRef<boolean>
  isEnablePrompt: ComputedRef<boolean>
  formData: Ref<IMCPFormData>
  toolSelections: Ref<IMCPSelections[]>
  promptSelections: Ref<IMCPServerPrompt[]>
  clearValidate: () => void
  initSidebarFormData: (data?: unknown) => void
  syncToolTableSelection: (selections: IMCPSelections[]) => void
  syncPromptTableSelection: (selections: IMCPServerPrompt[]) => void
}

/**
 * MCP Server 抽屉数据加载与分片回显逻辑：
 * - 负责环境、资源、分类、Prompt 与详情数据的请求
 * - 通过会话序号和 Prompt 详情请求序号丢弃过期响应
 * - 关闭/卸载时清理分片渲染定时器与复用集合
 */
export function useMcpServerSliderData(options: IUseMcpServerSliderDataOptions) {
  const {
    gatewayId,
    getServerId,
    isEditMode,
    isEnablePrompt,
    formData,
    toolSelections,
    promptSelections,
    clearValidate,
    initSidebarFormData,
    syncToolTableSelection,
    syncPromptTableSelection,
  } = options;

  // 持久化实例，仅创建一次
  const resourceNameToIndexMap = new Map<string, number>();
  const authorizedPromptIds = new Set<number>();
  let clearMapTimer: ReturnType<typeof setTimeout> | null = null;
  // 每次打开/关闭抽屉递增，用于丢弃上一轮会话尚未返回的异步结果与分片渲染回调
  let sliderSessionId = 0;
  // Prompt 详情请求序号，防止快速切换 Prompt 时旧响应覆盖新选中项
  let promptDetailRequestId = 0;
  // 环境资源请求序号，防止切换环境或手动刷新时旧响应覆盖新候选列表
  let stageResourcesRequestId = 0;

  const resourceTabList = shallowRef<IResourceTabItem[]>([
    {
      label: t('工具'),
      value: 'tool',
      required: true,
    },
    {
      label: 'Prompt',
      value: 'prompt',
      required: false,
    },
  ]);
  const stageList = ref<IStageListOutput[]>([]);
  const resourceList = ref<IMCPServerTool[]>([]);
  const promptTableData = ref<IMCPServerPrompt[]>([]);
  const noPermPrompt = ref<IMCPServerPrompt[]>([]);
  const promptLabels = ref<ISearchItem[]>([]);
  const categoriesList = ref<IMCPServerCategory[]>([]);
  const hiddenCategoriesList = ref<IMCPServerCategory[]>([]);
  const resourceNameList = ref<string[]>([]);
  const curPromptData = ref<Partial<IMCPServerPrompt>>({});
  const searchLoading = ref(false);
  const promptDetailLoading = ref(false);
  // 线上已保存的免审批状态，用于判断切换开关是否需要二次确认
  const savedPermissionAutoApproveEnabled = ref(DEFAULT_MCP_FORM_DATA.permission_auto_approve_enabled);

  const stage = computed(() => stageList.value.find(sg => sg.id === formData.value.stage_id));

  const getDiffFormData = () => {
    return {
      formData: formData.value,
      toolSelections: toolSelections.value,
      promptSelections: promptSelections.value,
    };
  };

  const cleanupSession = () => {
    sliderSessionId += 1;
    promptDetailRequestId += 1;
    stageResourcesRequestId += 1;
    if (clearMapTimer) {
      clearTimeout(clearMapTimer);
      clearMapTimer = null;
    }
    resourceNameToIndexMap.clear();
    authorizedPromptIds.clear();
  };

  const resetServerData = () => {
    cleanupSession();
    searchLoading.value = false;
    promptDetailLoading.value = false;
    stageList.value = [];
    resourceList.value = [];
    promptTableData.value = [];
    promptLabels.value = [];
    noPermPrompt.value = [];
    categoriesList.value = [];
    hiddenCategoriesList.value = [];
    resourceNameList.value = [];
    curPromptData.value = {};
    savedPermissionAutoApproveEnabled.value = DEFAULT_MCP_FORM_DATA.permission_auto_approve_enabled;
  };

  // 收集当前未提交的自定义工具别名（排除与资源原名一致的默认值），刷新候选列表时按资源 ID 保留
  const collectCustomToolAliases = () => {
    const aliasById = new Map<number, string>();
    for (const item of resourceList.value) {
      if (item.id != null && item.tool_name && item.tool_name !== item.name) {
        aliasById.set(item.id, item.tool_name);
      }
    }
    for (const item of toolSelections.value) {
      if (item.id != null && item.tool_name && item.tool_name !== item.name && !aliasById.has(item.id)) {
        aliasById.set(item.id, item.tool_name);
      }
    }
    return aliasById;
  };

  const buildToolSelectionSnapshot = (resourceNames: string[], toolNames: string[]) => {
    if (!resourceNames?.length) return [];
    const nameToIndex = new Map<string, number>();
    resourceNames.forEach((name, index) => nameToIndex.set(name, index));
    const hasToolNames = toolNames?.length > 0;
    return resourceList.value
      .map((item: IMCPServerTool) => {
        const nameIndex = nameToIndex.get(item.name);
        return {
          ...item,
          tool_name: hasToolNames && nameIndex !== undefined ? (toolNames[nameIndex] || item.name) : item.name,
        };
      })
      .filter(item => nameToIndex.has(item.name))
      .map(({ name, id, tool_name, contexts }: IMCPSelections) => ({
        name,
        id,
        tool_name: tool_name || name,
        contexts,
      }));
  };

  const buildPromptSelectionSnapshot = (prompts: IMCPServerPrompt[]) => {
    const authorizedIds = new Set(promptTableData.value.map(item => item.id));
    return (prompts ?? []).map((item: IMCPServerPrompt) => ({
      ...item,
      is_no_perm: !authorizedIds.has(item.id),
    }));
  };

  const fetchStageResources = async ({
    preserveAliases = false,
    sessionId = sliderSessionId,
  }: {
    preserveAliases?: boolean
    sessionId?: number
  } = {}) => {
    const requestId = ++stageResourcesRequestId;
    const aliasById = preserveAliases ? collectCustomToolAliases() : undefined;
    try {
      if (sessionId !== sliderSessionId) return;
      searchLoading.value = true;
      if (stage.value?.resource_version?.id) {
        const response = await getVersionDetail(
          gatewayId.value!,
          stage.value.resource_version.id,
          {
            stage_id: stage.value.id,
            // @ts-expect-error source 参数用于 MCP Server 筛选
            source: 'mcp_server',
          },
        );
        if (sessionId !== sliderSessionId || requestId !== stageResourcesRequestId) return;
        const nextResources = response.resources || [];
        resourceList.value = aliasById?.size
          ? nextResources.map((item) => {
            const alias = aliasById.get(item.id);
            return alias
              ? {
                ...item,
                tool_name: alias,
              }
              : item;
          })
          : nextResources;
      }
      else {
        resourceList.value = [];
      }
    }
    finally {
      if (sessionId === sliderSessionId && requestId === stageResourcesRequestId) {
        searchLoading.value = false;
      }
    }
  };

  const fetchStageList = async ({
    preserveAliases = false,
    sessionId = sliderSessionId,
  }: {
    preserveAliases?: boolean
    sessionId?: number
  } = {}) => {
    const response = await getStageList(gatewayId.value!);
    if (sessionId !== sliderSessionId) return;
    stageList.value = response || [];
    if (!formData.value.stage_id) {
      formData.value.stage_id = stageList.value.find(sg => sg.status === 1)?.id ?? 0;
    }
    if (formData.value.stage_id) {
      await fetchStageResources({
        preserveAliases,
        sessionId,
      });
    }
  };

  // 兼容旧版浏览器无法识别requestIdleCallback
  const scheduleIdle = (callback: () => void, timeout = 3000): void => {
    if (typeof requestIdleCallback === 'function') {
      requestIdleCallback(callback, { timeout });
    }
    else {
      setTimeout(callback, 0);
    }
  };

  /**
   * 工具资源渲染（分片处理，不阻塞主线程）
   * @param resource_names 资源名称列表
   * @param tool_names 工具名称列表
   */
  const renderToolResource = (resource_names: string[], tool_names: string[]) => {
    if (clearMapTimer) {
      clearTimeout(clearMapTimer);
      clearMapTimer = null;
    }

    const sessionId = sliderSessionId;
    try {
      if (!resource_names?.length) {
        return;
      }

      // 清空复用的Map（避免旧数据干扰）
      resourceNameToIndexMap.clear();
      const chunkSize = 50;
      let currentIndex = 0;
      const hasToolNames = tool_names?.length > 0;

      const processChunk = () => {
        if (sessionId !== sliderSessionId) return;
        const endIndex = Math.min(currentIndex + chunkSize, resource_names.length);
        for (let i = currentIndex; i < endIndex; i++) {
          resourceNameToIndexMap.set(resource_names[i], i);
        }
        currentIndex = endIndex;

        // 未处理完则继续分片
        if (currentIndex < resource_names.length) {
          // 兼容旧版浏览器无法识别requestIdleCallback
          scheduleIdle(processChunk);
          return;
        }

        // 给 resourceList 追加 tool_name
        const updatedResourceList = resourceList.value.map((item: IMCPServerTool) => {
          const nameIndex = resourceNameToIndexMap.get(item.name);
          return {
            ...item,
            tool_name: hasToolNames && nameIndex !== undefined ? (tool_names[nameIndex] || item.name) : item.name,
          };
        });
        resourceList.value = updatedResourceList;

        // 过滤出匹配的资源项
        const resourceToolData = updatedResourceList.filter(item =>
          resourceNameToIndexMap.has(item.name));
        // 分片更新：先更20条，快速渲染
        toolSelections.value = resourceToolData.slice(0, 20).map(({
          id,
          name,
          tool_name,
          contexts,
        }: IMCPSelections) => {
          return {
            name,
            id,
            tool_name: tool_name || name,
            contexts,
          };
        });

        // 剩余数据异步更新，确保DOM挂载
        setTimeout(() => {
          if (sessionId !== sliderSessionId) return;
          toolSelections.value = resourceToolData.map(({ name, tool_name, id, contexts }: IMCPSelections) => {
            return {
              name,
              id,
              tool_name: tool_name || name,
              contexts,
            };
          });
          syncToolTableSelection(toolSelections.value);
          // 延迟清空Map，确保数据使用完成
          clearMapTimer = setTimeout(() => {
            resourceNameToIndexMap.clear();
            clearMapTimer = null;
          }, 500);
        }, 0);
      };

      // 启动分片处理
      processChunk();
    }
    catch {
      if (sessionId === sliderSessionId) {
        resourceNameToIndexMap.clear();
      }
    }
  };

  /**
   * Prompt 资源渲染（分片处理，不阻塞主线程）
   * @param prompts Prompt 数据列表
   */
  const renderPromptResource = (prompts: IMCPServerPrompt[]) => {
    const sessionId = sliderSessionId;
    try {
      if (!prompts?.length) {
        return;
      }

      // 清空复用的Set
      authorizedPromptIds.clear();
      const chunkSize = 50;
      let currentIndex = 0;

      const processPromptChunk = () => {
        if (sessionId !== sliderSessionId) return;
        const endIndex = Math.min(currentIndex + chunkSize, promptTableData.value.length);
        for (let i = currentIndex; i < endIndex; i++) {
          authorizedPromptIds.add(promptTableData.value[i].id);
        }
        currentIndex = endIndex;

        if (currentIndex < promptTableData.value.length) {
          // 兼容旧版浏览器无法识别requestIdleCallback
          scheduleIdle(processPromptChunk);
        }
        else {
          // 处理无权限数据
          noPermPrompt.value = prompts
            .filter((item: IMCPServerPrompt) => !authorizedPromptIds.has(item.id))
            .map((item: IMCPServerPrompt) => ({
              ...item,
              is_no_perm: true,
            }));

          // 分片更新
          promptSelections.value = prompts.slice(0, 20).map((item: IMCPServerPrompt) => ({
            ...item,
            is_no_perm: !authorizedPromptIds.has(item.id),
          }));

          setTimeout(() => {
            if (sessionId !== sliderSessionId) return;
            promptSelections.value = prompts.map((item: IMCPServerPrompt) => ({
              ...item,
              is_no_perm: !authorizedPromptIds.has(item.id),
            }));

            // 合并无权限数据（避免与已有列表重复，避免竞态下同一 Prompt 出现两次）
            const existingPromptIds = new Set(promptTableData.value.map(item => item.id));
            const noPermPromptsToAppend = noPermPrompt.value.filter(item => !existingPromptIds.has(item.id));
            if (noPermPromptsToAppend.length) {
              promptTableData.value.push(...noPermPromptsToAppend);
              if (Object.keys(curPromptData.value).length === 0 && promptTableData.value.length) {
                curPromptData.value = { ...promptTableData.value[0] };
              }
            }
            syncPromptTableSelection(promptSelections.value);
            // 延迟清空Set
            setTimeout(() => {
              if (sessionId === sliderSessionId) {
                authorizedPromptIds.clear();
              }
            }, 500);
          }, 0);
        }
      };

      processPromptChunk();
    }
    catch {
      if (sessionId === sliderSessionId) {
        authorizedPromptIds.clear();
      }
    }
  };

  const fetchServer = async (sessionId = sliderSessionId) => {
    let initialSnapshot: {
      formData: IMCPFormData
      toolSelections: IMCPSelections[]
      promptSelections: IMCPServerPrompt[]
    } | null = null;
    try {
      const response = await getServer(gatewayId.value!, getServerId());
      if (sessionId !== sliderSessionId) return;

      const {
        name = '',
        title = '',
        description = '',
        url = '',
        protocol_type = MCP_PROTOCOL_STREAMABLE_HTTP,
        labels = [] as string[],
        oauth2_public_client_enabled = false,
        oauth2_personal_client_enabled = false,
        is_public = true,
        raw_response_enabled = false,
        permission_auto_approve_enabled = DEFAULT_MCP_FORM_DATA.permission_auto_approve_enabled,
        stage: serverStage = { id: 0 },
        resource_names = [],
        tool_names = [],
        prompts = [],
        categories = [],
      } = (response ?? {}) as IMCPServerRetrieveOutput;

      formData.value = {
        ...formData.value,
        name,
        title,
        url,
        description,
        labels,
        is_public,
        oauth2_public_client_enabled,
        oauth2_personal_client_enabled,
        raw_response_enabled,
        permission_auto_approve_enabled,
        stage_id: serverStage.id || 0,
        protocol_type,
        categories: (categories as IMCPServerCategory[]).map((item: IMCPServerCategory) => item.name || ''),
      };
      savedPermissionAutoApproveEnabled.value = permission_auto_approve_enabled;
      // 离开确认基线取接口回显值，后续分片渲染期间的用户编辑不会被当作初始状态
      const initialFormData = cloneDeep(formData.value);
      // 缓存已存量的工具
      resourceNameList.value = resource_names;
      // 获取已存在但不需要显示在页面上的分类
      hiddenCategoriesList.value = (categories as IMCPServerCategory[]).filter((item: IMCPServerCategory) =>
        !categoriesList.value.map((v: IMCPServerCategory) => v.name).includes(item.name));

      try {
        await fetchStageList({ sessionId });
      }
      finally {
        if (sessionId === sliderSessionId) {
          // fetchStageList 可能自动选中默认环境，基线同步该初始化结果
          if (!initialFormData.stage_id && formData.value.stage_id) {
            const defaultStageId = stageList.value.find(sg => sg.status === 1)?.id ?? 0;
            if (defaultStageId && formData.value.stage_id === defaultStageId) {
              initialFormData.stage_id = defaultStageId;
            }
          }
          initialSnapshot = {
            formData: initialFormData,
            toolSelections: buildToolSelectionSnapshot(resource_names, tool_names),
            promptSelections: buildPromptSelectionSnapshot(prompts as IMCPServerPrompt[]),
          };
          // 启动资源渲染（微任务执行，不阻塞主线程）
          queueMicrotask(() => {
            if (sessionId === sliderSessionId) {
              renderToolResource(resource_names, tool_names);
            }
          });
          queueMicrotask(() => {
            if (sessionId === sliderSessionId) {
              renderPromptResource(prompts as IMCPServerPrompt[]);
            }
          });
        }
      }
    }
    catch {
      if (sessionId === sliderSessionId) {
        formData.value = cloneDeep(DEFAULT_MCP_FORM_DATA);
        savedPermissionAutoApproveEnabled.value = DEFAULT_MCP_FORM_DATA.permission_auto_approve_enabled;
        initialSnapshot = {
          formData: cloneDeep(formData.value),
          toolSelections: [],
          promptSelections: [],
        };
      }
    }
    finally {
      if (sessionId === sliderSessionId) {
        initSidebarFormData(initialSnapshot ?? getDiffFormData());
      }
    }
  };

  const fetchPromptResourcesDetail = async (sessionId = sliderSessionId) => {
    const requestId = ++promptDetailRequestId;
    promptDetailLoading.value = true;
    try {
      const res: IMCPServerRemotePromptsOutput = await getServerPromptsDetail(
        gatewayId.value!,
        {
          ids: [curPromptData.value.id as number],
        },
      );
      if (sessionId !== sliderSessionId || requestId !== promptDetailRequestId) return;
      curPromptData.value = Object.assign(curPromptData.value, res?.prompts?.[0] ?? {});
    }
    catch {
      if (sessionId === sliderSessionId && requestId === promptDetailRequestId) {
        curPromptData.value = {};
      }
    }
    finally {
      if (sessionId === sliderSessionId && requestId === promptDetailRequestId) {
        promptDetailLoading.value = false;
      }
    }
  };

  const fetchPromptResources = async (sessionId = sliderSessionId) => {
    const res: IMCPServerRemotePromptsOutput = await getServerPrompts(gatewayId.value!);
    if (sessionId !== sliderSessionId) return;
    promptTableData.value = res?.prompts ?? [];

    if (promptTableData.value.length) {
      curPromptData.value = promptTableData.value[0];
      const allLabels = promptTableData.value.map((item: IMCPServerPrompt) => item?.labels ?? []).flat(1);
      promptLabels.value = uniq(allLabels).map((item: string) => {
        return {
          name: item,
          id: item,
        };
      });
      // 详情仅用于右侧预览，不阻塞服务详情与工具回填
      fetchPromptResourcesDetail(sessionId);
    }
  };

  // 获取MCP分类
  const fetchCategoryList = async (sessionId = sliderSessionId) => {
    const res = await getMcpCategoryList(gatewayId.value!);
    if (sessionId !== sliderSessionId) return;
    categoriesList.value = (res ?? []).map((cg: IMCPServerCategory) => {
      return {
        ...cg,
        tips: cg.description,
        id: cg.id,
      };
    });
  };

  /**
   * 获取公共异步数据（提取重复逻辑，降低耦合）
   * @param {boolean} isPromptEnabled  是否启用 Prompt 功能
   */
  const fetchCommonData = async (isPromptEnabled: boolean, sessionId = sliderSessionId) => {
    // 编辑态只需分类与 Prompt 候选列表，环境与资源由 fetchServer 负责
    const requestList = isEditMode.value
      ? [fetchCategoryList(sessionId)]
      : [fetchStageList({ sessionId }), fetchCategoryList(sessionId)];
    // 启用 Prompt 时，追加 Prompt 资源请求
    if (isPromptEnabled) {
      requestList.push(fetchPromptResources(sessionId));
    }
    else {
      // 禁用 Prompt 时，过滤掉 prompt 相关的标签
      resourceTabList.value = resourceTabList.value.filter(item => !['prompt'].includes(item.value));
    }
    if (requestList.length) {
      const results = await Promise.allSettled(requestList);
      if (sessionId !== sliderSessionId) return;
      // 处理单个请求的失败情况
      results.forEach((result) => {
        if (result.status === 'rejected') {
          Message({
            theme: 'error',
            message: JSON.stringify(result?.reason?.stack),
          });
        }
      });
    }
  };

  // 获取常用环境列表 分类列表数据，设置默认初始化表单
  const getCommonListData = async (sessionId = sliderSessionId) => {
    await fetchCommonData(isEnablePrompt.value, sessionId);
    if (sessionId !== sliderSessionId) return;
    // 编辑态初始化基线由 fetchServer 按接口回显结果统一建立
    if (!isEditMode.value) {
      initSidebarFormData(getDiffFormData());
    }
  };

  /**
   * 处理 isShow 状态变化的数据加载逻辑
   * @param {boolean} isShowVal 当前 isShow 的值
   */
  const handleIsShowChange = async (isShowVal: boolean) => {
    // 仅在 isShow 为 true 时执行后续逻辑
    if (!isShowVal) return;

    const sessionId = ++sliderSessionId;
    clearValidate();
    try {
      if (isEditMode.value) {
        // 分类与 Prompt 候选列表并行加载，且不等待 Prompt 预览详情，避免阻塞服务回填
        await getCommonListData(sessionId);
        if (sessionId !== sliderSessionId) return;
        await fetchServer(sessionId);
        if (sessionId !== sliderSessionId) return;
      }
      else {
        await getCommonListData(sessionId);
      }
    }
    catch {
      // 接口错误由请求层统一提示，避免关闭抽屉后遗留未处理的 Promise 拒绝
    }
  };

  onBeforeUnmount(() => {
    cleanupSession();
  });

  return {
    resourceTabList,
    stageList,
    resourceList,
    promptTableData,
    promptLabels,
    categoriesList,
    hiddenCategoriesList,
    resourceNameList,
    curPromptData,
    searchLoading,
    promptDetailLoading,
    savedPermissionAutoApproveEnabled,
    getDiffFormData,
    handleIsShowChange,
    fetchStageList,
    fetchStageResources,
    fetchPromptResourcesDetail,
    resetServerData,
  };
}
