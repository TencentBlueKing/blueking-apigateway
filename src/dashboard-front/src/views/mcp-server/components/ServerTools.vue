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
  <div class="mcp-tool-wrapper">
    <BkResizeLayout
      :border="false"
      :max="400"
      initial-divide="234px"
      placement="left"
      collapsible
      @collapse-change="handleToolCollapseChange"
    >
      <!--  左栏，API 列表  -->
      <template #aside>
        <BkLoading
          :loading="serverToolLoading"
          class="left-aside-loading"
        >
          <div
            class="left-aside-wrap"
            :class="toolCollapseMargin"
          >
            <!--  筛选器  -->
            <header class="left-aside-header">
              <header class="title">
                {{ t('可用工具') }}
              </header>
              <main>
                <BkInput
                  v-model="keyword"
                  :placeholder="t('请输入工具名称，描述搜索')"
                  clearable
                  type="search"
                />
              </main>
            </header>
            <!--  API 列表  -->
            <main class="tool-list custom-scroll-bar">
              <template v-if="filteredToolList.length">
                <BkCollapse
                  v-model="activeGroupPanelNames"
                  class="tool-group-collapse"
                >
                  <BkCollapsePanel
                    v-for="group of toolGroupList"
                    :key="group.id"
                    :name="group.name"
                  >
                    <template #header>
                      <div class="tool-group-collapse-header">
                        <AngleUpFill
                          :class="{ fold: !activeGroupPanelNames.includes(group.name) }"
                          class="menu-header-icon"
                        />
                        <div class="tool-group-collapse-title">
                          {{ group.name }}
                        </div>
                      </div>
                    </template>
                    <template #content>
                      <article
                        v-for="tool in group.toolList"
                        :key="tool.id"
                        :class="{ active: tool.id === selectedTool?.id }"
                        class="tool-item"
                        @click="handleToolClick(tool.id, tool.name)"
                      >
                        <header
                          v-bk-tooltips="{
                            placement:'top',
                            content: `${t('名称')}: ${tool.tool_name || tool.name}
                            ${t('描述')}: ${tool.description ?? ''}`,
                            disabled: !tool.isOverflow,
                            extCls: 'max-w-480px',
                            delay: 0
                          }"
                          class="truncate color-#4d4f56 tool-item-name"
                          @mouseenter="(e: MouseEvent) => handleToolMouseenter(e, tool)"
                          @mouseleave="() => handleToolMouseleave(tool)"
                        >
                          <span
                            v-for="(segment, index) of getHighlightedSegments(tool.tool_name || tool.name)"
                            :key="`${index}-${segment.text}`"
                            :class="{ 'ag-keyword': segment.highlight }"
                          >
                            {{ segment.text }}
                          </span>
                        </header>
                        <main
                          v-bk-tooltips="{
                            placement:'top',
                            content: `${t('名称')}: ${tool.tool_name || tool.name}
                          ${t('描述')}: ${tool.description ?? ''}`,
                            disabled: !tool.isOverflow,
                            extCls: 'max-w-480px',
                            delay: 0
                          }"
                          class="truncate color-#979ba5 tool-item-desc"
                          @mouseenter="(e: MouseEvent) => handleToolMouseenter(e, tool)"
                          @mouseleave="() => handleToolMouseleave(tool)"
                        >
                          <span
                            v-for="(segment, index) of getHighlightedSegments(tool.description)"
                            :key="`${index}-${segment.text}`"
                            :class="{ 'ag-keyword': segment.highlight }"
                          >
                            {{ segment.text }}
                          </span>
                        </main>
                      </article>
                    </template>
                  </BkCollapsePanel>
                </BkCollapse>
              </template>
              <template v-else>
                <AgTableEmpty
                  v-if="!serverToolLoading"
                  :empty-type="keyword ? 'searchEmpty' : 'empty'"
                  @clear-filter="keyword = ''"
                />
              </template>
            </main>
          </div>
        </BkLoading>
      </template>
      <!--  中间栏，当前 API 文档内容  -->
      <template #main>
        <div class="main-content-wrap custom-scroll-bar">
          <template v-if="selectedTool">
            <header class="tool-name">
              <div
                v-bk-tooltips="{
                  content: (selectedTool.tool_name || selectedTool.name) ?? '',
                  disabled: selectedTool.tool_name
                    ? selectedTool.tool_name.length <= 30
                    : selectedTool.name.length <= 30
                }"
                class="name"
              >
                {{ truncate(selectedTool.tool_name || selectedTool.name) }}
              </div>
              <BkButton
                theme="primary"
                text
                class="ml-16px"
                @click="handleNavDocDetail"
              >
                <AgIcon
                  name="jump"
                  size="16"
                  class="mr-6px"
                />
                {{ t('查看文档详情') }}
              </BkButton>
            </header>
            <article class="tool-basics">
              <section class="mb-8px basic-cell">
                <span>
                  <span
                    v-bk-tooltips="t('应用访问该网关API时，是否需提供应用认证信息')"
                    class="label"
                  >
                    {{ t('应用认证') }}
                  </span>
                  <span class="colon">:</span>
                  {{ selectedTool?.verified_app_required ? t('是') : t('否') }}
                </span>
              </section>
              <section class="mb-8px basic-cell">
                <span>
                  <span
                    v-bk-tooltips="t('应用访问该网关API时，是否需要提供用户认证信息')"
                    class="label"
                  >
                    {{ t('用户认证') }}
                  </span>
                  <span class="colon">:</span>
                  {{ selectedTool?.verified_user_required ? t('是') : t('否') }}
                </span>
              </section>
              <section class="basic-cell">
                <span>
                  <span
                    v-bk-tooltips="t('应用访问该网关API前，是否需要在开发者中心申请该网关API权限')"
                    class="label"
                  >
                    {{ t('权限申请') }}
                  </span>
                  <span class="colon">:</span>
                  {{ selectedTool?.allow_apply_permission ? t('是') : t('否') }}
                </span>
              </section>
              <section class="basic-cell">
                <span>
                  <span class="label">
                    {{ t('更新时间') }}
                  </span>
                  <span class="colon">:</span>
                  {{ updatedTime || '--' }}
                </span>
              </section>
            </article>
            <div class="pl-40px pr-24px mb-16px! text-14px">
              <div class="color-#4d4f56 font-700 mb-16px">
                {{ t('描述') }}
              </div>
              <AgExpandableText
                ref="descriptionRef"
                class="color-#4d4f56 break-all gap-4px"
                :max-lines="5"
                line-height="22px"
              >
                <template #description>
                  {{ selectedTool?.description }}
                </template>
              </AgExpandableText>
            </div>
          </template>
          <!--  API markdown 文档  -->
          <article
            v-bkloading="{ loading: isLoading }"
            class="tool-detail-content min-h-120px"
          >
            <div
              v-if="selectedToolMarkdownHtml"
              class="mb-24px"
            >
              <div
                id="toolDocMarkdown"
                ref="markdownViewRef"
                v-bk-xss-html="selectedToolMarkdownHtml"
                class="ag-markdown-view"
              />
            </div>
            <div class="schema-wrapper">
              <article class="schema-group">
                <h3 class="title mt-0!">
                  {{ t('请求参数') }}
                </h3>
                <RequestParams
                  v-if="!selectedToolSchema?.none_schema &&
                    (selectedToolSchema?.parameters?.length
                      || Object.keys(selectedToolSchema?.requestBody || {}).length)"
                  :detail="{ schema: selectedToolSchema }"
                  readonly
                />
                <div v-else>
                  {{ t('该资源无请求参数') }}
                </div>
              </article>
              <article class="schema-group">
                <h3 class="title">
                  {{ t('响应参数') }}
                </h3>
                <ResponseParams
                  v-if="Object.keys(selectedToolSchema?.responses || {}).length"
                  :detail="{ schema: selectedToolSchema }"
                  readonly
                />
                <div v-else>
                  {{ t('该资源无响应参数') }}
                </div>
              </article>
            </div>
          </article>
          <!-- <AgTableEmpty v-else /> -->
        </div>
      </template>
    </BkResizeLayout>

    <AgSideslider v-model="isShowDoc">
      <template #header>
        <div class="custom-side-header">
          <div class="title">
            {{ t('查看文档详情') }}
          </div>
          <span />
          <div class="subtitle">
            {{ docToolName }}
          </div>
          <div class="action-btns">
            <CloseLine
              class="action-close"
              @click="isShowDoc = false"
            />
          </div>
        </div>
      </template>
      <template #default>
        <div>
          <Doc
            v-if="isShowDoc && selectedTool"
            ref="docContentRef"
            :gateway-id="docGatewayId"
            :stage-id="server?.stage?.id"
            :resource-id="selectedTool.id"
            :resource="docResource"
          />
        </div>
      </template>
    </AgSideslider>
  </div>
</template>

<script lang="ts" setup>
import { truncate } from 'lodash-es';
import { AngleUpFill, CloseLine } from 'bkui-vue/lib/icon';
import { useRouteParams } from '@vueuse/router';
import { getServer, getServerToolDoc, getServerTools } from '@/services/source/gateway/mcp-server/server';
import { getMcpServerToolDoc } from '@/services/source/mcp-marketplace';
import type { IMCPServerToolOutput } from '@/services/types/gateway/mcp-server/server.ts';
import { createCodeCopyButton } from '@/utils/copy';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';
import { splitByKeyword } from '@/utils/highlight-keyword';
import MarkdownIt from 'markdown-it';
import { highlightCode } from '@/utils/highlight';
import {
  RequestParams,
  type ResourceProtocolSchema,
  ResponseParams,
} from '@/components/resource-protocol';
import AgExpandableText from '@/components/base/ag-expandable-text/Index.vue';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import Doc from '@/views/online-debugging/components/Doc.vue';

type MCPServerType = Awaited<ReturnType<typeof getServer>>;

interface IProps {
  server: MCPServerType
  page?: string
}

const { server, page = 'server' } = defineProps<IProps>();

const emit = defineEmits<{ 'update-count': [count: number] }>();

const { t } = useI18n();
const route = useRoute();
// 网关id
const gatewayId = useRouteParams('id', 0, { transform: Number });

const md = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

type IToolItem = IMCPServerToolOutput & { isOverflow?: boolean };

const descriptionRef = useTemplateRef<InstanceType<typeof AgExpandableText>>('descriptionRef');
const toolList = ref<IToolItem[]>([]);
const keyword = ref(''); // 筛选器输入框的搜索关键字
const activeGroupPanelNames = ref<string[]>([]); // 分类 collapse 展开的 panel
const selectedTool = ref<IMCPServerToolOutput | null>(null); // 当前选中的 tool
const selectedToolName = ref('');
const selectedToolMarkdownHtml = ref('');
const markdownViewRef = useTemplateRef<HTMLElement>('markdownViewRef');

useMarkdownTables(markdownViewRef);

const selectedToolSchema = ref<ResourceProtocolSchema>();
const updatedTime = ref<string | null>(null);
const isLoading = ref(false);
const serverToolLoading = ref(true);
const toolCollapseMargin = ref('');
const isShowDoc = ref(false);
const docContentRef = useTemplateRef<{ init: () => void }>('docContentRef');

const docGatewayId = computed(() => server?.gateway?.id || gatewayId.value);
const docToolName = computed(() => selectedTool.value?.tool_name || selectedTool.value?.name || '');
const docResource = computed(() => {
  const tool = selectedTool.value;
  if (!tool) return undefined;
  return {
    id: tool.id,
    name: docToolName.value,
    description: tool.description,
    method: tool.method,
    verified_app_required: tool.verified_app_required,
    verified_user_required: tool.verified_user_required,
    allow_apply_permission: tool.allow_apply_permission,
  };
});

watch(isShowDoc, (show) => {
  if (show) {
    nextTick(() => {
      docContentRef.value?.init();
    });
  }
});

interface IToolGroup {
  id: number
  name: string
  toolList: IToolItem[]
}

const filteredToolList = computed(() => {
  const normalizedKeyword = keyword.value.toLowerCase();
  if (!normalizedKeyword) {
    return toolList.value;
  }
  return toolList.value.filter((tool) => {
    const searchName = (tool.tool_name || tool.name || '').toLowerCase();
    const description = (tool.description || '').toLowerCase();
    return searchName.includes(normalizedKeyword) || description.includes(normalizedKeyword);
  });
});
// tool 分类列表
const toolGroupList = computed(() => {
  return filteredToolList.value?.reduce<IToolGroup[]>((groupList, tool) => {
    if (tool.labels[0]) {
      const { id, name } = tool.labels[0];
      const group = groupList.find(item => item.id === id);
      if (group) {
        group.toolList.push(tool);
      }
      else {
        groupList.push({
          id,
          name,
          toolList: [tool],
        });
      }
    }
    else {
      const group = groupList.find(item => item.id === 0);
      if (group) {
        group.toolList.push(tool);
      }
      else {
        groupList.push({
          id: 0,
          name: t('默认分类'),
          toolList: [tool],
        });
      }
    }

    return groupList;
  }, []);
});

// 这里初始化、或者修改别名的时候触发监听
watch(() => [server?.id, server?.name], () => {
  fetchToolList();
});

// 分类列表变化时更新 collapse 展开状态
watch(toolGroupList, () => {
  activeGroupPanelNames.value = toolGroupList.value.map(item => item.name);
});

watch(selectedToolMarkdownHtml, () => {
  initMarkdownHtml('toolDocMarkdown');
});

watch(toolList, () => {
  emit('update-count', toolList.value.length);
});

const fetchToolList = async () => {
  if (!server?.id) {
    serverToolLoading.value = false;
    return;
  }
  try {
    serverToolLoading.value = true;
    if (page === 'market') {
      toolList.value = server?.tools ?? [];
    }
    else {
      const res = await getServerTools(gatewayId.value, server.id);
      toolList.value = res ?? [];
    }

    if (route.query?.tool_name) {
      selectedToolName.value = route.query.tool_name as string;
    }
    if (selectedToolName.value) {
      selectedTool.value = toolList.value.find(tool => tool.name === selectedToolName.value) ?? null;
    }
    else {
      selectedTool.value = toolList.value[0] ?? null;
    }
    // 工具列表已就绪即解除 loading：工具文档是独立的慢请求，不应阻塞列表展示
    serverToolLoading.value = false;
    if (selectedTool.value) {
      await getDoc();
    }
  }
  catch {
    toolList.value = [];
  }
  finally {
    // 兜底：请求异常或提前 return 时也确保 loading 收起（成功路径已在上面提前解除）
    serverToolLoading.value = false;
  }
};

const handleToolClick = async (resId: number, toolName: string) => {
  if (selectedTool.value?.id === resId) {
    return;
  }
  isShowDoc.value = false;
  try {
    isLoading.value = true;
    selectedToolName.value = toolName;
    selectedTool.value = toolList.value.find(tool => tool.name === selectedToolName.value) ?? null;
    if (selectedTool.value) {
      await getDoc();
    }
  }
  finally {
    isLoading.value = false;
  }

  // router.replace({
  //   name: route.name,
  //   params: { ...route.params },
  //   query: {
  //     ...route.query,
  //     tool_name: toolName,
  //   },
  // });
};

/** 文档请求序号：快速切换工具时丢弃过期响应，避免 A 的正文覆盖 B */
let docRequestSeq = 0;

const getDoc = async () => {
  const tool = selectedTool.value;
  if (!tool) return;

  const seq = ++docRequestSeq;
  try {
    isLoading.value = true;
    // 切换工具时先清空上一工具的正文与参数，避免旧内容滞留
    selectedToolMarkdownHtml.value = '';
    selectedToolSchema.value = undefined;
    updatedTime.value = null;

    const res = page === 'market'
      ? await getMcpServerToolDoc(server.id, tool.name)
      : await getServerToolDoc(gatewayId.value, server.id, tool.name);

    if (seq !== docRequestSeq) return;

    const { content, updated_time, schema } = res;
    selectedToolMarkdownHtml.value = md.render(content);
    updatedTime.value = updated_time;
    selectedToolSchema.value = schema && typeof schema === 'object' ? schema : undefined;
  }
  catch {
    // 失败时保持明确的空态，避免展示上一个工具的内容
    if (seq === docRequestSeq) {
      selectedToolMarkdownHtml.value = '';
      selectedToolSchema.value = undefined;
      updatedTime.value = null;
    }
  }
  finally {
    if (seq === docRequestSeq) {
      isLoading.value = false;
    }
  }
};

const initMarkdownHtml = (box: string) => {
  nextTick(() => {
    const markdownDom = document.getElementById(box);
    // 复制代码
    markdownDom?.querySelectorAll('a')?.forEach((item) => {
      item.target = '_blank';
      item.rel = 'noopener noreferrer';
    });
    markdownDom?.querySelectorAll('pre')?.forEach((item) => {
      const parentDiv = document.createElement('div');
      const codeBox = document.createElement('div');
      const codeEl = item.querySelector('code');
      const code = codeEl?.innerText ?? '';
      parentDiv.className = 'pre-wrapper';
      codeBox.className = 'code-box';
      parentDiv.appendChild(createCodeCopyButton(code, t('复制')));
      if (codeEl) codeBox.appendChild(codeEl);
      item.appendChild(codeBox);
      item.parentNode?.replaceChild(parentDiv, item);
      parentDiv.appendChild(item);
    });
  });
};

/**
 * 将工具名称/描述按搜索关键字拆分为高亮片段
 * - 与 filteredToolList 的过滤规则一致：字面量匹配、忽略大小写
 * - 关键字中的正则元字符（方括号、点号、反斜杠等）由 splitByKeyword 转义，不做正则解析
 * - 返回片段交由模板文本插值渲染，由 Vue 转义，避免拼接 HTML
 * - 资源描述可能为 null（后端未填写描述），这里统一兜底为空串，避免渲染期抛错导致列表卡在加载态
 */
const getHighlightedSegments = (value?: string | null) => splitByKeyword(value ?? '', keyword.value);

const handleNavDocDetail = () => {
  if (!selectedTool.value) return;
  isShowDoc.value = true;
};

const handleToolCollapseChange = (isCollapse: boolean) => {
  if (isCollapse) {
    toolCollapseMargin.value = 'hidden mt-0';
  }
  else {
    toolCollapseMargin.value = 'mt-16px';
  }
  descriptionRef.value?.updateCheckOverflow();
};

const handleToolMouseenter = (e: MouseEvent, row: IToolItem) => {
  const cell = (e.target as HTMLElement).closest('.truncate');
  if (cell) {
    row.isOverflow = (cell as HTMLElement).scrollWidth > (cell as HTMLElement).offsetWidth;
  }
};

const handleToolMouseleave = (row: IToolItem) => {
  delete row.isOverflow;
};

onMounted(() => {
  fetchToolList();
});

</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.mcp-tool-wrapper {
  display: flex;
  flex: 1;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  background-color: var(--ag-bg-surface);
  box-shadow: var(--ag-shadow-card);

  // 左栏容器与 BkLoading 外层需占满高度，才能让搜索框固定、工具列表独立滚动
  :deep(.bk-resize-layout-left > .bk-resize-layout-aside .bk-resize-layout-aside-content) {
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }

  :deep(.bk-resize-layout-left > .bk-resize-layout-aside .left-aside-loading) {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-height: 0;
  }

  .left-aside-wrap {
    position: relative;
    display: flex;
    flex: 1;
    flex-direction: column;
    width: auto;
    min-width: 230px;
    min-height: 0;
    overflow: hidden;
    background-color: var(--ag-bg-surface);
    border-radius: var(--ag-radius-sm);

    // 竖向分割线上下各预留 16px，避免贴紧页签栏与容器底部
    &::after {
      position: absolute;
      top: 16px;
      right: 0;
      bottom: 16px;
      width: 1px;
      pointer-events: none;
      content: '';
      background-color: var(--ag-border-color-light);
    }

    &.hidden {
      display: none;
    }

    .left-aside-header {
      flex-shrink: 0;
      padding: 16px;

      .title {
        display: flex;
        align-items: center;
        margin-bottom: 12px;
        font-size: var(--ag-font-size-base);
        font-weight: 700;
        line-height: 22px;
        color: var(--ag-text-secondary);
      }
    }

    .tool-list {
      flex: 1;
      min-height: 0;
      padding: 0 8px;
      overflow-y: auto;

      .tool-group-collapse {
        :deep(.bk-collapse-item) {
          margin-bottom: 12px;
        }

        :deep(.icon-angle-right) {
          display: none;
        }

        .custom-icon {
          display: inline-block;
          margin: -3px 6px 0 0;
          font-size: 13px;
          vertical-align: middle;
        }

        .tool-group-collapse-header {
          display: flex;
          align-items: center;
          padding: 4px 8px;
          cursor: pointer;

          .tool-group-collapse-title {
            margin-left: 8px;
            font-size: var(--ag-font-size-xs);
            color: var(--ag-text-secondary);
          }

          .menu-header-icon {
            font-size: var(--ag-font-size-xs);
            color: var(--ag-text-muted);
            transition: all var(--ag-transition-base);

            &.fold {
              transform: rotate(-90deg);
            }
          }
        }

        :deep(.bk-collapse-content) {
          padding: 2px 0;
        }
      }

      .tool-item {
        display: flex;
        flex-direction: column;
        justify-content: center;
        height: 48px;
        padding-right: 8px;
        padding-left: 44px;
        cursor: pointer;
        background: var(--ag-bg-surface);
        border-radius: var(--ag-radius-sm);

        .tool-item-name,
        .tool-item-desc {
          font-size: var(--ag-font-size-xs);
          line-height: 20px;
        }

        &:hover,
        &.active {
          background: var(--ag-color-primary-light);

          .tool-item-name,
          .tool-item-desc {
            color: var(--ag-color-primary);
          }
        }

        &.active {
          .tool-item-name {
            font-weight: 700;
          }
        }
      }
    }
  }

  .main-content-wrap {
    height: 100%;
    container-type: inline-size;
    overflow-y: auto;
    background-color: var(--ag-bg-surface);

    .tool-name,
    .tool-basics,
    .tool-detail-content {
      margin: 24px 40px;
      background-color: var(--ag-bg-surface);
      border-radius: var(--ag-radius-sm);
    }

    .tool-name {
      display: flex;
      gap: 6px;
      align-items: center;

      .name {
        font-size: var(--ag-font-size-md);
        font-weight: 700;
        line-height: 22px;
        color: var(--ag-text-primary);
      }
    }

    .tool-basics {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      padding-block: 12px;
      background-color: var(--ag-bg-page);

      @container (width < 520px) {
        grid-template-columns: minmax(0, 1fr);
        padding-block: 12px;
      }

      .basic-cell {
        display: flex;
        align-items: center;
        min-width: 0;
        padding: 0 12px;
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
        color: var(--ag-text-regular);
        overflow-wrap: anywhere;

        .label {
          color: var(--ag-text-muted);
          border-bottom: 1px dashed var(--ag-text-muted);
        }

        .colon {
          margin: 0 2px;
          color: var(--ag-text-muted);
        }

        &:last-of-type .label {
          border: none;
        }
      }
    }
  }

  :deep(.bk-resize-layout.bk-resize-layout-left) {
    flex: 1 !important;
    min-height: 0;
  }

  :deep(.bk-resize-layout-left > .bk-resize-layout-aside) {
    border-right: none;
  }

  // 去掉右侧伸缩栏的拉伸线

  :deep(.bk-resize-layout-right > .bk-resize-layout-aside) {
    border-left: none;
    transition: none !important;
  }

  // 折叠按钮不绘制灰底，避免与分割线/滚动条形成双竖条

  :deep(.bk-resize-layout > .bk-resize-layout-aside .bk-resize-collapse) {
    color: var(--ag-text-muted);
    background-color: transparent;
    border-radius: 0;

    &:hover {
      color: var(--ag-color-primary);
      background-color: transparent;
    }

    // 避免折叠按钮溢出制造横向滚动条

    svg {
      width: 16px !important;
      height: 16px !important;
    }
  }
}

.custom-scroll-bar {
  @include custom-scrollbar($horizontal: true);

  &::-webkit-scrollbar-track {
    background: transparent;
  }
}

:deep(.ag-markdown-view) {
  h1,
  h2,
  h3,
  h4,
  h5,
  h6 {
    margin: 25px 0 10px !important;
    line-height: 22px;
  }

  h3:first-of-type {
    margin-top: 0 !important;
  }

  ol,
  pre {
    margin-top: 14px;
  }

  pre code {
    font-family: var(--ag-font-family-mono);
  }
}

.custom-side-header {
  position: relative;
  width: 100%;

  .action-btns {
    position: absolute;
    top: 50%;
    right: 24px;
    display: flex;
    align-items: center;
    transform: translateY(-50%);

    .action-close {
      width: 16px;
      margin: 0;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-muted);
      cursor: pointer;
      background: transparent;

      &:hover {
        color: var(--ag-color-primary);
      }
    }
  }
}

.schema-wrapper {
  .schema-group {
    .title {
      padding: 0;
      margin: 24px 0 16px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      line-height: 22px;
      color: var(--ag-text-secondary);
      text-align: left;
    }
  }
}
</style>
