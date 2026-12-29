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

import MarkdownIt, { type Env } from 'markdown-it';
import { highlightCode } from './highlight';

export interface IMarkdownHeading {
  id: string
  name: string
}

export interface IRenderedMarkdown {
  html: string
  headings: IMarkdownHeading[]
}

// markdown-it 15 的 env 类型带索引签名，需继承 Env 才能传给 render
interface IMarkdownRenderEnv extends Env {
  headings: IMarkdownHeading[]
}

interface ICreateMarkdownRendererOptions {
  // 是否给 ### 标题注入 id 并收集标题（API 文档右侧导航需要）
  withHeadingIds?: boolean
  // 是否为代码块包裹复制按钮（默认开启；编辑器实时预览场景可传 false 关闭）
  withCopyButton?: boolean
  // 是否渲染链接（默认开启；禁用后链接仅保留文本，不输出可点击的 a 标签）
  withLink?: boolean
}

/**
 * 按浏览器实际 HTML 解析结果展开 a 元素并保留子节点，避免字符串级子串删除
 * 破坏属性字面量或与相邻内容重新拼接出链接
 */
const unwrapAnchorElements = (root: ParentNode) => {
  // 嵌套 template 的内容不在当前遍历范围内，需递归展开
  root.querySelectorAll('template').forEach(template => unwrapAnchorElements(template.content));
  root.querySelectorAll('a').forEach((anchor) => {
    const parent = anchor.parentNode;
    if (!parent) return;
    while (anchor.firstChild) {
      parent.insertBefore(anchor.firstChild, anchor);
    }
    parent.removeChild(anchor);
  });
};

const stripAnchorElements = (html: string) => {
  // template 解析片段级 HTML，可保留 td/tr 等片段标签并按浏览器规则修正非法嵌套
  const template = document.createElement('template');
  // eslint-disable-next-line no-restricted-syntax -- 在惰性 template 片段中解析 HTML 结构，结果仍交由 v-bk-xss-html 过滤
  template.innerHTML = html;
  unwrapAnchorElements(template.content);
  return template.innerHTML;
};

/**
 * 创建统一的 Markdown 渲染器
 * - 默认为代码块包裹复制按钮（可通过 withCopyButton: false 关闭）
 * - 非页内锚点链接默认在新窗口打开（可通过 withLink: false 关闭）
 */
export function createMarkdownRenderer(options?: ICreateMarkdownRendererOptions) {
  const withLink = options?.withLink !== false;
  const md = new MarkdownIt({
    linkify: false,
    html: true,
    breaks: true,
    // 代码块统一走公共高亮工具：指定语言优先，未标注语言时自动识别
    highlight: (str: string, lang: string) => highlightCode(str, lang, true),
  });

  if (options?.withCopyButton !== false) {
    // 代码块：渲染复制按钮，按钮与代码块一起作为 HTML 字符串输出，不会被 Vue 重绘清掉
    const defaultFence = md.renderer.rules.fence || function (tokens, idx, options, env, self) {
      return self.renderToken(tokens, idx, options);
    };
    md.renderer.rules.fence = (tokens, idx, options, env, self) => {
      const html = defaultFence(tokens, idx, options, env, self);
      return `
      <div class="pre-wrapper">
        <button class="ag-copy-btn" type="button">
          <span class="apigateway-icon icon-ag-copy-info"></span>
        </button>
        ${html}
      </div>
    `;
    };
  }

  // 表格：外包横向滚动容器，单元格内容包一层便于折叠展示与 hover 查看完整内容
  const defaultTableOpen = md.renderer.rules.table_open || function (tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
  };
  md.renderer.rules.table_open = (tokens, idx, options, env, self) => (
    `<div class="ag-markdown-table-wrapper">${defaultTableOpen(tokens, idx, options, env, self)}`
  );

  const defaultTableClose = md.renderer.rules.table_close || function (tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
  };
  md.renderer.rules.table_close = (tokens, idx, options, env, self) => (
    `${defaultTableClose(tokens, idx, options, env, self)}</div>`
  );

  const defaultTdOpen = md.renderer.rules.td_open || function (tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
  };
  md.renderer.rules.td_open = (tokens, idx, options, env, self) => (
    `${defaultTdOpen(tokens, idx, options, env, self)}<div class="ag-markdown-table-cell">`
  );

  const defaultTdClose = md.renderer.rules.td_close || function (tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
  };
  md.renderer.rules.td_close = (tokens, idx, options, env, self) => (
    `</div>${defaultTdClose(tokens, idx, options, env, self)}`
  );

  // 链接：默认非页内锚点在新窗口打开；withLink 为 false 时由结果 HTML 的 DOM 解析阶段统一展开 a
  if (withLink) {
    const defaultLinkOpen = md.renderer.rules.link_open || function (tokens, idx, options, env, self) {
      return self.renderToken(tokens, idx, options);
    };
    md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
      const token = tokens[idx];
      const href = String(token.attrGet('href') ?? '').trim();
      if (!href.startsWith('#')) {
        const targetIndex = token.attrIndex('target');
        if (targetIndex < 0) {
          token.attrPush(['target', '_blank']);
        }
        else {
          token.attrs![targetIndex][1] = '_blank';
        }
        const relIndex = token.attrIndex('rel');
        if (relIndex < 0) {
          token.attrPush(['rel', 'noopener noreferrer']);
        }
        else {
          token.attrs![relIndex][1] = 'noopener noreferrer';
        }
      }
      return defaultLinkOpen(tokens, idx, options, env, self);
    };
  }

  const renderMarkdown = (content = ''): IRenderedMarkdown => {
    const renderEnv: IMarkdownRenderEnv = { headings: [] };
    const html = md.render(content, renderEnv);
    return {
      // 关闭链接时按浏览器实际 HTML 解析结果展开所有 a 元素并保留子节点，
      // 避免字符串级删除误伤属性字面量或与相邻片段重新拼出链接
      html: withLink ? html : stripAnchorElements(html),
      headings: renderEnv.headings,
    };
  };

  if (options?.withHeadingIds) {
    md.renderer.rules.heading_open = function (tokens, idx, options, env, self) {
      const curToken = tokens[idx];
      const nextToken = tokens[idx + 1];
      const renderEnv = env as IMarkdownRenderEnv;
      // 找到 ### 标题，并且只包含一行文本的 token
      if (curToken.markup === '###' && nextToken?.type === 'inline') {
        const headingText = nextToken.content;
        const duplicateCount = renderEnv.headings.filter(item => item.name === headingText).length;
        const headingIdText = duplicateCount ? `${headingText}${duplicateCount + 1}` : headingText;
        // 给标题元素ID一个前缀，便于导航目录识别
        const idPrefix = 'doc-heading-';
        curToken.attrPush([
          'id',
          `${idPrefix}${headingIdText}`,
        ]);
        renderEnv.headings.push({
          id: `${idPrefix}${headingIdText}`,
          name: headingText,
        });
      }
      return self.renderToken(tokens, idx, options);
    };
  }

  return {
    md,
    renderMarkdown,
  };
}
