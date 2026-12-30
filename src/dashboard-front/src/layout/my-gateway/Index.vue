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
  <div class="navigation-main">
    <BkNavigation
      class="navigation-main-content"
      :class="{ 'custom-height-navigation': route.meta?.hideHeaderBorder }"
      default-open
      :need-menu="needMenu"
      navigation-type="left-right"
      @toggle="handleCollapse"
    >
      <!-- 左上角的网关选择器 -->
      <template #side-header>
        <div ref="gatewaySelectContainerRef">
          <BkSelect
            v-show="!isMenuCollapsed"
            :key="gatewaySelectVersion"
            v-model="gatewayId"
            class="gateway-select"
            filterable
            :clearable="false"
            :scroll-height="408"
            :search-placeholder="t('请搜索网关')"
            :popover-options="{
              extCls: 'gateway-select-popover',
            }"
            @change="() => handleGoPage(activeMenuKey)"
            @toggle="isGatewaySelectOpen = $event"
          >
            <template #trigger>
              <div class="px-8px gateway-select-trigger">
                <div
                  class="gateway-selector-prefix gateway-kind-icon"
                  :class="[getGatewayKind.color, getGatewayKind.bgColor]"
                  :style="{ '--gateway-kind-bg-hover': getGatewayKind.hoverBgColor }"
                >
                  <AgIcon
                    v-bk-tooltips="{
                      content: getGatewayKind.name,
                      placement: 'right',
                    }"
                    size="22"
                    class="gateway-kind-icon"
                    :name="getGatewayKind.icon"
                    :class="[getGatewayKind.color, getGatewayKind.bgColor]"
                    :style="{ '--gateway-kind-bg-hover': getGatewayKind.hoverBgColor }"
                  />
                </div>
                <span class="gateway-select-name">{{ getGatewayFullName(selectedGateway) }}</span>
                <BkTag
                  v-if="selectedGateway?.is_deprecated"
                  v-bk-tooltips="{
                    content: selectedGateway.deprecated_note ?? '',
                    placement: 'top',
                    disabled: !selectedGateway.deprecated_note,
                    extCls: 'max-w-360px',
                  }"
                  theme="danger"
                  class="gateway-deprecated-tag"
                >
                  deprecated
                </BkTag>
                <AgIcon
                  name="down-small"
                  class="gateway-select-arrow"
                  :class="{ 'is-open': isGatewaySelectOpen }"
                />
              </div>
            </template>
            <template #extension>
              <div class="m-auto cursor-pointer">
                <div
                  class="flex items-center color-#979ba5"
                  @click.stop="handleCreateGateway"
                >
                  <AgIcon
                    class="mr-8px color-#979ba5 b-rounded-2px"
                    name="plus-circle"
                    size="16"
                  />
                  <span class="text-12px color-#4d4f56">
                    {{ t('新增任务') }}
                  </span>
                </div>
              </div>
            </template>
            <BkOption
              v-for="item of gatewayList"
              :id="item.id"
              :key="item.id"
              :name="getGatewayFullName(item)"
              :class="[{
                'min-h-48px!': hasDistinctDisplayName(item)
              }]"
            >
              <div class="w-full flex items-center justify-between">
                <div class="flex min-w-0 flex-1 items-center">
                  <BkPopover
                    placement="right"
                    :content="getKindInfo(item.kind).name"
                    :popover-delay="0"
                  >
                    <AgIcon
                      :name="getKindInfo(item.kind).icon"
                      size="20"
                      class="mr-8px b-rounded-2px gateway-kind-icon"
                      :class="[getKindInfo(item.kind).color, getKindInfo(item.kind).bgColor]"
                      :style="{ '--gateway-kind-bg-hover': getKindInfo(item.kind).hoverBgColor }"
                    />
                  </BkPopover>
                  <div class="flex min-w-0 items-start">
                    <div
                      v-bk-tooltips="{
                        placement: 'right',
                        content: getGatewayFullName(item),
                        disabled: !nameOverflowMap.get(item.id),
                      }"
                      class="min-w-0 max-w-178px flex flex-col color-#4d4f56 break-all"
                      @mouseenter="handleNameMouseEnter($event, item)"
                    >
                      <span class="truncate">{{ getGatewayDisplayName(item) }}</span>
                      <span
                        v-if="hasDistinctDisplayName(item)"
                        class="truncate text-12px color-#979ba5"
                      >
                        {{ item.name }}
                      </span>
                    </div>
                    <BkTag
                      v-if="item.is_deprecated"
                      v-bk-tooltips="{
                        content: item.deprecated_note ?? '',
                        placement: 'top',
                        disabled: !item.deprecated_note,
                        extCls: 'max-w-360px',
                      }"
                      theme="danger"
                      class="ml-4px shrink-0"
                    >
                      deprecated
                    </BkTag>
                  </div>
                </div>
                <BkTag
                  v-if="!item.status || gatewayStore?.currentGateway?.status === 0 && gatewayId === item.id"
                >
                  {{ t('已停用') }}
                </BkTag>
              </div>
            </BkOption>
          </BkSelect>
        </div>
      </template>
      <template #menu>
        <BkMenu
          :collapse="isMenuCollapsed"
          :opened-keys="openedKeys"
          :active-key="activeMenuKey"
          :unique-open="false"
        >
          <template v-for="menu in visibleMenuList">
            <template v-if="menu.enabled">
              <template v-if="menu.children?.length">
                <BkSubmenu
                  :key="menu.name"
                  :title="menu.title"
                >
                  <template #icon>
                    <AgIcon
                      :name="menu.icon || ''"
                      size="18"
                    />
                  </template>
                  <template #title>
                    {{ menu.title }}
                    <BkBadge
                      v-if="hasSubmenuPending(menu.name)"
                      dot
                      theme="danger"
                    />
                  </template>
                  <template v-for="child in menu.children">
                    <BkMenuItem
                      v-if="child.enabled && !(child.hideInProgrammable && isProgrammableGateway)"
                      :key="child.name"
                      @click.stop="() => handleGoPage(child.name)"
                    >
                      <span
                        v-bk-tooltips="{
                          content: child.title,
                          disabled: !menuTitleOverflowMap[child.name],
                        }"
                        class="min-w-0 truncate"
                        @mouseenter="handleMenuTitleMouseEnter($event, child.name)"
                      >{{ child.title }}</span>
                      <BkBadge
                        v-if="getMenuItemPendingCount(child.name) > 0"
                        :count="getMenuItemPendingCount(child.name)"
                        theme="danger"
                      />
                    </BkMenuItem>
                  </template>
                </BkSubmenu>
              </template>
              <template v-else>
                <BkMenuItem
                  v-if="!(menu.hideInProgrammable && isProgrammableGateway)"
                  :key="menu.name"
                  @click.stop="() => handleGoPage(menu.name)"
                >
                  <template #icon>
                    <AgIcon
                      :name="menu.icon || ''"
                      size="18"
                    />
                  </template>
                  {{ menu.title }}
                </BkMenuItem>
              </template>
            </template>
          </template>
        </BkMenu>
      </template>
      <div class="content-view">
        <ContentHeader
          v-if="!route.meta.customHeader"
          :title="headerTitle"
          :show-back-icon="!!route.meta.showBackIcon"
          back-icon-size="32"
          @back="handleBack"
        >
          <div
            v-if="route.meta.showPageName && pageName"
            class="title-name"
          >
            <span />
            <div class="name">
              {{ pageName }}
            </div>
          </div>
        </ContentHeader>
        <div :class="routerViewWrapperClass">
          <RouterView
            :key="(route.params.id as string)"
            :gateway-id="Number(route.params.id)"
          />
        </div>
      </div>
    </BkNavigation>
    <!-- 1.13 版本升级提示 -->
    <V113ReleaseNoteDialog ref="version113UpdateNoticeRef" />
  </div>
</template>

<script setup lang="ts">
import { openExternalLink } from '@/utils/safe-open';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { useGatewayRoleStore } from '@/stores/useGatewayRole';
import { usePermission } from '@/stores/usePermission';
import { useStage } from '@/stores/useStage';
import { useUserInfo } from '@/stores/useUserInfo';
import { getGatewayList } from '@/services/source/gateway/gateway';
import { getStageList } from '@/services/source/gateway/stage';
import { getPermissionApplyList } from '@/services/source/gateway/permission';
import { getMcpAppPermissionApplyPendingCount } from '@/services/source/gateway/mcp-server/permission';
import type { IExtractListApiResults } from '@/services/types/utils';
import ContentHeader from '@/layout/components/content-header/Index.vue';
import type { IMenu } from '@/types/common';
import V113ReleaseNoteDialog from './components/V113ReleaseNoteDialog.vue';
import { useGatewayRole } from '@/hooks/use-gateway-role';
import { useNavigationLayout } from '@/hooks/use-navigation-layout';
import { URL_FILTER_KEYS } from '@/views/resource-management/settings/use-resource-filters';
import { canAccessByRole } from '@/utils/gateway-permission';
import { isGatewayNavigationPending } from '@/router/gateway-role-guard';
import { getGatewayErrorRoute } from '@/utils/gateway-access-error';
import { getGatewayDisplayName, getGatewayFullName, hasDistinctDisplayName } from '@/utils/gateway-name';

type GatewayItemType = IExtractListApiResults<typeof getGatewayList>;
type PendingCountKey = 'count' | 'mcpCount';

const { t } = useI18n();
const route = useRoute();
const router = useRouter();

const gatewayStore = useGateway();
const featureFlagStore = useFeatureFlag();
const permissionStore = usePermission();
const stageStore = useStage();
const roleStore = useGatewayRoleStore();
const userStore = useUserInfo();
const { currentRole, roleStatus, roleError, canAccess } = useGatewayRole();
// 标题和菜单键由本布局按 AI 网关口径单独维护，不再依赖 hook watcher 与本地 watcher 的注册顺序
const activeMenuKey = ref('');
const headerTitle = ref('');
const {
  collapse: isMenuCollapsed,
  handleCollapse,
  handleBack,
} = useNavigationLayout({
  defaultCollapse: false,
  backRouteQueryKeys: {
    ResourceSetting: URL_FILTER_KEYS,
  },
});

const gatewayList = ref<GatewayItemType[]>([]);
// 网关名称是否溢出（用于决定是否显示 tooltip）
const nameOverflowMap = ref(new Map<number, boolean>());
const gatewaySelectContainerRef = useTemplateRef<HTMLElement>('gatewaySelectContainerRef');
const openedKeys = ref<string[]>(['StageManagement', 'ResourceManagement']);
const needMenu = ref(true);
const pageName = ref('');
// 当前网关Id
const gatewayId = ref(0);
// 选择器内部会缓存选中项文案，列表数据变更后通过变更 key 重建，确保展示最新名称
const gatewaySelectVersion = ref(0);
const isGatewaySelectOpen = ref(false);

const version113UpdateNoticeRef = useTemplateRef('version113UpdateNoticeRef');

const isShowNoticeAlert = computed(() => featureFlagStore.isEnabledNotice);
const isAIGateway = computed(() => gatewayStore.isAIGateway);
const isProgrammableGateway = computed(() => gatewayStore.isProgrammableGateway);
// 只稳定当前网关的菜单展示；请求完成、身份变化或角色失效后立即采用新状态。
// 页面访问与操作权限仍使用 currentRole，由守卫等待最新角色后决定是否放行。
const menuRole = computed(() => {
  const state = roleStore.roles[Number(route.params.id)];
  return state?.status === 'loading' ? state.previousRole ?? '' : currentRole.value;
});
const menuList = computed<IMenu[]>(() => [
  {
    name: 'StageManagement',
    enabled: true,
    title: t('环境管理'),
    icon: 'setting',
    permission: 'stage',
    children: [
      {
        name: 'StageOverview',
        enabled: true,
        title: t('环境概览'),
        permission: 'stage',
      },
      {
        name: 'StageReleaseRecord',
        enabled: true,
        title: t('发布记录'),
        permission: 'stage',
      },
    ],
  },
  {
    name: 'BackendService',
    enabled: true,
    title: t('后端服务'),
    icon: 'backend',
    permission: 'backend',
  },
  {
    name: 'ModelService',
    title: t('模型服务'),
    icon: 'cube-1',
    enabled: isAIGateway.value,
    permission: 'model',
  },
  {
    name: 'ResourceManagement',
    enabled: true,
    title: t('资源管理'),
    icon: 'resources',
    permission: 'resource',
    children: [
      {
        name: 'ResourceSetting',
        enabled: true,
        title: t('资源配置'),
        // 是否在可编程网关中隐藏
        hideInProgrammable: true,
        permission: 'resource',
      },
      {
        name: 'ResourceVersion',
        enabled: true,
        title: t('资源版本'),
        permission: 'resource',
      },
    ],
  },
  {
    name: 'PermissionManage',
    enabled: true,
    title: t('权限管理'),
    icon: 'permission-2',
    permission: 'permission',
    children: [
      {
        name: 'PermissionApply',
        enabled: true,
        title: t('权限审批'),
        permission: 'permission',
      },
      {
        name: 'PermissionApp',
        enabled: true,
        title: t('应用权限'),
        permission: 'permission',
      },
    ],
  },
  {
    name: 'apigwOperatingData',
    enabled: featureFlagStore.flags.ENABLE_RUN_DATA,
    title: t('运行数据'),
    icon: 'keguancexing',
    permission: 'runtime',
    children: [
      {
        name: 'AccessLog',
        enabled: true,
        title: t('流水日志'),
        permission: 'runtime',
      },
      {
        name: 'Dashboard',
        enabled: featureFlagStore.flags.ENABLE_RUN_DATA_METRICS,
        title: t('仪表盘'),
        permission: 'runtime',
      },
      {
        name: 'Report',
        enabled: featureFlagStore.flags.ENABLE_RUN_DATA_METRICS,
        title: t('统计报表'),
        permission: 'runtime',
      },
    ],
  },
  {
    name: 'MonitorAlarm',
    title: t('监控告警'),
    icon: 'warning',
    enabled: featureFlagStore.flags.ENABLE_MONITOR,
    children: [
      {
        name: 'MonitorAlarmStrategy',
        title: t('告警策略'),
        enabled: true,
        permission: 'alarm-strategy',
      },
      {
        name: 'MonitorAlarmHistory',
        title: t('告警记录'),
        enabled: true,
        permission: 'alarm-history',
      },
    ],
  },
  {
    name: 'OnlineDebugging',
    enabled: true,
    title: t('在线调试'),
    icon: 'debugging',
    permission: 'debug',
  },
  {
    name: 'MCP',
    title: 'MCP',
    icon: 'mcp',
    enabled: true,
    children: [
      {
        name: 'MCPServer',
        enabled: true,
        title: 'MCP Server',
        permission: 'mcp-server',
      },
      {
        name: 'MCPServerPermission',
        title: t('MCP 权限管理'),
        enabled: true,
        permission: 'mcp-perm',
      },
      {
        name: 'MCPServerObservability',
        title: t('可观测'),
        enabled: featureFlagStore.flags.ENABLE_MCP_SERVER_OBSERVABILITY,
        permission: 'mcp-obs',
      },
      {
        name: 'McpSkill',
        title: 'Skill',
        enabled: featureFlagStore.flags.ENABLE_SKILL,
        permission: 'mcp-skill',
      },
    ],
  },
  {
    name: 'GatewaySettings',
    enabled: true,
    title: t('网关设置'),
    icon: 'gateway-settings',
    children: [
      {
        name: 'BasicInfo',
        enabled: true,
        title: t('基本信息'),
        permission: 'basic-view',
      },
      {
        name: 'MemberManagement',
        enabled: true,
        title: t('成员管理'),
        permission: 'member',
      },
      {
        name: 'AuditLog',
        enabled: true,
        title: t('操作记录'),
        permission: 'audit',
      },
    ],
  },
]);

const visibleMenuList = computed(() => menuList.value
  .map((menu) => {
    if (!menu.children?.length) {
      return menu;
    }
    return {
      ...menu,
      children: menu.children.filter(child => isMenuVisible(child)),
    };
  })
  .filter((menu) => {
    if (menu.children) {
      return menu.enabled && menu.children.length > 0;
    }
    return isMenuVisible(menu);
  }));

// 表格需要兼容的页面模块
const needBkuiTablePage = computed(() => {
  return [
    'BackendService',
    'ModelService',
    'McpSkill',
    'PermissionApply',
    'PermissionRecord',
    'PermissionApp',
    'AuditLog',
    'MonitorAlarmStrategy',
    'MonitorAlarmHistory',
    'MemberManagement',
  ];
});

const routerViewWrapperClass = computed(() => {
  const initClass = 'default-header-view';
  const displayBkuiTable = needBkuiTablePage.value.includes(route.name as string) ? 'is-overflow-hidden' : '';
  if (route.meta.customHeader) {
    return `custom-header-view ${displayBkuiTable}`;
  }
  if (stageStore.getNotUpdatedStages?.length > 0 && isShowNoticeAlert.value) {
    return `${initClass} has-stage-bar-and-notice ${displayBkuiTable}`;
  }
  if (isShowNoticeAlert.value) {
    return `${initClass} show-notice ${displayBkuiTable}`;
  }
  if (stageStore.getNotUpdatedStages?.length > 0 || isShowNoticeAlert.value) {
    return `${initClass} has-stage-bar`;
  }
  return `${initClass} ${displayBkuiTable}`;
});

const getKindInfo = (kind?: number | null) => {
  if (kind === 1) {
    return {
      icon: 'wangguanleixing-biancheng',
      name: t('可编程网关'),
      color: 'color-#0e3377',
      bgColor: 'bg-#e2e6ee',
      hoverBgColor: '#bdc2ce',
    };
  }

  if (kind === 2) {
    return {
      icon: 'wangguanleixing-ai',
      name: t('AI 网关'),
      color: 'color-#6228ff',
      bgColor: 'bg-#ece5ff',
      hoverBgColor: '#d6c7ff',
    };
  }

  return {
    icon: 'wangguanleixing-wangguan',
    name: t('API 网关'),
    color: 'color-#3a84ff',
    bgColor: 'bg-#cddffe',
    hoverBgColor: '#a3c5fd',
  };
};

// 左上角前缀图标跟随当前选中网关的类型
const getGatewayKind = computed(() => getKindInfo(gatewayStore.currentGateway?.kind));
// 当前选中的网关：优先取列表项，列表尚未加载或缺少当前网关时回退到守卫已加载的网关详情
const selectedGateway = computed(() => {
  const current = gatewayStore.currentGateway;
  return gatewayList.value.find(item => item.id === gatewayId.value)
    ?? (current?.id === gatewayId.value ? current : undefined);
});

const setBreadcrumbTitle = (payload: typeof route) => {
  const { title, aiTitle = '', standardTitle = '' } = payload?.meta ?? {};
  if (isAIGateway.value && aiTitle) {
    headerTitle.value = (payload.query?.kind === 'ai' ? aiTitle as string : standardTitle as string) ?? '';
  }
  else {
    headerTitle.value = (title as string) ?? '';
  }
};

const handleNameMouseEnter = (e: MouseEvent, item: GatewayItemType) => {
  const el = e.currentTarget as HTMLElement;
  // 省略号作用在内部两个 .truncate 子元素上，父容器自身不会溢出，需要分别测量子元素
  const isOverflow = Array
    .from(el.querySelectorAll<HTMLElement>('.truncate'))
    .some(span => span.scrollWidth > span.clientWidth);
  nameOverflowMap.value.clear();
  nameOverflowMap.value.set(item.id, isOverflow);
};

// 检查网关下的环境 schema 版本
const checkStageVersion = async (id: number) => {
  const stageList = await getStageList(id);
  if (id === Number(route.params.id) && canAccess('stage')
    && stageList.some(item => item.status === 1 && item.resource_version?.schema_version === '1.0')) {
    version113UpdateNoticeRef.value?.show();
  }
};

// 监听当前路由
watch(
  [
    () => route.meta,
    () => route.params,
    () => route.name,
  ],
  () => {
    activeMenuKey.value = (route.meta?.matchRoute || route.name) as string;
    gatewayId.value = Number(route.params.id || 0);
    // 网关详情与角色已由路由守卫加载，布局不再重复请求。
    // 设置面包屑标题
    setBreadcrumbTitle(route);

    // 设置一下默认展开的菜单项
    for (let i = 0; i < menuList.value.length; i++) {
      const item = menuList.value[i];
      const menuItem = item.children?.find(child => child.name === activeMenuKey.value);
      if (menuItem) {
        openedKeys.value.push(item.name);
      }
    }
  },
  {
    immediate: true,
    deep: true,
  },
);

watch(
  () => gatewayStore.currentGateway,
  (newGateway) => {
    // 仅当网关数据存在，并且和当前页面网关id一致，才刷新标题
    if (newGateway && newGateway?.id === gatewayId.value) {
      setBreadcrumbTitle(route);
    }
    // 基本信息保存后会刷新详情，这里同步左上角选择器中的网关名称
    if (newGateway?.id) {
      syncGatewayListItem(newGateway);
    }
  },
  { flush: 'post' },
);

// 身份变化后由布局补载当前网关；导航中的角色校验与缓存刷新仍交给守卫。
const refreshCurrentGateway = async () => {
  const currentRoute = router.currentRoute.value;
  const id = Number(currentRoute.params.id);
  if (
    !Number.isSafeInteger(id)
    || id <= 0
    || !userStore.info.username
    || currentRoute.meta.skipRoleCheck
    || isGatewayNavigationPending(router)
  ) {
    return;
  }
  try {
    const role = await roleStore.fetchGatewayRole(id);
    if (role && currentRoute === router.currentRoute.value && !isGatewayNavigationPending(router)) {
      await gatewayStore.ensureGatewayDetail(id);
    }
  }
  catch (error) {
    // 角色错误由下面的 watcher 统一处理；这里仅补上详情失败，且不能影响新导航。
    if (roleStatus.value !== 'error' && currentRoute === router.currentRoute.value
      && !isGatewayNavigationPending(router)) {
      await router.replace(getGatewayErrorRoute(error, id, currentRoute.fullPath));
    }
  }
};

watch(
  [() => userStore.info.username, () => userStore.info.tenant_id],
  (_identity, previousIdentity) => {
    if (previousIdentity.length) {
      // 详情同样属于旧身份的上下文，不能在重新登录后继续命中缓存。
      gatewayStore.clearCurrentGateway();
    }
    // 复用守卫已加载/正在加载的结果，也不自动重试失败请求。
    if (roleStatus.value !== 'idle') {
      return;
    }
    void refreshCurrentGateway();
  },
  // 覆盖守卫完成后、布局挂载前发生身份变化的情况。
  { immediate: true },
);

// 兜底防线：覆盖停留在页面上时角色被变更（如成员管理中移除了自己的角色）的场景
watch(
  [
    currentRole,
    roleStatus,
    () => route.meta.permission,
    () => route.params.id,
  ],
  () => {
    if (
      !route.params.id
      || route.meta.skipRoleCheck
      || isGatewayNavigationPending(router)
      || !['ready', 'error'].includes(roleStatus.value)
    ) {
      return;
    }
    if (roleStatus.value === 'error') {
      router.replace(getGatewayErrorRoute(roleError.value, Number(route.params.id), route.fullPath));
      return;
    }
    if (!canAccess(route.meta.permission)) {
      router.replace({
        name: 'GatewayNotFound',
        params: { id: route.params.id },
      });
    }
  },
);

const getGatewayData = async () => {
  const response = await getGatewayList({ limit: 10000 });
  gatewayList.value = response.results || [];
};

type SyncableGatewayFields = Partial<Pick<
  GatewayItemType,
  'name' | 'display_name' | 'status' | 'is_deprecated' | 'deprecated_note'
>> & {
  id?: number
  kind?: number | null
};

// 网关基础信息（如展示名、弃用标记）修改成功后同步选择器列表，避免仍展示旧状态
const syncGatewayListItem = (gateway: SyncableGatewayFields) => {
  if (!gateway.id) {
    return;
  }
  const item = gatewayList.value.find(listItem => listItem.id === gateway.id);
  if (!item) {
    return;
  }
  let isChanged = false;
  if (gateway.name !== undefined && item.name !== gateway.name) {
    item.name = gateway.name;
    isChanged = true;
  }
  if (gateway.display_name !== undefined && item.display_name !== gateway.display_name) {
    item.display_name = gateway.display_name;
    isChanged = true;
  }
  if (gateway.kind !== undefined && gateway.kind !== null && item.kind !== gateway.kind) {
    item.kind = gateway.kind;
    isChanged = true;
  }
  if (gateway.status !== undefined && item.status !== gateway.status) {
    item.status = gateway.status;
    isChanged = true;
  }
  if (gateway.is_deprecated !== undefined && item.is_deprecated !== gateway.is_deprecated) {
    item.is_deprecated = gateway.is_deprecated;
    isChanged = true;
  }
  if (gateway.deprecated_note !== undefined && item.deprecated_note !== gateway.deprecated_note) {
    item.deprecated_note = gateway.deprecated_note;
    isChanged = true;
  }
  if (isChanged) {
    // 替换数组引用并重建选择器，驱动下拉选项重新渲染；同时复位展开态，避免箭头保持旋转但下拉已关闭
    gatewayList.value = [...gatewayList.value];
    gatewaySelectVersion.value += 1;
    isGatewaySelectOpen.value = false;
  }
};

// 待审批数量请求的批次序号：切换网关/角色后仅允许最新一批请求回写 store，旧响应直接丢弃
let pendingCountBatchId = 0;
// 组件卸载后不再回写全局 store
let isLayoutUnmounted = false;
onUnmounted(() => {
  isLayoutUnmounted = true;
});

// 获取权限审批的数量
const getPermissionData = async (id: number) => {
  const batchId = pendingCountBatchId;
  const res = await getPermissionApplyList(
    id,
    {
      offset: 0,
      limit: 10,
    },
  );
  if (isLayoutUnmounted || batchId !== pendingCountBatchId) {
    return;
  }
  if (id === Number(route.params.id) && canAccess('permission')) {
    permissionStore.setCount(res.count);
  }
};

// 获取 MCP 权限管理的待审批数量
const getMcpPermissionData = async (id: number) => {
  const batchId = pendingCountBatchId;
  const res = await getMcpAppPermissionApplyPendingCount(id);
  if (isLayoutUnmounted || batchId !== pendingCountBatchId) {
    return;
  }
  if (id === Number(route.params.id) && canAccess('mcp-perm')) {
    permissionStore.setMcpCount(res?.count ?? 0);
  }
};

// 菜单名 -> 全局待审批数量字段的映射，新增菜单时在此登记
const menuItemPendingCountKeyMap: Record<string, PendingCountKey> = {
  PermissionApply: 'count',
  MCPServerPermission: 'mcpCount',
};

const submenuPendingCountKeyMap: Record<string, PendingCountKey> = {
  PermissionManage: 'count',
  MCP: 'mcpCount',
};

// 子菜单项上的待审批数量
const getMenuItemPendingCount = (name: string) => {
  const key = menuItemPendingCountKeyMap[name];
  return key ? permissionStore[key] : 0;
};

// 子菜单标题是否溢出（溢出时 hover 展示 tooltip）
const menuTitleOverflowMap = reactive<Record<string, boolean>>({});

const handleMenuTitleMouseEnter = (e: MouseEvent, name: string) => {
  const el = e.currentTarget as HTMLElement;
  menuTitleOverflowMap[name] = el.scrollWidth > el.clientWidth;
};

// 子菜单收起时，父级菜单展示红点提示
const hasSubmenuPending = (name: string) => {
  const key = submenuPendingCountKeyMap[name];
  return Boolean(key && permissionStore[key] > 0);
};

// 附加数据只能在目标网关角色就绪后查询，运营者不调用管理员的环境接口。
watch(
  [() => route.params.id, currentRole, roleStatus],
  () => {
    pendingCountBatchId += 1;
    permissionStore.setCount(0);
    permissionStore.setMcpCount(0);
    const id = Number(route.params.id);
    if (!Number.isSafeInteger(id) || id <= 0 || roleStatus.value !== 'ready') {
      return;
    }
    const requests: Promise<void>[] = [];
    if (canAccess('stage')) {
      requests.push(checkStageVersion(id));
    }
    if (canAccess('permission')) {
      requests.push(getPermissionData(id));
    }
    if (canAccess('mcp-perm')) {
      requests.push(getMcpPermissionData(id));
    }
    Promise.all(requests).catch(() => {
      // 附加数据失败不影响导航，错误由统一 HTTP 封装提示。
    });
  },
  { immediate: true },
);

const isMenuVisible = (menu: IMenu) => {
  if (!menu.enabled) {
    return false;
  }
  if (menu.hideInProgrammable && isProgrammableGateway.value) {
    return false;
  }
  return canAccessByRole(menuRole.value, menu.permission);
};

const handleGoPage = async (routeName: string) => {
  const targetGatewayId = gatewayId.value;
  const gatewayData = gatewayList.value.find(item => item.id === targetGatewayId);
  // 网关类型也会影响菜单可用性；不可用的菜单使用既有落点或基本信息。
  let nextRouteName = routeName;
  if (routeName === 'ResourceSetting' && gatewayData?.kind === 1) {
    nextRouteName = 'StageOverview';
  }
  if ((routeName === 'ModelService' && gatewayData?.kind !== 2)
    || ['GatewayNotFound', 'GatewayLoadError'].includes(routeName)) {
    nextRouteName = 'BasicInfo';
  }
  // 不能用当前网关角色判断目标网关权限；先保留菜单，再由守卫查询目标角色并决定是否回退。
  if (targetGatewayId !== Number(route.params.id)) {
    try {
      await router.push({
        name: nextRouteName,
        params: { id: targetGatewayId },
      });
    }
    finally {
      // 导航可能被取消，选择器始终跟随实际生效的路由；不提前修改全局 apigwId。
      gatewayId.value = Number(route.params.id);
    }
    return;
  }
  // 刷新期间仍可选择菜单；保留点击目标，由守卫等待角色结果，避免用暂时为空的角色误回退。
  await router.push({
    name: nextRouteName,
    params: { id: gatewayId.value },
  });
};

const handleCreateGateway = () => {
  const routeData = router.resolve({ name: 'CreateGateway' });
  openExternalLink(routeData.href, '_blank');
};

onMounted(() => {
  getGatewayData();
});
</script>

<style lang="scss" scoped>
@use '@/styles/navigation-layout' as nav;

.navigation-main {
  @include nav.navigation-main-base(false);

  :deep(.navigation-nav) {
    .nav-slider {
      .bk-navigation-title {
        flex-basis: 51px !important;
        padding: 0 8px;
      }
    }

    .bk-menu {
      .bk-menu-item {
        .item-icon {
          .default-icon {
            background-color: var(--ag-border-color-strong);
          }
        }

        &.is-active {
          .item-icon {
            .default-icon {
              background-color: var(--ag-color-primary);
            }
          }
        }
      }
    }

    .submenu-header {
      position: relative;

      .submenu-header-content {
        .bk-badge-main {
          position: relative;
          top: -6px;
          left: 4px;
          vertical-align: top;

          .bk-badge {
            width: 6px;
            min-width: 6px;
            height: 6px;
            background-color: var(--ag-color-danger-hover);
          }
        }
      }
    }

    .submenu-list {
      .bk-menu-item {
        .item-content {
          position: relative;
          display: flex;
          align-items: center;
          min-width: 0;
          overflow: hidden;

          .bk-badge-main {
            display: inline-flex;
            flex-shrink: 0;
            align-items: center;
            margin-left: 6px;
            line-height: 1;

            .bk-badge {
              display: inline-flex;
              align-items: center;
              justify-content: center;
              min-width: 14px;
              height: 14px;
              padding: 0 3px;
              font-size: var(--ag-font-size-xs);
              line-height: 1;
              background-color: var(--ag-color-danger-hover);
              border: none;
            }
          }
        }
      }
    }

    .submenu-header-icon {
      color: var(--ag-text-muted);
    }

    .submenu-header-content {
      color: var(--ag-text-secondary);
    }

    .submenu-header-collapse {
      width: 22px;
      font-size: 22px;
    }

    .bk-menu-submenu .submenu-header.is-collapse {
      color: var(--ag-color-primary);
      background: rgb(225 236 255);

      .submenu-header-icon {
        color: var(--ag-color-primary);
      }
    }
  }

  .navigation-main-content {
    @include nav.navigation-content-view;

    border: 1px solid #ddd;

    .content-view {
      padding-top: 0;

      .title-name {
        display: flex;
        align-items: center;
        margin-left: 8px;

        span {
          width: 1px;
          height: 14px;
          margin-right: 8px;
          background: var(--ag-border-color);
        }

        .name {
          font-size: var(--ag-font-size-base);
          color: var(--ag-text-muted);
        }
      }

      .default-header-view {
        // 供内容区（如 Skill 详情分栏滚动）与实际滚动视口保持一致的高度
        --ag-content-view-height: calc(100vh - 105px);

        height: var(--ag-content-view-height);
        overflow: hidden auto;

        &.has-stage-bar {
          --ag-content-view-height: calc(100vh - 147px);

          height: var(--ag-content-view-height);
        }

        &.show-notice {
          --ag-content-view-height: calc(100vh - 145px);

          height: var(--ag-content-view-height);
        }

        &.has-stage-bar-and-notice {
          --ag-content-view-height: calc(100vh - 187px);

          height: var(--ag-content-view-height);
        }
      }

      .is-overflow-hidden {
        overflow-y: hidden;

        :deep(.bk-table-body) {
          &.bk-scrollbar {
            .bk__rail-x,
            .bk__rail-y {
              display: none !important;
            }
          }
        }
      }
    }
  }
}

:deep(.gateway-select) {
  box-sizing: border-box;
  width: 240px;
  height: 32px;
  border: 1px solid transparent;
  border-radius: var(--ag-radius-sm);

  .bk-select-trigger {
    display: flex;
    height: 100%;
  }

  .gateway-select-trigger {
    box-sizing: border-box;
    display: flex;
    align-items: center;
    width: 100%;
    height: 100%;
    background-color: var(--ag-bg-hover);
    border-radius: var(--ag-radius-sm);

    &:hover {
      background-color: var(--ag-bg-muted);
    }

    .gateway-selector-prefix {
      display: flex;
      flex: none;
      align-items: center;
      justify-content: center;
      margin-right: 6px;
      border-radius: var(--ag-radius-sm);
    }

    .gateway-select-name {
      flex: 0 1 auto;
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
      color: var(--ag-text-secondary);
      white-space: nowrap;
    }

    .gateway-deprecated-tag {
      flex: none;
      margin-left: 4px;
    }

    .gateway-select-arrow {
      flex: none;
      margin-left: auto;
      font-size: var(--ag-font-size-xl) !important;
      color: var(--ag-text-muted);
      transition: transform var(--ag-transition-slow);

      &.is-open {
        transform: rotate(180deg);
      }
    }
  }

  &:hover {
    .gateway-kind-icon {
      background-color: var(--gateway-kind-bg-hover);
    }
  }

  &.is-focus {
    border-color: #699df4;
  }
}
</style>

<!-- eslint-disable-next-line vue/enforce-style-attribute -- 覆盖挂载在 body 下的网关选择器弹层样式 -->
<style lang="scss">
.bk-popover.bk-pop2-content.gateway-select-popover .bk-select-content-wrapper {
  .bk-select-option {
    padding: 0 8px;

    &.is-hover,
    &.is-selected,
    &:hover {
      background-color: var(--ag-bg-hover);

      .gateway-kind-icon {
        background-color: var(--gateway-kind-bg-hover);
      }
    }
  }

  .bk-select-extension {
    height: 32px;
  }
}
</style>
