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
    ref="editorContainer"
    class="codemirror"
    :class="{ 'with-tools': showFormat || showCopy || showFullScreen }"
  >
    <div
      id="monacoEditor"
      ref="monacoEditor"
      class="monaco-editor"
      :style="style"
    />
    <div class="tools">
      <span
        v-if="showFormat"
        v-bk-tooltips="t('格式化')"
        class="icon apigateway-icon icon-ag-geshihua tool-icon"
        @click="handleFormat"
      />
      <CopyShape
        v-if="showCopy && !isFullScreen"
        v-bk-tooltips="t('复制')"
        class="tool-icon"
        @click="handleCopy"
      />
      <template v-if="showFullScreen">
        <FilliscreenLine
          v-show="!isFullScreen"
          v-bk-tooltips="t('全屏')"
          class="tool-icon"
          @click="handleFullScreen"
        />
        <span
          v-show="isFullScreen"
          v-bk-tooltips="t('退出全屏')"
          class="icon apigateway-icon icon-ag-un-full-screen-2 tool-icon"
          @click="handleFullScreen"
        />
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { copy } from '@/utils/copy';
import { CopyShape, FilliscreenLine } from 'bkui-vue/lib/icon';
// 只引入编辑器核心和项目实际用到的 yaml、json 语言，避免打包 Monaco 全部语言和语言服务；
// 如需支持其他语言，需在此引入对应的 contribution，并在 getWorker 中补充其 worker
import * as monaco from 'monaco-editor/esm/vs/editor/edcore.main';
import 'monaco-editor/esm/vs/basic-languages/yaml/yaml.contribution';
import 'monaco-editor/esm/vs/language/json/monaco.contribution';
import editorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker';
import jsonWorker from 'monaco-editor/esm/vs/language/json/json.worker?worker';

const {
  modelValue = 'yaml',
  language = 'yaml',
  readOnly = false,
  width = '100%',
  height = '100%',
  theme = 'vs-dark',
  minimap = true,
  showFormat = false,
  showCopy = false,
  showFullScreen = false,
} = defineProps<IProps>();

const emit = defineEmits<{
  'change': [data: string, event: monaco.editor.IModelContentChangedEvent]
  'update:modelValue': [data: string, event: monaco.editor.IModelContentChangedEvent]
  'find-state-changed': [data: boolean]
}>();

// 修复 Monaco Editor 的 Worker 加载问题
self.MonacoEnvironment = {
  getWorker(_, label) {
    if (label === 'json') {
      return new jsonWorker();
    }
    return new editorWorker();
  },
};

interface IProps {
  modelValue?: string | object | Array<string | object>
  // 仅支持上方已引入的语言；新增语言需同步引入对应的 contribution 和 worker
  language?: 'yaml' | 'json'
  readOnly?: boolean
  width?: string | number
  height?: string | number
  theme?: string
  minimap?: boolean
  showFormat?: boolean
  showCopy?: boolean
  showFullScreen?: boolean
}

interface IFindControllerContribution extends monaco.editor.IEditorContribution {
  getState?: () => {
    isRevealed: boolean
    onFindReplaceStateChange: (callback: () => void) => monaco.IDisposable
  }
}

// 兼容 monaco-editor 0.52.x 内部 WordHighlighter.runDelayer.trigger 未捕获 cancel 拒绝的问题：
// 在光标或内容变更后 50ms 内销毁编辑器时，Delayer.dispose() 会产生未处理的 Canceled rejection
interface IWordHighlighterContribution extends monaco.editor.IEditorContribution {
  wordHighlighter?: {
    runDelayer?: {
      completionPromise?: Promise<unknown> | null
    }
  } | null
}

const { t } = useI18n();

let editor: monaco.editor.IStandaloneCodeEditor | null = null; // 编辑器实例
let ownedModel: monaco.editor.ITextModel | null = null; // 本组件创建并持有的文本模型
const editorContainer = useTemplateRef('editorContainer');
const monacoEditor = useTemplateRef('monacoEditor');
// 编辑器装饰器（高亮效果等）
let decorations: monaco.editor.IEditorDecorationsCollection | null = null;
// 当前组件注册的 Monaco 事件订阅
let editorDisposables: monaco.IDisposable[] = [];
// 已绑定 fullscreenchange 事件的容器元素
let fullscreenContainer: HTMLElement | null = null;
// 全屏开关变量
const isFullScreen = ref(false);
const handleFullscreenChange = () => {
  if (!document.fullscreenElement) {
    isFullScreen.value = false;
  }
};
// 可切换字号范围
const fontSizeOptions = [14, 20, 24];
// 可切换行高范围
const lineHeight = [24, 30, 34];
// 当前选中字号的index
const currentFontSizeIndex = ref(0);

const style = computed(() => ({
  width: typeof width === 'number' ? `${width}px` : width,
  height: typeof height === 'number' ? `${height}px` : height,
}));

// 设置值
const setValue = (value: string | object | Array<string | object>) => {
  try {
    if (!editor) return null;
    return editor.setValue(typeof value === 'string' ? value : JSON.stringify(value));
  }
  catch (err) {
    console.log('err', err);
  }
};

// 非只读模式时，建议手动调用setValue方法，watch在双向绑定时会让编辑器抖动
watch(() => modelValue, () => {
  if (readOnly) {
    setValue(modelValue);
  }
});

// 获取编辑器中的值
const getValue = () => {
  if (!editor) return '';
  return editor.getValue();
};

// 释放本组件拥有的编辑器、模型、装饰器及事件监听，不影响外部仍在使用的资源
const disposeEditor = () => {
  if (fullscreenContainer) {
    fullscreenContainer.removeEventListener('fullscreenchange', handleFullscreenChange);
    fullscreenContainer = null;
  }
  isFullScreen.value = false;

  for (const disposable of editorDisposables) {
    disposable.dispose();
  }
  editorDisposables = [];

  decorations?.clear();
  decorations = null;

  const modelToDispose = ownedModel;
  ownedModel = null;
  if (modelToDispose && !modelToDispose.isDisposed()) {
    // 仅清理本组件自有模型的 markers，避免影响其他编辑器实例
    monaco.editor.setModelMarkers(modelToDispose, 'owner', []);
  }

  const editorToDispose = editor;
  editor = null;
  // 在编辑器销毁前为挂起的 WordHighlighter 延时任务补充兜底捕获，避免触发未处理的 Canceled rejection
  const wordHighlighter = editorToDispose
    ?.getContribution<IWordHighlighterContribution>('editor.contrib.wordHighlighter')
    ?.wordHighlighter;
  wordHighlighter?.runDelayer?.completionPromise?.catch(() => undefined);
  editorToDispose?.dispose();

  // 兜底释放本组件创建且仍存活的自有模型（外部模型不受影响）
  if (modelToDispose && !modelToDispose.isDisposed()) {
    modelToDispose.dispose();
  }
};

// 初始化编辑器
const initEditor = () => {
  if (!monacoEditor.value) return;
  if (editor) {
    disposeEditor();
  }
  editor = monaco.editor.create(monacoEditor.value, {
    value: typeof modelValue === 'string' ? modelValue : JSON.stringify(modelValue),
    theme: theme, // 主题
    language: language,
    folding: true, // 是否折叠
    foldingHighlight: true, // 折叠等高线
    foldingStrategy: 'indentation', // 折叠方式  auto | indentation
    showFoldingControls: 'always', // 是否一直显示折叠 always | mouseover
    disableLayerHinting: true, // 等宽优化
    emptySelectionClipboard: false, // 空选择剪切板
    selectionClipboard: false, // 选择剪切板
    automaticLayout: true, // 自动布局
    codeLens: false, // 代码镜头
    scrollBeyondLastLine: false, // 滚动完最后一行后再滚动一屏幕
    colorDecorators: true, // 颜色装饰器
    accessibilitySupport: 'off', // 辅助功能支持  "auto" | "off" | "on"
    lineNumbers: 'on', // 行号 取值： "on" | "off" | "relative" | "interval" | function
    lineNumbersMinChars: 5, // 行号最小字符   number
    readOnly: readOnly, // 是否只读  取值 true | false
    lineHeight: 24,
    glyphMargin: false, // 是否显示行号左侧装饰，用于显示当前行的错误信息等级：error | warning
    minimap: { enabled: minimap }, // 小地图
    wordWrap: 'on', // 启用 soft-wraps
    contextmenu: false, // 禁用右键菜单
  });
  ownedModel = editor.getModel();

  editorMounted(); // 编辑器初始化后
  // 初始化编辑器装饰
  decorations = editor.createDecorationsCollection([]);
  // 定义一个资源导入导出页要用的主题
  monaco.editor.defineTheme('import-theme', {
    base: 'vs-dark',
    inherit: true,
    rules: [],
    colors: { 'editor.background': '#1A1A1A' },
  });

  // 全屏监听
  const container = editorContainer.value;
  if (container) {
    fullscreenContainer = container;
    container.addEventListener('fullscreenchange', handleFullscreenChange);
  }
};

const editorMounted = () => {
  if (!editor) return;

  editorDisposables.push(
    editor.onDidChangeModelContent((event) => {
      const yamlValue = getValue();
      emitChange(yamlValue, event);
    }),
  );

  // 监听搜索工具状态变化，把可视状态传递出去
  const findController = editor.getContribution<IFindControllerContribution>('editor.contrib.findController');
  const findStateDisposable = findController
    ?.getState?.()
    ?.onFindReplaceStateChange(() => {
      const isVisible = Boolean(findController.getState?.().isRevealed);
      emit('find-state-changed', isVisible);
    });
  if (findStateDisposable) {
    editorDisposables.push(findStateDisposable);
  }
};

// 修改editor的值
const emitChange = (emitValue: string, event: monaco.editor.IModelContentChangedEvent) => {
  emit('change', emitValue, event);
  emit('update:modelValue', emitValue, event);
};

// 更改光标位置
const setCursorPos = ({ lineNumber, column, toBottom = false }: Partial<monaco.IPosition> & { toBottom?: boolean }) => {
  const model = editor?.getModel();
  if (!editor || !model) return;

  const targetLine = toBottom ? model.getLineCount() : lineNumber;
  if (!targetLine) return;

  const target = new monaco.Position(targetLine, column ?? model.getLineLastNonWhitespaceColumn(targetLine));
  editor.focus();
  editor.setPosition(target);
  editor.revealPositionInCenter(target);
};

const setLineDecorations = (ranges: monaco.IRange[]) => {
  decorations?.set(ranges.map(({ startLineNumber, startColumn }) => ({
    range: new monaco.Range(startLineNumber, startColumn, startLineNumber, startColumn),
    options: {
      isWholeLine: true,
      className: 'line-highlight-error',
      glyphMarginClassName: 'apigateway-icon icon-ag-exclamation-circle-fill f14',
    },
  })));
};

const setMarkers = (errors: Omit<monaco.editor.IMarkerData, 'severity'>[]) => {
  const model = editor?.getModel();
  if (model) {
    monaco.editor.setModelMarkers(model, 'owner', errors.map(error => ({
      ...error,
      severity: monaco.MarkerSeverity.Error,
    })));
  }
};

const getModel = () => editor?.getModel();

const showFindPanel = () => {
  editor?.trigger('', 'actions.find', null);
};

const closeFindPanel = () => {
  editor?.trigger('', 'closeFindWidget', null);
};

const switchFontSize = () => {
  currentFontSizeIndex.value = (currentFontSizeIndex.value + 1) % fontSizeOptions.length;
  editor?.updateOptions({
    fontSize: fontSizeOptions[currentFontSizeIndex.value],
    lineHeight: lineHeight[currentFontSizeIndex.value],
  });
};

const handleFormat = () => {
  if (language === 'json') { // 格式化 JSON 文档
    editor?.trigger('a', 'editor.action.formatDocument', null);
  }
  // yaml 格式 需 npm i yamljs 拓展支持
};

const handleCopy = () => {
  if (!editor) return;
  copy(editor.getValue());
};

const handleFullScreen = () => {
  if (!editor) return;
  const container = editorContainer.value;

  if (isFullScreen.value) {
    document.exitFullscreen();
    isFullScreen.value = false;
  }
  else {
    container?.requestFullscreen();
    isFullScreen.value = true;
  }
  editor.layout();
};

const setTheme = (theme: string) => {
  monaco.editor.setTheme(theme);
};

const updateOptions = (options: Parameters<monaco.editor.IStandaloneCodeEditor['updateOptions']>[0]) => {
  editor?.updateOptions(options);
};

// 挂载
onMounted(() => {
  initEditor();
});

// 卸载时释放本组件拥有的编辑器实例、模型、装饰器及事件监听
onBeforeUnmount(() => {
  disposeEditor();
});

defineExpose({
  setValue,
  setCursorPos,
  setLineDecorations,
  setMarkers,
  getModel,
  getValue,
  showFindPanel,
  closeFindPanel,
  switchFontSize,
  setTheme,
  updateOptions,
  handleFormat,
});

</script>

<style scoped lang="scss">
.codemirror {
  position: relative;
  width: 100%;
  height: 100%;

  .monaco-editor {
    position: absolute;
    inset: 0;
  }

  &.with-tools {
    height: calc(100% - 26px);

    .monaco-editor {
      inset: 26px 0 0;
    }
  }

  .tools {
    position: absolute;
    top: 5px;
    right: 14px;
    display: flex;
    align-items: center;

    .tool-icon {
      margin-left: 12px;
      font-size: var(--ag-font-size-md);
      color: var(--ag-text-muted);
      cursor: pointer;

      &:hover {
        color: var(--ag-color-primary);
      }
    }
  }
}
</style>
