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
  <AgentMarketHome
    v-model:banner-visible="isBannerVisible"
    v-model:category-keyword="categoryKeyword"
    :active-category="activeCategoryName"
    :fetcher="fetcher"
    :categories="categorizeItems"
    :all-count="categoriesCount"
    category-searchable
    :empty-type="cardEmptyType"
    :filter-key="filterKey"
    @update:active-category="handleCategoryChange"
    @clear-filter="handleClearFilter"
  >
    <template #banner>
      <img
        :src="bannerImg"
        alt="banner"
        class="banner"
        width="5248"
        height="640"
        decoding="async"
      >
    </template>

    <template #toolbar>
      <McpServerToolbar
        v-model:publish-time="orderBy"
        :selections="selections"
        :tabs="MCP_MARKET_SOURCE_TAB_LIST"
        :active-tab="activeStatusTab"
        @batch-copy="handleBatchCopy"
        @tab-change="handleTopTabChange"
      >
        <template #customSearch>
          <BkInput
            v-model="keyword"
            :placeholder="t('搜索 MCP 名称、展示名、描述')"
            clearable
          />
        </template>
        <template #customFilter>
          <McpStageFilter
            v-model="activeStageName"
            :stages="stagesList"
            @change="handleStageChange"
          />
        </template>
      </McpServerToolbar>
    </template>

    <template #card="{ item }">
      <McpServerCard
        :server="item"
        :show-actions="false"
        :show-public="false"
        :oauth2-tooltip="t('已开启 OAuth2 公开客户端模式，用户通过浏览器授权即可使用')"
        @checked="(isChecked: boolean) => handleChecked(isChecked, item)"
        @click.stop="() => handleView(item.id)"
      >
        <template #externalTag>
          <BkTag
            v-if="item?.is_official"
            theme="success"
            class="h-18px"
          >
            {{ t('官方') }}
          </BkTag>
        </template>
        <template
          v-if="item?.is_featured"
          #mcpStatus
        >
          <div class="bg-#f8b64f featured card-header-status">
            {{ t('精选') }}
          </div>
        </template>
        <template #mcpCopyConfig>
          <BkButton
            text
            class="mr-16px color-#979ba5! copy-config-btn"
            @click.stop="handleCopyConfig(item)"
          >
            <AgIcon
              name="copy"
              class="mr-4px"
              size="16"
            />
            {{ t('复制配置') }}
          </BkButton>
        </template>
      </McpServerCard>
    </template>
  </AgentMarketHome>

  <!-- 复制 MCP 配置 -->
  <McpAccessConfigDialog
    v-model:is-show="isShowConfig"
    :loading="copyConfigLoading"
    :list="mcpConfigList"
  />
</template>

<script lang="ts" setup>
import { debounce } from 'lodash-es';
import { Message } from 'bkui-vue';
import { useStorage } from '@vueuse/core';
import {
  getMarketplaceBatchConfigs,
  getMcpMarketplace,
  getMcpMarketplaceCategories,
  getMcpMarketplaceStages,
} from '@/services/source/mcp-marketplace';
import { MCP_MARKET_ALL_STAGE, MCP_MARKET_SOURCE_TAB_LIST } from '@/constants';
import type { ITableEmptyType } from '@/types/common';
import type { IMCPMarketCategory, IMarketplaceItemWithUIState } from '@/types/mcp-marketplace';
import type {
  IMCPMarketplaceCategoriesGetQuery,
  IMCPMarketplaceServersGetQuery,
  IMCPMarketplaceStagesGetQuery,
  IMCPServerStageOutput,
} from '@/services/types/mcp-marketplace';
import type { ICountAndResults } from '@/services/types/utils.ts';
import { useMcpBatchCopyConfig } from '@/hooks/use-mcp-batch-copy-config';
import { filterSimpleEmpty } from '@/utils/filter-empty-values';
import mcpBannerZh from '@/images/agent/mcp-banner-zh.webp';
import mcpBannerEn from '@/images/agent/mcp-banner-en.webp';
import McpServerCard from '@/components/mcp/mcp-server-card/Index.vue';
import McpServerToolbar from '@/components/mcp/mcp-server-toolbar/Index.vue';
import McpAccessConfigDialog from '@/components/mcp/mcp-access-config-dialog/Index.vue';
import AgentMarketHome from '@/views/agent/components/AgentMarketHome.vue';
import McpStageFilter from '@/views/agent/mcp-market/components/StageFilter.vue';
import { useMarketQueryFilter } from '../hooks/use-market-query-filter';

const MARKET_SORT_VALUES = ['-updated_time', 'name'] as const;

const { t, locale } = useI18n();
const router = useRouter();
const route = useRoute();

// 批量复制配置
const {
  copyConfigLoading,
  mcpConfigList,
  fetchMcpBatchCopyConfigList,
} = useMcpBatchCopyConfig({
  fetchApi: getMarketplaceBatchConfigs,
});

// 关闭状态本地缓存，刷新或从详情返回后不再重新出现
const isBannerVisible = useStorage('agent-mcp-market-banner-visible', true);

const categoryKeyword = ref('');
const activeStatusTab = ref('all');
const activeCategoryName = ref('all');
const activeStageName = ref<string>(MCP_MARKET_ALL_STAGE);
const isSwitchingCategory = ref(false);
const isShowConfig = ref(false);
const keyword = ref('');
const orderBy = ref('-updated_time');
const categoriesList = ref<IMCPMarketCategory[]>([]);
const stagesList = ref<IMCPServerStageOutput[]>([]);
const totalCount = ref(0);
// 批量复制内容
const selections = ref<Map<number, IMarketplaceItemWithUIState>>(new Map());

const bannerImg = computed(() => (locale.value === 'zh-cn' ? mcpBannerZh : mcpBannerEn));

// 筛选条件同步到 URL：从详情返回或刷新页面后恢复关键词、分类、来源 tab、排序与环境筛选
const { flushQuery } = useMarketQueryFilter({
  keyword: {
    value: keyword,
    debounce: true,
  },
  category: { value: activeCategoryName },
  source: {
    value: activeStatusTab,
    allowed: MCP_MARKET_SOURCE_TAB_LIST.map(item => item.id),
  },
  sort: {
    value: orderBy,
    allowed: MARKET_SORT_VALUES,
  },
  stage: { value: activeStageName },
});

const categoriesCount = computed(() => {
  if (activeCategoryName.value.includes('all')) {
    // 正在切换分类时返回加载占位，避免显示旧值
    if (isSwitchingCategory.value) {
      return '...';
    }
    return totalCount.value ?? 0;
  }
  return categoriesList.value?.reduce((sum: number, current: IMCPMarketCategory) => (
    sum + (current.mcp_server_count ?? 0)
  ), 0) ?? 0;
});
const categorizeItems = computed(() => categoriesList.value.map(category => ({
  id: category.name,
  label: category.display_name ?? category.name,
  count: category.mcp_server_count ?? 0,
  isOverflow: category.isOverflow,
})));
const cardEmptyType = computed<ITableEmptyType>(() => (
  keyword.value.trim()
  || activeCategoryName.value !== 'all'
  || activeStatusTab.value !== 'all'
  || activeStageName.value !== MCP_MARKET_ALL_STAGE
    ? 'search-empty'
    : 'empty'
));
// 筛选签名：任一筛选变化即由公共组件防抖重载，页面无需各自 watch
const filterKey = computed(() => [
  activeCategoryName.value,
  activeStatusTab.value,
  activeStageName.value,
  keyword.value,
  orderBy.value,
].join('|'));

// 分类与来源 tab 组合成 categories 参数：分类统计与环境列表共用同一份拼接逻辑
const categoriesParam = computed(() => {
  const segments = [
    activeCategoryName.value === 'all' ? undefined : activeCategoryName.value,
    activeStatusTab.value === 'all' ? undefined : activeStatusTab.value,
  ].filter(Boolean);
  return segments.length > 0 ? segments.join(',') : undefined;
});

// 获取筛选条件
const getFilterParams = computed<IMCPMarketplaceCategoriesGetQuery>(() => {
  const cleaned = filterSimpleEmpty({
    order_by: orderBy.value,
    keyword: keyword.value,
  });
  return {
    ...cleaned,
    order_by: cleaned.order_by as IMCPMarketplaceServersGetQuery['order_by'],
    ...(categoriesParam.value ? { categories: categoriesParam.value } : {}),
    ...(activeStageName.value !== MCP_MARKET_ALL_STAGE ? { stage_names: activeStageName.value } : {}),
  };
});

// 公共市场首页的数据源：直接映射到 MCP 市场接口
const fetcher = async (
  {
    offset,
    limit,
  }: {
    offset: number
    limit: number
  },
): Promise<ICountAndResults<IMarketplaceItemWithUIState>> => {
  const res = await getMcpMarketplace({
    limit,
    offset,
    ...getFilterParams.value,
  });
  const { results = [], count = 0 } = res ?? {};
  const list = results as unknown as IMarketplaceItemWithUIState[];
  totalCount.value = count;
  // 切换分类 + 官方/精选筛选时，用结果数刷新该分类计数
  if (activeCategoryName.value && !activeStatusTab.value.includes('all')) {
    const curCate = categoriesList.value.find(cat => cat.name === activeCategoryName.value);
    if (curCate) {
      curCate.mcp_server_count = count;
    }
  }
  // 分页重载后回填勾选态，避免 selections 与列表 is_checked 不一致
  list.forEach((item) => {
    item.is_checked = selections.value.has(item.id);
  });
  return {
    results: list,
    count,
  };
};

let categoryRequestSeq = 0;
const fetchCategoryList = () => {
  const seq = ++categoryRequestSeq;
  const extraCategories = ['Official', 'Featured'] as const;
  const params = { ...getFilterParams.value };
  if ((extraCategories as readonly string[]).includes(activeStatusTab.value)) {
    params.categories = activeStatusTab.value;
  }
  else {
    delete params.categories;
  }
  const promise = getMcpMarketplaceCategories(params).then((res) => {
    if (seq === categoryRequestSeq) {
      categoriesList.value = (res ?? []).filter(cg => !['Official', 'Featured'].includes(cg.name));
    }
  });
  return {
    seq,
    promise,
  };
};

// 首次拿到环境列表后校验 URL 带入的环境是否仍然存在，避免分享链接或已下线环境展示空列表
let hasValidatedInitialStage = false;
let stageRequestSeq = 0;
const fetchStageList = async () => {
  const seq = ++stageRequestSeq;
  const params: IMCPMarketplaceStagesGetQuery = {
    ...filterSimpleEmpty({ keyword: keyword.value }),
    ...(categoriesParam.value ? { categories: categoriesParam.value } : {}),
  };
  try {
    const res = await getMcpMarketplaceStages(params);
    if (seq !== stageRequestSeq) return;
    stagesList.value = res ?? [];
    if (!hasValidatedInitialStage) {
      hasValidatedInitialStage = true;
      const stageExists = stagesList.value.some(stage => stage.name === activeStageName.value);
      if (activeStageName.value !== MCP_MARKET_ALL_STAGE && !stageExists) {
        activeStageName.value = MCP_MARKET_ALL_STAGE;
        clearSelections();
        void fetchCategoryList().promise;
        Message({
          theme: 'warning',
          message: t('当前筛选环境不存在，已切换为全部环境'),
        });
      }
    }
  }
  catch {
    // 环境列表仅用于筛选下拉，请求失败时保留已有选项
  }
};

const reloadStageList = debounce(fetchStageList, 300);

// 环境计数跟随关键词、分类与来源 tab 变化，环境自身筛选不影响下拉计数
watch(
  () => [
    activeCategoryName.value,
    activeStatusTab.value,
    keyword.value,
  ].join('|'),
  reloadStageList,
);

const handleCategoryChange = async (value: string) => {
  if (value === activeCategoryName.value) return;
  isSwitchingCategory.value = true;
  activeCategoryName.value = value;
  // 切换分类会更换列表内容，清空已勾选的 MCP Server；
  // 列表重载由 filterKey 变化驱动，这里只刷新分类计数
  clearSelections();
  const { seq, promise } = fetchCategoryList();
  try {
    await promise;
  }
  finally {
    // 仅最新一次分类请求负责复位占位，旧请求被序号作废后不能提前关闭 loading
    if (seq === categoryRequestSeq) {
      isSwitchingCategory.value = false;
    }
  }
};

const handleTopTabChange = (value: string) => {
  if (value === activeStatusTab.value) return;
  activeStatusTab.value = value;
  void fetchCategoryList().promise;
};

const handleStageChange = () => {
  // 切换环境会更换列表内容，清空已勾选的 MCP Server；分类计数按新环境重新统计
  clearSelections();
  void fetchCategoryList().promise;
};

const handleView = async (id: number) => {
  // 先把待写入的筛选条件落到 URL，否则关键词还在防抖窗口内点进详情，返回后就恢复不出来
  await flushQuery();
  router.push({
    name: 'McpMarketDetails',
    params: { id },
    query: route.query,
  });
};

const handleClearFilter = () => {
  keyword.value = '';
  orderBy.value = '-updated_time';
  activeCategoryName.value = 'all';
  activeStatusTab.value = 'all';
  activeStageName.value = MCP_MARKET_ALL_STAGE;
  clearSelections();
  // 环境由全部切回全部环境时不再派发 change，这里统一刷新一次分类计数
  void fetchCategoryList().promise;
};

const handleChecked = (isChecked: boolean, row: IMarketplaceItemWithUIState) => {
  row.is_checked = isChecked;
  if (isChecked) {
    selections.value.set(row.id, row);
  }
  else {
    selections.value.delete(row.id);
  }
};

const handleCopyConfig = (row: IMarketplaceItemWithUIState) => {
  isShowConfig.value = true;
  fetchMcpBatchCopyConfigList({ row });
};

const handleBatchCopy = () => {
  isShowConfig.value = true;
  fetchMcpBatchCopyConfigList({ selections: selections.value });
};

// 清空勾选时同步复位已渲染卡片的选中态，避免只清空 Map 导致高亮残留
const clearSelections = () => {
  selections.value.forEach((item) => {
    item.is_checked = false;
  });
  selections.value.clear();
};

onMounted(() => {
  void fetchCategoryList().promise;
  fetchStageList();
});

onUnmounted(() => {
  reloadStageList.cancel();
});
</script>

<style lang="scss" scoped>
.banner {
  display: block;
  width: 100%;
  height: auto;
}

.agent-market-home {
  :deep(.ag-mcp-card-wrapper) {
    .copy-config-btn {
      color: var(--ag-text-muted) !important;
    }

    &:hover {
      .copy-config-btn {
        color: var(--ag-color-primary-hover) !important;
      }
    }
  }
}
</style>
