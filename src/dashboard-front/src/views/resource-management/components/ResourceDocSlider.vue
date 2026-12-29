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
  <div>
    <BkSideslider
      v-model:is-show="isShow"
      quick-close
      :title="resource.name"
      width="780"
      ext-cls="resource-doc-slider"
      v-bind="$attrs"
      @shown="handleShown"
      @hidden="handleHidden"
    >
      <template #default>
        <BkLoading
          :loading="isLoading || isTranslating"
          class="resource-doc-slider-loading"
          :class="{ 'is-editing': isEdited && !isEmpty }"
        >
          <main
            class="resource-doc-slider-main pt-24px px-24px"
            :class="isEdited && !isEmpty ? 'pb-16px' : 'pb-24px'"
          >
            <div
              class="ag-markdown-view"
              :class="isEdited ? '' : 'text-center'"
            >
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
            <div
              v-show="!isEmpty"
              class="resource-doc-slider-body"
            >
              <div class="ag-markdown-view resource-doc-slider-head">
                <h3> {{ language === 'zh' ? t('请求方法/请求路径') : 'Method/Path' }} </h3>
                <p class="pb-15px">
                  <span
                    class="ag-tag"
                    :class="resource.method?.toLowerCase() ?? ''"
                  >{{ resource.method }}</span>
                  {{ resource.path }}
                </p>
              </div>
              <div
                v-show="!isEdited"
                id="resource-doc-markdown"
                ref="markdownViewRef"
                v-bk-xss-html="markdownHtml"
                class="ag-markdown-view"
              />
              <div
                v-if="isEdited"
                class="resource-doc-slider-editor"
              >
                <AgMarkdownEditor
                  v-model="markdownDoc"
                  class="resource-doc-slider-editor-inner"
                  :subfield="false"
                  :tab-size="4"
                  theme="dark"
                  :toolbars="RESOURCE_DOC_EDITOR_TOOLBARS"
                />
              </div>
            </div>
          </main>
        </BkLoading>
      </template>
      <!--  底部按钮  -->
      <template
        v-if="showFooter && hasLoaded && !isLoading && !isEmpty"
        #footer
      >
        <div>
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
              class="mr-8px min-w-88px"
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
      </template>
    </BkSideslider>
  </div>
</template>

<script setup lang="ts">
import { useRouteParams } from '@vueuse/router';
import AiBluekingButton from '@/components/ai/ai-blueking-button/Index.vue';
import AgMarkdownEditor from '@/components/base/ag-markdown-editor';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';
import { useResourceDoc } from '../hooks/use-resource-doc';
import {
  type IResourceDocTarget,
  RESOURCE_DOC_EDITOR_TOOLBARS,
  enhanceResourceDocCodeBlocks,
} from '../utils/resource-doc';

interface IProps {
  resource?: IResourceDocTarget
  showFooter?: boolean
  showCreateBtn?: boolean
  isPreview?: boolean
  previewLang?: string | null
}

const isShow = defineModel<boolean>({
  required: true,
  default: false,
});

const {
  resource = {} as IResourceDocTarget,
  showFooter = true,
  showCreateBtn = true,
  isPreview = false,
  previewLang = null,
} = defineProps<IProps>();

const emit = defineEmits<{
  'fetch': [void]
  'on-update': [type: string, isUpdate?: boolean]
}>();

const { t } = useI18n();
const featureFlagStore = useFeatureFlag();
const gatewayId = useRouteParams('id', 0, { transform: Number });

const markdownViewRef = useTemplateRef<HTMLElement>('markdownViewRef');

useMarkdownTables(markdownViewRef);

// --- 共享文档操作与抽屉生命周期开始 ---
const syncCodeCopyButtons = () => {
  if (isPreview || isEdited.value) {
    return;
  }
  nextTick(() => {
    enhanceResourceDocCodeBlocks(markdownViewRef.value, t('复制'));
  });
};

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
  prepareLoading,
  loadDocs,
  reset,
  selectLanguage,
  startEdit,
  cancelEdit,
  saveDoc,
  deleteDoc,
  translateDoc,
} = useResourceDoc({
  gatewayId,
  resource: () => resource,
  isPreview: () => isPreview,
  previewLang: () => previewLang,
  onFetch: () => emit('fetch'),
  onEditStateChange: (type, updated) => emit('on-update', type, updated),
  onContentChange: syncCodeCopyButtons,
});

watch(
  isShow,
  (visible) => {
    if (visible) {
      prepareLoading(previewLang ?? 'zh');
    }
  },
  { immediate: true },
);

const handleShown = () => {
  loadDocs({
    initialLanguage: previewLang ?? 'zh',
    resetEdit: true,
    resetSession: true,
  });
};

const handleHidden = () => {
  reset();
};
// --- 共享文档操作与抽屉生命周期结束 ---
</script>

<style lang="scss" scoped>
:global(.resource-doc-slider .bk-modal-body) {
  display: flex;
  flex-direction: column;
  height: 100%;
}

:global(.resource-doc-slider .bk-modal-header),
:global(.resource-doc-slider .bk-modal-footer) {
  flex-shrink: 0;
}

:global(.resource-doc-slider .bk-modal-content) {
  flex: 1;
  height: auto !important;
  min-height: 0;
  overflow-y: auto;
}

:global(.resource-doc-slider .bk-modal-footer) {
  position: relative;
  bottom: auto;
}

:global(.resource-doc-slider .bk-sideslider-footer) {
  height: 48px;
  margin-top: 0;
  background: var(--ag-bg-subtle);
  border-top: 1px solid var(--ag-border-color);
}

.resource-doc-slider-loading {
  min-height: 100%;

  &.is-editing {
    display: flex;
    flex-direction: column;
    height: 100%;

    .resource-doc-slider-main,
    .resource-doc-slider-body {
      display: flex;
      flex: 1;
      flex-direction: column;
      min-height: 0;
    }

    .resource-doc-slider-head {
      flex-shrink: 0;
    }

    .resource-doc-slider-editor {
      flex: 1;
      min-height: 360px;
    }

    .resource-doc-slider-editor-inner {
      height: 100%;
    }
  }
}
</style>
