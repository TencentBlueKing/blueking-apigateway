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
    class="ag-code-editor"
    :class="{ 'with-tools': showFormat || showCopy || showFullScreen }"
    @keydown.esc="handleEscKeydown"
  >
    <div
      ref="editorHost"
      class="ag-code-editor-host"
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
import { Message } from 'bkui-vue';
import { CopyShape, FilliscreenLine } from 'bkui-vue/lib/icon';
import {
  EditorSelection,
  EditorState,
  EditorView,
  type ICodeEditorCompartments,
  applyExternalMarkers,
  applyFormattedJson,
  closeSearchPanel,
  createCodeEditorView,
  createEditorCompartments,
  createEditorTheme,
  createErrorGutterExtension,
  createFontTheme,
  createLanguageExtension,
  forceLinting,
  formatJsonContent,
  normalizeEditorValue,
  offsetToPosition,
  openSearchPanel,
  replaceEditorDocument,
  resolveCursorOffset,
  searchPanelOpen,
  setErrorLinesEffect,
} from './codemirror';
import type {
  CodeEditorLanguage,
  CodeEditorTheme,
  ICodeEditorChangeEvent,
  ICodeEditorMarker,
  ICodeEditorPosition,
  ICodeEditorRange,
  ICodeEditorRuntimeOptions,
} from './types';

interface IProps {
  modelValue?: string | object | Array<string | object>
  // 仅支持已接入的语言；新增语言需在 codemirror.ts 中同步注册对应语言包
  language?: CodeEditorLanguage
  readOnly?: boolean
  width?: string | number
  height?: string | number
  theme?: CodeEditorTheme
  showFormat?: boolean
  showCopy?: boolean
  showFullScreen?: boolean
}

const {
  modelValue = 'yaml',
  language = 'yaml',
  readOnly = false,
  width = '100%',
  height = '100%',
  theme = 'vs-dark',
  showFormat = false,
  showCopy = false,
  showFullScreen = false,
} = defineProps<IProps>();

const emit = defineEmits<{
  'change': [data: string, event: ICodeEditorChangeEvent]
  'update:modelValue': [data: string, event: ICodeEditorChangeEvent]
  'find-state-changed': [data: boolean]
}>();

const { t } = useI18n();

// CodeMirror 实例与动态配置容器（非响应式，避免被 Vue Proxy 代理）
let view: EditorView | null = null;
let compartments: ICodeEditorCompartments | null = null;
// 文档内容变更版本号，供调用方做异步校验防竞态快照
let versionId = 0;
// 记录上一次查找面板的显隐状态，仅在状态切换时向外派发事件
let lastFindOpen = false;
// 已绑定 fullscreenchange 事件的容器元素
let fullscreenContainer: HTMLElement | null = null;

// 运行时生效配置（允许经由 props 或 updateOptions / setTheme 动态修改）
let activeReadOnly = readOnly;
let activeLanguage: CodeEditorLanguage = language;
let activeTheme: CodeEditorTheme = theme;
let activeGlyphMargin = false;
let activeFontSize = 14;
let activeLineHeight = 24;

const editorContainer = useTemplateRef<HTMLElement>('editorContainer');
const editorHost = useTemplateRef<HTMLElement>('editorHost');

// 全屏开关变量
const isFullScreen = shallowRef(false);
const handleFullscreenChange = () => {
  if (!document.fullscreenElement) {
    isFullScreen.value = false;
  }
  view?.requestMeasure();
};

// 编辑器已处理的 Esc（关闭查找/跳转面板、取消选区）不再冒泡，避免外层侧栏一并关闭而丢失未保存内容
const handleEscKeydown = (event: KeyboardEvent) => {
  if (event.defaultPrevented) {
    event.stopPropagation();
  }
};

// 可切换字号与行高档位
const fontSizeOptions = [14, 20, 24];
const lineHeightOptions = [24, 30, 34];
const currentFontSizeIndex = shallowRef(0);

const style = computed(() => ({
  width: typeof width === 'number' ? `${width}px` : width,
  height: typeof height === 'number' ? `${height}px` : height,
}));

// CodeMirror 搜索/跳转面板词条，随应用语言自动响应更新
const searchPhrases = computed<Record<string, string>>(() => ({
  'Find': t('查找'),
  'Replace': t('替换'),
  'next': t('下一个'),
  'previous': t('上一个'),
  'match case': t('区分大小写'),
  'regexp': t('正则表达式'),
  'by word': t('全词匹配'),
  'replace': t('替换'),
  'replace all': t('全部替换'),
  'close': t('关闭'),
  'Go to line': t('跳转至行'),
  'go': t('跳转'),
  'current match': t('当前匹配'),
  'on line': t('位于行'),
  'No results': t('无结果'),
  'Toggle Replace': t('切换替换'),
  'Invalid regexp': t('正则表达式无效'),
}));

const emitChange = (emitValue: string, nextVersionId: number) => {
  const payload: ICodeEditorChangeEvent = {
    value: emitValue,
    versionId: nextVersionId,
  };
  emit('change', emitValue, payload);
  emit('update:modelValue', emitValue, payload);
};

// 设置编辑器内容（外部整体加载/回显时清空撤销栈，与原 Monaco setValue 语义保持一致）
const setValue = (value: string | object | Array<string | object>) => {
  if (!view || !compartments) {
    return null;
  }
  const nextText = normalizeEditorValue(value);
  const currentText = view.state.doc.toString();
  if (nextText === currentText) {
    return null;
  }
  replaceEditorDocument(view, compartments, nextText);
  return null;
};

// 非只读模式时由调用方显式调用 setValue，避免双向绑定 watch 导致输入光标抖动
watch(() => modelValue, (nextValue) => {
  if (activeReadOnly) {
    setValue(nextValue);
  }
});

watch(() => readOnly, (nextReadOnly) => {
  updateOptions({ readOnly: nextReadOnly });
});

watch(() => language, (nextLanguage) => {
  activeLanguage = nextLanguage;
  if (!view || !compartments) {
    return;
  }
  view.dispatch({
    effects: compartments.language.reconfigure(
      createLanguageExtension(activeLanguage, activeReadOnly),
    ),
  });
  forceLinting(view);
});

watch(() => theme, (nextTheme) => {
  setTheme(nextTheme);
});

watch(searchPhrases, (nextPhrases) => {
  if (!view || !compartments) {
    return;
  }
  view.dispatch({
    effects: compartments.phrases.reconfigure(EditorState.phrases.of(nextPhrases)),
  });
});

// 获取编辑器中的值
const getValue = () => {
  if (!view) {
    return '';
  }
  return view.state.doc.toString();
};

// 获取当前文档内容版本号（卸载后返回 0）
const getVersionId = () => (view ? versionId : 0);

// 将 0-based 文档字符偏移转换为 1-based 行列坐标
const getPositionAt = (offset: number): ICodeEditorPosition | null => {
  if (!view) {
    return null;
  }
  return offsetToPosition(view.state.doc, offset);
};

// 释放编辑器实例与全屏事件监听
const disposeEditor = () => {
  if (fullscreenContainer) {
    fullscreenContainer.removeEventListener('fullscreenchange', handleFullscreenChange);
    fullscreenContainer = null;
  }
  isFullScreen.value = false;
  lastFindOpen = false;

  const viewToDispose = view;
  view = null;
  compartments = null;
  versionId = 0;

  viewToDispose?.destroy();
};

// 初始化 CodeMirror 6 编辑器
const initEditor = () => {
  if (!editorHost.value) {
    return;
  }
  activeReadOnly = readOnly;
  activeLanguage = language;
  activeTheme = theme;
  versionId = 1;
  lastFindOpen = false;
  compartments = createEditorCompartments();

  const initialDoc = normalizeEditorValue(modelValue);
  view = createCodeEditorView({
    parent: editorHost.value,
    doc: initialDoc,
    language: activeLanguage,
    readOnly: activeReadOnly,
    theme: activeTheme,
    fontSize: activeFontSize,
    lineHeight: activeLineHeight,
    glyphMargin: activeGlyphMargin,
    phrases: searchPhrases.value,
    compartments,
    onUpdate: (update) => {
      if (!view) {
        return;
      }
      if (update.docChanged) {
        versionId += 1;
        emitChange(update.state.doc.toString(), versionId);
      }
      const findOpen = searchPanelOpen(update.state);
      if (findOpen !== lastFindOpen) {
        lastFindOpen = findOpen;
        emit('find-state-changed', findOpen);
      }
    },
  });

  const container = editorContainer.value;
  if (container) {
    fullscreenContainer = container;
    container.addEventListener('fullscreenchange', handleFullscreenChange);
  }
};

// 更改光标位置并滚动至可视区域居中
const setCursorPos = ({
  lineNumber,
  column,
  toBottom = false,
}: Partial<ICodeEditorPosition> & { toBottom?: boolean }) => {
  if (!view) {
    return;
  }
  const offset = resolveCursorOffset(view.state.doc, {
    lineNumber,
    column,
    toBottom,
  });
  if (offset === null) {
    return;
  }
  view.dispatch({
    selection: EditorSelection.cursor(offset),
    effects: EditorView.scrollIntoView(offset, { y: 'center' }),
  });
  view.focus();
};

// 设置错误行高亮装饰与左侧错误图标
const setLineDecorations = (ranges: ICodeEditorRange[]) => {
  if (!view) {
    return;
  }
  const lineNumbers = ranges.map(({ startLineNumber }) => startLineNumber);
  view.dispatch({
    effects: setErrorLinesEffect.of(lineNumbers),
  });
};

// 设置错误波浪线与悬停诊断提示（与可编辑 JSON 内置语法诊断独立合并，互不覆盖）
const setMarkers = (errors: ICodeEditorMarker[]) => {
  if (!view) {
    return;
  }
  applyExternalMarkers(view, errors, activeLanguage === 'json' && !activeReadOnly);
};

const showFindPanel = () => {
  if (!view) {
    return;
  }
  openSearchPanel(view);
};

const closeFindPanel = () => {
  if (!view) {
    return;
  }
  closeSearchPanel(view);
};

const switchFontSize = () => {
  currentFontSizeIndex.value = (currentFontSizeIndex.value + 1) % fontSizeOptions.length;
  updateOptions({
    fontSize: fontSizeOptions[currentFontSizeIndex.value],
    lineHeight: lineHeightOptions[currentFontSizeIndex.value],
  });
};

const handleFormat = () => {
  if (!view || !compartments || activeLanguage !== 'json') {
    return;
  }
  const currentText = view.state.doc.toString();
  const formatted = formatJsonContent(currentText);
  if (formatted === null) {
    // 只读场景会对任意响应体自动调用格式化，仅在可编辑时提示；全屏时挂载到容器内，避免提示被遮挡
    if (!activeReadOnly && currentText.trim()) {
      Message({
        theme: 'warning',
        message: t('请输入合法的 JSON'),
        getContainer: isFullScreen.value ? editorContainer.value : undefined,
      });
    }
    return;
  }
  if (formatted === currentText) {
    return;
  }
  if (activeReadOnly) {
    replaceEditorDocument(view, compartments, formatted);
  }
  else {
    applyFormattedJson(view, formatted);
  }
};

const handleCopy = () => {
  if (!view) {
    return;
  }
  copy(view.state.doc.toString());
};

const handleFullScreen = () => {
  if (!view) {
    return;
  }
  const container = editorContainer.value;

  if (isFullScreen.value) {
    document.exitFullscreen();
    isFullScreen.value = false;
  }
  else {
    container?.requestFullscreen();
    isFullScreen.value = true;
  }
  view.requestMeasure();
};

const setTheme = (nextTheme: CodeEditorTheme) => {
  activeTheme = nextTheme;
  if (!view || !compartments) {
    return;
  }
  view.dispatch({
    effects: compartments.theme.reconfigure(createEditorTheme(activeTheme)),
  });
};

const updateOptions = (options: ICodeEditorRuntimeOptions) => {
  if (!view || !compartments) {
    if (options.readOnly !== undefined) {
      activeReadOnly = options.readOnly;
    }
    if (options.glyphMargin !== undefined) {
      activeGlyphMargin = options.glyphMargin;
    }
    if (options.fontSize !== undefined) {
      activeFontSize = options.fontSize;
    }
    if (options.lineHeight !== undefined) {
      activeLineHeight = options.lineHeight;
    }
    return;
  }

  const effects = [];
  let shouldRefreshLint = false;
  if (options.readOnly !== undefined && options.readOnly !== activeReadOnly) {
    activeReadOnly = options.readOnly;
    shouldRefreshLint = true;
    effects.push(
      compartments.readOnly.reconfigure(EditorState.readOnly.of(activeReadOnly)),
      compartments.language.reconfigure(createLanguageExtension(activeLanguage, activeReadOnly)),
    );
  }
  if (options.glyphMargin !== undefined && options.glyphMargin !== activeGlyphMargin) {
    activeGlyphMargin = options.glyphMargin;
    effects.push(
      compartments.glyphMargin.reconfigure(createErrorGutterExtension(activeGlyphMargin)),
    );
  }
  if (options.fontSize !== undefined || options.lineHeight !== undefined) {
    if (options.fontSize !== undefined) {
      activeFontSize = options.fontSize;
    }
    if (options.lineHeight !== undefined) {
      activeLineHeight = options.lineHeight;
    }
    effects.push(
      compartments.font.reconfigure(createFontTheme(activeFontSize, activeLineHeight)),
    );
  }

  if (effects.length > 0) {
    view.dispatch({ effects });
    if (shouldRefreshLint) {
      forceLinting(view);
    }
  }
};

onMounted(() => {
  initEditor();
});

onBeforeUnmount(() => {
  disposeEditor();
});

defineExpose({
  setValue,
  setCursorPos,
  setLineDecorations,
  setMarkers,
  getValue,
  getVersionId,
  getPositionAt,
  showFindPanel,
  closeFindPanel,
  switchFontSize,
  setTheme,
  updateOptions,
  handleFormat,
});
</script>

<style scoped lang="scss">
.ag-code-editor {
  position: relative;
  width: 100%;
  height: 100%;

  .ag-code-editor-host {
    position: absolute;
    inset: 0;
  }

  &.with-tools {
    height: calc(100% - 26px);

    .ag-code-editor-host {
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
