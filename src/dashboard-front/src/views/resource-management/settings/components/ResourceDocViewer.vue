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
    ref="containerRef"
    class="resources-doc-container"
    :class="[docRootClass]"
    :style="resourcesHeight"
  >
    <section class="content p-14px">
      <BkLoading :loading="isLoading || isTranslating">
        <div :class="isEdited ? '' : 'text-center'">
          <h3 v-if="isEdited">
            {{ t('文档类型') }}
          </h3>
          <template v-if="isEdited">
            <p class="pb-15px">
              {{ language === 'zh' ? t('中文文档') : t('英文文档') }}
            </p>
          </template>
          <div
            v-else
            class="relative"
          >
            <BkButtonGroup>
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
                class="absolute right-0 top-7px flex items-center cursor-pointer"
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
        <div v-show="!isEmpty">
          <div class="ag-markdown-view">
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
            v-bk-xss-html="markdownHtml"
            class="ag-markdown-view pb-54px"
          />
          <div
            v-if="isEdited"
            class="ag-markdown-editor"
          >
            <AgMarkdownEditor
              ref="markdownRef"
              v-model="markdownDoc"
              :class="{ 'content-editor': !isFullscreen }"
              :language="language"
              :box-shadow="false"
              :subfield="false"
              :toolbars="RESOURCE_DOC_EDITOR_TOOLBARS"
              :tab-size="4"
              :xss-options="MARKDOWN_XSS_OPTIONS"
              @full-screen="handleFullscreen"
            />
          </div>
        </div>
      </BkLoading>
    </section>
    <template v-if="showFooter && hasLoaded && !isLoading && !isEmpty">
      <div
        v-if="isAdsorb"
        ref="docBtnRef"
        class="doc-btn-wrapper"
        :class="docRootClass ? `${docRootClass}-btn` : ''"
      >
        <template v-if="isEdited">
          <BkButton
            class="mr-8px min-w-88px"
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
            class="mr-8px w-88px"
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
            <BkButton>
              {{ t('删除') }}
            </BkButton>
          </BkPopConfirm>
        </template>
      </div>
      <div
        v-else
        class="fixed-doc-btn-wrapper"
        :style="fixedBtnLeft"
      >
        <template v-if="isEdited">
          <BkButton
            class="mr-8px w-88px"
            theme="primary"
            :loading="isSaving"
            @click="saveDoc"
          >
            {{ isUpdate ? t('更新') : t('提交') }}
          </BkButton>
          <BkButton
            class="w-88px"
            @click="cancelEdit"
          >
            {{ t('取消') }}
          </BkButton>
        </template>
        <template v-else>
          <BkButton
            class="mr-5px min-w-88px"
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
            <BkButton class="ml-8px min-w-88px">
              {{ t('删除') }}
            </BkButton>
          </BkPopConfirm>
        </template>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { useRouteParams } from '@vueuse/router';
import AiBluekingButton from '@/components/ai/ai-blueking-button/Index.vue';
import AgMarkdownEditor, { type IMavonEditorInstance } from '@/components/base/ag-markdown-editor';
import { MARKDOWN_XSS_OPTIONS } from '@/constants/markdown-xss-options';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useStage } from '@/stores/useStage';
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
const stageStore = useStage();
const featureFlagStore = useFeatureFlag();
const routeGatewayId = useRouteParams('id', 0, { transform: Number });

const containerRef = useTemplateRef<HTMLElement>('containerRef');
const docBtnRef = useTemplateRef<HTMLElement>('docBtnRef');
const markdownRef = useTemplateRef<IMavonEditorInstance>('markdownRef');

// --- 面板布局与吸底按钮控制开始 ---
const isFullscreen = shallowRef(false);
const isAdsorb = shallowRef(false);

const resourcesHeight = computed(() => {
  if (source === 'side') {
    return { height: 'calc(100vh - 57px)' };
  }
  if (stageStore.getNotUpdatedStages?.length) {
    return { height: 'calc(100vh - 218px)' };
  }
  return { height: 'calc(100vh - 176px)' };
});

const fixedBtnLeft = computed(() => ({
  paddingLeft: source === 'side' ? '20px' : '24px',
}));

const handleFullscreen = (full: boolean) => {
  isFullscreen.value = full;
};

// 元素滚动判断底部操作栏是否需要吸底
const controlToggle = () => {
  const el = docBtnRef.value;
  const bottomDistance = el?.getBoundingClientRect()?.bottom;
  if (bottomDistance !== undefined && bottomDistance > window?.innerHeight) {
    isAdsorb.value = true;
    el?.classList?.add('is-pinned');
  }
  else {
    isAdsorb.value = false;
    el?.classList?.remove('is-pinned');
  }
};

let resizeObserver: ResizeObserver | null = null;
const observerBtnScroll = () => {
  containerRef.value?.addEventListener('scroll', controlToggle);

  if (resizeObserver) {
    resizeObserver.disconnect();
  }
  if (typeof ResizeObserver === 'undefined') {
    return;
  }
  const parentDom = document.querySelector('#resource-setting-aside');
  resizeObserver = new ResizeObserver(() => {
    controlToggle();
  });
  if (parentDom) {
    resizeObserver.observe(parentDom);
  }
};

const destroyEvent = () => {
  containerRef.value?.removeEventListener('scroll', controlToggle);
  resizeObserver?.disconnect();
  resizeObserver = null;
};
// --- 面板布局与吸底按钮控制结束 ---

// --- 共享文档操作逻辑开始 ---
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
  editorRef: markdownRef,
  onFetch: () => emit('fetch'),
  onEditStateChange: (type, updated) => emit('on-update', type, updated),
  onContentChange: () => {
    nextTick(() => {
      controlToggle();
    });
  },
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

onMounted(() => {
  controlToggle();
  nextTick(() => {
    observerBtnScroll();
  });
});

onUpdated(() => {
  controlToggle();
});

onBeforeUnmount(() => {
  destroyEvent();
});
</script>

<style scoped lang="scss">
.resources-doc-container {
  overflow-y: auto;

  .content {
    height: calc(100% - 50px);
  }
}

.ag-markdown-editor {
  height: calc(100vh - 300px);
}

.content-editor {
  height: 100%;
}

// 把编辑器多余高度的背景色涂成和编辑区一样

:deep(.v-note-wrapper .v-note-panel .v-note-edit.divarea-wrapper.single-edit) {
  background-color: var(--ag-bg-dark);
}

.doc-btn-wrapper {
  display: flex;
  align-items: center;
  width: 100%;
  padding-left: 20px;
  margin-top: 8px;
  background: var(--ag-bg-surface);
}

.fixed-doc-btn-wrapper {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1600;
  padding: 10px 0;
  background: var(--ag-bg-surface);
  box-shadow: 0 -2px 4px 0 #0000000f;

  :deep(.bk-button) {
    margin-right: 1px !important;
  }
}

.is-pinned {
  opacity: 0%;
}
</style>
