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
  <div>
    <article
      v-if="markdownHtml"
      class="res-detail-content"
    >
      <div
        ref="markdownRef"
        v-bk-xss-html="markdownHtml"
        class="ag-markdown-view"
      />
    </article>
  </div>
</template>

<script lang="ts" setup>
import { isSafeDeepLinkUrl, openDeepLink, openExternalLink } from '@/utils/safe-open';
import { t } from '@/locales';
import { copy } from '@/utils/copy';
import { useMarkdownTables } from '@/hooks/use-markdown-tables';

interface IProps {
  markdownHtml?: string
  installUrl?: string
}

interface ICopyBtnElement extends HTMLElement { dataset: DOMStringMap & { copy?: string } }

const {
  markdownHtml = '',
  installUrl = '',
} = defineProps<IProps>();

// 每个实例只装饰自己的模板节点，避免同页多份文档共用容器
const markdownRef = useTemplateRef<HTMLElement>('markdownRef');
// 缓存代码内容，避免DOM存储大文本
const codeContentMap = new Map<HTMLElement, string>();

useMarkdownTables(markdownRef);

/**
 * 处理安装按钮点击事件
 */
const handleInstall = () => {
  if (isSafeDeepLinkUrl(installUrl)) {
    openDeepLink(installUrl);
    return;
  }
  openExternalLink(installUrl, '_blank');
};

/**
 * 复制按钮点击处理函数
 */
function handleCopy(this: ICopyBtnElement) {
  // 从缓存获取代码内容
  const copyContent = codeContentMap.get(this) || '';
  copy(copyContent);
};

/**
 * 创建复制按钮
 * @param code 代码内容
 * @returns 复制按钮DOM元素
 */
const createCopyBtn = (code: string): ICopyBtnElement => {
  const copyBtn = document.createElement('button') as ICopyBtnElement;
  const copySpan = document.createElement('span');
  const copyIcon = document.createElement('i');

  copySpan.title = t('复制');
  copyBtn.className = 'ag-markdown-view__copy-btn';
  copyIcon.className = 'apigateway-icon icon-ag-copy-info';
  copySpan.appendChild(copyIcon);
  copyBtn.appendChild(copySpan);

  // 缓存代码内容，无需转义存入DOM
  codeContentMap.set(copyBtn, code);

  return copyBtn;
};

/**
 * 创建安装按钮
 * @returns 安装按钮DOM元素
 */
const createInstallBtn = (): HTMLElement => {
  const installBtn = document.createElement('button');
  const installSpan = document.createElement('span');
  const installIcon = document.createElement('i');

  installBtn.className = 'ag-markdown-view__install-btn';
  installSpan.title = t('安装');
  installIcon.className = 'apigateway-icon icon-ag-anzhuang';
  installSpan.appendChild(installIcon);
  installBtn.appendChild(installSpan);
  installBtn.onclick = handleInstall;

  return installBtn;
};

/**
 * 清理本实例此前注入的按钮与包裹，保证重复渲染只装饰一次
 */
const clearDecorations = (root: HTMLElement) => {
  root.querySelectorAll<HTMLElement>('.ag-markdown-view__copy-btn, .ag-copy-btn').forEach((btn) => {
    btn.removeEventListener('click', handleCopy);
  });
  root.querySelectorAll<HTMLElement>('.ag-markdown-view__install-btn').forEach((btn) => {
    btn.onclick = null;
  });
  // 移除本实例注入的按钮容器（渲染工具自身的复制按钮保留）
  root.querySelectorAll<HTMLElement>('.ag-markdown-view__btn-container').forEach((container) => {
    container.remove();
  });
  // 还原 Viewer 创建的包裹，并把 code-box 中的内容归还给 pre，避免残留空 code-box
  root.querySelectorAll<HTMLElement>('.pre-wrapper[data-ag-markdown-view-decorated]').forEach((wrapper) => {
    const pre = wrapper.querySelector('pre');
    if (!pre || !wrapper.parentNode) return;
    pre.querySelectorAll<HTMLElement>(':scope > .code-box').forEach((codeBox) => {
      while (codeBox.firstChild) {
        pre.insertBefore(codeBox.firstChild, codeBox);
      }
      codeBox.remove();
    });
    wrapper.parentNode.replaceChild(pre, wrapper);
  });
};

/**
 * 装饰渲染工具已生成的 .pre-wrapper：复用其复制按钮并补充复制事件与安装按钮
 */
const decorateRenderedWrapper = (wrapper: HTMLElement, pre: HTMLPreElement) => {
  const code = pre.querySelector('code')?.innerText || pre.innerText || '';
  const copyBtn = wrapper.querySelector<ICopyBtnElement>('.ag-copy-btn');
  const btnContainer = document.createElement('div');
  btnContainer.className = 'ag-markdown-view__btn-container';

  if (copyBtn) {
    codeContentMap.set(copyBtn, code);
    copyBtn.addEventListener('click', handleCopy);
  }
  else {
    const createdCopyBtn = createCopyBtn(code);
    createdCopyBtn.addEventListener('click', handleCopy);
    btnContainer.appendChild(createdCopyBtn);
  }

  if (installUrl) {
    btnContainer.appendChild(createInstallBtn());
  }

  if (btnContainer.childElementCount > 0) {
    wrapper.appendChild(btnContainer);
  }
};

/**
 * 装饰链接：页内锚点保持原行为，其余链接补齐新窗口打开属性
 */
const decorateLinks = (root: HTMLElement) => {
  root.querySelectorAll<HTMLAnchorElement>('a').forEach((item) => {
    const href = (item.getAttribute('href') ?? '').trim();
    if (href.startsWith('#')) return;
    item.target = '_blank';
    item.rel = 'noopener noreferrer';
  });
};

/**
 * 装饰当前实例内的 Markdown 内容
 */
const initMarkdownHtml = () => {
  const markdownDom = markdownRef.value;
  if (!markdownDom) {
    codeContentMap.clear();
    return;
  }
  // 旧按钮可能已随内容重写脱离 DOM，先整体清空避免缓存泄漏
  codeContentMap.clear();
  clearDecorations(markdownDom);
  decorateLinks(markdownDom);

  markdownDom.querySelectorAll<HTMLPreElement>('pre').forEach((item) => {
    // 渲染工具已经包裹过的代码块（pre 直接父级为 .pre-wrapper），复用包裹并补齐交互
    if (item.parentElement?.classList.contains('pre-wrapper')) {
      decorateRenderedWrapper(item.parentElement, item);
      return;
    }

    // 创建文档片段，批量添加节点（减少重排重绘）
    const fragment = document.createDocumentFragment();

    // 父容器
    const parentDiv = document.createElement('div');
    parentDiv.className = 'pre-wrapper';
    parentDiv.dataset.agMarkdownViewDecorated = 'true';

    // 按钮容器
    const btnContainer = document.createElement('div');
    btnContainer.className = 'ag-markdown-view__btn-container';

    // code容器
    const codeBox = document.createElement('div');
    codeBox.className = 'code-box';

    // 获取代码内容
    const codeElement = item.querySelector('code');
    const code = codeElement?.innerText || '';

    // 创建复制按钮并添加到容器
    const copyBtn = createCopyBtn(code);
    btnContainer.appendChild(copyBtn);

    // 有安装链接时创建安装按钮
    if (installUrl) {
      btnContainer.appendChild(createInstallBtn());
    }

    // 批量添加节点到文档片段
    fragment.appendChild(btnContainer);
    parentDiv.appendChild(fragment);

    // 替换原pre元素
    if (item.parentNode) {
      item.parentNode.replaceChild(parentDiv, item);
    }
    // 把pre元素放进父容器
    parentDiv.appendChild(item);
    // 移动code元素到codeBox
    if (codeElement) {
      codeBox.appendChild(codeElement);
      item.appendChild(codeBox);
    }

    // 绑定复制按钮事件（避免匿名函数，支持解绑）
    copyBtn.addEventListener('click', handleCopy);
  });
};

// v-bk-xss-html 会在组件更新时重写 innerHTML，需在 DOM 更新完成后再装饰
onMounted(() => {
  initMarkdownHtml();
});
onUpdated(() => {
  initMarkdownHtml();
});

onBeforeUnmount(() => {
  if (markdownRef.value) {
    clearDecorations(markdownRef.value);
  }
  codeContentMap.clear();
});
</script>

<style lang="scss" scoped>
:deep(.res-detail-content) {
  .ag-markdown-view {
    .ag-markdown-view__btn-container {
      position: absolute;
      top: 0;
      right: 0;
      z-index: 1;
      display: flex;
      gap: 8px;

      .ag-markdown-view__copy-btn,
      .ag-markdown-view__install-btn {
        position: absolute;
        top: 12px;
        right: 12px;
        z-index: 10;
        font-size: 0;
        color: var(--ag-text-muted);
        background-color: transparent;
        border: none;

        .apigateway-icon {
          font-size: var(--ag-font-size-lg);
        }

        &:hover {
          color: var(--ag-color-primary);
          cursor: pointer;
        }
      }

      .ag-markdown-view__install-btn {
        right: 46px;
      }
    }
  }
}
</style>
