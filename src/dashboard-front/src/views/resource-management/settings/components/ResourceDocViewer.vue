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
  <div
    class="resources-doc-container"
    :class="[docRootClass]"
    :style="resourcesHeight"
  >
    <section
      class="content"
      :class="{ 'is-editing': isEdited && !isEmpty }"
    >
      <BkLoading
        class="doc-loading"
        :loading="isLoading || isTranslating"
      >
        <div :class="isEdited ? 'ag-markdown-view doc-section-head' : 'text-center'">
          <h3
            v-if="isEdited"
            class="doc-type-heading"
          >
            {{ t('文档类型') }}
          </h3>
          <template v-if="isEdited">
            <p class="pb-15px">
              {{ language === 'zh' ? t('中文文档') : t('英文文档') }}
            </p>
          </template>
          <div
            v-else
            class="doc-header-bar"
          >
            <BkButtonGroup class="doc-lang-switch">
              <BkButton
                v-for="item in languagesData"
                :key="item.value"
                :selected="language === item.value"
                :disabled="isEdited && language !== item.value"
                @click="selectLanguage(item.value)"
              >
                <div>
                  {{ item.label }}
                </div>
              </BkButton>
            </BkButtonGroup>
            <template v-if="featureFlagStore.isAIEnabled">
              <div
                v-if="hasDoc"
                v-bk-tooltips="{
                  content: isTranslating ? t('翻译中') : t('请先创建文档'),
                  disabled: !isTranslating && hasDocByLanguage(language),
                }"
                class="doc-translate-action flex items-center cursor-pointer"
                @click="translateDoc"
              >
                <AiBluekingButton
                  :disabled="isTranslating || !hasDocByLanguage(language)"
                  :tooltip-options="{ disabled: true }"
                />
                <div
                  class="text-12px"
                  :class="{
                    'color-#dcdee5 cursor-not-allowed': isTranslating || !hasDocByLanguage(language),
                    'gradient-text-color': !isTranslating && hasDocByLanguage(language),
                  }"
                >
                  {{ language === 'zh' ? t('一键翻译英文') : t('一键翻译中文') }}
                </div>
              </div>
            </template>
          </div>
        </div>
        <div v-show="isEmpty">
          <div class="text-center mt-50px">
            <BkException
              type="empty"
              scene="part"
              :description="language === 'zh' ? t('您尚未创建中文文档') : t('您尚未创建英文文档')"
            />
            <BkButton
              v-if="showCreateBtn"
              class="mt-20px w-120px"
              theme="primary"
              @click="startEdit('create')"
            >
              {{ t('立即创建') }}
            </BkButton>
          </div>
        </div>
        <div
          v-show="!isEmpty"
          class="doc-body"
        >
          <div class="ag-markdown-view doc-section-head">
            <h3> {{ language === 'zh' ? t('请求方法/请求路径') : 'Method/Path' }} </h3>
            <p class="pb-15px">
              <span
                class="ag-tag"
                :class="curResource?.method?.toLowerCase() || ''"
              >{{ curResource.method }}</span>
              {{ curResource.path }}
            </p>
          </div>
          <div
            v-show="!isEdited"
            ref="markdownViewRef"
            v-bk-xss-html="markdownHtml"
            class="ag-markdown-view"
          />
          <div
            v-if="isEdited"
            class="ag-markdown-editor"
          >
            <AgMarkdownEditor
              v-model="markdownDoc"
              :class="{ 'content-editor': !isFullscreen }"
              :subfield="false"
              :toolbars="RESOURCE_DOC_EDITOR_TOOLBARS"
              :tab-size="4"
              theme="dark"
              @full-screen="handleFullscreen"
            />
          </div>
        </div>
      </BkLoading>
    </section>
    <div
      v-if="showFooter && hasLoaded && !isLoading && !isEmpty"
      class="fixed-doc-btn-wrapper"
      :style="fixedBtnLeft"
    >
      <template v-if="isEdited">
        <BkButton
          class="min-w-88px"
          theme="primary"
          :loading="isSaving"
          @click="saveDoc"
        >
          {{ isUpdate ? t('更新') : t('提交') }}
        </BkButton>
        <BkButton
          class="min-w-88px"
          @click="cancelEdit"
        >
          {{ t('取消') }}
        </BkButton>
      </template>
      <template v-else>
        <BkButton
          class="min-w-88px"
          theme="primary"
          @click="startEdit('edit')"
        >
          {{ t('修改') }}
        </BkButton>
        <BkPopConfirm
          :title="t('确认要删除该文档？')"
          :content="t('将删除相关配置，不可恢复，请确认是否删除')"
          width="288"
          trigger="click"
          @confirm="deleteDoc"
        >
          <BkButton class="min-w-88px">
            {{ t('删除') }}
          </BkButton>
        </BkPopConfirm>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useRouteParams } from '@vueuse/router';
import AiBluekingButton from '@/components/ai/ai-blueking-button/Index.vue';
import AgMarkdownEditor from '@/components/base/ag-markdown-editor';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';
import { useResourceDoc } from '../../hooks/use-resource-doc';
import {
  type IResourceDocTarget,
  RESOURCE_DOC_EDITOR_TOOLBARS,
} from '../../utils/resource-doc';

interface IProps {
  gatewayId?: number
  resourceId?: number
  curResource?: IResourceDocTarget
  source?: string
  docRootClass?: string
  showFooter?: boolean
  showCreateBtn?: boolean
  isPreview?: boolean
}

const {
  gatewayId = 0,
  resourceId = 0,
  curResource = {} as IResourceDocTarget,
  source = '', // side 侧边栏引用
  docRootClass = '', // 自定义类
  showFooter = true, // 是否显示底部按钮
  showCreateBtn = true, // 是否显示"立即创建"按钮
  isPreview = false, // 是否获取预览文档，决定调用的接口
} = defineProps<IProps>();

const emit = defineEmits<{
  'fetch': [void]
  'on-update': [type: string, isUpdate?: boolean]
}>();

const { t } = useI18n();
const featureFlagStore = useFeatureFlag();
const routeGatewayId = useRouteParams('id', 0, { transform: Number });

// --- 面板布局控制开始 ---
const isFullscreen = shallowRef(false);

// 仅 side 侧栏模式通过内联样式固定视口高度，分栏 Tab 场景由父级容器 height: 100% 驱动贴底
const resourcesHeight = computed(() => {
  if (source === 'side') {
    return { height: 'calc(100vh - 57px)' };
  }
  return undefined;
});

// 默认详情页内边距为 14px，保持底栏按钮与上方正文/编辑器左边缘对齐；side 模式保留 20px
const fixedBtnLeft = computed(() => ({
  paddingLeft: source === 'side' ? '20px' : '14px',
}));

const handleFullscreen = (full: boolean) => {
  isFullscreen.value = full;
};
// --- 面板布局控制结束 ---

// --- 共享文档操作逻辑开始 ---
const markdownViewRef = useTemplateRef<HTMLElement>('markdownViewRef');

useMarkdownTables(markdownViewRef);

const effectiveGatewayId = computed(() => gatewayId || routeGatewayId.value);
// 显式传入 resourceId 时优先使用，避免跨页跳转后 curResource 尚未更新导致继续请求旧资源
const effectiveResourceId = computed(() => resourceId || curResource.id || 0);

const {
  languagesData,
  language,
  hasDoc,
  hasDocByLanguage,
  hasLoaded,
  isEmpty,
  isEdited,
  isUpdate,
  isLoading,
  isSaving,
  isTranslating,
  markdownDoc,
  markdownHtml,
  loadDocs,
  selectLanguage,
  startEdit,
  cancelEdit,
  saveDoc,
  deleteDoc,
  translateDoc,
} = useResourceDoc({
  gatewayId: effectiveGatewayId,
  resource: () => curResource,
  resourceId: effectiveResourceId,
  isPreview: () => isPreview,
  onFetch: () => emit('fetch'),
  onEditStateChange: (type, updated) => emit('on-update', type, updated),
});

watch(
  [effectiveGatewayId, effectiveResourceId, () => isPreview],
  () => {
    loadDocs({
      resetEdit: true,
      resetSession: true,
    });
  },
  { immediate: true },
);

// --- 共享文档操作逻辑结束 ---
</script>

<style scoped lang="scss">
.resources-doc-container {
  display: flex;
  flex-direction: column;
  min-width: 0;
  height: 100%;
  overflow: hidden;

  .content {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
    min-height: 0;
    padding: 14px;
    overflow: auto;

    // 编辑态下让编辑器自适应占满正文剩余高度，避免出现多余外层滚动条或底边压入底栏；
    // bkui-vue@3.0.10 的 BkLoading 为单层根节点容器，此处 flex 链路同步由浏览器回归用例的撑满断言兜底守护
    &.is-editing {
      .doc-loading,
      .doc-body {
        display: flex;
        flex: 1;
        flex-direction: column;
        min-height: 0;
      }

      .doc-section-head {
        flex-shrink: 0;
      }
    }
  }
}

.doc-header-bar {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  align-items: center;
  justify-content: center;
  container-type: inline-size;
}

.doc-lang-switch {
  flex-shrink: 0;
}

@container (inline-size >= 560px) {
  .doc-translate-action {
    position: absolute;
    top: 50%;
    right: 0;
    transform: translateY(-50%);
  }
}

// 查看态保留 min-height: 100%（不锁死 flex: 1; min-height: 0），让 BkLoading 随长文档自然撑高以保证遮罩覆盖全文
.doc-loading {
  min-height: 100%;
}

.doc-type-heading {
  margin-top: 0 !important;
}

.ag-markdown-editor {
  flex: 1;
  min-height: 360px;
}

.content-editor {
  height: 100%;
}

// 左侧内边距统一由内联 fixedBtnLeft（14px / side 模式 20px）控制，避免与样式表重复定义；
// 保留 z-index: 1 确保向上阴影稳定位于滚动正文及 BkLoading 遮罩之上，同时低于编辑器全屏层（2500）
.fixed-doc-btn-wrapper {
  position: relative;
  z-index: 1;
  display: flex;
  flex-shrink: 0;
  gap: 8px;
  align-items: center;
  padding-top: 10px;
  padding-right: 14px;
  padding-bottom: 10px;
  background: var(--ag-bg-surface);
  box-shadow: 0 -2px 4px 0 #0000000f;
}
</style>
