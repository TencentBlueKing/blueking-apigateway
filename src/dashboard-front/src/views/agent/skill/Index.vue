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
  <AgentMarketHome
    v-model:banner-visible="bannerVisible"
    v-model:active-category="activeTag"
    v-model:category-keyword="tagKeyword"
    :fetcher="fetcher"
    item-key="skill_id"
    :categories="visibleCategories"
    :all-count="allCategoryCount"
    category-searchable
    :empty-type="cardEmptyType"
    :empty-description="emptyDescription"
    :filter-key="filterKey"
    @clear-filter="clearFilter"
  >
    <template #banner>
      <div class="skill-banner">
        <div class="banner-text">
          <div class="banner-text-header">
            {{ t('让网关接口，成为 Agent 可用的') }} <em>Skill</em>
          </div>
          <div class="text-13px lh-17px color-#000000 mt-8px">
            {{ t('平台和网关把接口按业务场景编排为标准 Agent Skill，可在市场浏览，也可通过 bk-cli 获取最新版本') }}
          </div>
        </div>
      </div>
    </template>

    <template #toolbar>
      <McpServerToolbar
        v-model:publish-time="sort"
        :show-batch-copy="false"
        :sort-options="sortOptions"
        :tabs="sources"
        :active-tab="source"
        @tab-change="handleSourceChange"
      >
        <template #customSearch>
          <BkInput
            v-model="keyword"
            type="search"
            clearable
            :placeholder="t('搜索 Skill 名称、描述、标签、关联网关')"
          />
        </template>
      </McpServerToolbar>
    </template>

    <template #card="{ item }">
      <McpServerCard
        :server="skillToServerCard(withDownloadCount(item), locale)"
        :show-actions="false"
        :show-public="false"
        :show-checkbox="false"
        @click.stop="handleView(item)"
      >
        <template #externalTag>
          <BkTag
            :theme="item.type === 'gateway' ? 'info' : 'success'"
            class="h-18px flex-shrink-0"
          >
            {{ item.type === 'gateway' ? t('网关') : t('平台内置') }}
          </BkTag>
        </template>
        <template
          v-if="item.is_featured"
          #mcpStatus
        >
          <div class="bg-#f8b64f featured card-header-status">
            {{ t('精选') }}
          </div>
        </template>
        <template #name>
          <span class="color-#979ba5">ID:<span class="ml-8px">{{ item.skill_id }}</span></span>
        </template>
        <template #cardExtra>
          <div
            v-if="matchedGateway(item)"
            class="truncate mt-8px text-12px color-#979ba5"
          >
            {{ t('命中关联网关：') }}
            <span class="color-#3a84ff font-700">{{ matchedGateway(item) }}</span>
          </div>
        </template>
        <template #footerMeta>
          <BkPopover
            theme="light"
            placement="top"
            :disabled="!item.related_gateways?.length"
          >
            <span
              class="meta-item mr-16px"
              @click.stop
            >
              <i class="apigateway-icon icon-ag-apiwangguan text-14px" />
              <span>{{ item.related_gateways?.length || 0 }}</span>
            </span>
            <template #content>
              <div class="color-#979ba5 text-12px">
                <div class="mb-8px">
                  {{ t('关联网关') }}
                </div>
                <div
                  v-for="gateway of item.related_gateways"
                  :key="gateway.name"
                  class="flex items-center gap-8px"
                >
                  <span class="color-#4d4f56">{{ getGatewayDisplayName(gateway) }}</span>
                  <span v-if="hasDistinctDisplayName(gateway)">
                    ({{ gateway.name }})
                  </span>
                </div>
              </div>
            </template>
          </BkPopover>
          <span
            v-bk-tooltips="{ content: t('下载数') }"
            class="meta-item mr-16px"
          >
            <i class="apigateway-icon icon-ag-download" />
            <span>{{ withDownloadCount(item).download_count }}</span>
          </span>
          <BkButton
            text
            theme="primary"
            class="text-12px"
            @click.stop="handleDownloadSkill(item)"
          >
            {{ t('下载') }}
          </BkButton>
        </template>
      </McpServerCard>
    </template>
  </AgentMarketHome>
</template>

<script lang="ts" setup>
import { Message } from 'bkui-vue';
import { debounce } from 'lodash-es';
import type { ITableEmptyType } from '@/types/common';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type {
  IMarketSkillListItem,
  ISkillCountsOutput,
  MarketSkillOrderBy,
  SkillType,
} from '@/services/types/skill';
import {
  downloadSkill,
  getSkillCounts,
  getSkillList,
  getSkillTags,
} from '@/services/source/skill';
import { SKILL_MARKET_SOURCE_TAB_LIST } from '@/constants';
import { locale } from '@/locales';
import { getRequestErrorMessage } from '@/utils/downloadFile';
import { skillToServerCard } from '@/types/skill';
import { getGatewayDisplayName, hasDistinctDisplayName } from '@/utils/gateway-name';
import McpServerCard from '@/components/mcp/mcp-server-card/Index.vue';
import McpServerToolbar, {
  type IMarketToolbarSortOption,
  type IMarketToolbarTab,
} from '@/components/mcp/mcp-server-toolbar/Index.vue';
import type { ICategorizeItem } from '@/views/agent/components/AgentMarketCategorize.vue';
import AgentMarketHome from '@/views/agent/components/AgentMarketHome.vue';

type SourceFilter = 'all' | SkillType;

interface IFetcherParams {
  offset: number
  limit: number
}

const { t } = useI18n();
const router = useRouter();

const bannerVisible = ref(true);
const tagKeyword = ref('');
const activeTag = ref('all');
const keyword = ref('');
const sort = ref<MarketSkillOrderBy>('-published_time');
const source = ref<SourceFilter>('all');
// 左侧分类：标签接口给的集合与数量作为默认值
const tagCategories = ref<ICategorizeItem[]>([]);
// 带当前选中分类的统计，供顶部 tab 与「选中分类 + 关键词」的数量使用
const counts = ref<ISkillCountsOutput>({
  platform: 0,
  gateway: 0,
});
// counts 对应的分类，切换分类后旧结果不再用于显示
const countsTag = ref('all');
// 按当前类型取数量：全部为 platform + gateway，平台内置取 platform，网关取 gateway
const pickCount = (value: ISkillCountsOutput) => (
  source.value === 'all' ? value.platform + value.gateway : value[source.value] ?? 0
);
// 顶部关键词搜索命中当前选中分类的 Skill 数，仅用于覆盖这一条分类的数量
const activeTagCount = computed(() => (activeTag.value === 'all' ? null : pickCount(counts.value)));
const categorizeItems = computed<ICategorizeItem[]>(() => {
  const currentTag = activeTag.value;
  const currentCount = activeTagCount.value;
  // 搜索只影响当前选中分类的数量，其余分类保持标签接口的默认统计
  if (!keyword.value.trim() || currentTag === 'all' || currentCount === null || countsTag.value !== currentTag) {
    return tagCategories.value;
  }
  return tagCategories.value.map(item => (item.id === currentTag
    ? {
      ...item,
      count: currentCount,
    }
    : item));
});
// 标签面板搜索在本地过滤分类
const visibleCategories = computed<ICategorizeItem[]>(() => {
  const word = tagKeyword.value.trim().toLowerCase();
  if (!word) return categorizeItems.value;
  return categorizeItems.value.filter(item => item.label.toLowerCase().includes(word));
});
// 左侧「全部」= 各分类数量之和，取全量分类而不是标签搜索过滤后的结果：
// 「全部」代表整个分类集合，搜到「全部」本身时仍应显示总数
const allCategoryCount = computed(() => categorizeItems.value.reduce((sum, item) => sum + item.count, 0));
const downloadedIds = ref(new Set<string>());

const sortOptions = computed<IMarketToolbarSortOption[]>(() => [
  {
    label: t('发布时间'),
    value: '-published_time',
  },
  {
    label: t('字母 A-Z'),
    value: 'name',
  },
]);
const sources = computed<IMarketToolbarTab[]>(() => {
  const allCount = counts.value.platform + counts.value.gateway;
  return SKILL_MARKET_SOURCE_TAB_LIST.map(tab => ({
    ...tab,
    count: tab.id === 'all' ? allCount : counts.value[tab.id as keyof ISkillCountsOutput] ?? 0,
  }));
});
const cardEmptyType = computed<ITableEmptyType>(() => (
  keyword.value.trim() || activeTag.value !== 'all' ? 'search-empty' : 'empty'
));
const emptyDescription = computed(() => (
  keyword.value.trim() || activeTag.value !== 'all' ? '' : t('暂无 Skill')
));
const filterKey = computed(() => [
  activeTag.value,
  source.value,
  keyword.value,
  sort.value,
].join('|'));

const matchedGateway = (skill: IMarketSkillListItem) => {
  const word = keyword.value.trim().toLowerCase();
  if (!word) {
    return '';
  }
  const gateway = (skill.related_gateways || [])
    .find(item => `${item.name} ${item.display_name}`.toLowerCase().includes(word));
  return gateway ? getGatewayDisplayName(gateway) : '';
};

const withDownloadCount = (skill: IMarketSkillListItem): IMarketSkillListItem => ({
  ...skill,
  download_count: (skill.download_count || 0) + (downloadedIds.value.has(skill.skill_id) ? 1 : 0),
});

const fetcher = ({ offset, limit }: IFetcherParams): Promise<ICountAndResults<IMarketSkillListItem>> =>
  getSkillList({
    type: source.value === 'all' ? undefined : source.value,
    tag: activeTag.value === 'all' ? undefined : activeTag.value,
    keyword: keyword.value.trim() || undefined,
    order_by: sort.value,
    offset,
    limit,
  });

// 顶部 tab 与「选中分类 + 关键词」的数量共用一次统计：带当前选中分类
let countsSeq = 0;
const loadCounts = async () => {
  const currentTag = activeTag.value;
  const seq = ++countsSeq;
  const result = await getSkillCounts({
    tag: currentTag === 'all' ? undefined : currentTag,
    keyword: keyword.value.trim() || undefined,
  });
  // 已被后续请求取代，丢弃本次结果
  if (seq !== countsSeq) return;
  counts.value = result;
  countsTag.value = currentTag;
};

// 默认分类：标签接口按来源统计，标签面板的搜索由左侧组件在本地过滤
const loadTags = async () => {
  const result = await getSkillTags({
    type: source.value === 'all' ? undefined : source.value,
  });
  tagCategories.value = (result || []).map(tag => ({
    id: tag.name,
    label: tag.name,
    count: tag.skill_count,
  }));
};

const clearFilter = () => {
  keyword.value = '';
  activeTag.value = 'all';
  tagKeyword.value = '';
  source.value = 'all';
};

const handleView = (skill: IMarketSkillListItem) => {
  router.push({
    name: 'SkillMarketDetails',
    params: { skillId: skill.skill_id },
  });
};

const handleDownloadSkill = async (skill: IMarketSkillListItem) => {
  try {
    await downloadSkill(skill.skill_id);
    downloadedIds.value = new Set([...downloadedIds.value, skill.skill_id]);
    Message({
      theme: 'success',
      message: t('已下载 {name}', { name: `${skill.skill_id}-${skill.version}.zip` }),
    });
  }
  catch (error) {
    Message({
      theme: 'error',
      message: await getRequestErrorMessage(error, t('系统错误')),
    });
  }
};

const handleSourceChange = (value: string) => {
  source.value = value as SourceFilter;
};

const reloadSideData = debounce(loadCounts, 300);

// 选中分类、关键词影响 tab 数量与「选中分类 + 关键词」的数量；来源只影响取值口径，由 computed 处理
watch([activeTag, keyword], reloadSideData);

// 默认分类集合只跟来源 tab 有关；标签面板搜索在组件内本地过滤，不重新请求
watch(source, loadTags);

onMounted(() => {
  loadCounts();
  loadTags();
});

onUnmounted(() => {
  reloadSideData.cancel();
});
</script>

<style lang="scss" scoped>
.skill-banner {
  display: flex;
  align-items: center;
  height: 160px;
  padding-left: 51px;
  background: linear-gradient(90deg, #fff 0%, #e1ecff 100%);
  border-radius: 2px;

  .banner-text {

    &-header {
      font-size: 32px;
      font-weight: 600;
      color: #000000;

      em {
        font-style: normal;
        color: #3a84ff;
      }
    }
  }

  .banner-create {
    max-width: 400px;
    padding-right: 48px;
    margin-left: auto;

    &-title {
      font-size: 14px;
      font-weight: 600;
      color: #313238;
    }

    &-command {
      display: flex;
      padding: 6px 8px;
      margin-top: 6px;
      font-size: 12px;
      background: #fff;
      border: 1px solid #dcdee5;
      border-radius: 2px;
      align-items: center;
      gap: 4px;

      code {
        overflow: hidden;
        color: #313238;
        text-overflow: ellipsis;
        white-space: nowrap;
      }
    }

    &-tip {
      margin-top: 4px;
      font-size: 12px;
      color: #63656e;
    }
  }
}

.agent-market-home {

  :deep(.mcp-server-top-bar) {

    .mcp-server-tab .mcp-server-tab-item {

      .seg-count {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        height: 16px;
        min-width: 16px;
        padding: 0 4px;
        margin-left: 4px;
        font-size: 10px;
        line-height: 16px;
        color: #4d4f56;
        background-color: #fff;
        border-radius: 8px;
      }

      &.is-active .seg-count {
        color: #1768ef;
        background-color: #e1ecff;
      }
    }
  }

  :deep(.meta-item) {
    display: flex;
    gap: 4px;
    align-items: center;

    .apigateway-icon {
      font-size: 14px;
    }
  }
}
</style>
