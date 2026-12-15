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

import { defineComponent, h, nextTick, ref } from 'vue';
import { monaco } from '@/components/base/ag-code-editor/monaco';
import { describe, expect, it, vi } from 'vitest';
import AgCodeEditor from '@/components/base/ag-code-editor/Index.vue';
import { renderWithApp } from '@/components/__tests__/browser-render';

type AgCodeEditorInstance = InstanceType<typeof AgCodeEditor>;

const createEditorHost = (options: {
  initialValue?: string
  language?: 'yaml' | 'json'
  showFullScreen?: boolean
  onChange?: (val: string) => void
  onUpdateModelValue?: (val: string) => void
  onFindStateChanged?: (visible: boolean) => void
} = {}) => {
  const visible = ref(true);
  const editorRef = ref<AgCodeEditorInstance | null>(null);
  const content = ref(options.initialValue ?? 'swagger: "2.0"\ninfo:\n  title: demo');

  const Host = defineComponent({
    setup() {
      return () => h('div', {
        style: {
          width: '640px',
          height: '320px',
        },
      }, visible.value
        ? [
          h(AgCodeEditor, {
            'ref': editorRef,
            'modelValue': content.value,
            'language': options.language ?? 'yaml',
            'showFullScreen': options.showFullScreen ?? false,
            'onChange': (val: string) => {
              content.value = val;
              options.onChange?.(val);
            },
            'onUpdate:modelValue': (val: string) => {
              options.onUpdateModelValue?.(val);
            },
            'onFind-state-changed': (state: boolean) => {
              options.onFindStateChanged?.(state);
            },
          }),
        ]
        : []);
    },
  });

  return {
    Host,
    visible,
    editorRef,
    content,
  };
};

describe('AgCodeEditor 真实浏览器生命周期与资源释放', () => {
  it('连续挂载与卸载多次后，编辑器实例、自有模型与校验标记均完全释放且回到初始值', async () => {
    const initialEditorCount = monaco.editor.getEditors().length;
    const initialModelCount = monaco.editor.getModels().length;
    const initialMarkerCount = monaco.editor.getModelMarkers({ owner: 'owner' }).length;

    const { Host, visible, editorRef } = createEditorHost();
    const { screen } = await renderWithApp(Host);

    try {
      for (let round = 0; round < 3; round += 1) {
        if (!visible.value) {
          visible.value = true;
          await nextTick();
        }

        await vi.waitFor(() => {
          expect(editorRef.value?.getModel()).toBeTruthy();
        });

        const ownedModel = editorRef.value!.getModel()!;
        expect(ownedModel.isDisposed()).toBe(false);
        expect(monaco.editor.getEditors().length).toBe(initialEditorCount + 1);
        expect(monaco.editor.getModels().length).toBe(initialModelCount + 1);

        // 附加装饰器与错误标记，验证卸载时一并清理
        editorRef.value!.setLineDecorations([{
          startLineNumber: 1,
          startColumn: 1,
          endLineNumber: 1,
          endColumn: 5,
        }]);
        editorRef.value!.setMarkers([{
          startLineNumber: 1,
          startColumn: 1,
          endLineNumber: 1,
          endColumn: 5,
          message: `round-${round}-error`,
        }]);
        expect(monaco.editor.getModelMarkers({ resource: ownedModel.uri }).length).toBe(1);

        visible.value = false;
        await nextTick();

        expect(ownedModel.isDisposed()).toBe(true);
        expect(monaco.editor.getEditors().length).toBe(initialEditorCount);
        expect(monaco.editor.getModels().length).toBe(initialModelCount);
        expect(monaco.editor.getModelMarkers({ owner: 'owner' }).length).toBe(initialMarkerCount);
      }
    }
    finally {
      await screen.unmount();
    }

    expect(monaco.editor.getEditors().length).toBe(initialEditorCount);
    expect(monaco.editor.getModels().length).toBe(initialModelCount);
  });

  it('卸载当前实例时不影响外部独立模型及其他仍在使用的 AgCodeEditor 实例', async () => {
    const initialEditorCount = monaco.editor.getEditors().length;
    const initialModelCount = monaco.editor.getModels().length;

    // 外部独立创建的 model
    const externalModel = monaco.editor.createModel('external: true\n', 'yaml');
    monaco.editor.setModelMarkers(externalModel, 'owner', [{
      startLineNumber: 1,
      startColumn: 1,
      endLineNumber: 1,
      endColumn: 8,
      message: 'external marker',
      severity: monaco.MarkerSeverity.Error,
    }]);

    const onChangeB = vi.fn();
    const hostA = createEditorHost({ initialValue: 'instance: A' });
    const hostB = createEditorHost({
      initialValue: 'instance: B',
      onChange: onChangeB,
    });

    const screenA = (await renderWithApp(hostA.Host)).screen;
    const screenB = (await renderWithApp(hostB.Host)).screen;

    try {
      await vi.waitFor(() => {
        expect(hostA.editorRef.value?.getModel()).toBeTruthy();
        expect(hostB.editorRef.value?.getModel()).toBeTruthy();
      });

      const modelA = hostA.editorRef.value!.getModel()!;
      const modelB = hostB.editorRef.value!.getModel()!;

      hostA.editorRef.value!.setMarkers([{
        startLineNumber: 1,
        startColumn: 1,
        endLineNumber: 1,
        endColumn: 5,
        message: 'marker A',
      }]);
      hostB.editorRef.value!.setMarkers([{
        startLineNumber: 1,
        startColumn: 1,
        endLineNumber: 1,
        endColumn: 5,
        message: 'marker B',
      }]);

      expect(monaco.editor.getEditors().length).toBe(initialEditorCount + 2);
      expect(monaco.editor.getModels().length).toBe(initialModelCount + 3);

      // 仅卸载实例 A
      hostA.visible.value = false;
      await nextTick();

      // 实例 A 的资源已释放
      expect(modelA.isDisposed()).toBe(true);
      expect(monaco.editor.getModelMarkers({ resource: modelA.uri }).length).toBe(0);
      expect(monaco.editor.getEditors().length).toBe(initialEditorCount + 1);
      expect(monaco.editor.getModels().length).toBe(initialModelCount + 2);

      // 外部独立模型未受影响
      expect(externalModel.isDisposed()).toBe(false);
      expect(externalModel.getValue()).toBe('external: true\n');
      expect(monaco.editor.getModelMarkers({ resource: externalModel.uri }).length).toBe(1);

      // 实例 B 及其标记和事件均正常存活
      expect(modelB.isDisposed()).toBe(false);
      expect(monaco.editor.getModelMarkers({ resource: modelB.uri }).length).toBe(1);
      hostB.editorRef.value!.setValue('instance: B-updated');
      expect(hostB.editorRef.value!.getValue()).toBe('instance: B-updated');
      expect(onChangeB).toHaveBeenCalledWith('instance: B-updated');
    }
    finally {
      await screenA.unmount();
      await screenB.unmount();
      monaco.editor.setModelMarkers(externalModel, 'owner', []);
      externalModel.dispose();
    }

    expect(monaco.editor.getEditors().length).toBe(initialEditorCount);
    expect(monaco.editor.getModels().length).toBe(initialModelCount);
  });

  it('卸载后解绑容器 fullscreenchange 监听，重新挂载后仍可正常编辑并响应内容与查找事件', async () => {
    const initialEditorCount = monaco.editor.getEditors().length;
    const initialModelCount = monaco.editor.getModels().length;

    const onChange = vi.fn();
    const onUpdateModelValue = vi.fn();
    const onFindStateChanged = vi.fn();

    const addEventListenerSpy = vi.spyOn(HTMLElement.prototype, 'addEventListener');
    const removeEventListenerSpy = vi.spyOn(HTMLElement.prototype, 'removeEventListener');

    const { Host, visible, editorRef } = createEditorHost({
      initialValue: 'version: 1',
      showFullScreen: true,
      onChange,
      onUpdateModelValue,
      onFindStateChanged,
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(editorRef.value?.getModel()).toBeTruthy();
      });

      const containerEl = screen.container.querySelector<HTMLElement>('.codemirror')!;
      const addedFullscreenCall = addEventListenerSpy.mock.calls.find(
        ([type], idx) => type === 'fullscreenchange' && addEventListenerSpy.mock.contexts[idx] === containerEl,
      );
      expect(addedFullscreenCall).toBeDefined();
      const registeredHandler = addedFullscreenCall![1];

      // 首次卸载：校验以相同回调引用解绑容器上的 fullscreenchange 监听
      visible.value = false;
      await nextTick();

      const removedFullscreenCall = removeEventListenerSpy.mock.calls.find(
        ([type, listener], idx) =>
          type === 'fullscreenchange'
          && listener === registeredHandler
          && removeEventListenerSpy.mock.contexts[idx] === containerEl,
      );
      expect(removedFullscreenCall).toBeDefined();
      expect(monaco.editor.getEditors().length).toBe(initialEditorCount);
      expect(monaco.editor.getModels().length).toBe(initialModelCount);

      // 重新打开（再次挂载）
      onChange.mockClear();
      onUpdateModelValue.mockClear();
      onFindStateChanged.mockClear();

      visible.value = true;
      await nextTick();

      await vi.waitFor(() => {
        expect(editorRef.value?.getModel()).toBeTruthy();
      });

      // 重新打开后支持增量编辑与整体赋值，并正常触发 change / update:modelValue
      const reopenedModel = editorRef.value!.getModel()!;
      reopenedModel.pushEditOperations([], [{
        range: new monaco.Range(1, 1, 1, 11),
        text: 'version: 2',
      }], () => null);
      expect(editorRef.value!.getValue()).toBe('version: 2');
      expect(onChange).toHaveBeenCalledWith('version: 2');
      expect(onUpdateModelValue).toHaveBeenCalledWith('version: 2');

      editorRef.value!.setValue('version: 2\nstatus: active');
      expect(editorRef.value!.getValue()).toBe('version: 2\nstatus: active');
      expect(onChange).toHaveBeenLastCalledWith('version: 2\nstatus: active');
      expect(onUpdateModelValue).toHaveBeenLastCalledWith('version: 2\nstatus: active');

      // 重新打开后可正常响应查找面板状态事件
      editorRef.value!.showFindPanel();
      await vi.waitFor(() => {
        expect(onFindStateChanged).toHaveBeenCalledWith(true);
      });

      editorRef.value!.closeFindPanel();
      await vi.waitFor(() => {
        expect(onFindStateChanged).toHaveBeenCalledWith(false);
      });
    }
    finally {
      await screen.unmount();
    }

    expect(monaco.editor.getEditors().length).toBe(initialEditorCount);
    expect(monaco.editor.getModels().length).toBe(initialModelCount);
  });

  it('编辑或移动光标后立即卸载编辑器时，不触发未处理的 unhandledrejection 异常', async () => {
    const initialEditorCount = monaco.editor.getEditors().length;
    const initialModelCount = monaco.editor.getModels().length;

    const unhandledReasons: unknown[] = [];
    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      unhandledReasons.push(event.reason);
    };
    window.addEventListener('unhandledrejection', handleUnhandledRejection);

    const { Host, visible, editorRef } = createEditorHost({
      initialValue: 'key: initial\nnext: value',
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(editorRef.value?.getModel()).toBeTruthy();
      });

      // 触发内容变更与光标定位（激活 Monaco WordHighlighter 的 50ms 延时任务），随后立即卸载
      editorRef.value!.setValue('key: updated\nnext: value');
      editorRef.value!.setCursorPos({
        lineNumber: 1,
        column: 6,
      });

      visible.value = false;
      await nextTick();

      // 跨越 WordHighlighter 50ms 延时窗口，确认不存在未捕获的 Canceled rejection
      await new Promise(resolve => setTimeout(resolve, 80));

      expect(unhandledReasons).toEqual([]);
      expect(monaco.editor.getEditors().length).toBe(initialEditorCount);
      expect(monaco.editor.getModels().length).toBe(initialModelCount);
    }
    finally {
      window.removeEventListener('unhandledrejection', handleUnhandledRejection);
      await screen.unmount();
    }
  });

  it('按需引入 editor.api 后，核心贡献特性完整注册且支持 JSON 格式化', async () => {
    const { Host, editorRef } = createEditorHost({
      initialValue: '{"name":"demo","nested":{"enabled":true}}',
      language: 'json',
    });
    const { screen } = await renderWithApp(Host);

    try {
      await vi.waitFor(() => {
        expect(editorRef.value?.getModel()).toBeTruthy();
      });

      // 通过组件暴露的 model 精确匹配当前编辑器实例，避免依赖全局 getEditors() 数组末尾顺序
      const targetModel = editorRef.value!.getModel();
      const activeEditor = monaco.editor.getEditors().find(item => item.getModel() === targetModel);
      expect(activeEditor).toBeTruthy();
      if (!activeEditor) {
        throw new Error('未找到与当前挂载模型匹配的 Monaco 编辑器实例');
      }
      // 校验核心贡献特性已随按需入口正常注册
      expect(activeEditor.getContribution('editor.contrib.findController')).toBeTruthy();
      expect(activeEditor.getContribution('editor.contrib.folding')).toBeTruthy();
      expect(activeEditor.getContribution('editor.contrib.contentHover')).toBeTruthy();
      expect(activeEditor.getContribution('editor.contrib.wordHighlighter')).toBeTruthy();
      expect(activeEditor.getContribution('editor.contrib.bracketMatchingController')).toBeTruthy();
      // 以下两条断言用于守住打包体积、防止已裁剪特性被意外回流；升级 Monaco 若 contrib ID 变更需同步更新
      expect(activeEditor.getContribution('css.editor.codeLens')).toBeNull();
      expect(activeEditor.getContribution('editor.contrib.contextmenu')).toBeNull();
      // 先等待 JSON 语言模式异步注册完成，再单次触发格式化，避免卸载后残留并发任务
      const formatAction = activeEditor.getAction('editor.action.formatDocument');
      expect(formatAction).toBeTruthy();
      await vi.waitFor(async () => {
        await monaco.languages.json.getWorker();
      }, { timeout: 5000 });
      editorRef.value!.handleFormat();
      await vi.waitFor(() => {
        expect(editorRef.value!.getValue()).toContain('\n');
      }, { timeout: 5000 });
      expect(JSON.parse(editorRef.value!.getValue())).toEqual({
        name: 'demo',
        nested: { enabled: true },
      });
    }
    finally {
      await screen.unmount();
    }
  });
});
