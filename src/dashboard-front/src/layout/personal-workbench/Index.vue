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
  <div class="navigation-main">
    <BkNavigation
      class="navigation-main-content"
      navigation-type="left-right"
      :default-open="collapse"
      :class="{ 'custom-height-navigation': route.meta?.hideHeaderBorder }"
      @toggle="handleCollapse"
    >
      <template #menu>
        <BkMenu
          :collapse="collapse"
          :opened-keys="openedKeys"
          :active-key="activeMenuKey"
        >
          <BkMenuGroup
            v-for="menu of personalWorkbenchMenu"
            :key="menu.name"
            :fold-name="menu.name"
            :name="menu.title"
          >
            <template v-if="menu.enabled && menu.children?.length">
              <BkMenuItem
                v-for="subMenu of menu.children"
                :key="subMenu.name"
                @click.stop="() => handleGoPage(subMenu.name)"
              >
                <template #icon>
                  <AgIcon
                    :name="subMenu.icon || ''"
                    size="18"
                  />
                </template>
                {{ subMenu.title }}
                <BkBadge
                  v-if="['MyPending'].includes(subMenu.name) && pendingCount > 0"
                  :count="pendingCount"
                  theme="danger"
                  class="menu-icon-badge"
                />
              </BkMenuItem>
            </template>
          </BkMenuGroup>
        </BkMenu>
      </template>

      <div class="content-view">
        <ContentHeader
          v-if="!route.meta.customHeader"
          class="border-none! content-header-compact"
          :title="headerTitle"
          :show-back-icon="!!route.meta.showBackIcon"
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
import { storeToRefs } from 'pinia';
import { t } from '@/locales';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { usePersonalWorkbench } from '@/stores/usePersonalWorkbench';
import { useNavigationLayout } from '@/hooks/use-navigation-layout';
import type { IMenu } from '@/types/common';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import ContentHeader from '@/layout/components/content-header/Index.vue';

const route = useRoute();
const featureFlagStore = useFeatureFlag();
const personalWorkbenchStore = usePersonalWorkbench();
const { pendingCount, isExistPending } = storeToRefs(personalWorkbenchStore);
const { getMyPendingData, resetPersonalWorkbenchTab } = personalWorkbenchStore;

const {
  collapse,
  activeMenuKey,
  headerTitle,
  handleCollapse,
  handleGoPage,
  handleBack,
} = useNavigationLayout({
  onRouteMetaChange: () => {
    resetPersonalWorkbenchTab();
    // 更新了个人工作台内的审批，查询网关和mcp是否还存在待办的审批
    if (isExistPending.value) {
      getMyPendingData();
    }
  },
});

const personalWorkbenchMenu = computed<IMenu[]>(() => [
  {
    name: 'ApplicationDeveloper',
    title: t('应用开发者'),
    icon: '',
    enabled: true,
    children: [
      {
        name: 'MyApply',
        title: t('我的申请'),
        icon: 'my-application',
        enabled: true,
      },
    ],
  },
  {
    name: 'GatewayAdministrator',
    title: t('网关管理员'),
    icon: '',
    enabled: true,
    children: [
      {
        name: 'MyPending',
        title: t('我的待办'),
        icon: 'pending',
        enabled: true,
      },
      {
        name: 'MyHandled',
        title: t('我的已办'),
        icon: 'done',
        enabled: true,
      },
    ],
  },
]);

const openedKeys = computed(() => personalWorkbenchMenu.value.map((menu: IMenu) => menu.name));
const isShowNoticeAlert = computed(() => featureFlagStore.isEnabledNotice);
const routerViewWrapperClass = computed(() => {
  const initClass = 'default-header-view';
  if (route.meta.customHeader) {
    return 'custom-header-view';
  }
  if (isShowNoticeAlert.value) {
    return `${initClass} show-notice`;
  }
  return `${initClass}`;
});
</script>

<style lang="scss" scoped>
@use '@/styles/navigation-layout' as nav;

.navigation-main {
  @include nav.navigation-main-base;

  :deep(.navigation-nav) {
    .nav-slider {
      .nav-slider-list {
        padding-top: 4px;

        .menu-icon-badge {
          margin-left: 4px !important;
          vertical-align: middle;

          .bk-badge.bk-danger {
            min-width: 16px;
            height: 16px;
            padding: 0 6px;
            font-size: var(--ag-font-size-xs);
            line-height: 16px;
            color: var(--ag-text-inverse);
            text-align: center;
            background-color: var(--ag-color-danger-hover);
            border: none;
            border-radius: var(--ag-radius-lg);
          }
        }
      }
    }

    .bk-menu {
      .bk-menu-group {
        .group-name {
          margin: 0 22px;
          color: #7f889b;
        }

        .bk-menu-item {
          .item-icon {
            .default-icon {
              background-color: var(--ag-border-color-strong);
            }
          }

          .item-content {
            position: relative;

            .bk-badge-main {
              margin-left: 8px;
              line-height: 1;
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
    }
  }

  .navigation-main-content {
    @include nav.navigation-content-view;

    border: 1px solid #ddd;

    .content-view {
      .content-header.content-header-compact {
        flex-basis: 51px;
        height: 51px;
        box-shadow: 0 3px 4px rgb(64 112 203 / 5.88%);
      }

      .default-header-view {
        height: calc(100vh - 100px);
        overflow-y: auto;

        &.custom-header-view {
          height: 100%;
          margin-top: 52px;
          overflow: auto;
        }

        &.show-notice {
          height: calc(100vh - 140px);
        }
      }
    }
  }
}
</style>
