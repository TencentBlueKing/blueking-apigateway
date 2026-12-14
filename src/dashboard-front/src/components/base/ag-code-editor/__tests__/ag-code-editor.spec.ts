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

import { mount } from '@vue/test-utils';
import { type Mock, beforeEach, describe, expect, it, vi } from 'vitest';

interface IMockDisposable {
  dispose: Mock<() => void>
}

interface IMockModel {
  id: number
  value: string
  disposed: boolean
  isDisposed: Mock<() => boolean>
  dispose: Mock<() => void>
  getValue: Mock<() => string>
  getLineCount: Mock<() => number>
  getLineLastNonWhitespaceColumn: Mock<() => number>
}

interface IMockFindController {
  getState: () => {
    isRevealed: boolean
    onFindReplaceStateChange: (cb: () => void) => IMockDisposable
  }
}

interface IMockWordHighlighterContribution {
  wordHighlighter: {
    runDelayer: {
      completionPromise: Promise<unknown> | null
    }
  }
}

interface IMockEditorRecord {
  editor: {
    getValue: Mock<() => string>
    setValue: Mock<(nextValue: string) => void>
    getModel: Mock<() => IMockModel | null>
    getDomNode: Mock<() => HTMLElement>
    onDidChangeModelContent: Mock<(cb: (event: Record<string, unknown>) => void) => IMockDisposable>
    getContribution: Mock<(id: string) => IMockFindController | IMockWordHighlighterContribution | null>
    createDecorationsCollection: Mock<() => {
      set: Mock<() => void>
      clear: Mock<() => void>
    }>
    trigger: Mock<() => void>
    updateOptions: Mock<() => void>
    layout: Mock<() => void>
    dispose: Mock<() => void>
  }
  model: IMockModel
  contentDisposable: IMockDisposable
  findStateDisposable: IMockDisposable
  decorations: {
    set: Mock<() => void>
    clear: Mock<() => void>
  }
  fireContentChange: (nextValue: string) => void
  fireFindStateChange: (revealed: boolean) => void
  replaceCurrentModel: (externalModel: IMockModel) => void
  setDisposeOwnedModelOnEditorDispose: (shouldDispose: boolean) => void
  schedulePendingWordHighlight: () => {
    promise: Promise<unknown>
    catchSpy: ReturnType<typeof vi.spyOn>
  }
}

const monacoMockState = vi.hoisted(() => {
  const createdRecords: IMockEditorRecord[] = [];
  const activeModels = new Set<IMockModel>();
  let nextModelId = 1;

  const createMockModel = (initialValue = ''): IMockModel => {
    const model: IMockModel = {
      id: nextModelId,
      value: initialValue,
      disposed: false,
      isDisposed: vi.fn(() => model.disposed),
      dispose: vi.fn(() => {
        model.disposed = true;
        activeModels.delete(model);
      }),
      getValue: vi.fn(() => model.value),
      getLineCount: vi.fn(() => model.value.split('\n').length),
      getLineLastNonWhitespaceColumn: vi.fn(() => 1),
    };
    nextModelId += 1;
    activeModels.add(model);
    return model;
  };

  const create = vi.fn((domEl: HTMLElement, options?: { value?: string }) => {
    const ownedModel = createMockModel(options?.value ?? '');
    let currentModel: IMockModel | null = ownedModel;
    let disposeOwnedModelWithEditor = true;
    let contentChangeListener: ((event: Record<string, unknown>) => void) | null = null;
    let findStateListener: (() => void) | null = null;
    let isFindRevealed = false;
    let rejectPendingWordHighlight: ((reason?: unknown) => void) | null = null;
    const wordHighlighterContribution: IMockWordHighlighterContribution = {
      wordHighlighter: {
        runDelayer: {
          completionPromise: null,
        },
      },
    };
    const findControllerContribution: IMockFindController = {
      getState: () => ({
        isRevealed: isFindRevealed,
        onFindReplaceStateChange: (cb: () => void) => {
          findStateListener = cb;
          return findStateDisposable;
        },
      }),
    };

    const contentDisposable: IMockDisposable = {
      dispose: vi.fn(() => {
        contentChangeListener = null;
      }),
    };
    const findStateDisposable: IMockDisposable = {
      dispose: vi.fn(() => {
        findStateListener = null;
      }),
    };
    const decorations = {
      set: vi.fn(),
      clear: vi.fn(),
    };

    const editor = {
      getValue: vi.fn(() => currentModel?.value ?? ''),
      setValue: vi.fn((nextValue: string) => {
        if (!currentModel) return;
        currentModel.value = nextValue;
        contentChangeListener?.({});
      }),
      getModel: vi.fn(() => currentModel),
      getDomNode: vi.fn(() => domEl),
      onDidChangeModelContent: vi.fn((cb: (event: Record<string, unknown>) => void) => {
        contentChangeListener = cb;
        return contentDisposable;
      }),
      getContribution: vi.fn((id: string) => {
        if (id === 'editor.contrib.findController') {
          return findControllerContribution;
        }
        if (id === 'editor.contrib.wordHighlighter') {
          return wordHighlighterContribution;
        }
        return null;
      }),
      createDecorationsCollection: vi.fn(() => decorations),
      trigger: vi.fn(),
      updateOptions: vi.fn(),
      layout: vi.fn(),
      dispose: vi.fn(() => {
        // 模拟 monaco-editor 0.52.x 销毁时 Delayer.cancel() 拒绝挂起 Promise 的行为
        if (rejectPendingWordHighlight) {
          const reject = rejectPendingWordHighlight;
          rejectPendingWordHighlight = null;
          wordHighlighterContribution.wordHighlighter.runDelayer.completionPromise = null;
          reject(new Error('Canceled'));
        }
        if (disposeOwnedModelWithEditor && currentModel === ownedModel && !ownedModel.disposed) {
          ownedModel.dispose();
        }
        currentModel = null;
      }),
    };

    const record: IMockEditorRecord = {
      editor,
      model: ownedModel,
      contentDisposable,
      findStateDisposable,
      decorations,
      fireContentChange: (nextValue: string) => {
        if (currentModel) {
          currentModel.value = nextValue;
        }
        contentChangeListener?.({});
      },
      fireFindStateChange: (revealed: boolean) => {
        isFindRevealed = revealed;
        findStateListener?.();
      },
      replaceCurrentModel: (externalModel: IMockModel) => {
        currentModel = externalModel;
      },
      setDisposeOwnedModelOnEditorDispose: (shouldDispose: boolean) => {
        disposeOwnedModelWithEditor = shouldDispose;
      },
      schedulePendingWordHighlight: () => {
        const promise = new Promise<unknown>((_, reject) => {
          rejectPendingWordHighlight = reject;
        });
        const catchSpy = vi.spyOn(promise, 'catch');
        wordHighlighterContribution.wordHighlighter.runDelayer.completionPromise = promise;
        return {
          promise,
          catchSpy,
        };
      },
    };
    createdRecords.push(record);
    return editor;
  });

  const defineTheme = vi.fn();
  const setTheme = vi.fn();
  const setModelMarkers = vi.fn();

  return {
    createdRecords,
    activeModels,
    createMockModel,
    create,
    defineTheme,
    setTheme,
    setModelMarkers,
    reset() {
      createdRecords.length = 0;
      activeModels.clear();
      nextModelId = 1;
      create.mockClear();
      defineTheme.mockClear();
      setTheme.mockClear();
      setModelMarkers.mockClear();
    },
  };
});

vi.mock('monaco-editor/esm/vs/editor/edcore.main', () => ({
  editor: {
    create: monacoMockState.create,
    defineTheme: monacoMockState.defineTheme,
    setTheme: monacoMockState.setTheme,
    setModelMarkers: monacoMockState.setModelMarkers,
  },
  MarkerSeverity: { Error: 8 },
  Position: class Position {
    lineNumber: number;
    column: number;
    constructor(lineNumber: number, column: number) {
      this.lineNumber = lineNumber;
      this.column = column;
    }
  },
  Range: class Range {
    startLineNumber: number;
    startColumn: number;
    endLineNumber: number;
    endColumn: number;
    constructor(startLineNumber: number, startColumn: number, endLineNumber: number, endColumn: number) {
      this.startLineNumber = startLineNumber;
      this.startColumn = startColumn;
      this.endLineNumber = endLineNumber;
      this.endColumn = endColumn;
    }
  },
}));

vi.mock('monaco-editor/esm/vs/basic-languages/yaml/yaml.contribution', () => ({}));
vi.mock('monaco-editor/esm/vs/language/json/monaco.contribution', () => ({}));
vi.mock('monaco-editor/esm/vs/editor/editor.worker?worker', () => ({
  default: vi.fn(),
}));
vi.mock('monaco-editor/esm/vs/language/json/json.worker?worker', () => ({
  default: vi.fn(),
}));

vi.mock('bkui-vue/lib/icon', () => ({
  CopyShape: {
    name: 'CopyShape',
    template: '<span class="copy-shape-stub" />',
  },
  FilliscreenLine: {
    name: 'FilliscreenLine',
    template: '<span class="fullscreen-stub" />',
  },
}));

vi.mock('@/utils/copy', () => ({
  copy: vi.fn(),
}));

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

import AgCodeEditor from '../Index.vue';

const mountEditor = (props: Record<string, unknown> = {}) => mount(AgCodeEditor, {
  props: {
    modelValue: 'key: value',
    language: 'yaml',
    ...props,
  },
  global: {
    directives: {
      'bk-tooltips': {},
    },
  },
});

describe('AgCodeEditor 卸载释放契约单元测试', () => {
  beforeEach(() => {
    monacoMockState.reset();
  });

  it('挂载时不误调用 dispose，卸载时释放编辑器、自有模型、装饰器、Monaco 订阅与 fullscreenchange 监听', () => {
    const addListenerSpy = vi.spyOn(HTMLElement.prototype, 'addEventListener');
    const removeListenerSpy = vi.spyOn(HTMLElement.prototype, 'removeEventListener');

    const wrapper = mountEditor();
    expect(monacoMockState.createdRecords).toHaveLength(1);

    const record = monacoMockState.createdRecords[0];
    expect(record.editor.dispose).not.toHaveBeenCalled();
    expect(record.model.dispose).not.toHaveBeenCalled();
    expect(monacoMockState.activeModels.size).toBe(1);

    const fullscreenAddCall = addListenerSpy.mock.calls.find(([type]) => type === 'fullscreenchange');
    expect(fullscreenAddCall).toBeDefined();
    const registeredHandler = fullscreenAddCall![1];

    wrapper.unmount();

    expect(removeListenerSpy).toHaveBeenCalledWith('fullscreenchange', registeredHandler);
    expect(record.contentDisposable.dispose).toHaveBeenCalledTimes(1);
    expect(record.findStateDisposable.dispose).toHaveBeenCalledTimes(1);
    expect(record.decorations.clear).toHaveBeenCalledTimes(1);
    expect(monacoMockState.setModelMarkers).toHaveBeenCalledWith(record.model, 'owner', []);
    expect(record.editor.dispose).toHaveBeenCalledTimes(1);
    // editor.dispose() 已释放 ownedModel 时不重复 dispose
    expect(record.model.dispose).toHaveBeenCalledTimes(1);
    expect(monacoMockState.activeModels.size).toBe(0);

    // 卸载后不再响应旧事件回调，且暴露方法调用不抛错
    record.fireContentChange('after-unmount');
    record.fireFindStateChange(true);
    expect(wrapper.emitted('change')).toBeUndefined();
    expect(wrapper.emitted('find-state-changed')).toBeUndefined();

    expect(() => {
      wrapper.vm.setValue('ignored');
      wrapper.vm.showFindPanel();
      wrapper.vm.closeFindPanel();
      wrapper.vm.switchFontSize();
      wrapper.vm.handleFormat();
      wrapper.vm.updateOptions({ readOnly: true });
    }).not.toThrow();
    expect(wrapper.vm.getValue()).toBe('');
    expect(wrapper.vm.getModel()).toBeUndefined();
  });

  it('即使 editor.dispose() 未自动销毁自有模型，组件仍会兜底释放自有模型且绝不误删外部模型', () => {
    const externalModel = monacoMockState.createMockModel('external: keep');
    const wrapper = mountEditor();
    const record = monacoMockState.createdRecords[0];

    // 模拟编辑器内部未自动释放 ownedModel，且当前挂接了外部模型
    record.setDisposeOwnedModelOnEditorDispose(false);
    record.replaceCurrentModel(externalModel);

    wrapper.unmount();

    // 仅释放本组件创建的 ownedModel，外部模型完全不受影响
    expect(record.model.dispose).toHaveBeenCalledTimes(1);
    expect(record.model.disposed).toBe(true);
    expect(externalModel.dispose).not.toHaveBeenCalled();
    expect(externalModel.disposed).toBe(false);
    expect(monacoMockState.activeModels.has(externalModel)).toBe(true);
    expect(monacoMockState.activeModels.size).toBe(1);
  });

  it('连续挂载与卸载多次后模型数回归初始值，重新挂载后仍可编辑并正常触发事件', () => {
    for (let i = 0; i < 3; i += 1) {
      const wrapper = mountEditor({ modelValue: `round: ${i}` });
      expect(monacoMockState.activeModels.size).toBe(1);
      wrapper.unmount();
      expect(monacoMockState.activeModels.size).toBe(0);
    }

    const reopened = mountEditor({ modelValue: 'reopened: true' });
    const latestRecord = monacoMockState.createdRecords.at(-1)!;

    reopened.vm.setValue('reopened: edited');
    latestRecord.fireFindStateChange(true);

    expect(reopened.vm.getValue()).toBe('reopened: edited');
    expect(reopened.emitted('change')?.at(-1)?.[0]).toBe('reopened: edited');
    expect(reopened.emitted('update:modelValue')?.at(-1)?.[0]).toBe('reopened: edited');
    expect(reopened.emitted('find-state-changed')?.at(-1)).toEqual([true]);

    reopened.unmount();
    expect(monacoMockState.activeModels.size).toBe(0);
  });

  it('卸载前存在挂起的 WordHighlighter 延时任务时，会在 editor.dispose 前安装兜底捕获避免未处理拒绝', async () => {
    const wrapper = mountEditor();
    const record = monacoMockState.createdRecords[0];
    const { catchSpy } = record.schedulePendingWordHighlight();

    const unhandledRejections: unknown[] = [];
    const onUnhandledRejection = (event: PromiseRejectionEvent) => {
      unhandledRejections.push(event.reason);
    };
    window.addEventListener('unhandledrejection', onUnhandledRejection);

    try {
      wrapper.unmount();

      expect(record.editor.getContribution).toHaveBeenCalledWith('editor.contrib.wordHighlighter');
      expect(catchSpy).toHaveBeenCalledTimes(1);
      expect(catchSpy.mock.invocationCallOrder[0]).toBeLessThan(record.editor.dispose.mock.invocationCallOrder[0]);

      const handledPromise = catchSpy.mock.results[0]?.value as Promise<unknown>;
      await expect(handledPromise).resolves.toBeUndefined();
      // 刷新一轮宏任务，确保无未处理拒绝上报
      await new Promise(resolve => setTimeout(resolve, 0));
      expect(unhandledRejections).toEqual([]);
    }
    finally {
      window.removeEventListener('unhandledrejection', onUnhandledRejection);
    }
  });
});
