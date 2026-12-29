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

<template>
  <BkSideslider
    v-model:is-show="isShow"
    :title="sliderTitle"
    :width="1280"
    class="create-mcp-slider"
    :class="[
      {
        'enabled-oauth2-public-client': isExistOAuthData,
        'app-auth-mcp-slider': isEnabledOAuth && appAuthStatusList.length > 0
      }
    ]"
    quick-close
    :before-close="handleBeforeClose"
    @hidden="handleCancel"
  >
    <template #default>
      <div class="slider-content">
        <div class="main">
          <BkAlert
            v-if="noValidStage"
            class="mb-24px"
            theme="warning"
          >
            {{ t('没有可用的环境') }}
          </BkAlert>
          <BkForm
            ref="formRef"
            :model="formData"
            form-type="vertical"
          >
            <!-- 基础表单组件 -->
            <div class="bg-white p-16px pb-24px mb-24px">
              <ServerBasicForm
                ref="serverBasicFormRef"
                v-model:form-data="formData"
                :is-show-slider="isShow"
                :stage-list="stageList"
                :no-valid-stage="noValidStage"
                :is-edit-mode="isEditMode"
                :categories-list="categoriesList"
                :saved-permission-auto-approve-enabled="savedPermissionAutoApproveEnabled"
                @stage-change="handleStageSelectChange"
              />
            </div>
            <div class="bg-white p-16px mb-24px">
              <OAuthSwitcher
                v-model:form-data="formData"
                field="oauth2_public_client_enabled"
                :is-show="isShowPublicClient"
                :title="t('OAuth2 公开客户端模式')"
                :description="t('开启后，用户通过浏览器 OAuth2 授权即可使用，无需手动配置 API 凭证。票据将以 public 公开应用身份签发。')"
                icon="oauth2"
                @oauth-change="updateSliderContentHeight"
              />
              <OAuthSwitcher
                v-model:form-data="formData"
                field="oauth2_personal_client_enabled"
                :is-show="isShowPersonalClient"
                :title="t('个人令牌')"
                :description="t('开启后，用户可以使用个人令牌调用该 MCP Server。')"
                icon="user-token"
                @oauth-change="updateSliderContentHeight"
              >
                <template
                  v-if="personalTokenLink"
                  #externalDescription
                >
                  <BkButton
                    size="small"
                    theme="primary"
                    text
                    class="text-12px!"
                    @click="handleViewDoc"
                  >
                    {{ t('查看文档') }}
                  </BkButton>
                </template>
              </OAuthSwitcher>
              <!-- 资源选择表格 -->
              <BkFormItem
                class="resource-table-form-item"
                :class="activeTab"
              >
                <template #label>
                  <div class="resource-form-item-label">
                    <div
                      v-for="item of resourceTabList"
                      :key="item.value"
                      class="label-text"
                      :class="{ 'is-active': activeTab === item.value }"
                      @click="handleMcpTypeChange(item.value)"
                    >
                      <span>{{ item.label }}</span>
                      <span
                        v-if="item.required"
                        class="required-mark"
                      >
                        *
                      </span>
                    </div>
                  </div>
                </template>
                <div
                  v-if="['tool'].includes(activeTab)"
                  class="flex items-center justify-between h-40px px-24px"
                >
                  <div class="resource-tips">
                    {{ t('请从已经发布到该环境的资源列表选取资源作为 MCP Server 的工具') }}
                  </div>
                  <BkButton
                    :disabled="noValidStage || !isCurrentStageValid"
                    text
                    theme="primary"
                    class="text-14px!"
                    @click="handleRefreshClick"
                  >
                    <AgIcon
                      class="mr-4px"
                      name="refresh-line"
                    />
                    {{ t('刷新') }}
                  </BkButton>
                </div>
                <div
                  ref="resourceRef"
                  class="resource-selector-wrapper"
                  :class="[{
                    'has-top-border': ['tool'].includes(activeTab)
                  }]"
                >
                  <div class="selector-main">
                    <BkResizeLayout
                      ref="resizeLayoutRef"
                      :max="resizeLayoutConfig.max"
                      :min="resizeLayoutConfig.min"
                      :initial-divide="`${resizeLayoutConfig.max}px`"
                      :border="false"
                      @resizing="handleResizeLayout"
                    >
                      <template #aside>
                        <div
                          v-if="['tool'].includes(activeTab)"
                          class="bg-white h-full px-24px pt-16px min-w-280px"
                        >
                          <div class="lh-22px color-#4d4f56 text-14px font-700 pb-16px">
                            {{ t('资源列表') }}
                          </div>
                          <div class="mb-16px">
                            <BkInput
                              v-model="filterKeyword"
                              :disabled="noValidStage"
                              type="search"
                            />
                          </div>
                          <div ref="toolTableRegion">
                            <BkLoading
                              :loading="searchLoading"
                              :z-index="99"
                            >
                              <AgTable
                                ref="toolTableRef"
                                v-model:table-data="filteredToolList"
                                cache-identifier="mcp-create-tool-table"
                                class="mb-16px!"
                                show-selection
                                local-page
                                :auto-height="false"
                                :show-settings="false"
                                :show-first-full-row="toolSelections.length > 0"
                                :disabled-check-selection="isToolSelectionDisabled"
                                :columns="toolTableColumns"
                                :table-empty-type="toolTableEmptyType"
                                :filter-value="toolFilterData"
                                :row-class-name="handleSetToolRowClass"
                                @filter-change="handleToolFilterChange"
                                @clear-filter="handleToolClearFilter"
                                @clear-selection="handleToolClearSelection"
                                @selection-change="handleToolSelectionChange"
                              >
                                <template #selectionPopoverContent="row">
                                  <div class="flex items-center">
                                    <div>{{ getToolSelectionTip(row) }}</div>
                                    <div
                                      v-if="!row.has_openapi_schema && !isProgrammableGateway"
                                      class="ml-16px color-#699df4 cursor-pointer"
                                      @click="handleToolNameClick(row)"
                                    >
                                      <AgIcon
                                        name="jump"
                                        color="#699df4"
                                        class="mr-6px"
                                      />
                                      {{ t('去配置') }}
                                    </div>
                                    <div
                                      v-if="requiresShorterToolName(row) && row.has_openapi_schema"
                                      class="font-700"
                                    >
                                      {{ t('请缩短工具名称。') }}
                                    </div>
                                  </div>
                                </template>
                              </AgTable>
                            </BkLoading>
                          </div>
                        </div>
                        <template v-if="['prompt'].includes(activeTab)">
                          <BkResizeLayout
                            initial-divide="366px"
                            class="bg-white h-full!"
                            :border="false"
                          >
                            <template #aside>
                              <div class="p-16px">
                                <BkSearchSelect
                                  v-model="filterPromptValues"
                                  :data="filterPromptConditions"
                                  :placeholder="t('搜索中英文名、标签、内容、修改人')"
                                  value-split-code="+"
                                  class="mb-16px"
                                  clearable
                                  unique-select
                                  value-behavior="need-key"
                                />
                                <div ref="promptTableRegion">
                                  <BkLoading
                                    :loading="searchLoading"
                                    :z-index="99"
                                  >
                                    <AgTable
                                      ref="promptTableRef"
                                      v-model:table-data="filteredPromptList"
                                      cache-identifier="mcp-create-prompt-table"
                                      resizable
                                      local-page
                                      show-selection
                                      :auto-height="false"
                                      :show-settings="false"
                                      :show-first-full-row="promptSelections.length > 0"
                                      :row-class-name="handleSetPromptRowClass"
                                      :columns="promptTableColumns"
                                      :table-empty-type="promptTableEmptyType"
                                      @clear-filter="handlePromptClearFilter"
                                      @clear-selection="handlePromptClearSelection"
                                      @selection-change="handlePromptSelectionChange"
                                      @row-click="handlePromptRowClick"
                                    />
                                  </BkLoading>
                                </div>
                              </div>
                            </template>
                            <template #main>
                              <BkLoading :loading="promptDetailLoading">
                                <div class="mt-16px px-24px">
                                  <div
                                    v-if="Object.keys(curPromptData)?.length"
                                    class="p-16px pb-8px prompt-row-detail"
                                  >
                                    <div class="flex items-center gap-4px">
                                      <div class="max-w-85% min-w-0 flex text-14px font-700 color-#4d4f56">
                                        <div
                                          v-bk-tooltips="{
                                            placement:'top',
                                            content: `${curPromptData.name} (${curPromptData?.code})`,
                                            disabled: !isOverflow,
                                            extCls: 'max-w-794px',
                                          }"
                                          class="w-full truncate"
                                          @mouseenter="(e: MouseEvent) => handleMouseenter(e)"
                                          @mouseleave="handleMouseleave"
                                        >
                                          {{ curPromptData?.name ?? '--' }}
                                        </div>
                                      </div>
                                      <div class="flex items-center">
                                        <BkTag
                                          :theme="curPromptData?.is_public ? 'success' : 'warning'"
                                        >
                                          {{ curPromptData?.is_public ? t('公开') : t('私有') }}
                                        </BkTag>
                                        <BkTag
                                          v-if="curPromptData?.is_no_perm"
                                          class="ml-4px"
                                        >
                                          {{ t('无权限') }}
                                        </BkTag>
                                      </div>
                                    </div>
                                    <template v-if="!curPromptData.is_no_perm">
                                      <div class="mt-12px lh-22px text-14px">
                                        <code
                                          v-bk-xss-html="curPromptData?.content"
                                          class="color-#4d4f56 break-all whitespace-pre-line font-unset"
                                        />
                                      </div>
                                      <div
                                        v-if="curPromptData?.labels?.length"
                                        class="mt-12px"
                                      >
                                        <BkTag
                                          v-for="label of curPromptData?.labels"
                                          :key="label"
                                          class="mr-4px mb-8px"
                                        >
                                          {{ label }}
                                        </BkTag>
                                      </div>
                                    </template>
                                  </div>
                                </div>
                              </BkLoading>
                            </template>
                          </BkResizeLayout>
                        </template>
                      </template>
                      <template #main>
                        <McpSelectionPreview
                          :active-tab="activeTab"
                          :selections="activeSelections"
                          :is-enabled-o-auth="isEnabledOAuth"
                          :preview-width="resizePreviewWidth"
                          :preview-list-style="selectionPreviewStyle"
                          @remove="removePreviewSelection"
                          @clear="handleClearSelections(activeTab)"
                        />
                      </template>
                    </BkResizeLayout>
                  </div>
                </div>
              </BkFormItem>
            </div>
          </BkForm>
        </div>
      </div>
    </template>
    <template #footer>
      <div
        ref="footerRef"
        class="w-full bg-white px-24px z-999"
      >
        <OAuthAlert
          v-if="isExistOAuthData"
          class="my-8px"
          :is-edit-mode="isEditMode"
          :is-enabled-personal-client="isEnabledPersonalClient"
          :is-enabled-public-client="isEnabledPublicClient"
          :app-auth-status-list="appAuthStatusList"
          @on-expand="updateSliderContentHeight"
        />
        <BkButton
          :disabled="noValidStage"
          class="min-w-88px"
          theme="primary"
          :loading="submitLoading"
          @click="handleSubmit"
        >
          {{ appAuthStatusList.length > 0 ? t('已知晓风险并提交') : t('确定') }}
        </BkButton>
        <BkButton
          class="min-w-88px ml-8px"
          @click="handleCancel"
        >
          {{ t('取消') }}
        </BkButton>
      </div>
    </template>
  </BkSideslider>
</template>

<script lang="tsx" setup>
import { openExternalLink } from '@/utils/safe-open';
import { cloneDeep } from 'lodash-es';
import { Tag as BkTag, Form, Input, Message, PopConfirm, ResizeLayout, SearchSelect } from 'bkui-vue';
import type { ISearchItem } from 'bkui-vue/lib/search-select/utils.d';
import type { IFormMethod, ISearchSelectFilter } from '@/types/common';
import { createServer, patchServer } from '@/services/source/gateway/mcp-server/server';
import type {
  IMCPFormData,
  IMCPSelections,
  IMCPServerPrompt,
  IMCPServerTool,
  IMCPTabType,
  IMCPToolSelections,
  ToolNameRowType,
} from '@/types/mcp-server';
import { refDebounced, useElementSize } from '@vueuse/core';
import { useSidebar } from '@/hooks/use-sidebar';
import { popInfoBox } from '@/utils/pop-info-box';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { useMcpServerSliderData } from '@/views/mcp-server/hooks/use-mcp-server-slider-data';
import { t } from '@/locales';
import ServerBasicForm from '@/views/mcp-server/components/ServerBasicForm.vue';
import OAuthSwitcher from '@/views/mcp-server/components/OAuthSwitcher.vue';
import OAuthAlert from '@/views/mcp-server/components/OAuthAlert.vue';
import McpSelectionPreview from '@/views/mcp-server/components/McpSelectionPreview.vue';
import {
  buildMcpServerCreatePayload,
  buildMcpServerUpdatePayload,
} from '@/views/mcp-server/components/mcp-server-submit-payload';
import { DEFAULT_MCP_FORM_DATA } from '@/views/mcp-server/components/mcp-server-form-defaults';
import { filterMcpPrompts } from '@/views/mcp-server/components/mcp-server-prompt-filter';
import { getMcpToolAuthConfig } from '@/views/mcp-server/components/mcp-server-tool-auth';
import {
  createPrivatePromptColumns,
  createPromptTableColumns,
  createToolNameRules,
  createToolTableColumns,
} from '@/views/mcp-server/components/mcp-server-table-columns';
import AgTable, {
  type FilterValue,
  type IAgTableInstance,
  type ITableEmptyType,
  type ITableSelection,
  type RowEventContext,
  type TableRow,
} from '@/components/base/ag-table';

type IResizeLayoutConfig = {
  min: number
  max: number
};

interface IProps { serverId?: number }

const { serverId = 0 } = defineProps<IProps>();

const emit = defineEmits<{ updated: [] }>();

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkSearchSelect: Component = SearchSelect;

const router = useRouter();
const gatewayStore = useGateway();
const envStore = useEnv();
const featureFlagStore = useFeatureFlag();
const { initSidebarFormData, isSidebarClosed } = useSidebar();

let loadingTimer: ReturnType<typeof setTimeout> | null = null;

const footerRef = useTemplateRef<HTMLDivElement>('footerRef');
const resourceRef = useTemplateRef<HTMLDivElement>('resourceRef');
const resizeLayoutRef = useTemplateRef<InstanceType<typeof ResizeLayout>>('resizeLayoutRef');
const toolTableRef = useTemplateRef<IAgTableInstance<IMCPServerTool>>('toolTableRef');
const promptTableRef = useTemplateRef<IAgTableInstance<IMCPServerPrompt>>('promptTableRef');
const toolTableRegion = useTemplateRef<HTMLElement>('toolTableRegion');
const promptTableRegion = useTemplateRef<HTMLElement>('promptTableRegion');
const { height: toolTableHeight } = useElementSize(toolTableRegion, undefined, { box: 'border-box' });
const { height: promptTableHeight } = useElementSize(promptTableRegion, undefined, { box: 'border-box' });
const formRef = useTemplateRef<InstanceType<typeof Form> & IFormMethod>('formRef');
const toolNameRef = ref<InstanceType<typeof Form> & IFormMethod>();
const popoverConfirmRef = ref<InstanceType<typeof PopConfirm>>();
const serverBasicFormRef = useTemplateRef<InstanceType<typeof ServerBasicForm>>('serverBasicFormRef');
const toolNameInputRef = ref<InstanceType<typeof Input> & { focus: () => void }>();
const defaultFormData = ref<IMCPFormData>(cloneDeep(DEFAULT_MCP_FORM_DATA));
const isShow = ref(false);
const submitLoading = ref(false);
const isOverflow = ref(false);
const filterKeyword = ref('');
const activeTab = ref<IMCPTabType>('tool');
const resizePreviewWidth = ref('100%');
const formData = ref<IMCPFormData>(cloneDeep(defaultFormData.value));
const toolFilterData = ref<{
  method?: string[]
  [key: string]: unknown
}>({});
const toolSelections = ref<IMCPSelections[]>([]);
const promptSelections = ref<IMCPServerPrompt[]>([]);
const filterPromptValues = ref<ISearchSelectFilter[]>([]);
const toolNameRowData = ref<ToolNameRowType>({} as ToolNameRowType);

const clearValidate = () => {
  formRef.value?.clearValidate();
};

const gatewayId = computed<number | undefined>(() => gatewayStore.currentGateway?.id);
const isProgrammableGateway = computed<boolean>(() => gatewayStore.isProgrammableGateway);
const isEditMode = computed<boolean>(() => !!serverId);
const isEnablePrompt = computed<boolean>(() => featureFlagStore?.flags?.ENABLE_MCP_SERVER_PROMPT);

const {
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
} = useMcpServerSliderData({
  gatewayId,
  getServerId: () => serverId ?? 0,
  isEditMode,
  isEnablePrompt,
  formData,
  toolSelections,
  promptSelections,
  clearValidate,
  initSidebarFormData,
  syncToolTableSelection: (selections) => {
    toolTableRef.value?.setSelectionData(selections as IMCPServerTool[]);
  },
  syncPromptTableSelection: (selections) => {
    promptTableRef.value?.setSelectionData(selections);
  },
});
const filterKeywordDebounced = refDebounced(filterKeyword, 300);

let resizeLayoutConfig: IResizeLayoutConfig = {
  min: 794,
  max: 800,
};

const stage = computed(() =>
  stageList.value.find(sg => sg.id === formData.value.stage_id));
const stageName = computed<string>(() => stage.value?.name || '');
const serverNamePrefix = computed<string>(() => `${gatewayStore.currentGateway?.name}-${stageName.value}-`);
const sliderTitle = computed<string>(() => {
  return isEditMode.value
    ? t('编辑 {n}', { n: formData.value.name })
    : t('创建 MCP Server');
});
const toolTableEmptyType = computed<ITableEmptyType>(() => filterKeywordDebounced.value?.trim()?.toLowerCase()
  || (toolFilterData.value?.method?.length ?? 0) > 0
  ? 'searchEmpty'
  : 'empty');
const filteredToolList = computed<IMCPServerTool[]>(() => {
  const keyword = filterKeywordDebounced.value.trim().toLowerCase();
  const methodsData = toolFilterData.value?.method ?? [];
  const currentResourceList = resourceList.value;

  return currentResourceList.filter((resource: IMCPServerTool) => {
    const matchKeyword = (() => {
      const targetStr = [
        resource.name,
        resource.path,
        resource.tool_name,
        resource.method,
      ].join(' ').toLowerCase();
      return keyword ? targetStr.includes(keyword) : true;
    })();

    const matchMethods = (() => {
      const validMethodsData = Array.isArray(methodsData)
        ? methodsData.map(m => m?.toString().toUpperCase().trim())
        : [];
      if (validMethodsData.length === 0) return true;

      return Boolean(resource.method && validMethodsData.includes(resource.method));
    })();

    return matchKeyword && matchMethods;
  });
});
const filteredPromptList = computed<IMCPServerPrompt[]>(() =>
  filterMcpPrompts(promptTableData.value, filterPromptValues.value));
const promptTableEmptyType = computed<ITableEmptyType>(() =>
  filteredPromptList.value.length < 1 && filterPromptValues.value.length > 0 ? 'searchEmpty' : 'empty');
// 预览和提交读取同一批选中项，行内编辑工具别名后两处会一起更新。
const activeSelections = computed<IMCPSelections[]>(() =>
  activeTab.value === 'tool' ? toolSelections.value : promptSelections.value);
const filterPromptConditions = computed<ISearchItem[]>(() => [
  {
    name: t('中英文名'),
    id: 'name',
    placeholder: t('请输入中英文名'),
  },
  {
    name: t('标签'),
    id: 'labels',
    placeholder: t('请选择标签'),
    children: promptLabels.value,
    multiple: true,
  },
  {
    name: t('内容'),
    id: 'content',
    placeholder: t('请输入内容'),
  },
  {
    name: t('修改人'),
    id: 'updated_by',
    placeholder: t('请输入修改人'),
  },
]);
const noValidStage = computed<boolean>(() =>
  stageList.value.length > 0 && stageList.value.every(sg => sg.status === 0));
const isCurrentStageValid = computed<boolean>(() =>
  stageList.value.find(sg => sg.id === formData.value.stage_id)?.status === 1);
const isShowPublicClient = computed(() => featureFlagStore?.flags?.ENABLE_MCP_SERVER_OAUTH2_PUBLIC_CLIENT);
const isShowPersonalClient = computed(() => featureFlagStore?.flags?.ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT);
// 公开客户端
const isEnabledPublicClient = computed<boolean>(() =>
  isShowPublicClient.value && formData.value.oauth2_public_client_enabled);
// 个人令牌
const isEnabledPersonalClient = computed<boolean>(() =>
  isShowPersonalClient.value && formData.value.oauth2_personal_client_enabled);
// 处理工具oauth态
const isEnabledOAuth = computed<boolean>(() => isEnabledPublicClient.value || isEnabledPersonalClient.value);
// 选中的应用态工具数据
const appAuthStatusList = computed<IMCPSelections[]>(() => {
  if (!isEnabledOAuth.value) return [];
  return toolSelections.value.filter(item => getMcpToolAuthConfig(item)?.app_verified_required);
});
// 选中工具项是否存在应用态或用户态数据
const isExistOAuthData = computed<boolean>(() =>
  isEnabledOAuth.value && toolSelections.value.some(auth =>
    getMcpToolAuthConfig(auth).auth_verified_required || getMcpToolAuthConfig(auth).app_verified_required));
const mcpServerName = computed(() => isEditMode.value ? formData.value.name : `${serverNamePrefix.value}${formData.value.name}`);
// 服务名称和工具名称共用 64 个字符的限额。
const toolNameLengthLimit = computed(() => 64 - mcpServerName.value.length);
const remainingToolNameCharacters = computed(() =>
  Math.max(0, toolNameLengthLimit.value - (toolNameRowData.value.tool_name?.length ?? 0)));
const personalTokenLink = computed(() => envStore?.env?.DOC_LINKS?.AUTH_PERSONAL_TOKEN);
// 翻页、加载内容或切换页签后，右侧预览按当前表格容器的高度调整。
// 表格容器高度未测量完成时不下发 max-height，避免把预览列表压缩成只剩滚动条的细条。
const selectionPreviewStyle = computed<Record<string, string>>(() => {
  const tableHeight = activeTab.value === 'tool' ? toolTableHeight.value : promptTableHeight.value;
  const style: Record<string, string> = {};
  if (tableHeight > 0) {
    style.maxHeight = `${tableHeight + 32}px`;
  }
  return style;
});

watch(isShow, handleIsShowChange, { immediate: false });

const resetResizeLayout = () => {
  nextTick(() => {
    const modalContentEl = document.querySelector('.create-mcp-slider .bk-modal-content');
    if (modalContentEl) {
      modalContentEl.scrollTop = 0;
    }
    if (!resizeLayoutRef.value) {
      return;
    }
    const asideLayout = resizeLayoutRef.value.asideRef;
    if (asideLayout) {
      Object.assign(asideLayout.style, {
        width: '794px',
        maxWidth: '800px',
        minWidth: '794px',
      });
    }
  });
};

const isToolSelected = (row: IMCPServerTool) => toolSelections.value.some(tool => tool.id === row.id);

const requiresShorterToolName = (row: IMCPServerTool) => {
  // 编辑旧配置时允许保留原先选中的工具。
  if (isEditMode.value && isToolSelected(row) && resourceNameList.value.includes(row.name)) return false;
  const toolName = row.tool_name ?? row.name ?? '';
  return toolName.length > toolNameLengthLimit.value;
};

// 已选工具后来缺失 OpenAPI 声明时，仍要允许用户取消勾选。
const isToolSelectionDisabled = (row: IMCPServerTool) =>
  row.has_openapi_schema ? requiresShorterToolName(row) : !isToolSelected(row);

const getToolSelectionTip = (row: IMCPServerTool) => {
  if (row.has_openapi_schema) {
    return requiresShorterToolName(row)
      ? t('MCP Server 名称 + 工具名称不得超过 64 字符，超限可能导致部分客户端调用失败。')
      : '';
  }
  if (isProgrammableGateway.value) return t('可编程网关请参考框架文档，配置资源请求参数声明');
  return isToolSelected(row)
    ? t('该资源数据有变更，请确认一下请求参数是否正确配置。')
    : t('该资源未配置请求参数声明，不能添加到 MCP');
};

const handleMouseenter = (e: MouseEvent) => {
  const cell = (e.target as HTMLElement).closest('.truncate');
  if (cell) {
    isOverflow.value = cell.scrollWidth > cell.clientWidth;
  }
};

const handleMouseleave = () => {
  isOverflow.value = false;
};

const handleSetToolRowClass = ({ row }: { row: IMCPServerTool }) => {
  if (!row.has_openapi_schema) {
    return 'is-disabled-tool';
  }
  return '';
};

const handleSetPromptRowClass = ({ row }: { row: IMCPServerPrompt }) => {
  if (row.id === curPromptData.value.id) {
    return 'cursor-pointer is-selected-prompt';
  }
  return 'cursor-pointer';
};

const handleResizeLayout = (resizeWidth: number) => {
  resizePreviewWidth.value = `${1168 - resizeWidth}px`;
};

/**
 * 检查是否存在私有Prompt并弹出风险提示框
 * @returns Promise<boolean> - 确认继续返回true，取消返回false
 */
const isExistPrivatePrompt = (): Promise<boolean> => {
  // 此处逻辑是为了强制触发 categories 的 blur 事件以关闭 TagInput 下拉
  serverBasicFormRef.value?.handleCategoriesBlur();
  const privateData = promptSelections.value.filter(item => !item.is_public);
  if (!privateData.length) {
    // 无私有 Prompt 时直接返回 true 表示可继续
    return Promise.resolve(true);
  }
  return new Promise((resolve) => {
    popInfoBox({
      isShow: true,
      type: 'warning',
      title: t('此操作存在风险'),
      class: 'prompt-info-box',
      subTitle: () => {
        return (
          <div>
            <div class="bg-[#f5f7fa] p-16px pt-12px pb-12px mb-16px">
              { formData.value.permission_auto_approve_enabled
                ? t('以下 Prompt 仅在授权空间内可用，添加到 MCP 后，所有经MCP 授权的应用均可访问该 Prompt 信息；开启权限免审批后，应用申请权限将自动通过，请谨慎评估。')
                : t('以下 Prompt 仅在授权空间内可用，添加到 MCP 后，所有经MCP 授权的应用均可访问该 Prompt 信息') }
            </div>
            <AgTable
              tableData={privateData}
              columns={privatePromptColumns}
              resizable
              localPage
              maxHeight={300}
              showPagination={false}
              showSettings={false}
            />
          </div>
        );
      },
      confirmText: t('继续执行'),
      cancelText: t('取消'),
      confirmButtonTheme: 'primary',
      contentAlign: 'left',
      showContentBgColor: true,
      onConfirm: () => resolve(true),
      onCancel: () => resolve(false),
    });
  });
};

const handleSubmit = async (): Promise<void> => {
  if (submitLoading.value) return;

  // 基础表单验证
  const basicFormValidate = serverBasicFormRef.value?.validateForm();
  const isBasicValidate = typeof basicFormValidate === 'boolean' && basicFormValidate;
  const scrollToBasicFormError = () => {
    if (typeof basicFormValidate === 'boolean') return;
    (basicFormValidate as { focus?: () => void }).focus?.();
    const basicFormErrorEl = (basicFormValidate as { $el?: HTMLElement } | undefined)?.$el;
    if (basicFormErrorEl) {
      handleScrollView(basicFormErrorEl);
    }
  };
  try {
    await formRef.value?.validate();
  }
  catch {
    // 外层表单校验失败（如环境、名称格式等）必须阻止提交
    if (!isBasicValidate) {
      scrollToBasicFormError();
    }
    return;
  }

  if (!isBasicValidate) {
    const basicFormErrorEl = (basicFormValidate as { $el?: HTMLElement } | undefined)?.$el;
    if (basicFormErrorEl) {
      handleScrollView(basicFormErrorEl);
    }
    return;
  }

  let isValidate = toolSelections.value.length > 0;

  if (!isValidate) {
    handleScrollView(resourceRef.value!);
    Message({
      theme: 'warning',
      message: t('请选择工具'),
    });
    return;
  }

  isValidate = await isExistPrivatePrompt();
  if (!isValidate) return;

  try {
    submitLoading.value = true;
    const submitSource = {
      formData: formData.value,
      toolSelections: toolSelections.value,
      promptSelections: promptSelections.value,
      categoriesList: categoriesList.value,
      hiddenCategoriesList: hiddenCategoriesList.value,
      isPromptEnabled: isEnablePrompt.value,
    };
    if (isEditMode.value) {
      const params = buildMcpServerUpdatePayload(submitSource);
      await patchServer(gatewayId.value!, serverId ?? 0, params);
      Message({
        theme: 'success',
        message: t('编辑成功'),
      });
    }
    else {
      const params = buildMcpServerCreatePayload(submitSource, mcpServerName.value);
      await createServer(gatewayId.value!, params);
      Message({
        theme: 'success',
        message: t('创建成功'),
      });
    }

    emit('updated');
    isShow.value = false;
  }
  finally {
    submitLoading.value = false;
  }
};

const handlePromptRowClick = ({ e, row }: RowEventContext<TableRow<IMCPServerPrompt>>) => {
  e?.stopPropagation();
  const isCheckbox = (e.target as HTMLElement).closest('.custom-ag-table-checkbox');
  const isRepeat = `${curPromptData.value.id}&${curPromptData.value.code}` === `${row.id}&${row.code}`;
  if (isCheckbox || isRepeat) {
    return;
  }
  curPromptData.value = row;
  fetchPromptResourcesDetail();
};

const updateSliderContentHeight = () => {
  // 动态获取footer高度，计算内容区域最大高度
  setTimeout(() => {
    const modalContentEl = document.querySelector('.create-mcp-slider .bk-modal-content');
    const footerH = footerRef.value?.offsetHeight;
    if (modalContentEl) {
      (modalContentEl as HTMLElement).style.maxHeight = !isEnabledOAuth.value
        ? (modalContentEl as HTMLElement).style.height
        : `calc(100% - ${(footerH ?? 0) + 62}px)`;
    }
  });
};

const removePreviewSelection = ({ id, name }: IMCPToolSelections) => {
  const keepOtherItems = (item: IMCPToolSelections) => item.id !== id || item.name !== name;
  if (activeTab.value === 'tool') {
    toolSelections.value = toolSelections.value.filter(keepOtherItems);
    toolTableRef.value?.setSelectionData(toolSelections.value as IMCPServerTool[]);
  }
  else {
    promptSelections.value = promptSelections.value.filter(keepOtherItems);
    promptTableRef.value?.setSelectionData(promptSelections.value);
  }
};

const handleToolSelectionChange = ({ selections }: ITableSelection<TableRow<IMCPServerTool>>) => {
  toolSelections.value = selections;
  updateSliderContentHeight();
};

const handlePromptSelectionChange = ({ selections }: ITableSelection<TableRow<IMCPServerPrompt>>) => {
  promptSelections.value = selections;
};

const handleToolFilterChange = (filters: FilterValue): void => {
  toolFilterData.value = { ...filters };
};

const handleEditToolName = (row: IMCPServerTool) => {
  toolNameRowData.value = {
    ...row,
    tool_name: row.tool_name ?? row.name,
    isShow: true,
  };
  setTimeout(() => {
    toolNameInputRef.value?.focus?.();
  }, 200);
};

const handleConfirmToolName = async (row: IMCPServerTool) => {
  try {
    await toolNameRef.value?.validate();
    const alias = toolNameRowData.value.tool_name;
    const sourceTool = resourceList.value.find(tool => tool.id === row.id);
    const selectedTool = toolSelections.value.find(tool => tool.id === row.id);
    if (sourceTool) sourceTool.tool_name = alias;
    if (selectedTool) selectedTool.tool_name = alias;
    handleCancelToolName();
  }
  catch {
    toolNameRowData.value.isShow = true;
  }
};

const handleCancelToolName = () => {
  toolNameRowData.value.isShow = false;
  setTimeout(() => {
    toolNameRowData.value = {};
  }, 200);
};

/**
 * 设置搜索loading状态
 * @param isLoading - 是否显示loading
 * @param delay - 自动关闭延迟（默认500ms）
 */
const handleSetLoading = (isLoading: boolean, delay = 500) => {
  if (loadingTimer) {
    clearTimeout(loadingTimer);
    loadingTimer = null;
  }

  searchLoading.value = isLoading;

  if (isLoading) {
    loadingTimer = setTimeout(() => {
      searchLoading.value = false;
      loadingTimer = null;
    }, delay);
  }
};

// 筛选条件变化时触发搜索 loading，避免在 computed 中执行副作用
watch(filterPromptValues, () => {
  if (!isShow.value || filterPromptValues.value.length <= 0) return;
  handleSetLoading(true);
}, { deep: true });

const handleClearSelections = (type?: string) => {
  const typeMap: Record<string, () => void> = {
    tool: () => {
      toolSelections.value = [];
      toolTableRef.value?.handleResetSelection();
    },
    prompt: () => {
      promptSelections.value = [];
      promptTableRef.value?.handleResetSelection();
    },
    all: () => {
      toolSelections.value = [];
      promptSelections.value = [];
      toolTableRef.value?.handleResetSelection();
      promptTableRef.value?.handleResetSelection();
    },
  };
  return typeMap[type ?? 'all']?.();
};

const handleToolClearSelection = () => {
  toolSelections.value = [];
};

const handlePromptClearSelection = () => {
  promptSelections.value = [];
};

const handleToolClearFilter = () => {
  filterKeyword.value = '';
  toolFilterData.value = {};
  handleSetLoading(true);
};

const handlePromptClearFilter = () => {
  handleSetLoading(true);
  filterPromptValues.value = [];
};

const handleRefreshClick = async () => {
  if (!isCurrentStageValid.value) {
    return;
  }
  filterKeyword.value = '';
  toolNameRowData.value = {};
  searchLoading.value = true;
  try {
    await fetchStageList({ preserveAliases: true });
    toolSelections.value = toolSelections.value.filter(item =>
      resourceList.value.some(resource => resource.id === item.id));
  }
  catch {
    // 刷新失败保留当前选择，loading 状态由 finally 恢复
  }
  finally {
    searchLoading.value = false;
  }
};

const handleStageSelectChange = () => {
  toolTableRef.value?.handleResetSelection();
  handleToolClearSelection();
  fetchStageResources();
};

const handleToolNameClick = (row: IMCPServerTool) => {
  if (gatewayStore.currentGateway?.kind === 1) return;
  const routeData = router.resolve({
    name: 'ResourceEdit',
    params: {
      id: gatewayId.value,
      resourceId: row.id,
    },
  });
  openExternalLink(routeData.href, '_blank');
};

const privatePromptColumns = createPrivatePromptColumns();
const promptTableColumns = createPromptTableColumns({
  getPromptTable: () => promptTableRef.value,
});
const toolNameRules = createToolNameRules({
  resourceList,
  toolNameRowData,
  getToolNameLengthLimit: () => toolNameLengthLimit.value,
  getRemainingToolNameCharacters: () => remainingToolNameCharacters.value,
});
const toolTableColumns = createToolTableColumns({
  getGatewayKind: () => gatewayStore.currentGateway?.kind ?? undefined,
  getIsProgrammableGateway: () => isProgrammableGateway.value,
  getToolTable: () => toolTableRef.value,
  isToolSelectionDisabled,
  getToolSelectionTip,
  requiresShorterToolName,
  handleToolNameClick,
  handleEditToolName,
  handleConfirmToolName,
  handleCancelToolName,
  toolNameRowData,
  toolNameRef,
  toolNameInputRef,
  popoverConfirmRef,
  toolNameRules,
  getToolNameLengthLimit: () => toolNameLengthLimit.value,
  getRemainingToolNameCharacters: () => remainingToolNameCharacters.value,
});

const handleMcpTypeChange = (tab: string) => {
  activeTab.value = tab as 'tool' | 'prompt';
  const tabMap: Record<string, () => void> = {
    tool: () => {
      if (toolSelections.value.length) {
        nextTick(() => {
          toolTableRef.value?.setSelectionData(toolSelections.value as IMCPServerTool[]);
        });
      }
    },
    prompt: () => {
      if (promptSelections.value.length) {
        nextTick(() => {
          promptTableRef.value?.setSelectionData(promptSelections.value);
        });
      }
    },
  };
  return tabMap[tab]?.();
};

const handleViewDoc = () => {
  openExternalLink(personalTokenLink.value, '_blank');
};

const resetSliderData = () => {
  if (loadingTimer) {
    clearTimeout(loadingTimer);
    loadingTimer = null;
  }
  resetServerData();
  formData.value = cloneDeep(defaultFormData.value);
  toolSelections.value = [];
  promptSelections.value = [];
  filterPromptValues.value = [];
  filterKeyword.value = '';
  activeTab.value = 'tool';
  toolNameRowData.value = {};
  resizeLayoutConfig = {
    min: 794,
    max: 800,
  };
  toolFilterData.value = {};
  toolTableRef.value?.setPagination({
    current: 1,
    pageSize: 10,
  });
  promptTableRef.value?.setPagination({
    current: 1,
    pageSize: 10,
  });
};

const handleScrollView = (el: HTMLInputElement | HTMLElement) => {
  el.scrollIntoView({
    behavior: 'smooth',
    block: 'center',
  });
};

const handleBeforeClose = () => {
  serverBasicFormRef.value?.handleCategoriesBlur();
  const results = isSidebarClosed(JSON.stringify(getDiffFormData()));
  return results;
};

const handleCancel = () => {
  resetResizeLayout();
  handleClearSelections();
  clearValidate();
  resetSliderData();
  serverBasicFormRef.value?.handleCategoriesBlur();
  isShow.value = false;
};

defineExpose({
  show: () => {
    isShow.value = true;
  },
  clearValidate,
});

</script>

<!-- eslint-disable-next-line vue/enforce-style-attribute -- 覆盖挂载在 body 下的提示框与气泡弹层样式 -->
<style lang="scss">
.prompt-info-box {
  .set-bg-color {
    background-color: transparent;
  }
}

.tool-name-popover {
  .is-error {
    margin-bottom: 36px;
  }
}
</style>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.create-mcp-slider {
  :deep(.bk-modal-content) {
    overflow-x: hidden !important;
    background-color: var(--ag-bg-page);
  }

  .slider-content {
    width: 100%;

    .main {
      padding: 28px 40px 0;
      color: var(--ag-text-secondary);
    }

    :deep(.tool-name) {
      &:hover {
        .icon-ag-edit-line {
          visibility: visible;
        }
      }
    }

    :deep(.is-disabled-tool) {
      td {
        color: var(--ag-text-muted);

        .bk-tag {
          color: var(--ag-text-muted);
          background-color: var(--ag-bg-hover);
        }
      }
    }

    :deep(.is-selected-prompt) {
      background-color: var(--ag-color-primary-lighter);

      .prompt-name {
        color: var(--ag-color-primary);
      }
    }
  }

  &.enabled-oauth2-public-client,
  &.app-auth-mcp-slider {
    .slider-content {
      margin-bottom: 24px;
    }

    :deep(.bk-sideslider-footer) {
      height: auto !important;
      padding: 0;
    }
  }
}

.resource-table-form-item {
  box-sizing: border-box;
  border: 1px solid var(--ag-border-color);
  border-radius: var(--ag-radius-sm) var(--ag-radius-sm) 0 0;

  .resource-form-item-label {
    display: flex;
    align-items: center;
    height: 42px;
    line-height: 42px;
    background-color: var(--ag-bg-subtle);
    border-bottom: 1px solid var(--ag-border-color);

    .label-text {
      position: relative;
      min-width: 92px;
      text-align: center;
      cursor: pointer;
      border-top: 1px solid var(--ag-border-color);
      border-right: 1px solid var(--ag-border-color);
      transition: all var(--ag-transition-base);

      .required-mark {
        position: absolute;
        top: 0;
        width: 14px;
        font-size: var(--ag-font-size-base);
        color: var(--ag-color-danger);
      }

      &:hover,
      &.is-active {
        color: var(--ag-color-primary);
        background-color: var(--ag-bg-surface);
      }
    }
  }

  .resource-tips {
    font-size: var(--ag-font-size-xs);
    line-height: 16px;
    color: var(--ag-text-muted);
  }

  .resource-selector-wrapper {
    background-color: var(--ag-bg-page);

    .selector-main {
      flex-shrink: 0;

      .prompt-row-detail {
        color: var(--ag-text-secondary);
        border: 1px solid var(--ag-border-color);
        border-radius: var(--ag-radius-sm);
      }
    }

    &.has-top-border {
      border-top: 1px solid var(--ag-border-color);
    }
  }

  &.prompt {
    :deep(.bk-form-label) {
      margin-bottom: 0;
    }
  }
}
</style>
