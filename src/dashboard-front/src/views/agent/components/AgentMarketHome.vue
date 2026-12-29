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
  <div class="agent-market-home">
    <div
      ref="bannerWrapperRef"
      class="banner-wrapper"
    >
      <AgentMarketBanner
        :visible="bannerVisible"
        @update:visible="value => emit('update:bannerVisible', value)"
      >
        <slot name="banner" />
      </AgentMarketBanner>
    </div>

    <div
      class="flex gap-16px main"
      :class="{ 'no-banner': !bannerVisible }"
    >
      <AgentMarketCategorize
        v-model:keyword="categoryKeyword"
        :items="categories"
        :active-id="activeCategory"
        :all-count="allCount"
        :all-count-loading="allCountLoading"
        :searchable="categorySearchable"
        @change="value => emit('update:activeCategory', value)"
      />

      <div class="right flex-1">
        <!-- 顶部操作栏固定在右栏顶部，不随卡片列表滚动 -->
        <div class="market-top-bar">
          <slot name="toolbar" />
        </div>

        <!-- 右栏独立滚动区：与左侧分类栏各自滚动，间距保持稳定 -->
        <div
          ref="rightScrollRef"
          class="right-scroll"
        >
          <!-- 卡片区域内容 -->
          <BkLoading
            :loading="isLoading && !isLoadMore"
            :z-index="99"
            color="#f5f7fb"
            :class="[
              { 'mt-100px': items.length < 1 && !isFirstLoad && !isLoading },
              { 'min-h-200px': isLoading },
            ]"
          >
            <div
              ref="listRef"
              class="market-list"
            >
              <template v-if="items.length < 1 && !isLoading">
                <slot name="empty">
                  <AgTableEmpty
                    background="#f5f7fa"
                    :empty-type="loadError ? 'error' : emptyType"
                    :description="emptyDescription"
                    @clear-filter="emit('clear-filter')"
                    @refresh="handleRetryFirstPage"
                  />
                </slot>
              </template>
              <template v-else>
                <slot
                  v-for="item in items"
                  :key="getItemKey(item)"
                  name="card"
                  :item="item"
                />
              </template>
            </div>
          </BkLoading>

          <!-- 翻页失败：保留已加载列表，提供显式重试入口，不把失败当成「没有更多数据」 -->
          <div
            v-if="loadFailed && items.length > 0"
            class="flex items-center justify-center h-40px text-12px color-#63656e"
          >
            <span>{{ t('加载更多失败') }}</span>
            <BkButton
              text
              theme="primary"
              class="ml-8px"
              @click="retryLoadMore"
            >
              {{ t('重试') }}
            </BkButton>
          </div>
          <!-- 触底翻页触发器（已无更多数据时不再占位，避免底部留白却仍出现滚动条） -->
          <div
            v-else-if="!pagination.hasNoMore"
            ref="bottomTriggerRef"
            v-intersection-observer="onIntersectionObserver"
            class="h-40px"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup generic="T extends { id?: number; skill_id?: string }">
import { debounce } from 'lodash-es';
import { vIntersectionObserver } from '@vueuse/components';
import type { IPagination, ITableEmptyType } from '@/types/common';
import type { ICountAndResults } from '@/services/types/utils.ts';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import AgentMarketBanner from '@/views/agent/components/AgentMarketBanner.vue';
import AgentMarketCategorize, { type ICategorizeItem } from '@/views/agent/components/AgentMarketCategorize.vue';

const categoryKeyword = defineModel<string>('categoryKeyword', { default: '' });

const {
  fetcher,
  itemKey = 'id',
  categories,
  activeCategory,
  allCount,
  allCountLoading = false,
  categorySearchable = false,
  bannerVisible,
  emptyType = 'empty',
  emptyDescription = '',
  filterKey = '',
} = defineProps<IProps>();

const emit = defineEmits<{
  'update:activeCategory': [value: string]
  'update:bannerVisible': [value: boolean]
  'clear-filter': []
}>();

const { t } = useI18n();

interface IProps {
  // 数据源：由页面把筛选状态映射到自己的接口
  fetcher: (params: {
    offset: number
    limit: number
  }) => Promise<ICountAndResults<T>>
  // 列表项唯一键字段名，默认 id
  itemKey?: keyof T
  // 左侧分类
  categories: ICategorizeItem[]
  activeCategory: string
  allCount: number | string
  allCountLoading?: boolean
  categorySearchable?: boolean
  // banner 显隐
  bannerVisible: boolean
  // 空态
  emptyType?: ITableEmptyType
  emptyDescription?: string
  // 筛选状态签名：变化时自动防抖重载第一页，页面无需各自 watch/debounce
  filterKey?: string
}

// 右栏滚动容器缺失时的兜底：顶部导航高度与页面头部占位，正常路径直接量取容器真实位置
const FALLBACK_CONTAINER_TOP = 52;
const FALLBACK_VIEWPORT_OFFSET = 92;
// 首屏卡片高度估算的底部额外预留，保证触底触发器落在首屏之外
const LIST_BOTTOM_RESERVE = 16;
// 卡片高度、卡片间距、每行卡片数（首屏未渲染时用默认值兜底）
const CARD_HEIGHT = 238;
const CARD_GAP = 16;
const CARDS_PER_ROW = 3;

const bannerWrapperRef = useTemplateRef<HTMLDivElement>('bannerWrapperRef');
const rightScrollRef = useTemplateRef<HTMLDivElement>('rightScrollRef');
const listRef = useTemplateRef<HTMLDivElement>('listRef');
const bottomTriggerRef = useTemplateRef<HTMLDivElement>('bottomTriggerRef');

const items = ref<T[]>([]) as Ref<T[]>;
const isLoading = ref(false);
const isLoadMore = ref(false);
const isFirstLoad = ref(true);
// 首屏加载失败时展示错误空态，翻页失败保留已有列表
const loadError = ref(false);
// 最近一次请求失败：失败后暂停自动补载，避免空列表时触发器常驻视口导致无限重试
const loadFailed = ref(false);
// 触底触发器是否已就绪：只有触发器离开过视口，再次进入视口才认为是用户滚动到底
const isBottomTriggerArmed = ref(true);
const cachedViewportHeight = ref(0);
const pagination = ref<IPagination & { hasNoMore?: boolean }>({
  current: 1,
  limit: 0,
  count: 0,
  hasNoMore: false,
});

const getItemKey = (item: T) => String(item[itemKey] ?? item.id ?? item.skill_id);

// 卡片列表的实际滚动容器是右栏独立滚动区，而非外层页面容器
const getScrollContainer = () => rightScrollRef.value;

/**
 * 直接量取滚动容器与列表的真实位置，而不是用「视口高度 - 导航 - banner - 边距」估算：
 * 估算值漏算了顶部操作栏、main 的上下内边距、触底触发器等占位，
 * 会多渲染出一截内容，表现为「卡片已经全部可见，滚动条却还在」
 */
const getListViewportHeight = () => {
  const container = getScrollContainer();
  const containerTop = container?.getBoundingClientRect().top ?? FALLBACK_CONTAINER_TOP;
  const containerHeight = container?.clientHeight || window.innerHeight - FALLBACK_VIEWPORT_OFFSET;
  const visibleHeight = Math.min(containerHeight, window.innerHeight - containerTop);
  const listEl = listRef.value;

  if (!listEl) return visibleHeight;

  const listOffsetTop = listEl.getBoundingClientRect().top - containerTop + (container?.scrollTop ?? 0);
  return Math.floor(visibleHeight - listOffsetTop - LIST_BOTTOM_RESERVE);
};

// 卡片高度由内容决定（标题行数、标签等），写死常量会和真实渲染高度有偏差，导致行数被多算、列表被撑出滚动条
// 筛选重载时列表已清空，沿用上一次实测高度，避免退回兜底值导致首屏取数不足再补载下一页
let lastMeasuredCardHeight = 0;
const getCardHeight = () => {
  const measuredHeight = listRef.value?.querySelector<HTMLElement>('.ag-mcp-card-wrapper')?.offsetHeight || 0;
  if (measuredHeight > 0) {
    lastMeasuredCardHeight = measuredHeight;
  }
  return lastMeasuredCardHeight || CARD_HEIGHT;
};

/**
 * 最大行数 = (可视高度 + 卡片间距) / (单卡片高度 + 卡片间距)
 * 预留一行，保证触底触发器落在首屏之外，滚动时才能触发加载更多
 */
const calculateMaxVisibleCards = () => {
  const viewportHeight = getListViewportHeight();
  const cardHeight = getCardHeight();
  const maxRows = Math.max(Math.floor((viewportHeight + CARD_GAP) / (cardHeight + CARD_GAP)), 1);
  return maxRows * CARDS_PER_ROW + CARDS_PER_ROW;
};

// 请求序号：筛选变化时 reload 会使进行中的请求失效，避免旧响应覆盖新结果
let requestSeq = 0;
// 显式重载（banner 显隐等）已按新视口算好 limit，重载后若再自动补载，
// 同一次操作就会发出「重载第一页 + 补载下一页」两条列表请求
let skipAutoFillAfterReload = false;

const getList = async ({ fromReload = false }: { fromReload?: boolean } = {}) => {
  const { hasNoMore = false, current = 1, limit = 0 } = pagination.value;
  // 并发保护：加载中或已无更多数据时直接返回，防止 IntersectionObserver 连续回调重复请求、重复拼接
  if (isLoading.value || hasNoMore) return;
  const seq = ++requestSeq;
  isLoadMore.value = current > 1;
  isLoading.value = true;
  if (current === 1) {
    loadError.value = false;
  }

  try {
    const { results = [], count = 0 } = await fetcher({
      offset: limit * (current - 1),
      limit,
    });
    // 请求已被后续 reload 取代，丢弃旧响应
    if (seq !== requestSeq) return;
    loadFailed.value = false;
    // 只有翻页追加时才需要按 id 去重；重置分页（第一页）直接用新列表整体替换，
    // 否则切换分类时新分类里已在旧列表出现过的项会被过滤掉，列表高度骤变引发补发请求
    const list = current === 1
      ? results
      : results.filter(item => !items.value.some(exist => getItemKey(exist) === getItemKey(item)));
    items.value = current === 1 ? list : [...items.value, ...list];

    const noMoreItems = current > 1 && list.length === 0;
    pagination.value = {
      ...pagination.value,
      count,
      hasNoMore: noMoreItems || items.value.length >= count,
      current: current + 1,
    };
  }
  catch {
    if (seq !== requestSeq) return;
    // 仅首屏加载失败时展示错误空态，翻页失败保留已有列表，避免整页内容被替换造成闪屏
    if (current === 1) {
      loadError.value = true;
    }
    // 失败与「没有更多数据」是两种语义：这里只标记 loadFailed 暂停自动补载（防止触发器常驻视口形成死循环），
    // 不改 hasNoMore，避免触底元素被移除后用户失去重试入口
    loadFailed.value = true;
  }
  finally {
    // 仅最新请求负责复位状态，避免旧请求把新请求的 loading 提前关掉
    if (seq === requestSeq) {
      isFirstLoad.value = false;
      isLoading.value = false;
      // 追加一页后视口可能仍未填满，继续加载直到填满或无更多数据
      nextTick(() => {
        // 卡片渲染完成后记录实测高度，供后续筛选重载（列表已清空）继续使用
        getCardHeight();
        if (skipAutoFillAfterReload) return;
        if (fromReload) {
          // 重载时列表布局尚未稳定，延后一拍再校准，保证切换筛选只重载第一页
          scheduleAutoFillCheck();
        }
        else {
          // 常规翻页追加后卡片已渲染完成，立即校准，避免每页额外等待防抖
          syncBottomTriggerArmedState();
        }
      });
    }
  }
};

/**
 * 触底触发器是否落在滚动容器的可视区域内。
 * 可见下边界必须与 getListViewportHeight 保持一致（同时受容器高度和窗口高度限制）：
 * 只用容器 rect 时，容器超过窗口高度的情况下会误判「一屏没填满」，导致重载后又补发一条列表请求
 */
const isBottomTriggerVisible = () => {
  const trigger = bottomTriggerRef.value;
  if (!trigger) return false;
  const rect = trigger.getBoundingClientRect();
  const container = getScrollContainer();
  const containerRect = container?.getBoundingClientRect();
  const viewTop = containerRect?.top ?? 0;
  const viewBottom = Math.min(containerRect?.bottom ?? window.innerHeight, window.innerHeight);
  return rect.top < viewBottom && rect.bottom > viewTop;
};

/**
 * 校准触底触发器的就绪状态：
 * - 触发器已在视口内时禁止 armed，避免 IntersectionObserver 初始回调重复请求
 * - 若当前数据不足以填满视口（如关闭 banner 后视口变大）且仍有更多数据，主动继续加载直到填满
 */
const syncBottomTriggerArmedState = () => {
  const visible = isBottomTriggerVisible();
  isBottomTriggerArmed.value = !visible;
  if (visible && !pagination.value.hasNoMore && !loadFailed.value && !isLoading.value && !isFirstLoad.value) {
    getList();
  }
};

// 列表渲染后卡片高度可能尚未稳定（字体/布局异步变化），立即判断触底会误以为首屏没填满而补载下一页；
// 延后一拍再校准，保证切换筛选等操作只重载第一页
const scheduleAutoFillCheck = debounce(() => {
  if (isFirstLoad.value || isLoading.value) return;
  syncBottomTriggerArmedState();
}, 200);

/**
 * 重置分页并重新拉取列表；进行中的请求会被作废，避免筛选变化被并发保护吞掉
 * @param options.clearItems 筛选条件变化时清空旧列表：旧结果已不属于当前条件，
 *   否则请求失败时会把上一次筛选的结果当作本次筛选结果展示
 * @param options.fillAfterLoad 重载后是否允许自动补载。banner 显隐这类「视口刚变化」的场景
 *   已经按新视口取够卡片，再补载就会让同一个操作发两条列表请求
 */
const reload = async ({ clearItems = false, fillAfterLoad = true }: {
  clearItems?: boolean
  fillAfterLoad?: boolean
} = {}) => {
  // 取消上一次重载遗留的延迟校准，避免旧回调在新视口下误触发补载下一页
  scheduleAutoFillCheck.cancel();
  ensureListFillsViewport.cancel();
  const container = getScrollContainer();
  if (container && container.scrollTop > 0) {
    container.scrollTop = 0;
  }
  // 使在途请求失效并放行 getList 的并发保护
  requestSeq += 1;
  isLoading.value = false;
  loadFailed.value = false;
  // 重载期间列表尚未渲染，先禁用触底加载，等新列表渲染稳定后再校准
  isBottomTriggerArmed.value = false;
  if (clearItems) {
    items.value = [];
    loadError.value = false;
  }
  pagination.value = Object.assign(pagination.value, {
    current: 1,
    limit: calculateMaxVisibleCards() || CARDS_PER_ROW,
    hasNoMore: false,
  });
  skipAutoFillAfterReload = !fillAfterLoad;
  try {
    await getList({ fromReload: true });
  }
  finally {
    nextTick(() => {
      skipAutoFillAfterReload = false;
      // 不补载时只校准触底触发器：用户继续滚动时仍会正常加载下一页
      if (fillAfterLoad) {
        scheduleAutoFillCheck();
      }
      else {
        isBottomTriggerArmed.value = !isBottomTriggerVisible();
      }
    });
  }
};

/** 首屏/筛选失败后的重试：旧结果不应继续保留 */
const handleRetryFirstPage = () => reload({ clearItems: true });

/** 翻页失败后的重试：保留已加载列表，只重拉失败的那一页 */
const retryLoadMore = () => {
  loadFailed.value = false;
  getList();
};

const onIntersectionObserver = ([entry]: IntersectionObserverEntry[]) => {
  if (!entry?.isIntersecting) {
    isBottomTriggerArmed.value = true;
    return;
  }
  if (isFirstLoad.value || isLoading.value || loadFailed.value || !isBottomTriggerArmed.value) return;
  isBottomTriggerArmed.value = false;
  getList();
};

/**
 * 被动布局变化（banner 图片懒加载完成、窗口缩放）只校准「是否还需要补载」，
 * 绝不重发第一页请求：分页大小以首屏那一次为准，否则同样的列表会被拉取两遍
 */
const ensureListFillsViewport = debounce(() => {
  if (isFirstLoad.value || isLoading.value) return;
  nextTick(syncBottomTriggerArmedState);
}, 200);

const handleResize = debounce(() => {
  const newViewportHeight = window.innerHeight;
  // 仅当视口高度变化超过 30px 时才重新检查
  if (Math.abs(newViewportHeight - (cachedViewportHeight.value || 0)) > 30) {
    cachedViewportHeight.value = newViewportHeight;
    ensureListFillsViewport();
  }
}, 500);

// 筛选状态变化后防抖重载，页面只需维护筛选状态并更新 filterKey
const reloadOnFilterChange = debounce(() => reload({ clearItems: true }), 300);
watch(
  () => filterKey,
  () => {
    // 筛选条件已变、请求还没发出（防抖窗口内），列表内容和空态却已经是新条件对应的结果：
    // 继续展示旧结果会像「没刷新」，而「空列表 + 非 loading」会先闪一下空态。
    // 这里立即作废在途请求、清空结果并进入 loading，让一次筛选切换只看到 loading
    requestSeq += 1;
    items.value = [];
    loadError.value = false;
    loadFailed.value = false;
    isLoadMore.value = false;
    isLoading.value = true;
    reloadOnFilterChange();
  },
);

// banner 高度变化（图片加载完成 / 窗口缩放）：视口变小无需处理，变大则可能需要补载
// 首次加载由 onMounted 触发，observer 用 lastHeight 跳过初始 callback
let bannerObserver: ResizeObserver | undefined;
const observeBanner = () => {
  const el = bannerWrapperRef.value;
  if (!el) return;
  let lastHeight = el.offsetHeight;
  let lastVisible = bannerVisible;
  bannerObserver = new ResizeObserver(() => {
    const height = el.offsetHeight;
    // 显隐切换引起的高度变化由下方 bannerVisible 监听统一重载第一页，
    // 这里必须跳过，否则一次关闭 banner 会同时触发「重载第一页」和「自动补载」两条列表请求
    const visibilityChanged = lastVisible !== bannerVisible;
    lastVisible = bannerVisible;
    if (height === lastHeight && !visibilityChanged) return;
    lastHeight = height;
    if (visibilityChanged) return;
    ensureListFillsViewport();
  });
  bannerObserver.observe(el);
};

// banner 显隐是用户主动操作：视口高度变了，按新的可见卡片数重算 limit 并重载第一页。
// 需要续拉的部分已由这次重载带出（fillAfterLoad=false），保证一次关闭只发一条列表请求
watch(
  () => bannerVisible,
  () => {
    ensureListFillsViewport.cancel();
    nextTick(() => {
      void reload({ fillAfterLoad: false });
    });
  },
);

onMounted(() => {
  window.addEventListener('resize', handleResize);
  cachedViewportHeight.value = window.innerHeight;
  observeBanner();
  nextTick(() => {
    void reload();
  });
});

onUnmounted(() => {
  window.removeEventListener('resize', handleResize);
  handleResize.cancel();
  ensureListFillsViewport.cancel();
  reloadOnFilterChange.cancel();
  scheduleAutoFillCheck.cancel();
  bannerObserver?.disconnect();
});

defineExpose({ reload });
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

$view-height-fallback: calc(100vh - var(--ag-header-height) - var(--ag-content-header-height));

.agent-market-home {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;

  // 分栏滚动：整页锁定在滚动视口内，左右两栏各自滚动，避免吸顶间距随滚动跳动
  height: var(--ag-content-view-height, #{$view-height-fallback});
  padding: 24px;
  overflow: hidden;
  isolation: isolate;

  .banner-wrapper {
    flex-shrink: 0;
  }

  .main {
    display: flex;
    flex: 1;
    gap: 16px;
    width: 100%;
    min-height: 0;
    padding-top: 24px;

    &.no-banner {
      padding-top: 0;
    }

    .right {
      position: relative;
      box-sizing: border-box;
      display: flex;
      flex: 1;
      flex-direction: column;
      min-width: 0;
      min-height: 0;

      .market-top-bar {
        flex-shrink: 0;
        padding-bottom: 16px;
      }

      .right-scroll {
        flex: 1;
        min-height: 0;
        overflow-y: auto;
        scrollbar-gutter: stable;

        @include custom-scrollbar;
      }

      .market-list {
        display: flex;
        flex-wrap: wrap;
        gap: 16px;
        background-color: var(--ag-bg-page);

        :deep(.ag-mcp-card-wrapper) {
          width: calc(33.3333% - 10.6667px);
        }
      }
    }
  }
}
</style>
