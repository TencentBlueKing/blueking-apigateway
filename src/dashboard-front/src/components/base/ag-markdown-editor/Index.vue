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

<template>
  <div
    ref="editorRootRef"
    class="ag-md-editor"
    :class="[
      `is-theme-${theme}`,
      {
        'is-fullscreen': isFullscreen || isReadModel,
        'is-readmodel': isReadModel,
      },
    ]"
  >
    <div
      v-if="toolbarsFlag && !isReadModel"
      ref="toolbarRef"
      role="toolbar"
      focusgroup="toolbar wrap"
      :aria-label="t('Markdown 工具栏')"
      :aria-controls="textareaId"
      class="ag-md-toolbar"
      @focusin="handleToolbarFocusIn"
      @keydown="handleToolbarKeydown"
    >
      <div class="ag-md-toolbar-left">
        <template
          v-for="(group, groupIndex) in visibleToolbarGroups"
          :key="group.id"
        >
          <span
            v-if="groupIndex > 0"
            role="separator"
            aria-orientation="vertical"
            class="ag-md-divider"
          />
          <div
            role="group"
            :aria-label="group.label"
            class="ag-md-group"
          >
            <button
              v-for="item in group.items"
              :key="item.key"
              type="button"
              class="ag-md-btn"
              :aria-label="item.label"
              :title="item.label"
              @click="handleFormatAction(item.key)"
            >
              <svg
                aria-hidden="true"
                class="ag-md-icon"
                viewBox="0 0 16 16"
                fill="none"
              >
                <path
                  v-for="(d, idx) in item.paths"
                  :key="idx"
                  :d="d"
                  stroke="currentColor"
                  stroke-width="1.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </div>
        </template>

        <span
          v-if="showHistoryDivider"
          role="separator"
          aria-orientation="vertical"
          class="ag-md-divider"
        />

        <div
          v-if="hasHistoryControls"
          role="group"
          :aria-label="t('历史操作')"
          class="ag-md-group"
        >
          <button
            v-if="mergedToolbars.undo"
            type="button"
            class="ag-md-btn"
            :aria-label="t('撤销')"
            :title="t('撤销')"
            :aria-disabled="canUndo ? undefined : 'true'"
            @click="handleUndo"
          >
            <svg
              aria-hidden="true"
              class="ag-md-icon"
              viewBox="0 0 16 16"
              fill="none"
            >
              <path
                d="M5.5 4.5L2.5 7.5L5.5 10.5M3 7.5H9.5C11.7 7.5 13.5 9.1 13.5 11.2V12"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>
          <button
            v-if="mergedToolbars.redo"
            type="button"
            class="ag-md-btn"
            :aria-label="t('重做')"
            :title="t('重做')"
            :aria-disabled="canRedo ? undefined : 'true'"
            @click="handleRedo"
          >
            <svg
              aria-hidden="true"
              class="ag-md-icon"
              viewBox="0 0 16 16"
              fill="none"
            >
              <path
                d="M10.5 4.5L13.5 7.5L10.5 10.5M13 7.5H6.5C4.3 7.5 2.5 9.1 2.5 11.2V12"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>
        </div>
      </div>

      <div
        v-if="hasViewControls"
        role="group"
        :aria-label="t('视图模式')"
        class="ag-md-group ag-md-toolbar-right"
      >
        <button
          v-if="mergedToolbars.preview"
          type="button"
          class="ag-md-btn"
          :aria-label="t('预览')"
          :title="isPreviewOnly ? t('编辑') : t('预览')"
          :aria-pressed="isPreviewOnly"
          @click="togglePreviewOnly"
        >
          <svg
            aria-hidden="true"
            class="ag-md-icon"
            viewBox="0 0 16 16"
            fill="none"
          >
            <path
              d="M1.5 8C2.9 5.2 5.3 3.8 8 3.8C10.7 3.8 13.1 5.2 14.5 8"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linejoin="round"
            />
            <path
              d="M14.5 8C13.1 10.8 10.7 12.2 8 12.2C5.3 12.2 2.9 10.8 1.5 8"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linejoin="round"
            />
            <path
              d="M8 9.8C9 9.8 9.8 9 9.8 8C9.8 7 9 6.2 8 6.2C7 6.2 6.2 7 6.2 8C6.2 9 7 9.8 8 9.8Z"
              stroke="currentColor"
              stroke-width="1.4"
            />
          </svg>
        </button>

        <button
          v-if="mergedToolbars.subfield"
          type="button"
          class="ag-md-btn"
          :aria-label="t('分栏')"
          :title="isSubfieldMode ? t('单栏') : t('分栏')"
          :aria-pressed="isSubfieldMode"
          @click="toggleSubfield"
        >
          <svg
            aria-hidden="true"
            class="ag-md-icon"
            viewBox="0 0 16 16"
            fill="none"
          >
            <path
              d="M2.5 3.5H13.5V12.5H2.5V3.5ZM8 3.5V12.5"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linejoin="round"
            />
          </svg>
        </button>

        <button
          v-if="mergedToolbars.readmodel"
          type="button"
          class="ag-md-btn"
          :aria-label="t('沉浸阅读')"
          :title="t('沉浸阅读')"
          :aria-pressed="isReadModel"
          @click="enterReadModel"
        >
          <svg
            aria-hidden="true"
            class="ag-md-icon"
            viewBox="0 0 16 16"
            fill="none"
          >
            <path
              d="M2.5 3.5H6.5C7.3 3.5 8 4.2 8 5V12.5C8 11.8 7.3 11.2 6.5 11.2H2.5V3.5Z"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linejoin="round"
            />
            <path
              d="M13.5 3.5H9.5C8.7 3.5 8 4.2 8 5V12.5C8 11.8 8.7 11.2 9.5 11.2H13.5V3.5Z"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linejoin="round"
            />
          </svg>
        </button>

        <button
          v-if="mergedToolbars.fullscreen"
          type="button"
          class="ag-md-btn"
          :aria-label="isFullscreen ? t('退出全屏') : t('全屏')"
          :title="isFullscreen ? t('退出全屏') : t('全屏')"
          :aria-pressed="isFullscreen"
          @click="toggleFullscreen"
        >
          <svg
            v-if="!isFullscreen"
            aria-hidden="true"
            class="ag-md-icon"
            viewBox="0 0 16 16"
            fill="none"
          >
            <path
              d="M2.5 6V2.5H6M10 2.5H13.5V6M13.5 10V13.5H10M6 13.5H2.5V10"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          <svg
            v-else
            aria-hidden="true"
            class="ag-md-icon"
            viewBox="0 0 16 16"
            fill="none"
          >
            <path
              d="M6 2.5V6H2.5M10 2.5V6H13.5M13.5 10H10V13.5M2.5 10H6V13.5"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
      </div>
    </div>

    <div
      v-if="isReadModel"
      class="ag-md-readmodel-bar"
    >
      <button
        type="button"
        class="ag-md-readmodel-exit"
        :aria-label="t('退出阅读')"
        @click="exitReadModel"
      >
        {{ t('退出阅读') }}
      </button>
    </div>

    <div
      class="ag-md-body"
      :class="{ 'is-split': showEditPane && showPreviewPane }"
    >
      <div
        v-show="showEditPane"
        class="ag-md-pane ag-md-edit-pane"
      >
        <textarea
          :id="textareaId"
          ref="textareaRef"
          :value="content"
          class="ag-md-textarea"
          :style="editorTextStyle"
          :placeholder="resolvedPlaceholder"
          spellcheck="false"
          @compositionstart="handleCompositionStart"
          @compositionend="handleCompositionEnd"
          @input="handleInput"
          @keydown="handleEditorKeydown"
        />
      </div>

      <div
        v-show="showPreviewPane"
        class="ag-md-pane ag-md-preview-pane"
      >
        <div
          v-if="renderedHtml"
          ref="previewRef"
          v-bk-xss-html="sanitizedPreviewPayload"
          class="ag-markdown-view ag-md-preview-content"
          @click="handlePreviewClick"
        />
        <div
          v-else
          class="ag-md-preview-empty"
        >
          {{ t('暂无预览内容') }}
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { MARKDOWN_XSS_OPTIONS } from '@/constants/markdown-xss-options';
import { createMarkdownRenderer } from '@/utils/markdown';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';
import { openExternalLink } from '@/utils/safe-open';
import {
  type IHistoryEntry,
  type IHistoryPushOptions,
  type IMarkdownActionLabels,
  type ITextSelectionResult,
  applyTabIndent,
  applyToolbarAction,
  createHistoryStack,
} from './toolbar-actions';
import type {
  IMarkdownEditorExpose,
  IMarkdownEditorProps,
  IMarkdownEditorToolbars,
  MarkdownFormatAction,
} from './types';

interface IToolbarButtonSpec {
  key: MarkdownFormatAction
  label: string
  paths: string[]
}

const content = defineModel<string>({ default: '' });

const {
  toolbars = undefined,
  toolbarsFlag = true,
  subfield = false,
  defaultOpen = 'edit',
  tabSize = 4,
  fontSize = 14,
  placeholder = '',
  theme = 'light',
} = defineProps<IMarkdownEditorProps>();

const emit = defineEmits<{ 'full-screen': [isFullscreen: boolean] }>();

const DEFAULT_TOOLBARS: Required<IMarkdownEditorToolbars> = {
  bold: true,
  italic: true,
  header: true,
  underline: true,
  strikethrough: true,
  mark: true,
  quote: true,
  ol: true,
  ul: true,
  link: true,
  image: false,
  code: true,
  table: true,
  alignleft: false,
  aligncenter: false,
  alignright: false,
  undo: true,
  redo: true,
  preview: true,
  subfield: true,
  readmodel: true,
  fullscreen: true,
};

const { t } = useI18n();
const textareaId = useId();
const editorRootRef = useTemplateRef<HTMLElement>('editorRootRef');
const textareaRef = useTemplateRef<HTMLTextAreaElement>('textareaRef');
const toolbarRef = useTemplateRef<HTMLElement>('toolbarRef');
const previewRef = useTemplateRef<HTMLElement>('previewRef');

useMarkdownTables(previewRef);

const { renderMarkdown } = createMarkdownRenderer({ withCopyButton: false });

const isSubfieldMode = shallowRef(subfield);
const isPreviewOnly = shallowRef(!subfield && defaultOpen === 'preview');
const isFullscreen = shallowRef(false);
const isReadModel = shallowRef(false);

const history = createHistoryStack(content.value);
const historyVersion = shallowRef(0);
let isComposing = false;

const supportsFocusGroup = typeof HTMLElement !== 'undefined' && 'focusGroup' in HTMLElement.prototype;

const mergedToolbars = computed<IMarkdownEditorToolbars>(() => (
  toolbars ? { ...toolbars } : DEFAULT_TOOLBARS
));

const resolvedPlaceholder = computed(() => placeholder || t('请输入 Markdown 内容'));

const editorTextStyle = computed(() => ({
  fontSize: typeof fontSize === 'number' ? `${fontSize}px` : (/^\d+$/.test(fontSize) ? `${fontSize}px` : fontSize),
}));

const showEditPane = computed(() => !isReadModel.value && (isSubfieldMode.value || !isPreviewOnly.value));
const showPreviewPane = computed(() => isReadModel.value || isSubfieldMode.value || isPreviewOnly.value);

const renderedHtml = computed(() => (
  showPreviewPane.value && content.value ? renderMarkdown(content.value).html : ''
));

const sanitizedPreviewPayload = computed(() => ({
  content: renderedHtml.value,
  options: MARKDOWN_XSS_OPTIONS,
}));

const canUndo = computed(() => {
  void historyVersion.value;
  return history.canUndo();
});

const canRedo = computed(() => {
  void historyVersion.value;
  return history.canRedo();
});

const actionLabels = computed<IMarkdownActionLabels>(() => ({
  bold: t('加粗'),
  italic: t('斜体'),
  header: t('标题'),
  underline: t('下划线'),
  strikethrough: t('删除线'),
  mark: t('标记'),
  quote: t('引用'),
  ol: t('有序列表'),
  ul: t('无序列表'),
  linkText: t('链接文本'),
  imageAlt: t('图片描述'),
  code: t('代码块'),
  col1: t('列1'),
  col2: t('列2'),
  col3: t('列3'),
  content: t('内容'),
}));

const formatGroupSpecs = computed<IToolbarButtonSpec[]>(() => [
  {
    key: 'bold',
    label: t('加粗'),
    paths: ['M4.5 3.5H8.5C9.9 3.5 11 4.4 11 5.7C11 6.8 10.1 7.7 8.9 7.8H4.5V3.5ZM4.5 7.8H9.2C10.6 7.8 11.7 8.8 11.7 10.2C11.7 11.6 10.6 12.5 9.1 12.5H4.5V7.8Z'],
  },
  {
    key: 'italic',
    label: t('斜体'),
    paths: ['M6.5 3.5H11.5M4.5 12.5H9.5M9.2 3.5L6.8 12.5'],
  },
  {
    key: 'header',
    label: t('标题'),
    paths: ['M3.5 3.5V12.5M9.5 3.5V12.5M3.5 8H9.5M12.5 7.5V12.5'],
  },
  {
    key: 'underline',
    label: t('下划线'),
    paths: ['M4.5 3.5V7.8C4.5 9.8 6 11.2 8 11.2C10 11.2 11.5 9.8 11.5 7.8V3.5M3.5 13H12.5'],
  },
  {
    key: 'strikethrough',
    label: t('删除线'),
    paths: ['M3 8H13M10.8 5.2C10.3 4.1 9.2 3.5 7.9 3.5C6.2 3.5 5 4.4 5 5.6C5 6.4 5.5 7 6.5 7.4M11 10.4C11 11.7 9.7 12.5 8 12.5C6.5 12.5 5.4 11.9 4.9 10.9'],
  },
  {
    key: 'mark',
    label: t('标记'),
    paths: ['M4 11.5L10.5 5L12.5 7L6 13.5H4V11.5ZM8.5 7L10.5 9M3 13.5H13'],
  },
]);

const insertGroupSpecs = computed<IToolbarButtonSpec[]>(() => [
  {
    key: 'quote',
    label: t('引用'),
    paths: ['M3.5 4.5H7V8.5C7 10.2 5.8 11.5 4 11.8M9.5 4.5H13V8.5C13 10.2 11.8 11.5 10 11.8'],
  },
  {
    key: 'ol',
    label: t('有序列表'),
    paths: ['M6.5 4.5H13M6.5 8H13M6.5 11.5H13M3 3.8L3.8 3.2V6M3 8.2C3.3 7.8 4.2 7.8 4.2 8.5C4.2 9.1 3 9.7 3 9.7H4.4M3 11.3H4.3L3.3 12.8'],
  },
  {
    key: 'ul',
    label: t('无序列表'),
    paths: ['M6.5 4.5H13M6.5 8H13M6.5 11.5H13M3.5 4.5H3.6M3.5 8H3.6M3.5 11.5H3.6'],
  },
  {
    key: 'link',
    label: t('链接'),
    paths: ['M6.8 9.2L9.2 6.8M5.2 10.8L4.1 11.9C3.2 12.8 1.8 11.4 2.7 10.5L5.2 8C6.1 7.1 7.5 8.5 6.6 9.4M10.8 5.2L11.9 4.1C12.8 3.2 14.2 4.6 13.3 5.5L10.8 8C9.9 8.9 8.5 7.5 9.4 6.6'],
  },
  {
    key: 'image',
    label: t('图片'),
    paths: ['M2.5 3.5H13.5V12.5H2.5V3.5ZM3 11L6.2 7.8L8.8 10.4L10.6 8.6L13 11M10.2 6H10.3'],
  },
  {
    key: 'code',
    label: t('代码块'),
    paths: ['M5.5 5L2.5 8L5.5 11M10.5 5L13.5 8L10.5 11M9 3.5L7 12.5'],
  },
  {
    key: 'table',
    label: t('表格'),
    paths: ['M2.5 3.5H13.5V12.5H2.5V3.5ZM2.5 6.5H13.5M2.5 9.5H13.5M6.2 3.5V12.5M9.8 3.5V12.5'],
  },
]);

const alignGroupSpecs = computed<IToolbarButtonSpec[]>(() => [
  {
    key: 'alignleft',
    label: t('左对齐'),
    paths: ['M2.5 4H13.5M2.5 7H10M2.5 10H13.5M2.5 13H8.5'],
  },
  {
    key: 'aligncenter',
    label: t('居中对齐'),
    paths: ['M2.5 4H13.5M4.5 7H11.5M2.5 10H13.5M5 13H11'],
  },
  {
    key: 'alignright',
    label: t('右对齐'),
    paths: ['M2.5 4H13.5M6 7H13.5M2.5 10H13.5M7.5 13H13.5'],
  },
]);

const visibleToolbarGroups = computed(() => ([
  {
    id: 'format',
    label: t('文本格式'),
    items: formatGroupSpecs.value.filter(item => Boolean(mergedToolbars.value[item.key])),
  },
  {
    id: 'insert',
    label: t('列表与插入'),
    items: insertGroupSpecs.value.filter(item => Boolean(mergedToolbars.value[item.key])),
  },
  {
    id: 'align',
    label: t('对齐方式'),
    items: alignGroupSpecs.value.filter(item => Boolean(mergedToolbars.value[item.key])),
  },
].filter(group => group.items.length > 0)));

const hasHistoryControls = computed(() => Boolean(mergedToolbars.value.undo || mergedToolbars.value.redo));
const showHistoryDivider = computed(() => (
  hasHistoryControls.value && visibleToolbarGroups.value.length > 0
));
const hasViewControls = computed(() => Boolean(
  mergedToolbars.value.preview
  || mergedToolbars.value.subfield
  || mergedToolbars.value.readmodel
  || mergedToolbars.value.fullscreen,
));

interface IScrollPosition {
  scrollTop: number
  scrollLeft: number
}

const pushHistory = (entry: IHistoryEntry, options?: IHistoryPushOptions) => {
  history.push(entry, options);
  historyVersion.value += 1;
};

const captureScrollPosition = (): IScrollPosition | null => {
  const el = textareaRef.value;
  if (!el || !showEditPane.value) {
    return null;
  }
  return {
    scrollTop: el.scrollTop,
    scrollLeft: el.scrollLeft,
  };
};

// 通过临时离屏镜像容器按 textarea 实际排版样式测量光标纵向区间（兼容长行软换行）
const measureCaretVerticalBounds = (
  el: HTMLTextAreaElement,
  position: number,
): {
  top: number
  bottom: number
} | null => {
  if (typeof document === 'undefined' || el.clientWidth <= 0 || el.clientHeight <= 0) {
    return null;
  }

  const style = getComputedStyle(el);
  const mirror = document.createElement('div');
  const mirrorStyle = mirror.style;

  mirrorStyle.position = 'fixed';
  mirrorStyle.top = '0';
  mirrorStyle.left = '-99999px';
  mirrorStyle.visibility = 'hidden';
  mirrorStyle.pointerEvents = 'none';
  mirrorStyle.boxSizing = 'border-box';
  mirrorStyle.width = `${el.clientWidth}px`;
  mirrorStyle.paddingTop = style.paddingTop;
  mirrorStyle.paddingRight = style.paddingRight;
  mirrorStyle.paddingBottom = style.paddingBottom;
  mirrorStyle.paddingLeft = style.paddingLeft;
  mirrorStyle.fontFamily = style.fontFamily;
  mirrorStyle.fontSize = style.fontSize;
  mirrorStyle.fontWeight = style.fontWeight;
  mirrorStyle.fontStyle = style.fontStyle;
  mirrorStyle.letterSpacing = style.letterSpacing;
  mirrorStyle.textTransform = style.textTransform;
  mirrorStyle.textIndent = style.textIndent;
  mirrorStyle.lineHeight = style.lineHeight;
  mirrorStyle.tabSize = style.tabSize;
  mirrorStyle.whiteSpace = 'pre-wrap';
  mirrorStyle.wordWrap = 'break-word';
  mirrorStyle.overflowWrap = 'break-word';
  mirrorStyle.wordBreak = style.wordBreak;

  const clampedPos = Math.max(0, Math.min(position, el.value.length));
  mirror.textContent = el.value.slice(0, clampedPos);
  const nextChar = el.value.slice(clampedPos, clampedPos + 1);
  const marker = document.createElement('span');
  // 光标位于行尾（换行前）或文本末尾时使用零宽空格占位，保证 marker 落在光标所在真实行
  marker.textContent = nextChar && nextChar !== '\n' ? nextChar : '\u200b';
  mirror.appendChild(marker);

  document.body.appendChild(mirror);
  try {
    const parsedLineHeight = Number.parseFloat(style.lineHeight);
    const lineHeight = Number.isFinite(parsedLineHeight) && parsedLineHeight > 0
      ? parsedLineHeight
      : (marker.offsetHeight || (Number.parseFloat(style.fontSize) || 14) * 1.6);
    const top = marker.offsetTop;
    return {
      top,
      bottom: top + lineHeight,
    };
  }
  finally {
    mirror.remove();
  }
};

// 若恢复后的光标仍在当前视口内则保持原滚动位置不动；
// 若已落在视口外（如滚动浏览远端后触发撤销/重做，或纯预览态切回编辑态），则将光标居中滚入可见区
const ensureCaretInView = (el: HTMLTextAreaElement, caretPos: number) => {
  const bounds = measureCaretVerticalBounds(el, caretPos);
  if (!bounds) {
    return;
  }

  const visibleTop = el.scrollTop;
  const visibleBottom = el.scrollTop + el.clientHeight;
  if (bounds.top >= visibleTop && bounds.bottom <= visibleBottom) {
    return;
  }

  const maxScrollTop = Math.max(0, el.scrollHeight - el.clientHeight);
  const caretCenter = (bounds.top + bounds.bottom) / 2;
  const targetScrollTop = Math.round(caretCenter - el.clientHeight / 2);
  el.scrollTop = Math.max(0, Math.min(maxScrollTop, targetScrollTop));
};

// Vue 重写受控 textarea.value 时，浏览器会将原生光标重置至文本末尾；
// 若先 focus() 再 setSelectionRange()，Chromium 会立即将滚动条拉到最底。
// 这里改为先恢复选区、再以 preventScroll 聚焦，回写原滚动偏移，并仅在光标越界时将其滚入可见区。
const restoreSelection = (
  selectionStart: number,
  selectionEnd: number,
  scrollPosition: IScrollPosition | null,
) => {
  nextTick(() => {
    const el = textareaRef.value;
    if (!el) {
      return;
    }
    el.setSelectionRange(selectionStart, selectionEnd);
    el.focus({ preventScroll: true });
    if (scrollPosition) {
      el.scrollTop = scrollPosition.scrollTop;
      el.scrollLeft = scrollPosition.scrollLeft;
    }
    ensureCaretInView(el, selectionStart);
  });
};

watch(
  () => subfield,
  (nextSubfield) => {
    isSubfieldMode.value = nextSubfield;
    if (nextSubfield) {
      isPreviewOnly.value = false;
    }
  },
);

// 所有内部编辑（键入、工具栏、撤销/重做）都会先同步更新历史栈顶再触发 model 更新，
// 因此此处只需比较 nextVal 与栈顶即可精准区分外部内容替换（切换文档、回填表单）并重置历史
watch(content, (nextVal) => {
  if (nextVal !== history.current().value) {
    history.reset(nextVal);
    historyVersion.value += 1;
  }
});

const applySelectionResult = (
  result: ITextSelectionResult,
  scrollPosition: IScrollPosition | null,
) => {
  if (result.value !== content.value) {
    pushHistory(result);
    content.value = result.value;
  }
  restoreSelection(result.selectionStart, result.selectionEnd, scrollPosition);
};

const handleCompositionStart = () => {
  isComposing = true;
};

const handleInput = (event: Event) => {
  const target = event.target;
  if (!(target instanceof HTMLTextAreaElement)) {
    return;
  }
  if (isComposing || (event instanceof InputEvent && event.isComposing)) {
    return;
  }
  const nextValue = target.value;
  const selectionStart = target.selectionStart ?? nextValue.length;
  const selectionEnd = target.selectionEnd ?? nextValue.length;
  const inputType = event instanceof InputEvent ? event.inputType : '';
  const canCoalesce = inputType === 'insertText' || inputType === 'deleteContentBackward';

  // 从 DOM 读取最新值先写入历史栈再同步受控 v-model，避免父组件异步回传时读到旧值触发误重置
  pushHistory(
    {
      value: nextValue,
      selectionStart,
      selectionEnd,
    },
    { coalesce: canCoalesce },
  );
  content.value = nextValue;
};

const handleCompositionEnd = (event: CompositionEvent) => {
  isComposing = false;
  handleInput(event);
};

const handleFormatAction = (action: MarkdownFormatAction) => {
  const scrollPosition = captureScrollPosition();
  if (!showEditPane.value) {
    isPreviewOnly.value = false;
  }
  const el = textareaRef.value;
  const start = el?.selectionStart ?? content.value.length;
  const end = el?.selectionEnd ?? content.value.length;
  const result = applyToolbarAction(content.value, start, end, action, actionLabels.value);
  applySelectionResult(result, scrollPosition);
};

const handleUndo = () => {
  if (!canUndo.value) {
    return;
  }
  const prev = history.undo();
  if (prev === null) {
    return;
  }
  const scrollPosition = captureScrollPosition();
  content.value = prev.value;
  historyVersion.value += 1;
  restoreSelection(prev.selectionStart, prev.selectionEnd, scrollPosition);
};

const handleRedo = () => {
  if (!canRedo.value) {
    return;
  }
  const next = history.redo();
  if (next === null) {
    return;
  }
  const scrollPosition = captureScrollPosition();
  content.value = next.value;
  historyVersion.value += 1;
  restoreSelection(next.selectionStart, next.selectionEnd, scrollPosition);
};

const handlePreviewClick = (event: MouseEvent) => {
  const target = event.target;
  if (!(target instanceof Element)) {
    return;
  }
  const anchor = target.closest('a');
  if (!anchor) {
    return;
  }
  const href = (anchor.getAttribute('href') ?? '').trim();
  if (!href) {
    event.preventDefault();
    return;
  }
  // 页内锚点交由浏览器默认定位；其余有效导航链接（含相对路径、协议相对及原始 HTML <a>）统一新窗口打开保护编辑态
  if (href.startsWith('#')) {
    return;
  }
  event.preventDefault();
  openExternalLink(href);
};

const togglePreviewOnly = () => {
  if (isSubfieldMode.value) {
    isSubfieldMode.value = false;
    isPreviewOnly.value = true;
    return;
  }
  isPreviewOnly.value = !isPreviewOnly.value;
};

const toggleSubfield = () => {
  isSubfieldMode.value = !isSubfieldMode.value;
  if (isSubfieldMode.value) {
    isPreviewOnly.value = false;
  }
};

const enterReadModel = () => {
  isReadModel.value = true;
};

const exitReadModel = () => {
  isReadModel.value = false;
};

const setFullscreen = (next: boolean) => {
  if (isFullscreen.value === next) {
    return;
  }
  isFullscreen.value = next;
  emit('full-screen', next);
};

const toggleFullscreen = () => {
  setFullscreen(!isFullscreen.value);
};

const exitFullscreen = () => {
  isReadModel.value = false;
  setFullscreen(false);
};

const focus = () => {
  textareaRef.value?.focus();
};

const handleEditorKeydown = (event: KeyboardEvent) => {
  const el = textareaRef.value;
  if (!el) {
    return;
  }

  if (event.key === 'Tab') {
    event.preventDefault();
    const scrollPosition = captureScrollPosition();
    const result = applyTabIndent(content.value, el.selectionStart, el.selectionEnd, tabSize, event.shiftKey);
    applySelectionResult(result, scrollPosition);
    return;
  }

  const hasModifier = event.ctrlKey || event.metaKey;
  if (!hasModifier) {
    return;
  }

  const lowerKey = event.key.toLowerCase();
  if (lowerKey === 'z' && !event.shiftKey) {
    event.preventDefault();
    handleUndo();
  }
  else if ((lowerKey === 'z' && event.shiftKey) || lowerKey === 'y') {
    event.preventDefault();
    handleRedo();
  }
  else if (lowerKey === 'b' && mergedToolbars.value.bold) {
    event.preventDefault();
    handleFormatAction('bold');
  }
  else if (lowerKey === 'i' && mergedToolbars.value.italic) {
    event.preventDefault();
    handleFormatAction('italic');
  }
};

// 浏览器不支持原生 focusgroup 时，由 roving tabindex 回退维持工具栏单 Tab 停靠与方向键导航
const getToolbarButtons = (): HTMLButtonElement[] => (
  toolbarRef.value ? Array.from(toolbarRef.value.querySelectorAll<HTMLButtonElement>('button.ag-md-btn')) : []
);

const syncToolbarTabIndex = (activeBtn?: HTMLButtonElement | null) => {
  if (supportsFocusGroup) {
    return;
  }
  const buttons = getToolbarButtons();
  if (!buttons.length) {
    return;
  }
  const target = activeBtn && buttons.includes(activeBtn) ? activeBtn : buttons[0];
  buttons.forEach((btn) => {
    btn.tabIndex = btn === target ? 0 : -1;
  });
};

const handleToolbarFocusIn = (event: FocusEvent) => {
  if (supportsFocusGroup) {
    return;
  }
  const target = event.target;
  if (target instanceof HTMLButtonElement && target.classList.contains('ag-md-btn')) {
    syncToolbarTabIndex(target);
  }
};

const handleToolbarKeydown = (event: KeyboardEvent) => {
  if (supportsFocusGroup) {
    return;
  }
  const buttons = getToolbarButtons();
  if (!buttons.length) {
    return;
  }
  const currentIndex = buttons.findIndex(btn => btn === document.activeElement);
  if (currentIndex === -1) {
    return;
  }

  const isRtl = toolbarRef.value ? getComputedStyle(toolbarRef.value).direction === 'rtl' : false;
  let nextIndex = -1;

  if (event.key === 'ArrowRight') {
    nextIndex = (currentIndex + (isRtl ? -1 : 1) + buttons.length) % buttons.length;
  }
  else if (event.key === 'ArrowLeft') {
    nextIndex = (currentIndex + (isRtl ? 1 : -1) + buttons.length) % buttons.length;
  }
  else if (event.key === 'Home') {
    nextIndex = 0;
  }
  else if (event.key === 'End') {
    nextIndex = buttons.length - 1;
  }

  if (nextIndex !== -1) {
    event.preventDefault();
    const target = buttons[nextIndex];
    syncToolbarTabIndex(target);
    target.focus();
  }
};

// 退出沉浸阅读或工具栏按钮集合变化重建 DOM 时，重新同步 roving tabindex
watch([isReadModel, () => toolbarsFlag, visibleToolbarGroups], () => {
  nextTick(() => {
    syncToolbarTabIndex();
  });
});

// 判断页面是否存在覆盖于编辑器之上的可见弹窗/确认框，避免按 Esc 关闭弹窗时误退编辑器全屏
const hasBlockingOverlay = (): boolean => {
  if (typeof document === 'undefined') {
    return false;
  }
  const overlays = document.body.querySelectorAll<HTMLElement>(
    '.bk-infobox, .bk-dialog-wrapper, [role="dialog"][aria-modal="true"]',
  );
  return Array.from(overlays).some((el) => {
    if (editorRootRef.value?.contains(el)) {
      return false;
    }
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') {
      return false;
    }
    // position: fixed 元素的 offsetParent 恒为 null，改用渲染尺寸判定浮层是否可见
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  });
};

const handleDocumentKeydown = (event: KeyboardEvent) => {
  if (event.key !== 'Escape' || event.defaultPrevented) {
    return;
  }
  if (!isReadModel.value && !isFullscreen.value) {
    return;
  }
  if (hasBlockingOverlay()) {
    return;
  }
  if (isReadModel.value) {
    exitReadModel();
    return;
  }
  if (isFullscreen.value) {
    setFullscreen(false);
  }
};

onMounted(() => {
  syncToolbarTabIndex();
  if (typeof document !== 'undefined') {
    document.addEventListener('keydown', handleDocumentKeydown);
  }
});

onBeforeUnmount(() => {
  if (typeof document !== 'undefined') {
    document.removeEventListener('keydown', handleDocumentKeydown);
  }
});

defineExpose<IMarkdownEditorExpose>({
  isFullscreen: readonly(isFullscreen),
  exitFullscreen,
  focus,
});
</script>

<style lang="scss" scoped>
.ag-md-editor {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 360px;
  overflow: hidden;
  background-color: var(--ag-bg-surface);
  border: 1px solid var(--ag-border-color);
  border-radius: var(--ag-radius-sm);

  &.is-fullscreen {
    position: fixed;
    inset: 0;
    z-index: 2500;
    width: 100vw;
    height: 100vh;
    border: none;
    border-radius: 0;
  }

  &.is-theme-dark {
    .ag-md-edit-pane {
      background-color: var(--ag-bg-dark);
    }

    .ag-md-textarea {
      color: var(--ag-text-inverse);
      caret-color: var(--ag-text-inverse);

      &::placeholder {
        color: var(--ag-text-muted);
      }
    }
  }

  &.is-theme-light {
    .ag-md-edit-pane {
      background-color: var(--ag-bg-surface);
    }

    .ag-md-textarea {
      color: var(--ag-text-secondary);
    }
  }
}

.ag-md-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
  justify-content: space-between;
  min-height: 40px;
  padding: 6px 10px;
  background-color: var(--ag-bg-surface);
  border-bottom: 1px solid var(--ag-border-color);
}

.ag-md-toolbar-left,
.ag-md-toolbar-right,
.ag-md-group {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  align-items: center;
}

.ag-md-divider {
  display: inline-block;
  width: 0;
  height: 16px;
  margin: 0 4px;
  border-left: 1px solid var(--ag-border-color);
}

.ag-md-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-inline-size: 28px;
  min-block-size: 28px;
  padding: 4px;
  color: var(--ag-text-regular);
  cursor: pointer;
  background-color: transparent;
  border: 1px solid transparent;
  border-radius: var(--ag-radius-sm);

  @media (prefers-reduced-motion: no-preference) {
    transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;
  }

  @media (hover: hover) {
    &:hover:not([aria-disabled='true']) {
      color: var(--ag-color-primary);
      background-color: var(--ag-bg-hover);
    }
  }

  &:focus-visible {
    outline: 2px solid var(--ag-color-primary);
    outline-offset: 1px;
  }

  &[aria-pressed='true'] {
    color: var(--ag-color-primary);
    background-color: var(--ag-color-primary-light);
    border-color: var(--ag-color-primary);
  }

  &[aria-disabled='true'] {
    color: var(--ag-text-disabled);
    cursor: not-allowed;
  }

  @media (forced-colors: active) {
    color: ButtonText;

    &[aria-pressed='true'] {
      color: HighlightText;
      background-color: Highlight;
      border-color: Highlight;
    }
  }
}

.ag-md-icon {
  width: 15px;
  height: 15px;
  pointer-events: none;
}

.ag-md-readmodel-bar {
  display: flex;
  justify-content: flex-end;
  padding: 8px 16px;
  background-color: var(--ag-bg-subtle);
  border-bottom: 1px solid var(--ag-border-color);
}

.ag-md-readmodel-exit {
  padding: 4px 12px;
  font-size: var(--ag-font-size-xs);
  color: var(--ag-text-regular);
  cursor: pointer;
  background-color: var(--ag-bg-surface);
  border: 1px solid var(--ag-border-color);
  border-radius: var(--ag-radius-sm);

  &:focus-visible {
    outline: 2px solid var(--ag-color-primary);
    outline-offset: 1px;
  }

  @media (hover: hover) {
    &:hover {
      color: var(--ag-color-primary);
      border-color: var(--ag-color-primary);
    }
  }
}

.ag-md-body {
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;

  &.is-split {
    .ag-md-pane {
      width: 50%;
    }

    .ag-md-preview-pane {
      border-left: 1px solid var(--ag-border-color);
    }
  }
}

.ag-md-pane {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: auto;
}

.ag-md-textarea {
  flex: 1;
  width: 100%;
  min-height: 300px;
  padding: 16px;
  font-family: Menlo, Monaco, Consolas, 'Courier New', monospace;
  line-height: 1.6;
  resize: none;
  outline: none;
  background-color: transparent;
  border: none;
}

.ag-md-preview-pane {
  padding: 16px 20px;
  background-color: var(--ag-bg-subtle);
}

.ag-md-preview-content {
  width: 100%;
  overflow-wrap: break-word;
}

.ag-md-preview-empty {
  font-size: var(--ag-font-size-base);
  color: var(--ag-text-muted);
}

.is-readmodel {
  .ag-md-preview-pane {
    padding: 24px 48px;
    background-color: var(--ag-bg-surface);
  }
}
</style>
