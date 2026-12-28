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

import { HighlightStyle, syntaxHighlighting } from '@codemirror/language';
import type { Extension } from '@codemirror/state';
import { EditorView } from '@codemirror/view';
import { tags } from '@lezer/highlight';
import type { CodeEditorTheme } from './types';

interface IThemePalette {
  dark: boolean
  background: string
  gutterBackground: string
  gutterColor: string
  activeLineBackground: string
  activeGutterBackground: string
  activeGutterColor: string
  foreground: string
  caret: string
  selection: string
  selectionMatch: string
  searchMatch: string
  searchMatchSelected: string
  panelBackground: string
  panelBorder: string
  inputBackground: string
  inputBorder: string
  buttonBackground: string
  buttonHoverBackground: string
  scrollbarTrack: string
  scrollbarThumb: string
  scrollbarThumbHover: string
  errorLineBackground: string
  tooltipBackground: string
  tooltipBorder: string
  indentGuideColor: string
  indentGuideActiveColor: string
  searchShadow: string
  searchOptionActiveBg: string
  searchOptionActiveColor: string
  searchErrorColor: string
}

// 行级背景（当前行、错误行）须保持较低不透明度：CodeMirror 的选区绘制在文字层下方，不透明背景会盖住行内选区
const DARK_PALETTE: IThemePalette = {
  dark: true,
  background: '#1e1e1e',
  gutterBackground: '#1e1e1e',
  gutterColor: '#858585',
  activeLineBackground: 'rgb(255 255 255 / 4.5%)',
  activeGutterBackground: 'rgb(255 255 255 / 4.5%)',
  activeGutterColor: '#c6c6c6',
  foreground: '#d4d4d4',
  caret: '#aeafad',
  selection: '#264f78',
  selectionMatch: '#3a3d41',
  searchMatch: '#515c6a',
  searchMatchSelected: '#ea5c0055',
  panelBackground: '#252526',
  panelBorder: '#454545',
  inputBackground: '#3c3c3c',
  inputBorder: '#555555',
  buttonBackground: '#3c3c3c',
  buttonHoverBackground: '#4c4c4c',
  scrollbarTrack: '#1e1e1e',
  scrollbarThumb: '#4f4f4f',
  scrollbarThumbHover: '#5e5e5e',
  errorLineBackground: 'rgb(179 71 71 / 14%)',
  tooltipBackground: '#252526',
  tooltipBorder: '#454545',
  indentGuideColor: '#3c3c3c',
  indentGuideActiveColor: '#6e6e6e',
  searchShadow: '0 4px 14px rgb(0 0 0 / 45%)',
  searchOptionActiveBg: 'rgb(58 132 255 / 24%)',
  searchOptionActiveColor: '#ffffff',
  searchErrorColor: '#f48771',
};

const IMPORT_DARK_PALETTE: IThemePalette = {
  ...DARK_PALETTE,
  background: '#1a1a1a',
  gutterBackground: '#1a1a1a',
  scrollbarTrack: '#1a1a1a',
};

const LIGHT_PALETTE: IThemePalette = {
  dark: false,
  background: '#ffffff',
  gutterBackground: '#ffffff',
  gutterColor: '#8c92a4',
  activeLineBackground: 'rgb(0 0 0 / 3%)',
  activeGutterBackground: 'rgb(0 0 0 / 3%)',
  activeGutterColor: '#313238',
  foreground: '#313238',
  caret: '#313238',
  selection: '#add6ff',
  selectionMatch: '#e5ebf1',
  searchMatch: '#ffe8a3',
  searchMatchSelected: '#ffbe66',
  panelBackground: '#f5f7fa',
  panelBorder: '#dcdee5',
  inputBackground: '#ffffff',
  inputBorder: '#c4c6cc',
  buttonBackground: '#ffffff',
  buttonHoverBackground: '#eaebf0',
  scrollbarTrack: '#f5f7fa',
  scrollbarThumb: '#c4c6cc',
  scrollbarThumbHover: '#979ba5',
  errorLineBackground: 'rgb(234 54 54 / 12%)',
  tooltipBackground: '#ffffff',
  tooltipBorder: '#dcdee5',
  indentGuideColor: '#e4e6ec',
  indentGuideActiveColor: '#b8bcc8',
  searchShadow: '0 4px 12px rgb(0 0 0 / 12%)',
  searchOptionActiveBg: 'rgb(58 132 255 / 14%)',
  searchOptionActiveColor: '#3a84ff',
  searchErrorColor: '#ea3636',
};

const LIGHT_MUTED_PALETTE: IThemePalette = {
  ...LIGHT_PALETTE,
  background: 'var(--ag-bg-page)',
  gutterBackground: 'var(--ag-bg-page)',
  gutterColor: 'var(--ag-text-muted)',
  activeGutterColor: 'var(--ag-text-muted)',
  activeGutterBackground: 'var(--ag-bg-page)',
};

// 深色语法高亮（对标 VS Code Dark+ 配色）
const darkHighlightStyle = HighlightStyle.define([
  {
    tag: [tags.propertyName, tags.attributeName],
    color: '#9cdcfe',
  },
  {
    tag: [tags.string, tags.special(tags.string)],
    color: '#ce9178',
  },
  {
    tag: [tags.number, tags.integer, tags.float],
    color: '#b5cea8',
  },
  {
    tag: [tags.bool, tags.null, tags.keyword, tags.atom],
    color: '#569cd6',
  },
  {
    tag: [tags.comment, tags.lineComment, tags.blockComment],
    color: '#6a9955',
  },
  {
    tag: [tags.punctuation, tags.separator, tags.bracket, tags.operator],
    color: '#d4d4d4',
  },
  {
    tag: [tags.meta, tags.tagName, tags.labelName],
    color: '#4ec9b0',
  },
  {
    tag: tags.invalid,
    color: '#f44747',
  },
]);

// 浅色语法高亮（对标 Visual Studio Light 配色）
const lightHighlightStyle = HighlightStyle.define([
  {
    tag: [tags.propertyName, tags.attributeName],
    color: '#0451a5',
  },
  {
    tag: [tags.string, tags.special(tags.string)],
    color: '#a31515',
  },
  {
    tag: [tags.number, tags.integer, tags.float],
    color: '#098658',
  },
  {
    tag: [tags.bool, tags.null, tags.keyword, tags.atom],
    color: '#0000ff',
  },
  {
    tag: [tags.comment, tags.lineComment, tags.blockComment],
    color: '#008000',
  },
  {
    tag: [tags.punctuation, tags.separator, tags.bracket, tags.operator],
    color: '#313238',
  },
  {
    tag: [tags.meta, tags.tagName, tags.labelName],
    color: '#267f99',
  },
  {
    tag: tags.invalid,
    color: '#ea3636',
  },
]);

const resolvePalette = (themeName?: CodeEditorTheme): IThemePalette => {
  const normalized = (themeName ?? 'vs-dark').trim().toLowerCase();
  if (normalized === 'import-theme') {
    return IMPORT_DARK_PALETTE;
  }
  if (normalized === 'light-muted') {
    return LIGHT_MUTED_PALETTE;
  }
  if (normalized === 'visual studio' || normalized === 'vs' || normalized === 'light') {
    return LIGHT_PALETTE;
  }
  return DARK_PALETTE;
};

const themeExtensionCache = new WeakMap<IThemePalette, Extension>();

/** 根据主题名返回按调色板对象去重缓存后的 CodeMirror 6 视觉与语法高亮扩展 */
export const createEditorTheme = (themeName?: CodeEditorTheme): Extension => {
  const palette = resolvePalette(themeName);
  const cached = themeExtensionCache.get(palette);
  if (cached) {
    return cached;
  }

  const viewTheme = EditorView.theme({
    '&': {
      'position': 'relative',
      'height': '100%',
      'color': palette.foreground,
      'backgroundColor': palette.background,
      'fontFamily': 'var(--ag-font-family-mono)',
      '--cm-indent-guide-color': palette.indentGuideColor,
      '--cm-indent-guide-active-color': palette.indentGuideActiveColor,
    },
    '&.cm-focused': {
      outline: 'none',
    },
    '.cm-scroller': {
      overflow: 'auto',
      fontFamily: 'inherit',
      lineHeight: 'inherit',
    },
    '.cm-scroller::-webkit-scrollbar': {
      width: '12px',
      height: '12px',
    },
    '.cm-scroller::-webkit-scrollbar-track': {
      backgroundColor: palette.scrollbarTrack,
    },
    '.cm-scroller::-webkit-scrollbar-thumb': {
      backgroundColor: palette.scrollbarThumb,
    },
    '.cm-scroller::-webkit-scrollbar-thumb:hover': {
      backgroundColor: palette.scrollbarThumbHover,
    },
    '.cm-content': {
      caretColor: palette.caret,
      padding: '4px 0',
    },
    '.cm-cursor, .cm-dropCursor': {
      borderLeftColor: palette.caret,
    },
    '&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground, .cm-content ::selection': {
      backgroundColor: palette.selection,
    },
    '.cm-selectionMatch': {
      backgroundColor: palette.selectionMatch,
    },
    '.cm-searchMatch': {
      backgroundColor: palette.searchMatch,
    },
    '.cm-searchMatch.cm-searchMatch-selected': {
      backgroundColor: palette.searchMatchSelected,
    },
    '.cm-activeLine': {
      backgroundColor: palette.activeLineBackground,
    },
    '.cm-gutters': {
      backgroundColor: palette.gutterBackground,
      color: palette.gutterColor,
      borderRight: 'none',
      userSelect: 'none',
    },
    '.cm-lineNumbers .cm-gutterElement': {
      minWidth: '40px',
      padding: '0 8px 0 12px',
      textAlign: 'right',
    },
    '.cm-foldGutter .cm-gutterElement': {
      padding: '0 4px',
      cursor: 'pointer',
    },
    '.cm-activeLineGutter': {
      backgroundColor: palette.activeGutterBackground,
      color: palette.activeGutterColor,
    },
    '.cm-ag-error-gutter': {
      width: '18px',
    },
    '.cm-ag-error-gutter .cm-gutterElement': {
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '0 0 0 4px',
    },
    '.cm-ag-error-icon': {
      color: '#b34747',
      fontSize: '14px',
      lineHeight: '1',
    },
    '.cm-line.line-highlight-error': {
      backgroundColor: palette.errorLineBackground,
    },
    '.cm-panels': {
      backgroundColor: palette.panelBackground,
      color: palette.foreground,
      borderBottom: `1px solid ${palette.panelBorder}`,
    },
    '.cm-panels.cm-panels-top': {
      position: 'absolute',
      top: '0',
      right: '16px',
      left: 'auto',
      zIndex: 20,
      maxWidth: 'calc(100% - 24px)',
      backgroundColor: palette.panelBackground,
      color: palette.foreground,
      border: `1px solid ${palette.panelBorder}`,
      borderTop: 'none',
      borderRadius: '0 0 4px 4px',
      boxShadow: palette.searchShadow,
    },
    '.cm-panel.cm-search.cm-ag-search': {
      display: 'flex',
      alignItems: 'stretch',
      gap: '4px',
      padding: '6px 8px',
      fontSize: '12px',
      fontFamily: 'var(--ag-font-family-sans, -apple-system, BlinkMacSystemFont, sans-serif)',
      lineHeight: '20px',
    },
    '.cm-panel.cm-search.cm-ag-search input, .cm-panel.cm-search.cm-ag-search button': {
      margin: '0',
    },
    '.cm-panel.cm-search.cm-ag-search [name="close"]': {
      position: 'static',
      top: 'auto',
      right: 'auto',
      backgroundColor: 'transparent',
      margin: '0',
    },
    '.cm-panel.cm-search.cm-ag-search .cm-ag-search-icon-btn:hover:not(:disabled)': {
      backgroundColor: palette.buttonHoverBackground,
    },
    '.cm-ag-search-toggle-replace': {
      display: 'inline-flex',
      alignItems: 'center',
      justifyContent: 'center',
      flexShrink: 0,
      width: '18px',
      padding: '0',
      color: palette.gutterColor,
      backgroundColor: 'transparent',
      border: 'none',
      borderRadius: '3px',
      cursor: 'pointer',
    },
    '.cm-ag-search-toggle-replace[hidden]': {
      display: 'none',
    },
    '.cm-ag-search-toggle-replace:hover': {
      color: palette.foreground,
      backgroundColor: palette.buttonHoverBackground,
    },
    '.cm-ag-search-toggle-replace svg': {
      transition: 'transform 0.15s ease',
    },
    '.cm-ag-search.is-replace-open .cm-ag-search-toggle-replace svg': {
      transform: 'rotate(90deg)',
    },
    '.cm-ag-search-body': {
      display: 'flex',
      flexDirection: 'column',
      gap: '6px',
      minWidth: '0',
    },
    '.cm-ag-search-row': {
      display: 'flex',
      alignItems: 'center',
      gap: '4px',
      minWidth: '0',
    },
    '.cm-ag-search-row[hidden]': {
      display: 'none',
    },
    '.cm-ag-search-input-box': {
      display: 'flex',
      alignItems: 'center',
      gap: '2px',
      width: '228px',
      minWidth: '140px',
      maxWidth: '100%',
      height: '26px',
      padding: '0 3px 0 7px',
      backgroundColor: palette.inputBackground,
      border: `1px solid ${palette.inputBorder}`,
      borderRadius: '2px',
      boxSizing: 'border-box',
      transition: 'border-color 0.15s ease',
    },
    '.cm-ag-search-input-box:focus-within': {
      borderColor: '#3a84ff',
    },
    '.cm-ag-search-input-box.is-invalid, .cm-ag-search-input-box.is-invalid:focus-within': {
      borderColor: palette.searchErrorColor,
    },
    '.cm-ag-search-input': {
      flex: '1 1 auto',
      minWidth: '0',
      height: '100%',
      padding: '0',
      color: palette.foreground,
      backgroundColor: 'transparent',
      border: 'none',
      fontSize: '12px',
      lineHeight: '24px',
      outline: 'none',
    },
    '.cm-ag-search-input::placeholder': {
      color: palette.gutterColor,
    },
    '.cm-ag-search-opts': {
      display: 'inline-flex',
      alignItems: 'center',
      gap: '2px',
      flexShrink: 0,
    },
    '.cm-ag-search-opt': {
      display: 'inline-flex',
      alignItems: 'center',
      justifyContent: 'center',
      width: '20px',
      height: '20px',
      padding: '0',
      color: palette.gutterColor,
      backgroundColor: 'transparent',
      border: '1px solid transparent',
      borderRadius: '2px',
      fontSize: '11px',
      fontWeight: '600',
      lineHeight: '1',
      cursor: 'pointer',
    },
    '.cm-ag-search-opt:hover': {
      color: palette.foreground,
      backgroundColor: palette.buttonHoverBackground,
    },
    '.cm-ag-search-opt.is-active': {
      color: palette.searchOptionActiveColor,
      backgroundColor: palette.searchOptionActiveBg,
      borderColor: '#3a84ff',
    },
    '.cm-ag-search-count': {
      minWidth: '52px',
      padding: '0 4px',
      color: palette.gutterColor,
      fontSize: '11px',
      fontVariantNumeric: 'tabular-nums',
      textAlign: 'right',
      whiteSpace: 'nowrap',
      userSelect: 'none',
    },
    '.cm-ag-search-count.is-empty, .cm-ag-search-count.is-error': {
      color: palette.searchErrorColor,
    },
    '.cm-ag-search-actions': {
      display: 'inline-flex',
      alignItems: 'center',
      gap: '2px',
      flexShrink: 0,
    },
    '.cm-ag-search-icon-btn': {
      display: 'inline-flex',
      alignItems: 'center',
      justifyContent: 'center',
      width: '24px',
      height: '24px',
      padding: '0',
      color: palette.foreground,
      backgroundColor: 'transparent',
      border: 'none',
      borderRadius: '3px',
      cursor: 'pointer',
    },
    '.cm-ag-search-icon-btn:hover:not(:disabled)': {
      backgroundColor: palette.buttonHoverBackground,
    },
    '.cm-ag-search-icon-btn:disabled': {
      opacity: 0.35,
      cursor: 'not-allowed',
    },
    '.cm-dialog': {
      display: 'flex',
      alignItems: 'center',
      gap: '6px',
      padding: '6px 10px',
      fontSize: '12px',
    },
    '.cm-dialog input': {
      height: '24px',
      padding: '0 6px',
      color: palette.foreground,
      backgroundColor: palette.inputBackground,
      border: `1px solid ${palette.inputBorder}`,
      borderRadius: '2px',
      fontSize: '12px',
      outline: 'none',
    },
    '.cm-dialog button': {
      height: '24px',
      padding: '0 8px',
      color: palette.foreground,
      backgroundColor: palette.buttonBackground,
      border: `1px solid ${palette.inputBorder}`,
      borderRadius: '2px',
      fontSize: '12px',
      cursor: 'pointer',
    },
    '.cm-tooltip': {
      backgroundColor: palette.tooltipBackground,
      border: `1px solid ${palette.tooltipBorder}`,
      color: palette.foreground,
      borderRadius: '2px',
    },
    '.cm-tooltip.cm-tooltip-lint': {
      maxWidth: '480px',
      fontSize: '12px',
    },
    '.cm-diagnostic': {
      padding: '4px 8px',
      lineHeight: '1.5',
    },
    '.cm-diagnostic-error': {
      borderLeft: '3px solid #ea3636',
    },
  }, { dark: palette.dark });

  const extension: Extension = [
    viewTheme,
    syntaxHighlighting(palette.dark ? darkHighlightStyle : lightHighlightStyle),
  ];
  themeExtensionCache.set(palette, extension);
  return extension;
};

const fontThemeCache = new Map<string, Extension>();

/** 返回字号与行高扩展，按档位缓存以避免每次挂载编辑器都重复注入样式 */
export const createFontTheme = (fontSize: number, lineHeight: number): Extension => {
  const cacheKey = `${fontSize}/${lineHeight}`;
  const cached = fontThemeCache.get(cacheKey);
  if (cached) {
    return cached;
  }

  const extension = EditorView.theme({
    '&': {
      fontSize: `${fontSize}px`,
      lineHeight: `${lineHeight}px`,
    },
    '.cm-line': {
      lineHeight: `${lineHeight}px`,
    },
  });
  fontThemeCache.set(cacheKey, extension);
  return extension;
};
