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
    <section class="content p-14px">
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
              @click="() => handleSelectLanguage(item.value)"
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
              @click="handleTranslateClick"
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
            @click="() => handleEditMarkdown('create')"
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
            :hljs="hljs"
            :toolbars="toolbars"
            :tab-size="4"
            :xss-options="MARKDOWN_XSS_OPTIONS"
            @full-screen="handleFullscreen"
          />
        </div>
      </div>
    </section>
    <template v-if="showFooter && !isEmpty">
      <div
        v-if="isAdsorb"
        class="doc-btn-wrapper"
        :class="[`${docRootClass}-btn`]"
      >
        <template v-if="isEdited">
          <BkButton
            class="mr-8px min-w-88px"
            theme="primary"
            :loading="isSaving"
            @click="handleSaveMarkdown"
          >
            {{ isUpdate ? t('更新') : t('提交') }}
          </BkButton>
          <BkButton
            class="min-w-88px"
            @click="handleCancelMarkdown"
          >
            {{ t('取消') }}
          </BkButton>
        </template>
        <template v-else>
          <BkButton
            class="mr-8px w-88px"
            theme="primary"
            @click="() => handleEditMarkdown('edit')"
          >
            {{ t('修改') }}
          </BkButton>
          <BkPopConfirm
            :title="t('确认要删除该文档？')"
            :content="t('将删除相关配置，不可恢复，请确认是否删除')"
            width="288"
            trigger="click"
            @confirm="handleDeleteMarkdown"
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
            @click="handleSaveMarkdown"
          >
            {{ isUpdate ? t('更新') : t('提交') }}
          </BkButton>
          <BkButton
            class="w-88px"
            @click="handleCancelMarkdown"
          >
            {{ t('取消') }}
          </BkButton>
        </template>
        <template v-else>
          <BkButton
            class="mr-5px min-w-88px"
            theme="primary"
            @click="() => handleEditMarkdown('edit')"
          >
            {{ t('修改') }}
          </BkButton>
          <BkPopConfirm
            :title="t('确认要删除该文档？')"
            :content="t('将删除相关配置，不可恢复，请确认是否删除')"
            width="288"
            trigger="click"
            @confirm="handleDeleteMarkdown"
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
import {
  createResourceDoc,
  deleteResourceDoc,
  getResourceDocs,
  updateResourceDoc,
} from '@/services/source/gateway/resource-doc';
import { getResourceDocPreview } from '@/services/source/gateway/resource';
import { getAICompletion } from '@/services/source/gateway/ai';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import type { IResourceImportDocPreviewInputSLZ } from '@/services/types/gateway/resource.ts';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useStage } from '@/stores/useStage';
import { cloneDeep } from 'lodash-es';
import {
  InfoBox,
  Message,
} from 'bkui-vue';
import { useRouteParams } from '@vueuse/router';
import AiBluekingButton from '@/components/ai/ai-blueking-button/Index.vue';
import AgMarkdownEditor from '@/components/base/ag-markdown-editor';
import { MARKDOWN_XSS_OPTIONS } from '@/constants/markdown-xss-options';
import { highlightCode } from '@/utils/highlight';
import MarkdownIt from 'markdown-it';
import hljs from 'highlight.js/lib/common';

type IDocItem = Omit<IExtractApiReturn<typeof getResourceDocs>[number], 'id'> & {
  id: number | null
};

interface IMarkdownEditorInstance {
  s_fullScreen?: boolean
}

interface IResourceDocViewerTarget {
  id?: number
  name?: string
  method?: string
  path?: string
  backend?: {
    name?: string
    config?: Record<string, unknown>
  }
  doc?: unknown
  _localId?: unknown
  _unchecked?: unknown
}

interface IProps {
  curResource?: IResourceDocViewerTarget
  source?: string
  docRootClass?: string
  showFooter?: boolean
  showCreateBtn?: boolean
  isPreview?: boolean
}

const {
  curResource = {},
  source = '', // side 侧边栏引用
  docRootClass = '',
  // 自定义类
  showFooter = true,
  // 是否显示底部按钮
  showCreateBtn = true,
  // 是否显示"立即创建"按钮
  isPreview = false, // 是否获取预览文档，决定调用的接口
} = defineProps<IProps>();

const emit = defineEmits<{
  'fetch': [void]
  'on-update': [type: string, isUpdate?: boolean]
}>();

const { t } = useI18n();
const stageStore = useStage();
const featureFlagStore = useFeatureFlag();
const gatewayId = useRouteParams('id', 0, { transform: Number });

const languagesData = ref([{
  label: t('中文文档'),
  value: 'zh',
},
{
  label: t('英文文档'),
  value: 'en',
}]);
const isEmpty = ref(false);
const isUpdate = ref(false);
const markdownDoc = ref('');
const markdownHtml = ref('');
const docData = ref<IDocItem[]>([]);
const isEdited = ref(false); // 是否是编辑
const language = ref('zh');
const isSaving = ref(false);
const docId = ref<number | string>('');
// const hasResourceDoc = ref(false); // 是否有文档内容
const markdownRef = useTemplateRef<IMarkdownEditorInstance>('markdownRef');
const toolbars = ref<Record<string, boolean>>({
  bold: true,
  italic: true,
  header: true,
  underline: true,
  strikethrough: false,
  mark: true,
  superscript: false,
  subscript: false,
  quote: true,
  ol: true,
  ul: true,
  link: true,
  imagelink: false,
  code: true,
  table: true,
  fullscreen: true,
  readmodel: true,
  htmlcode: false,
  help: false,
  /* 1.3.5 */
  undo: false,
  redo: false,
  trash: false,
  save: false,
  /* 1.4.2 */
  navigation: false,
  /* 2.1.8 */
  alignleft: true,
  aligncenter: true,
  alignright: true,
  /* 2.2.1 */
  subfield: true,
  preview: true,
});
const isTranslating = ref(false);

const resourcesHeight = computed(() => {
  if (source === 'side') {
    return 'height: calc(100vh - 57px)';
  }
  if (stageStore.getNotUpdatedStages?.length) {
    return 'height: calc(100vh - 218px)';
  }
  return 'height: calc(100vh - 176px)';
});

const fixedBtnLeft = computed(() => {
  if (source === 'side') {
    return 'padding-left: 20px';
  }
  return 'padding-left: 24px';
});

const hasDoc = computed(() => {
  const cnDoc = docData.value.find(e => e.language === 'zh')?.id;
  const enDoc = docData.value.find(e => e.language === 'en')?.id;
  return cnDoc || enDoc;
});

const hasDocByLanguage = (lang: string) => !!docData.value.find(e => e.language === lang)?.id;

// 渲染highlight的markdown
const renderHljsMd = (content: string) => {
  const md = new MarkdownIt({
    linkify: false,
    html: true,
    breaks: true,
    highlight: (str: string, lang: string) => highlightCode(str, lang, true),
  });
  markdownHtml.value = md.render(content);
};

// 编辑markdown
const handleEditMarkdown = (type: string) => {
  isEmpty.value = false;
  isEdited.value = true;

  isUpdate.value = type === 'edit'; // 是否是更新
  emit('on-update', 'update', isUpdate.value);
  const docDataItem = cloneDeep(docData.value).find(e => e.language === language.value);
  markdownDoc.value = docDataItem?.content ?? '';
  controlToggle();
};

const isFullscreen = ref(false);
const handleFullscreen = (full: boolean) => {
  isFullscreen.value = full;
};

// 获取文档信息
const initData = async () => {
  if (!isPreview) {
    docData.value = await getResourceDocs(gatewayId.value, curResource.id ?? 0);
  }
  else {
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const { backend, doc, _localId, _unchecked, ...restOfCurResource } = curResource;

    const params: IResourceImportDocPreviewInputSLZ = {
      review_resource: {
        ...restOfCurResource,
        backend_name: backend?.name,
        backend_config: { ...backend?.config },
      },
      doc_language: language.value,
    };

    const res = await getResourceDocPreview(gatewayId.value, params);
    docData.value.push({
      id: null,
      language: language.value,
      content: res.doc,
    });
  }
  // 根据语言找到是否有文档内容
  handleDocDataWithLanguage();
};

// 保存markdown
const handleSaveMarkdown = async () => {
  if (!markdownDoc.value) {
    Message({
      theme: 'error',
      message: t('请输入文档内容'),
    });
    return false;
  }
  try {
    const data = {
      language: language.value,
      content: markdownDoc.value,
    };
    isSaving.value = true;
    if (docId.value) {
      // 更新
      await updateResourceDoc(gatewayId.value, curResource.id ?? 0, data, Number(docId.value));
    }
    else {
      // 新增
      await createResourceDoc(gatewayId.value, curResource.id ?? 0, data);
    }
    isEdited.value = false;
    Message({
      theme: 'success',
      message: t('保存成功！'),
    });
    controlToggle();
    initData();
    // 执行列表的方法
    emit('fetch');
  }
  finally {
    isSaving.value = false;
  }
};

const handleCancelMarkdown = () => {
  isEdited.value = false;
  emit('on-update', 'cancel');
};

// 删除文档
const handleDeleteMarkdown = async () => {
  await deleteResourceDoc(gatewayId.value, curResource.id ?? 0, Number(docId.value));
  Message({
    message: t('删除成功'),
    theme: 'success',
  });
  initData();
  // 执行列表的方法
  emit('fetch');
  controlToggle();
};

const handleSelectLanguage = (payload: string) => {
  // 如果相同 则return
  if (payload === language.value) return;
  language.value = payload;
  handleDocDataWithLanguage();
  controlToggle();
};

// 根据语言找到是否有文档内容
const handleDocDataWithLanguage = () => {
  if (!isPreview) {
    const docDataItem = cloneDeep(docData.value).find(e => e.language === language.value);
    docId.value = docDataItem?.id ?? '';
    isEmpty.value = !docDataItem?.id;
    markdownDoc.value = docDataItem?.content ?? '';
    renderHljsMd(docDataItem?.content ?? '');
  }
  else {
    // 预览资源文档会走到这里
    const content = docData.value[0]?.content ?? '';
    markdownDoc.value = content;
    renderHljsMd(content);
  }
};

const handleTranslateClick = async () => {
  if (isTranslating.value || !hasDocByLanguage(language.value)) {
    return;
  }

  const targetLanguage = language.value === 'zh' ? 'en' : 'zh';
  const input = docData.value.find(item => item.language === language.value)?.content;
  if (!input) {
    return;
  }

  const targetDocId = docData.value.find(item => item.language === targetLanguage)?.id;
  const requestGatewayId = gatewayId.value;
  const resourceId = curResource.id ?? 0;
  const translate = async () => {
    if (isTranslating.value) {
      return;
    }
    isTranslating.value = true;
    try {
      const { content } = await getAICompletion(requestGatewayId, {
        inputs: {
          input,
          type: 'doc_translate',
          enable_streaming: false,
          language: targetLanguage,
        },
      });
      if (content === null) {
        Message({
          theme: 'warning',
          message: t('AI 未返回内容，请重试'),
        });
        return;
      }

      const data = {
        language: targetLanguage,
        content,
      };
      if (targetDocId) {
        await updateResourceDoc(requestGatewayId, resourceId, data, targetDocId);
      }
      else {
        await createResourceDoc(requestGatewayId, resourceId, data);
      }

      const lang = targetLanguage === 'zh' ? t('中文') : t('英文');
      Message({
        theme: 'success',
        message: targetDocId ? t('{lang}文档更新成功', { lang }) : t('{lang}文档创建成功', { lang }),
      });
      initData();
      emit('fetch');
    }
    finally {
      isTranslating.value = false;
    }
  };

  if (targetDocId) {
    InfoBox({
      title: t('文档已存在，确定更新吗？'),
      infoType: 'warning',
      confirmText: t('更新'),
      cancelText: t('取消'),
      onConfirm: translate,
    });
    return;
  }

  Message({
    theme: 'primary',
    message: t('获取翻译中'),
  });
  await translate();
};

// 是否吸附
const isAdsorb = ref(false);

// 元素滚动判断元素是否吸顶
const controlToggle = () => {
  const el = document.querySelector(`.${docRootClass}-btn`);
  const bottomDistance = el?.getBoundingClientRect()?.bottom;
  // 是否吸附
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
  const container = document.querySelector(`.${docRootClass}`);
  container?.addEventListener('scroll', controlToggle);

  if (resizeObserver) {
    resizeObserver.disconnect();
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
  const container = document.querySelector(`.${docRootClass}`);
  container?.removeEventListener('scroll', controlToggle);

  resizeObserver?.disconnect();
};

const escHandler = (e: KeyboardEvent) => {
  if (e.code === 'Escape') {
    if (markdownRef.value?.s_fullScreen) {
      markdownRef.value.s_fullScreen = false;
    }
  }
};

onMounted(() => {
  initData();
  // 初始化判断按钮组是否吸附
  controlToggle();
  nextTick(() => {
    observerBtnScroll();
  });

  document.addEventListener('keydown', escHandler);

  // mitt.on('side-toggle', () => {
  //   controlToggle();
  // });
});

onUnmounted(() => {
  document.removeEventListener('keydown', escHandler);
  // mitt.off('side-toggle');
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

  // transition: .3s;

  :deep(.bk-button) {
    margin-right: 1px !important;
  }
}

.is-pinned {
  opacity: 0%;
}
</style>
