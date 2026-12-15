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

import type { MaybeRefOrGetter, Ref, ShallowRef } from 'vue';
import {
  InfoBox,
  Message,
} from 'bkui-vue';
import type { IMavonEditorInstance } from '@/components/base/ag-markdown-editor';
import { t } from '@/locales';
import { getAICompletion } from '@/services/source/gateway/ai';
import { getResourceDocPreview } from '@/services/source/gateway/resource';
import {
  createResourceDoc,
  deleteResourceDoc,
  getResourceDocs,
  updateResourceDoc,
} from '@/services/source/gateway/resource-doc';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import {
  type IResourceDocLanguageOption,
  type IResourceDocTarget,
  type ResourceDocEditMode,
  type ResourceDocLanguage,
  buildResourceDocPreviewParams,
  normalizeResourceDocLanguage,
  renderResourceDocMarkdown,
} from '../utils/resource-doc';

export type IResourceDocItem = Omit<IExtractApiReturn<typeof getResourceDocs>[number], 'id'> & {
  id: number | null
};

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
  /** 显式资源 ID；传入时优先于 resource.id，未传时回退至 resource.id */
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

const addActiveSession = (sessionsRef: ShallowRef<ReadonlySet<number>>, sessionId: number) => {
  const next = new Set(sessionsRef.value);
  next.add(sessionId);
  sessionsRef.value = next;
};

const removeActiveSession = (sessionsRef: ShallowRef<ReadonlySet<number>>, sessionId: number) => {
  if (!sessionsRef.value.has(sessionId)) {
    return;
  }
  const next = new Set(sessionsRef.value);
  next.delete(sessionId);
  sessionsRef.value = next;
};

/**
 * 复用资源文档抽屉与资源详情面板的文档状态与操作逻辑：
 * - 统一管理语言选择、加载/预览、创建、更新、删除与 AI 翻译覆盖确认；
 * - 通过请求代次、会话快照与按会话隔离的任务集合，确保资源 ID、语言、目标文档 ID 与加载状态严格对应。
 */
export function useResourceDoc(options: IUseResourceDocOptions) {
  const docData = shallowRef<IResourceDocItem[]>([]);
  const language = shallowRef<ResourceDocLanguage>('zh');
  const isEdited = shallowRef(false);
  const isUpdate = shallowRef(false);
  const markdownDoc = shallowRef('');
  const isLoading = shallowRef(false);
  const currentSession = shallowRef(0);
  const activeSaveSessions = shallowRef<ReadonlySet<number>>(new Set());
  const activeTranslateSessions = shallowRef<ReadonlySet<number>>(new Set());

  const loadedContext = shallowRef<ILoadedDocContext | null>(null);
  const editingTarget = shallowRef<IEditingDocTarget | null>(null);

  let requestSeq = 0;

  const hasLoaded = computed(() => loadedContext.value !== null);
  const isSaving = computed(() => activeSaveSessions.value.has(currentSession.value));
  const isTranslating = computed(() => activeTranslateSessions.value.has(currentSession.value));

  const resolvedGatewayId = computed(() => Number(toValue(options.gatewayId) ?? 0));
  // 显式传入 resourceId 时以其为单一来源，未传时回退至 resource.id
  const resolvedResourceId = computed(() => {
    const explicitId = Number(toValue(options.resourceId) ?? 0);
    if (explicitId) {
      return explicitId;
    }
    const targetResource = toValue(options.resource);
    return Number(targetResource?.id ?? 0);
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
    && hasLoaded.value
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

  /** 在抽屉展开动画开始前同步置入加载态并初始化语言，避免首帧闪空态或残留旧语言 */
  const prepareLoading = (initialLanguage?: string | null) => {
    requestSeq += 1;
    currentSession.value += 1;
    docData.value = [];
    loadedContext.value = null;
    isEdited.value = false;
    isUpdate.value = false;
    editingTarget.value = null;
    markdownDoc.value = '';
    language.value = normalizeResourceDocLanguage(initialLanguage);
    isLoading.value = true;
  };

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
        const params = buildResourceDocPreviewParams(reqResource, previewLanguage);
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

  /** 写操作成功后的文档刷新兜底：全局 HTTP 拦截器已给出错误提示，避免对外抛出未处理的 rejection */
  const refreshDocsSafely = async (loadOptions?: ILoadResourceDocsOptions) => {
    try {
      await loadDocs(loadOptions);
    }
    catch {
      // 刷新失败由全局 HTTP 响应拦截器统一提示，不覆盖已成功的写操作结果
    }
  };

  const reset = () => {
    requestSeq += 1;
    currentSession.value += 1;
    docData.value = [];
    loadedContext.value = null;
    language.value = 'zh';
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
    const originSession = currentSession.value;
    if (activeSaveSessions.value.has(originSession)) {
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

    addActiveSession(activeSaveSessions, originSession);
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
        await refreshDocsSafely();
      }
      return true;
    }
    finally {
      removeActiveSession(activeSaveSessions, originSession);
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
      await refreshDocsSafely();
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
      if (activeTranslateSessions.value.has(originSession)) {
        return;
      }

      addActiveSession(activeTranslateSessions, originSession);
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
          await refreshDocsSafely({ nextLanguage: targetLanguage });
        }
      }
      finally {
        removeActiveSession(activeTranslateSessions, originSession);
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
    hasLoaded,
    isEmpty,
    isEdited: readonly(isEdited),
    isUpdate: readonly(isUpdate),
    isLoading: readonly(isLoading),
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
  };
}
