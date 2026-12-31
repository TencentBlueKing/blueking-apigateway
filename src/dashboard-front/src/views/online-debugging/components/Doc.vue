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
  <div class="flex">
    <div
      ref="componentContentRef"
      class="component-content"
    >
      <div class="component-meta mb-12px">
        <div class="min-w-0 truncate">
          <strong
            v-bk-tooltips.top="curComponent.name"
            class="name mr-4px"
          >
            {{ curComponent.name || '--' }}
          </strong>
          <span
            v-bk-tooltips.top="{
              content: curComponent.description ?? '',
              disabled: !curComponent.description,
              allowHTML: false,
            }"
            class="label"
          >
            ({{ curComponent.description || t('暂无描述') }})
          </span>
        </div>
        <BkTag
          v-if="curComponent?.kind === 'ai'"
          theme="info"
          class="flex-shrink-0"
        >
          {{ t('模型代理 API') }}
        </BkTag>
      </div>

      <BkTab
        v-model:active="active"
        class="doc-section-tabs"
      >
        <BkTabPanel
          name="doc"
          :label="t('文档')"
        >
          <div class="ag-kv-box mb-30px">
            <div class="kv-row">
              <div>
                {{ t('更新时间') }}：
              </div>
              <div>
                {{ curDocUpdated || '--' }}
              </div>
            </div>
            <template v-if="isResourceAuthV2">
              <div class="kv-row">
                <div>
                  <span
                    v-bk-tooltips="t('调用该网关 API 所需的认证类型，分为用户认证、应用认证和不认证')"
                    class="doc-meta-label"
                  >
                    {{ t('认证类型') }}
                  </span>：
                </div>
                <div>
                  <BkTag
                    v-if="authTypeTagTheme"
                    :theme="authTypeTagTheme"
                  >
                    {{ authTypeLabel }}
                  </BkTag>
                  <span v-else>{{ authTypeLabel }}</span>
                </div>
              </div>
              <div
                v-if="docAuthConfig.auth_verified_required"
                class="kv-row"
              >
                <div>
                  <span
                    v-bk-tooltips="t('该接口支持的用户身份认证方式，可支持个人令牌、公开客户端、OAuth2 授权')"
                    class="doc-meta-label"
                  >
                    {{ t('用户认证方式') }}
                  </span>：
                </div>
                <div
                  v-if="userAuthMethods.length"
                  class="flex flex-wrap gap-6px items-center"
                >
                  <BkTag
                    v-for="item in userAuthMethods"
                    :key="item"
                  >
                    {{ item }}
                  </BkTag>
                </div>
                <div v-else>
                  --
                </div>
              </div>
              <div
                v-if="showV2ResourcePerm"
                class="kv-row"
              >
                <div>
                  <span
                    v-bk-tooltips="t('蓝鲸应用需申请资源访问权限')"
                    class="doc-meta-label"
                  >
                    {{ t('校验应用权限') }}
                  </span>：
                </div>
                <div>
                  {{ isAppPermRequired ? t('是') : t('否') }}
                </div>
              </div>
            </template>
            <template v-else>
              <div class="kv-row">
                <div>
                  <span
                    v-bk-tooltips="t('应用访问该网关API时，是否需提供应用认证信息')"
                    class="doc-meta-label"
                  >
                    {{ t('应用认证') }}
                  </span>：
                </div>
                <div>
                  {{ curComponent.verified_app_required ? t('是') : t('否') }}
                </div>
              </div>
              <div class="kv-row">
                <div>
                  <span
                    v-bk-tooltips="t('应用访问该网关API时，是否需要提供用户认证信息')"
                    class="doc-meta-label"
                  >
                    {{ t('用户认证') }}
                  </span>：
                </div>
                <div>
                  {{ curComponent.verified_user_required ? t('是') : t('否') }}
                </div>
              </div>
              <div class="kv-row">
                <div>
                  <span
                    v-bk-tooltips="t('蓝鲸应用需申请资源访问权限')"
                    class="doc-meta-label"
                  >
                    {{ t('校验应用权限') }}
                  </span>：
                </div>
                <div>
                  {{ isAppPermRequired ? t('是') : t('否') }}
                </div>
              </div>
            </template>
          </div>
          <!--  调用地址：请求方法 + 完整调用地址  -->
          <section class="call-guide">
            <h3>{{ t('调用地址') }}</h3>
            <div class="url-hero">
              <span
                class="method-badge"
                :class="curMethod.toLowerCase()"
              >
                {{ curMethod || '--' }}
              </span>
              <code
                class="url-text"
                :title="curComponent.resource_url || '--'"
              >
                {{ curComponent.resource_url || '--' }}
              </code>
              <AgCopyButton
                v-if="curComponent.resource_url"
                v-bk-tooltips="t('复制')"
                class="shrink-0 mt-3px"
                :source="curComponent.resource_url"
              />
            </div>
          </section>
          <!--  认证方式：默认折叠，内容由后端接口的 auth_content 动态返回  -->
          <DocAuthSection :markdown-html="curComponent.authMarkdownHtml" />
          <!--  文档正文：请求参数、接口说明等，由后端接口的 body_content 返回  -->
          <div
            id="markdown"
            ref="markdownViewRef"
            :key="renderHtmlIndex"
            v-bk-xss-html="curComponent.markdownHtml"
            class="ag-markdown-view"
          />
        </BkTabPanel>
      </BkTab>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useGateway } from '@/stores/useGateway';
import type { IAuthConfig } from '@/types/resource';
import {
  canConfigureResourcePerm,
  getAuthKind,
  getAuthTypeLabel,
  getUserAuthMethodLabels,
  isAuthConfigEmpty,
} from '@/utils/auth-config';
import { copy } from '@/utils/copy';
import { createMarkdownRenderer } from '@/utils/markdown';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';
import { getReleasedResourceDoc } from '@/services/source/gateway/release';
import DocAuthSection from '@/views/api-docs/components/DocAuthSection.vue';

interface IDocResourceBase {
  id?: number
  name?: string
  kind?: string
  description?: string | null
  method?: string
  verified_user_required?: boolean
  verified_app_required?: boolean
  resource_perm_required?: boolean
  oauth2_public_client_enabled?: boolean
  oauth2_personal_client_enabled?: boolean
  allow_apply_permission?: boolean
}

interface IProps {
  gatewayId?: number
  stageId?: number
  resourceId?: number
  resource?: IDocResourceBase
}

interface IDocCom {
  name: string
  kind?: string
  description: string
  method: string
  verified_user_required: boolean
  verified_app_required: boolean
  resource_perm_required?: boolean
  oauth2_public_client_enabled: boolean
  oauth2_personal_client_enabled: boolean
  allow_apply_permission: boolean
  content: string
  resource_url: string
  authMarkdownHtml: string
  markdownHtml: string
}

const {
  gatewayId = undefined,
  stageId = undefined,
  resourceId = undefined,
  resource = undefined,
} = defineProps<IProps>();

const { t } = useI18n();
const gatewayStore = useGateway();

const createComponentState = (resource?: IDocResourceBase): IDocCom => ({
  name: resource?.name ?? '',
  kind: resource?.kind,
  description: resource?.description ?? '',
  method: resource?.method ?? '',
  verified_user_required: resource?.verified_user_required ?? false,
  verified_app_required: resource?.verified_app_required ?? false,
  resource_perm_required: resource?.resource_perm_required,
  oauth2_public_client_enabled: resource?.oauth2_public_client_enabled ?? false,
  oauth2_personal_client_enabled: resource?.oauth2_personal_client_enabled ?? false,
  allow_apply_permission: resource?.allow_apply_permission ?? false,
  content: '',
  resource_url: '',
  authMarkdownHtml: '',
  markdownHtml: '',
});

const active = ref('doc');
const curComponent = ref<IDocCom>(createComponentState(resource));
const curDocUpdated = ref('');
const renderHtmlIndex = ref(0);
const componentContentRef = useTemplateRef<HTMLElement>('componentContentRef');
const markdownViewRef = useTemplateRef<HTMLElement>('markdownViewRef');

useMarkdownTables(markdownViewRef);

const resolvedGatewayId = computed(() => gatewayId ?? gatewayStore.currentGateway?.id ?? 0);
const resolvedStageId = computed(() => stageId ?? 0);
const resolvedResourceId = computed(() => resourceId ?? resource?.id ?? 0);

// 统一 Markdown 渲染：代码块带复制按钮、链接新窗口打开
const { md } = createMarkdownRenderer();

const {
  run: fetchResourceDoc,
  cancel: cancelResourceDoc,
} = useAgRequest(
  () => getReleasedResourceDoc(
    resolvedGatewayId.value,
    resolvedStageId.value,
    resolvedResourceId.value,
  ),
  {
    immediate: false,
    onSuccess: (res) => {
      const {
        content,
        method,
        resource_url,
        auth_content,
        body_content,
      } = res;
      // 拆分后的资源文档：调用地址、认证方式、正文分别展示，不再渲染完整 content
      const isSplitDoc = Boolean(resource_url || auth_content || body_content);
      curComponent.value = {
        ...curComponent.value,
        content,
        method: method || curComponent.value.method,
        resource_url: resource_url || '',
        authMarkdownHtml: md.render(auth_content || ''),
        markdownHtml: md.render(isSplitDoc ? (body_content || '') : (content || '')),
      };
      curDocUpdated.value = res.updated_time ?? '';
      renderHtmlIndex.value += 1;
    },
    onError: () => {
      curComponent.value = {
        ...curComponent.value,
        content: '',
        resource_url: '',
        authMarkdownHtml: '',
        markdownHtml: '',
      };
      curDocUpdated.value = '';
      renderHtmlIndex.value += 1;
    },
  },
);

// 请求方法统一大写，用于调用地址徽标展示
const curMethod = computed(() => (curComponent.value.method || '').toUpperCase());

// 与文档中心保持一致的蓝鲸认证 V2 展示逻辑
const isResourceAuthV2 = computed(() => gatewayStore.isResourceAuthV2);
const docAuthConfig = computed<Partial<IAuthConfig>>(() => ({
  auth_verified_required: Boolean(curComponent.value.verified_user_required),
  app_verified_required: Boolean(curComponent.value.verified_app_required),
  resource_perm_required: Boolean(curComponent.value.resource_perm_required),
  oauth2_personal_client_enabled: Boolean(curComponent.value.oauth2_personal_client_enabled),
  oauth2_public_client_enabled: Boolean(curComponent.value.oauth2_public_client_enabled),
}));
const authTypeLabel = computed(() => getAuthTypeLabel(docAuthConfig.value, t, isResourceAuthV2.value));
const authTypeTagTheme = computed<'success' | 'info' | 'warning' | undefined>(() => {
  if (isAuthConfigEmpty(docAuthConfig.value)) return 'warning';
  const kind = getAuthKind(docAuthConfig.value);
  if (kind === 'user') return 'success';
  if (kind === 'app') return 'info';
  return undefined;
});
const userAuthMethods = computed(() => getUserAuthMethodLabels(docAuthConfig.value, t));
const showV2ResourcePerm = computed(() => canConfigureResourcePerm(docAuthConfig.value));
// 优先使用接口返回的 resource_perm_required，兼容历史只传 allow_apply_permission 的调用方
const isAppPermRequired = computed(() => {
  if (!curComponent.value.verified_app_required) {
    return false;
  }
  if (curComponent.value.resource_perm_required !== undefined) {
    return Boolean(curComponent.value.resource_perm_required);
  }
  return Boolean(curComponent.value.allow_apply_permission);
});

// 事件委托：点击复制按钮时复制对应 pre 内的文本
const handleCopyClick = (e: MouseEvent) => {
  const btn = (e.target as HTMLElement).closest('.ag-copy-btn');
  if (!btn) return;
  const pre = btn.closest('.pre-wrapper')?.querySelector('pre');
  if (pre) copy(pre.innerText);
};

onMounted(() => {
  componentContentRef.value?.addEventListener('click', handleCopyClick);
});

onUnmounted(() => {
  componentContentRef.value?.removeEventListener('click', handleCopyClick);
});

const init = () => {
  cancelResourceDoc();
  curComponent.value = createComponentState(resource);
  curDocUpdated.value = '';
  if (!resolvedGatewayId.value || !resolvedStageId.value || !resolvedResourceId.value) {
    return;
  }
  fetchResourceDoc();
};

defineExpose({ init });

</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.component-content {
  position: relative;
  width: 750px;
  min-height: 500px;
  max-height: calc(100vh - 150px);
  padding: 20px 25px;

  /* 滚动条 */
  overflow-y: auto;
  background: var(--ag-bg-surface);
  border-radius: var(--ag-radius-sm);
  box-shadow: 0 2px 6px 0 rgb(0 0 0 / 10%);

  @include custom-scrollbar;

  .component-meta {
    display: flex;
    gap: 6px;
    align-items: center;

    .name {
      font-size: 22px;
      line-height: 30px;
      color: var(--ag-text-primary);
    }

    .label {
      font-size: var(--ag-font-size-base);
      line-height: 30px;
      color: var(--ag-text-regular);
    }
  }
}

h3 {
  margin: 16px 0;
  font-weight: bold;
  color: #333;
}

.doc-section-tabs.bk-tab {
  :deep(.bk-tab-content) {
    padding-top: 20px;
  }
}

.doc-meta-label {
  cursor: default;
  border-bottom: 1px dashed var(--ag-text-muted);
}

.component-content {
  width: 100%;
  max-height: 100%;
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
</style>
