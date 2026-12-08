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

  .navigation-main-radio {
    margin: 10px 0 20px;
  }

  :deep(.navigation-nav) {

    .bk-menu {

      .bk-menu-item {

        .item-icon {

          .default-icon {
            background-color: #c5c7cd;
          }
        }

        &.is-active {

          .item-icon {

            .default-icon {
              background-color: #3a84ff;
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
          height: 6px;
          min-width: 6px;
          background-color: #ff5656;
        }
      }
    }

    .submenu-list {

      .bk-menu-item {

        .item-content {
          position: relative;

          .bk-badge-main {
            position: absolute;
            top: 6px;
            left: 56px;

            .bk-badge {
              height: 18px;
              min-width: 18px;
              padding: 0 2px;
              font-size: 12px;
              line-height: 14px;
              background-color: #ff5656;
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
    background-color: #f5f7fa;
  }

  .navigation-main-content {
    @include nav.navigation-content-view;

    .content-view {
      background-color: #f5f7fa;

      .default-header-view {
        height: calc(100vh - 104px);
        overflow: auto;
        background-color: #f5f7fa;
        scrollbar-gutter: stable;

        &.custom-header-view {
          height: 100%;
          margin-top: 52px;
          overflow: auto;
        }

        &.show-notice {
          height: calc(100vh - 144px);
        }
      }
    }
  }

  :deep(.header-select) {
    width: 240px;

    .bk-input--text {
      background: rgb(245 247 250);
    }
  }
}
</style>
