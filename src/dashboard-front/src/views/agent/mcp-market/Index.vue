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
        v-model:publish-time="filterData.order_by"
        :selections="selections"
        :tabs="MCP_MARKET_SOURCE_TAB_LIST"
        :active-tab="activeStatusTab"
        @batch-copy="handleBatchCopy"
        @tab-change="handleTopTabChange"
      >
        <template #customSearch>
          <BkInput
            v-model="filterData.keyword"
            :placeholder="t('搜索 MCP 名称、展示名、描述')"
            clearable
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
import {
  getMarketplaceBatchConfigs,
  getMcpMarketplace,
  getMcpMarketplaceCategories,
} from '@/services/source/mcp-marketplace';
import { MCP_MARKET_SOURCE_TAB_LIST } from '@/constants';
import type { ITableEmptyType } from '@/types/common';
import type { IMCPMarketCategory, IMarketplaceItemWithUIState } from '@/types/mcp-marketplace';
import type { IMCPMarketplaceCategoriesGetQuery, IMCPMarketplaceServersGetQuery } from '@/services/types/mcp-marketplace';
import type { ICountAndResults } from '@/services/types/utils.ts';
import { useMcpBatchCopyConfig } from '@/hooks/use-mcp-batch-copy-config';
import { filterSimpleEmpty } from '@/utils/filter-empty-values';
import mcpBannerZh from '@/images/agent/mcp-banner-zh.webp';
import mcpBannerEn from '@/images/agent/mcp-banner-en.webp';
import McpServerCard from '@/components/mcp/mcp-server-card/Index.vue';
import McpServerToolbar from '@/components/mcp/mcp-server-toolbar/Index.vue';
import McpAccessConfigDialog from '@/components/mcp/mcp-access-config-dialog/Index.vue';
import AgentMarketHome from '@/views/agent/components/AgentMarketHome.vue';

const { t, locale } = useI18n();
const router = useRouter();

// 批量复制配置
const {
  copyConfigLoading,
  mcpConfigList,
  fetchMcpBatchCopyConfigList,
} = useMcpBatchCopyConfig({
  fetchApi: getMarketplaceBatchConfigs,
});

const isBannerVisible = ref(true);
const categoryKeyword = ref('');
const activeStatusTab = ref('all');
const activeCategoryName = ref('all');
const isSwitchingCategory = ref(false);
const isShowConfig = ref(false);
const filterData = ref({
  order_by: '-updated_time',
  keyword: '',
});
const categoriesList = ref<IMCPMarketCategory[]>([]);
const totalCount = ref(0);
// 批量复制内容
const selections = ref<Map<number, IMarketplaceItemWithUIState>>(new Map());

const bannerImg = computed(() => (locale.value === 'zh-cn' ? mcpBannerZh : mcpBannerEn));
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
  filterData.value.keyword.trim() || activeCategoryName.value !== 'all' || activeStatusTab.value !== 'all'
    ? 'search-empty'
    : 'empty'
));
// 筛选签名：任一筛选变化即由公共组件防抖重载，页面无需各自 watch
const filterKey = computed(() => [
  activeCategoryName.value,
  activeStatusTab.value,
  filterData.value.keyword,
  filterData.value.order_by,
].join('|'));

// 获取筛选条件
const getFilterParams = computed<IMCPMarketplaceCategoriesGetQuery>(() => {
  const categorySegments = [
    activeCategoryName.value === 'all' ? undefined : activeCategoryName.value,
    activeStatusTab.value === 'all' ? undefined : activeStatusTab.value,
  ].filter(Boolean);
  const categoryParam = categorySegments.length > 0 ? categorySegments.join(',') : undefined;
  const cleaned = filterSimpleEmpty(filterData.value);
  return {
    ...cleaned,
    order_by: cleaned.order_by as IMCPMarketplaceServersGetQuery['order_by'],
    ...(categoryParam ? { categories: categoryParam } : {}),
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

const fetchCategoryList = async () => {
  const extraCategories = ['Official', 'Featured'] as const;
  const params = { ...getFilterParams.value };
  if ((extraCategories as readonly string[]).includes(activeStatusTab.value)) {
    params.categories = activeStatusTab.value;
  }
  else {
    delete params.categories;
  }
  const res = await getMcpMarketplaceCategories(params);
  categoriesList.value = (res ?? []).filter(cg => !['Official', 'Featured'].includes(cg.name));
};

const handleCategoryChange = (value: string) => {
  if (value === activeCategoryName.value) return;
  isSwitchingCategory.value = true;
  activeCategoryName.value = value;
  // 切换分类会更换列表内容，清空已勾选的 MCP Server；
  // 列表重载由 filterKey 变化驱动，这里只刷新分类计数
  selections.value.clear();
  fetchCategoryList().finally(() => {
    isSwitchingCategory.value = false;
  });
};

const handleTopTabChange = (value: string) => {
  if (value === activeStatusTab.value) return;
  activeStatusTab.value = value;
  fetchCategoryList();
};

const handleView = (id: number) => {
  router.push({
    name: 'McpMarketDetails',
    params: { id },
  });
};

const handleClearFilter = () => {
  filterData.value = {
    order_by: '-updated_time',
    keyword: '',
  };
  activeCategoryName.value = 'all';
  activeStatusTab.value = 'all';
  selections.value.clear();
  fetchCategoryList();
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

onMounted(() => {
  fetchCategoryList();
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
