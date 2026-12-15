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
  <BkConfigProvider :locale="bkuiLocale">
    <div
      id="app"
      class="app"
      :class="[
        systemCls,
        { 'show-notice-wrapper': enableShowNotice && showNoticeAlert }
      ]"
    >
      <NoticeComponent
        v-if="enableShowNotice"
        :api-url="noticeApi"
        @show-alert-change="handleShowAlertChange"
      />
      <BkNavigation
        class="navigation-content"
        :class="[`${String(route.name)}-navigation-content`, navigationLayoutClasses]"
        navigation-type="top-bottom"
        :need-menu="false"
        default-open
      >
        <template #side-header>
          <div
            class="flex items-center gap-16px"
            @click="handleLogoClick"
          >
            <div>
              <img
                :src="appLogo"
                alt=""
                class="max-w-none h-28px cursor-pointer"
                @error="handleLogoError"
              >
            </div>
            <div class="text-16px font-bold color-#eaebf0 cursor-pointer">
              {{ productName }}
            </div>
          </div>
        </template>
        <template #header>
          <div class="flex items-center justify-between header">
            <div class="flex flex-1 header-nav">
              <template v-for="(item, index) in menuList">
                <div
                  v-if="item.enabled"
                  :key="item.id"
                  class="mr-40px header-nav-item"
                  :class="{ 'item-active': index === activeIndex }"
                  @click="() => handleNavClick(item.url, index, item.link)"
                >
                  <span class="text">{{ item.name }}</span>
                  <span
                    v-if="item.url === 'PersonalWorkbench' && pendingCount > 0"
                    class="nav-dot"
                  />
                </div>
              </template>
              <div
                v-if="showMicroGatewayNav || showDevCenterNav"
                class="header-nav-divider"
              />
              <!-- 微网关导航项 -->
              <div
                v-if="showMicroGatewayNav"
                class="header-nav-item mr-40px"
                @click="handleMicroGatewayClick"
              >
                <div>{{ t('微网关') }}</div>
              </div>
              <!-- 开发者中心导航项 -->
              <div
                v-if="showDevCenterNav"
                class="header-nav-item"
                @click="handleDeveloperCenterClick"
              >
                {{ t('开发者中心') }}
              </div>
            </div>
            <div class="header-aside-wrap">
              <LanguageToggle />
              <HelpMenu />
              <UserMenu v-if="isBkUserNameConfigured" />
            </div>
          </div>
        </template>
        <div class="content">
          <RouterView v-if="userLoaded" />
        </div>
      </BkNavigation>
    </div>
  </BkConfigProvider>
</template>

<script lang="ts" setup>
import { openExternalLink } from '@/utils/safe-open';
import LanguageToggle from '@/layout/app-header/LanguageToggle.vue';
import HelpMenu from '@/layout/app-header/HelpMenu.vue';
import UserMenu from '@/layout/app-header/UserMenu.vue';
import DefaultAppLogo from '@/images/APIgateway-logo.png';
import En from '../node_modules/bkui-vue/dist/locale/en.esm.js';
import ZhCn from '../node_modules/bkui-vue/dist/locale/zh-cn.esm.js';
import NoticeComponent from '@blueking/notice-component';
import { storeToRefs } from 'pinia';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { usePersonalWorkbench } from '@/stores/usePersonalWorkbench';
import { usePlatformConfig } from '@/stores/usePlatformConfig';
import { useUserInfo } from '@/stores/useUserInfo';
import { useBkUserDisplayName } from '@/hooks/use-bk-user-display-name';
import type { IHeaderNav } from '@/types/common';
import { useScriptTag, useTitle } from '@vueuse/core';

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const userInfoStore = useUserInfo();
const featureFlagStore = useFeatureFlag();
const envStore = useEnv();
const platformConfigStore = usePlatformConfig();
const { configure: configureDisplayName } = useBkUserDisplayName();
const personalWorkbenchStore = usePersonalWorkbench();
const { pendingCount } = storeToRefs(personalWorkbenchStore);
const { getMyPendingData } = personalWorkbenchStore;
const gateway = useGateway();

// 接入访问统计逻辑，只在上云版执行
if (envStore.env.BK_ANALYSIS_SCRIPT_SRC) {
  try {
    const src = envStore.env.BK_ANALYSIS_SCRIPT_SRC;
    if (src) {
      useScriptTag(
        src,
        // script loaded 后的回调
        () => {
          window.BKANALYSIS?.init({ siteName: 'custom:bk-apigateway:default:default' });
        },
        // script 标签的 attrs
        { attrs: { charset: 'utf-8' } },
      );
    }
    else {
      console.log('BKANALYSIS script not found');
    }
  }
  catch {
    console.log('BKANALYSIS init fail');
  }
}

const systemCls = ref('mac');
const activeIndex = ref(0);
const userLoaded = ref(false);
const showNoticeAlert = ref(false);
const enableShowNotice = ref(false);
const curLeavePageData = ref({});
const failedLogoUrl = shallowRef('');
// 是否配置了bk用户名配置，配置了才能渲染 bk-user-name 组件
const isBkUserNameConfigured = ref(false);

const menuList = computed<IHeaderNav[]>(() => [
  {
    name: t('我的网关'),
    id: 1,
    url: 'Home',
    enabled: true,
    link: '',
  },
  {
    name: t('API 文档'),
    id: 2,
    url: 'Docs',
    enabled: true,
    link: '',
  },
  {
    name: t('Agent 集成'),
    id: 3,
    url: 'Agent',
    enabled: true,
    link: '',
  },
  {
    name: t('平台工具'),
    id: 4,
    url: 'PlatformTools',
    enabled: true,
    link: '',
  },
  {
    name: t('个人工作台'),
    id: 5,
    url: 'PersonalWorkbench',
    enabled: true,
    link: '',
  },
]);

const appLogo = computed(() => {
  const configuredLogo = platformConfigStore.config?.appLogo?.trim();
  return configuredLogo && configuredLogo !== failedLogoUrl.value ? configuredLogo : DefaultAppLogo;
});

const productName = computed(() => platformConfigStore.config?.i18n?.productName?.trim() || t('蓝鲸 API 网关'));

const bkuiLocale = computed(() => {
  if (locale.value === 'zh-cn') {
    return ZhCn;
  }
  return En;
});

const apigwId = computed(() => {
  return route.params.id;
});

const noticeApi = computed(() => `${envStore.env.BK_DASHBOARD_FE_URL}/backend/notice/announcements/`);

const showMicroGatewayNav = computed(() => envStore.env.EDITION === 'te' && envStore.env.BK_APISIX_URL);

const showDevCenterNav = computed(() => !!envStore.env.PAAS_DEVELOPER_CENTER_LINK);

// 按当前路由补充语义化 kebab-case 布局修饰类（保留原有动态类名以兼容跨组件 DOM 查询）
const navigationLayoutClasses = computed(() => ({
  'is-api-docs-layout': route.name === 'ApiDocs',
  'is-toolbox-layout': route.name === 'PlatformToolsToolbox',
  'is-notice-height-limited': route.name === 'Home' || route.name === 'McpMarketDetails',
}));

const fetchInitData = async () => {
  await getUserInfo();
  await getFlagList();
};

watch(
  () => route.path,
  (newVal, oldVal) => {
    if (newVal === oldVal) {
      return;
    }
    const { meta } = route;
    activeIndex.value = menuList.value.findIndex(menu => menu.url === meta?.topMenu);
    if (activeIndex.value === -1) {
      activeIndex.value = 0;
    }
    const platform = window.navigator.platform.toLowerCase();
    if (platform.indexOf('win') === 0) {
      systemCls.value = 'win';
    }
    gateway.setApigwId(Number(apigwId.value));
    // 需要在不同页面实时查询以下接口最新状态
    fetchInitData();
  },
  {
    immediate: true,
    deep: true,
  },
);

watch(locale, () => {
  document.documentElement.lang = locale.value === 'en' ? 'en' : 'zh-CN';
  // 平台配置加载完成前先使用默认标题，加载后由 platform-config 设置
  if (!platformConfigStore.config) {
    const docTitle = useTitle();
    docTitle.value = t('API Gateway | 腾讯蓝鲸智云');
  }
}, { immediate: true });

// 登录信息就绪后查询一次待办数量，用于顶部导航「个人工作台」的红点提示
watch(userLoaded, (loaded) => {
  if (loaded) {
    getMyPendingData();
  }
}, { immediate: true });

// flag需要是实时的，确保不同页面组件执行顺序需要监听下
async function getFlagList() {
  try {
    await featureFlagStore.fetchFlags();
    enableShowNotice.value = featureFlagStore.flags.ENABLE_BK_NOTICE;
    featureFlagStore.setNoticeAlert(enableShowNotice.value && showNoticeAlert.value);
  }
  finally {
    userLoaded.value = true;
  }
}

// 这里需要取user和env的接口数据处理多租户配置信息
async function getUserInfo() {
  try {
    const userData = await userInfoStore.fetchUserInfo();
    const envData = await envStore.fetchEnv();
    // 平台配置（标题、favicon、页脚等）依赖环境变量 BK_SHARED_RES_URL，store 内保证只请求一次，不阻塞页面渲染
    platformConfigStore.fetchConfig();
    const tenantId = userData?.tenant_id ?? '';
    const apiBaseUrl = envData?.BK_USER_WEB_API_URL ?? '';

    configureDisplayName({
      tenantId,
      apiBaseUrl,
    });
    isBkUserNameConfigured.value = true;
  }
  catch (error) {
    console.error('getUserInfo 执行失败：', error);
  }
}

const goPage = (routeName: string): void => {
  const id = ['Home', 'ApiDocs'].includes(routeName) ? '' : apigwId.value;
  router.push({
    name: routeName,
    params: { id },
  });
};

const getRouteData = (routeName: string, index: number, link: string) => {
  curLeavePageData.value = {};
  activeIndex.value = index;
  // 常用工具
  if (link) {
    openExternalLink(routeName);
    return;
  }
  if (['apigwSystem'].includes(routeName)) {
    router.push({ name: routeName });
    return;
  }
  goPage(routeName);
};

const handleNavClick = (url: string, index: number, link: string = '') => {
  // 禁止重复点击
  if (index === activeIndex.value && !['Home', 'McpMarket'].includes(url)) {
    return;
  }
  getRouteData(url, index, link);
};

const handleLogoError = (event: Event) => {
  const src = (event.currentTarget as HTMLImageElement).getAttribute('src');
  if (src && src !== DefaultAppLogo) {
    failedLogoUrl.value = src;
  }
};

const handleLogoClick = () => {
  router.replace({ name: 'Home' });
};

const handleShowAlertChange = (isShowNotice: boolean) => {
  showNoticeAlert.value = isShowNotice;
  featureFlagStore.setNoticeAlert(enableShowNotice.value && showNoticeAlert.value);
};

const handleMicroGatewayClick = () => {
  if (envStore.env.EDITION === 'te' && envStore.env.BK_APISIX_URL) {
    openExternalLink(envStore.env.BK_APISIX_URL);
  }
};

const handleDeveloperCenterClick = () => {
  if (envStore.env.PAAS_DEVELOPER_CENTER_LINK) {
    openExternalLink(envStore.env.PAAS_DEVELOPER_CENTER_LINK);
  }
};

</script>

<style lang="scss" scoped>
#app {
  width: 100%;
  min-width: 1280px;
  height: 100vh;
  overflow: hidden;
  font-size: var(--ag-font-size-base);
  color: var(--ag-text-regular);
  text-align: left;
  background: var(--ag-bg-page);

  .navigation-content {
    :deep(.bk-navigation-header) {
      z-index: 999;
      overflow: visible;
    }

    :deep(.bk-navigation-wrapper) {
      .container-content {
        // 最小宽度应为 1280px 减去左侧菜单栏展开时的宽度 260px，即为 1020px
        min-width: 1020px;
        padding: 0 !important;
      }
    }

    .content {
      height: 100%;
      font-size: var(--ag-font-size-base);
    }

    :deep(.title-desc) {
      color: #eaebf0;
      cursor: pointer;
    }

    .header {
      width: 100%;
      font-size: var(--ag-font-size-base);
      color: #96a2b9;

      .header-nav {
        padding: 0;
        margin: 0;

        .header-nav-item {
          position: relative;
          color: #96a2b9;
          list-style: none;

          &.item-active {
            color: var(--ag-text-inverse) !important;
          }

          &:hover {
            color: #d3d9e4;
            cursor: pointer;
          }

          .nav-dot {
            position: absolute;
            top: -2px;
            right: -12px;
            width: 8px;
            height: 8px;
            background-color: var(--ag-color-danger);
            border-radius: var(--ag-radius-full);
          }
        }

        .header-nav-divider {
          width: 1px;
          height: 21px;
          margin-right: 25px;
          margin-left: -15px;
          background-color: #444a57;
        }
      }

      .header-aside-wrap {
        display: flex;
        gap: 14px;
        align-items: center;
      }
    }

    &.is-api-docs-layout {
      :deep(.bk-navigation-wrapper) {
        .container-content {
          overflow: hidden;
        }
      }
    }

    &.is-toolbox-layout {
      :deep(.bk-navigation-wrapper) {
        .container-content,
        .default-header-view {
          overflow: hidden;
        }
      }
    }
  }

  &.show-notice-wrapper {
    .is-notice-height-limited {
      :deep(.bk-navigation-wrapper) {
        .container-content {
          max-height: calc(100vh - var(--ag-header-height) - var(--ag-notice-height)) !important;
        }
      }
    }
  }
}
</style>
