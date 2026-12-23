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
  <!--  文档详情主内容  -->
  <div class="content-wrap">
    <main
      v-if="api"
      ref="detailWrapRef"
      class="target-detail custom-scroll-bar"
    >
      <header class="detail-header">
        <header class="res-name-row">
          <div class="res-name-main">
            <div class="res-name">
              {{ api.name ?? '--' }}
            </div>
            <BkTag
              v-if="basics?.kind === 2"
              theme="info"
            >
              {{ t('模型代理 API') }}
            </BkTag>
            <BkTag
              v-if="deprecation.isDeprecated"
              theme="danger"
              class="font-400"
            >
              deprecated
            </BkTag>
          </div>
          <aside class="res-header-actions">
            <BkButton
              text
              theme="primary"
              class="py-0! px-8px!"
              @click="handleGatewayDetailClick"
            >
              <AgIcon
                name="info"
                class="mr-4px text-14px"
              />
              {{ curTab === 'gateway' ? t('网关详情') : t('组件详情') }}
            </BkButton>
            <!-- 申请权限按钮，后端接口由 PR #3340 提供 -->
            <BkButton
              v-if="showApplyPermission"
              theme="primary"
              @click="handleApplyClick"
            >
              {{ t('申请权限') }}
            </BkButton>
          </aside>
        </header>
        <p class="res-desc">
          {{ api.description ?? '--' }}
        </p>
        <BkAlert
          v-if="deprecation.note"
          theme="warning"
          class="mt-16px"
          closable
          :title="deprecation.note"
        />
      </header>
      <main class="detail-main">
        <article class="res-basics">
          <section class="basic-cell">
            <span>
              <span class="label">{{ t('更新时间') }}</span>：
              {{ updatedTime ?? '--' }}
            </span>
          </section>
          <template v-if="isResourceAuthV2">
            <section class="basic-cell">
              <span class="basic-cell-inline">
                <span class="basic-cell-label-wrap">
                  <span
                    v-bk-tooltips="t('调用该网关 API 所需的认证类型，分为用户认证、应用认证和不认证')"
                    class="label"
                  >
                    {{ t('认证类型') }}
                  </span>：
                </span>
                <BkTag
                  v-if="authTypeTagTheme"
                  :theme="authTypeTagTheme"
                  class="shrink-0"
                >
                  {{ authTypeLabel }}
                </BkTag>
                <span v-else>{{ authTypeLabel }}</span>
              </span>
            </section>
            <section
              v-if="docAuthConfig?.auth_verified_required"
              class="basic-cell"
            >
              <span class="basic-cell-inline">
                <span class="basic-cell-label-wrap">
                  <span
                    v-bk-tooltips="t('该接口支持的用户身份认证方式，可支持个人令牌、公开客户端、OAuth2 授权')"
                    class="label"
                  >
                    {{ t('用户认证方式') }}
                  </span>：
                </span>
                <span
                  v-if="userAuthMethods.length"
                  ref="authMethodTagsRef"
                  class="auth-method-tags"
                >
                  <BkTag
                    v-for="item in visibleUserAuthMethods"
                    :key="item"
                    class="shrink-0"
                  >
                    {{ item }}
                  </BkTag>
                  <BkPopover
                    v-if="hiddenUserAuthMethods.length"
                    theme="light"
                    placement="top"
                    arrow
                    :popover-delay="0"
                  >
                    <BkTag class="shrink-0 cursor-pointer">
                      +{{ hiddenUserAuthMethods.length }}
                    </BkTag>
                    <template #content>
                      <div class="flex flex-col gap-4px">
                        <BkTag
                          v-for="item in hiddenUserAuthMethods"
                          :key="item"
                        >
                          {{ item }}
                        </BkTag>
                      </div>
                    </template>
                  </BkPopover>
                  <span
                    ref="authMethodMeasureRef"
                    class="auth-method-measure"
                    aria-hidden="true"
                  >
                    <BkTag
                      v-for="item in userAuthMethods"
                      :key="`measure-${item}`"
                      data-measure-tag
                    >
                      {{ item }}
                    </BkTag>
                    <BkTag data-measure-more>
                      +{{ userAuthMethods.length }}
                    </BkTag>
                  </span>
                </span>
                <span v-else>--</span>
              </span>
            </section>
            <section
              v-if="showV2ResourcePerm"
              class="basic-cell"
            >
              <span>
                <span
                  v-bk-tooltips="t('蓝鲸应用需申请资源访问权限')"
                  class="label"
                >
                  {{ t('校验应用权限') }}
                </span>：
                <span v-if="api.verified_app_required && api.resource_perm_required">
                  <span>{{ t('是') }}</span>
                  <span
                    v-if="api.allow_apply_permission"
                  >{{ t('（允许申请权限）') }}</span>
                  <span
                    v-else
                    v-bk-tooltips="t('本资源仅支持由网关管理员授权，不支持在线申请。')"
                  >{{ t('（只能主动授权）') }}</span>
                </span>
                <span v-else>{{ t('否') }}</span>
              </span>
            </section>
          </template>
          <template v-else>
            <section class="basic-cell">
              <span>
                <span
                  v-bk-tooltips="appVerifiedTooltips"
                  class="label"
                >
                  {{ t('应用认证') }}
                </span>：
                {{ api.verified_app_required ? t('是') : t('否') }}
              </span>
            </section>
            <section class="basic-cell">
              <span v-if="curTab === 'gateway'">
                <span
                  v-bk-tooltips="t('蓝鲸应用需申请资源访问权限')"
                  class="label"
                >
                  {{ t('校验应用权限') }}
                </span>：
                <span v-if="api.verified_app_required && api.resource_perm_required">
                  <span>{{ t('是') }}</span>
                  <!-- TODO 待权限申请接口完成后再放开 -->
                  <span
                    v-if="false"
                    v-bk-tooltips="t('可点击右上角「申请权限」提交申请，审批通过后方可调用。')"
                    class="perm-extra is-link"
                    @click="handleApplyClick"
                  >{{ t('（允许申请权限）') }}</span>
                  <span
                    v-if="api.allow_apply_permission"
                  >{{ t('（允许申请权限）') }}</span>
                  <span
                    v-else
                    v-bk-tooltips="t('本资源仅支持由网关管理员授权，不支持在线申请。')"
                  >{{ t('（只能主动授权）') }}</span>
                </span>
                <span v-else>{{ t('否') }}</span>
              </span>
              <span v-if="curTab === 'component'">
                <span
                  v-bk-tooltips="t('应用访问该组件API前，是否需要在开发者中心申请该组件API权限')"
                  class="label"
                >
                  {{ t('权限申请') }}
                </span>：
                {{ api.verified_app_required
                  ? ((api.allow_apply_permission || api.component_permission_required) ? t('是') : t('否'))
                  : t('否')
                }}
              </span>
            </section>
            <section class="basic-cell">
              <span>
                <span
                  v-bk-tooltips="userVerifiedTooltips"
                  class="label"
                >
                  {{ t('用户认证') }}
                </span>：
                {{ api.verified_user_required ? t('是') : t('否') }}
              </span>
            </section>
          </template>
        </article>
        <article
          v-if="curTab === 'gateway' || markdownHtml"
          class="res-detail-content"
        >
          <!--  调用地址：请求方法 + 完整调用地址  -->
          <section
            v-if="curTab === 'gateway'"
            class="call-guide"
          >
            <h3 id="doc-heading-调用地址">
              {{ t('调用地址') }}
            </h3>
            <div class="url-hero">
              <span
                class="method-badge"
                :class="method.toLowerCase()"
              >
                {{ method || '--' }}
              </span>
              <code
                class="url-text"
                :title="resourceUrl || '--'"
              >
                {{ resourceUrl || '--' }}
              </code>
              <AgCopyButton
                v-if="resourceUrl"
                v-bk-tooltips="t('复制')"
                class="shrink-0 mt-3px"
                :source="resourceUrl"
              />
            </div>
          </section>
          <!--  认证方式：默认折叠，内容由后端接口的 auth_content 动态返回  -->
          <DocAuthSection
            v-if="curTab === 'gateway'"
            :markdown-html="authMarkdownHtml"
          />
          <!--  文档正文：请求参数、接口说明等，由后端接口的 body_content 返回  -->
          <div
            v-if="markdownHtml"
            id="resMarkdown"
            ref="markdownContentRef"
            v-bk-xss-html="markdownHtml"
            class="ag-markdown-view"
          />
        </article>
      </main>
    </main>
    <!--  右侧导航栏  -->
    <aside class="pl-12px">
      <DocDetailSideNav
        v-model="activeDocHeadingId"
        :list="navList"
      />
    </aside>
  </div>
</template>

<script setup lang="ts">
import DocDetailSideNav, { type INavItem } from './DocDetailSideNav.vue';
import DocAuthSection from './DocAuthSection.vue';
import type { IDocsEsbBoardsSystemsComponentsListResponse } from '@/services/types/docs/esb.ts';
import type {
  IDocsGatewaysResourcesDocReadResponse,
  IDocsGatewaysResourcesListResponse,
} from '@/services/types/docs/gateway.ts';
import type { IDocBasics } from './DocDetailSideContent.vue';
import type { IAuthConfig } from '@/types/resource';
import {
  canConfigureResourcePerm,
  getAuthKind,
  getAuthTypeLabel,
  getUserAuthMethodLabels,
  isAuthConfigEmpty,
} from '@/utils/auth-config';
import { docTabKey } from '../utils/doc-context';
import { copy } from '@/utils/copy';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';
import { useResizeObserver, useScroll } from '@vueuse/core';

// 两类 API 的公共字段必填，网关资源或 ESB 组件特有的字段按需提供。
export interface IDocApi extends Pick<IDocsGatewaysResourcesListResponse, 'id' | 'name' | 'description' | 'verified_app_required' | 'verified_user_required'>,
  Partial<Pick<IDocsGatewaysResourcesListResponse, 'method' | 'path' | 'resource_perm_required' | 'allow_apply_permission' | 'oauth2_public_client_enabled' | 'oauth2_personal_client_enabled' | 'labels' | 'is_deprecated' | 'deprecated_note'>>,
  Partial<Pick<IDocsEsbBoardsSystemsComponentsListResponse, 'component_permission_required'>> {}

export type IDocContent = Omit<IDocsGatewaysResourcesDocReadResponse, 'is_deprecated' | 'deprecated_note'>
  & Partial<Pick<IDocsGatewaysResourcesDocReadResponse, 'is_deprecated' | 'deprecated_note'>>;

interface IProps {
  api?: IDocApi | null
  basics?: IDocBasics | null
  navList?: INavItem[]
  // 文档正文（后端 body_content）渲染后的 html
  markdownHtml?: string
  // 认证说明（后端 auth_content）渲染后的 html，为空时整块不展示
  authMarkdownHtml?: string
  updatedTime?: string | null
  // 调用地址：请求方法
  method?: string
  // 调用地址：完整调用地址
  resourceUrl?: string
}

interface IEmits {
  'show-gateway-detail': []
  'show-apply-permission': []
}

const {
  api = null,
  basics = null,
  navList = [],
  markdownHtml = '',
  authMarkdownHtml = '',
  updatedTime = null,
  method = '',
  resourceUrl = '',
} = defineProps<IProps>();

const emit = defineEmits<IEmits>();

const { t } = useI18n();

// 注入当前的总 tab 变量
const curTab = inject(docTabKey);

const detailWrapRef = useTemplateRef<HTMLElement>('detailWrapRef');
const markdownContentRef = useTemplateRef<HTMLElement>('markdownContentRef');
const authMethodTagsRef = useTemplateRef<HTMLElement>('authMethodTagsRef');
const authMethodMeasureRef = useTemplateRef<HTMLElement>('authMethodMeasureRef');

useMarkdownTables(markdownContentRef);
// API 文档大标题元素集合
const docHeadingElements = ref<HTMLElement[]>([]);
// 当前应该高亮右侧导航的文档标题ID
const activeDocHeadingId = ref('');

// 点击导航后会触发平滑滚动，滚动结束前先停掉滚动联动，避免把点击的高亮覆盖掉
let suppressScrollSpyUntil = 0;
let isScrollSpyUpdate = false;

const setActiveByScrollSpy = (id: string) => {
  isScrollSpyUpdate = true;
  activeDocHeadingId.value = id;
  // 本次变更刷入 watcher 后还原标记
  nextTick(() => {
    isScrollSpyUpdate = false;
  });
};

// 非滚动来源（点击右侧导航）导致的高亮变化：短时间内停止滚动联动
watch(activeDocHeadingId, () => {
  if (isScrollSpyUpdate) return;
  suppressScrollSpyUntil = Date.now() + 800;
});

const { y } = useScroll(detailWrapRef, {
  // 监听 API 文档容器的滚动结束事件，获取容器视口顶部以下最近的标题元素
  onStop: () => {
    if (Date.now() < suppressScrollSpyUntil) return;
    const container = detailWrapRef.value;
    if (!container) return;
    const containerRect = container.getBoundingClientRect();
    const threshold = 100;
    // 选中最后一个顶部位于容器顶部 + threshold 之内的标题
    const active = [...docHeadingElements.value].reverse().find((el: HTMLElement) => {
      const rect = el.getBoundingClientRect();
      // 折叠中的认证方式等隐藏标题，rect 尺寸为 0，不参与计算
      if (rect.height === 0) return false;
      return rect.top <= containerRect.top + threshold;
    });
    setActiveByScrollSpy(active?.id || '');
  },
});

const showApplyPermission = computed(() => {
  return curTab?.value === 'gateway'
    && Boolean(api?.verified_app_required && api?.resource_perm_required && api?.allow_apply_permission);
});

// 蓝鲸认证 V2 网关下，按新版本认证维度展示认证类型、用户认证方式与校验应用权限
const isResourceAuthV2 = computed(() => curTab?.value === 'gateway' && basics?.oauth2_app_enabled === true);

const docAuthConfig = computed<Partial<IAuthConfig> | null>(() => {
  if (!api) return null;
  return {
    auth_verified_required: Boolean(api.verified_user_required),
    app_verified_required: Boolean(api.verified_app_required),
    resource_perm_required: Boolean(api.resource_perm_required),
    oauth2_personal_client_enabled: Boolean(api.oauth2_personal_client_enabled),
    oauth2_public_client_enabled: Boolean(api.oauth2_public_client_enabled),
  };
});

const authTypeLabel = computed(() => getAuthTypeLabel(docAuthConfig.value, t, isResourceAuthV2.value));
const isAuthEmpty = computed(() => isAuthConfigEmpty(docAuthConfig.value));
const authTypeTagTheme = computed<'success' | 'info' | 'warning' | undefined>(() => {
  if (isAuthEmpty.value) return 'warning';
  const kind = getAuthKind(docAuthConfig.value);
  if (kind === 'user') return 'success';
  if (kind === 'app') return 'info';
  return undefined;
});
const AUTH_METHOD_TAG_GAP = 6;
const userAuthMethods = computed(() => getUserAuthMethodLabels(docAuthConfig.value, t));
const visibleMethodCount = shallowRef<number | null>(null);
const visibleUserAuthMethods = computed(() => {
  const count = visibleMethodCount.value ?? userAuthMethods.value.length;
  return userAuthMethods.value.slice(0, count);
});
const hiddenUserAuthMethods = computed(() => userAuthMethods.value.slice(visibleUserAuthMethods.value.length));
const showV2ResourcePerm = computed(() => canConfigureResourcePerm(docAuthConfig.value));

// 测量用户认证方式标签宽度，单行超出时折叠为 +N 气泡
const updateVisibleMethodCount = () => {
  const methods = userAuthMethods.value;
  if (!methods.length) {
    visibleMethodCount.value = 0;
    return;
  }
  const container = authMethodTagsRef.value;
  const measureEl = authMethodMeasureRef.value;
  if (!container || !measureEl) {
    visibleMethodCount.value = null;
    return;
  }
  const containerWidth = container.clientWidth;
  if (containerWidth <= 0) {
    visibleMethodCount.value = null;
    return;
  }
  const tagNodes = Array.from(measureEl.querySelectorAll<HTMLElement>('[data-measure-tag]'));
  const moreNode = measureEl.querySelector<HTMLElement>('[data-measure-more]');
  if (tagNodes.length !== methods.length) {
    visibleMethodCount.value = null;
    return;
  }
  const widths = tagNodes.map(el => Math.ceil(el.getBoundingClientRect().width || el.offsetWidth));
  const totalWidth = widths.reduce((sum, width) => sum + width, 0) + AUTH_METHOD_TAG_GAP * (widths.length - 1);
  if (totalWidth <= containerWidth) {
    visibleMethodCount.value = methods.length;
    return;
  }
  const moreWidth = Math.ceil(moreNode?.getBoundingClientRect().width || moreNode?.offsetWidth || 34);
  let usedWidth = 0;
  let fitCount = 0;
  for (let index = 0; index < widths.length; index++) {
    const nextWidth = usedWidth + (index > 0 ? AUTH_METHOD_TAG_GAP : 0) + widths[index];
    if (nextWidth + AUTH_METHOD_TAG_GAP + moreWidth <= containerWidth) {
      usedWidth = nextWidth;
      fitCount = index + 1;
    }
    else {
      break;
    }
  }
  // 极窄容器放不下「首项 + +N」时仅展示 +N 入口，避免裁切隐藏项气泡
  visibleMethodCount.value = fitCount;
};

useResizeObserver(authMethodTagsRef, updateVisibleMethodCount);

watch(
  [userAuthMethods, isResourceAuthV2],
  () => {
    nextTick(updateVisibleMethodCount);
  },
  { immediate: true },
);

// 弃用状态：网关弃用时覆盖其下所有资源（展示网关的弃用说明），否则取资源自身
const deprecation = computed(() => {
  if (basics?.is_deprecated) {
    return {
      isDeprecated: true,
      note: basics?.deprecated_note ?? '',
    };
  }
  return {
    isDeprecated: Boolean(api?.is_deprecated),
    note: api?.deprecated_note ?? '',
  };
});

const appVerifiedTooltips = computed(() => {
  if (curTab?.value === 'gateway') return t('应用访问该网关API时，是否需提供应用认证信息');
  if (curTab?.value === 'component') return t('应用访问该组件API时，是否需提供应用认证信息');
  return '--';
});

const userVerifiedTooltips = computed(() => {
  if (curTab?.value === 'gateway') return t('应用访问该网关API时，是否需要提供用户认证信息');
  if (curTab?.value === 'component') return t('应用访问该组件API时，是否需要提供用户认证信息');
  return '--';
});

// 文档内容变化后重新收集标题（用于右侧导航高亮）
watch(
  () => [markdownHtml, authMarkdownHtml],
  () => {
    collectDocHeadings();
  },
);

// 切换 api 时滚动到顶部
watch(
  () => api,
  () => {
    if (y.value === 0) return;
    nextTick(() => {
      y.value = 0;
    });
  },
);

const collectDocHeadings = () => {
  docHeadingElements.value = [];
  nextTick(() => {
    // 获取文档中的标题元素，它们的 id 以 doc-heading- 开头
    docHeadingElements.value = Array.from(
      detailWrapRef.value?.querySelectorAll<HTMLElement>('[id^=doc-heading-]') || [],
    );
  });
};

// 事件委托：点击复制按钮时复制对应 pre 内的文本
const handleCopyClick = (e: MouseEvent) => {
  const btn = (e.target as HTMLElement).closest('.ag-copy-btn');
  if (!btn) return;
  const pre = btn.closest('.pre-wrapper')?.querySelector('pre');
  if (pre) copy(pre.innerText);
};

onMounted(() => {
  detailWrapRef.value?.addEventListener('click', handleCopyClick);
});

onUnmounted(() => {
  detailWrapRef.value?.removeEventListener('click', handleCopyClick);
});

const handleGatewayDetailClick = () => {
  emit('show-gateway-detail');
};

const handleApplyClick = () => {
  emit('show-apply-permission');
};
</script>

<style scoped lang="scss">
.content-wrap {
  display: flex;
  align-items: flex-start;
  height: 100%;
  min-height: 0;

  .target-detail {
    box-sizing: border-box;
    flex-grow: 1;
    height: 100%;
    min-height: 0;
    padding-right: 8px;
    padding-left: 8px;
    overflow-y: scroll;

    .detail-header {
      margin-bottom: 16px;

      .res-name-row {
        display: flex;
        gap: 16px;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 4px;
      }

      .res-name-main {
        display: flex;
        flex: 1;
        flex-wrap: wrap;
        gap: 8px;
        align-items: center;
        min-width: 0;
      }

      .res-name {
        font-size: var(--ag-font-size-xl);
        font-weight: 700;
        line-height: 28px;
        color: var(--ag-text-primary);
      }

      .res-desc {
        margin: 0;
        font-size: var(--ag-font-size-base);
        line-height: 22px;
        color: var(--ag-text-muted);
      }

      .res-header-actions {
        display: flex;
        flex-shrink: 0;
        gap: 8px;
        align-items: center;
      }
    }

    .detail-main {
      container-type: inline-size;

      .res-basics,
      .res-detail-content {
        padding: 24px;
        background-color: var(--ag-bg-surface);
        border-radius: var(--ag-radius-sm);
        box-shadow: var(--ag-shadow-card);
      }

      .res-basics {
        display: grid;
        grid-template-columns: 1fr 1fr;
        grid-auto-rows: 40px;
        column-gap: 24px;
        margin-bottom: 16px;

        .basic-cell {
          display: flex;
          align-items: center;
          min-width: 0;
          line-height: 22px;
          color: var(--ag-text-primary);

          .label {
            font-size: var(--ag-font-size-base);
            color: var(--ag-text-regular);
            border-bottom: 1px dashed var(--ag-text-muted);
          }

          &:first-of-type .label {
            border: none;
          }
        }

        .basic-cell-inline {
          display: flex;
          flex: 1;
          flex-wrap: nowrap;
          align-items: center;
          min-width: 0;
        }

        .basic-cell-label-wrap {
          flex-shrink: 0;
          white-space: nowrap;
        }

        .auth-method-tags {
          position: relative;
          display: flex;
          flex: 1;
          flex-wrap: nowrap;
          gap: 6px;
          align-items: center;
          min-width: 0;
          overflow: hidden;
        }

        .auth-method-measure {
          position: absolute;
          top: 0;
          left: 0;
          display: inline-flex;
          visibility: hidden;
          gap: 6px;
          width: max-content;
          white-space: nowrap;
          pointer-events: none;

          :deep(.bk-tag) {
            flex-shrink: 0;
          }
        }

        .perm-extra {
          border-bottom: 1px dashed var(--ag-text-muted);

          &.is-link {
            cursor: pointer;
          }
        }
      }

      .call-guide {
        margin-bottom: 24px;

        h3 {
          margin: 0 0 12px;
          font-size: var(--ag-font-size-md);
          font-weight: 700;
          line-height: 22px;
          color: var(--ag-text-primary);
        }
      }

      .url-hero {
        display: flex;
        gap: 12px;
        align-items: flex-start;
        min-height: 40px;
        padding: 9px 12px;
        margin-bottom: 0;
        background: var(--ag-bg-page);
        border: 1px solid var(--ag-border-color);
        border-radius: var(--ag-radius-sm);
      }

      .method-badge {
        flex-shrink: 0;
        min-width: 56px;
        padding: 2px 8px;
        margin-top: 1px;
        font-size: var(--ag-font-size-xs);
        font-weight: 700;
        line-height: 20px;
        color: var(--ag-color-primary);
        text-align: center;
        background: var(--ag-color-primary-light);
        border-radius: var(--ag-radius-sm);

        &.get {
          color: #14a568;
          background: var(--ag-color-success-light);
        }

        &.post {
          color: var(--ag-color-primary);
          background: var(--ag-color-primary-light);
        }

        &.put,
        &.patch {
          color: #e38b02;
          background: var(--ag-color-warning-light);
        }

        &.delete {
          color: var(--ag-color-danger);
          background: #feebea;
        }
      }

      .url-text {
        flex: 1;
        min-width: 0;
        font-family: var(--ag-font-family-mono);
        font-size: 13px;
        line-height: 22px;
        color: var(--ag-text-primary);
        word-break: break-all;
        overflow-wrap: anywhere;
        white-space: normal;
      }
    }
  }
}

.custom-scroll-bar {
  &::-webkit-scrollbar {
    width: 4px;
    background-color: var(--ag-scrollbar-track);
  }

  &:hover::-webkit-scrollbar-thumb {
    background-color: var(--ag-scrollbar-thumb);
  }

  &::-webkit-scrollbar-thumb {
    height: 5px;
    background-color: var(--ag-bg-page);
    border-radius: var(--ag-radius-sm);
  }

  &::-webkit-scrollbar-track {
    background-color: var(--ag-bg-page);
  }
}

:deep(.ag-markdown-view) {
  h1,
  h2,
  h3,
  h4,
  h5,
  h6 {
    margin: 25px 0 10px !important;
    line-height: 22px;
  }

  h3:first-of-type {
    margin-top: 0 !important;
  }

  ol,
  pre {
    margin-top: 14px;
  }

  pre code {
    font-family: var(--ag-font-family-mono);
  }
}
</style>
