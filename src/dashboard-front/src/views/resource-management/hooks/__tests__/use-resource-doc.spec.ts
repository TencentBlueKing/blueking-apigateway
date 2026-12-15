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

import { effectScope, ref, shallowRef } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const {
  createResourceDocMock,
  deleteResourceDocMock,
  getAICompletionMock,
  getResourceDocPreviewMock,
  getResourceDocsMock,
  infoBoxMock,
  messageMock,
  updateResourceDocMock,
} = vi.hoisted(() => ({
  createResourceDocMock: vi.fn(),
  deleteResourceDocMock: vi.fn(),
  getAICompletionMock: vi.fn(),
  getResourceDocPreviewMock: vi.fn(),
  getResourceDocsMock: vi.fn(),
  infoBoxMock: vi.fn(),
  messageMock: vi.fn(),
  updateResourceDocMock: vi.fn(),
}));

vi.mock('bkui-vue', () => ({
  InfoBox: infoBoxMock,
  Message: messageMock,
}));

vi.mock('@/locales', () => ({
  t: (key: string, params?: Record<string, string | number>) => {
    if (!params) {
      return key;
    }
    return key.replace(/\{(\w+)\}/g, (_match, name) => String(params[name] ?? ''));
  },
}));

vi.mock('@/services/source/gateway/resource-doc', () => ({
  createResourceDoc: createResourceDocMock,
  deleteResourceDoc: deleteResourceDocMock,
  getResourceDocs: getResourceDocsMock,
  updateResourceDoc: updateResourceDocMock,
}));

vi.mock('@/services/source/gateway/resource', () => ({
  getResourceDocPreview: getResourceDocPreviewMock,
}));

vi.mock('@/services/source/gateway/ai', () => ({
  getAICompletion: getAICompletionMock,
}));

vi.mock('@/utils/highlight', () => ({
  highlightCode: (str: string) => str,
}));

import type { IResourceDocTarget } from '../../utils/resource-doc';
import { useResourceDoc } from '../use-resource-doc';

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return {
    promise,
    resolve,
    reject,
  };
};

describe('views/resource-management/hooks/use-resource-doc', () => {
  beforeEach(() => {
    createResourceDocMock.mockReset();
    deleteResourceDocMock.mockReset();
    getAICompletionMock.mockReset();
    getResourceDocPreviewMock.mockReset();
    getResourceDocsMock.mockReset();
    infoBoxMock.mockReset();
    messageMock.mockReset();
    updateResourceDocMock.mockReset();
  });

  it('语言切换、空态派生与取消新建可恢复空态，且编辑态禁止切换语言', async () => {
    getResourceDocsMock.mockResolvedValue([
      {
        id: 101,
        language: 'zh',
        content: '# 中文文档',
      },
    ]);

    const onEditStateChange = vi.fn();
    const doc = useResourceDoc({
      gatewayId: 10,
      resource: {
        id: 20,
        name: 'get_user',
      },
      onEditStateChange,
    });

    await doc.loadDocs({ resetSession: true });

    expect(getResourceDocsMock).toHaveBeenCalledWith(10, 20);
    expect(doc.language.value).toBe('zh');
    expect(doc.docId.value).toBe(101);
    expect(doc.hasDoc.value).toBe(true);
    expect(doc.hasDocByLanguage('zh')).toBe(true);
    expect(doc.hasDocByLanguage('en')).toBe(false);
    expect(doc.isEmpty.value).toBe(false);
    expect(doc.markdownHtml.value).toContain('中文文档');

    // 切换到暂无文档的英文语种
    doc.selectLanguage('en');
    expect(doc.language.value).toBe('en');
    expect(doc.docId.value).toBeNull();
    expect(doc.isEmpty.value).toBe(true);
    expect(doc.markdownHtml.value).toBe('');

    // 点击立即创建进入编辑态，空态隐藏；编辑态期间不能切换语言
    doc.startEdit('create');
    expect(doc.isEdited.value).toBe(true);
    expect(doc.isUpdate.value).toBe(false);
    expect(doc.isEmpty.value).toBe(false);
    expect(onEditStateChange).toHaveBeenLastCalledWith('update', false);

    doc.markdownDoc.value = '# Draft EN';
    doc.selectLanguage('zh');
    expect(doc.language.value).toBe('en');

    // 取消新建应恢复为空态并清空草稿
    doc.cancelEdit();
    expect(doc.isEdited.value).toBe(false);
    expect(doc.isEmpty.value).toBe(true);
    expect(doc.markdownDoc.value).toBe('');
    expect(onEditStateChange).toHaveBeenLastCalledWith('cancel');
  });

  it('新建、覆盖更新与删除均准确对应 gatewayId、resourceId、language 与 docId', async () => {
    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 101,
          language: 'zh',
          content: '# 旧中文',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 101,
          language: 'zh',
          content: '# 旧中文',
        },
        {
          id: 202,
          language: 'en',
          content: '# New EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 101,
          language: 'zh',
          content: '# 新中文',
        },
        {
          id: 202,
          language: 'en',
          content: '# New EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 101,
          language: 'zh',
          content: '# 新中文',
        },
      ]);
    createResourceDocMock.mockResolvedValue({ id: 202 });
    updateResourceDocMock.mockResolvedValue(undefined);
    deleteResourceDocMock.mockResolvedValue(undefined);

    const onFetch = vi.fn();
    const doc = useResourceDoc({
      gatewayId: 10,
      resource: {
        id: 20,
        name: 'get_user',
      },
      onFetch,
    });

    await doc.loadDocs({ resetSession: true });

    // 1. 新建英文文档：内容为空先报错拦截
    doc.selectLanguage('en');
    doc.startEdit('create');
    expect(await doc.saveDoc()).toBe(false);
    expect(messageMock).toHaveBeenLastCalledWith({
      theme: 'error',
      message: '请输入文档内容',
    });
    expect(createResourceDocMock).not.toHaveBeenCalled();

    doc.markdownDoc.value = '# New EN';
    expect(await doc.saveDoc()).toBe(true);
    expect(createResourceDocMock).toHaveBeenCalledWith(10, 20, {
      language: 'en',
      content: '# New EN',
    });
    expect(doc.isEdited.value).toBe(false);
    expect(doc.docId.value).toBe(202);
    expect(onFetch).toHaveBeenCalledTimes(1);

    // 2. 切回中文执行覆盖更新
    doc.selectLanguage('zh');
    doc.startEdit('edit');
    expect(doc.isUpdate.value).toBe(true);
    doc.markdownDoc.value = '# 新中文';
    expect(await doc.saveDoc()).toBe(true);
    expect(updateResourceDocMock).toHaveBeenCalledWith(10, 20, {
      language: 'zh',
      content: '# 新中文',
    }, 101);
    expect(onFetch).toHaveBeenCalledTimes(2);

    // 3. 切回英文并删除，应删除英文 docId 202 而非中文 101
    doc.selectLanguage('en');
    expect(await doc.deleteDoc()).toBe(true);
    expect(deleteResourceDocMock).toHaveBeenCalledWith(10, 20, 202);
    expect(doc.docId.value).toBeNull();
    expect(doc.isEmpty.value).toBe(true);
    expect(onFetch).toHaveBeenCalledTimes(3);

    // 4. 无 docId 时删除应安全拦截，不发出请求
    expect(await doc.deleteDoc()).toBe(false);
    expect(deleteResourceDocMock).toHaveBeenCalledTimes(1);
  });

  it('AI 翻译在目标语言不存在时直接创建并平滑切换至目标语言', async () => {
    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 301,
          language: 'zh',
          content: '中文接口说明',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 301,
          language: 'zh',
          content: '中文接口说明',
        },
        {
          id: 302,
          language: 'en',
          content: 'English API doc',
        },
      ]);
    getAICompletionMock.mockResolvedValue({ content: 'English API doc' });
    createResourceDocMock.mockResolvedValue({ id: 302 });

    const onFetch = vi.fn();
    const doc = useResourceDoc({
      gatewayId: 11,
      resource: {
        id: 21,
        name: 'list_items',
      },
      onFetch,
    });

    await doc.loadDocs({ resetSession: true });
    await doc.translateDoc();

    expect(infoBoxMock).not.toHaveBeenCalled();
    expect(messageMock).toHaveBeenCalledWith({
      theme: 'primary',
      message: '获取翻译中',
    });
    expect(getAICompletionMock).toHaveBeenCalledWith(11, {
      inputs: {
        input: '中文接口说明',
        type: 'doc_translate',
        enable_streaming: false,
        language: 'en',
      },
    });
    expect(createResourceDocMock).toHaveBeenCalledWith(11, 21, {
      language: 'en',
      content: 'English API doc',
    });
    expect(messageMock).toHaveBeenLastCalledWith({
      theme: 'success',
      message: '英文文档创建成功',
    });
    expect(onFetch).toHaveBeenCalledTimes(1);
    expect(doc.language.value).toBe('en');
    expect(doc.docId.value).toBe(302);
    expect(doc.markdownHtml.value).toContain('English API doc');
  });

  it('AI 翻译在目标语言已存在时先弹出确认框，确认后以目标 docId 更新并切换语言', async () => {
    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 401,
          language: 'zh',
          content: '旧中文内容',
        },
        {
          id: 402,
          language: 'en',
          content: 'English source',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 401,
          language: 'zh',
          content: '翻译后的中文内容',
        },
        {
          id: 402,
          language: 'en',
          content: 'English source',
        },
      ]);
    getAICompletionMock.mockResolvedValue({ content: '翻译后的中文内容' });
    updateResourceDocMock.mockResolvedValue(undefined);

    const onFetch = vi.fn();
    const doc = useResourceDoc({
      gatewayId: 12,
      resource: {
        id: 22,
        name: 'update_item',
      },
      onFetch,
    });

    await doc.loadDocs({ resetSession: true });
    // 从英文翻译覆盖中文
    doc.selectLanguage('en');
    await doc.translateDoc();

    expect(infoBoxMock).toHaveBeenCalledTimes(1);
    expect(getAICompletionMock).not.toHaveBeenCalled();

    const confirmConfig = infoBoxMock.mock.calls[0][0] as {
      title: string
      onConfirm: () => Promise<void>
    };
    expect(confirmConfig.title).toBe('文档已存在，确定更新吗？');

    await confirmConfig.onConfirm();

    expect(getAICompletionMock).toHaveBeenCalledWith(12, {
      inputs: {
        input: 'English source',
        type: 'doc_translate',
        enable_streaming: false,
        language: 'zh',
      },
    });
    expect(updateResourceDocMock).toHaveBeenCalledWith(12, 22, {
      language: 'zh',
      content: '翻译后的中文内容',
    }, 401);
    expect(messageMock).toHaveBeenLastCalledWith({
      theme: 'success',
      message: '中文文档更新成功',
    });
    expect(doc.language.value).toBe('zh');
    expect(doc.docId.value).toBe(401);
    expect(doc.markdownHtml.value).toContain('翻译后的中文内容');
    expect(onFetch).toHaveBeenCalledTimes(1);
  });

  it('AI 返回空内容时弹出警告且不保存；切换资源后晚到的旧请求和旧翻译确认不污染当前资源', async () => {
    const resourceA = createDeferred<{
      id: number
      language: string
      content: string
    }[]>();
    const resourceB = createDeferred<{
      id: number
      language: string
      content: string
    }[]>();

    getResourceDocsMock
      .mockReturnValueOnce(resourceA.promise)
      .mockReturnValueOnce(resourceB.promise);

    const activeResource = ref<IResourceDocTarget>({
      id: 100,
      name: 'res_a',
    });
    const doc = useResourceDoc({
      gatewayId: 15,
      resource: activeResource,
    });

    // 先请求资源 A，尚未返回即切到资源 B
    const loadA = doc.loadDocs({
      resetEdit: true,
      resetSession: true,
    });
    activeResource.value = {
      id: 200,
      name: 'res_b',
    };
    const loadB = doc.loadDocs({
      resetEdit: true,
      resetSession: true,
    });

    // 资源 B 先返回，资源 A 后返回，A 不应覆盖 B
    resourceB.resolve([
      {
        id: 2001,
        language: 'zh',
        content: '资源 B 中文',
      },
      {
        id: 2002,
        language: 'en',
        content: 'Resource B EN',
      },
    ]);
    await loadB;

    resourceA.resolve([
      {
        id: 1001,
        language: 'zh',
        content: '资源 A 中文',
      },
    ]);
    await loadA;

    expect(doc.docId.value).toBe(2001);
    expect(doc.markdownHtml.value).toContain('资源 B 中文');

    // 在资源 B 上触发覆盖翻译确认弹窗，然后切换到资源 C 再点旧弹窗确认
    await doc.translateDoc();
    const confirmConfig = infoBoxMock.mock.calls[0][0] as { onConfirm: () => Promise<void> };

    getResourceDocsMock.mockResolvedValueOnce([
      {
        id: 3001,
        language: 'zh',
        content: '资源 C 中文',
      },
    ]);
    activeResource.value = {
      id: 300,
      name: 'res_c',
    };
    await doc.loadDocs({
      resetEdit: true,
      resetSession: true,
    });

    // 确认旧弹窗时仍按资源 B 的快照更新 (resourceId=200, targetDocId=2002)，且不污染资源 C 当前视图
    getAICompletionMock.mockResolvedValueOnce({ content: 'Updated B EN' });
    updateResourceDocMock.mockResolvedValueOnce(undefined);
    await confirmConfig.onConfirm();

    expect(updateResourceDocMock).toHaveBeenCalledWith(15, 200, {
      language: 'en',
      content: 'Updated B EN',
    }, 2002);
    expect(doc.language.value).toBe('zh');
    expect(doc.docId.value).toBe(3001);
    expect(doc.markdownHtml.value).toContain('资源 C 中文');

    // AI 返回 null 时仅警告，不调用创建接口
    getAICompletionMock.mockResolvedValueOnce({ content: null });
    await doc.translateDoc();
    expect(messageMock).toHaveBeenLastCalledWith({
      theme: 'warning',
      message: 'AI 未返回内容，请重试',
    });
    expect(createResourceDocMock).not.toHaveBeenCalled();
  });

  it('导入预览模式按 previewLang 调用预览接口，并支持 Esc 退出全屏与代码块复制幂等包裹', async () => {
    getResourceDocPreviewMock.mockResolvedValue({
      doc: '```json\n{"ok":true}\n```',
    });

    const scope = effectScope();
    const editorRef = shallowRef<{ s_fullScreen?: boolean } | null>({ s_fullScreen: true });

    const doc = scope.run(() => useResourceDoc({
      gatewayId: 18,
      resource: {
        name: 'preview_api',
        method: 'POST',
        path: '/preview',
        backend: {
          name: 'default',
          config: { timeout: 30 },
        },
        _localId: 1,
        _unchecked: false,
      },
      isPreview: true,
      previewLang: 'en',
      editorRef,
    }))!;

    await doc.loadDocs({
      initialLanguage: 'en',
      resetEdit: true,
      resetSession: true,
    });

    expect(getResourceDocsMock).not.toHaveBeenCalled();
    expect(getResourceDocPreviewMock).toHaveBeenCalledWith(18, {
      review_resource: {
        name: 'preview_api',
        method: 'POST',
        path: '/preview',
        backend_name: 'default',
        backend_config: { timeout: 30 },
      },
      doc_language: 'en',
    });
    expect(doc.language.value).toBe('en');
    expect(doc.hasDoc.value).toBe(false);
    expect(doc.isEmpty.value).toBe(false);
    expect(doc.markdownHtml.value).toContain('pre');

    // 预览模式下切回未生成预览的中文语种，展示为空内容且不可进入编辑态
    doc.selectLanguage('zh');
    expect(doc.markdownHtml.value).toBe('');
    doc.startEdit('create');
    expect(doc.isEdited.value).toBe(false);

    // Esc 退出全屏，作用域销毁后移除监听
    document.dispatchEvent(new KeyboardEvent('keydown', { code: 'Escape' }));
    expect(editorRef.value?.s_fullScreen).toBe(false);

    scope.stop();
    editorRef.value = { s_fullScreen: true };
    document.dispatchEvent(new KeyboardEvent('keydown', { code: 'Escape' }));
    expect(editorRef.value.s_fullScreen).toBe(true);
  });

  it('M1：旧会话翻译确认与当前会话翻译重叠时，各自独立维护进行中状态且不解除防重入保护', async () => {
    const translateADeferred = createDeferred<{ content: string }>();
    const translateBDeferred = createDeferred<{ content: string }>();

    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 1001,
          language: 'zh',
          content: '资源 A 中文',
        },
        {
          id: 1002,
          language: 'en',
          content: 'Resource A EN',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 2001,
          language: 'zh',
          content: '资源 B 中文',
        },
      ])
      .mockResolvedValueOnce([
        {
          id: 2001,
          language: 'zh',
          content: '资源 B 中文',
        },
        {
          id: 2002,
          language: 'en',
          content: 'Resource B EN',
        },
      ]);

    const activeResource = ref<IResourceDocTarget>({
      id: 100,
      name: 'res_a',
    });
    const doc = useResourceDoc({
      gatewayId: 15,
      resource: activeResource,
    });

    // 1. 资源 A 触发覆盖翻译确认框但暂不点确认
    await doc.loadDocs({ resetSession: true });
    await doc.translateDoc();
    const confirmA = infoBoxMock.mock.calls[0][0] as { onConfirm: () => Promise<void> };

    // 2. 切到资源 B 并启动 B 的翻译（保持未完成）
    activeResource.value = {
      id: 200,
      name: 'res_b',
    };
    await doc.loadDocs({
      resetEdit: true,
      resetSession: true,
    });

    getAICompletionMock
      .mockReturnValueOnce(translateBDeferred.promise)
      .mockReturnValueOnce(translateADeferred.promise);
    createResourceDocMock.mockResolvedValueOnce({ id: 2002 });
    updateResourceDocMock.mockResolvedValueOnce(undefined);

    const taskB = doc.translateDoc();
    expect(doc.isTranslating.value).toBe(true);
    expect(getAICompletionMock).toHaveBeenCalledTimes(1);

    // 3. B 仍在翻译中时确认旧会话 A：B 的 isTranslating 必须维持 true，且再次点击 B 不会发起重复请求
    const taskA = confirmA.onConfirm();
    expect(doc.isTranslating.value).toBe(true);
    expect(getAICompletionMock).toHaveBeenCalledTimes(2);

    await doc.translateDoc();
    expect(getAICompletionMock).toHaveBeenCalledTimes(2);

    // 4. A 先完成不应清除 B 的 isTranslating
    translateADeferred.resolve({ content: 'Updated A EN' });
    await taskA;
    expect(updateResourceDocMock).toHaveBeenCalledWith(15, 100, {
      language: 'en',
      content: 'Updated A EN',
    }, 1002);
    expect(doc.isTranslating.value).toBe(true);

    // 5. B 完成后才恢复 isTranslating 并切到英文文档
    translateBDeferred.resolve({ content: 'Resource B EN' });
    await taskB;
    expect(createResourceDocMock).toHaveBeenCalledWith(15, 200, {
      language: 'en',
      content: 'Resource B EN',
    });
    expect(doc.isTranslating.value).toBe(false);
    expect(doc.language.value).toBe('en');
    expect(doc.docId.value).toBe(2002);
  });

  it('未完成加载前不判定为空态，prepareLoading 与 reset 正确同步语言和加载状态', async () => {
    getResourceDocsMock.mockResolvedValue([]);

    const doc = useResourceDoc({
      gatewayId: 10,
      resource: {
        id: 20,
        name: 'empty_api',
      },
    });

    // 尚未加载前不闪空态
    expect(doc.hasLoaded.value).toBe(false);
    expect(doc.isEmpty.value).toBe(false);

    // 打开前同步进入 loading 并初始化语言
    doc.prepareLoading('en');
    expect(doc.isLoading.value).toBe(true);
    expect(doc.language.value).toBe('en');
    expect(doc.isEmpty.value).toBe(false);

    // 加载返回空数组后才展示空态
    await doc.loadDocs();
    expect(doc.hasLoaded.value).toBe(true);
    expect(doc.isEmpty.value).toBe(true);

    // reset 清空已加载上下文并复位默认语言 zh
    doc.reset();
    expect(doc.language.value).toBe('zh');
    expect(doc.hasLoaded.value).toBe(false);
    expect(doc.isEmpty.value).toBe(false);
    expect(doc.isLoading.value).toBe(false);
  });

  it('显式 resourceId 优先于 resource.id，且保存/删除后刷新失败不抛出未处理 rejection', async () => {
    getResourceDocsMock
      .mockResolvedValueOnce([
        {
          id: 501,
          language: 'zh',
          content: '# 旧内容',
        },
      ])
      .mockRejectedValueOnce(new Error('refresh failed after save'))
      .mockRejectedValueOnce(new Error('refresh failed after delete'));
    updateResourceDocMock.mockResolvedValue(undefined);
    deleteResourceDocMock.mockResolvedValue(undefined);

    const onFetch = vi.fn();
    const doc = useResourceDoc({
      gatewayId: 10,
      resourceId: 999,
      resource: {
        id: 111,
        name: 'stale_resource',
      },
      onFetch,
    });

    await doc.loadDocs({ resetSession: true });
    expect(getResourceDocsMock).toHaveBeenCalledWith(10, 999);

    // 保存成功但刷新失败时仍正常返回 true、退出编辑态且复位 isSaving
    doc.startEdit('edit');
    doc.markdownDoc.value = '# 更新内容';
    await expect(doc.saveDoc()).resolves.toBe(true);
    expect(updateResourceDocMock).toHaveBeenCalledWith(10, 999, {
      language: 'zh',
      content: '# 更新内容',
    }, 501);
    expect(doc.isEdited.value).toBe(false);
    expect(doc.isSaving.value).toBe(false);
    expect(onFetch).toHaveBeenCalledTimes(1);

    // 删除成功但刷新失败时同样不向上抛错
    await expect(doc.deleteDoc()).resolves.toBe(true);
    expect(deleteResourceDocMock).toHaveBeenCalledWith(10, 999, 501);
    expect(onFetch).toHaveBeenCalledTimes(2);
  });
});
