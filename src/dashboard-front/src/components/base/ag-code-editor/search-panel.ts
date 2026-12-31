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

import {
  SearchQuery,
  closeSearchPanel,
  findNext,
  findPrevious,
  getSearchQuery,
  openSearchPanel,
  replaceAll,
  replaceNext,
  setSearchQuery,
} from '@codemirror/search';
import { EditorState, StateEffect } from '@codemirror/state';
import { type EditorView, type Panel, type ViewUpdate, runScopeHandlers } from '@codemirror/view';

const SVG_NS = 'http://www.w3.org/2000/svg';
// 单次统计上限：超出 999 条截断为 999+，防止超大文档输入单字符时长时间遍历
export const MAX_MATCH_COUNT = 999;
// 连续输入查询词或编辑文档时的统计防抖间隔，减少大文档高频按键的全量扫描次数
const RESCAN_DELAY_MS = 80;

export const toggleReplacePanelEffect = StateEffect.define<boolean>();

export interface ISearchMatchRange {
  from: number
  to: number
}

export interface ISearchMatchScanCache {
  matches: ISearchMatchRange[]
  truncated: boolean
  invalid: boolean
}

export interface ISearchMatchStats {
  /** 1-based 当前选中命中序号，未落在前 maxCount 个命中项上时为 0 */
  active: number
  /** 当前选区是否落在截断上限之后的真实命中项上（用于展示 999+ / 999+） */
  activeBeyondCap: boolean
  /** 统计到的总命中数（超过 maxCount 时为 maxCount） */
  total: number
  /** 是否因命中数超过上限被截断（用于展示 999+） */
  truncated: boolean
  /** 查询语法是否非法（例如正则表达式语法错误） */
  invalid: boolean
}

/** 扫描文档前 maxCount 条匹配区间并缓存，供选区移动时 O(log N) 复用 */
export const scanQueryMatches = (
  state: EditorState,
  query: SearchQuery,
  maxCount = MAX_MATCH_COUNT,
): ISearchMatchScanCache => {
  if (!query.search) {
    return {
      matches: [],
      truncated: false,
      invalid: false,
    };
  }
  if (!query.valid) {
    return {
      matches: [],
      truncated: false,
      invalid: true,
    };
  }

  const cursor = query.getCursor(state);
  const matches: ISearchMatchRange[] = [];
  let truncated = false;

  for (let step = cursor.next(); !step.done; step = cursor.next()) {
    if (matches.length >= maxCount) {
      truncated = true;
      break;
    }
    matches.push({
      from: step.value.from,
      to: step.value.to,
    });
  }

  return {
    matches,
    truncated,
    invalid: false,
  };
};

// 二分查找当前选区是否在已缓存的有序命中区间内，返回 1-based 序号（未命中返回 0）
const findActiveMatchIndex = (
  matches: readonly ISearchMatchRange[],
  selFrom: number,
  selTo: number,
): number => {
  let low = 0;
  let high = matches.length - 1;
  while (low <= high) {
    const mid = (low + high) >> 1;
    const item = matches[mid];
    if (item.from === selFrom && item.to === selTo) {
      return mid + 1;
    }
    if (item.from < selFrom || (item.from === selFrom && item.to < selTo)) {
      low = mid + 1;
    }
    else {
      high = mid - 1;
    }
  }
  return 0;
};

// O(1) 检测当前选区是否精准对应一次查询命中（用于截断上限之后判断 999+ / 999+）
const isSelectionExactMatch = (
  state: EditorState,
  query: SearchQuery,
  selFrom: number,
  selTo: number,
): boolean => {
  if (!query.valid || (!query.regexp && selFrom === selTo)) {
    return false;
  }
  const step = query.getCursor(state, selFrom, selTo).next();
  return !step.done && step.value.from === selFrom && step.value.to === selTo;
};

/** 结合已缓存的命中区间与当前选区计算匹配统计，避免光标移动时重复全量扫描文档 */
export const resolveMatchStatsFromCache = (
  state: EditorState,
  query: SearchQuery,
  cache: ISearchMatchScanCache,
): ISearchMatchStats => {
  if (!query.search) {
    return {
      active: 0,
      activeBeyondCap: false,
      total: 0,
      truncated: false,
      invalid: false,
    };
  }
  if (cache.invalid) {
    return {
      active: 0,
      activeBeyondCap: false,
      total: 0,
      truncated: false,
      invalid: true,
    };
  }

  const { from: selFrom, to: selTo } = state.selection.main;
  const active = findActiveMatchIndex(cache.matches, selFrom, selTo);
  const activeBeyondCap = active === 0
    && cache.truncated
    && isSelectionExactMatch(state, query, selFrom, selTo);

  return {
    active,
    activeBeyondCap,
    total: cache.matches.length,
    truncated: cache.truncated,
    invalid: false,
  };
};

/** 计算当前文档的查找命中总数与当前选区对应的 1-based 命中序号 */
export const computeMatchStats = (
  state: EditorState,
  query: SearchQuery,
  maxCount = MAX_MATCH_COUNT,
): ISearchMatchStats => resolveMatchStatsFromCache(
  state,
  query,
  scanQueryMatches(state, query, maxCount),
);

type IconName = 'chevron' | 'prev' | 'next' | 'close' | 'replace' | 'replaceAll' | 'word' | 'regex';

const createSvgIcon = (name: IconName): SVGSVGElement => {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('width', '14');
  svg.setAttribute('height', '14');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('aria-hidden', 'true');

  const addPath = (d: string, attrs: Record<string, string> = {}) => {
    const path = document.createElementNS(SVG_NS, 'path');
    path.setAttribute('d', d);
    path.setAttribute('stroke', 'currentColor');
    path.setAttribute('stroke-width', '1.4');
    path.setAttribute('stroke-linecap', 'round');
    path.setAttribute('stroke-linejoin', 'round');
    Object.entries(attrs).forEach(([k, v]) => path.setAttribute(k, v));
    svg.appendChild(path);
  };

  const addCircle = (cx: string, cy: string, r: string) => {
    const circle = document.createElementNS(SVG_NS, 'circle');
    circle.setAttribute('cx', cx);
    circle.setAttribute('cy', cy);
    circle.setAttribute('r', r);
    circle.setAttribute('fill', 'currentColor');
    svg.appendChild(circle);
  };

  if (name === 'chevron') {
    addPath('M6 4.25L9.75 8L6 11.75');
  }
  else if (name === 'prev') {
    addPath('M8 12.5V3.5');
    addPath('M4.5 7L8 3.5L11.5 7');
  }
  else if (name === 'next') {
    addPath('M8 3.5V12.5');
    addPath('M4.5 9L8 12.5L11.5 9');
  }
  else if (name === 'close') {
    addPath('M4.25 4.25L11.75 11.75');
    addPath('M11.75 4.25L4.25 11.75');
  }
  else if (name === 'replace') {
    addPath('M3 5.5H9.5');
    addPath('M7.5 3.5L9.5 5.5L7.5 7.5');
    addPath('M13 10.5H6.5');
    addPath('M8.5 8.5L6.5 10.5L8.5 12.5');
  }
  else if (name === 'replaceAll') {
    addPath('M2.5 4.5H8.5');
    addPath('M6.8 2.8L8.5 4.5L6.8 6.2');
    addPath('M2.5 8H11');
    addPath('M2.5 11.5H13.5');
    addPath('M11.8 9.8L13.5 11.5L11.8 13.2');
  }
  else if (name === 'word') {
    // 底部边界线搭配上沿双竖杠，直观表示「全词匹配」边界
    addPath('M2.5 11.5V13H13.5V11.5');
    addPath('M4.5 9.5L6.2 4.5L7.9 9.5');
    addPath('M5 8H7.4');
    addPath('M10 4.5V9.5');
    addPath('M10 7.2C10 6.2 10.7 5.7 11.4 5.7C12.2 5.7 12.8 6.4 12.8 7.6C12.8 8.8 12.2 9.5 11.4 9.5C10.7 9.5 10 9 10 8');
  }
  else if (name === 'regex') {
    addCircle('4', '11.5', '1.3');
    addPath('M10.5 4.2V10.8');
    addPath('M7.6 5.9L13.4 9.1');
    addPath('M13.4 5.9L7.6 9.1');
  }

  return svg;
};

/** 快捷键打开查找面板并默认展开替换行（只读模式下仅打开查找面板） */
export const openReplacePanel = (view: EditorView): boolean => {
  openSearchPanel(view);
  if (!view.state.readOnly) {
    view.dispatch({ effects: toggleReplacePanelEffect.of(true) });
  }
  return true;
};

const phrase = (view: EditorView, text: string): string => view.state.phrase(text);

/** 创建 VS Code 风格悬浮查找/替换面板 */
export const createCustomSearchPanel = (view: EditorView): Panel => {
  let query = getSearchQuery(view.state);
  let replaceOpen = false;
  let lastReadOnly = view.state.readOnly;
  let lastPhrasesFacet = view.state.facet(EditorState.phrases);

  const root = document.createElement('div');
  root.className = 'cm-search cm-ag-search';

  // 左侧展开/收起替换行按钮（只读模式隐藏）
  const toggleReplaceBtn = document.createElement('button');
  toggleReplaceBtn.type = 'button';
  toggleReplaceBtn.name = 'toggleReplace';
  toggleReplaceBtn.className = 'cm-ag-search-toggle-replace';
  toggleReplaceBtn.setAttribute('aria-expanded', 'false');
  toggleReplaceBtn.appendChild(createSvgIcon('chevron'));

  const body = document.createElement('div');
  body.className = 'cm-ag-search-body';

  // 第一行：查找输入框（内嵌 Aa / ab / .*） + 匹配计数 + 上/下一个 + 关闭
  const findRow = document.createElement('div');
  findRow.className = 'cm-ag-search-row cm-ag-find-row';

  const findInputBox = document.createElement('div');
  findInputBox.className = 'cm-ag-search-input-box';

  const searchField = document.createElement('input');
  searchField.type = 'text';
  searchField.name = 'search';
  searchField.className = 'cm-ag-search-input';
  searchField.setAttribute('main-field', 'true');
  searchField.setAttribute('autocomplete', 'off');
  searchField.setAttribute('spellcheck', 'false');
  searchField.value = query.search;

  const optionsGroup = document.createElement('div');
  optionsGroup.className = 'cm-ag-search-opts';

  const createOptionButton = (
    name: 'case' | 'word' | 're',
    content: string | SVGSVGElement,
  ): HTMLButtonElement => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.name = name;
    btn.className = 'cm-ag-search-opt';
    btn.setAttribute('aria-pressed', 'false');
    if (typeof content === 'string') {
      btn.textContent = content;
    }
    else {
      btn.appendChild(content);
    }
    return btn;
  };

  const caseBtn = createOptionButton('case', 'Aa');
  const wordBtn = createOptionButton('word', createSvgIcon('word'));
  const regexBtn = createOptionButton('re', createSvgIcon('regex'));
  // Alt（macOS 为 Option）组合键对应的选项按钮
  const optionShortcuts: Record<string, HTMLButtonElement | undefined> = {
    c: caseBtn,
    w: wordBtn,
    r: regexBtn,
  };
  optionsGroup.append(caseBtn, wordBtn, regexBtn);
  findInputBox.append(searchField, optionsGroup);

  const countLabel = document.createElement('span');
  countLabel.className = 'cm-ag-search-count';
  countLabel.setAttribute('aria-live', 'polite');

  const createIconButton = (name: string, icon: IconName): HTMLButtonElement => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.name = name;
    btn.className = 'cm-ag-search-icon-btn';
    btn.appendChild(createSvgIcon(icon));
    return btn;
  };

  const prevBtn = createIconButton('prev', 'prev');
  const nextBtn = createIconButton('next', 'next');
  const closeBtn = createIconButton('close', 'close');

  const findActions = document.createElement('div');
  findActions.className = 'cm-ag-search-actions';
  findActions.append(prevBtn, nextBtn, closeBtn);

  findRow.append(findInputBox, countLabel, findActions);

  // 第二行：替换输入框 + 替换单个 / 全部替换图标按钮（默认折叠）
  const replaceRow = document.createElement('div');
  replaceRow.className = 'cm-ag-search-row cm-ag-replace-row';

  const replaceInputBox = document.createElement('div');
  replaceInputBox.className = 'cm-ag-search-input-box';

  const replaceField = document.createElement('input');
  replaceField.type = 'text';
  replaceField.name = 'replace';
  replaceField.className = 'cm-ag-search-input';
  replaceField.setAttribute('autocomplete', 'off');
  replaceField.setAttribute('spellcheck', 'false');
  replaceField.value = query.replace;
  replaceInputBox.appendChild(replaceField);

  const replaceBtn = createIconButton('replace', 'replace');
  const replaceAllBtn = createIconButton('replaceAll', 'replaceAll');

  const replaceActions = document.createElement('div');
  replaceActions.className = 'cm-ag-search-actions';
  replaceActions.append(replaceBtn, replaceAllBtn);

  replaceRow.append(replaceInputBox, replaceActions);

  body.append(findRow, replaceRow);
  root.append(toggleReplaceBtn, body);

  let caseSensitive = query.caseSensitive;
  let wholeWord = query.wholeWord;
  let regexp = query.regexp;

  const syncOptionButtons = () => {
    caseBtn.classList.toggle('is-active', caseSensitive);
    caseBtn.setAttribute('aria-pressed', String(caseSensitive));
    wordBtn.classList.toggle('is-active', wholeWord);
    wordBtn.setAttribute('aria-pressed', String(wholeWord));
    regexBtn.classList.toggle('is-active', regexp);
    regexBtn.setAttribute('aria-pressed', String(regexp));
  };

  const syncReplaceVisibility = (isReadOnly: boolean) => {
    const canReplace = !isReadOnly;
    if (!canReplace) {
      replaceOpen = false;
    }
    root.classList.toggle('is-readonly', !canReplace);
    root.classList.toggle('is-replace-open', canReplace && replaceOpen);
    toggleReplaceBtn.hidden = !canReplace;
    toggleReplaceBtn.setAttribute('aria-expanded', String(canReplace && replaceOpen));
    replaceRow.hidden = !(canReplace && replaceOpen);
  };

  const syncLabels = () => {
    const findText = phrase(view, 'Find');
    const replaceText = phrase(view, 'Replace');
    const prevText = phrase(view, 'previous');
    const nextText = phrase(view, 'next');
    const closeText = phrase(view, 'close');
    const caseText = phrase(view, 'match case');
    const wordText = phrase(view, 'by word');
    const regexText = phrase(view, 'regexp');
    const replaceOneText = phrase(view, 'replace');
    const replaceAllText = phrase(view, 'replace all');
    const toggleReplaceText = phrase(view, 'Toggle Replace');

    searchField.placeholder = findText;
    searchField.setAttribute('aria-label', findText);
    replaceField.placeholder = replaceText;
    replaceField.setAttribute('aria-label', replaceText);

    toggleReplaceBtn.title = toggleReplaceText;
    toggleReplaceBtn.setAttribute('aria-label', toggleReplaceText);
    caseBtn.title = `${caseText} (Alt+C)`;
    caseBtn.setAttribute('aria-label', caseText);
    wordBtn.title = `${wordText} (Alt+W)`;
    wordBtn.setAttribute('aria-label', wordText);
    regexBtn.title = `${regexText} (Alt+R)`;
    regexBtn.setAttribute('aria-label', regexText);

    prevBtn.title = `${prevText} (Shift+Enter)`;
    prevBtn.setAttribute('aria-label', prevText);
    nextBtn.title = `${nextText} (Enter)`;
    nextBtn.setAttribute('aria-label', nextText);
    closeBtn.title = `${closeText} (Esc)`;
    closeBtn.setAttribute('aria-label', closeText);

    replaceBtn.title = `${replaceOneText} (Enter)`;
    replaceBtn.setAttribute('aria-label', replaceOneText);
    replaceAllBtn.title = `${replaceAllText} (Ctrl+Alt+Enter)`;
    replaceAllBtn.setAttribute('aria-label', replaceAllText);
  };

  let cachedScan: ISearchMatchScanCache = {
    matches: [],
    truncated: false,
    invalid: false,
  };
  let rescanTimer: ReturnType<typeof setTimeout> | null = null;

  const clearRescanTimer = () => {
    if (rescanTimer !== null) {
      clearTimeout(rescanTimer);
      rescanTimer = null;
    }
  };

  const renderMatchStats = (state: EditorState) => {
    const stats = resolveMatchStatsFromCache(state, query, cachedScan);
    findInputBox.classList.toggle('is-invalid', stats.invalid);
    countLabel.classList.remove('is-empty', 'is-error');

    if (!query.search) {
      countLabel.textContent = '';
    }
    else if (stats.invalid) {
      countLabel.textContent = phrase(view, 'Invalid regexp');
      countLabel.classList.add('is-error');
    }
    else if (stats.total === 0) {
      countLabel.textContent = phrase(view, 'No results');
      countLabel.classList.add('is-empty');
    }
    else {
      const totalDisplay = stats.truncated ? `${MAX_MATCH_COUNT}+` : String(stats.total);
      const activeDisplay = stats.activeBeyondCap ? `${MAX_MATCH_COUNT}+` : String(stats.active);
      countLabel.textContent = `${activeDisplay} / ${totalDisplay}`;
    }

    const hasMatches = !stats.invalid && stats.total > 0;
    prevBtn.disabled = !hasMatches;
    nextBtn.disabled = !hasMatches;
    replaceBtn.disabled = !hasMatches;
    replaceAllBtn.disabled = !hasMatches;
  };

  const rescanAndRender = (state: EditorState) => {
    clearRescanTimer();
    cachedScan = scanQueryMatches(state, query);
    renderMatchStats(state);
  };

  const scheduleRescan = () => {
    clearRescanTimer();
    rescanTimer = setTimeout(() => {
      rescanTimer = null;
      rescanAndRender(view.state);
    }, RESCAN_DELAY_MS);
  };

  const commitQuery = () => {
    const nextQuery = new SearchQuery({
      search: searchField.value,
      caseSensitive,
      regexp,
      wholeWord,
      replace: replaceField.value,
    });
    if (!nextQuery.eq(query)) {
      query = nextQuery;
      view.dispatch({ effects: setSearchQuery.of(nextQuery) });
      scheduleRescan();
    }
  };

  const syncFromExternalQuery = (nextQuery: SearchQuery) => {
    query = nextQuery;
    searchField.value = nextQuery.search;
    replaceField.value = nextQuery.replace;
    caseSensitive = nextQuery.caseSensitive;
    wholeWord = nextQuery.wholeWord;
    regexp = nextQuery.regexp;
    syncOptionButtons();
  };

  const toggleReplaceRow = (forceOpen?: boolean) => {
    if (view.state.readOnly) {
      return;
    }
    replaceOpen = forceOpen ?? !replaceOpen;
    syncReplaceVisibility(view.state.readOnly);
    if (replaceOpen && searchField.value) {
      replaceField.focus();
      replaceField.select();
    }
    else {
      searchField.focus();
    }
  };

  // 事件绑定
  searchField.addEventListener('input', commitQuery);
  replaceField.addEventListener('input', commitQuery);

  toggleReplaceBtn.addEventListener('click', () => {
    toggleReplaceRow();
  });

  caseBtn.addEventListener('click', () => {
    caseSensitive = !caseSensitive;
    syncOptionButtons();
    commitQuery();
    searchField.focus();
  });

  wordBtn.addEventListener('click', () => {
    wholeWord = !wholeWord;
    syncOptionButtons();
    commitQuery();
    searchField.focus();
  });

  regexBtn.addEventListener('click', () => {
    regexp = !regexp;
    syncOptionButtons();
    commitQuery();
    searchField.focus();
  });

  prevBtn.addEventListener('click', () => {
    findPrevious(view);
  });

  nextBtn.addEventListener('click', () => {
    findNext(view);
  });

  closeBtn.addEventListener('click', () => {
    closeSearchPanel(view);
  });

  replaceBtn.addEventListener('click', () => {
    replaceNext(view);
    rescanAndRender(view.state);
  });

  replaceAllBtn.addEventListener('click', () => {
    replaceAll(view);
    rescanAndRender(view.state);
  });

  root.addEventListener('keydown', (e: KeyboardEvent) => {
    // 避开中文/日文输入法组词确认阶段的 Enter，防止误触发跳转
    if (e.isComposing || e.key === 'Process') {
      return;
    }
    if (runScopeHandlers(view, e, 'search-panel')) {
      e.preventDefault();
      return;
    }
    if (e.altKey && !e.ctrlKey && !e.metaKey) {
      // macOS 下 Option 组合键的 e.key 会变成特殊字符（如 Option+C 为 ç），此时按物理键位识别
      const letter = /^[a-z]$/i.test(e.key) ? e.key.toLowerCase() : e.code.replace('Key', '').toLowerCase();
      const optionBtn = optionShortcuts[letter];
      if (optionBtn) {
        e.preventDefault();
        optionBtn.click();
        return;
      }
    }
    if (e.key === 'Enter' && e.target === searchField) {
      e.preventDefault();
      (e.shiftKey ? findPrevious : findNext)(view);
      return;
    }
    if (e.key === 'Enter' && e.target === replaceField) {
      e.preventDefault();
      if ((e.ctrlKey || e.metaKey) && e.altKey) {
        replaceAll(view);
      }
      else {
        replaceNext(view);
      }
      rescanAndRender(view.state);
    }
  });

  syncOptionButtons();
  syncReplaceVisibility(lastReadOnly);
  syncLabels();
  rescanAndRender(view.state);

  return {
    dom: root,
    top: true,
    mount() {
      searchField.focus();
      searchField.select();
    },
    destroy() {
      clearRescanTimer();
    },
    update(update: ViewUpdate) {
      let queryChanged = false;
      for (const tr of update.transactions) {
        for (const effect of tr.effects) {
          if (effect.is(setSearchQuery) && !effect.value.eq(query)) {
            syncFromExternalQuery(effect.value);
            queryChanged = true;
          }
          if (effect.is(toggleReplacePanelEffect)) {
            toggleReplaceRow(effect.value);
          }
        }
      }

      const nextReadOnly = update.state.readOnly;
      if (nextReadOnly !== lastReadOnly) {
        lastReadOnly = nextReadOnly;
        syncReplaceVisibility(nextReadOnly);
      }

      const nextPhrasesFacet = update.state.facet(EditorState.phrases);
      const phrasesChanged = nextPhrasesFacet !== lastPhrasesFacet;
      if (phrasesChanged) {
        lastPhrasesFacet = nextPhrasesFacet;
        syncLabels();
      }

      if (queryChanged) {
        rescanAndRender(update.state);
      }
      else if (update.docChanged) {
        // 连续编辑文档时短防抖合并全量重扫，降低大文档按键卡顿
        scheduleRescan();
      }
      else if (phrasesChanged || update.selectionSet) {
        // 仅光标/选区或语言切换时直接基于缓存二分定位，不重新扫描文档
        if (rescanTimer === null) {
          renderMatchStats(update.state);
        }
      }
    },
  };
};
