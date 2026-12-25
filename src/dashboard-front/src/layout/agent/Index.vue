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
      :default-open="collapse"
      navigation-type="left-right"
      @toggle="handleCollapse"
    >
      <template #menu>
        <BkMenu
          :collapse="collapse"
          :opened-keys="openedKeys"
          :active-key="activeMenuKey"
        >
          <template v-for="menu of agentMenu">
            <BkMenuItem
              v-if="menu.enabled"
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
        </BkMenu>
      </template>

      <div class="content-view">
        <ContentHeader
          v-if="!route.meta.customHeader"
          :title="headerTitle"
          :show-back-icon="!!route.meta.showBackIcon"
          back-icon-size="32"
          @back="handleBack"
        />
        <div :class="routerViewWrapperClass">
          <RouterView />
        </div>
      </div>
    </BkNavigation>
  </div>
</template>

<script setup lang="ts">
import { useNavigationLayout } from '@/hooks/use-navigation-layout';
import ContentHeader from '@/layout/components/content-header/Index.vue';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import type { IMenu } from '@/types/common';

const route = useRoute();
const featureFlagStore = useFeatureFlag();

const {
  collapse,
  activeMenuKey,
  headerTitle,
  handleCollapse,
  handleGoPage,
  handleBack,
} = useNavigationLayout({
  // Skill 详情返回市场时恢复搜索词、分类、来源和排序，其余详情态 query 不透传
  backRouteQueryKeys: {
    SkillMarket: ['keyword', 'tag', 'source', 'sort'],
  },
});

const agentMenu = computed<IMenu[]>(() => [
  {
    name: 'McpMarket',
    title: 'MCP',
    icon: 'mcp',
    enabled: true,
  },
  {
    name: 'SkillMarket',
    title: 'Skill',
    icon: 'skill-shichang',
    enabled: featureFlagStore.flags.ENABLE_SKILL,
  },
  {
    name: 'AgentCli',
    title: 'BK-CLI',
    icon: 'cli-tool',
    enabled: featureFlagStore.flags.ENABLE_BK_CLI,
  },
]);

const openedKeys = computed(() => agentMenu.value.map((item: IMenu) => item.name));

const routerViewWrapperClass = computed(() => [
  'default-header-view',
  {
    'show-notice': featureFlagStore.isEnabledNotice,
    'custom-header-view': route.meta.customHeader,
    'is-split-scroll': route.meta.splitScroll,
  },
]);
</script>

<style lang="scss" scoped>
@use '@/styles/navigation-layout' as nav;

.navigation-main {
  @include nav.navigation-main-base;

  :deep(.navigation-container) {
    background-color: var(--ag-bg-page);
  }

  .navigation-main-content {
    @include nav.navigation-content-view;

    .content-view {
      background-color: var(--ag-bg-page);

      .default-header-view {
        // 供内容区（如 Skill 详情分栏滚动）与实际滚动视口保持一致的高度
        --ag-content-view-height: calc(100vh - var(--ag-header-height) - var(--ag-content-header-height));

        height: var(--ag-content-view-height);
        overflow: auto;
        scrollbar-gutter: stable;
        background-color: var(--ag-bg-page);

        // 分栏滚动路由正常不产生页面滚动条，不预留滚动条槽位，避免右侧多出 24px 以外的留白
        &.is-split-scroll {
          scrollbar-gutter: auto;
        }

        &.show-notice {
          --ag-content-view-height: calc(
            100vh - var(--ag-header-height) - var(--ag-content-header-height) - var(--ag-notice-height)
          );

          height: var(--ag-content-view-height);
        }

        &.custom-header-view {
          --ag-content-view-height: calc(100vh - var(--ag-header-height));

          height: var(--ag-content-view-height);

          &.show-notice {
            --ag-content-view-height: calc(100vh - var(--ag-header-height) - var(--ag-notice-height));

            height: var(--ag-content-view-height);
          }
        }
      }
    }
  }
}
</style>
