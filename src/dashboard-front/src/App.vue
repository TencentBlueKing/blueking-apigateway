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
            :class="isAppReady ? 'cursor-pointer' : 'cursor-default'"
            @click="handleLogoClick"
          >
            <div>
              <img
                :src="appLogo"
                alt=""
                class="max-w-none h-28px"
                @error="handleLogoError"
              >
            </div>
            <div class="text-16px font-bold color-#eaebf0">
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
                  :class="{
                    'item-active': isAppReady && index === activeIndex,
                    'is-disabled': !isAppReady,
                  }"
                  :aria-disabled="!isAppReady || undefined"
                  @click="() => handleNavClick(item.url, index, item.link)"
                >
                  <span class="text">{{ item.name }}</span>
                  <span
                    v-if="isAppReady && item.url === 'PersonalWorkbench' && pendingCount > 0"
                    class="nav-dot"
                  />
                </div>
              </template>
              <template v-if="isAppReady">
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
              </template>
            </div>
            <div class="header-aside-wrap">
              <LanguageToggle />
              <HelpMenu :disabled="!isAppReady" />
              <UserMenu :disabled="!isAppReady" />
            </div>
          </div>
        </template>
        <div class="content">
          <RouterView v-if="isAppReady" />
          <div
            v-else-if="appInitStatus === 'error'"
            class="flex flex-col items-center justify-center h-full gap-16px"
          >
            <BkException
              type="500"
              :title="t('配置加载失败')"
              :description="t('系统错误，请稍后重试')"
            />
            <BkButton
              theme="primary"
              :loading="isRetryingInit"
              @click="handleRetryInit"
            >
              {{ t('重试') }}
            </BkButton>
          </div>
          <div
            v-else
            class="flex items-center justify-center h-full"
          >
            <BkLoading loading />
          </div>
        </div>
      </BkNavigation>
    </div>
  </BkConfigProvider>
</template>

<script lang="ts" setup>
import { openExternalLink } from '@/utils/safe-open';
import { getStructuredApiError } from '@/utils/error';
import { getGatewayRetryRoute } from '@/utils/gateway-access-error';
import {
  buildLoginRedirectUrl,
  hasHttpSessionLoggedIn,
} from '@/services/http/middleware/response';
import LanguageToggle from '@/layout/app-header/LanguageToggle.vue';
import HelpMenu from '@/layout/app-header/HelpMenu.vue';
import UserMenu from '@/layout/app-header/UserMenu.vue';
import defaultAppLogo from '@/images/apigateway-logo.svg';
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

type AppInitStatus = 'loading' | 'ready' | 'error';

interface IInitRequestError {
  code?: string | number
  response?: {
    status?: number
    data?: unknown
  }
}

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

const systemCls = shallowRef(window.navigator.platform.toLowerCase().startsWith('win') ? 'win' : 'mac');
const activeIndex = shallowRef(0);
const appInitStatus = shallowRef<AppInitStatus>('loading');
const isRetryingInit = shallowRef(false);
const isAppReady = computed(() => appInitStatus.value === 'ready');
const showNoticeAlert = shallowRef(false);
const enableShowNotice = shallowRef(false);
const failedLogoUrl = shallowRef('');
// 初始化代际序号：用于丢弃卸载后或过期调用的异步结果
let initSequence = 0;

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
  return configuredLogo && configuredLogo !== failedLogoUrl.value ? configuredLogo : defaultAppLogo;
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

// 与响应拦截器保持同一套登录跳转判定：仅 401 且含合法 login_url 时会触发登录跳转或弹窗
const hasValidLoginRedirectError = (error: unknown) => {
  const err = error as IInitRequestError | null;
  const structuredError = getStructuredApiError(error) ?? getStructuredApiError(err?.response?.data);
  const code = structuredError?.code ?? err?.code;
  const status = err?.response?.status;
  const loginUrl = structuredError?.data?.login_url;
  const isUnauthenticated = status === 401 || code === 401 || code === 'UNAUTHENTICATED';
  return isUnauthenticated
    && typeof loginUrl === 'string'
    && Boolean(buildLoginRedirectUrl(loginUrl, window.location.href));
};

// 环境变量就绪后的非阻塞运行时初始化（平台配置与多租户展示名组件）
const applyEnvRuntimeConfig = (tenantId: string, apiBaseUrl: string) => {
  platformConfigStore.fetchConfig();
  configureDisplayName({
    tenantId,
    apiBaseUrl,
  });
};

const syncFeatureFlagState = () => {
  enableShowNotice.value = featureFlagStore.flags.ENABLE_BK_NOTICE;
  featureFlagStore.setNoticeAlert(enableShowNotice.value && showNoticeAlert.value);
};

// 首屏直达网关内路由且后端整体故障时，守卫会先落到 GatewayLoadError；
// 全局初始化重试成功后一步代为回到原目标路由，避免连续点击两次重试。
// 路由跳转异常单独兜底，不掩盖已成功的核心配置初始化状态。
const tryRecoverGatewayLoadError = async (isStale: () => boolean) => {
  if (route.name !== 'GatewayLoadError') {
    return;
  }
  const gatewayId = Number(route.params.id);
  if (!Number.isSafeInteger(gatewayId) || gatewayId <= 0) {
    return;
  }
  try {
    await router.replace(getGatewayRetryRoute(router, gatewayId, route.query.retry));
  }
  catch (error) {
    if (!isStale()) {
      console.error('恢复网关目标路由失败：', error);
    }
  }
};

const initializeApp = async (options: { isRetry?: boolean } = {}) => {
  const sequence = ++initSequence;
  const isStale = () => sequence !== initSequence;
  if (options.isRetry) {
    isRetryingInit.value = true;
  }

  try {
    const userData = await userInfoStore.fetchUserInfo();
    if (isStale()) {
      return;
    }

    const envData = await envStore.fetchEnv();
    if (isStale()) {
      return;
    }
    applyEnvRuntimeConfig(userData?.tenant_id ?? '', envData?.BK_USER_WEB_API_URL ?? '');

    await featureFlagStore.fetchFlags();
    if (isStale()) {
      return;
    }
    syncFeatureFlagState();

    if (options.isRetry) {
      await tryRecoverGatewayLoadError(isStale);
      if (isStale()) {
        return;
      }
    }

    appInitStatus.value = 'ready';
  }
  catch (error) {
    if (isStale()) {
      return;
    }
    console.error('应用初始化失败：', error);
    // 与响应拦截器共用 hasHttpSessionLoggedIn：仅首次未登录态遇 401 且含合法 login_url 会整页跳转，
    // 此时不切入报错页避免闪烁；其余非过期异常（含已登录态 401 弹小窗与请求取消）统一展示错误页供重试
    const willRedirectFullPageLogin = !hasHttpSessionLoggedIn() && hasValidLoginRedirectError(error);
    if (!willRedirectFullPageLogin) {
      appInitStatus.value = 'error';
    }
  }
  finally {
    if (!isStale()) {
      isRetryingInit.value = false;
    }
  }
};

const handleRetryInit = () => {
  if (isRetryingInit.value) {
    return;
  }
  void initializeApp({ isRetry: true });
};

// 应用启动时串行拉取一次核心基础配置（userinfo → env-vars → feature-flags），失败由门禁拦截并引导重试
void initializeApp();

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
    gateway.setApigwId(Number(apigwId.value));
  },
  {
    immediate: true,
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

// 应用核心初始化就绪后查询一次待办数量，用于顶部导航「个人工作台」的红点提示
watch(isAppReady, (ready) => {
  if (ready) {
    getMyPendingData();
  }
}, { immediate: true });

const handleNavClick = (routeName: string, index: number, link: string = '') => {
  if (!isAppReady.value) {
    return;
  }
  // 禁止重复点击当前菜单项
  if (index === activeIndex.value && !['Home', 'McpMarket'].includes(routeName)) {
    return;
  }
  activeIndex.value = index;
  if (link) {
    openExternalLink(routeName);
    return;
  }
  router.push({ name: routeName });
};

const handleLogoError = (event: Event) => {
  const src = (event.currentTarget as HTMLImageElement).getAttribute('src');
  if (src && src !== defaultAppLogo) {
    failedLogoUrl.value = src;
  }
};

const handleLogoClick = () => {
  if (!isAppReady.value) {
    return;
  }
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

onBeforeUnmount(() => {
  initSequence += 1;
});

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

          &.is-disabled {
            user-select: none;
            opacity: 45%;

            &:hover {
              color: #96a2b9;
              cursor: not-allowed;
            }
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
