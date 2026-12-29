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
          <template v-for="menu in platformToolsMenu">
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
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import type { IMenu } from '@/types/common';

const { t } = useI18n();
const route = useRoute();
const envStore = useEnv();
const featureFlagStore = useFeatureFlag();

const {
  collapse,
  activeMenuKey,
  headerTitle,
  handleCollapse,
  handleGoPage,
  handleBack,
} = useNavigationLayout();

const platformToolsMenu = computed<IMenu[]>(() => [
  {
    name: 'PlatformToolsToolbox',
    title: t('工具箱'),
    icon: 'toolbox',
    enabled: true,
  },
  {
    name: 'PlatformToolsCLI',
    title: t('CLI 工具'),
    icon: 'cli-tool',
    enabled: featureFlagStore.flags.ENABLE_BK_CLI,
  },
  {
    name: 'PlatformToolsAutomatedGateway',
    title: t('自动化接入网关'),
    icon: 'automate',
    enabled: true,
  },
  {
    name: 'PlatformToolsProgrammableGateway',
    title: t('可编程网关'),
    icon: 'programmable',
    enabled: true,
  },
  {
    name: 'PlatformToolsMicroGateway',
    title: t('蓝鲸微网关'),
    icon: 'apigateway-logo',
    enabled: envStore.env.EDITION === 'te',
  },
]);

const openedKeys = computed(() => platformToolsMenu.value.map((e: IMenu) => e.name));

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

      .bk-badge-main {
        position: absolute;
        top: 1px;
        left: 120px;

        .bk-badge {
          width: 6px;
          min-width: 6px;
          height: 6px;
          background-color: var(--ag-color-danger-hover);
        }
      }
    }

    .submenu-list {
      .bk-menu-item {
        .item-content {
          position: relative;

          .bk-badge-main {
            position: absolute;
            top: 50%;
            left: 56px;
            display: inline-flex;
            align-items: center;
            line-height: 1;
            transform: translateY(-50%);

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
      color: rgb(99 101 110);
    }

    .submenu-header-content {
      color: rgb(99 101 110);
    }
  }

  :deep(.navigation-container) {
    background-color: var(--ag-bg-page);
  }

  .navigation-main-content {
    @include nav.navigation-content-view;

    .content-view {
      background-color: var(--ag-bg-page);

      .default-header-view {
        height: calc(100vh - var(--ag-header-height) - var(--ag-content-header-height));
        overflow: auto;
        scrollbar-gutter: stable;
        background-color: var(--ag-bg-page);

        &.custom-header-view {
          height: 100%;
          margin-top: var(--ag-content-header-height);
          overflow: auto;
        }

        &.show-notice {
          height: calc(100vh - var(--ag-header-height) - var(--ag-content-header-height) - var(--ag-notice-height));
        }
      }
    }
  }
}
</style>
