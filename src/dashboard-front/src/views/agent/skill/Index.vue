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
      <img
        :src="bannerImg"
        :alt="t('让网关接口，成为 Agent 可用的 Skill。平台和网关把接口按业务场景编排为标准 Agent Skill，可在市场浏览，也可通过 bk-cli 获取最新版本')"
        class="banner"
        width="5248"
        height="640"
        decoding="async"
      >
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
        :server="skillToServerCard(item, locale)"
        :show-actions="false"
        :show-public="false"
        :show-checkbox="false"
        @click.stop="handleView(item)"
      >
        <template #externalTag>
          <BkTag
            v-if="item.type !== 'gateway'"
            theme="success"
            class="h-18px flex-shrink-0"
          >
            {{ t('平台内置') }}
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
            role="button"
            tabindex="0"
            class="meta-item download-trigger mr-16px"
            @click.stop="handleDownload(item)"
            @keydown.enter.stop.prevent="handleDownload(item)"
            @keydown.space.stop.prevent="handleDownload(item)"
          >
            <i class="apigateway-icon icon-ag-download" />
            <span>{{ item.download_count }}</span>
          </span>
          <BkButton
            text
            theme="primary"
            class="text-12px"
            @click.stop="handleInstall(item)"
          >
            {{ t('安装') }}
          </BkButton>
        </template>
      </McpServerCard>
    </template>
  </AgentMarketHome>
  <SkillInstallDialog ref="installDialogRef" />
</template>

<script lang="ts" setup>
import { Message } from 'bkui-vue';
import { debounce } from 'lodash-es';
import { useStorage } from '@vueuse/core';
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
import { locale, t } from '@/locales';
import { getRequestErrorMessage } from '@/utils/error';
import {
  SKILL_MARKET_SORT_LIST,
  SKILL_MARKET_SOURCE_TAB_LIST,
} from '@/constants';
import { skillToServerCard } from '@/types/skill';
import skillBannerZh from '@/images/agent/skill-banner-zh.webp';
import skillBannerEn from '@/images/agent/skill-banner-en.webp';
import { getGatewayDisplayName, hasDistinctDisplayName } from '@/utils/gateway-name';
import SkillInstallDialog from '@/views/agent/components/SkillInstallDialog.vue';
import McpServerCard from '@/components/mcp/mcp-server-card/Index.vue';
import McpServerToolbar, {
  type IMarketToolbarSortOption,
  type IMarketToolbarTab,
} from '@/components/mcp/mcp-server-toolbar/Index.vue';
import type { ICategorizeItem } from '@/views/agent/components/AgentMarketCategorize.vue';
import AgentMarketHome from '@/views/agent/components/AgentMarketHome.vue';
import { useMarketQueryFilter } from '../hooks/use-market-query-filter';

type SourceFilter = 'all' | SkillType;

interface IFetcherParams {
  offset: number
  limit: number
}

const route = useRoute();
const router = useRouter();
// 关闭状态本地缓存，刷新或从详情返回后不再重新出现
const bannerVisible = useStorage('agent-skill-market-banner-visible', true);

const installDialogRef = useTemplateRef<InstanceType<typeof SkillInstallDialog>>('installDialogRef');

const bannerImg = computed(() => (locale.value === 'zh-cn' ? skillBannerZh : skillBannerEn));
// 左侧分类面板的搜索只在本地过滤分类，不影响列表结果，因此不写入 URL
const tagKeyword = ref('');
const activeTag = ref('all');
const keyword = ref('');
const sort = ref('-published_time');
const source = ref<SourceFilter>('all');
// 筛选条件同步到 URL：列表与详情是两条独立路由，从详情返回时列表页会重新挂载，
// 只有把条件写进 URL 才能在返回后恢复搜索词、分类、来源 tab 与排序；
// 关键词走防抖，来源/排序/分类立即写入，减少「改完立刻点进详情」时丢失状态的窗口
const { flushQuery } = useMarketQueryFilter({
  keyword: {
    value: keyword,
    debounce: true,
  },
  tag: { value: activeTag },
  source: {
    value: source,
    allowed: SKILL_MARKET_SOURCE_TAB_LIST.map(item => item.id),
  },
  sort: {
    value: sort,
    allowed: SKILL_MARKET_SORT_LIST.map(item => item.id),
  },
});
// 左侧分类：标签接口给的集合与数量作为默认值
const tagCategories = ref<ICategorizeItem[]>([]);
// 带当前选中分类的统计，供顶部 tab 与「选中分类 + 关键词」的数量使用
const counts = ref<ISkillCountsOutput>({
  platform: 0,
  gateway: 0,
});
// counts 对应的分类，切换分类后旧结果不再用于显示
const countsTag = ref('all');
// 不按标签过滤的 Skill 数，用于左侧「全部」；标签的 skill_count 求和会重复统计多标签 Skill
const allTagsCounts = ref<ISkillCountsOutput>({
  platform: 0,
  gateway: 0,
});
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
// 左侧「全部」= 当前关键词/来源下去重后的 Skill 数，与标签搜索和选中分类无关
const allCategoryCount = computed(() => pickCount(allTagsCounts.value));

const sortOptions = computed<IMarketToolbarSortOption[]>(() => SKILL_MARKET_SORT_LIST.map(item => ({
  label: item.label,
  value: item.id,
})));
// 排序值来自固定选项与已校验的 URL，这里兜底收窄，避免用 as 断言绕过类型
const resolveOrderBy = (value: string): MarketSkillOrderBy =>
  SKILL_MARKET_SORT_LIST.find(item => item.id === value)?.id ?? '-published_time';
const sources = computed<IMarketToolbarTab[]>(() => {
  const allCount = counts.value.platform + counts.value.gateway;
  return SKILL_MARKET_SOURCE_TAB_LIST.map(tab => ({
    ...tab,
    count: tab.id === 'all' ? allCount : counts.value[tab.id] ?? 0,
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

const fetcher = ({ offset, limit }: IFetcherParams): Promise<ICountAndResults<IMarketSkillListItem>> =>
  getSkillList({
    type: source.value === 'all' ? undefined : source.value,
    tag: activeTag.value === 'all' ? undefined : activeTag.value,
    keyword: keyword.value.trim() || undefined,
    order_by: resolveOrderBy(sort.value),
    offset,
    limit,
  });

// 顶部 tab 与「选中分类 + 关键词」的数量共用一次统计：带当前选中分类
let countsSeq = 0;
const loadCounts = async () => {
  const currentTag = activeTag.value;
  const currentKeyword = keyword.value.trim() || undefined;
  const seq = ++countsSeq;
  const [result, allResult] = await Promise.all([
    getSkillCounts({
      tag: currentTag === 'all' ? undefined : currentTag,
      keyword: currentKeyword,
    }),
    // 左侧「全部」要按 Skill 去重统计；选中「全部」时直接复用同一请求
    currentTag === 'all' ? null : getSkillCounts({ keyword: currentKeyword }),
  ]);
  // 已被后续请求取代，丢弃本次结果
  if (seq !== countsSeq) return;
  counts.value = result;
  countsTag.value = currentTag;
  allTagsCounts.value = allResult ?? result;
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

const handleView = async (skill: IMarketSkillListItem) => {
  // 先把待写入的筛选条件落到 URL，否则关键词还在防抖窗口内点进详情，返回后就恢复不出来
  await flushQuery();
  await router.push({
    name: 'SkillMarketDetails',
    params: { skillId: skill.skill_id },
    query: route.query,
  });
};

// 卡片上的下载数支持直接下载，免去复制安装提示词里长下载地址的步骤
const handleDownload = async (skill: IMarketSkillListItem) => {
  try {
    await downloadSkill(skill.skill_id);
    // 后端在下载接口里累加下载数，这里同步更新卡片，避免停留在旧值
    skill.download_count += 1;
  }
  catch (error) {
    Message({
      theme: 'error',
      message: await getRequestErrorMessage(error, t('系统错误')),
    });
  }
};

// 卡片直接打开安装说明弹窗，安装与 zip 下载都在弹窗内完成
const handleInstall = (skill: IMarketSkillListItem) => {
  // 带上卡片名称，弹窗标题不用等详情接口就能展示完整
  installDialogRef.value?.show(skill.skill_id, skill.display_name || skill.name);
};

const handleSourceChange = (value: string) => {
  // tab 只来自固定选项与已校验的 URL，未知取值兜底回退「全部」
  source.value = SKILL_MARKET_SOURCE_TAB_LIST.find(item => item.id === value)?.id ?? 'all';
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
.banner {
  display: block;
  width: 100%;
  height: auto;
}

.agent-market-home {
  :deep(.mcp-server-top-bar) {
    .mcp-server-tab .mcp-server-tab-item {
      .seg-count {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        min-width: 16px;
        height: 16px;
        padding: 0 4px;
        margin-left: 4px;
        font-size: 10px;
        line-height: 16px;
        color: var(--ag-text-secondary);
        background-color: var(--ag-bg-surface);
        border-radius: var(--ag-radius-lg);
      }

      &.is-active .seg-count {
        color: var(--ag-color-primary-hover);
        background-color: var(--ag-color-primary-light);
      }
    }
  }

  :deep(.meta-item) {
    display: flex;
    gap: 4px;
    align-items: center;

    .apigateway-icon {
      font-size: var(--ag-font-size-base);
    }

    &.download-trigger {
      cursor: pointer;

      &:hover {
        color: var(--ag-color-primary);
      }
    }
  }
}
</style>
