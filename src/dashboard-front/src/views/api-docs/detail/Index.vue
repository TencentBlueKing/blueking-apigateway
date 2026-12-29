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

<template>
  <!--  文档详情页  -->
  <div class="page-wrap">
    <!-- 顶部带返回按钮和系统切换器的通栏 -->
    <header class="page-header">
      <main class="flex items-center header-main">
        <!--  返回按钮  -->
        <i
          class="icon apigateway-icon icon-ag-return-small"
          @click="handleGoBack"
        />
        <div
          v-if="curTab === 'gateway'"
          class="gateway-header-name"
        >
          <span class="display-name">{{ gatewayHeaderName }}</span>
          <span
            v-if="curTargetName"
            class="sub-title"
          >
            ({{ curTargetName }})
          </span>
        </div>
        <template v-else>
          {{ curTargetBasics?.description ?? '' }}
        </template>
        <!--  组件系统下拉菜单  -->
        <template v-if="curTab === 'component'">
          <BkDivider direction="vertical" />
          <aside class="system-dropdown-wrap">
            <BkDropdown :popover-options="{ boundary: 'body', placement: 'bottom-start' }">
              <div class="dropdown-trigger-btn">
                <span>{{ curTargetName }}</span>
                <i class="ag-doc-icon apigateway-icon icon-ag-down-shape" />
              </div>
              <template #content>
                <BkDropdownMenu class="dropdown-trigger-content">
                  <BkDropdownItem
                    v-for="system in allSystemList"
                    :key="system.name"
                    :title="system.description ?? undefined"
                    @click="() => handleSystemChange(system)"
                  >
                    <span class="text-12px">
                      <span class="mr-5px">{{ system.description }}</span>
                      ({{ system.name }})
                    </span>
                  </BkDropdownItem>
                </BkDropdownMenu>
              </template>
            </BkDropdown>
          </aside>
        </template>
      </main>
    </header>
    <!--  正文  -->
    <main class="page-content">
      <BkResizeLayout
        class="detail-resize-layout"
        placement="left"
        initial-divide="288px"
        :max="400"
        :min="288"
        :border="false"
      >
        <!--  左栏，API 列表  -->
        <template #aside>
          <div class="left">
            <div class="left-aside-wrap">
              <!--  筛选器  -->
              <header class="left-aside-header">
                <header class="title">
                  {{ curTab === 'gateway' ? t('资源列表') : t('API列表') }}
                  <aside
                    v-if="apiList.length"
                    class="sub-title"
                  >
                    {{ filteredApiList.length }}
                  </aside>
                </header>
                <main class="nav-filters">
                  <article v-if="curTab === 'gateway'">
                    <BkSelect
                      v-model="curStageName"
                      :clearable="false"
                      filterable
                      :input-search="false"
                      :prefix="t('环境')"
                      @change="handleStageChange"
                    >
                      <BkOption
                        v-for="option in stageList"
                        :key="option.id"
                        :value="option.name"
                        :label="option.name"
                      />
                    </BkSelect>
                  </article>
                  <article>
                    <BkInput
                      v-model="keyword"
                      type="search"
                      :placeholder="searchPlaceholder"
                      clearable
                    />
                  </article>
                </main>
              </header>
              <!--  API 列表  -->
              <main class="resource-list custom-scroll-bar">
                <template v-if="filteredApiList.length">
                  <BkCollapse
                    v-model="activeGroupPanelNames"
                    class="api-group-collapse"
                  >
                    <BkCollapsePanel
                      v-for="group of apiGroupList"
                      :key="group.id"
                      :name="group.name"
                    >
                      <template #header>
                        <div class="api-group-collapse-header">
                          <AngleUpFill
                            class="menu-header-icon"
                            :class="{ fold: !activeGroupPanelNames.includes(group.name) }"
                          />
                          <div class="api-group-collapse-title">
                            {{ group.name }}
                          </div>
                        </div>
                      </template>
                      <template #content>
                        <article
                          v-for="api in group.apiList"
                          :key="api.id"
                          class="resource-item"
                          :class="{ active: api.id === curApi?.id }"
                          @click="() => handleApiClick(api.id, api.name)"
                        >
                          <div class="flex items-center">
                            <header
                              :ref="(el) => setNameRef(el, api.id)"
                              v-bk-xss-html="getHighlightedHtml(api.name)"
                              v-bk-tooltips="{ content: api.name ?? '', disabled: !overflowMap[api.id]?.name }"
                              class="res-item-name mr-8px"
                            />
                            <BkTag
                              v-if="curTargetBasics?.kind === 2"
                              theme="info"
                            >
                              {{ t('模型代理 API') }}
                            </BkTag>
                            <BkTag
                              v-if="curTargetBasics?.is_deprecated || api.is_deprecated"
                              theme="danger"
                            >
                              deprecated
                            </BkTag>
                          </div>
                          <main
                            :ref="(el) => setDescRef(el, api.id)"
                            v-bk-xss-html="getHighlightedHtml(api.description ?? '')"
                            v-bk-tooltips="{ content: api.description ?? '', disabled: !overflowMap[api.id]?.desc }"
                            class="res-item-desc"
                          />
                        </article>
                      </template>
                    </BkCollapsePanel>
                  </BkCollapse>
                </template>
                <template v-else-if="keyword">
                  <AgTableEmpty
                    :empty-type="!!keyword ? 'searchEmpty' : 'empty'"
                    @clear-filter="keyword = ''"
                  />
                </template>
              </main>
            </div>
          </div>
        </template>
        <!--  中间栏，当前 API 文档内容  -->
        <template #main>
          <div
            v-bkloading="{ loading: isLoading }"
            class="main-content-wrap"
          >
            <DocDetailMainContent
              v-if="apiList.length && curApi"
              :api="curApi"
              :basics="curTargetBasics"
              :nav-list="navList"
              :markdown-html="curApiMarkdownHtml"
              :auth-markdown-html="authMarkdownHtml"
              :updated-time="updatedTime"
              :method="curMethod"
              :resource-url="resourceUrl"
              @show-gateway-detail="handleShowGatewayDetail"
              @show-apply-permission="handleShowApplyPermission"
            />
            <AgTableEmpty
              v-else-if="!isLoading"
              empty-type="empty"
              class="h-full"
            />
          </div>
        </template>
      </BkResizeLayout>
    </main>
    <BkSideslider
      v-model:is-show="isGatewayDetailSliderShow"
      :width="720"
      :title="curTab === 'gateway' ? t('网关详情') : t('组件详情')"
      ext-cls="gateway-detail-sideslider"
      quick-close
    >
      <div class="p-0 bg-#f5f7fa">
        <DocDetailSideContent
          v-if="curTargetBasics"
          :basics="curTargetBasics"
          :sdks="sdks"
          :board="board"
        />
      </div>
    </BkSideslider>
    <ApplyPermissionDialog
      v-if="curApi"
      v-model:is-show="isApplyDialogShow"
      :submit-permission="submitPermissionApply"
      :get-success-message="getPermissionApplySuccessMessage"
    />
  </div>
</template>

<script lang="ts" setup>
import { refDebounced } from '@vueuse/core';
import {
  applyDocsResourcePermission,
  getDocsGatewayDetail,
  getDocsResourceDoc,
  getDocsResourceList,
  getDocsStageList,
} from '@/services/source/docs/gateway';
import {
  getComponentSystemDetail,
  getComponentSystemList,
  getESBSDKDetail,
  getSystemAPIList,
  getSystemComponentDoc,
} from '@/services/source/docs/esb';
import type { ComponentPublicInstance } from 'vue';
import type { IDocsEsbBoardsSystemsListResponse as IBoard, ISystemSLZ as ISystem } from '@/services/types/docs/esb.ts';
import type { IDocsGatewaysStagesListResponse as IStage } from '@/services/types/docs/gateway.ts';
import type { INavItem } from '../components/DocDetailSideNav.vue';
import type { ISdkItem } from '../components/DocSdkSection.vue';
import { API_DOC_DETAIL_ROUTE_NAME, type DocTab, docTabKey } from '../utils/doc-context';
import { createMarkdownRenderer } from '@/utils/markdown';
import DocDetailMainContent, { type IDocApi, type IDocContent } from '../components/DocDetailMainContent.vue';
import DocDetailSideContent, { type IDocBasics } from '../components/DocDetailSideContent.vue';
import ApplyPermissionDialog from '@/components/apply-permission-dialog/Index.vue';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import { AngleUpFill } from 'bkui-vue/lib/icon';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { buildResourceUrl } from '../utils/compose-doc';
import { getGatewayDisplayName } from '@/utils/gateway-name';

interface IApiGroup {
  id: number
  name: string
  apiList: IDocApi[]
}

interface ITargetContext {
  tab: DocTab
  boardName: string
  targetName: string
}

interface IListContext extends ITargetContext {
  stageName: string
}

interface ISelectedApiContext extends IListContext {
  apiName: string
}

interface IRequestScope {
  isLoaded: (key: string) => boolean
  isPending: (key: string) => boolean
  isLatest: (seq: number) => boolean
  begin: (key: string) => number
  complete: (seq: number, key: string) => boolean
  fail: (seq: number) => boolean
  invalidate: () => void
}

type TemplateElement = Element | ComponentPublicInstance | null;

const DEFAULT_STAGE_NAME = 'prod';

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const envStore = useEnv();
const featureFlagStore = useFeatureFlag();

const curTab = ref<DocTab>('gateway');
const board = ref('default');
// 提供当前 tab 的值
provide(docTabKey, curTab);

const stageList = ref<IStage[]>([]);
const curStageName = ref('');

// 当前的网关或组件被命名为 target
const curTargetName = ref(''); // 当前文档所属的网关或组件名称
const curTargetBasics = ref<IDocBasics | null>(null); // 当前文档所属的target主要信息
const apiList = ref<IDocApi[]>([]); // 当前target下的所有api
const boardList = ref<IBoard[]>([]);
const curApi = ref<IDocApi | null>(null); // 当前选中的 api
const curDoc = ref<IDocContent | null>(null);
const curApiMarkdownHtml = ref('');
const authMarkdownHtml = ref('');
const updatedTime = ref<string | null>(null);
const sdks = ref<ISdkItem[]>([]);
const isGatewayDetailSliderShow = ref(false);
const isApplyDialogShow = ref(false);
const navList = ref<INavItem[]>([]);

const handleShowGatewayDetail = () => {
  isApplyDialogShow.value = false;
  isGatewayDetailSliderShow.value = true;
};

const handleShowApplyPermission = () => {
  isGatewayDetailSliderShow.value = false;
  isApplyDialogShow.value = true;
};

// 提交当前 API 的资源权限申请，返回 ITSM 单据地址
const submitPermissionApply = async (bkAppCode: string) => {
  const res = await applyDocsResourcePermission(curTargetName.value, {
    bk_app_code: bkAppCode,
    reason: t('申请权限'),
    resource_name: curApi.value?.name ?? '',
  });
  return res?.itsm_ticket_url ?? '';
};

// 申请成功提示文案
const getPermissionApplySuccessMessage = (appName: string) => t(
  '申请成功后，{name} 应用将拥有资源 {resource} 的访问权限。权限审批通过后即可正常使用。',
  {
    name: appName,
    resource: curApi.value?.name ?? '',
  },
);

watch(curApi, () => {
  isApplyDialogShow.value = false;
});
const isLoading = ref(false);
const keyword = ref(''); // 筛选器输入框的搜索关键字
const debouncedKeyword = refDebounced(keyword, 500);
const activeGroupPanelNames = ref<string[]>([]); // API分类 collapse 展开的 panel

const searchPlaceholder = computed(() => {
  return curTab.value === 'gateway' ? t('搜索资源名称、资源描述') : t('搜索 API 名称、API 描述');
});

const filteredApiList = computed(() => {
  const keyword = debouncedKeyword.value.toLowerCase();
  if (!keyword) {
    return apiList.value;
  }
  return apiList.value.filter(api =>
    api.name?.toLowerCase().includes(keyword) || api.description?.toLowerCase().includes(keyword));
});
const defaultApiCategory = computed(() => ({
  id: -1,
  name: t('默认分类'),
}));

// API 分类列表：资源挂多个标签时，在每个所属标签的分组下都会展示
const apiGroupList = computed(() => {
  const groups: IApiGroup[] = [];
  const labelIdToGroup = new Map<number, IApiGroup>();
  filteredApiList.value.forEach((api) => {
    const labels = api.labels?.length ? api.labels : [defaultApiCategory.value];
    labels.forEach(({ id, name }) => {
      let group = labelIdToGroup.get(id);
      if (!group) {
        group = {
          id,
          name,
          apiList: [],
        };
        labelIdToGroup.set(id, group);
        groups.push(group);
      }
      group.apiList.push(api);
    });
  });
  return groups;
});

const allSystemList = computed(() => {
  const curBoard = boardList.value.find((item: IBoard) => item.board === board.value);
  const systems: ISystem[] = [];
  if (curBoard) {
    curBoard.categories.forEach(cat => cat.systems.forEach((system: ISystem) => systems.push(system)));
  }
  return systems;
});

const gatewayHeaderName = computed(() => getGatewayDisplayName({
  name: curTargetName.value,
  display_name: curTargetBasics.value?.display_name,
}));

// 请求方法，优先取接口返回，兜底用资源自身的方法
const curMethod = computed(() => (curDoc.value?.method || curApi.value?.method || '').toUpperCase());

// 调用地址，优先取接口返回的完整地址，兜底用环境模板拼接
const resourceUrl = computed(() => {
  if (!curApi.value || curTab.value !== 'gateway') {
    return '';
  }
  if (curDoc.value?.resource_url) {
    return curDoc.value.resource_url;
  }
  const urlTemplate = envStore.env.BK_API_RESOURCE_URL_TMPL;
  if (!urlTemplate) {
    return '';
  }
  return buildResourceUrl(
    urlTemplate,
    curTargetName.value,
    curStageName.value,
    curApi.value.path || '',
  );
});

// 分类列表变化时更新 collapse 展开状态
watch(apiGroupList, () => {
  activeGroupPanelNames.value = apiGroupList.value.map(item => item.name);
});

watch([filteredApiList, debouncedKeyword], async () => {
  await nextTick();
  checkOverflow();
});

// 统一 Markdown 渲染：代码块带复制按钮、链接新窗口打开、### 标题收集导航
const { renderMarkdown } = createMarkdownRenderer({ withHeadingIds: true });

const normalizeRouteParam = (value: unknown): string => {
  if (Array.isArray(value)) {
    return value[0] ? String(value[0]) : '';
  }
  return value ? String(value) : '';
};

// 从当前路由提取文档上下文，统一作为详情页加载的数据源
const routeContext = computed(() => ({
  isDetailRoute: !route.name || route.name === API_DOC_DETAIL_ROUTE_NAME,
  tab: (route.params.curTab === 'component' ? 'component' : 'gateway') as DocTab,
  boardName: normalizeRouteParam(route.params.board) || 'default',
  targetName: normalizeRouteParam(route.params.targetName),
  stage: normalizeRouteParam(route.query.stage),
  apiName: normalizeRouteParam(route.query.apiName) || normalizeRouteParam(route.params.componentName),
}));

// --- 路由同步与异步请求竞态控制开始 ---
// 轻量收拢单级异步请求的状态：统一维护递增序号、已加载键与在途键，避免分散重置漏同步
const createRequestScope = (): IRequestScope => {
  let seq = 0;
  let loadedKey = '';
  let pendingKey = '';

  return {
    isLoaded: (key: string) => loadedKey === key,
    isPending: (key: string) => pendingKey === key,
    isLatest: (token: number) => token === seq,
    begin: (key: string) => {
      seq += 1;
      loadedKey = '';
      pendingKey = key;
      return seq;
    },
    complete: (token: number, key: string) => {
      if (token !== seq) {
        return false;
      }
      loadedKey = key;
      pendingKey = '';
      return true;
    },
    fail: (token: number) => {
      if (token !== seq) {
        return false;
      }
      loadedKey = '';
      pendingKey = '';
      return true;
    },
    invalidate: () => {
      seq += 1;
      loadedKey = '';
      pendingKey = '';
    },
  };
};

const targetScope = createRequestScope();
const listScope = createRequestScope();
const docScope = createRequestScope();

const buildTargetKey = ({ tab, boardName, targetName }: ITargetContext) =>
  `${tab}::${boardName}::${targetName}`;

const buildListKey = ({ tab, boardName, targetName, stageName }: IListContext) =>
  `${buildTargetKey({
    tab,
    boardName,
    targetName,
  })}::${tab === 'gateway' ? stageName : ''}`;

const buildDocKey = (context: IListContext, apiName: string) =>
  `${buildListKey(context)}::${apiName}`;

const clearDocState = () => {
  curDoc.value = null;
  curApiMarkdownHtml.value = '';
  authMarkdownHtml.value = '';
  updatedTime.value = null;
  navList.value = [];
};

const invalidateAllRequests = () => {
  targetScope.invalidate();
  listScope.invalidate();
  docScope.invalidate();
};

const resolveStageName = (requestedStage: string, stages: IStage[]): string => {
  if (!stages.length) {
    return requestedStage;
  }
  const requested = stages.find(stage => stage.name === requestedStage);
  if (requested) {
    return requested.name;
  }
  const prodStage = stages.find(stage => stage.name === DEFAULT_STAGE_NAME);
  return prodStage?.name || stages[0]?.name || '';
};

const resolveSelectedApi = (list: IDocApi[], apiName: string): IDocApi | null => {
  if (apiName) {
    return list.find(api => api.name === apiName) ?? null;
  }
  return list[0] ?? null;
};

const fetchTargetBasics = async (
  { tab, boardName, targetName }: ITargetContext,
  targetSeq: number,
) => {
  try {
    if (tab === 'gateway') {
      const { sdks: sdksResponse, ...restResponse } = await getDocsGatewayDetail(targetName);
      if (!targetScope.isLatest(targetSeq)) {
        return;
      }
      curTargetBasics.value = restResponse;
      sdks.value = Array.isArray(sdksResponse) ? sdksResponse : [];
    }
    else if (tab === 'component') {
      const response = await getComponentSystemDetail(boardName, targetName);
      if (!targetScope.isLatest(targetSeq)) {
        return;
      }
      curTargetBasics.value = response;
    }
  }
  catch {
    if (!targetScope.isLatest(targetSeq)) {
      return;
    }
    curTargetBasics.value = null;
  }
};

const fetchEsbSdks = async (boardName: string, targetSeq: number) => {
  try {
    const response = await getESBSDKDetail(boardName, { language: 'python' });
    if (!targetScope.isLatest(targetSeq)) {
      return;
    }
    sdks.value = [{
      language: 'python',
      ...response,
    }];
  }
  catch {
    if (!targetScope.isLatest(targetSeq)) {
      return;
    }
    sdks.value = [];
  }
};

const fetchApigwStages = async (targetName: string, targetSeq: number): Promise<IStage[]> => {
  try {
    const stages = await getDocsStageList(targetName, {
      limit: 10000,
      offset: 0,
    });
    if (!targetScope.isLatest(targetSeq)) {
      return [];
    }
    return stages ?? [];
  }
  catch {
    return [];
  }
};

const fetchBoardList = async (boardName: string, targetSeq: number) => {
  try {
    const response = await getComponentSystemList(boardName);
    if (!targetScope.isLatest(targetSeq)) {
      return;
    }
    boardList.value = response ?? [];
  }
  catch {
    if (!targetScope.isLatest(targetSeq)) {
      return;
    }
    boardList.value = [];
  }
};

const loadResourceDoc = async (api: IDocApi, context: IListContext) => {
  const docKey = buildDocKey(context, api.name);
  if (docScope.isLoaded(docKey) || docScope.isPending(docKey)) {
    return;
  }

  const currentDocSeq = docScope.begin(docKey);
  // 切换文档时先清空旧正文与调用地址，避免在途或失败场景残留上一资源的展示内容
  clearDocState();
  isLoading.value = true;

  try {
    let res: IDocContent | undefined;
    if (context.tab === 'gateway') {
      res = await getDocsResourceDoc(context.targetName, api.name, { stage_name: context.stageName });
    }
    else if (context.tab === 'component') {
      res = await getSystemComponentDoc(context.boardName, context.targetName, api.name);
    }

    if (!docScope.isLatest(currentDocSeq)) {
      return;
    }

    const {
      content,
      updated_time,
      auth_content,
      body_content,
      resource_url,
    } = res || {};
    curDoc.value = res ?? null;
    updatedTime.value = updated_time ?? null;

    if (context.tab === 'gateway' && (auth_content || body_content || resource_url)) {
      // 拆分后的资源文档：调用地址、认证方式、正文分别展示，不再渲染完整 content
      const renderedAuth = renderMarkdown(auth_content || '');
      const renderedBody = renderMarkdown(body_content || '');
      authMarkdownHtml.value = renderedAuth.html;
      curApiMarkdownHtml.value = renderedBody.html;
      navList.value = [
        {
          id: 'doc-heading-调用地址',
          name: t('调用地址'),
        },
        ...(auth_content
          ? [
            {
              id: 'doc-heading-认证方式',
              name: t('认证方式'),
            },
          ]
          : []),
        ...renderedBody.headings,
      ];
    }
    else {
      // 组件文档或后端未升级时，仍按完整文档渲染
      const renderedMarkdown = renderMarkdown(content || '');
      authMarkdownHtml.value = '';
      curApiMarkdownHtml.value = renderedMarkdown.html;
      navList.value = renderedMarkdown.headings;
    }

    docScope.complete(currentDocSeq, docKey);
  }
  catch {
    if (!docScope.fail(currentDocSeq)) {
      return;
    }
    clearDocState();
  }
  finally {
    if (docScope.isLatest(currentDocSeq)) {
      isLoading.value = false;
    }
  }
};

const syncSelectedApiAndDoc = async (context: ISelectedApiContext) => {
  const nextApi = resolveSelectedApi(apiList.value, context.apiName);
  curApi.value = nextApi;

  if (!nextApi) {
    docScope.invalidate();
    clearDocState();
    isLoading.value = false;
    return;
  }

  await loadResourceDoc(nextApi, context);
};

const loadApiList = async (context: IListContext) => {
  const listKey = buildListKey(context);
  if (listScope.isLoaded(listKey) || listScope.isPending(listKey)) {
    return;
  }

  const currentListSeq = listScope.begin(listKey);
  docScope.invalidate();
  // 切换环境或重新拉取列表时同步清空旧选中资源，避免在途窗口用目标环境名拼接旧资源 path/method
  curApi.value = null;
  clearDocState();
  isLoading.value = true;

  try {
    let res: IDocApi[] = [];
    if (context.tab === 'gateway') {
      res = await getDocsResourceList(context.targetName, {
        limit: 10000,
        offset: 0,
        stage_name: context.stageName,
      });
    }
    else if (context.tab === 'component') {
      res = await getSystemAPIList(context.boardName, context.targetName);
    }

    if (!listScope.complete(currentListSeq, listKey)) {
      return;
    }

    // 为未配置标签的资源补充默认分类，避免原地修改响应对象
    apiList.value = (res ?? []).map(api => ({
      ...api,
      labels: api.labels?.length ? api.labels : [{ ...defaultApiCategory.value }],
    }));

    await syncSelectedApiAndDoc({
      ...context,
      apiName: routeContext.value.apiName,
    });
  }
  catch {
    if (!listScope.fail(currentListSeq)) {
      return;
    }
    apiList.value = [];
    curApi.value = null;
    docScope.invalidate();
    clearDocState();
    isLoading.value = false;
  }
};

const initTarget = async (context: ITargetContext) => {
  const targetKey = buildTargetKey(context);
  const currentTargetSeq = targetScope.begin(targetKey);
  const prevBoard = board.value;

  listScope.invalidate();
  docScope.invalidate();

  curTab.value = context.tab;
  board.value = context.boardName;
  curTargetName.value = context.targetName;
  curTargetBasics.value = null;
  sdks.value = [];
  stageList.value = [];
  curStageName.value = '';
  apiList.value = [];
  curApi.value = null;
  keyword.value = '';
  clearDocState();
  isLoading.value = true;
  if (context.tab !== 'component' || prevBoard !== context.boardName) {
    boardList.value = [];
  }

  const basicsPromise = fetchTargetBasics(context, currentTargetSeq);
  const esbSdksPromise = context.tab === 'component'
    ? fetchEsbSdks(context.boardName, currentTargetSeq)
    : Promise.resolve();
  const boardListPromise = context.tab === 'component'
    ? fetchBoardList(context.boardName, currentTargetSeq)
    : Promise.resolve();

  let effectiveStage = '';
  if (context.tab === 'gateway') {
    const stages = await fetchApigwStages(context.targetName, currentTargetSeq);
    if (!targetScope.isLatest(currentTargetSeq)) {
      return;
    }
    stageList.value = stages;
    effectiveStage = resolveStageName(routeContext.value.stage, stages);
    curStageName.value = effectiveStage;
  }

  if (!targetScope.complete(currentTargetSeq, targetKey)) {
    return;
  }

  await Promise.all([
    basicsPromise,
    esbSdksPromise,
    boardListPromise,
    loadApiList({
      ...context,
      stageName: effectiveStage,
    }),
  ]);
};

const handleApiClick = (resId: number, apiName: string) => {
  if (curApi.value?.id === resId) {
    return;
  }

  router.replace({
    name: API_DOC_DETAIL_ROUTE_NAME,
    params: { ...route.params },
    query: {
      ...route.query,
      apiName,
    },
  });
};

const handleStageChange = (stage?: unknown) => {
  const nextStage = typeof stage === 'string' && stage ? stage : curStageName.value;
  curStageName.value = nextStage;
  router.replace({
    name: API_DOC_DETAIL_ROUTE_NAME,
    params: { ...route.params },
    query: {
      ...route.query,
      stage: nextStage,
    },
  });
};
// --- 路由同步与异步请求竞态控制结束 ---

const getHighlightedHtml = (value: string = '') => {
  const keyword = debouncedKeyword.value;
  // 提前返回，同时避免空关键字导致 indexOf 死循环
  if (!keyword) {
    return value;
  }

  const lowerValue = value.toLowerCase();
  const lowerKeyword = keyword.toLowerCase();
  let result = '';
  let startIndex = 0;
  let matchIndex = lowerValue.indexOf(lowerKeyword, startIndex);

  while (matchIndex !== -1) {
    // 匹配位置之前的普通文本
    result += value.slice(startIndex, matchIndex);
    // 高亮片段，截取原文以保留大小写
    result += `<b class="ag-keyword">${value.slice(matchIndex, matchIndex + keyword.length)}</b>`;
    // 从本次匹配结束处继续往后找
    startIndex = matchIndex + keyword.length;
    matchIndex = lowerValue.indexOf(lowerKeyword, startIndex);
  }

  // 拼接最后一段剩余文本
  result += value.slice(startIndex);
  return result;
};

const nameRefs = new Map<number, HTMLElement>();
const descRefs = new Map<number, HTMLElement>();
type IOverflow = {
  name: boolean
  desc: boolean
};

const overflowMap = ref<Record<number, IOverflow>>({});

const toHTMLElement = (el: TemplateElement): HTMLElement | null => {
  if (!el) return null;
  if (el instanceof HTMLElement) return el;
  if ('$el' in el && el.$el instanceof HTMLElement) return el.$el;
  return null;
};

const setNameRef = (el: TemplateElement, id: number) => {
  const node = toHTMLElement(el);
  if (!node) {
    nameRefs.delete(id);
    return;
  }
  nameRefs.set(id, node);
};

const setDescRef = (el: TemplateElement, id: number) => {
  const node = toHTMLElement(el);
  if (!node) {
    descRefs.delete(id);
    return;
  }
  descRefs.set(id, node);
};

const checkOverflow = () => {
  nameRefs.forEach((el, id) => {
    const nameOverflow = el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight;
    if (!overflowMap.value[id]) {
      overflowMap.value[id] = {
        name: false,
        desc: false,
      };
    }
    overflowMap.value[id].name = nameOverflow;
  });
  descRefs.forEach((el, id) => {
    const descOverflow = el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight;
    if (!overflowMap.value[id]) {
      overflowMap.value[id] = {
        name: false,
        desc: false,
      };
    }
    overflowMap.value[id].desc = descOverflow;
  });
};

const handleSystemChange = (system: ISystem) => {
  if (system.name === curTargetName.value) {
    return;
  }
  router.replace({
    name: API_DOC_DETAIL_ROUTE_NAME,
    params: {
      curTab: curTab.value,
      board: board.value,
      targetName: system.name,
    },
  });
};

const handleGoBack = () => {
  router.push({
    name: 'ApiDocs',
    params: { curTab: curTab.value },
  });
};

watch(
  [routeContext, () => featureFlagStore.isEnableEsbApiDoc],
  ([next, isEnableEsbApiDoc]) => {
    if (!next.isDetailRoute) {
      invalidateAllRequests();
      isLoading.value = false;
      return;
    }

    // 未启用组件 API 文档时拦截组件详情访问，避免发 ESB 请求或把组件系统名当作网关名查询；
    // 详情页的 stage/apiName 等查询参数对网关列表页无意义，重定向时主动丢弃
    if (next.tab === 'component' && !isEnableEsbApiDoc) {
      invalidateAllRequests();
      isLoading.value = false;
      void router.replace({
        name: 'ApiDocs',
        params: { curTab: 'gateway' },
      });
      return;
    }

    if (!next.targetName) {
      invalidateAllRequests();
      isLoading.value = false;
      return;
    }

    const targetContext: ITargetContext = {
      tab: next.tab,
      boardName: next.boardName,
      targetName: next.targetName,
    };
    const targetKey = buildTargetKey(targetContext);
    if (targetScope.isPending(targetKey)) {
      return;
    }
    if (!targetScope.isLoaded(targetKey)) {
      void initTarget(targetContext);
      return;
    }

    const effectiveStage = next.tab === 'gateway'
      ? resolveStageName(next.stage, stageList.value)
      : '';
    if (next.tab === 'gateway') {
      curStageName.value = effectiveStage;
    }

    const listContext: IListContext = {
      ...targetContext,
      stageName: effectiveStage,
    };
    const listKey = buildListKey(listContext);
    if (listScope.isPending(listKey)) {
      return;
    }
    if (!listScope.isLoaded(listKey)) {
      void loadApiList(listContext);
      return;
    }

    void syncSelectedApiAndDoc({
      ...listContext,
      apiName: next.apiName,
    });
  },
  { immediate: true },
);

onUnmounted(() => {
  invalidateAllRequests();
});
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.page-wrap {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

.page-header {
  position: sticky;
  top: 0;
  z-index: 1;
  display: flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: space-between;
  height: 52px;
  padding-inline: 24px;
  background: var(--ag-bg-surface);
  box-shadow: var(--ag-shadow-header);

  .header-main {
    box-sizing: border-box;
    display: flex;
    flex-grow: 1;
    flex-basis: 52px;
    margin-right: auto;
    font-size: var(--ag-font-size-md);
    color: var(--ag-text-primary);

    .icon-ag-return-small {
      font-size: 32px;
      color: var(--ag-color-primary);
      cursor: pointer;
    }

    .gateway-header-name {
      display: flex;
      gap: 8px;
      align-items: center;
      min-width: 0;

      .display-name,
      .sub-title {
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }

      .display-name {
        flex-shrink: 0;
        line-height: 22px;
      }

      .sub-title {
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
        color: var(--ag-text-muted);
      }
    }

    .system-dropdown-wrap {
      display: flex;
      align-items: center;

      .dropdown-trigger-btn {
        display: flex;
        gap: 4px;
        align-items: center;
        height: 30px;
        padding-inline: 6px;
        font-size: var(--ag-font-size-xs);
        line-height: 28px;
        color: var(--ag-color-primary);
        cursor: pointer;
      }

      .dropdown-trigger-content {
        :deep(.bk-dropdown-item) {
          max-width: 300px;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
      }
    }
  }
}

.page-content {
  box-sizing: border-box;
  display: flex;
  flex: 1;
  width: 100%;
  min-height: 0;
  padding: 16px 0;
  margin: 0 auto;

  .detail-resize-layout {
    flex-grow: 1;
    height: 100%;
    min-height: 0;
    margin-left: 40px;
  }

  .left {
    box-sizing: border-box;
    height: 100%;
    padding-right: 8px;
  }

  .left-aside-wrap {
    display: flex;
    flex-direction: column;
    width: auto;
    min-width: 280px;
    height: 100%;
    min-height: 0;
    background-color: var(--ag-bg-surface);
    border-radius: var(--ag-radius-sm);
    box-shadow: var(--ag-shadow-card);

    .left-aside-header {
      flex-shrink: 0;
      padding: 16px 16px 12px;

      .title {
        display: flex;
        align-items: center;
        margin-bottom: 12px;
        font-size: var(--ag-font-size-base);
        font-weight: 700;
        line-height: 22px;
        color: var(--ag-text-primary);
        letter-spacing: 0;

        .sub-title {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          min-width: 16px;
          height: 16px;
          padding: 0 5px;
          margin-left: 8px;
          font-size: var(--ag-font-size-xs);
          font-weight: 400;
          line-height: 16px;
          color: var(--ag-text-muted);
          background: var(--ag-bg-hover);
          border-radius: var(--ag-radius-lg);
        }
      }

      .nav-filters {
        display: flex;
        flex-direction: column;
        gap: 8px;

        :deep(.bk-select),
        :deep(.bk-input) {
          width: 100%;
        }
      }
    }

    .resource-list {
      flex: 1;
      min-height: 0;
      overflow-y: auto;

      .api-group-collapse {
        max-height: 100%;
        overflow: auto;

        :deep(.bk-collapse-item) {
          margin-bottom: 4px;
          background: transparent;
          border: none;
          box-shadow: none;
        }

        :deep(.bk-collapse-header) {
          height: auto;
          padding: 0;
          line-height: 22px;
          background: transparent !important;
        }

        :deep(.icon-angle-right) {
          display: none;
        }

        @include custom-scrollbar;

        .custom-icon {
          display: inline-block;
          margin: -3px 6px 0 0;
          font-size: 13px;
          vertical-align: middle;
        }

        .api-group-collapse-header {
          display: flex;
          align-items: center;
          padding: 6px 16px;
          cursor: pointer;

          .api-group-collapse-title {
            margin-left: 4px;
            font-size: var(--ag-font-size-xs);
            font-weight: 700;
            line-height: 20px;
            color: var(--ag-text-regular);
          }

          .menu-header-icon {
            font-size: var(--ag-font-size-base);
            color: var(--ag-text-muted);
            transition: all var(--ag-transition-base);

            &.fold {
              transform: rotate(-90deg);
            }
          }
        }

        :deep(.bk-collapse-content) {
          padding: 0;
        }
      }

      .resource-item {
        display: flex;
        flex-direction: column;
        justify-content: center;
        min-height: 48px;
        padding: 8px 16px 8px 32px;
        cursor: pointer;
        background: var(--ag-bg-surface);

        .res-item-desc {
          display: -webkit-box;
          overflow: hidden;
          -webkit-line-clamp: 1;
          font-size: var(--ag-font-size-xs);
          line-height: 20px;
          color: var(--ag-text-muted);
          -webkit-box-orient: vertical;
        }

        .res-item-name {
          display: block;
          overflow: hidden;
          text-overflow: ellipsis;
          font-size: var(--ag-font-size-base);
          line-height: 22px;
          color: var(--ag-text-primary);
          white-space: nowrap;
        }

        &:hover,
        &.active {
          background: var(--ag-color-primary-light);

          .res-item-name {
            color: var(--ag-color-primary);
          }
        }
      }
    }
  }

  .main-content-wrap {
    position: relative;
    box-sizing: border-box;
    height: 100%;
    min-height: 0;
    padding-right: 8px;
  }

  /* 去掉左侧伸缩栏的拉伸线 */

  :deep(.bk-resize-layout-left > .bk-resize-layout-aside) {
    padding-right: 8px;
    border-right: none;
  }

  /* 去掉右侧伸缩栏的拉伸线 */

  :deep(.bk-resize-layout-right > .bk-resize-layout-aside) {
    border-left: none;
    transition: none !important;
  }

  /* 隐藏的折叠按钮 */

  :deep(.bk-resize-layout > .bk-resize-layout-aside .bk-resize-collapse) {
    /* 避免折叠按钮溢出制造横向滚动条 */

    svg {
      width: 16px !important;
      height: 16px !important;
    }
  }
}

.custom-scroll-bar {
  @include custom-scrollbar;

  &::-webkit-scrollbar-track {
    background: transparent;
  }
}
</style>

<!-- eslint-disable-next-line vue/enforce-style-attribute -- 覆盖挂载在 body 下的侧滑抽屉标题样式 -->
<style lang="scss">
.gateway-detail-sideslider {
  .bk-sideslider-title {
    display: flex;
    width: 100%;
    padding-right: 0;
  }
}
</style>
