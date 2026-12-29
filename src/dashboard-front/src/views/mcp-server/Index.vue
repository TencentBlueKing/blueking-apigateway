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
  <div>
    <div class="page-wrapper">
      <McpServerToolbar
        v-model:search-value="searchValue"
        v-model:publish-time="filterData.order_by"
        class="mb-16px"
        :placeholder="t('搜索 MCP 名称、展示名、描述、环境、分类、标签')"
        :search-data="searchData"
        :is-show-publish-time="!isTableView"
        :selections="selections"
        @batch-copy="handleBatchCopy"
        @sort-change="handleSortChange"
      >
        <template #mcpServerBtn>
          <BkButton
            theme="primary"
            @click="handleAddServerClick"
          >
            <Plus class="text-22px" />
            {{ t("新建") }}
          </BkButton>
        </template>
        <template #mcpServerTab>
          <div class="flex mcp-server-tab">
            <div
              v-for="tab of mcpStatusList"
              :key="tab.id"
              class="flex items-center mcp-server-tab-item"
              :class="[
                {
                  'is-active': tab.id === activeStatusTab,
                },
              ]"
              @click.stop="handleStatusTabChange(tab)"
            >
              <div
                v-show="['0', '1'].includes(tab.id)"
                class="mr-6px ag-dot"
                :class="[
                  {
                    'border-#2caf5e bg-#daf6e5': ['1'].includes(tab.id),
                  },
                  {
                    'border-#c4c6cc bg-#f5f7fa': ['0'].includes(tab.id),
                  },
                ]"
              />
              <div>{{ tab.name }}</div>
            </div>
          </div>
        </template>
        <template #mcpServerPreview>
          <div class="flex mcp-server-tab min-w-56px!">
            <div
              v-for="tab of mcpViewList"
              :key="tab.id"
              class="flex items-center mcp-server-tab-item p-0! min-w-24px!"
              :class="[
                {
                  'is-active': tab.id === activeViewTab,
                },
              ]"
              @click.stop="handlePreviewTabChange(tab)"
            >
              <AgIcon
                :name="tab.name"
                size="16"
                class="doc-wecom icon-ag-qw"
              />
            </div>
          </div>
        </template>
      </McpServerToolbar>
      <BkLoading
        :loading="isLoading"
        :z-index="99"
        color="#f5f7fb"
      >
        <template v-if="isTableView">
          <ServerCardTable
            ref="serverCardTableRef"
            v-model:search-value="searchValue"
            v-model:filter-data="filterData"
            v-model:search-data="searchData"
            v-model:mcp-selections="selections"
            :filter-condition="mcpFilterOptions"
            @view="handleView"
            @delete="handleDelete"
            @edit="handleEdit"
            @enable="handleEnable"
            @suspend="handleSuspend"
            @copy-config="handleCopyConfig"
            @clear-filter="handleClearFilter"
            @selection-change="handleSelectionChange"
            @updated="handleServerUpdated"
          />
        </template>
        <div
          v-else
          ref="mcpListRef"
          class="mcp-server-list"
        >
          <template v-if="['searchEmpty', 'error'].includes(cardEmptyType ?? '') && mcpList.length < 1 && !isLoading">
            <AgTableEmpty
              background="#f5f7fa"
              :empty-type="cardEmptyType"
              @clear-filter="handleClearFilter"
              @refresh="handleRefresh"
            />
          </template>
          <template v-else>
            <McpServerCard
              v-for="server of mcpList"
              :key="server.id"
              :server="server"
              :oauth2-tooltip="t('OAuth2 公开客户端已开启')"
              @delete="handleDelete"
              @edit="handleEdit"
              @enable="handleEnable"
              @suspend="handleSuspend"
              @copy-config="handleCopyConfig"
              @selection-change="handleSelectionChange"
              @checked="(isChecked) => handleChecked(isChecked, server)"
              @click.stop="() => handleView(server.id)"
            >
              <template #mcpStatus>
                <div
                  class="card-header-status"
                  :class="[
                    {
                      'bg-#65c389': Boolean(server?.status),
                      'bg-#c4c6cc': !server?.status ,
                    },
                  ]"
                >
                  {{ Boolean(server.status) ? t('已启用') : t('已停用') }}
                </div>
              </template>
              <template
                v-if="hasAppPermissionRisk(server)"
                #externalTag
              >
                <div
                  v-bk-tooltips="renderRiskToolToolTip(server)"
                  class="external-oauth-tag bg-#ffebeb"
                >
                  <AgIcon
                    name="zhiming"
                    size="14"
                    color="#ea3636"
                  />
                </div>
              </template>
            </McpServerCard>
            <div
              class="flex items-center justify-center add-server-card"
              @click.stop="handleAddServerClick"
            >
              <AgIcon
                name="add-small"
                size="40"
              />
            </div>
          </template>
        </div>
      </BkLoading>
      <CreateSlider
        ref="createSliderRef"
        :server-id="editingServerId"
        :category-list="mcpFilterOptions.categories"
        @updated="handleServerUpdated"
      />
      <!-- 复制 MCP 配置 -->
      <McpAccessConfigDialog
        v-model:is-show="isShowConfig"
        :loading="copyConfigLoading"
        :list="mcpConfigList"
      />
    </div>
    <div
      v-intersection-observer="onIntersectionObserver"
      class="h-40px"
    />
  </div>
</template>

<script lang="tsx" setup>
import { debounce } from 'lodash-es';
import { Message } from 'bkui-vue';
import { Plus } from 'bkui-vue/lib/icon';
import { vIntersectionObserver } from '@vueuse/components';
import type { ISearchItem } from 'bkui-vue/lib/search-select/utils';
import {
  deleteServer,
  getMcpServerBatchConfigs,
  getMcpServerFilterOptions,
  getServers,
  patchServerStatus,
} from '@/services/source/gateway/mcp-server/server';
import type { IMCPFilterParams, IMCPServerCategory, IMCPServerWithUIState } from '@/types/mcp-server';
import type {
  IGatewaysMcpServersListQuery,
  IMCPServerFilterOptionsOutput,
} from '@/services/types/gateway/mcp-server/server';
import type { ISearchSelect } from '@/types/common.ts';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useMcpBatchCopyConfig } from '@/hooks/use-mcp-batch-copy-config';
import { useMcpAuthRisk } from './hooks/use-mcp-auth-risk';
import { popInfoBox } from '@/utils/pop-info-box';
import { filterSimpleEmpty } from '@/utils/filter-empty-values';
import CreateSlider from '@/views/mcp-server/components/CreateSlider.vue';
import ServerCardTable from '@/views/mcp-server/components/ServerCardTable.vue';
import McpServerToolbar from '@/components/mcp/mcp-server-toolbar/Index.vue';
import McpServerCard from '@/components/mcp/mcp-server-card/Index.vue';
import McpAccessConfigDialog from '@/components/mcp/mcp-access-config-dialog/Index.vue';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';

interface IProps { gatewayId?: number }

const { gatewayId = 0 } = defineProps<IProps>();

const { t } = useI18n();
const router = useRouter();
const featureFlagStore = useFeatureFlag();
const { hasAppPermissionRisk, getAppPermissionRiskTips } = useMcpAuthRisk();

const createSliderRef = useTemplateRef<InstanceType<typeof CreateSlider>>('createSliderRef');
const serverCardTableRef = useTemplateRef<InstanceType<typeof ServerCardTable>>('serverCardTableRef');
const mcpListRef = useTemplateRef<HTMLDivElement>('mcpListRef');
const mcpList = ref<IMCPServerWithUIState[]>([]);
const editingServerId = ref();
const activeStatusTab = ref('all');
const activeViewTab = ref('card');
const cardEmptyType = ref<'empty' | 'searchEmpty' | 'error' | undefined>(undefined);
const isLoading = ref(true);
// 触底加载更多中（不显示全屏 loading，避免滚动闪屏）
const isLoadMore = ref(false);
const isShowConfig = ref(false);
const pagination = ref({
  current: 1,
  limit: 0,
  count: 0,
  hasNoMore: false,
});
const filterData = ref<IMCPFilterParams>({
  order_by: '-updated_time',
});
const mcpFilterOptions = ref<IMCPServerFilterOptionsOutput>({
  stages: [],
  labels: [],
  categories: [],
});
const searchValue = ref([]);
// 批量复制内容
const selections = ref<Map<number, IMCPServerWithUIState>>(new Map());

// 批量复制配置hooks
const {
  copyConfigLoading,
  mcpConfigList,
  fetchMcpBatchCopyConfigList,
} = useMcpBatchCopyConfig({
  fetchApi: getMcpServerBatchConfigs,
  gatewayId,
});

const searchData = computed<ISearchItem[]>(() => [
  {
    name: t('模糊搜索'),
    id: 'keyword',
    placeholder: t('请输入MCP 名称，展示名，描述'),
    children: [],
  },
  {
    name: t('环境'),
    id: 'stage_id',
    placeholder: t('请选择环境'),
    children: (mcpFilterOptions.value.stages ?? []).map(stage => ({
      name: stage.name,
      id: String(stage.id),
    })),
    multiple: false,
  },
  {
    name: t('分类'),
    id: 'categories',
    placeholder: t('请选择分类'),
    children: (mcpFilterOptions.value.categories ?? []).map((cg: IMCPServerCategory) => {
      return {
        name: cg.display_name,
        id: cg.name,
      };
    }),
    multiple: true,
  },
  {
    name: t('标签'),
    id: 'label',
    placeholder: t('请选择标签'),
    children: (mcpFilterOptions.value.labels ?? []).map((label: string) => {
      return {
        name: label,
        id: label,
      };
    }),
    multiple: false,
  },
]);
const mcpStatusList = shallowRef([
  {
    name: t('全部'),
    id: 'all',
  },
  {
    name: t('已启用'),
    id: '1',
  },
  {
    name: t('已停用'),
    id: '0',
  },
]);
const mcpViewList = shallowRef([
  {
    name: 'cardd',
    id: 'card',
  },
  {
    name: 'shitu-liebiao',
    id: 'table',
  },
]);

const isShowNoticeAlert = computed(() => featureFlagStore.isEnabledNotice);
const isTableView = computed(() => activeViewTab.value.includes('table'));

const renderRiskToolToolTip = (row: IMCPServerWithUIState) => {
  const tips = getAppPermissionRiskTips(row);
  return {
    content: () => (
      <div class="break-all">
        { tips.map(tip => <div>{ tip }</div>) }
      </div>
    ),
    extCls: 'max-w-300px',
    allowHtml: true,
  };
};

const getSingleCardHeight = (): number => {
  if (isTableView.value) return 0;
  const firstCard = mcpListRef.value?.querySelector('.ag-mcp-card-wrapper');
  const addCard = mcpListRef.value?.querySelector('.add-server-card');

  // 如果有已渲染的卡片，取卡片最小高度，否则取添加卡片的高度
  if (firstCard) {
    // 卡片默认最小高度189px + 16px间距
    return 238 + 16;
  }
  return (addCard as HTMLElement)?.offsetHeight + 16;
};

const getCardsPerRow = (): number => {
  const wrapperWidth = window.innerWidth;
  if (wrapperWidth >= 1280) return 3; // 大屏：每行3个
  if (wrapperWidth < 1280 && wrapperWidth >= 768) return 2; // 中屏：每行2个
  return 1; // 小屏：每行1个
};

const calculateMaxVisibleCards = (): number => {
  // 表格视图无需计算
  if (isTableView.value) return 0;
  // 通知栏高度40px
  const noticeH = isShowNoticeAlert.value ? 40 : 0;
  // 获取页面可用高度（排除顶部导航/内边距）, 48px=页面内边距(24+24)，152px=顶部预留高度
  const wrapperHeight = window.innerHeight - 48 - 152 - noticeH;

  // 获取单卡片高度和每行卡片数
  const singleCardHeight = getSingleCardHeight();
  const cardsPerRow = getCardsPerRow();

  // 计算可展示行数
  const maxRows = Math.floor(wrapperHeight / singleCardHeight);

  // 计算最大可展示卡片数
  const maxCards = Math.max(maxRows * cardsPerRow, 3);

  // 预留一行空间用于触发加载更多
  return maxCards + cardsPerRow;
};

// 是否存在状态页签或搜索框以外的筛选条件（排序不算筛选条件）
const hasActiveFilter = () => {
  const { status, ...filters } = filterData.value;
  delete filters.order_by;
  const hasStatusFilter = Boolean(status) && !String(status).includes('all');
  return hasStatusFilter || !activeStatusTab.value.includes('all') || Object.keys(filterSimpleEmpty(filters)).length > 0;
};

// 请求版本号：切换筛选、排序、刷新或视图时递增，用于识别并丢弃过期响应
let requestSeq = 0;
// 最近一次发起请求的版本号：与 requestSeq 不一致说明筛选已变化，当时的加载锁随之失效
let loadingRequestSeq = 0;

// 获取MCPServer列表
const fetchMcpServerList = async () => {
  const { hasNoMore, current, limit } = pagination.value;

  // 同一筛选条件下的滚动加载复用加载锁，防止 IntersectionObserver 在加载期间重复触发；
  // 筛选已切换时旧锁不再拦截，新的第一页必须重新发起
  if (hasNoMore || (isLoadMore.value && loadingRequestSeq === requestSeq)) {
    return;
  };

  const seq = ++requestSeq;
  loadingRequestSeq = seq;
  isLoadMore.value = true;

  // 首屏加载显示 loading 遮罩；加载更多时不显示，避免滚动闪屏
  if (current === 1) {
    isLoading.value = true;
  }

  try {
    const params = {
      limit,
      offset: limit * (current - 1),
      ...filterSimpleEmpty(filterData.value),
      status: activeStatusTab.value.includes('all') ? undefined : activeStatusTab.value,
      categories: Array.isArray(filterData.value?.categories)
        ? filterData.value.categories.join()
        : filterData.value?.categories,
    };
    const res = await getServers(gatewayId, params as IGatewaysMcpServersListQuery);
    // 期间已切换条件：旧响应不能改写新筛选的列表、总数与下一页偏移
    if (seq !== requestSeq) return;
    const { results = [], count = 0 } = res ?? {};
    mcpList.value = current === 1 ? results : [...mcpList.value, ...results];
    if (current === 1) {
      cardEmptyType.value = results.length === 0 && hasActiveFilter() ? 'searchEmpty' : undefined;
    }
    pagination.value = {
      ...pagination.value,
      count,
      hasNoMore: mcpList.value.length >= count,
      current: current + 1,
    };
  }
  catch {
    if (seq !== requestSeq) return;
    if (current === 1) {
      cardEmptyType.value = 'error';
    }
  }
  finally {
    // 过期请求不释放加载状态，交给当前版本的新请求收尾
    if (seq === requestSeq) {
      if (current === 1) {
        setTimeout(() => {
          if (seq !== requestSeq) return;
          isLoading.value = false;
          isLoadMore.value = false;
        }, 100);
      }
      else {
        isLoadMore.value = false;
      }
    }
  }
};

// 获取 MCPServer 搜索过滤选项（环境、标签、分类）
const fetchMcpServerFilterOptions = async () => {
  const res = await getMcpServerFilterOptions(gatewayId);
  const categories = res?.categories?.length
    // MCPServer筛选掉官方和精选分类
    ? res.categories.filter(cg => !['Official', 'Featured'].includes(cg.name))
    : [];
  const stages = res?.stages?.length
    ? res.stages.map(stage => ({
      ...stage,
      id: String(stage.id),
    }))
    : [];
  mcpFilterOptions.value = {
    ...res,
    categories,
    stages,
  };
};

const handleStatusTabChange = ({ id }: { id: string }) => {
  if (activeStatusTab.value === id) return;
  activeStatusTab.value = id;
  if (id.includes('all')) {
    delete filterData.value.status;
  }
  else {
    filterData.value.status = id;
  }
  resetPagination();
};

const handleResetPageScroll = () => {
  nextTick(() => {
    // 表格视图不需要页面滚动条
    const mcpEl = document.querySelector('.default-header-view');
    if (mcpEl) {
      if (activeViewTab.value.includes('card')) {
        (mcpEl as HTMLElement).classList.remove('overflow-y-hidden!');
      }
      else {
        (mcpEl as HTMLElement).classList.add('overflow-y-hidden!');
      }
    }
  });
};

const handlePreviewTabChange = ({ id }: { id: string }) => {
  if (activeViewTab.value === id) return;
  const oldViewType = activeViewTab.value;
  activeViewTab.value = id;
  // 仅当视图从卡片→表格 或 表格→卡片 时，才重置分页（避免重复请求）
  if (oldViewType.includes('card') !== id.includes('card')) {
    handleResetPageScroll();
    resetPagination();
  }
};

const handleAddServerClick = () => {
  editingServerId.value = undefined;
  createSliderRef.value?.show();
};

const handleBatchCopy = () => {
  isShowConfig.value = true;
  fetchMcpBatchCopyConfigList({ selections: selections.value });
};

// 卡片模式下发布时间或字母排序
const handleSortChange = (sort: string) => {
  filterData.value.order_by = sort;
  resetPagination();
};

const handleEdit = (id: number) => {
  editingServerId.value = id;
  createSliderRef.value?.show();
};

const handleSuspend = async (id: number) => {
  const server = mcpList.value.find((server: IMCPServerWithUIState) => server.id === id);
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: () => t('确认停用 {n}？', { n: server?.name }),
    subTitle: t('停用后，{n} 下所有工具不可访问，请确认！', { n: server?.name }),
    confirmText: t('确认停用'),
    cancelText: t('取消'),
    onConfirm: async () => {
      await patchServerStatus(gatewayId, id, { status: 0 });
      Message({
        theme: 'success',
        message: t('已停用'),
      });
      resetPagination();
    },
  });
};

const handleEnable = async (id: number) => {
  await patchServerStatus(gatewayId, id, { status: 1 });
  Message({
    theme: 'success',
    message: t('已启用'),
  });
  resetPagination();
};

const handleDelete = async (id: number) => {
  const server = mcpList.value.find((server: IMCPServerWithUIState) => server.id === id);
  if (server) {
    popInfoBox({
      isShow: true,
      type: 'warning',
      title: () => t('确认停用 {n}？', { n: server.name }),
      subTitle: t('停用后，{n} 下所有工具不可访问，请确认！', { n: server.name }),
      confirmText: t('删除'),
      cancelText: t('取消'),
      confirmButtonTheme: 'danger',
      onConfirm: async () => {
        await deleteServer(gatewayId, id);
        Message({
          theme: 'success',
          message: t('删除成功'),
        });
        resetPagination();
      },
    });
  }
};

const handleCopyConfig = async (row: IMCPServerWithUIState) => {
  isShowConfig.value = true;
  await fetchMcpBatchCopyConfigList({ row });
};

const handleChecked = (isChecked: boolean, row: IMCPServerWithUIState) => {
  row.is_checked = isChecked;
  if (isChecked) {
    selections.value.set(row.id, row);
  }
  else {
    selections.value.delete(row.id);
  }
};

const handleSelectionChange = (selection: IMCPServerWithUIState[]) => {
  selections.value.clear();
  selection.forEach(item => selections.value.set(item.id, item));
};

const handleServerUpdated = () => {
  // 如果是新建编辑mcp重置滚动条到顶部
  const mcpEl = document.querySelector('.MCPServer-navigation-content .default-header-view');
  if (mcpEl && (mcpEl as HTMLElement).scrollTop > 0) {
    (mcpEl as HTMLElement).scrollTop = 0;
  }
  resetPagination();
};

const handleView = (id: number) => {
  router.replace({
    name: 'MCPServerDetail',
    params: { serverId: id },
  });
};

const handleResize = debounce(() => {
  const newLimit = calculateMaxVisibleCards();
  if (pagination.value.limit !== newLimit) {
    pagination.value.limit = newLimit || 3;
    resetPagination();
  }
}, 300);

const onIntersectionObserver = ([entry]: IntersectionObserverEntry[]) => {
  // 表格视图时，禁用滚动加载；请求进行中时跳过，防止重复请求
  if (isTableView.value || isLoadMore.value) return;

  if (entry?.isIntersecting) {
    fetchMcpServerList();
  }
};

const resetPagination = () => {
  // 作废在途请求：旧响应不得再改写新筛选的列表、总数、加载状态与下一页偏移
  requestSeq += 1;
  isLoadMore.value = false;
  if (activeStatusTab.value.includes('all')) {
    delete filterData.value.status;
  }
  selections.value.clear();
  // 如果是表格视图, 且不是首次加载
  if (isTableView.value) {
    // 卡片请求已作废，避免残留的全屏 loading 遮挡表格
    isLoading.value = false;
    nextTick(() => {
      serverCardTableRef.value?.getList();
    });
    return;
  }

  // 保留上一次的limit
  const lastLimit = pagination.value.current > 1
    ? pagination.value.limit * (pagination.value.current - 1)
    : calculateMaxVisibleCards();
  pagination.value = Object.assign(pagination.value, {
    limit: lastLimit,
    current: 1,
    count: 0,
    hasNoMore: false,
  });
  fetchMcpServerList();
};

const handleSearch = () => {
  const params: IMCPFilterParams = { order_by: filterData.value.order_by || '-updated_time' };
  searchValue.value.forEach((option: ISearchSelect) => {
    if (option.values) {
      params[option.id] = !['categories'].includes(option.id as unknown as string)
        ? option.values?.[0]?.id
        : option.values.map((item: {
          name: string
          id: number | string
        }) => item.id);
    }
  });
  // 表格视图直接从 filterData 取状态参数，这里保持状态页签与筛选条件同步
  if (!activeStatusTab.value.includes('all')) {
    params.status = activeStatusTab.value;
  }
  filterData.value = params;
  cardEmptyType.value = undefined;
  resetPagination();
};

const handleClearFilter = () => {
  // 清除筛选条件时状态页签一并回到「全部」
  activeStatusTab.value = 'all';
  filterData.value = {
    order_by: '-updated_time',
  };
  const hasSearchValue = searchValue.value.length > 0;
  if (hasSearchValue) {
    // 赋值会触发 searchValue 的 watch -> handleSearch 完成重置与拉取
    searchValue.value = [];
  }
  cardEmptyType.value = undefined;
  // 搜索框原本为空时不会触发 watch，需要主动重新拉取
  if (!hasSearchValue) {
    resetPagination();
  }
};

const handleRefresh = () => {
  resetPagination();
};

watch(
  () => searchValue.value,
  () => {
    handleSearch();
  },
);

onMounted(() => {
  pagination.value.limit = calculateMaxVisibleCards();
  window.addEventListener('resize', handleResize);
  fetchMcpServerFilterOptions();
});

onUnmounted(() => {
  activeViewTab.value = 'card';
  handleResetPageScroll();
  window.removeEventListener('resize', handleResize);
  handleResize?.cancel();
});
</script>

<style lang="scss" scoped>
.page-wrapper {
  box-sizing: border-box;
  padding: 24px;

  :deep(.ag-dot) {
    display: inline-block;
    min-width: 8px;
    height: 8px;
    border-style: solid;
    border-width: 1px;
    border-radius: var(--ag-radius-full);
  }

  .mcp-server-list {
    box-sizing: border-box;
    display: flex;
    flex-wrap: wrap;
    gap: 16px;

    .add-server-card {
      box-sizing: border-box;
      min-height: 280px;
      color: var(--ag-color-primary);
      cursor: pointer;
      background-color: var(--ag-color-primary-lighter);
      border: 1px dashed #699df4;
      border-radius: var(--ag-radius-sm);
    }

    :deep(.ag-mcp-card-wrapper) {
      .mcp-footer-content {
        right: 24px;
        left: 24px;
      }
    }
  }
}

@media (max-width: 767px) {
  .add-server-card,
  :deep(.ag-mcp-card-wrapper) {
    width: 100%;
  }
}

@media (min-width: 1280px) {
  .add-server-card,
  :deep(.ag-mcp-card-wrapper) {
    width: calc(33.3333% - 10.6667px);
  }
}

@media (max-width: 1320px) {
  :deep(.mcp-card-title) {
    min-width: 30px;
  }
}
</style>
