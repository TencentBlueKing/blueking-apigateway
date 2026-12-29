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
  <CustomTop :server="server" />
  <div class="page-wrapper">
    <section class="server-info">
      <div class="flex items-center justify-between header">
        <div class="flex items-center max-w-[calc(100%-300px)] gap-8px">
          <div class="flex items-center min-w-0 title">
            <BkOverflowTitle
              type="tips"
              class="truncate"
            >
              {{ server?.title }}
            </BkOverflowTitle>
            <BkOverflowTitle
              type="tips"
              class="truncate ml-4px text-14px"
            >
              ({{ server?.name }})
            </BkOverflowTitle>
          </div>
          <div class="flex items-center gap-8px flex-shrink-0">
            <BkTag
              class="h-18px"
              :class="statusTag.color"
            >
              <AgIcon :name="statusTag.icon" />
              {{ statusTag.text }}
            </BkTag>
            <BkTag
              v-if="server.stage?.name"
              theme="info"
              class="h-18px"
            >
              {{ server.stage.name }}
            </BkTag>
            <div
              v-if="isEnabledOAuth"
              v-bk-tooltips="t('已开启 OAuth2 公开客户端模式，用户通过浏览器授权即可使用')"
              class="external-oauth-tag bg-#e1ecff cursor-pointer"
            >
              <AgIcon
                name="deqiu"
                size="14"
                color="#3a84ff"
              />
            </div>
            <div
              v-if="isEnablePersonalClient"
              v-bk-tooltips="t('可用个人令牌调用该 MCP Server')"
              class="external-oauth-tag bg-#e1ecff cursor-pointer"
            >
              <AgIcon
                name="key-fill"
                size="14"
                color="#3a84ff"
              />
            </div>
          </div>
        </div>
        <div class="operate">
          <BkButton
            theme="primary"
            @click="handleEdit"
          >
            {{ t('编辑') }}
          </BkButton>
          <BkButton @click="handleSuspendToggle">
            {{ Boolean(server.status) ? t('停用') : t('启用') }}
          </BkButton>
          <BkDropdown
            v-model:is-show="showDropdown"
            trigger="hover"
          >
            <BkButton
              class="more-action-btn"
              @click="showDropdown = true"
            >
              <AgIcon name="gengduo" />
            </BkButton>
            <template #content>
              <BkDropdownMenu ext-cls="stage-more-actions">
                <BkDropdownItem
                  v-bk-tooltips="{
                    content: t('请先停用再删除'),
                    disabled: !server.status,
                  }"
                  :class="[{'cursor-not-allowed!': Boolean(server.status) }]"
                  @click.stop="handleDelete"
                >
                  <BkButton
                    :disabled="Boolean(server.status)"
                    text
                  >
                    {{ t('删除') }}
                  </BkButton>
                </BkDropdownItem>
              </BkDropdownMenu>
            </template>
          </BkDropdown>
        </div>
      </div>
      <div class="info-content">
        <div class="info-column">
          <div class="info-item">
            <div class="label">
              {{ t('访问地址') }}:
            </div>
            <div class="w-full flex items-baseline value">
              <BkOverflowTitle
                type="tips"
                :popover-options="{
                  extCls: 'break-all'
                }"
                class="max-w-full truncate"
              >
                {{ server?.url || '--' }}
              </BkOverflowTitle>
              <AgIcon
                name="copy"
                size="16"
                class="shrink-0 ml-8px icon"
                @click.self.stop="copy(server.url)"
              />
            </div>
          </div>
          <div class="info-item">
            <div class="label">
              {{ t('描述') }}:
            </div>
            <div class="value">
              <BkOverflowTitle
                type="tips"
                :popover-options="{
                  extCls: 'break-all'
                }"
                class="truncate"
              >
                {{ server?.description || '--' }}
              </BkOverflowTitle>
            </div>
          </div>
          <div class="info-item">
            <div class="label">
              {{ t('权限免审批') }}:
            </div>
            <div class="flex flex-wrap gap-8px lh-22px value">
              <BkTag :theme="server?.permission_auto_approve_enabled ? 'success' : undefined">
                {{ server?.permission_auto_approve_enabled ? t('已开启') : t('未开启') }}
              </BkTag>
            </div>
          </div>
        </div>
        <div class="info-column">
          <div class="info-item">
            <div class="label">
              {{ t('是否公开') }}:
            </div>
            <div class="flex flex-wrap gap-8px lh-22px value">
              <BkTag :theme="server?.is_public ? 'success' : 'warning'">
                {{ server?.is_public ? t('公开') : t('不公开') }}
              </BkTag>
            </div>
          </div>
          <div class="info-item">
            <div class="label">
              {{ t('分类') }}:
            </div>
            <div class="flex flex-wrap gap-8px lh-22px value">
              <template v-if="server?.categories?.length">
                <BkTag
                  v-for="category of server?.categories"
                  :key="category"
                  class="flex-shrink-0 max-w-full break-all"
                >
                  {{ category.display_name }}
                </BkTag>
              </template>
              <template v-else>
                --
              </template>
            </div>
          </div>
          <div class="info-item">
            <div class="label">
              {{ t('标签') }}:
            </div>
            <div class="lh-22px value">
              <div
                v-if="server?.labels?.length"
                class="flex flex-wrap gap-8px w-full"
              >
                <template
                  v-for="label of server.labels"
                  :key="label"
                >
                  <BkTag
                    class="flex-shrink-0 max-w-full break-all"
                    :title="label"
                  >
                    {{ label }}
                  </BkTag>
                </template>
              </div>
              <template v-else>
                --
              </template>
            </div>
          </div>
        </div>
      </div>
    </section>
    <section
      :class="[
        `tab-wrapper mcp-detail-${active}`,
        {'flex items-baseline': isShowConfig }
      ]"
    >
      <BkResizeLayout
        placement="right"
        :border="false"
        :initial-divide="isShowConfig ? divideRatio : 0"
        :class="isShowConfig ? 'w-full gap-16px' : ''"
      >
        <template
          v-if="isShowConfig"
          #aside
        >
          <!-- 配置 -->
          <McpAccessConfig
            :list="mcpConfigList"
            class="h-full bg-white"
          />
        </template>
        <template #main>
          <BkTab
            v-model:active="active"
            class="mcp-tab"
            type="card-tab"
          >
            <BkTabPanel
              v-for="item in filteredPanels"
              :key="item.name"
              :name="item.name"
              render-directive="if"
            >
              <template #label>
                <div class="flex items-center">
                  {{ item.label }}
                  <div
                    v-if="item.count > 0"
                    class="count"
                    :class="[active === item.name ? 'is-active' : 'is-inactive']"
                  >
                    {{ item.count }}
                  </div>
                </div>
              </template>
              <div class="panel-content">
                <ServerTools
                  v-if="item.name === 'tools'"
                  :server="server"
                  @update-count="(count: number) => updateCount(count, item.name)"
                />
                <ServerPrompts
                  v-if="item.name === 'prompts'"
                  :server="server"
                  @update-count="(count: number) => updateCount(count, item.name)"
                />
                <AuthApplications
                  v-if="item.name === 'auth'"
                  :mcp-server-id="serverId"
                />
                <Guideline
                  v-if="item.name === 'guide'"
                  v-model:is-exist-custom-guide="isExistCustomGuide"
                  v-model:guide-tab="guideTab"
                  show-usage-guide
                  :markdown-str="markdownStr"
                  :config-list="mcpConfigList"
                  :gateway-id="gatewayId"
                  @guide-change="handleGuideChange"
                />
              </div>
            </BkTabPanel>
          </BkTab>
        </template>
      </BkResizeLayout>
    </section>
  </div>
  <CreateSlider
    ref="createSliderRef"
    :server-id="editingServerId"
    @updated="handleUpdated"
  />
</template>

<script lang="ts" setup>
import { Message } from 'bkui-vue';
import { copy } from '@/utils/copy';
import {
  deleteServer,
  getCustomServerGuideDoc,
  getMcpServerConfigs,
  getServer,
  getServerGuideDoc,
  patchServerStatus,
} from '@/services/source/gateway/mcp-server/server';
import type { IMCPAIConfig } from '@/types/mcp-server';
import type { IMCPServerRetrieveOutput } from '@/services/types/gateway/mcp-server/server';
import { useMcpConfigDivideRatio } from '@/hooks/use-mcp-config-divide-ratio';
import { popInfoBox } from '@/utils/pop-info-box';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { MCP_TAB_LIST } from '@/constants';
import router from '@/router';
import CreateSlider from '@/views/mcp-server/components/CreateSlider.vue';
import AuthApplications from '@/views/mcp-server/components/AuthApplications.vue';
import CustomTop from '@/views/mcp-server/components/CustomTop.vue';
import Guideline from '@/views/agent/mcp-market/components/GuideLine.vue';
import ServerTools from '@/views/mcp-server/components/ServerTools.vue';
import ServerPrompts from '@/views/mcp-server/components/ServerPrompts.vue';
import McpAccessConfig from '@/components/mcp/mcp-access-config/Index.vue';

type IPanelType = {
  name: string
  label: string
  count: number
  show: boolean
};

interface IProps { gatewayId?: number }

const { gatewayId = 0 } = defineProps<IProps>();

const { t } = useI18n();
const route = useRoute();
const gatewayStore = useGateway();
const featureFlagStore = useFeatureFlag();
const { divideRatio } = useMcpConfigDivideRatio();

const createSliderRef = useTemplateRef<InstanceType<typeof CreateSlider>>('createSliderRef');
const serverId = ref(0);
const server = ref<IMCPServerRetrieveOutput>({
  id: 0,
  name: '',
  title: '',
  description: '',
  is_public: false,
  is_official: false,
  is_featured: false,
  oauth2_public_client_enabled: false,
  raw_response_enabled: false,
  permission_auto_approve_enabled: false,
  labels: [],
  resource_names: [],
  tool_names: [],
  tools_count: 0,
  url: '',
  status: 1,
  protocol_type: 'streamable_http',
  stage: {
    id: 0,
    name: '',
  },
  updated_time: '',
  created_time: '',
  categories: [],
  prompts: [],
});
const showDropdown = ref(false);
const isExistCustomGuide = ref(false);
const markdownStr = ref('');
const active = ref('tools');
const panels = ref<IPanelType[]>(MCP_TAB_LIST);
const mcpConfigList = ref<IMCPAIConfig[]>([]);
const editingServerId = ref<number>();

const isShowConfig = computed(() => ['guide'].includes(active.value) && mcpConfigList.value.length > 0);
const isEnablePrompt = computed(() => featureFlagStore?.flags?.ENABLE_MCP_SERVER_PROMPT);
const isEnabledOAuth = computed(() =>
  featureFlagStore?.flags?.ENABLE_MCP_SERVER_OAUTH2_PUBLIC_CLIENT && server.value?.oauth2_public_client_enabled);
const isEnablePersonalClient = computed(() =>
  featureFlagStore?.flags?.ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT && server.value?.oauth2_personal_client_enabled);
const statusTag = computed(() => {
  const enabled = Boolean(server.value?.status);
  return {
    text: enabled ? t('启用中') : t('已停用'),
    icon: enabled ? 'yiqiyong' : 'minus-circle',
    color: enabled ? 'color-#14a568 bg-#e4faf0 hover-bg-#e4faf0' : 'color-#63656e bg-#f0f1f5',
  };
});
const filteredPanels = computed(() => {
  return panels.value.filter((item: IPanelType) => {
    if (item.name === 'prompts' && !isEnablePrompt.value) {
      return false;
    }
    return item.show;
  });
});

const fetchServer = async () => {
  server.value = await getServer(gatewayId, serverId.value);
};

const guideTab = ref('default');
// 指引请求序号：仅应用最新一次请求的结果，过期响应直接丢弃。
// 用于隔离「保存后整体刷新」「快速切换指引 tab」「增删自定义指引」并发时的旧响应回写
let guideRequestSeq = 0;

const fetchGuide = async () => {
  const requestId = ++guideRequestSeq;
  try {
    const { content } = await getServerGuideDoc(gatewayId, serverId.value);
    if (requestId !== guideRequestSeq) return;
    markdownStr.value = content;
  }
  catch {
    // 获取失败时保留现有内容，避免主指引被清空
  }
};

const fetchCustomGuide = async () => {
  const requestId = ++guideRequestSeq;
  try {
    const res = await getCustomServerGuideDoc(gatewayId, serverId.value);
    if (requestId !== guideRequestSeq) return;
    const content = res?.content ?? '';
    isExistCustomGuide.value = content.length > 0;
    markdownStr.value = content;
  }
  catch {
    // 获取失败时保留现有内容与自定义文档存在标记
  }
};

// 整体刷新（详情加载/保存后）：并发获取默认与自定义指引，按当前指引 tab 决定渲染内容。
// 任一请求失败不影响另一份落地，也不清空现有内容；自定义文档请求成功才更新存在标记
const fetchGuideContent = async () => {
  const requestId = ++guideRequestSeq;
  const [defaultRes, customRes] = await Promise.allSettled([
    getServerGuideDoc(gatewayId, serverId.value),
    getCustomServerGuideDoc(gatewayId, serverId.value),
  ]);
  if (requestId !== guideRequestSeq) return;
  const defaultContent = defaultRes.status === 'fulfilled' ? defaultRes.value?.content : undefined;
  const customContent = customRes.status === 'fulfilled' ? customRes.value?.content : undefined;
  if (customContent !== undefined) {
    isExistCustomGuide.value = customContent.length > 0;
  }
  if (guideTab.value === 'custom' && isExistCustomGuide.value) {
    if (customContent !== undefined) {
      markdownStr.value = customContent;
    }
  }
  else if (defaultContent !== undefined) {
    markdownStr.value = defaultContent ?? '';
  }
};

const fetchMcpAIConfigList = async () => {
  const res = await getMcpServerConfigs(gatewayId, serverId.value);
  mcpConfigList.value = res?.configs ?? [];
};

const handleUpdated = async () => {
  // 主详情请求成功后立即更新面板计数与显隐；
  // 指引与配置列表为辅助展示数据，其请求失败不应阻断主详情与计数更新
  await fetchServer();
  updateCount();
  await Promise.allSettled([
    fetchGuideContent(),
    fetchMcpAIConfigList(),
  ]);
};

const handleGuideChange = (tabName: string) => {
  guideTab.value = tabName;
  const tabMap: Record<string, () => Promise<void>> = {
    default: () => {
      return fetchGuide();
    },
    custom: () => {
      return fetchCustomGuide();
    },
  };
  return tabMap[tabName as keyof typeof tabMap]?.();
};

watch(
  () => [route.params.id, route.params.serverId],
  ([id, mcpId]) => {
    if (id && mcpId) {
      serverId.value = Number(mcpId);
      if (gatewayId === Number(id)) {
        // handleUpdated 内部已隔离辅助数据失败，此处仅兜底主详情失败，请求层已统一提示错误
        handleUpdated().catch(() => {
          // 避免未处理的 rejection
        });
      }
    }
  },
  { immediate: true },
);

watch(() => gatewayStore.currentGateway, (newGateway, oldGateway) => {
  // 切换了网关，需要返回列表页
  if (!oldGateway || (newGateway?.id === oldGateway.id)) {
    return;
  }
  router.replace({
    name: 'MCPServer',
    params: { id: newGateway!.id },
  });
});

watch(() => active.value, (tab: string) => {
  if (['guide'].includes(tab)) {
    handleGuideChange('default');
  }
});

const handleEdit = () => {
  editingServerId.value = server.value.id;
  createSliderRef.value?.show();
};

const handleSuspendToggle = async () => {
  if (server.value.status === 0) {
    await patchServerStatus(gatewayId, server.value.id, { status: 1 });
    Message({
      theme: 'success',
      message: t('已启用'),
    });
    await fetchServer();
    return;
  }
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认停用 {n}？', { n: server.value.name }),
    subTitle: t('停用后，{n} 下所有工具不可访问，请确认！', { n: server.value.name }),
    confirmText: t('确认停用'),
    cancelText: t('取消'),
    onConfirm: async () => {
      await patchServerStatus(gatewayId, server.value.id, { status: 0 });
      Message({
        theme: 'success',
        message: t('已停用'),
      });
      await fetchServer();
    },
  });
};

const handleDelete = () => {
  if (server.value.status) return;

  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确定删除 {n}？', { n: server.value.name }),
    subTitle: t('删除后，{n} 不可恢复，请谨慎操作！', { n: server.value.name }),
    confirmText: t('删除'),
    cancelText: t('取消'),
    confirmButtonTheme: 'danger',
    onConfirm: async () => {
      await deleteServer(gatewayId, server.value.id);
      Message({
        theme: 'success',
        message: t('删除成功'),
      });
      router.replace({ name: 'MCPServer' });
    },
  });
};

/**
 * 更新面板计数并控制prompts面板显隐
 * @param count - 目标面板的自定义计数
 * @param panelName - 目标面板名称
 */
const updateCount = (count?: number, panelName?: string) => {
  const { tools_count, prompts } = server.value ?? {};
  const panelCountMap: Record<string, () => number> = {
    tools: () => tools_count ?? 0,
    prompts: () => prompts?.length ?? 0,
    ...(panelName ? { [panelName]: () => count ?? 0 } : {}),
  };
  panels.value.forEach((item: IPanelType) => {
    const getCount = panelCountMap[item.name];
    if (getCount) {
      item.count = getCount?.();
      item.show = getCount?.() < 1 && ['prompts'].includes(item.name) ? false : true;
    }
  });
};
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

$tab-min-height: 320px;

// 与 my-gateway 布局 .default-header-view 基础高度一致，仅在未注入变量时兜底
$view-height-fallback: calc(100vh - 105px);

.page-wrapper {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;

  // 占满滚动视口，页签按剩余高度自适应、各栏独立滚动；
  // 视口过矮时由页签最小高度撑开，退化为页面整体滚动
  height: var(--ag-content-view-height, #{$view-height-fallback});
  padding: 20px;
  background-color: var(--ag-bg-page);

  > .server-info {
    flex-shrink: 0;
  }

  .tab-wrapper {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-height: $tab-min-height;
    border-radius: 0 0 var(--ag-radius-sm) var(--ag-radius-sm);

    > .bk-resize-layout {
      flex: 1;
      min-height: 0;
    }

    .mcp-tab {
      height: 100%;
      min-height: 0;

      :deep(.bk-tab-header) {
        border-radius: var(--ag-radius-sm);

        .bk-tab-header--active {
          border-radius: var(--ag-radius-sm);
        }

        .bk-tab-header-item:last-child {
          &::after {
            display: none;
          }
        }
      }
    }

    :deep(.bk-tab-content) {
      min-height: 0;
      padding: 0;
      overflow-y: auto;
      background-color: var(--ag-bg-surface);

      @include custom-scrollbar($horizontal: true);

      .panel-content {
        height: 100%;
      }
    }

    // 右侧接入配置栏独立滚动，不带动整页（不影响 ServerTools 内部左侧工具列表）
    :deep(.bk-resize-layout-right > .bk-resize-layout-aside .bk-resize-layout-aside-content) {
      overflow-y: auto;

      @include custom-scrollbar($horizontal: true);
    }

    :deep(.bk-resize-layout-left) {
      height: 100%;
      min-height: 0;
    }

    .bk-resize-layout-right {
      :deep(>.bk-resize-layout-aside) {
        display: none;
      }

      :deep(.bk-resize-layout-main) {
        background-color: var(--ag-bg-surface);
        box-shadow: var(--ag-shadow-card);
      }
    }

    &.mcp-detail-guide {
      .bk-resize-layout-right {
        :deep(>.bk-resize-layout-aside) {
          display: block;
          box-shadow: var(--ag-shadow-card);

          .bk-resize-trigger {
            background-color: var(--ag-bg-surface);
          }
        }
      }
    }
  }
}

.server-info {
  box-sizing: border-box;
  padding: 16px 16px 7px;
  margin-bottom: 16px;
  background-color: var(--ag-bg-surface);
  border-radius: var(--ag-radius-sm);
  box-shadow: var(--ag-shadow-card);

  .header {
    height: auto;
    padding-bottom: 11px;
    border-bottom: 1px solid var(--ag-border-color-light);

    .title {
      font-size: var(--ag-font-size-md);
      font-weight: 700;
      color: var(--ag-text-primary);
    }
  }

  .info-content {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
    gap: 24px;
    align-items: start;
    padding-top: 3px;
    padding-left: 8px;

    .info-column {
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      align-content: start;
      align-items: start;
      min-width: 0;
    }

    .info-item {
      display: contents;
      font-size: var(--ag-font-size-base);
      line-height: 22px;

      .label {
        padding: 9px 0;
        margin-right: 8px;
        color: var(--ag-text-secondary);
        text-align: right;
      }

      .value {
        min-width: 0;
        padding: 9px 0;
        line-height: 22px;
        color: var(--ag-text-primary);

        .icon {
          color: var(--ag-color-primary);
          cursor: pointer;
        }
      }
    }
  }

  .operate {
    display: flex;
    flex-shrink: 0;
    gap: 8px;
    align-items: center;
    margin-left: 40px;
  }

  :deep(.external-oauth-tag) {
    position: relative;
    box-sizing: border-box;
    flex-shrink: 0;
    width: 18px;
    height: 18px;
    font-size: 0;
    line-height: 1;
    border-radius: var(--ag-radius-sm);

    .apigateway-icon {
      position: absolute;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
    }
  }
}

.stage-more-actions {
  :deep(.disabled) {
    color: var(--ag-text-disabled) !important;
    cursor: not-allowed;
    background-color: var(--ag-bg-surface) !important;
    border-color: var(--ag-border-color) !important;
  }
}

.more-action-btn {
  padding: 5px 7px;

  i {
    font-size: var(--ag-font-size-md);
    transform: rotate(90deg);
  }
}

.count {
  padding: 2px 8px;
  margin-left: 8px;
  font-size: var(--ag-font-size-xs);
  line-height: 12px;
  border-radius: var(--ag-radius-lg);

  &.is-active {
    color: var(--ag-color-primary);
    background-color: var(--ag-color-primary-light);
  }

  &.is-inactive {
    color: var(--ag-text-secondary);
  }
}
</style>
