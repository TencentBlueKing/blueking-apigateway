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
  <div
    class="docs-main"
    :class="{ 'has-page-tabs': featureFlagStore.isEnableEsbApiDoc }"
  >
    <header
      v-if="featureFlagStore.isEnableEsbApiDoc"
      class="page-tabs"
    >
      <nav class="tabs-group">
        <section
          class="page-tab"
          :class="{ 'active': curTab === 'gateway' }"
          @click="curTab = 'gateway'"
        >
          {{ t('网关 API 文档') }}
        </section>
        <section
          class="page-tab"
          :class="{ 'active': curTab === 'component' }"
          @click="curTab = 'component'"
        >
          {{ t('组件 API 文档') }}
        </section>
      </nav>
    </header>
    <div class="docs-container">
      <header
        v-if="curTab === 'gateway'"
        class="title-container"
      >
        <BkInput
          v-model="filterData.keyword"
          class="flex-grow-1"
          type="search"
          :placeholder="t('请输入网关展示名、ID 或描述')"
          clearable
        />
        <div class="plugin-filter">
          <BkCheckbox v-model="filterData.show_plugin_gateway">
            <span
              v-bk-tooltips="{ content: t('由蓝鲸应用插件自动创建的网关') }"
              class="plugin-filter-tooltip"
            >
              {{ t('展示插件网关') }}
            </span>
          </BkCheckbox>
        </div>
      </header>
      <!--  当选中 网关API文档 时  -->
      <div
        v-if="curTab === 'gateway'"
        class="content-of-apigw"
      >
        <main class="docs-list">
          <AgTable
            ref="tableRef"
            cache-identifier="ApiDocs"
            resizable
            default-row-size="large"
            :api-method="getTableData"
            :columns="columns"
            @clear-filter="handleClearFilterKey"
          />
        </main>
      </div>
      <!--  当选中 组件API文档 时  -->
      <div
        v-else-if="curTab === 'component'"
        class="content-of-component"
      >
        <main class="category-list">
          <article
            v-for="(systemBoard, index) in componentSystemList"
            :key="systemBoard.board"
            class="category-wrap"
          >
            <!--  system 类别 title 和搜索栏  -->
            <header class="top-bar">
              <main class="bar-title">
                <span class="title">{{ systemBoard.board_label }}</span>
                <BkLink
                  v-bk-tooltips="{ content: t('SDK未生成，可联系负责人生成SDK'), disabled: systemBoard.sdk?.sdk_download_url }"
                  :href="systemBoard.sdk?.sdk_download_url"
                  :disabled="!systemBoard.sdk?.sdk_download_url"
                  target="_blank"
                  theme="primary"
                  class="text-12px"
                  @click.prevent="handleESBSdkDetailClick(systemBoard)"
                >
                  {{ t('查看 SDK') }}
                </BkLink>
              </main>
              <aside
                v-if="index === 0"
                class="bar-aside"
              >
                <ComponentSearcher
                  v-if="componentSystemList.length > 0"
                  :version-list="componentSystemList"
                />
                <BkLink
                  theme="primary"
                  class="text-12px"
                  @click.prevent="isSdkInstructionSliderShow = true"
                >
                  <AgIcon name="document" />
                  {{ t('SDK 使用说明') }}
                </BkLink>
              </aside>
            </header>
            <!--  组件  -->
            <main class="components-wrap">
              <!--  组件分类  -->
              <article
                v-for="cat in systemBoard.categories"
                :key="cat.id"
                :ref="categoryRefs.set"
                class="component-group"
                :data-_nav-id="`${systemBoard.board}-${cat.id}`"
              >
                <header class="group-title">
                  <span class="name">{{ cat.name }}</span>
                  <span class="count">{{ `(${cat.systems.length})` }}</span>
                </header>
                <!--  分类中的组件卡片  -->
                <main class="group-items">
                  <article
                    v-for="system in cat.systems"
                    :key="system.name"
                    class="item"
                    @click="gotoDetails(system, systemBoard.board)"
                  >
                    <main class="title">
                      <div class="name">
                        {{ system.description }}
                      </div>
                      <div class="name-en">
                        {{ system.name }}
                      </div>
                    </main>
                    <aside class="background-image">
                      <i class="apigateway-icon icon-ag-component-intro" />
                    </aside>
                  </article>
                </main>
              </article>
            </main>
          </article>
        </main>
        <!--  右侧导航目录  -->
        <BkAffix :offset-top="152">
          <aside class="component-nav-list">
            <BkCollapse
              v-model="navPanelNamesList"
              class="collapse-cls"
              use-card-theme
            >
              <BkCollapsePanel
                v-for="systemBoard in componentSystemList"
                :key="systemBoard.board"
                :name="systemBoard.board"
                :model-value="isActiveNavPanel(systemBoard.board)"
              >
                <template #header>
                  <div class="panel-header">
                    <main class="flex items-center">
                      <AngleUpFill
                        :class="[
                          isActiveNavPanel(systemBoard.board) ? 'panel-header-show' : 'panel-header-hide'
                        ]"
                      />
                      <div class="title ml-4px">
                        {{ systemBoard.board_label }}
                      </div>
                    </main>
                  </div>
                </template>
                <template #content>
                  <nav class="panel-content">
                    <article
                      v-for="cat in systemBoard.categories"
                      :key="cat.id"
                      class="category-item"
                      :class="{ 'active': curCategoryNavId === cat._navId }"
                      @click="handleNavClick(cat)"
                    >
                      {{ cat.name }}
                    </article>
                  </nav>
                </template>
              </BkCollapsePanel>
            </BkCollapse>
          </aside>
        </BkAffix>
      </div>
    </div>
    <!--  SDK使用说明 Slider  -->
    <SDKInstructionSlider v-model="isSdkInstructionSliderShow" />
    <!--  网关/组件 SDK 地址 dialog  -->
    <SDKDetailDialog
      v-model="isSdkDetailDialogShow"
      :sdks="curSdks"
      :languages="curTab === 'component' ? ['python'] : undefined"
      :target-name="curTargetName"
      :board="curSdkBoard"
    />
  </div>
</template>

<script lang="tsx" setup>
import { getComponentSystemList, getESBSDKList } from '@/services/source/docs/esb';
import { getDocsGatewayList } from '@/services/source/docs/gateway';
import SDKInstructionSlider from './components/SDKInstructionSlider.vue';
import SDKDetailDialog from './components/SDKDetailDialog.vue';
import ComponentSearcher from './components/ComponentSearcher.vue';
import type {
  IDocsEsbBoardsSdksListResponse,
  IDocsEsbBoardsSystemsListResponse,
  ISystemCategorySLZ,
  ISystemSLZ,
} from '@/services/types/docs/esb.ts';
import type { IDocsGatewaysListResponse } from '@/services/types/docs/gateway.ts';
import type { ISdkItem } from './components/DocSdkSection.vue';
import { type DocTab, docTabKey } from './utils/doc-context';
import { AngleUpFill } from 'bkui-vue/lib/icon';
import { useTemplateRefsList } from '@vueuse/core';
import { TENANT_MODE_TEXT_MAP } from '@/enums';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import AgTable, { type IAgTableInstance, type ITableColumn } from '@/components/base/ag-table';
import { getGatewayDisplayName, getGatewayFullName, hasDistinctDisplayName } from '@/utils/gateway-name';
import { Affix as BkAffix } from 'bkui-vue';

interface ICategory extends ISystemCategorySLZ { _navId: string }

interface IBoard extends IDocsEsbBoardsSystemsListResponse {
  categories: ICategory[]
  sdk?: IDocsEsbBoardsSdksListResponse & { language: string }
}

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const featureFlagStore = useFeatureFlag();

const filterData = ref({
  keyword: '',
  show_plugin_gateway: false,
});

const tableRef = useTemplateRef<IAgTableInstance<IDocsGatewaysListResponse>>('tableRef');

// 组件分类模板引用列表
const categoryRefs = useTemplateRefsList<HTMLElement>();

// 当前展示的是 网关 | 组件 相关内容
const curTab = ref<DocTab>('gateway');
const curTargetName = ref('');
const board = ref('default');
const curCategoryNavId = ref('');
const navPanelNamesList = ref<string[]>([]);
const isSdkInstructionSliderShow = ref(false);
const isSdkDetailDialogShow = ref(false);
const componentSystemList = ref<IBoard[]>([]); // 组件系统列表
const curSdks = ref<ISdkItem[]>([]);
const curSdkBoard = ref('default');

// 提供当前 tab 的值
provide(docTabKey, curTab);

const columns = computed<ITableColumn<IDocsGatewaysListResponse>[]>(() => [
  {
    colKey: 'name',
    title: t('网关'),
    width: 280,
    cell: (_h, { row }) => {
      if (!row?.name) {
        return '--';
      }
      const gatewayIconConfig = row.kind === 2
        ? {
          name: 'apiwendang-ai',
          color: '#6228FF',
          bgColor: 'rgba(98, 40, 255, 0.12)',
        }
        : row.kind === 1
          ? {
            name: 'apiwendang-biancheng',
            color: '#0E3377',
            bgColor: 'rgba(14, 51, 119, 0.12)',
          }
          : {
            name: 'apiwendang-wangguan',
            color: '#3A84FF',
            bgColor: 'rgba(58, 132, 255, 0.12)',
          };

      return (
        <div class="flex items-center">
          <div
            class="flex items-center justify-center rounded-4px w-32px h-32px mr-8px"
            style={{ backgroundColor: gatewayIconConfig.bgColor }}
          >
            <ag-icon
              svg
              name={gatewayIconConfig.name}
              size="32"
              color={gatewayIconConfig.color}
            />
          </div>
          <div class="flex flex-1 flex-nowrap items-start min-w-0">
            <div
              v-bk-tooltips={{
                content: getGatewayFullName(row),
                placement: 'top',
                disabled: !row.isOverflow,
                extCls: 'max-w-480px',
              }}
              class="min-w-0 cursor-pointer mr-4px"
              onMouseenter={(e: MouseEvent) => tableRef.value?.handleCellEnter({
                e,
                row,
              })}
              onMouseleave={() => tableRef.value?.handleCellLeave({ row })}
              onClick={() => gotoDetails(row)}
            >
              <div class="truncate color-#3a84ff font-bold">
                { getGatewayDisplayName(row) }
              </div>
              {
                hasDistinctDisplayName(row)
                  ? <div class="truncate text-12px color-#979ba5 font-normal">{ row.name }</div>
                  : ''
              }
            </div>
            {
              row.is_official
                ? (
                  <bk-tag
                    class="shrink-0"
                    theme="success"
                  >
                    { t('官方') }
                  </bk-tag>
                )
                : ''
            }
            {
              row.is_deprecated
                ? (
                  <bk-tag
                    class="shrink-0"
                    v-bk-tooltips={{
                      content: row.deprecated_note ?? '',
                      placement: 'top',
                      disabled: !row.deprecated_note,
                      extCls: 'max-w-200px',
                    }}
                    theme="danger"
                  >
                    deprecated
                  </bk-tag>
                )
                : ''
            }
          </div>
        </div>
      );
    },
  },
  ...(featureFlagStore.isTenantMode
    ? [
      {
        colKey: 'tenant_mode',
        title: t('租户模式'),
        width: 120,
        ellipsis: true,
        cell: (_h, { row }) => <span>{ TENANT_MODE_TEXT_MAP[row.tenant_mode || ''] || '--' }</span>,
      },
      {
        colKey: 'tenant_id',
        title: t('租户 ID'),
        width: 120,
        ellipsis: true,
        cell: (_h, { row }) => <span>{ row.tenant_id || '--' }</span>,
      },
    ] satisfies ITableColumn<IDocsGatewaysListResponse>[]
    : []),
  {
    colKey: 'description',
    title: t('网关描述'),
    ellipsis: true,
    cell: (_h, { row }) => <span>{ row.description || '--' }</span>,
  },
  ...(!featureFlagStore.isTenantMode
    ? [
      {
        colKey: 'maintainers',
        title: t('网关负责人'),
        width: 180,
        cell: (_h, { row }) => (
          row.maintainers?.length
            ? (
              <div
                v-bk-tooltips={{
                  content: row.maintainers.join(', '),
                  placement: 'top',
                  disabled: !row.isOverflow,
                  extCls: 'max-w-480px',
                }}
                class="truncate"
                onMouseenter={(e: MouseEvent) => tableRef.value?.handleCellEnter({
                  e,
                  row,
                })}
                onMouseleave={() => tableRef.value?.handleCellLeave({ row })}
              >
                {
                  !featureFlagStore.isEnableDisplayName
                    ? (
                      <span>
                        { row.maintainers.join(',') }
                      </span>
                    )
                    : (
                      <span>
                        {
                          row.maintainers.map((maintainer, index) => (
                            <span key={`${row.id}-${maintainer}`}>
                              <bk-user-display-name userId={maintainer} />
                              {
                                index !== (row.maintainers.length - 1)
                                  ? <span>,</span>
                                  : ''
                              }
                            </span>
                          ))
                        }
                      </span>
                    )
                }
              </div>
            )
            : '--'
        ),
      },
    ] satisfies ITableColumn<IDocsGatewaysListResponse>[]
    : []),
  ...(featureFlagStore.isEnableGatewaySdk
    ? [
      {
        colKey: 'actions',
        title: t('操作'),
        width: 100,
        fixed: 'right',
        cell: (_h, { row }) => (
          <bk-button
            v-bk-tooltips={{
              content: t('SDK未生成，可联系负责人生成SDK'),
              disabled: row.sdks?.length,
            }}
            text
            theme="primary"
            disabled={!row.sdks?.length}
            onClick={() => handleSdkDetailClick(row)}
          >
            {t('查看 SDK')}
          </bk-button>
        ),
      },
    ] satisfies ITableColumn<IDocsGatewaysListResponse>[]
    : []),
]);

watch(
  filterData,
  () => {
    tableRef.value?.fetchData(filterData.value, { resetPage: true });
  },
  { deep: true },
);

const getTableData = async (params: {
  offset?: number
  limit?: number
} = {}) => getDocsGatewayList({
  ...params,
  show_plugin_gateway: filterData.value.show_plugin_gateway,
});

const gotoDetails = (row: IDocsGatewaysListResponse | ISystemSLZ, systemBoard?: string) => {
  const params = {
    targetName: row.name,
    curTab: curTab.value,
  };

  if (curTab.value === 'component') {
    Object.assign(params, { board: systemBoard || 'default' });
  }

  router.push({
    name: 'ApiDocDetail',
    params,
  });
};

const handleClearFilterKey = () => {
  filterData.value = {
    keyword: '',
    show_plugin_gateway: false,
  };
};

// 控制组件系统列表加载状态与请求序号，防止开关异步刷新或卸载后旧响应覆盖状态
let componentListRequestSeq = 0;
let isComponentListLoaded = false;
let isComponentListPending = false;

const invalidateComponentSystemList = () => {
  componentListRequestSeq += 1;
  isComponentListLoaded = false;
  isComponentListPending = false;
};

const fetchComponentSystemList = async () => {
  if (isComponentListLoaded || isComponentListPending) {
    return;
  }
  const requestSeq = ++componentListRequestSeq;
  isComponentListPending = true;
  try {
    const systemList = await getComponentSystemList(board.value);
    if (requestSeq !== componentListRequestSeq) {
      return;
    }
    // esb 的 sdk 语言，目前只有 python
    const language = 'python';
    const sdkResponse = await getESBSDKList(board.value, { language });
    if (requestSeq !== componentListRequestSeq) {
      return;
    }
    const sdkList = (sdkResponse || []).map(sdk => ({
      ...sdk,
      language,
    }));
    const nextBoards: IBoard[] = [];
    const nextNavPanelNames: string[] = [];
    systemList.forEach((system) => {
      // 分类导航 ID 和 SDK 是页面展示数据，不属于接口响应。
      nextBoards.push({
        ...system,
        categories: system.categories.map(category => ({
          ...category,
          _navId: `${system.board}-${category.id}`,
        })),
        sdk: sdkList.find(sdk => sdk.board_label === system.board_label),
      });
      nextNavPanelNames.push(system.board);
    });
    componentSystemList.value = nextBoards;
    navPanelNamesList.value = nextNavPanelNames;
    isComponentListLoaded = true;
  }
  catch {
    if (requestSeq !== componentListRequestSeq) {
      return;
    }
    componentSystemList.value = [];
    navPanelNamesList.value = [];
    isComponentListLoaded = false;
  }
  finally {
    if (requestSeq === componentListRequestSeq) {
      isComponentListPending = false;
    }
  }
};

const handleNavClick = (cat: ICategory) => {
  const { _navId } = cat;
  curCategoryNavId.value = _navId ?? '';
  const categoryRef = categoryRefs.value.find((item: HTMLElement) => item.dataset?._navId === _navId);
  if (categoryRef?.scrollIntoView) {
    categoryRef.scrollIntoView({ behavior: 'smooth' });
  }
};

const handleSdkDetailClick = (row: IDocsGatewaysListResponse) => {
  curTargetName.value = row.name;
  curSdks.value = row.sdks ?? [];
  curSdkBoard.value = 'default';
  isSdkDetailDialogShow.value = true;
};

const handleESBSdkDetailClick = (board: IBoard) => {
  curTargetName.value = board.sdk?.board_label ?? '';
  curSdks.value = board.sdk ? [board.sdk] : [];
  curSdkBoard.value = board.board;
  isSdkDetailDialogShow.value = true;
};

// 判断导航目录是否为已展开状态
const isActiveNavPanel = (panelName: string) => {
  return navPanelNamesList.value.includes(panelName);
};

const isApiDocsRoute = computed(() => !route.name || route.name === 'ApiDocs');

watch(
  [isApiDocsRoute, () => featureFlagStore.isEnableEsbApiDoc, () => route.params.curTab],
  ([inDocsRoute, isEnableEsbApiDoc, routeCurTab]) => {
    if (!inDocsRoute) {
      invalidateComponentSystemList();
      return;
    }

    // 未启用组件 API 文档时统一展示网关 API 文档、失效在途请求并同步修正旧组件列表链接
    if (!isEnableEsbApiDoc) {
      invalidateComponentSystemList();
      if (curTab.value === 'component') {
        isSdkDetailDialogShow.value = false;
      }
      componentSystemList.value = [];
      navPanelNamesList.value = [];
      curCategoryNavId.value = '';
      isSdkInstructionSliderShow.value = false;
      curTab.value = 'gateway';
      if (routeCurTab === 'component') {
        void router.replace({
          name: 'ApiDocs',
          params: { curTab: 'gateway' },
          query: route.query,
        });
      }
      return;
    }

    // 记录返回到此页或路由参数切换时选中的 tab，并按需加载组件系统列表和 SDK
    curTab.value = routeCurTab === 'component' ? 'component' : 'gateway';
    void fetchComponentSystemList();
  },
  { immediate: true },
);

onUnmounted(() => {
  invalidateComponentSystemList();
});
</script>

<style lang="scss" scoped>
.docs-main {
  min-height: calc(100vh - var(--ag-header-height));
  background: var(--ag-bg-page);

  .page-tabs {
    position: sticky;
    top: 0;
    z-index: 10;
    display: flex;
    align-items: center;
    justify-content: center;
    height: 52px;
    background: var(--ag-bg-surface);
    box-shadow: var(--ag-shadow-header);

    .tabs-group {
      display: flex;
      justify-content: center;

      .page-tab {
        display: flex;
        align-items: center;
        justify-content: center;
        min-width: 135px;
        height: 52px;
        padding-inline: 6px;
        cursor: pointer;

        &:hover {
          color: var(--ag-color-primary);
        }

        &.active {
          color: var(--ag-color-primary);
          background-color: var(--ag-color-primary-lighter);
          border-top: 3px solid var(--ag-color-primary);
        }
      }
    }
  }

  .docs-container {
    width: 80%;
    min-width: 1200px;
    padding-bottom: 24px;
    margin: 0 auto;
  }

  .title-container {
    position: sticky;
    top: 0;
    z-index: 9;
    display: flex;
    gap: 16px;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    padding: 24px 0 16px;
    background-color: var(--ag-bg-page);
  }

  &.has-page-tabs {
    .title-container {
      top: 52px;
    }
  }

  .plugin-filter {
    display: inline-flex;
    align-items: center;
    height: 32px;
    padding: 0 12px;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-regular);
    white-space: nowrap;
    cursor: pointer;
    background: var(--ag-bg-surface);
    border: 1px solid var(--ag-border-color-strong);
    border-radius: var(--ag-radius-sm);

    &:hover {
      border-color: var(--ag-text-muted);
    }

    &:has(.is-checked) {
      color: var(--ag-color-primary);
      background: var(--ag-color-primary-lighter);
      border-color: var(--ag-color-primary);

      :deep(.bk-checkbox-label) {
        color: var(--ag-color-primary);
      }
    }

    :deep(.bk-checkbox) {
      display: inline-flex;
      align-items: center;
      margin: 0;
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
    }

    :deep(.bk-checkbox-label) {
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
      color: var(--ag-text-regular);
    }

    .plugin-filter-tooltip {
      text-decoration: underline dashed;
      text-underline-offset: 4px;
    }
  }

  .content-of-apigw {
    .docs-list {
      min-height: calc(100vh - 220px);
    }
  }

  .content-of-component {
    display: flex;
    padding-top: 24px;
    padding-bottom: 12px;

    .category-list {
      width: 1000px;
      height: calc(100vh - 152px);
      padding-right: 12px;
      overflow-y: auto;

      &::-webkit-scrollbar {
        width: 6px;
        height: 6px;
      }

      &::-webkit-scrollbar-thumb {
        background-color: var(--ag-border-color);
        border-radius: 3px;
      }

      &::-webkit-scrollbar-track {
        background-color: transparent;
        border-radius: 3px;
      }

      .category-wrap {
        margin-bottom: 4px;

        .top-bar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          height: 32px;
          margin-bottom: 16px;

          .bar-title {
            display: flex;
            gap: 24px;
            align-items: center;

            .title {
              font-size: var(--ag-font-size-md);
              font-weight: 700;
              line-height: 24px;
              color: var(--ag-text-primary);
              letter-spacing: 0;
            }
          }

          .bar-aside {
            display: flex;
            gap: 12px;
            align-items: center;
          }
        }

        .components-wrap {
          padding-bottom: 16px;

          .component-group {
            margin-bottom: 16px;
            scroll-margin-top: 68px;

            .group-title {
              display: flex;
              align-items: center;
              height: 32px;
              padding-inline: 16px;
              margin-bottom: 16px;
              background: var(--ag-bg-muted);
              border-radius: var(--ag-radius-sm);

              .name {
                margin-right: 8px;
                font-size: var(--ag-font-size-base);
                color: var(--ag-text-primary);
              }

              .count {
                color: var(--ag-text-muted);
              }
            }

            .group-items {
              display: flex;
              flex-wrap: wrap;
              gap: 16px;

              .item {
                position: relative;
                width: 238px;
                height: 80px;
                padding: 16px;
                background: var(--ag-bg-surface);
                border-radius: var(--ag-radius-sm);
                box-shadow: var(--ag-shadow-card);
                transition: box-shadow var(--ag-transition-base) ease-in-out;

                .title {
                  .name,
                  .name-en {
                    font-size: var(--ag-font-size-base);
                    line-height: 22px;
                    letter-spacing: 0;
                  }

                  .name {
                    margin-bottom: 5px;
                    color: var(--ag-text-primary);
                    transition: color var(--ag-transition-base) ease-in-out;
                  }

                  .name-en {
                    color: var(--ag-text-disabled);
                  }
                }

                .background-image {
                  position: absolute;
                  top: 20px;
                  right: 16px;
                  display: flex;
                  align-items: center;
                  width: 40px;
                  height: 40px;
                  font-size: 40px;
                  color: var(--ag-color-primary-lighter);
                }

                &:hover {
                  cursor: pointer;
                  box-shadow: var(--ag-shadow-elevated);

                  .title {
                    .name {
                      color: var(--ag-color-primary);
                    }
                  }
                }
              }
            }
          }
        }
      }
    }

    .component-nav-list {
      width: 187px;
      padding-left: 24px;

      :deep(.collapse-cls) {
        .bk-collapse-item {
          box-shadow: none;
        }
      }

      :deep(.bk-collapse-content) {
        padding: 0 !important;
        font-size: var(--ag-font-size-base);
      }

      .panel-header {
        display: flex;
        align-items: center;
        padding-bottom: 7px;
        padding-left: 9px;
        cursor: pointer;
        border-left: 1px solid var(--ag-border-color);

        .title {
          height: 22px;
        }

        .panel-header-show {
          transform: rotate(0deg);
          transition: var(--ag-transition-base);
        }

        .panel-header-hide {
          transform: rotate(-90deg);
          transition: var(--ag-transition-base);
        }
      }

      .panel-content {
        .category-item {
          padding-block: 7px;
          padding-left: 40px;
          line-height: 22px;
          cursor: pointer;
          border-left: 1px solid var(--ag-border-color);

          &:hover {
            color: var(--ag-color-primary);
          }

          &.active {
            border-color: var(--ag-color-primary);
          }
        }
      }
    }
  }

  :deep(.t-table__body) {
    tr > td {
      padding: 7.5px 16px;
    }
  }
}
</style>
