/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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

import type { MaybeRefOrGetter, Ref } from 'vue';
import MarkdownIt from 'markdown-it';
import {
  InfoBox,
  Message,
} from 'bkui-vue';
import type {
  IMavonEditorInstance,
  IMavonEditorToolbars,
} from '@/components/base/ag-markdown-editor';
import { t } from '@/locales';
import { getAICompletion } from '@/services/source/gateway/ai';
import { getResourceDocPreview } from '@/services/source/gateway/resource';
import {
  createResourceDoc,
  deleteResourceDoc,
  getResourceDocs,
  updateResourceDoc,
} from '@/services/source/gateway/resource-doc';
import type { IResourceImportDocPreviewInputSLZ } from '@/services/types/gateway/resource.ts';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import { createCodeCopyButton } from '@/utils/copy';
import { highlightCode } from '@/utils/highlight';

export type ResourceDocLanguage = 'zh' | 'en';
export type ResourceDocEditMode = 'create' | 'edit';

export type IResourceDocItem = Omit<IExtractApiReturn<typeof getResourceDocs>[number], 'id'> & {
  id: number | null
};

export interface IResourceDocBackend {
  name?: string
  config?: object | null
}

export interface IResourceDocTarget {
  id?: number | null
  name?: string
  method?: string
  path?: string
  backend?: IResourceDocBackend
  doc?: unknown
  _localId?: unknown
  _unchecked?: unknown
}

export interface IResourceDocLanguageOption {
  label: string
  value: ResourceDocLanguage
}

export interface ILoadResourceDocsOptions {
  /** 加载前初始化当前语言（例如导入预览指定默认语言） */
  initialLanguage?: string | null
  /** 加载成功后平滑切换至指定语言（例如 AI 翻译完成后） */
  nextLanguage?: ResourceDocLanguage
  /** 是否退出当前编辑态并清空编辑目标 */
  resetEdit?: boolean
  /** 是否开启新的资源会话并清空旧文档，避免切换资源时残留旧 docId */
  resetSession?: boolean
}

export interface IUseResourceDocOptions {
  gatewayId: MaybeRefOrGetter<number>
  resource: MaybeRefOrGetter<IResourceDocTarget | undefined>
  /** 可选兜底资源 ID，在调用方单独传入 resourceId 时生效 */
  resourceId?: MaybeRefOrGetter<number | null | undefined>
  /** 是否为导入预览模式（未落库的新增资源调用预览接口） */
  isPreview?: MaybeRefOrGetter<boolean>
  /** 导入预览模式指定的文档语言 */
  previewLang?: MaybeRefOrGetter<string | null | undefined>
  /** 文档保存、删除或翻译更新成功后的回调 */
  onFetch?: () => void
  /** 进入编辑态或取消编辑态时的回调 */
  onEditStateChange?: (type: 'update' | 'cancel', isUpdate?: boolean) => void
  /** 渲染内容或视图模式变化后的回调（用于增强代码块复制或重算吸底按钮） */
  onContentChange?: () => void
  /** Markdown 编辑器实例引用，用于监听 Esc 退出全屏 */
  editorRef?: Readonly<Ref<IMavonEditorInstance | null>>
}

interface ILoadedDocContext {
  gatewayId: number
  resourceId: number | null
  isPreview: boolean
}

interface IEditingDocTarget {
  gatewayId: number
  resourceId: number
  language: ResourceDocLanguage
  docId: number | null
}

/** 资源文档 Markdown 编辑器统一工具栏配置 */
export const RESOURCE_DOC_EDITOR_TOOLBARS: IMavonEditorToolbars = {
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
  undo: false,
  redo: false,
  trash: false,
  save: false,
  navigation: false,
  alignleft: true,
  aligncenter: true,
  alignright: true,
  subfield: true,
  preview: true,
};

const markdownRenderer = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

/** 规范化资源文档语言，仅接受 zh / en，默认回退为 zh */
export const normalizeResourceDocLanguage = (lang?: string | null): ResourceDocLanguage => (
  lang === 'en' ? 'en' : 'zh'
);

/** 将资源文档 Markdown 内容渲染为带代码高亮的 HTML */
export const renderResourceDocMarkdown = (content: string): string => (
  content ? markdownRenderer.render(content) : ''
);

/** 为预览容器中的代码块包裹复制按钮，跳过已包裹节点避免重复嵌套 */
export const enhanceResourceDocCodeBlocks = (container: HTMLElement | null, copyTitle = t('复制')): void => {
  if (!container) {
    return;
  }

  container.querySelectorAll('pre').forEach((preEl) => {
    if (preEl.parentElement?.classList.contains('pre-wrapper')) {
      return;
    }

    const parentDiv = document.createElement('div');
    const codeBox = document.createElement('div');
    const codeEl = preEl.querySelector('code');
    const code = codeEl?.innerText ?? codeEl?.textContent ?? '';

    parentDiv.className = 'pre-wrapper';
    codeBox.className = 'code-box';
    parentDiv.appendChild(createCodeCopyButton(code, copyTitle));
    if (codeEl) {
      codeBox.appendChild(codeEl);
    }
    preEl.appendChild(codeBox);
    preEl.parentNode?.replaceChild(parentDiv, preEl);
    parentDiv.appendChild(preEl);
  });
};

const buildPreviewParams = (
  resource: IResourceDocTarget,
  docLanguage: ResourceDocLanguage,
): IResourceImportDocPreviewInputSLZ => {
  const { backend, doc: _doc, _localId, _unchecked, ...restOfResource } = resource;

  return {
    review_resource: {
      ...restOfResource,
      backend_name: backend?.name,
      backend_config: { ...backend?.config },
    },
    doc_language: docLanguage,
  };
};

/**
 * 复用资源文档抽屉与资源详情面板的文档状态与操作逻辑：
 * - 统一管理语言选择、加载/预览、创建、更新、删除与 AI 翻译覆盖确认；
 * - 通过请求代次与会话快照确保资源 ID、语言和目标文档 ID 在异步操作中严格对应。
 */
export function useResourceDoc(options: IUseResourceDocOptions) {
  const docData = shallowRef<IResourceDocItem[]>([]);
  const language = shallowRef<ResourceDocLanguage>('zh');
  const isEdited = shallowRef(false);
  const isUpdate = shallowRef(false);
  const markdownDoc = shallowRef('');
  const isLoading = shallowRef(false);
  const currentSession = shallowRef(0);
  const activeSaveSession = shallowRef<number | null>(null);
  const activeTranslateSession = shallowRef<number | null>(null);

  const loadedContext = shallowRef<ILoadedDocContext | null>(null);
  const editingTarget = shallowRef<IEditingDocTarget | null>(null);

  let requestSeq = 0;

  const isSaving = computed(() => activeSaveSession.value === currentSession.value);
  const isTranslating = computed(() => activeTranslateSession.value === currentSession.value);

  const resolvedGatewayId = computed(() => Number(toValue(options.gatewayId) ?? 0));
  const resolvedResourceId = computed(() => {
    const targetResource = toValue(options.resource);
    return Number(targetResource?.id ?? toValue(options.resourceId) ?? 0);
  });
  const resolvedIsPreview = computed(() => Boolean(toValue(options.isPreview)));

  const languagesData = computed<IResourceDocLanguageOption[]>(() => [
    {
      label: t('中文文档'),
      value: 'zh',
    },
    {
      label: t('英文文档'),
      value: 'en',
    },
  ]);

  const currentDoc = computed(() => docData.value.find(item => item.language === language.value) ?? null);
  const docId = computed<number | null>(() => currentDoc.value?.id ?? null);
  const hasDoc = computed(() => docData.value.some(item => Boolean(item.id)));
  const isEmpty = computed(() => (
    !isLoading.value
    && !resolvedIsPreview.value
    && !isEdited.value
    && !docId.value
  ));
  const markdownHtml = computed(() => renderResourceDocMarkdown(currentDoc.value?.content ?? ''));

  const hasDocByLanguage = (lang: ResourceDocLanguage): boolean => (
    Boolean(docData.value.find(item => item.language === lang)?.id)
  );

  // 获取当前已加载文档所属的有效资源上下文，避免未刷新前与外部 props 产生错配
  const resolveActiveContext = () => ({
    gatewayId: loadedContext.value?.gatewayId ?? resolvedGatewayId.value,
    resourceId: loadedContext.value?.resourceId ?? resolvedResourceId.value,
  });

  const loadDocs = async (loadOptions: ILoadResourceDocsOptions = {}) => {
    if (loadOptions.resetSession) {
      currentSession.value += 1;
      docData.value = [];
      loadedContext.value = null;
      markdownDoc.value = '';
    }

    if (loadOptions.resetEdit) {
      isEdited.value = false;
      isUpdate.value = false;
      editingTarget.value = null;
    }

    if (loadOptions.initialLanguage !== undefined) {
      language.value = normalizeResourceDocLanguage(loadOptions.initialLanguage);
    }

    const currentReqSeq = ++requestSeq;
    const reqGatewayId = resolvedGatewayId.value;
    const reqResource = toValue(options.resource) ?? {};
    const reqResourceId = resolvedResourceId.value;
    const previewMode = resolvedIsPreview.value;
    const previewLanguage = normalizeResourceDocLanguage(toValue(options.previewLang) ?? language.value);

    // 非预览模式下无有效资源 ID 时直接清空并返回，不发起无效请求
    if (!previewMode && !reqResourceId) {
      docData.value = [];
      loadedContext.value = null;
      markdownDoc.value = '';
      isLoading.value = false;
      options.onContentChange?.();
      return;
    }

    isLoading.value = true;
    try {
      let nextDocs: IResourceDocItem[] = [];
      if (!previewMode) {
        const res = await getResourceDocs(reqGatewayId, reqResourceId);
        nextDocs = Array.isArray(res) ? res : [];
      }
      else {
        const params = buildPreviewParams(reqResource, previewLanguage);
        const res = await getResourceDocPreview(reqGatewayId, params);
        nextDocs = [{
          id: null,
          language: previewLanguage,
          content: res.doc,
        }];
      }

      if (currentReqSeq !== requestSeq) {
        return;
      }

      docData.value = nextDocs;
      loadedContext.value = {
        gatewayId: reqGatewayId,
        resourceId: previewMode ? null : reqResourceId,
        isPreview: previewMode,
      };

      if (loadOptions.nextLanguage && !isEdited.value) {
        language.value = loadOptions.nextLanguage;
      }

      if (!isEdited.value) {
        markdownDoc.value = currentDoc.value?.content ?? '';
      }
    }
    finally {
      if (currentReqSeq === requestSeq) {
        isLoading.value = false;
        options.onContentChange?.();
      }
    }
  };

  const reset = () => {
    requestSeq += 1;
    currentSession.value += 1;
    docData.value = [];
    loadedContext.value = null;
    isEdited.value = false;
    isUpdate.value = false;
    editingTarget.value = null;
    markdownDoc.value = '';
    isLoading.value = false;
  };

  const selectLanguage = (nextLanguage: ResourceDocLanguage) => {
    if (isEdited.value || nextLanguage === language.value) {
      return;
    }
    language.value = nextLanguage;
    markdownDoc.value = currentDoc.value?.content ?? '';
    options.onContentChange?.();
  };

  const startEdit = (mode: ResourceDocEditMode) => {
    if (resolvedIsPreview.value || isLoading.value) {
      return;
    }

    const { gatewayId, resourceId } = resolveActiveContext();
    const targetLanguage = language.value;
    const targetDoc = docData.value.find(item => item.language === targetLanguage);
    const targetDocId = targetDoc?.id ?? null;

    editingTarget.value = {
      gatewayId,
      resourceId,
      language: targetLanguage,
      docId: targetDocId,
    };
    isUpdate.value = mode === 'edit' && Boolean(targetDocId);
    markdownDoc.value = targetDoc?.content ?? '';
    isEdited.value = true;

    options.onEditStateChange?.('update', isUpdate.value);
    options.onContentChange?.();
  };

  const cancelEdit = () => {
    isEdited.value = false;
    isUpdate.value = false;
    editingTarget.value = null;
    markdownDoc.value = currentDoc.value?.content ?? '';

    options.onEditStateChange?.('cancel');
    options.onContentChange?.();
  };

  const saveDoc = async (): Promise<boolean> => {
    if (isSaving.value) {
      return false;
    }
    if (!markdownDoc.value) {
      Message({
        theme: 'error',
        message: t('请输入文档内容'),
      });
      return false;
    }

    const activeContext = resolveActiveContext();
    const target: IEditingDocTarget = editingTarget.value ?? {
      gatewayId: activeContext.gatewayId,
      resourceId: activeContext.resourceId,
      language: language.value,
      docId: docId.value,
    };
    if (!target.resourceId) {
      return false;
    }

    const originSession = currentSession.value;
    activeSaveSession.value = originSession;
    try {
      const payload = {
        language: target.language,
        content: markdownDoc.value,
      };
      if (target.docId) {
        await updateResourceDoc(target.gatewayId, target.resourceId, payload, target.docId);
      }
      else {
        await createResourceDoc(target.gatewayId, target.resourceId, payload);
      }

      Message({
        theme: 'success',
        message: t('保存成功！'),
      });
      options.onFetch?.();

      if (originSession === currentSession.value) {
        isEdited.value = false;
        isUpdate.value = false;
        editingTarget.value = null;
        await loadDocs();
      }
      return true;
    }
    finally {
      if (activeSaveSession.value === originSession) {
        activeSaveSession.value = null;
      }
    }
  };

  const deleteDoc = async (): Promise<boolean> => {
    const { gatewayId, resourceId } = resolveActiveContext();
    const targetDocId = docId.value;
    if (!resourceId || !targetDocId) {
      return false;
    }

    const originSession = currentSession.value;
    await deleteResourceDoc(gatewayId, resourceId, targetDocId);
    Message({
      message: t('删除成功'),
      theme: 'success',
    });
    options.onFetch?.();

    if (originSession === currentSession.value) {
      await loadDocs();
    }
    return true;
  };

  const translateDoc = async (): Promise<void> => {
    if (isTranslating.value || !hasDocByLanguage(language.value)) {
      return;
    }

    const sourceLanguage = language.value;
    const targetLanguage: ResourceDocLanguage = sourceLanguage === 'zh' ? 'en' : 'zh';
    const input = docData.value.find(item => item.language === sourceLanguage)?.content;
    if (!input) {
      return;
    }

    const { gatewayId: requestGatewayId, resourceId: requestResourceId } = resolveActiveContext();
    if (!requestResourceId) {
      return;
    }

    const targetDocId = docData.value.find(item => item.language === targetLanguage)?.id ?? null;
    const originSession = currentSession.value;

    const executeTranslate = async () => {
      if (activeTranslateSession.value === originSession) {
        return;
      }

      activeTranslateSession.value = originSession;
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

        const payload = {
          language: targetLanguage,
          content,
        };
        if (targetDocId) {
          await updateResourceDoc(requestGatewayId, requestResourceId, payload, targetDocId);
        }
        else {
          await createResourceDoc(requestGatewayId, requestResourceId, payload);
        }

        const lang = targetLanguage === 'zh' ? t('中文') : t('英文');
        Message({
          theme: 'success',
          message: targetDocId ? t('{lang}文档更新成功', { lang }) : t('{lang}文档创建成功', { lang }),
        });
        options.onFetch?.();

        if (originSession === currentSession.value) {
          await loadDocs({ nextLanguage: targetLanguage });
        }
      }
      finally {
        if (activeTranslateSession.value === originSession) {
          activeTranslateSession.value = null;
        }
      }
    };

    if (targetDocId) {
      InfoBox({
        title: t('文档已存在，确定更新吗？'),
        infoType: 'warning',
        confirmText: t('更新'),
        cancelText: t('取消'),
        onConfirm: executeTranslate,
      });
      return;
    }

    Message({
      theme: 'primary',
      message: t('获取翻译中'),
    });
    await executeTranslate();
  };

  if (getCurrentScope()) {
    onScopeDispose(() => {
      requestSeq += 1;
      currentSession.value += 1;
    });
  }

  if (options.editorRef && typeof document !== 'undefined') {
    const handleEscKeydown = (event: KeyboardEvent) => {
      if (event.code === 'Escape' && options.editorRef?.value?.s_fullScreen) {
        options.editorRef.value.s_fullScreen = false;
      }
    };
    document.addEventListener('keydown', handleEscKeydown);
    if (getCurrentScope()) {
      onScopeDispose(() => {
        document.removeEventListener('keydown', handleEscKeydown);
      });
    }
  }

  return {
    languagesData,
    language: readonly(language),
    docData: readonly(docData),
    docId,
    hasDoc,
    hasDocByLanguage,
    isEmpty,
    isEdited: readonly(isEdited),
    isUpdate: readonly(isUpdate),
    isLoading: readonly(isLoading),
    isSaving,
    isTranslating,
    markdownDoc,
    markdownHtml,
    loadDocs,
    reset,
    selectLanguage,
    startEdit,
    cancelEdit,
    saveDoc,
    deleteDoc,
    translateDoc,
  };
}
