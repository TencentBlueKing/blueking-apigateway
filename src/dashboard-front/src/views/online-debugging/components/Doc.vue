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
            <div class="kv-row">
              <div>
                {{ t('应用认证') }}：
                <i
                  v-bk-tooltips="t('应用访问该网关API时，是否需提供应用认证信息')"
                  class="ml-5px cursor-pointer bk-icon"
                />
              </div>
              <div>
                {{ curComponent.verified_app_required ? t('是') : t('否') }}
              </div>
            </div>
            <div class="kv-row">
              <div>
                {{ t('用户认证') }}：
                <i
                  v-bk-tooltips="t('应用访问该组件API时，是否需要提供用户认证信息')"
                  class="ml-5px cursor-pointer bk-icon"
                />
              </div>
              <div>
                {{ curComponent.verified_user_required ? t('是') : t('否') }}
              </div>
            </div>
            <div class="kv-row">
              <div>
                {{ t('是否需申请权限') }}：
                <i
                  v-bk-tooltips="t('应用访问该网关API前，是否需要在开发者中心申请该网关API权限')"
                  class="ml-5px cursor-pointer bk-icon"
                />
              </div>
              <div>
                {{ curComponent.allow_apply_permission ? t('是') : t('否') }}
              </div>
            </div>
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
import { copy } from '@/utils/copy';
import { createMarkdownRenderer } from '@/utils/markdown';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';
import {
  getDocsGatewayDetail,
  getDocsResourceDoc,
  getDocsSDKUsageExample,
} from '@/services/source/docs/gateway';
import { getReleasedStageResources } from '@/services/source/gateway/release';
import DocAuthSection from '@/views/api-docs/components/DocAuthSection.vue';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import type {
  IDocsGatewaysResourcesListResponse,
  IDocsGatewaysSdksUsageExampleReadQuery,
} from '@/services/types/docs/gateway.ts';

interface IProps {
  stageName?: string
  stageId?: number
  resourceName?: string
}

const {
  stageName = '',
  stageId = 0,
  resourceName = '',
} = defineProps<IProps>();

const { t } = useI18n();
const gatewayStore = useGateway();

type IGatewayDocsDetail = IExtractApiReturn<typeof getDocsGatewayDetail>;

type IDocCom = IDocsGatewaysResourcesListResponse & {
  content: string
  innerHtml: string
  markdownHtml: string
  // 后端拆分后的资源文档字段
  resource_url?: string
  auth_content?: string
  body_content?: string
  // 认证说明渲染结果
  authMarkdownHtml: string
  kind?: string
};

const active = ref('doc');
const curComponent = ref<IDocCom>({
  id: 0,
  name: '',
  description: '',
  method: '',
  path: '',
  verified_user_required: false,
  verified_app_required: false,
  resource_perm_required: false,
  allow_apply_permission: false,
  labels: [],
  content: '',
  innerHtml: '',
  markdownHtml: '',
  authMarkdownHtml: '',
  resource_url: '',
  is_deprecated: false,
  deprecated_note: '',
});
const curApigw = ref<Partial<IGatewayDocsDetail>>({
  name: '',
  maintainers: [],
});
const curDocUpdated = ref('');
const sdkMarkdownHtml = ref('');
const renderHtmlIndex = ref(0);
const componentContentRef = useTemplateRef<HTMLElement>('componentContentRef');
const markdownViewRef = useTemplateRef<HTMLElement>('markdownViewRef');

useMarkdownTables(markdownViewRef);

// 请求方法统一大写，用于调用地址徽标展示
const curMethod = computed(() => (curComponent.value.method || '').toUpperCase());

// 统一 Markdown 渲染：代码块带复制按钮、链接新窗口打开
const { md } = createMarkdownRenderer();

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

const getApigwAPIDetail = async () => {
  curApigw.value = await getDocsGatewayDetail(gatewayStore.currentGateway?.name ?? '', { source: 'api_debug' });
};

const getApigwResourceDetail = async () => {
  const query = {
    limit: 10000,
    offset: 0,
  };
  const res = await getReleasedStageResources(gatewayStore.currentGateway?.id ?? 0, stageId, query);

  const match = res?.find((item) => {
    return item.name === resourceName;
  });
  if (match) {
    curComponent.value = {
      ...curComponent.value,
      ...match,
      description: match.description ?? '',
      labels: match.labels.map(label => (typeof label === 'string'
        ? {
          id: 0,
          name: label,
        }
        : label)),
    };
  }
};

const getApigwResourceDoc = async () => {
  const query = {
    stage_name: stageName,
    source: 'api_debug',
  };
  const res = await getDocsResourceDoc(gatewayStore.currentGateway?.name ?? '', resourceName, query);
  const {
    content,
    method,
    resource_url,
    auth_content,
    body_content,
  } = res;
  // 拆分后的资源文档：调用地址、认证方式、正文分别展示，不再渲染完整 content
  const isSplitDoc = Boolean(resource_url || auth_content || body_content);
  curComponent.value.content = content;
  curComponent.value.method = method || curComponent.value.method;
  curComponent.value.resource_url = resource_url || '';
  curComponent.value.authMarkdownHtml = md.render(auth_content || '');
  curComponent.value.markdownHtml = md.render(isSplitDoc ? (body_content || '') : (content || ''));
  renderHtmlIndex.value += 1;
  curDocUpdated.value = res.updated_time ?? '';
};

const getApigwResourceSDK = async () => {
  const query: IDocsGatewaysSdksUsageExampleReadQuery = {
    language: 'python',
    stage_name: stageName,
    resource_name: resourceName,
    source: 'api_debug',
  };
  const res = await getDocsSDKUsageExample(gatewayStore.currentGateway?.name ?? '', query);
  const { content } = res;
  sdkMarkdownHtml.value = md.render(content);
};

// const getApigwSDK = async (language: string) => {
// const query = {
//   limit: 10000,
//   offset: 0,
//   language,
// };
// const res = await getApigwSDKDocs(gatewayStore.currentGateway?.name, query);
// sdks.value = res;
// const match = sdks.value?.find(item => item?.stage?.name === stageName);
// curSdk.value = match || {};
// getApigwResourceSDK();
// };

const init = () => {
  getApigwAPIDetail();
  getApigwResourceDetail();
  getApigwResourceDoc();
  getApigwResourceSDK();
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
