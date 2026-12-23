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
  <!-- 网关创建引导 -->
  <div
    v-if="shouldShowGuide"
    class="gateway-empty"
  >
    <div class="create-guide">
      <div class="text-20px color-#313238">
        {{ t('当前暂无网关，请先创建') }}
      </div>
      <div class="guide-description">
        {{ t('蓝鲸 API 网关（ APIGateway ），是一种高性能、高可用的 API 托管服务，可以帮助开发者创建、发布、维护、监控和保护 API ，') }}
        {{ t('以快速、低成本、低风险地对外开放蓝鲸应用或其他系统的数据或服务。') }}
      </div>
      <div>
        <BkButton
          theme="primary"
          class="mr-8px"
          @click="toCreate"
        >
          {{ t('新建网关') }}
        </BkButton>
        <BkButton @click="handleViewDoc">
          {{ t('查看 API 文档') }}
        </BkButton>
      </div>
    </div>

    <div class="work-progress">
      <div class="w-589px mr-52px">
        <img
          :src="progressImg"
          :alt="t('网关工作流')"
          width="589"
          height="168"
          decoding="async"
        >
      </div>
      <div>
        <div
          v-for="item in filteredSteps"
          :key="item.name"
          class="step"
        >
          <div class="name">
            {{ item.name }}
          </div>
          <BkLink
            v-if="item.link"
            :href="item.link"
            target="_blank"
            class="describe link"
            @click.prevent="openExternalLink(item.link)"
          >
            {{ item.describe }}
          </BkLink>
          <div
            v-else
            class="describe"
          >
            {{ item.describe }}
          </div>
        </div>
      </div>
    </div>
  </div>
  <!-- 网关列表 -->
  <div
    v-else
    class="home-container"
  >
    <div class="title-container">
      <div class="left">
        <BkButton
          theme="primary"
          class="mr-4px"
          @click="toCreate"
        >
          {{ t('新建网关') }}
        </BkButton>
      </div>

      <div class="flex flex-nowrap items-center flex-grow-1">
        <BkSelect
          v-model="filterData.kind"
          class="min-w-150px"
          :clearable="false"
          :filterable="false"
        >
          <BkOption
            v-for="item in gatewayTypes"
            :id="item.value"
            :key="item.value"
            :name="item.label"
          />
        </BkSelect>
        <BkInput
          v-model="filterData.keyword"
          class="mx-8px flex-grow-1"
          :placeholder="t('请输入网关展示名或 ID')"
        />
        <BkSelect
          v-model="ordering"
          :clearable="false"
          class="filter-select"
          @change="handleChange"
        >
          <template #prefix>
            <div class="gateway-prefix">
              <AgIcon
                name="exchange-line"
                class="pb-5px"
              />
            </div>
          </template>
          <BkOption
            v-for="(item, index) in orderingOptions"
            :key="index"
            :value="item.value"
            :label="item.label"
          />
        </BkSelect>
      </div>
    </div>

    <div class="table-container">
      <section>
        <div class="table-header">
          <div class="flex-[0_0_20%]">
            {{ t('网关') }}
          </div>
          <template v-if="featureFlagStore.isTenantMode">
            <div class="flex-1">
              {{ t('租户模式') }}
            </div>
            <div class="flex-1">
              {{ t('租户 ID') }}
            </div>
          </template>
          <div class="flex-1">
            {{ t('创建者') }}
          </div>
          <div class="flex-[0_0_20%]">
            {{ t('环境列表') }}
          </div>
          <div
            v-if="enableGatewayOperationStatus"
            class="flex-1"
          >
            {{ t('运营状态') }}
          </div>
          <div class="flex-1">
            {{ t('资源数量') }}
          </div>
          <div class="flex-[0_0_20%]">
            {{ t('操作') }}
          </div>
        </div>
        <div
          ref="tableListRef"
          class="table-list"
        >
          <template
            v-if="['searchEmpty', 'error'].includes(emptyType ?? '') && !gatewaysList.length && !loading"
          >
            <AgTableEmpty
              background="#f5f7fa"
              :empty-type="emptyType"
              @clear-filter="handleClearFilter"
              @refresh="handleRefresh"
            />
          </template>
          <template v-else>
            <div
              v-for="item in gatewaysList"
              :key="item.id"
              class="table-item"
            >
              <div
                class="flex flex-nowrap items-center flex-[0_0_20%] overflow-hidden"
              >
                <div
                  class="name-logo"
                  @click.stop="() => handleGoPage('StageManagement', item)"
                >
                  <span
                    v-bk-tooltips="{
                      content: item.kind === 0 ? t('API 网关') : item.kind === 1 ? t('可编程网关') : t('AI 网关'),
                    }"
                    class="kind-program"
                  >
                    <AgIcon
                      :name="item.kind === 0 ? 'apiwangguan': item.kind === 1 ? 'program' : 'AIwangguan'"
                      size="12"
                    />
                  </span>
                  {{ getGatewayDisplayName(item)[0].toUpperCase() }}
                </div>
                <div
                  :ref="(el) => setNameRef(el, item.id)"
                  v-bk-tooltips="{
                    content: getGatewayFullName(item),
                    placement: 'top',
                    disabled: !overflowMap[item.id]
                  }"
                  class="gateway-name"
                  @click.stop="() => handleGoPage('StageManagement', item)"
                >
                  <span class="truncate display-name">
                    {{ getGatewayDisplayName(item) }}
                  </span>
                  <span
                    v-if="hasDistinctDisplayName(item)"
                    class="truncate gateway-id"
                  >
                    {{ item.name }}
                  </span>
                </div>
                <BkTag
                  v-if="item.is_official"
                  theme="info"
                >
                  {{ t('官方') }}
                </BkTag>
                <BkTag v-if="item.status === 0">
                  {{ t('已停用') }}
                </BkTag>
                <BkTag
                  v-if="item.is_deprecated"
                  theme="danger"
                >
                  deprecated
                </BkTag>
              </div>
              <template v-if="featureFlagStore.isTenantMode">
                <div class="flex-1">
                  {{ TENANT_MODE_TEXT_MAP[item.tenant_mode as string] || '--' }}
                </div>
                <div class="flex-1">
                  {{ item.tenant_id || '--' }}
                </div>
              </template>
              <div class="flex-1">
                <span v-if="!featureFlagStore.isEnableDisplayName">{{ item.created_by }}</span>
                <span v-else><bk-user-display-name :user-id="item.created_by" /></span>
              </div>
              <div
                :ref="makeSetEnvContainerRef(item.id)"
                class="env flex-[0_0_20%]"
              >
                <div class="flex flex-nowrap items-center">
                  <span
                    v-for="(envItem, index) in item.stages"
                    :key="envItem.id"
                    :ref="makeSetEnvTagRef(item.id, index)"
                    class="shrink-0"
                    :style="{
                      display:
                        index < (visibleTagCountMap[item.id] ?? DEFAULT_VISIBLE)
                          ? 'inline-block'
                          : 'none',
                    }"
                  >
                    <BkTag
                      class="environment-tag"
                    >
                      <i
                        class="ag-dot"
                        :class="[{ 'success': envItem.released }]"
                      />
                      {{ envItem.name }}
                    </BkTag>
                  </span>
                  <BkTag
                    v-if="item.stages.length > (visibleTagCountMap[item.id] ?? DEFAULT_VISIBLE)"
                    :ref="makeSetMoreTagRef(item.id)"
                    v-bk-tooltips="{
                      content: tipsContent(getHiddenStages(item)),
                      theme: 'light',
                      placement: 'bottom'
                    }"
                    class="env-tag"
                  >
                    +{{ item.stages.length - (visibleTagCountMap[item.id] ?? DEFAULT_VISIBLE) }}
                  </BkTag>
                </div>
              </div>
              <div
                v-if="enableGatewayOperationStatus"
                class="flex-1"
              >
                <BkTag
                  v-if="item.operation_status?.status === 'active'"
                  theme="success"
                >
                  {{ t('活跃') }}
                </BkTag>
                <div
                  v-if="item.operation_status?.status === 'inactive'"
                  class="flex flex-nowrap items-center cursor-pointer inactive"
                >
                  <BkTag
                    v-bk-tooltips="{
                      disabled: item.status === 0,
                      content: item.operation_status?.source === 'apigateway'
                        ? t('网关过去 180 天没有任何调用量，请确认是否停用网关')
                        : t('网关过去 180 天没有任何调用量，请确认是否下架网关对应的插件应用') }"
                    class="line-height-20px"
                  >
                    {{ t('闲置') }}
                  </BkTag>
                  <BkButton
                    v-if="item.status !== 0"
                    theme="primary"
                    class="ml-8px inactive-btn"
                    text
                    @click="() => openTab(item.operation_status?.link)"
                  >
                    {{ item.operation_status?.source === 'apigateway' ? t('去停用') : t('去下架') }}
                  </BkButton>
                </div>
              </div>
              <div
                class="flex-1 pl-4px"
                :class="[
                  { 'color-#3A84FF': item.hasOwnProperty('resource_count') }
                ]"
              >
                <template v-if="item.kind !== 1">
                  {{ item.resource_count }}
                <!--                <RouterLink -->
                <!--                  :to="{ name: 'ResourceSetting', params: { id: item.id } }" -->
                <!--                  target="_blank" -->
                <!--                > -->
                <!--                  <span :style="{ color: item.resource_count === 0 ? '#c4c6cc' : '#3a84ff' }"> -->
                <!--                    {{ item.resource_count }} -->
                <!--                  </span> -->
                <!--                </RouterLink> -->
                </template>
                <template v-else>
                  <span class="is-empty-count">{{ item.resource_count }}</span>
                </template>
              </div>
              <div class="flex-[0_0_20%]">
                <template v-if="item.status === 1">
                  <BkButton
                    text
                    theme="primary"
                    @click.stop="() => handleGoPage('StageOverview', item)"
                  >
                    {{ t('环境概览') }}
                  </BkButton>
                  <BkButton
                    text
                    theme="primary"
                    class="ml-20px"
                    :disabled="item?.kind === 1"
                    @click.stop="() => handleGoPage('ResourceSetting', item)"
                  >
                    {{ t('资源配置') }}
                  </BkButton>
                  <BkButton
                    text
                    theme="primary"
                    class="ml-20px"
                    @click.stop="() => handleGoPage('AccessLog', item)"
                  >
                    {{ t('流水日志') }}
                  </BkButton>
                </template>
                <BkButton
                  v-else
                  text
                  theme="danger"
                  @click.stop="() => handleGoPage('BasicInfo', item)"
                >
                  {{ t('删除网关') }}
                </BkButton>
              </div>
            </div>
          </template>
          <div
            v-intersection-observer="onIntersectionObserver"
            class="h-40px flex flex-nowrap items-center justify-center"
          >
            <BkLoading :loading="loading" />
          </div>
        </div>
      </section>
    </div>
  </div>
  <!--  </div> -->

  <div
    class="footer-container "
    :class="{'empty': shouldShowGuide}"
  >
    <p
      v-bk-xss-html="platformConfigStore.footerInfoHTML"
      class="contact"
    />
    <p>
      {{ platformConfigStore.footerCopyright }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { openExternalLink } from '@/utils/safe-open';
import type { ComponentPublicInstance } from 'vue';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { usePlatformConfig } from '@/stores/usePlatformConfig';
import { TENANT_MODE_TEXT_MAP } from '@/enums';
import { getGatewayList } from '@/services/source/gateway/gateway';
import type { IGatewaysListQuery } from '@/services/types/gateway/gateway.ts';
import { vIntersectionObserver } from '@vueuse/components';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import emptyGuideTe from '@/images/gateway/empty-guide-te.webp';
import emptyGuideDefault from '@/images/gateway/empty-guide-default.webp';
import type { IExtractListApiResults } from '@/services/types/utils.ts';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import { getGatewayDisplayName, getGatewayFullName, hasDistinctDisplayName } from '@/utils/gateway-name';

type GatewayType = IExtractListApiResults<typeof getGatewayList>;

type ConvertedGatewayType = GatewayType & {
  tagOrder: string
  labelTextData: {
    name: string
    released: boolean
  }[]
};

type TemplateRefEl = Element | ComponentPublicInstance | null;

const { t } = useI18n();
const router = useRouter();
const featureFlagStore = useFeatureFlag();
const envStore = useEnv();
const platformConfigStore = usePlatformConfig();

type GatewayOrderBy = NonNullable<IGatewaysListQuery['order_by']>;

const ordering = ref<GatewayOrderBy>('-updated_time');
const filterData = ref({
  keyword: '',
  kind: 'all',
});

// 网关列表数据
const gatewaysList = ref<ConvertedGatewayType[]>([]);

// 是否已初始化过网关列表数据
const hasInitialized = ref(false);
const loading = ref(false);
// 无筛选条件下的网关总数量（用于判断是否需要展示创建引导页）
const totalGatewayCount = ref(0);

const pagination = ref({
  current: 1,
  limit: 10,
  count: 0,
  hasNoMore: false,
});

const emptyType = ref<'empty' | 'searchEmpty' | 'error' | undefined>(undefined);

// 环境标签相关的引用和状态（按网关 id 存储）
const envContainerRefs = reactive<Record<number, HTMLElement | null>>({});
const envTagRefsMap = reactive<Record<number, (HTMLElement | undefined)[]>>({});
const moreTagRefsMap = reactive<Record<number, HTMLElement | null>>({});
const visibleTagCountMap = reactive<Record<number, number>>({});

const DEFAULT_VISIBLE = 3; // 初始默认
const MAX_VISIBLE_TAGS = 6; // 最大显示数量上限

// 名称溢出检测
const nameRefs = new Map<number, HTMLElement>();
const overflowMap = reactive<Record<number, boolean>>({});

const resolveHtmlElement = (el: TemplateRefEl): HTMLElement | null => {
  if (el instanceof HTMLElement) {
    return el;
  }
  if (el && '$el' in el && el.$el instanceof HTMLElement) {
    return el.$el;
  }
  return null;
};

const setNameRef = (el: TemplateRefEl, id: number) => {
  const node = resolveHtmlElement(el);
  if (!node) {
    nameRefs.delete(id);
    return;
  }
  nameRefs.set(id, node);
};

const isTextOverflow = (el?: HTMLElement | null) => Boolean(el && el.scrollWidth > el.clientWidth);

const checkOverflow = () => {
  nameRefs.forEach((el, id) => {
    const displayNameEl = el.querySelector<HTMLElement>('.display-name');
    const gatewayIdEl = el.querySelector<HTMLElement>('.gateway-id');
    overflowMap[id] = isTextOverflow(displayNameEl) || isTextOverflow(gatewayIdEl);
  });
};

// 防抖定时器
let filterTimer: number | null = null;

// 防抖处理窗口大小变化
let resizeTimer: number | null = null;

// 列表容器：观测其宽度变化。
// 拖动窗口高度时滚动条出现/消失会改变可用宽度，window.resize 之后布局可能尚未稳定，
// 用 ResizeObserver 直接观测容器宽度最可靠
const tableListRef = useTemplateRef<HTMLElement>('tableListRef');
let envResizeObserver: ResizeObserver | null = null;
let lastObservedWidth = 0;

const setupEnvResizeObserver = () => {
  if (typeof ResizeObserver === 'undefined' || !tableListRef.value) return;
  envResizeObserver?.disconnect();
  envResizeObserver = new ResizeObserver((entries) => {
    const width = entries[0]?.contentRect?.width ?? 0;
    // 仅宽度真正变化时才重算，避免无意义的重复计算
    if (Math.abs(width - lastObservedWidth) < 1) return;
    lastObservedWidth = width;
    calculateVisibleTags();
    checkOverflow();
  });
  envResizeObserver.observe(tableListRef.value);
};

const gatewayTypes = [
  {
    label: t('全部'),
    value: 'all',
  },
  {
    label: t('普通网关'),
    value: '0',
  },
  {
    label: t('可编程网关'),
    value: '1',
  },
  {
    label: t('AI 网关'),
    value: '2',
  },
];

const orderingOptions: {
  value: GatewayOrderBy
  label: string
}[] = [
  {
    value: '-updated_time',
    label: t('更新时间'),
  },
  {
    value: '-created_time',
    label: t('创建时间'),
  },
  {
    value: 'name',
    label: t('字母 A-Z'),
  },
];

const steps: {
  name: string
  describe: string
  link?: string
}[] = [
  {
    name: t('API 全生命周期管理：'),
    describe: t('涵盖 API 的配置、发布、测试、监控、下线等各个生命周期的管理，并且支持版本控制'),
  },
  {
    name: t('对接业界规范：'),
    describe: t('Swagger 2.0 / OpenAPI 3.0 / 3.1 协议进行导入导出，自动生成档、SDK 以及在线调试参数'),
  },
  {
    name: t('安全：'),
    describe: t('支持身份认证，频率控制，接口权限控制，支持操作审计以及调用审计'),
  },
  {
    name: t('可观测：'),
    describe: t('提供流水日志、统计图表，并支持配置告警策略'),
  },
  {
    name: t('灵活：'),
    describe: t('支持多环境（一个网关存在多个环境），支持多后端服务（多个服务接入同一个网关）'),
  },
  {
    name: t('统一：'),
    describe: t('统一的 API 资源门户，一站式检索各系统 API ，获取在线文档及 SDK'),
  },
  {
    name: t('更多详情见：'),
    describe: t('产品文档'),
    link: envStore.env.DOC_LINKS.GUIDE,
  },
];

const filteredSteps = computed(() => {
  return envStore.env.EDITION === 'te' ? steps : steps?.filter(item => item.name !== t('可观测：'));
});

const isShowNoticeAlert = computed(() => featureFlagStore.isEnabledNotice);

const progressImg = computed(() => {
  if (envStore.env.EDITION === 'te') {
    return emptyGuideTe;
  }
  return emptyGuideDefault;
});

const enableGatewayOperationStatus = computed(() => {
  return !!featureFlagStore.flags?.ENABLE_GATEWAY_OPERATION_STATUS;
});

const shouldShowGuide = computed(() => {
  const hasNoFilters = Object.values(filterData.value).filter(item => (item !== '' && item !== 'all')).length === 0;
  return hasNoFilters && hasInitialized.value && totalGatewayCount.value === 0;
});

watch(gatewaysList, () => {
  nextTick(() => {
    calculateVisibleTags();
    checkOverflow();
  });
}, { deep: true });

// 监听筛选条件变化
watch(
  filterData,
  () => {
    emptyType.value = Object.keys(filterData.value).length > 0 ? 'searchEmpty' : undefined;
    if (filterTimer) {
      clearTimeout(filterTimer);
    }
    filterTimer = window.setTimeout(() => {
      resetAndReload();
    }, 300);
  },
  { deep: true },
);
// 处理列表项
const convertGatewaysList = (arr: GatewayType[]): ConvertedGatewayType[] => {
  if (!arr) {
    return [];
  }

  return arr.map((gateway) => {
    const tagOrder = '3';
    const stages = [...(gateway.stages ?? [])].sort((a, b) => Number(b.released) - Number(a.released));
    const labelTextData = stages.reduce<Array<{
      name: string
      released: boolean
    }>>((prev, label, index) => {
      if (index > Number(tagOrder) - 1) {
        prev.push({
          name: label.name,
          released: label.released,
        });
      }
      return prev;
    }, []);
    return {
      ...gateway,
      stages,
      tagOrder,
      labelTextData,
    };
  });
};

let listRequestVersion = 0;

// 加载更多数据
const fetchGatewayList = async () => {
  const { hasNoMore, current, limit } = pagination.value;

  if (hasNoMore) {
    return;
  }

  const requestVersion = listRequestVersion;
  loading.value = true;

  try {
    const params: IGatewaysListQuery = {
      limit,
      offset: limit * (current - 1),
      order_by: ordering.value,
    };

    // 添加筛选参数
    if (filterData.value.keyword) {
      params.keyword = filterData.value.keyword;
    }
    if (filterData.value.kind !== 'all') {
      params.kind = filterData.value.kind;
    }

    const response = await getGatewayList(params);
    if (requestVersion !== listRequestVersion) {
      return;
    }
    const convertedData = convertGatewaysList(response.results || []);

    // 追加数据
    gatewaysList.value = current === 1 ? convertedData : [...gatewaysList.value, ...convertedData];

    const count = response.count || 0;
    // 无筛选条件时记录网关总数量，仅在“用户从未创建过网关”时展示创建引导页
    const hasNoFilters = !filterData.value.keyword && filterData.value.kind === 'all';
    if (hasNoFilters) {
      totalGatewayCount.value = count;
    }
    pagination.value = {
      ...pagination.value,
      count,
      hasNoMore: gatewaysList.value.length >= count,
      current: current + 1,
    };
    hasInitialized.value = true;
  }
  catch {
    if (requestVersion !== listRequestVersion) {
      return;
    }
    emptyType.value = 'error';
  }
  finally {
    if (requestVersion === listRequestVersion) {
      setTimeout(() => {
        if (requestVersion === listRequestVersion) {
          loading.value = false;
        }
      }, 100);
    }
  }
};

const onIntersectionObserver = ([entry]: IntersectionObserverEntry[]) => {
  if (entry?.isIntersecting) {
    fetchGatewayList();
  }
};

// 重置并重新加载
const resetAndReload = () => {
  listRequestVersion += 1;
  pagination.value.current = 1;
  pagination.value.count = 0;
  pagination.value.hasNoMore = false;
  fetchGatewayList();
};

const handleClearFilter = () => {
  filterData.value = {
    keyword: '',
    kind: 'all',
  };
  emptyType.value = undefined;
};

const handleRefresh = () => {
  resetAndReload();
};

// 计算一屏应拉取的数据条数，会按照页面高度决定
const calcPageLimit = (): number => {
  // 通知栏高度40px
  const noticeH = isShowNoticeAlert.value ? 40 : 0;
  // 获取列表容器可用高度, 221px = 容器上方被占用的高度
  const wrapperHeight = window.innerHeight - 221 - noticeH;

  // 列表项高度
  const listItemHeight = 80;

  // 计算可展示行数
  return Math.ceil(wrapperHeight / listItemHeight);
};

const toCreate = () => {
  router.push({ name: 'CreateGateway' });
};

const handleViewDoc = () => {
  router.push({ name: 'Docs' });
};

const handleGoPage = (routeName: string, gateway: GatewayType) => {
  router.push({
    name: routeName,
    params: { id: gateway.id },
  });
};

const openTab = (link?: string) => {
  openExternalLink(link, '_blank');
};

// 列表排序
const handleChange = () => {
  // 排序变化时，重新从服务端加载数据
  resetAndReload();
};

const tipsContent = (data: Array<{
  name: string
  released?: boolean
}>) => {
  return h('div', {}, [
    data.map(item => h('div', {
      style: 'display: flex; align-items: center; margin-top: 5px',
      class: 'empty-tips',
    }, [h('i', {
      class: `ag-dot ${item.released ? 'success' : ''}`,
      style: 'margin-right: 5px',
    }), item.name])),
  ]);
};

const getHiddenStages = (item: ConvertedGatewayType) => {
  const start = visibleTagCountMap[item.id] ?? DEFAULT_VISIBLE;
  return item?.stages?.slice(start) || [];
};

const setEnvContainerRef = (el: TemplateRefEl, id: number) => {
  envContainerRefs[id] = resolveHtmlElement(el);
};

const setEnvTagRef = (el: TemplateRefEl, id: number, index: number) => {
  if (!envTagRefsMap[id]) {
    envTagRefsMap[id] = [];
  }
  envTagRefsMap[id][index] = resolveHtmlElement(el) ?? undefined;
};

const setMoreTagRef = (el: TemplateRefEl, id: number) => {
  moreTagRefsMap[id] = resolveHtmlElement(el);
};

const makeSetEnvTagRef = (id: number, index: number) => {
  return (el: TemplateRefEl) => setEnvTagRef(el, id, index);
};

const makeSetMoreTagRef = (id: number) => {
  return (el: TemplateRefEl) => setMoreTagRef(el, id);
};

const makeSetEnvContainerRef = (id: number) => {
  return (el: TemplateRefEl) => setEnvContainerRef(el, id);
};

const handleResize = () => {
  if (resizeTimer) {
    window.clearTimeout(resizeTimer);
  }
  resizeTimer = window.setTimeout(() => {
    calculateVisibleTags();
    checkOverflow();
  }, 100);
};

// 原地测量元素宽度：元素保持在 DOM 原位置，确保 scoped 样式（.table-item 作用域）生效；
// 早期 clone 到 document.body 会丢失作用域样式，导致隐藏标签测量偏小
const measureElementWidth = (el?: HTMLElement | null) => {
  if (!el) return 0;
  if (el.offsetWidth > 0) return el.offsetWidth;
  try {
    const prev = {
      display: el.style.display,
      visibility: el.style.visibility,
      position: el.style.position,
      left: el.style.left,
      top: el.style.top,
    };
    el.style.visibility = 'hidden';
    el.style.position = 'absolute';
    el.style.display = 'inline-block';
    el.style.left = '-9999px';
    el.style.top = '-9999px';
    const w = el.offsetWidth;
    el.style.display = prev.display;
    el.style.visibility = prev.visibility;
    el.style.position = prev.position;
    el.style.left = prev.left;
    el.style.top = prev.top;
    return w || 0;
  }
  catch {
    return el.offsetWidth || 0;
  }
};

// 测量 "+X" 宽度：按「最坏情况」（只展示 1 个标签时数字最大）预留。
// 使预留宽度恒定，切断「+X 数字变化 → 宽度变化 → 可见数量变化」的自反馈，
// 否则同一宽度会因上一次状态不同而落到不同结果（表现为时好时坏）
const measureMoreTagWidth = (el: HTMLElement | null | undefined, total: number) => {
  if (!el) return 30;
  const fallback = el.offsetWidth || 30;
  try {
    const clone = el.cloneNode(true) as HTMLElement;
    clone.innerText = `+${Math.max(total - 1, 0)}`;
    clone.style.visibility = 'hidden';
    clone.style.position = 'absolute';
    clone.style.left = '-9999px';
    clone.style.top = '-9999px';
    const parent = el.parentNode;
    if (!parent) return fallback;
    parent.appendChild(clone);
    const w = clone.offsetWidth;
    parent.removeChild(clone);
    return w || fallback;
  }
  catch {
    return fallback;
  }
};

// 计算可见标签数量
const calculateVisibleTags = () => {
  const ids = Object.keys(envContainerRefs).map(k => Number(k));
  if (!ids.length) return;

  ids.forEach((id) => {
    const container = envContainerRefs[id];
    const tagEls = (envTagRefsMap[id] || []);
    const moreEl = moreTagRefsMap[id];

    if (!container || !tagEls.length) {
      visibleTagCountMap[id] = 0;
      return;
    }

    const containerStyle = window.getComputedStyle(container);
    // 内容区宽度：扣除 padding，再预留 8px 缓冲，避免标签贴到下一列
    const containerWidth = container.clientWidth - parseFloat(containerStyle.paddingLeft || '0') - parseFloat(containerStyle.paddingRight || '0') - 8;

    // 测量每个标签的真实宽度（包含 margin 估算）
    const rawMeasuredWidths = tagEls.map((el: HTMLElement | undefined) => el ? measureElementWidth(el) : 0);
    const measuredWidths = rawMeasuredWidths.slice(0, MAX_VISIBLE_TAGS);
    // 按最坏情况预留 "+X" 的宽度（恒定，不随当前显示的数字变化）
    const measuredMoreWidth = measureMoreTagWidth(moreEl, tagEls.length);

    let totalTagWidth = 0;
    let fitNoPlus = 0;
    for (let i = 0; i < measuredWidths.length && fitNoPlus < MAX_VISIBLE_TAGS; i++) {
      const tagWidth = measuredWidths[i] + 8;
      if (totalTagWidth + tagWidth <= containerWidth) {
        totalTagWidth += tagWidth;
        fitNoPlus++;
      }
      else {
        break;
      }
    }

    // 如果所有标签都能显示或 fitNoPlus 已经能显示所有标签（<= MAX），直接使用 fitNoPlus
    if (fitNoPlus >= tagEls.length) {
      visibleTagCountMap[id] = Math.min(tagEls.length, MAX_VISIBLE_TAGS);
    }
    else {
      // 预留 "+X" 的空间再计算
      totalTagWidth = 0;
      let fitWithPlus = 0;
      for (let i = 0; i < measuredWidths.length && fitWithPlus < MAX_VISIBLE_TAGS; i++) {
        const tagWidth = measuredWidths[i] + 8;
        if (totalTagWidth + tagWidth + measuredMoreWidth <= containerWidth) {
          totalTagWidth += tagWidth;
          fitWithPlus++;
        }
        else {
          break;
        }
      }

      // 若 fitWithPlus 为 0，作为保守策略显示至少 1 个（避免只展示 +X）
      if (fitWithPlus === 0 && tagEls.length > 0) {
        visibleTagCountMap[id] = 1;
      }
      else {
        visibleTagCountMap[id] = Math.min(fitWithPlus, MAX_VISIBLE_TAGS);
      }
    }
  });
};

onMounted(() => {
  pagination.value.limit = calcPageLimit();
  window.addEventListener('resize', handleResize);
  nextTick(() => {
    calculateVisibleTags();
    checkOverflow();
    setupEnvResizeObserver();
  });
  // 字体加载完成后文本/标签宽度会变化，重新测量一次；已加载则立即触发
  if (typeof document !== 'undefined' && 'fonts' in document) {
    document.fonts.ready.then(() => {
      calculateVisibleTags();
      checkOverflow();
    });
  }
});

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize);
  envResizeObserver?.disconnect();
  envResizeObserver = null;
  if (resizeTimer) {
    window.clearTimeout(resizeTimer);
    resizeTimer = null;
  }
  if (filterTimer) {
    window.clearTimeout(filterTimer);
    filterTimer = null;
  }
});
</script>

<style lang="scss" scoped>
.home-container {
  width: 80%;
  min-width: 1200px;
  margin: 0 auto;
  font-size: var(--ag-font-size-base);

  .title-container {
    position: sticky;
    top: 0;
    z-index: 9;
    display: flex;
    justify-content: space-between;
    width: 100%;
    padding: 24px 0;
    background-color: var(--ag-bg-page);

    .left {
      flex: 0 0 60%;
      flex-grow: 1;
      font-size: var(--ag-font-size-xl);
      color: var(--ag-text-primary);
    }
  }

  .filter-select {
    flex-shrink: 0;
    width: 126px;

    :deep(.bk-select-trigger) {
      background-color: var(--ag-bg-surface);
    }

    :deep(.bk-input) {
      padding: 0 10px;
      font-size: var(--ag-font-size-base);
    }

    :deep(.angle-up) {
      width: 24px;
      height: 32px;
      font-size: 24px;
    }

    :deep(.bk-input--text) {
      padding-right: 4px;
    }

    .gateway-prefix {
      display: flex;
      align-items: center;
      color: var(--ag-text-muted);
      background: var(--ag-bg-surface);

      i {
        font-size: var(--ag-font-size-md);
        transform: rotate(90deg);
      }
    }
  }

  .table-container {
    width: 100%;
    min-height: calc(100vh - 192px);

    .table-header {
      position: sticky;
      top: 80px;
      z-index: 990;
      display: flex;
      width: 100%;
      padding: 0 16px 10px;
      color: var(--ag-text-muted);
      background-color: var(--ag-bg-page);
    }

    .table-list {
      padding-right: 2px;

      .table-item {
        display: flex;
        align-items: center;
        width: 100%;
        height: 80px;
        padding: 0 16px;
        margin: 12px 0;
        background: var(--ag-bg-surface);
        border-radius: var(--ag-radius-sm);
        box-shadow: var(--ag-shadow-card);

        .name-logo {
          position: relative;
          flex-shrink: 0;
          width: 48px;
          height: 48px;
          margin-right: 10px;
          font-size: 26px;
          font-weight: 700;
          line-height: 48px;
          color: var(--ag-color-primary);
          text-align: center;
          cursor: pointer;
          background: var(--ag-color-primary-lighter);
          border-radius: var(--ag-radius-md);

          .kind-program {
            position: absolute;
            top: 0;
            left: 0;
            font-size: var(--ag-font-size-xs);
            line-height: 12px;
            color: var(--ag-color-primary);
          }
        }

        .gateway-name {
          display: flex;
          flex-direction: column;
          min-width: 0;
          margin-right: 10px;
          cursor: pointer;

          &:hover {
            .display-name {
              color: var(--ag-color-primary);
            }
          }

          .display-name {
            font-weight: 700;
            line-height: 22px;
            color: var(--ag-text-secondary);
          }

          .gateway-id {
            font-size: var(--ag-font-size-xs);
            line-height: 20px;
            color: var(--ag-text-muted);
          }
        }

        .env {
          padding-right: 8px;
          overflow: hidden;
        }

        .environment-tag,
        .env-tag {
          flex-shrink: 0;
        }

        .environment-tag {
          margin-right: 8px;
        }

        .env-tag {
          min-width: 40px;
        }
      }

      .table-item:nth-of-type(1) {
        margin-top: 0;
      }
    }
  }

  .is-empty-count {
    color: var(--ag-text-disabled);
    cursor: auto;
  }
}

.ag-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  vertical-align: middle;
  border: 1px solid var(--ag-border-color-strong);
  border-radius: var(--ag-radius-full);
}

.success {
  background: var(--ag-color-success-light);
  border: 1px solid #3fc06d;
}

.empty-tips {
  padding: 3px 8px;
  cursor: default;
  background: var(--ag-bg-hover);
  border-radius: var(--ag-radius-sm);

  &:hover {
    background: #d7d9e1 !important;
  }
}

.footer-container {
  position: relative;
  left: 0;
  display: flex;
  flex-flow: column;
  align-items: center;
  height: 50px;
  font-size: var(--ag-font-size-xs);
  line-height: 20px;

  &.empty {
    height: 58px;
    padding-top: 8px;
    background: var(--ag-bg-surface);
  }

  /* 页脚链接由平台配置的 markdown 转换而来，通过 v-bk-xss-html 渲染 */

  .contact :deep(a) {
    color: var(--ag-color-primary);

    &:hover {
      color: #699df4;
    }
  }
}

.gateway-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  height: calc(100vh - 110px);

  &::after {
    width: calc(100% - 48px);
    height: 1px;
    content: ' ';
    background: var(--ag-border-color);
  }

  .create-guide {
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 82px 0;
    background: var(--ag-bg-page);

    .guide-description {
      margin: 12px 0 20px;
      font-size: var(--ag-font-size-base);
      color: #4d4f56e6;
    }
  }

  .work-progress {
    display: flex;
    flex: 1;
    justify-content: center;
    width: 100%;
    padding-top: 86px;
    background: var(--ag-bg-surface);

    .step {
      position: relative;
      display: flex;
      align-items: center;
      padding-left: 12px;
      margin-bottom: 12px;

      &::before {
        position: absolute;
        top: 50%;
        left: 0;
        width: 4px;
        height: 4px;
        content: ' ';
        background: #4d4f56;
        border-radius: var(--ag-radius-sm);
        transform: translateY(-50%);
      }

      .name {
        font-size: var(--ag-font-size-base);
        font-weight: bold;
        color: var(--ag-text-primary);
      }

      .describe {
        font-size: var(--ag-font-size-xs);
        color: var(--ag-text-secondary);

        &.link {
          color: var(--ag-color-primary);
        }
      }
    }
  }
}

.inactive {
  height: 80px;

  .inactive-btn {
    display: none;
  }

  &:hover {
    .inactive-btn {
      display: inline-block;
    }
  }
}

.env {
  position: relative;
  overflow: hidden;
}
</style>
